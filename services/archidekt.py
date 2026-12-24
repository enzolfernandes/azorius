"""Decks do Archidekt: importar pelo link e exportar no formato do site.

A equipe do Archidekt permite ler a API, sem documentação nem garantia
(archidekt.com/forum/thread/40353), e pede crédito com link. Aqui sai uma única
requisição por importação, sempre a pedido do usuário; se o site recusar, não
insistimos: o caminho alternativo é colar a lista.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import requests

from services.deck_assembly import format_export
from services.decklist_parse import COMMANDER_SECTION, OUT_OF_DECK_RE, safe_section_title
from services.i18n import mark, t

SITE = "https://archidekt.com"
REQUEST_TIMEOUT = 15
HEADERS = {
    "User-Agent": "AzoriusDeckbuilder/1.0 (prototipo local)",
    "Accept": "application/json",
}
PARTNER_SEPARATOR = " + "

_DECK_PATH_RE = re.compile(r"^/(?:api/)?decks/(\d+)(?:/|$)")
_COMMANDER_TITLE_RE = re.compile(r"^(?:comandantes?|commanders?)\s*(?:\(\d+\))?$", re.IGNORECASE)
_PASTE_INSTEAD = mark("Se preferir, exporte o deck no Archidekt e cole a lista no campo abaixo.")


def _or_paste(problem: str) -> str:
    return f"{problem} {t(_PASTE_INSTEAD)}"


class ArchidektError(Exception):
    """Falha na importação, com mensagem pronta para o usuário."""


@dataclass
class ImportedDeck:
    name: str
    owner: str
    url: str
    commander: str  # parceiros vêm unidos por " + "
    text: str  # "# Seção" + "Nx Nome", o mesmo formato da lista colada
    total: int
    notes: list[str] = field(default_factory=list)


def deck_id_from_link(link: str) -> int:
    """Número do deck no link; ArchidektError se não for link de deck."""
    raw = (link or "").strip()
    try:
        parts = urlsplit(raw if "://" in raw else f"https://{raw}")
        host = (parts.hostname or "").removeprefix("www.")
    except ValueError:
        host = ""
    match = _DECK_PATH_RE.match(parts.path) if host == "archidekt.com" else None
    if not match:
        raise ArchidektError(
            t(
                "Esse link não é de um deck do Archidekt. "
                "Use o endereço da página do deck, como https://archidekt.com/decks/123456."
            )
        )
    return int(match.group(1))


def _download(deck_id: int) -> dict:
    try:
        response = requests.get(
            f"{SITE}/api/decks/{deck_id}/", headers=HEADERS, timeout=REQUEST_TIMEOUT
        )
    except requests.RequestException as exc:
        raise ArchidektError(
            _or_paste(t("O Archidekt está fora do ar ou sem conexão. Tente mais tarde."))
        ) from exc
    status = response.status_code
    if status >= 500:
        raise ArchidektError(
            _or_paste(
                t("O Archidekt está fora do ar (erro {status}). Tente mais tarde.", status=status)
            )
        )
    try:
        payload = response.json()
    except ValueError:
        payload = None
    # Recusa da API vem em JSON; bloqueio do site vem como página ou 429.
    if status in (400, 401, 403, 404) and isinstance(payload, dict):
        payload = {"private": True}
    elif status != 200:
        raise ArchidektError(
            _or_paste(t("O Archidekt recusou o acesso (erro {status}).", status=status))
        )
    if isinstance(payload, dict) and payload.get("private"):
        raise ArchidektError(
            _or_paste(
                t(
                    "Deck não encontrado ou privado. Confira o link; se o deck for seu, deixe-o "
                    "público ou não listado no Archidekt."
                )
            )
        )
    return payload


def _read_cards(payload: dict) -> tuple[list[str], dict[str, dict]]:
    """Comandantes e cartas do deck: nome -> {qty, section}, sem as de fora."""
    outside = {
        c["name"]
        for c in payload.get("categories") or []
        if not c["includedInDeck"] or OUT_OF_DECK_RE.match(c["name"])
    }
    commanders: list[str] = []
    cards: dict[str, dict] = {}
    for item in payload["cards"]:
        oracle = item["card"]["oracleCard"]
        types = oracle.get("types") or []
        categories = item.get("categories") or [
            oracle.get("defaultCategory") or (types[0] if types else t("Outros"))
        ]
        # No Archidekt a primeira categoria decide se a carta está no deck.
        category = categories[0]
        if (
            category in outside
            or item.get("deletedAt")
            or item.get("companion")
            or "Token" in types
        ):
            continue
        name = oracle["name"]
        if category == "Commander":
            commanders.append(name)
            section = t(COMMANDER_SECTION)
        else:
            section = safe_section_title(category)
        # Outra impressão da mesma carta, mesmo em outra categoria: soma.
        entry = cards.setdefault(name, {"name": name, "qty": 0, "section": section})
        entry["qty"] += int(item["quantity"])
    return commanders, cards


def fetch_archidekt_deck(link: str) -> ImportedDeck:
    """Lê um deck público pelo link; ArchidektError explica qualquer falha."""
    deck_id = deck_id_from_link(link)
    payload = _download(deck_id)
    try:
        commanders, cards = _read_cards(payload)
        owner = (payload.get("owner") or {}).get("username") or ""
        custom = len(payload.get("customCards") or [])
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ArchidektError(
            _or_paste(t("O Archidekt respondeu em um formato inesperado."))
        ) from exc
    if not cards:
        raise ArchidektError(
            t("Esse deck não tem nenhuma carta fora do sideboard e do maybeboard.")
        )

    notes = []
    if not commanders:
        notes.append(t("O deck não tem comandante marcado; informe o nome abaixo."))
    if custom:
        notes.append(t("{count} carta(s) personalizada(s) ficaram de fora.", count=custom))
    return ImportedDeck(
        name=str(payload.get("name") or f"Deck {deck_id}"),
        owner=owner,
        url=f"{SITE}/decks/{deck_id}",
        commander=PARTNER_SEPARATOR.join(commanders),
        text=format_export(_commander_first(list(cards.values()))),
        total=sum(c["qty"] for c in cards.values()),
        notes=notes,
    )


def _commander_first(cards: list[dict]) -> list[dict]:
    return sorted(cards, key=lambda c: not _COMMANDER_TITLE_RE.match(c["section"]))


def _site_category(section: str) -> str:
    """Nome de categoria que o importador do Archidekt preserva.

    Ele só marca comandante em "Commander" e apaga acentos e pontuação:
    "Remoção" viraria "Remoo".
    """
    if _COMMANDER_TITLE_RE.match(section):
        return "Commander"
    text = unicodedata.normalize("NFKD", section.replace("&", " e "))
    text = text.encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^A-Za-z0-9 ().]", " ", text).split()) or t("Outros")


def format_archidekt_export(assembled: list[dict]) -> str:
    """Lista pronta para colar em "Import cards" no Archidekt."""
    return format_export(
        [
            {**card, "section": _site_category(card["section"])}
            for card in _commander_first(assembled or [])
        ]
    )
