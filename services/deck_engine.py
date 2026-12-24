"""Geração rápida de decks Commander e tools do chat do Deckbuilder.

Módulo puro: sem Streamlit e sem LLM. A escolha das cartas fica em
`deck_selection`; aqui ficam a busca das candidatas, os preços, a lista final
e os avisos ao jogador.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from .card_roles import BOARD_WIPE, DRAW, RAMP, REMOVAL, SYNERGY
from .deck_selection import (
    BRACKET_CURVES,
    Selection,
    build_candidates,
    select_deck,
)
from .deck_themes import Theme, commander_themes
from .decklist_parse import COMMANDER_SECTION
from . import i18n
from .i18n import mark, t
from .ligamagic_prices import fetch_ligamagic_brl
from .prices import estimate_brl_from_usd, resolve_brl_price
from .scryfall_api import (
    cheapest_usd,
    fetch_card_details,
    fetch_card_market_info,
    fetch_card_rulings,
    fetch_commander,
    is_valid_commander,
    prefetch_cards,
    search_cards,
)

BASE_POOL_SIZE = 525
MAX_THEME_SEARCHES = 5
# Meio segundo por carta no Scryfall, e cada nota lida é cobrada pela IA.
MAX_RULINGS_CARDS = 12
PRICE_WORKERS = 4
# Com mais buracos que isto a lista não é um deck; melhor avisar que falhou.
MAX_MISSING_SPELLS = 5

# Títulos fora do vocabulário de cortes, para a lista ser lida de volta inteira.
_EXPORT_SECTIONS: tuple[tuple[str, str], ...] = (
    (SYNERGY, mark("Sinergia")),
    (RAMP, mark("Ramp")),
    (DRAW, mark("Compra de cartas")),
    (REMOVAL, mark("Remoções")),
    (BOARD_WIPE, mark("Limpezas de mesa")),
)

_ROLE_SEARCHES = (
    "otag:ramp -t:land",
    "otag:card-advantage -t:land",
    "otag:removal -t:land",
    "otag:sweeper",
    "t:land -t:basic",
)


# ---------------------------------------------------------------------------
# Tools do Deckbuilder agentic (function calling)
# ---------------------------------------------------------------------------

DECKBUILDER_TOOLS: list[dict[str, Any]] = [
    {
        "name": "lookup_card",
        "description": (
            "Busca dados oficiais de uma carta (comandante ou outra): nome, "
            "identidade de cor, mana_cost, type_line, oracle_text, power/toughness e "
            "notas oficiais (rulings). "
            "OBRIGATÓRIO chamar assim que o jogador nomear o comandante no Passo 0, "
            "antes de pedir texto da carta ou montar sinergia. Nunca invente regras."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "card_name": {
                    "type": "string",
                    "description": "Nome da carta (inglês preferencial; aceita fuzzy).",
                }
            },
            "required": ["card_name"],
        },
    },
    {
        "name": "lookup_card_rulings",
        "description": (
            "Notas oficiais (Notes and Rules Information) de várias cartas de uma vez. "
            f"Até {MAX_RULINGS_CARDS} por chamada; as que passarem disso voltam em skipped. "
            "Use nas cartas cuja escolha depende de uma interação, não na lista inteira. "
            "rulings vazio = a carta não tem notas; null = a busca falhou."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "card_names": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Nomes das cartas (inglês preferencial).",
                }
            },
            "required": ["card_names"],
        },
    },
    {
        "name": "lookup_card_prices",
        "description": (
            "Consulta preços em R$ (BRL). Preferência LigaMagic; se não houver "
            "preço local, estima BRL internamente. Sempre fale em R$ com o "
            "jogador — nunca mencione USD/dólar. Cartas sem preço "
            "retornam found=false. Use com orçamento definido."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "card_names": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Nomes das cartas a precificar (inglês preferencial).",
                }
            },
            "required": ["card_names"],
        },
    },
    {
        "name": "summarize_package_budget",
        "description": (
            "Soma o preço de um pacote em R$ (LigaMagic) e compara com o "
            "orçamento máximo do Passo 0. Cartas sem BRL entram em missing. "
            "price_source=estimated ou mixed: avise que há preço estimado."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "card_names": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Nomes das cartas do pacote.",
                },
                "max_budget_brl": {
                    "type": "number",
                    "description": (
                        "Orçamento máximo em reais (R$). Omita ou null se sem limite."
                    ),
                },
            },
            "required": ["card_names"],
        },
    },
]


def lookup_card(card_name: str) -> dict[str, Any]:
    """Resolve carta no Scryfall para o agentic Deckbuilder (oracle + CI)."""
    query = (card_name or "").strip()
    if not query:
        return {"found": False, "query": "", "error": "card_name vazio"}
    details = fetch_card_details(query)
    if details is None:
        return {"found": False, "query": query, "error": "Carta não encontrada"}
    notes = fetch_card_rulings(query) or {}
    return {"found": True, "query": query, **details, "rulings": notes.get("rulings")}


def lookup_card_rulings(card_names: list[str]) -> dict[str, Any]:
    """Notas oficiais das cartas pedidas, até o limite por chamada."""
    names = list(dict.fromkeys(n.strip() for n in card_names if n.strip()))
    wanted, skipped = names[:MAX_RULINGS_CARDS], names[MAX_RULINGS_CARDS:]
    prefetch_cards(wanted)
    cards = []
    for name in wanted:
        notes = fetch_card_rulings(name)
        cards.append({"found": True, **notes} if notes else {"found": False, "name": name})
    return {"cards": cards, "skipped": skipped}


def fetch_candidate_pool(
    commander: dict[str, Any], themes: list[Theme], *, theme_cards: int = 175
) -> tuple[list[dict[str, Any]], list[str]]:
    """Cartas legais na identidade: as mais jogadas, por função e por tema.

    `theme_cards` maior alcança as menos jogadas de cada tema.
    Devolve também as buscas que falharam, para o jogador saber que a lista
    saiu de um conjunto menor.
    """
    identity = "".join(commander.get("color_identity") or []).lower() or "c"
    legal = f"f:commander id<={identity} game:paper -is:funny"
    searches = [(legal, BASE_POOL_SIZE)]
    searches += [(f"{legal} {query}", 175) for query in _ROLE_SEARCHES]
    searches += [
        (f"{legal} -t:land {theme.query}", theme_cards) for theme in themes[:MAX_THEME_SEARCHES]
    ]
    pool: dict[str, dict[str, Any]] = {}
    failed: list[str] = []
    for query, limit in searches:
        cards = search_cards(query, max_cards=limit)
        if cards is None:
            failed.append(query.removeprefix(legal).strip() or t("cartas mais jogadas"))
            continue
        for card in cards:
            pool.setdefault(card["name"].lower(), card)
    unpriced = [c["name"] for c in pool.values() if c["prices"]["usd"] is None]
    for name, usd in cheapest_usd(unpriced).items():
        if name in pool:
            pool[name]["prices"]["usd"] = usd
    return list(pool.values()), failed


def fetch_game_changers() -> frozenset[str]:
    """Nomes da lista oficial de Game Changers; vazio se a busca falhar."""
    cards = search_cards("is:gamechanger", max_cards=350) or []
    return frozenset(card["name"].lower() for card in cards)


def card_price(card: dict[str, Any]) -> tuple[float | None, str | None]:
    """Preço em R$ e origem ("ligamagic" ou "estimated")."""
    return resolve_brl_price(
        ligamagic_brl=fetch_ligamagic_brl(card["name"]),
        usd=(card.get("prices") or {}).get("usd"),
    )


def estimate_price(card: dict[str, Any]) -> float | None:
    return estimate_brl_from_usd((card.get("prices") or {}).get("usd"))


def _warm_prices(cards: list[dict[str, Any]]) -> None:
    """Consulta a lista inicial em paralelo; o resultado fica no cache em disco."""
    with ThreadPoolExecutor(max_workers=PRICE_WORKERS) as pool:
        list(pool.map(lambda card: fetch_ligamagic_brl(card["name"]), cards))


def format_selection(selection: Selection, commander_name: str) -> str:
    """Lista importável, com uma seção por função."""
    blocks = [f"# {t(COMMANDER_SECTION)}\n1x {commander_name}"]
    for role, title in _EXPORT_SECTIONS:
        names = sorted(c.name for c in selection.spells if c.role == role)
        if names:
            blocks.append("\n".join([f"# {t(title)}", *(f"1x {n}" for n in names)]))
    lands = [f"1x {name}" for name in sorted(c.name for c in selection.lands)]
    lands += [f"{qty}x {name}" for name, qty in selection.basics.items()]
    if lands:
        blocks.append("\n".join([f"# {t('Terrenos')}", *lands]))
    return "\n\n".join(blocks) + "\n"


_brl = i18n.money


def _notes(
    selection: Selection,
    *,
    themes: list[Theme],
    bracket: int,
    budget: float | None,
    game_changers_known: bool,
    failed_searches: list[str],
) -> list[str]:
    limit = t("sem limite") if budget is None else t("limite de {budget}", budget=_brl(budget))
    notes = [
        t("Temas lidos do comandante: {themes}.", themes=", ".join(th.name for th in themes))
        if themes
        else t(
            "Temas lidos do comandante: nenhum reconhecido, então pesou só a "
            "popularidade em Commander."
        ),
        t("Total das 99 cartas: {total} ({limit}).", total=_brl(selection.total), limit=limit),
    ]
    estimated = sum(1 for c in selection.chosen if c.source == "estimated")
    if estimated:
        notes.append(
            t(
                "{count} preços são estimativas, porque a LigaMagic não informou o valor real.",
                count=estimated,
            )
        )
    unpriced = [c.name for c in selection.chosen if c.price is None]
    if unpriced:
        notes.append(t("Sem preço, fora do total: {names}.", names=", ".join(unpriced)))
    if bracket <= 3:
        notes.append(
            t(
                "O bracket {bracket} não aceita combos infinitos de duas cartas, "
                "e isso o app não confere.",
                bracket=bracket,
            )
        )
    used = [c.name for c in selection.chosen if "game_changers" in c.flags]
    if used:
        notes.append("Game Changers: " + ", ".join(used) + ".")
    if not game_changers_known:
        notes.append(
            t("Não consegui baixar a lista de Game Changers; confira o bracket antes de jogar.")
        )
    if failed_searches:
        notes.append(
            t(
                "{count} buscas no Scryfall falharam, "
                "então a escolha saiu de um conjunto menor de cartas.",
                count=len(failed_searches),
            )
        )
    if selection.missing_spells:
        notes.append(
            t("Faltam {count} cartas para completar as 99.", count=selection.missing_spells)
        )
    return notes


def build_autopilot_deck(
    commander_name: str, bracket: int, max_budget_brl: float | None
) -> dict[str, Any]:
    """Gera as 99 cartas de um comandante. `max_budget_brl` None é sem limite."""
    name = (commander_name or "").strip()
    if not name:
        return {"ok": False, "error": t("Informe o nome do comandante.")}
    if bracket not in BRACKET_CURVES:
        return {"ok": False, "error": t("O bracket deve ser de 1 a 5.")}
    budget = None if max_budget_brl is None else float(max_budget_brl)
    if budget is not None and budget < 0:
        return {"ok": False, "error": t("O orçamento não pode ser negativo.")}

    commander = fetch_commander(name)
    if commander is None:
        return {
            "ok": False,
            "error": t("Comandante não encontrado no Scryfall: {name}", name=name),
        }
    if is_valid_commander(commander["name"]) is False:
        return {
            "ok": False,
            "error": t("{name} não pode ser comandante no formato.", name=commander["name"]),
        }

    themes = commander_themes(commander)
    pool, failed = fetch_candidate_pool(commander, themes)
    if not pool:
        return {
            "ok": False,
            "error": t("O Scryfall não devolveu cartas. Tente de novo em alguns minutos."),
        }
    game_changers = fetch_game_changers()
    selection = select_deck(
        build_candidates(
            pool,
            commander=commander,
            themes=themes,
            bracket=bracket,
            game_changers=game_changers,
            estimate=estimate_price,
        ),
        commander=commander,
        bracket=bracket,
        budget=budget,
        price_of=card_price,
        game_changers=game_changers,
        warm_prices=_warm_prices,
    )
    if selection.missing_spells > MAX_MISSING_SPELLS:
        return {
            "ok": False,
            "error": t(
                "Só achei cartas para parte do deck (faltam {count}). "
                "Tente de novo em alguns minutos.",
                count=selection.missing_spells,
            ),
        }
    if selection.over_budget:
        return {
            "ok": False,
            "error": t(
                "Não cabe em {budget}: trocando tudo pelas opções mais "
                "baratas, a lista ainda fica em {total}.",
                budget=_brl(budget or 0.0),
                total=_brl(selection.total),
            ),
        }
    return {
        "ok": True,
        "commander": commander,
        "bracket": bracket,
        "max_budget_brl": budget,
        "themes": [theme.name for theme in themes],
        "selection": selection,
        "total_brl": selection.total,
        "export": format_selection(selection, commander["name"]),
        "notes": _notes(
            selection,
            themes=themes,
            bracket=bracket,
            budget=budget,
            game_changers_known=bool(game_changers)
            or any("game_changers" in c.flags for c in selection.chosen),
            failed_searches=failed,
        ),
    }


def price_source(sources: Iterable[str | None]) -> str | None:
    """Origem comum de vários preços; "mixed" quando há mais de uma."""
    found = {source for source in sources if source}
    return found.pop() if len(found) == 1 else ("mixed" if found else None)


def lookup_card_prices(card_names: list[str]) -> list[dict[str, Any]]:
    """Precifica cartas em BRL: LigaMagic, senão USD Scryfall × dólar do dia.

    A resposta ao LLM/UI fica só em R$ (sem campo USD). Fonte interna
    `estimated` = conversão pelo dólar — não mencionar dólar ao jogador.
    """
    names = [n for n in card_names or [] if isinstance(n, str)]
    prefetch_cards(names)
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw_name in names:
        query = raw_name.strip()
        if not query or query.lower() in seen:
            continue
        seen.add(query.lower())
        info = fetch_card_market_info(query)
        if info is None:
            results.append(
                {
                    "query": query,
                    "name": query,
                    "mana_cost": "",
                    "brl": None,
                    "price": None,
                    "currency": "BRL",
                    "source": None,
                    "found": False,
                }
            )
            continue

        liga = fetch_ligamagic_brl(info["name"])
        brl, source = resolve_brl_price(ligamagic_brl=liga, usd=info.get("usd"))
        found = brl is not None
        results.append(
            {
                "query": query,
                "name": info["name"],
                "mana_cost": info.get("mana_cost", ""),
                "brl": brl,
                "price": brl,
                "currency": "BRL",
                "source": source if found else None,
                "found": found,
            }
        )
    return results


def summarize_package_budget(
    card_names: list[str], max_budget_brl: float | None = None
) -> dict[str, Any]:
    """Soma preços do pacote em R$ (LigaMagic) e valida orçamento."""
    priced = lookup_card_prices(card_names)
    total_brl = 0.0
    missing: list[str] = []
    priced_cards: list[dict[str, Any]] = []
    for item in priced:
        if not item["found"] or item.get("price") is None:
            missing.append(item["name"])
            continue
        priced_cards.append(item)
        total_brl += float(item["price"])

    budget: float | None
    if max_budget_brl is None:
        budget = None
        within = True
    else:
        try:
            budget = float(max_budget_brl)
        except (TypeError, ValueError):
            budget = None
            within = True
        else:
            within = total_brl <= budget + 1e-9

    return {
        "total": round(total_brl, 2),
        "currency": "BRL",
        "total_brl": round(total_brl, 2),
        "max_budget_brl": budget,
        "max_budget": budget,
        "within_budget": within,
        "missing": missing,
        "cards": priced_cards,
        "card_count_priced": len(priced_cards),
        "priced_brl": len(priced_cards),
        "price_source": price_source(item.get("source") for item in priced_cards),
    }


def run_deckbuilder_tool(name: str, args: dict[str, Any]) -> str:
    """Dispatcher de tools: executa e serializa o resultado em JSON."""
    try:
        if name == "lookup_card":
            card_name = args.get("card_name") or args.get("name") or ""
            payload = lookup_card(str(card_name))
            return json.dumps(payload, ensure_ascii=False)
        if name == "lookup_card_rulings":
            names = args.get("card_names") or []
            if not isinstance(names, list):
                names = [str(names)]
            return json.dumps(
                lookup_card_rulings([str(n) for n in names]), ensure_ascii=False
            )
        if name == "lookup_card_prices":
            names = args.get("card_names") or []
            if not isinstance(names, list):
                names = [str(names)]
            payload = lookup_card_prices([str(n) for n in names])
            return json.dumps(payload, ensure_ascii=False)
        if name == "summarize_package_budget":
            names = args.get("card_names") or []
            if not isinstance(names, list):
                names = [str(names)]
            # Aceita max_budget_brl; alias legado max_budget_usd (mesmo valor em R$).
            max_budget = args.get("max_budget_brl", args.get("max_budget_usd", None))
            payload = summarize_package_budget(
                [str(n) for n in names], max_budget_brl=max_budget
            )
            return json.dumps(payload, ensure_ascii=False)
        return json.dumps({"error": f"Tool desconhecida: {name}"}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"error": str(exc)}, ensure_ascii=False)
