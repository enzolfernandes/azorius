"""Consulta de cartas na API pública do Scryfall.

Módulo puro: sem Streamlit e sem estado global. Recebe um nome de carta e
devolve um dicionário limpo com apenas os campos que o restante da aplicação
precisa (imagem, texto de oracle e rulings).
"""

import re
import threading
import time
import unicodedata

import requests

SCRYFALL_NAMED_URL = "https://api.scryfall.com/cards/named"
SCRYFALL_SEARCH_URL = "https://api.scryfall.com/cards/search"
SCRYFALL_COLLECTION_URL = "https://api.scryfall.com/cards/collection"
SCRYFALL_SETS_URL = "https://api.scryfall.com/sets"
REQUEST_TIMEOUT = 10
NETWORK_RETRIES = 2

# O Scryfall pede um User-Agent identificável.
HEADERS = {
    "User-Agent": "AzoriusJudge/0.1 (prototipo local de juiz de regras)",
    "Accept": "application/json",
}
# search, named e collection aceitam 2 requisições por segundo; passar disso
# devolve 429 e bloqueia o acesso por 30 s.
RATE_LIMIT_DELAY = 0.5
RATE_LIMIT_BLOCK_SECONDS = 30
COLLECTION_BATCH = 75
PRICE_BATCH = 20  # nomes por busca, para a consulta não passar do tamanho aceito
CARD_CACHE_TTL = 60 * 60 * 12
CARD_CACHE_MAX = 5000

_throttle_lock = threading.Lock()
_next_request_at = 0.0
# Cartas já vistas neste processo: nome em minúsculas -> (instante, payload).
_card_cache: dict[str, tuple[float, dict]] = {}
# Notas oficiais já buscadas: rulings_uri -> (instante, notas).
_rulings_cache: dict[str, tuple[float, list[str]]] = {}

# Tokens irrelevantes ao cruzar nome resolvido × pergunta do jogador.
_CONTENT_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "of",
        "and",
        "or",
        "to",
        "from",
        "in",
        "on",
        "with",
        "for",
        "by",
        "at",
        "as",
    }
)

# Preposições/artigos/ruído de pergunta (PT/EN) ao extrair trechos candidatos a nome.
_PHRASE_FILLERS = _CONTENT_STOPWORDS | frozenset(
    {
        "o",
        "os",
        "as",
        "um",
        "uma",
        "uns",
        "umas",
        "de",
        "da",
        "do",
        "das",
        "dos",
        "em",
        "no",
        "na",
        "nos",
        "nas",
        "com",
        "sem",
        "por",
        "para",
        "pelo",
        "pela",
        "que",
        "se",
        "eu",
        "meu",
        "minha",
        "ele",
        "ela",
        "quais",
        "qual",
        "top",
        "carta",
        "cartas",
        "combina",
        "combinam",
        "sobre",
        "como",
        "quando",
        "onde",
        "porque",
        "porquê",
        "what",
        "which",
        "who",
        "how",
        "when",
        "where",
        "why",
        "card",
        "cards",
        "my",
        "his",
        "her",
        "their",
    }
)

# Ligaduras permitidas no meio de um nome composto (EN/PT).
_NAME_LINKERS = frozenset({"of", "the", "a", "an", "and", "de", "da", "do", "das", "dos"})

# Tokens de palavra com acentos (ex.: "Grão"); hífen continua separador.
_WORD_RE = re.compile(r"[\w']+", re.UNICODE)


def _extract_image_url(card: dict) -> str | None:
    """Resolve a URL da imagem, cobrindo cartas de dupla face (card_faces)."""
    if "image_uris" in card:
        return card["image_uris"].get("normal")
    faces = card.get("card_faces") or []
    if faces and "image_uris" in faces[0]:
        return faces[0]["image_uris"].get("normal")
    return None


def _extract_oracle_text(card: dict) -> str:
    """Resolve o oracle_text, concatenando as faces quando a carta tem duas."""
    if card.get("oracle_text"):
        return card["oracle_text"]
    faces = card.get("card_faces") or []
    parts = [
        f"{face.get('name', '')}: {face.get('oracle_text', '')}"
        for face in faces
        if face.get("oracle_text")
    ]
    return "\n---\n".join(parts)


def _wait_turn(extra: float = 0.0) -> None:
    """Espaça as requisições do processo inteiro, não só as desta sessão."""
    global _next_request_at
    with _throttle_lock:
        now = time.monotonic()
        start = max(now, _next_request_at) + extra
        _next_request_at = start + RATE_LIMIT_DELAY
    time.sleep(max(0.0, start - now))


def _request(
    url: str, *, params: dict | None = None, json: dict | None = None
) -> requests.Response | None:
    """GET (ou POST com `json`) com espaçamento, retry de rede e espera no 429."""
    extra = 0.0
    response = None
    for _ in range(NETWORK_RETRIES + 1):
        _wait_turn(extra)
        try:
            if json is not None:
                response = requests.post(
                    url, json=json, headers=HEADERS, timeout=REQUEST_TIMEOUT
                )
            else:
                response = requests.get(
                    url, params=params, headers=HEADERS, timeout=REQUEST_TIMEOUT
                )
        except requests.RequestException:
            continue
        if response.status_code != 429:
            return response
        extra = RATE_LIMIT_BLOCK_SECONDS
    return response


def _get(url: str, params: dict | None = None) -> requests.Response | None:
    return _request(url, params=params)


def _remember(card: dict, *aliases: str) -> None:
    if len(_card_cache) > CARD_CACHE_MAX:
        _card_cache.clear()
    name = card.get("name") or ""
    for key in {name, name.split(" // ")[0], *aliases}:
        if key.strip():
            _card_cache[key.strip().lower()] = (time.time(), card)


def _cached_card(name: str) -> dict | None:
    hit = _card_cache.get(name.strip().lower())
    if hit is None or time.time() - hit[0] > CARD_CACHE_TTL:
        return None
    return hit[1]


def prefetch_cards(names: list[str]) -> None:
    """Carrega várias cartas de uma vez (75 por requisição) para o cache.

    Nomes não reconhecidos ficam para a busca individual, que é tolerante.
    """
    pending = list(
        dict.fromkeys(
            name.split(" // ")[0].strip()
            for name in names or []
            if name and name.strip() and _cached_card(name) is None
        )
    )
    for start in range(0, len(pending), COLLECTION_BATCH):
        batch = pending[start : start + COLLECTION_BATCH]
        response = _request(
            SCRYFALL_COLLECTION_URL,
            json={"identifiers": [{"name": name} for name in batch]},
        )
        if response is None or response.status_code != 200:
            return
        try:
            cards = response.json().get("data") or []
        except ValueError:
            return
        for card in cards:
            _remember(card)


def cheapest_usd(names: list[str]) -> dict[str, float]:
    """Preço da impressão mais barata, por nome em minúsculas.

    A impressão que o Scryfall mostra por padrão às vezes não tem preço, mesmo
    em cartas comuns. Nomes sem preço em nenhuma impressão ficam de fora.
    """
    prices: dict[str, float] = {}
    pending = list(dict.fromkeys(name for name in names if name))
    for start in range(0, len(pending), PRICE_BATCH):
        batch = pending[start : start + PRICE_BATCH]
        exact = " or ".join(f'!"{name}"' for name in batch)
        response = _get(
            SCRYFALL_SEARCH_URL,
            {"q": f"game:paper prefer:usd-low ({exact})", "unique": "cards"},
        )
        if response is None or response.status_code != 200:
            continue
        try:
            cards = response.json().get("data") or []
        except ValueError:
            continue
        wanted = {name.lower() for name in batch}
        for card in cards:
            name, usd = (card.get("name") or "").lower(), _parse_usd(card)
            if usd is None:
                usd = _parse_usd(card, "usd_foil")
            if name in wanted and usd is not None:
                prices[name] = usd
    return prices


def _named_lookup(params: dict) -> dict | None:
    """Consulta /cards/named (fuzzy ou exact); None se não encontrada ou erro."""
    response = _get(SCRYFALL_NAMED_URL, params)
    if response is None or response.status_code == 404:
        return None
    try:
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError):
        return None


def _search_multilingual(name: str) -> dict | None:
    """Busca pelo nome impresso em qualquer idioma (ex.: "Vidas Paralelas").

    Cobre cartas citadas pelo nome oficial traduzido, que a busca fuzzy
    (restrita a nomes em inglês) não encontra. Só aceita correspondência
    clara do nome impresso — não o primeiro hit genérico da busca.
    """
    response = _get(
        SCRYFALL_SEARCH_URL,
        {"q": f'"{name}"', "include_multilingual": "true", "unique": "cards"},
    )
    if response is None or response.status_code != 200:
        return None
    try:
        results = response.json().get("data", [])
    except ValueError:
        return None
    if not results:
        return None

    lowered = _fold(name.strip())
    for card in results:
        printed = _fold(card.get("printed_name") or "")
        english = _fold(card.get("name") or "")
        if printed == lowered or english == lowered:
            return card

    # Um único resultado com forte sobreposição de tokens ainda é confiável.
    if len(results) == 1:
        only = results[0]
        candidate = only.get("printed_name") or only.get("name") or ""
        query_tokens = _content_tokens(name)
        if query_tokens and query_tokens <= _content_tokens(candidate):
            return only
    return None


def _fetch_rulings(card: dict) -> list[str] | None:
    """Notas oficiais da carta ("Notes and Rules Information" do Gatherer), com a data.

    Lista vazia quando a carta não tem notas; None quando a busca falhou, para
    quem chama poder avisar.
    """
    uri = card.get("rulings_uri")
    if not uri:
        return []
    hit = _rulings_cache.get(uri)
    if hit is not None and time.time() - hit[0] <= CARD_CACHE_TTL:
        return hit[1]
    response = _get(uri)
    if response is None or response.status_code != 200:
        return None
    try:
        items = response.json().get("data") or []
    except ValueError:
        return None
    # O Scryfall mistura notas próprias; só as da Wizards são oficiais.
    notes = [
        f"({item.get('published_at') or 'sem data'}) {item['comment']}"
        for item in items
        if item.get("comment") and item.get("source", "wotc") == "wotc"
    ]
    if len(_rulings_cache) > CARD_CACHE_MAX:
        _rulings_cache.clear()
    _rulings_cache[uri] = (time.time(), notes)
    return notes


def fetch_card_rulings(card_name: str) -> dict | None:
    """Nome oficial e notas de uma carta; None se a carta não for encontrada."""
    card = _lookup_card_raw(card_name)
    if card is None:
        return None
    return {"name": card.get("name", card_name), "rulings": _fetch_rulings(card)}


def _fold(text: str) -> str:
    """Normaliza para comparação: minúsculas e sem acentos."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn")


def _content_tokens(text: str) -> set[str]:
    """Tokens relevantes de um nome/pergunta (ignora artigos e preposições)."""
    return {
        _fold(token)
        for token in _WORD_RE.findall(text)
        if _fold(token) not in _CONTENT_STOPWORDS and len(_fold(token)) > 1
    }


def _invented_tokens(resolved_name: str, question: str) -> set[str]:
    """Tokens do nome resolvido que não aparecem na pergunta do jogador."""
    return _content_tokens(resolved_name) - _content_tokens(question)


def _card_like_phrase(question: str, anchors: set[str]) -> str | None:
    """Extrai da pergunta o trecho mais longo que parece um nome e contém âncoras.

    Usado para recuperar o texto original do jogador quando o LLM substitui uma
    carta por outra parecida (ex.: "Hazezon Tamar" no lugar de
    "Hazezon Shaper of Sand").
    """
    if not anchors:
        return None

    words = _WORD_RE.findall(question)
    if not words:
        return None

    folded_anchors = {_fold(a) for a in anchors}
    best: list[str] = []
    i = 0
    while i < len(words):
        lowered = _fold(words[i])
        if lowered in _PHRASE_FILLERS or lowered in _NAME_LINKERS:
            i += 1
            continue

        run = [words[i]]
        j = i + 1
        while j < len(words):
            nxt = _fold(words[j])
            # Ligaduras ("of", "de") vêm antes dos fillers: fazem parte de
            # nomes compostos em inglês e português.
            if nxt in _NAME_LINKERS:
                if j + 1 < len(words) and _fold(words[j + 1]) not in _PHRASE_FILLERS:
                    run.append(words[j])
                    j += 1
                    continue
                break
            if nxt in _PHRASE_FILLERS:
                break
            run.append(words[j])
            j += 1

        run_tokens = _content_tokens(" ".join(run))
        if folded_anchors & run_tokens and len(run) > len(best):
            best = run
        i = j if j > i else i + 1

    return " ".join(best) if best else None


def _lookup_card_raw(card_name: str) -> dict | None:
    """Resolve um nome, reaproveitando cartas já consultadas."""
    cached = _cached_card(card_name)
    if cached is not None:
        return cached
    card = _search_card_raw(card_name)
    if card is not None:
        _remember(card, card_name)
    return card


def _search_card_raw(card_name: str) -> dict | None:
    """Resolve um nome via fuzzy inglês e/ou busca multilíngue.

    Nomes com caracteres não-ASCII (ex.: "Sede de Grão-vampiro") tentam a
    busca multilíngue primeiro — a fuzzy em inglês costuma falhar ou acertar
    cartas erradas com nomes curtos parecidos.
    """
    prefer_foreign = any(ord(ch) > 127 for ch in card_name)

    def from_foreign() -> dict | None:
        foreign = _search_multilingual(card_name)
        if not foreign:
            return None
        return _named_lookup({"exact": foreign.get("name", "")}) or foreign

    if prefer_foreign:
        card = from_foreign()
        if card is not None:
            return card

    card = _named_lookup({"fuzzy": card_name})
    if card is None and not prefer_foreign:
        card = from_foreign()
    return card


def _reconcile_with_question(card: dict, card_name: str, question: str) -> dict:
    """Troca o hit do Scryfall se ele inventou tokens ausentes na pergunta.

    Apelidos curtos ("bolt" → Lightning Bolt) continuam válidos. Substituições
    erradas do LLM ("Hazezon Tamar" no lugar de "Hazezon Shaper of Sand") são
    corrigidas. Traduções PT→EN legítimas NÃO são revertidas: se o nome
    consultado já está contido na pergunta, o resultado do Scryfall prevalece
    (evita "Sede de Grão-vampiro" → Bloodchief's Thirst virar Thirst/Sede).
    """
    query_tokens = _content_tokens(card_name)
    question_tokens = _content_tokens(question)
    if query_tokens and query_tokens <= question_tokens:
        return card

    resolved_name = card.get("name", "")
    invented = _invented_tokens(resolved_name, question)
    if not invented:
        return card

    anchors = query_tokens & question_tokens
    if not anchors:
        anchors = _content_tokens(resolved_name) & question_tokens
    phrase = _card_like_phrase(question, anchors)
    if not phrase or _fold(phrase) == _fold(card_name.strip()):
        return card

    # Não trocar por um trecho mais curto/ambíguo que o nome original consultado.
    if len(_content_tokens(phrase)) < len(query_tokens):
        return card

    alternative = _lookup_card_raw(phrase)
    if alternative is None:
        return card

    alt_invented = _invented_tokens(alternative.get("name", ""), question)
    if len(alt_invented) < len(invented):
        return alternative
    return card


def fetch_card_data(card_name: str, question: str | None = None) -> dict | None:
    """Busca uma carta por nome e retorna um dicionário limpo.

    Estratégia: busca fuzzy por nome em inglês e/ou busca multilíngue pelo
    nome impresso (aceita nomes oficiais traduzidos, como "Vidas Paralelas").
    Quando `question` é informada, rejeita hits que introduzem tokens ausentes
    na pergunta e tenta recuperar o nome a partir do texto do jogador.
    Retorna None quando a carta não é encontrada.
    Estrutura do retorno:
        {name, mana_cost, type_line, oracle_text, image_url, rulings}
    `rulings` é None quando a busca das notas oficiais falhou.
    """
    card = _lookup_card_raw(card_name)
    if card is None:
        return None
    if question:
        card = _reconcile_with_question(card, card_name, question)

    return {
        "name": card.get("name", card_name),
        "mana_cost": card.get("mana_cost", ""),
        "type_line": card.get("type_line", ""),
        "oracle_text": _extract_oracle_text(card),
        "image_url": _extract_image_url(card),
        "rulings": _fetch_rulings(card),
    }


def _parse_usd(card: dict, field: str = "usd") -> float | None:
    """Extrai o preço USD do payload Scryfall; None se indisponível."""
    raw = (card.get("prices") or {}).get(field)
    if raw is None or raw == "":
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _extract_mana_cost(card: dict) -> str:
    """Custo de mana; nas cartas de duas faces, o da frente."""
    if card.get("mana_cost"):
        return card["mana_cost"]
    faces = card.get("card_faces") or []
    return (faces[0].get("mana_cost") or "") if faces else ""


def _extract_power(card: dict) -> str | None:
    """Poder impresso; nas cartas de duas faces, o da frente."""
    faces = card.get("card_faces") or [{}]
    return card.get("power") or faces[0].get("power")


def _normalize_pool_card(card: dict) -> dict:
    """Normaliza uma carta Scryfall para o pipeline do Deckbuilder."""
    return {
        "name": card.get("name", ""),
        "color_identity": list(card.get("color_identity") or []),
        "mana_cost": _extract_mana_cost(card),
        "cmc": float(card.get("cmc") or 0),
        "prices": {"usd": _parse_usd(card)},
        "type_line": card.get("type_line", ""),
        "oracle_text": _extract_oracle_text(card),
        "image_url": _extract_image_url(card),
        "edhrec_rank": card.get("edhrec_rank"),
        "produced_mana": list(card.get("produced_mana") or []),
        "power": _extract_power(card),
        # Campo fora da documentação; a busca is:gamechanger é a fonte principal.
        "game_changer": bool(card.get("game_changer")),
    }


def fetch_pool_card(card_name: str) -> dict | None:
    """Uma carta nos mesmos campos das buscas, para dar nota a listas prontas."""
    card = _lookup_card_raw(card_name)
    return None if card is None else _normalize_pool_card(card)


def fetch_card_details(card_name: str) -> dict | None:
    """Dados ricos para o Deckbuilder agentic (oracle, CI, P/T, legalidade)."""
    query = (card_name or "").strip()
    if not query:
        return None
    card = _lookup_card_raw(query)
    if card is None:
        return None
    faces = card.get("card_faces") or []
    power = card.get("power")
    toughness = card.get("toughness")
    if (power is None or toughness is None) and faces:
        power = faces[0].get("power", power)
        toughness = faces[0].get("toughness", toughness)
    mana_cost = card.get("mana_cost", "") or ""
    if not mana_cost and faces:
        mana_cost = faces[0].get("mana_cost", "") or ""
    return {
        "name": card.get("name", query),
        "color_identity": list(card.get("color_identity") or []),
        "mana_cost": mana_cost,
        "cmc": float(card.get("cmc") or 0),
        "type_line": card.get("type_line", "") or "",
        "oracle_text": _extract_oracle_text(card),
        "power": power,
        "toughness": toughness,
        "image_url": _extract_image_url(card),
        "legalities": {
            "commander": (card.get("legalities") or {}).get("commander"),
        },
    }


def fetch_commander(name: str) -> dict | None:
    """Resolve um comandante por nome (fuzzy/multilíngue) para o Deckbuilder.

    Retorna None se a carta não for encontrada. Campos:
        name, color_identity, cmc, type_line, image_url, oracle_text
    """
    card = _lookup_card_raw(name)
    if card is None:
        return None
    return {
        "name": card.get("name", name),
        "color_identity": list(card.get("color_identity") or []),
        "cmc": float(card.get("cmc") or 0),
        "type_line": card.get("type_line", ""),
        "image_url": _extract_image_url(card),
        "oracle_text": _extract_oracle_text(card),
    }


def fetch_card_market_info(name: str) -> dict | None:
    """Resolve nome + mana_cost (+ usd Scryfall só como metadado; orçamento BR usa LigaMagic)."""
    card = _lookup_card_raw(name)
    if card is None:
        return None
    prices = card.get("prices")
    if prices and prices.get("usd") is None:
        # "" marca no cache que já procuramos e não há preço.
        found = cheapest_usd([card.get("name", name)])
        prices["usd"] = next(iter(found.values()), "")
    return {
        "name": card.get("name", name),
        "mana_cost": card.get("mana_cost", "") or "",
        "cmc": float(card.get("cmc") or 0),
        "usd": _parse_usd(card),
        "type_line": card.get("type_line", ""),
        "oracle_text": _extract_oracle_text(card),
    }


def fetch_card_image_url(name: str) -> str | None:
    """Resolve só a URL da imagem Scryfall (preview no chat)."""
    query = (name or "").strip()
    if not query:
        return None
    card = _lookup_card_raw(query)
    if card is None:
        return None
    return _extract_image_url(card)


def is_valid_commander(name: str) -> bool | None:
    """Confere se a carta pode ser comandante; None se a API não respondeu."""
    response = _get(
        SCRYFALL_SEARCH_URL, {"q": f'!"{name}" is:commander f:commander'}
    )
    if response is None:
        return None
    if response.status_code == 200:
        return True
    return False if response.status_code == 404 else None


def search_cards(query: str, *, max_cards: int = 175) -> list[dict] | None:
    """Cartas de uma busca, das mais às menos usadas em Commander.

    Devolve [] quando nada corresponde e None quando a API falhou.
    """
    response = _get(
        SCRYFALL_SEARCH_URL, {"q": query, "unique": "cards", "order": "edhrec"}
    )
    found: list[dict] = []
    while response is not None and response.status_code == 200:
        try:
            payload = response.json()
        except ValueError:
            break
        for raw in payload.get("data") or []:
            _remember(raw)
            found.append(_normalize_pool_card(raw))
        next_page = payload.get("next_page")
        if len(found) >= max_cards or not payload.get("has_more") or not next_page:
            return found[:max_cards]
        response = _get(next_page)
    if response is not None and response.status_code == 404:
        return []
    return found or None


# Todos os Secret Lair ficam numa coleção só, sem o nome de cada lançamento.
SECRET_LAIR = "sld"
SET_CARDS = 175
SECRET_LAIR_CARDS = 350
_SKIPPED_SET_TYPES = frozenset(
    {"token", "memorabilia", "promo", "alchemy", "minigame", "treasure_chest", "vanguard"}
)
_sets_cache: dict[str, tuple[float, object]] = {}


def _cached_set(key: str) -> object | None:
    hit = _sets_cache.get(key)
    return hit[1] if hit and time.time() - hit[0] <= CARD_CACHE_TTL else None


def list_sets() -> list[dict]:
    """Coleções de papel como {code, name, released_at}; [] se a API falhar."""
    cached = _cached_set("")
    if cached is not None:
        return cached
    response = _get(SCRYFALL_SETS_URL)
    if response is None or response.status_code != 200:
        return []
    try:
        data = response.json().get("data") or []
    except ValueError:
        return []
    sets = [
        {"code": s["code"], "name": s["name"], "released_at": s.get("released_at") or ""}
        for s in data
        if s.get("set_type") not in _SKIPPED_SET_TYPES and not s.get("digital")
    ]
    _sets_cache[""] = (time.time(), sets)
    return sets


def fetch_set_cards(code: str) -> tuple[list[dict], int] | None:
    """Cartas de uma coleção e o total dela; None se a API falhar.

    Vêm as mais usadas em Commander ou, no Secret Lair, as mais recentes, com teto
    porque a lista vai inteira ao modelo. A impressão não vai para o cache de
    cartas: o preço seria o dela.
    """
    cached = _cached_set(code)
    if cached is not None:
        return cached
    recent = code == SECRET_LAIR
    limit = SECRET_LAIR_CARDS if recent else SET_CARDS
    params = {
        "q": f"set:{code}",
        "unique": "prints" if recent else "cards",
        "order": "released" if recent else "edhrec",
    }
    response = _get(SCRYFALL_SEARCH_URL, params)
    cards: list[dict] = []
    while response is not None and response.status_code == 200:
        try:
            payload = response.json()
        except ValueError:
            return None
        for raw in payload.get("data") or []:
            face = (raw.get("card_faces") or [{}])[0]
            cards.append(
                {
                    "name": raw.get("name", ""),
                    "printed_as": raw.get("flavor_name") or face.get("flavor_name") or "",
                    "mana_cost": _extract_mana_cost(raw),
                    "type_line": raw.get("type_line", ""),
                    "oracle_text": _extract_oracle_text(raw),
                    "released_at": raw.get("released_at", ""),
                    "rank": raw.get("edhrec_rank"),
                    "is_new": not raw.get("reprint", True),
                }
            )
        next_page = payload.get("next_page")
        if len(cards) >= limit or not payload.get("has_more") or not next_page:
            found = cards[:limit], payload.get("total_cards") or len(cards)
            _sets_cache[code] = (time.time(), found)
            return found
        response = _get(next_page)
    return None
