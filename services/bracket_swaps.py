"""Trocas que levam um deck pronto a outro bracket. Determinístico e sem rede.

Descer tira só o que o bracket não aceita e repõe na mesma função. Subir troca
as cartas mais fracas de cada função por Game Changers e cartas mais fortes.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field

from .card_roles import LAND
from .deck_brackets import BRACKETS, flag_limits
from .deck_selection import (
    Candidate,
    DeckBuilder,
    PriceLookup,
    basic_lands,
)
from .deck_composition import SPELL_ROLE_FILL_ORDER
from .spellbook import Combo, front_name

MAX_UPGRADES = 10
MIN_UPGRADE_GAIN = 0.15
# Subir tem de alcançar as Game Changers que o bracket permite, já a partir do 3.
UPGRADE_GAME_CHANGER_BONUS = 0.4
# Fortes só com o deck montado em volta; o app não as sugere sozinho.
NEEDS_BUILD_AROUND = frozenset(
    name.lower()
    for name in (
        "Ad Nauseam", "Bolas's Citadel", "Demonic Consultation", "Displacer Kitten",
        "Entomb", "Field of the Dead", "Gifts Ungiven", "Glacial Chasm", "Humility",
        "Intuition", "Lion's Eye Diamond", "Mishra's Workshop", "Mox Amber", "Mox Opal",
        "Natural Order", "Serra's Sanctum", "Survival of the Fittest", "Tainted Pact",
        "Thassa's Oracle", "The Tabernacle at Pendrell Vale", "Underworld Breach",
    )
)

_FLAG_ORDER = ("land_denial", "fast_mana", "game_changers", "extra_turns")
_FLAG_LABELS = {
    "land_denial": "destruição ou trava de terrenos",
    "fast_mana": "mana rápida",
    "game_changers": "Game Changer",
    "extra_turns": "turno extra",
}


def _cut_text(flag: str, bracket: int) -> str:
    limit = flag_limits(bracket)[flag]
    return _FLAG_LABELS[flag] + (f", o limite é {limit}" if limit else "")


def _limit_text(flag: str, bracket: int) -> str:
    limit = flag_limits(bracket)[flag]
    allowed = f"aceita até {limit}" if limit else "não aceita"
    return f"{_FLAG_LABELS[flag]}, o Bracket {bracket} {allowed}"


@dataclass
class DeckFacts:
    """O que da lista conta para o bracket. O comandante conta, mas não sai."""

    commanders: list[Candidate]
    cards: list[Candidate]
    combos: tuple[Combo, ...] = ()

    @property
    def everything(self) -> list[Candidate]:
        return [*self.commanders, *self.cards]

    def with_flag(self, flag: str) -> list[Candidate]:
        return [c for c in self.everything if flag in c.flags]

    @property
    def sure_combos(self) -> list[Combo]:
        return [c for c in self.combos if c.certain]


def problems(facts: DeckFacts, bracket: int) -> list[str]:
    """Por que a lista não cabe no bracket; vazio quando cabe."""
    found = []
    for flag, limit in flag_limits(bracket).items():
        names = [c.name for c in facts.with_flag(flag)]
        if len(names) > limit:
            found.append(f"{_limit_text(flag, bracket)}: {', '.join(names)}")
    if facts.sure_combos and not BRACKETS[bracket].two_card_combos:
        pairs = "; ".join(" + ".join(c.cards) for c in facts.sure_combos)
        found.append(f"combo de duas cartas, o Bracket {bracket} não aceita: {pairs}")
    return found


def lowest_bracket(facts: DeckFacts) -> int:
    """Menor bracket que aceita a lista. O 1 e o 2 têm os mesmos limites."""
    return next(b for b in sorted(BRACKETS) if not problems(facts, b))


def cards_to_cut(facts: DeckFacts, bracket: int) -> dict[str, str]:
    """Nome -> motivo. Entre cartas equivalentes, sai a de menor nota."""
    limits = flag_limits(bracket)
    cuts: dict[str, str] = {}
    for flag in _FLAG_ORDER:
        fixed = sum(flag in c.flags for c in facts.commanders)
        inside = [c for c in facts.cards if flag in c.flags and c.name not in cuts]
        inside.sort(key=lambda c: (c.value, c.name))
        for card in inside[: max(0, len(inside) + fixed - limits[flag])]:
            cuts[card.name] = _cut_text(flag, bracket)
    if BRACKETS[bracket].two_card_combos:
        return cuts

    by_key = {front_name(c.name): c for c in facts.cards}
    gone = {front_name(name) for name in cuts}
    pending = [c for c in facts.sure_combos if not gone & {front_name(n) for n in c.cards}]
    while pending:
        # Primeiro a peça que desmonta mais combos de uma vez.
        uses = Counter(
            key for combo in pending for key in map(front_name, combo.cards) if key in by_key
        )
        if not uses:
            break
        piece = min(uses, key=lambda k: (-uses[k], by_key[k].value, k))
        partners = [
            name
            for combo in pending
            if piece in map(front_name, combo.cards)
            for name in combo.cards
            if front_name(name) != piece
        ]
        reason = "combo de duas cartas"
        if partners:
            reason += f" com {' e '.join(partners[:2])}"
        cuts[by_key[piece].name] = reason
        pending = [c for c in pending if piece not in map(front_name, c.cards)]
    return cuts


@dataclass
class Swap:
    out: Candidate
    # Nome e carta que entra; terreno básico entra sem `Candidate`.
    name: str
    into: Candidate | None


@dataclass
class Plan:
    swaps: list[Swap] = field(default_factory=list)
    cut_reasons: dict[str, str] = field(default_factory=dict)
    unfilled: list[Candidate] = field(default_factory=list)
    over_budget: bool = False

    @property
    def incoming(self) -> list[Candidate]:
        return [s.into for s in self.swaps if s.into is not None]

    @property
    def total(self) -> float:
        return round(sum(c.price or 0.0 for c in self.incoming), 2)


def _own(card: Candidate) -> Candidate:
    """Quem já está no deck não custa nada para ficar."""
    card.price, card.source, card.priced = 0.0, None, True
    return card


def _pair(outs: list[Candidate], ins: list[Candidate], basics: dict[str, int]) -> Plan:
    """Junta cada saída com uma entrada, de preferência da mesma função."""
    plan = Plan()
    waiting = list(ins)
    leftover = []
    for out in outs:
        match = next((c for c in waiting if c.role == out.role), None)
        if match is None:
            leftover.append(out)
            continue
        waiting.remove(match)
        plan.swaps.append(Swap(out, match.name, match))
    spare = [name for name, qty in basics.items() for _ in range(qty)]
    for out in leftover:
        if waiting:
            card = waiting.pop(0)
            plan.swaps.append(Swap(out, card.name, card))
        elif spare:
            plan.swaps.append(Swap(out, spare.pop(0), None))
        else:
            plan.unfilled.append(out)
    return plan


def _builder(
    facts: DeckFacts,
    pool: Iterable[Candidate],
    bracket: int,
    identity: set[str],
    price_of: PriceLookup,
) -> DeckBuilder:
    flags = [flag for c in facts.commanders for flag in c.flags]
    builder = DeckBuilder(list(pool), bracket, identity, price_of, frozenset(flags))
    # frozenset conta uma vez só; dois parceiros podem somar.
    builder.flags = Counter(flags)
    return builder


def plan_descent(
    facts: DeckFacts,
    pool: list[Candidate],
    *,
    bracket: int,
    identity: set[str],
    budget: float | None,
    price_of: PriceLookup,
    banned: frozenset[str] = frozenset(),
) -> Plan:
    """Tira o que o bracket não aceita e repõe com cartas sem restrição."""
    cuts = cards_to_cut(facts, bracket)
    outs = [c for c in facts.cards if c.name in cuts]
    present = {c.name for c in facts.everything} | banned
    builder = _builder(
        facts,
        (c for c in pool if not c.flags and c.name not in present),
        bracket,
        identity,
        price_of,
    )
    for card in facts.cards:
        if card.name not in cuts:
            builder.add(_own(card))
    kept = set(builder.names)
    for out in outs:
        if builder.fill((out.role,), 1) and out.role != LAND:
            builder.fill(SPELL_ROLE_FILL_ORDER, 1)
    for card in builder.chosen:
        builder.price(card)
    fits = budget is None or builder.fit_budget(budget)

    ins = [c for c in builder.chosen if c.name not in kept]
    spells = [c for c in builder.chosen if c.role != LAND]
    missing_lands = sum(c.role == LAND for c in outs) - sum(c.role == LAND for c in ins)
    plan = _pair(outs, ins, basic_lands(spells, identity, missing_lands))
    plan.cut_reasons = {c.name: cuts[c.name] for c in outs}
    plan.over_budget = not fits
    return plan


def plan_climb(
    facts: DeckFacts,
    pool: list[Candidate],
    *,
    bracket: int,
    identity: set[str],
    budget: float | None,
    price_of: PriceLookup,
    locked: frozenset[str] = frozenset(),
    banned: frozenset[str] = frozenset(),
) -> Plan:
    """Até `MAX_UPGRADES` trocas pelo maior ganho de nota, dentro da função.

    `locked` são cartas do jogador que não saem, como peças de combo.
    """
    present = {c.name for c in facts.everything} | banned
    fresh = [
        c
        for c in pool
        if c.name not in present
        and "land_denial" not in c.flags
        and c.name.lower() not in NEEDS_BUILD_AROUND
    ]
    owned = [_own(c) for c in facts.cards]
    # As do jogador também são opção: se o dinheiro acabar, a original volta.
    builder = _builder(facts, [*fresh, *owned], bracket, identity, price_of)
    for card in owned:
        builder.add(card)
    original = set(builder.names)
    removable = [c for c in owned if c.name not in locked and not c.flags]

    for _ in range(MAX_UPGRADES):
        options = (
            (builder.gain(new, old), new, old)
            for old in removable
            if old.name in builder.names
            for new in builder.by_role.get(old.role, [])
            if new.name not in original and builder.allowed(new, old)
        )
        best = max(options, key=lambda o: (o[0], o[1].name, o[2].name), default=None)
        if best is None or best[0] < MIN_UPGRADE_GAIN:
            break
        builder.remove(best[2])
        builder.add(best[1])
    for card in builder.chosen:
        builder.price(card)
    fits = budget is None or builder.fit_budget(budget)

    outs = [c for c in owned if c.name not in builder.names]
    ins = [c for c in builder.chosen if c.name not in original]
    outs.sort(key=lambda c: (c.value, c.name))
    ins.sort(key=lambda c: (-c.value, c.name))
    lands_short = sum(c.role == LAND for c in outs) - sum(c.role == LAND for c in ins)
    spells = [c for c in builder.chosen if c.role != LAND]
    plan = _pair(outs, ins, basic_lands(spells, identity, lands_short))
    plan.over_budget = not fits
    return plan
