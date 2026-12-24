"""Muda o bracket de um deck pronto e explica cada troca, sem usar a IA.

Junta as fontes (Scryfall, Commander Spellbook, preços) e escreve a resposta.
A escolha das trocas fica em `bracket_swaps`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .bracket_swaps import (
    UPGRADE_GAME_CHANGER_BONUS,
    MAX_PACE_SWAPS,
    PACE_REASON,
    DeckFacts,
    Plan,
    Swap,
    card_problems,
    lowest_bracket,
    plan_climb,
    plan_descent,
    problems,
    turn_text,
)
from .card_preview import format_brl_label
from .card_roles import BOARD_WIPE, DRAW, LAND, RAMP, REMOVAL, SYNERGY
from .deck_brackets import BRACKETS, PERMANENT_FAST_MANA, bracket_flags
from .deck_engine import card_price, estimate_price, fetch_candidate_pool, fetch_game_changers
from .deck_selection import build_candidates, is_basic_land, popularity, score_card
from .deck_speed import BORDER, SPEED_BANDS, estimate_win_turn
from .deck_themes import Theme, commander_themes, synergy_score
from .decklist_parse import (
    COMMANDER_SECTION,
    CUTS_SECTION,
    ENTRIES_SECTION,
    parse_pasted_sections,
)
from .i18n import mark, t
from .scryfall_api import cheapest_usd, fetch_pool_card, prefetch_cards
from .spellbook import DeckReport, classify_deck, front_name

# Uma carta nova pode fechar combo com o resto da lista; aí ela é vetada e a
# escolha recomeça.
MAX_ROUNDS = 3
MANY_SWAPS = 30
THEME_CARDS = 175
SLOW_THEME_CARDS = 700
SPELLBOOK_LINK = "commanderspellbook.com"

# As linhas de troca da resposta; a tela as reconhece para mostrar as imagens.
# Nos dois idiomas: a conversa fica no idioma em que foi escrita.
SWAP_LINE = re.compile(
    r"^- (?:Sai|Out) \*\*\[\[(?P<out>.+?)\]\]\*\*(?: \((?P<why_out>.*?)\))?"
    r", (?:entra|in) \*\*(?P<into>.+?)\*\*(?: \((?P<why_in>.*)\))?$"
)

_ROLE_LABELS = {
    RAMP: mark("ramp"), DRAW: mark("compra"), REMOVAL: mark("remoção"),
    BOARD_WIPE: mark("limpeza de mesa"), SYNERGY: mark("sinergia"), LAND: mark("terreno"),
}


@dataclass
class _Deck:
    """Lista resolvida no Scryfall."""

    commander: dict[str, Any]
    commander_cards: list[dict[str, Any]]
    cards: list[dict[str, Any]]
    # Oficial em inglês, por nome colado em minúsculas.
    names: dict[str, str]
    missing: list[str]
    # Mais de uma cópia: o app não mexe.
    quantities: dict[str, int]
    # Total da lista e quanto disso são básicos.
    size: int
    basics: int
    themes: list[Theme] = field(default_factory=list)

    @property
    def repeated(self) -> frozenset[str]:
        return frozenset(name for name, qty in self.quantities.items() if qty > 1)

    @property
    def identity(self) -> set[str]:
        return {c.upper() for c in self.commander["color_identity"]}


def _read_deck(text: str, commander_name: str) -> _Deck | str:
    """Resolve a lista; devolve a mensagem de erro quando não dá."""
    sections = parse_pasted_sections(text)
    if not sections:
        return t("Não achei nenhuma carta na lista.")
    asked = [name for section, _qty, name in sections if section == COMMANDER_SECTION]
    if not asked:
        asked = [name.strip() for name in commander_name.split(" + ") if name.strip()]
    if not asked:
        return t("Informe o comandante: ele define as cores e conta para o bracket.")

    prefetch_cards([*asked, *(name for _section, _qty, name in sections)])
    leaders = [fetch_pool_card(name) for name in asked]
    lost = [name for name, card in zip(asked, leaders) if card is None]
    if lost:
        return t("Comandante não encontrado no Scryfall: {name}", name=", ".join(lost))
    leader_names = {card["name"] for card in leaders}

    cards: dict[str, dict[str, Any]] = {}
    quantities: dict[str, int] = {}
    names: dict[str, str] = {}
    missing: list[str] = []
    size = 0
    for _section, qty, name in sections:
        size += qty
        card = fetch_pool_card(name)
        if card is None:
            missing.append(name)
            continue
        names[name.lower()] = card["name"]
        if card["name"] in leader_names:
            continue
        cards.setdefault(card["name"], card)
        quantities[card["name"]] = quantities.get(card["name"], 0) + qty
    listed = set(names.values())
    size += sum(name not in listed for name in leader_names)
    if not cards:
        return t("Nenhuma carta da lista foi reconhecida no Scryfall.")

    commander = {
        "name": " + ".join(card["name"] for card in leaders),
        "color_identity": sorted({c for card in leaders for c in card["color_identity"]}),
        "type_line": leaders[0]["type_line"],
        "oracle_text": "\n".join(card["oracle_text"] for card in leaders),
    }
    themes: dict[str, Theme] = {}
    for card in leaders:
        for theme in commander_themes(card):
            themes.setdefault(theme.key, theme)
    return _Deck(
        commander=commander,
        commander_cards=leaders,
        cards=[c for c in cards.values() if not is_basic_land(c)],
        names=names,
        missing=missing,
        quantities=quantities,
        size=size,
        basics=sum(quantities[c["name"]] for c in cards.values() if is_basic_land(c)),
        themes=list(themes.values()),
    )


# O estimador só precisa saber que o básico é um terreno que entra desvirado.
_BASIC = {"name": "Básico", "type_line": "Basic Land", "oracle_text": "", "cmc": 0.0}


def _win_turn(deck: _Deck, cards: list[dict[str, Any]], report: DeckReport | None) -> float:
    """Turno em que a lista ameaça vencer. Vaga aberta pelas trocas vira básico."""
    entries = [(card, deck.quantities.get(card["name"], 1)) for card in cards]
    slots = deck.basics + sum(deck.quantities[c["name"]] for c in deck.cards)
    entries.append((_BASIC, max(0, slots - sum(qty for _card, qty in entries))))
    by_key = {front_name(c["name"]): c["name"] for c in (*cards, *deck.commander_cards)}
    combos = [
        [by_key[front_name(name)] for name in combo.cards]
        for combo in (report.combos if report is not None else ())
        if combo.certain and all(front_name(name) in by_key for name in combo.cards)
    ]
    return estimate_win_turn(entries, deck.commander_cards, combos)


def _facts(
    deck: _Deck,
    cards: list[dict[str, Any]],
    game_changers: frozenset[str],
    report: DeckReport | None,
) -> DeckFacts:
    def scored(card: dict[str, Any]):
        flags = bracket_flags(card, game_changers)
        if report is not None:
            extra = report.flags.get(front_name(card["name"]), frozenset())
            if "Planeswalker" in (card.get("type_line") or ""):
                # O Spellbook conta a última habilidade; ela não é o plano do deck.
                extra -= {"land_denial"}
            flags |= extra
        return score_card(
            card,
            identity=deck.identity,
            themes=deck.themes,
            flags=flags,
            bonus=UPGRADE_GAME_CHANGER_BONUS,
        )

    return DeckFacts(
        commanders=[scored(c) for c in deck.commander_cards],
        cards=[scored(c) for c in cards],
        combos=report.combos if report is not None else (),
        turn=_win_turn(deck, cards, report),
    )


def _classify(deck: _Deck, cards: list[dict[str, Any]]) -> DeckReport | None:
    return classify_deck([c["name"] for c in deck.commander_cards], [c["name"] for c in cards])


def _add_restricted(pool: list[dict[str, Any]], game_changers: frozenset[str]) -> None:
    """Junta as cartas que definem os brackets altos; a busca só traz as populares."""
    known = {card["name"].lower() for card in pool}
    names = sorted((game_changers | PERMANENT_FAST_MANA) - known)
    prefetch_cards(names)
    cards = [card for name in names if (card := fetch_pool_card(name)) is not None]
    prices = cheapest_usd([c["name"] for c in cards if c["prices"]["usd"] is None])
    for card in cards:
        usd = prices.get(card["name"].lower(), card["prices"]["usd"])
        pool.append({**card, "prices": {**card["prices"], "usd": usd}})


def _cards_after(deck: _Deck, plan: Plan) -> list[dict[str, Any]]:
    gone = {swap.out.name for swap in plan.swaps} | {c.name for c in plan.unfilled}
    return [c for c in deck.cards if c["name"] not in gone] + [c.card for c in plan.incoming]


def _entry_reason(swap: Swap, themes: list[Theme]) -> str:
    """Por que a carta nova entra, comparada com a que sai."""
    new, old = swap.into, swap.out
    if new is None:
        return t("terreno básico")
    reasons = []
    if "game_changers" in new.flags:
        reasons.append("Game Changer")
    if "fast_mana" in new.flags:
        reasons.append(t("mana rápida"))
    if synergy_score(new.card, themes) > synergy_score(old.card, themes):
        theme = next(th for th in themes if synergy_score(new.card, [th]))
        reasons.append(t("combina com {theme}", theme=theme.name))
    new_cost, old_cost = int(new.card["cmc"]), int(old.card["cmc"])
    if LAND not in (new.role, old.role) and new_cost < old_cost:
        reasons.append(t("custa {new} em vez de {old}", new=new_cost, old=old_cost))
    if popularity(new.card) > popularity(old.card):
        reasons.append(t("mais jogada em Commander"))
    if new.role == LAND and len(new.card["deck_colors"]) > len(old.card.get("deck_colors") or []):
        reasons.append(t("dá mais cores do deck"))
    return ", ".join([t(_ROLE_LABELS[new.role]), *reasons])


def _shown_reason(reason: str | None) -> str:
    if reason == PACE_REASON:
        return t(PACE_REASON)
    return reason or t("sem substituta")


def _headline(before: int, after: int, target: int, plan: Plan | None) -> str:
    if plan is None:
        if before > target:
            return t("**Não dá para chegar ao Bracket {target} trocando cartas.**", target=target)
        return t("**A lista já é Bracket {target}, nada precisa mudar.**", target=target)
    if plan.blocked:
        return t(
            "**Não subi para o Bracket {target}: {reason}.**", target=target, reason=plan.blocked
        )
    count = len(plan.swaps) + len(plan.unfilled)
    swaps = t("1 troca") if count == 1 else t("{count} trocas", count=count)
    if after > target:
        closest = (
            t("O mais perto é o {bracket}, com {swaps}", bracket=after, swaps=swaps)
            if after < before
            else t(
                "Com {swaps} fica mais perto, mas ainda no {bracket}", bracket=after, swaps=swaps
            )
        )
        return t(
            "**Não dá para chegar ao Bracket {target} trocando cartas. {closest}.**",
            target=target,
            closest=closest,
        )
    return f"**Bracket {before} → {target}: {swaps}.**"


def _pace_line(before: DeckFacts, after: DeckFacts) -> str:
    line = t(
        "⏱️ Ritmo estimado: ameaça vencer por volta do turno {turn}", turn=turn_text(before.turn)
    )
    if after.turn != before.turn:
        line += f" → {turn_text(after.turn)}"
    return f"{line}."


def _pace_notes(after: DeckFacts, target: int) -> list[str]:
    """Quando o ritmo está na divisa, ou fica atrás do bracket das cartas."""
    notes = []
    near = next((s for s, _band in SPEED_BANDS if abs(after.turn - s) <= BORDER), None)
    if near is not None:
        notes.append(
            t(
                "O ritmo ficou perto da divisa, que é no turno {turn}: "
                "a mesa pode ler para um lado ou para o outro.",
                turn=turn_text(near),
            )
        )
    slowest = next((s for s, band in SPEED_BANDS if band == target - 1), None)
    if slowest is not None and after.turn >= slowest:
        notes.append(
            t(
                "O que põe a lista no Bracket {target} são as cartas; pelo ritmo ela ainda é "
                "mais lenta que a média dele.",
                target=target,
            )
        )
    return notes


def _table_note(target: int) -> str:
    turns = BRACKETS[target].turns
    pace = (
        t(
            "no Bracket {target} a Wizards espera uns {turns} turnos antes de alguém perder",
            target=target,
            turns=turns,
        )
        if turns
        else t("no Bracket {target} vale tudo, inclusive cEDH", target=target)
    )
    return t(
        "O turno é uma estimativa por partidas simuladas sem adversário, no método que o "
        "commanderbracket.app descreve; {pace}. A intenção do deck só a mesa conhece.",
        pace=pace,
    )


def _money_notes(plan: Plan, budget: float | None) -> list[str]:
    incoming = plan.incoming
    if not incoming:
        return []
    estimated = any(c.source == "estimated" for c in incoming)
    note = t("Cartas novas: {total}", total=format_brl_label(plan.total))
    if estimated:
        note += " " + t("(estimativa)")
    if plan.over_budget:
        note = t(
            "⚠️ {note}. Passa do seu limite de {budget}, "
            "mesmo com as opções mais baratas que achei",
            note=note,
            budget=format_brl_label(budget or 0.0),
        )
    notes = [f"{note}."]
    unpriced = [c.name for c in incoming if c.price is None]
    if unpriced:
        notes.append(t("Sem preço, fora do total: {names}.", names=", ".join(unpriced)))
    return notes


def _format_answer(
    deck: _Deck,
    *,
    target: int,
    before: DeckFacts,
    after: DeckFacts,
    plan: Plan | None,
    budget: float | None,
    combos_checked: bool,
    after_checked: bool,
    game_changers_known: bool,
    failed_searches: list[str],
) -> str:
    start, end = lowest_bracket(before), lowest_bracket(after)
    parts = [_headline(start, end, target, plan)]
    parts.append(_pace_line(before, after))
    if start > 2 or start > target:
        why = "\n".join(f"- {line}" for line in problems(before, start - 1))
        parts.append(t("Hoje a lista é Bracket {bracket}:", bracket=start) + f"\n{why}")

    if plan is not None and not plan.blocked:
        lines, slower = [], []
        for swap in plan.swaps:
            reason = plan.cut_reasons.get(swap.out.name)
            # Entre colchetes a tela mostra a arte, mesmo de carta fora do deck.
            leaves = t("- Sai **[[{name}]]**", name=swap.out.name)
            enters = t("entra **{name}**", name=swap.name)
            if reason == PACE_REASON:
                slower.append(f"{leaves}, {enters}")
                continue
            if reason:
                leaves += f" ({reason})"
            lines.append(f"{leaves}, {enters} ({_entry_reason(swap, deck.themes)})")
        lines += [
            t("- Sai **[[{name}]]**", name=c.name)
            + f" ({_shown_reason(plan.cut_reasons.get(c.name))}), "
            + t("sem substituta: escolha uma")
            for c in plan.unfilled
        ]
        if lines:
            parts.append("\n".join([t("Trocas:"), *lines]))
        if slower:
            title = t(
                "Trocas de ritmo, saem as que aceleram e entram cartas mais lentas do tema:"
            )
            parts.append("\n".join([title, *slower]))

    notes = []
    if end > target:
        notes += [
            t("⚠️ Continua fora: {problem}.", problem=line) for line in problems(after, target)
        ]
        if card_problems(DeckFacts(after.commanders, []), target):
            notes.append(t("O comandante também conta para o bracket, e ele não sai da lista."))
        if after.turn is not None and not card_problems(after, target):
            notes.append(
                t(
                    "Nem {count} trocas deixariam o deck lento o bastante; "
                    "aí é outro deck, não um ajuste.",
                    count=MAX_PACE_SWAPS,
                )
            )
    elif plan is not None and not plan.blocked:
        notes += _pace_notes(after, target)
    if plan is not None and len(plan.swaps) >= MANY_SWAPS:
        notes.append(
            t(
                "São {count} trocas: talvez compense gerar um deck novo no Bracket {target}.",
                count=len(plan.swaps),
                target=target,
            )
        )
    if plan is not None:
        notes += _money_notes(plan, budget)
    doubtful = [" + ".join(c.cards) for c in after.combos if not c.certain]
    if doubtful and target <= 3:
        notes.append(
            t(
                "❓ Talvez a mesa conte como combo de duas cartas: {combos}.",
                combos="; ".join(doubtful[:5]),
            )
        )
    if not combos_checked:
        notes.append(
            t("❓ O Commander Spellbook não respondeu, então não conferi combos de duas cartas.")
        )
    elif not after_checked:
        notes.append(
            t(
                "❓ O Commander Spellbook parou de responder: "
                "não conferi se as cartas novas formam combo."
            )
        )
    else:
        notes.append(
            t("Combos conferidos no Commander Spellbook ({link}).", link=SPELLBOOK_LINK)
        )
    if not game_changers_known:
        notes.append(
            t("❓ Não consegui baixar a lista de Game Changers; confira antes de jogar.")
        )
    if deck.missing:
        notes.append(
            t("❓ Não reconheci e não avaliei: {names}.", names=", ".join(deck.missing))
        )
    if failed_searches:
        notes.append(
            t(
                "{count} buscas no Scryfall falharam, então escolhi entre menos cartas.",
                count=len(failed_searches),
            )
        )
    if deck.size != 100:
        notes.append(
            t(
                "A lista tem {count} cartas, contando o comandante; o formato pede 100.",
                count=deck.size,
            )
        )
    notes.append(_table_note(target))
    parts.append("\n".join([t("Vale saber:"), *(f"- {note}" for note in notes)]))

    if plan is not None and not plan.blocked:
        cuts = [s.out.name for s in plan.swaps] + [c.name for c in plan.unfilled]
        entries: dict[str, int] = {}
        for swap in plan.swaps:
            entries[swap.name] = entries.get(swap.name, 0) + 1
        parts.append("\n".join([f"# {t(CUTS_SECTION)}", *(f"1x {name}" for name in cuts)]))
        if entries:
            parts.append(
                "\n".join(
                    [
                        f"# {t(ENTRIES_SECTION)}",
                        *(f"{qty}x {name}" for name, qty in entries.items()),
                    ]
                )
            )
    return "\n\n".join(parts)


def change_bracket(
    deck_text: str, target: int, *, commander_name: str = "", budget: float | None = None
) -> dict[str, Any]:
    """Trocas para a lista caber (ou chegar) no bracket pedido.

    `budget` vale só para as cartas que entram; None é sem limite.
    """
    if target not in BRACKETS:
        return {"ok": False, "error": t("O bracket deve ser de 1 a 5.")}
    deck = _read_deck(deck_text, commander_name)
    if isinstance(deck, str):
        return {"ok": False, "error": deck}

    game_changers = fetch_game_changers()
    report = _classify(deck, deck.cards)
    before = after = _facts(deck, deck.cards, game_changers, report)
    start = lowest_bracket(before)
    descending = start > target
    plan: Plan | None = None
    after_report = report
    failed: list[str] = []

    if start != target:
        # As mais jogadas de cada tema são rápidas demais para o Bracket 1.
        depth = SLOW_THEME_CARDS if target == 1 else THEME_CARDS
        pool, failed = fetch_candidate_pool(deck.commander, deck.themes, theme_cards=depth)
        if not pool:
            return {
                "ok": False,
                "error": t("O Scryfall não devolveu cartas. Tente de novo em alguns minutos."),
            }
        if not descending and target >= 3:
            _add_restricted(pool, game_changers)
        candidates = build_candidates(
            pool,
            commander=deck.commander,
            themes=deck.themes,
            bracket=target,
            game_changers=game_changers,
            estimate=estimate_price,
            game_changer_bonus=UPGRADE_GAME_CHANGER_BONUS,
        )
        combo_pieces = {front_name(n) for combo in before.combos for n in combo.cards}
        locked = deck.repeated | {
            c["name"] for c in deck.cards if front_name(c["name"]) in combo_pieces
        }
        known = set(before.combos)
        banned: frozenset[str] = frozenset()
        for _ in range(MAX_ROUNDS):
            shared: dict[str, Any] = {
                "bracket": target,
                "identity": deck.identity,
                "budget": budget,
                "price_of": card_price,
                "banned": banned,
                "turn_of": lambda chosen: _win_turn(deck, [c.card for c in chosen], report),
            }
            # Fatos novos a cada rodada: planejar mexe no preço das cartas.
            facts = _facts(deck, deck.cards, game_changers, report)
            plan = (
                plan_descent(
                    facts, candidates, themes=deck.themes, locked=deck.repeated, **shared
                )
                if descending
                else plan_climb(facts, candidates, locked=locked, **shared)
            )
            if plan.blocked:
                break
            cards = _cards_after(deck, plan)
            after_report = _classify(deck, cards) if report is not None else None
            after = _facts(deck, cards, game_changers, after_report)
            if lowest_bracket(after) <= target:
                break
            # Só dá para vetar o que entrou; o resto já era do deck.
            fresh = {front_name(c.name): c.name for c in plan.incoming}
            culprits = {
                fresh[key]
                for combo in after.sure_combos
                if combo not in known
                for key in map(front_name, combo.cards)
                if key in fresh
            }
            culprits |= {
                c.name
                for c in after.cards
                if front_name(c.name) in fresh
                and c.flags - next(i.flags for i in plan.incoming if i.name == c.name)
            }
            if not culprits:
                break
            banned |= culprits
        if plan is not None and not (plan.swaps or plan.unfilled or plan.blocked):
            plan = None

    return {
        "ok": True,
        "commanders": [c["name"] for c in deck.commander_cards],
        "names": deck.names,
        "before": start,
        "after": lowest_bracket(after),
        "plan": plan,
        "answer": _format_answer(
            deck,
            target=target,
            before=before,
            after=after,
            plan=plan,
            budget=budget,
            combos_checked=report is not None,
            after_checked=after_report is not None,
            game_changers_known=bool(game_changers),
            failed_searches=failed,
        ),
    }
