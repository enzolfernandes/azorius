"""Trocas que levam um deck pronto a outro bracket. Determinístico e sem rede.

O bracket de uma lista é o maior entre o que as cartas pedem e o que o ritmo
pede (`deck_speed`). Descer tira o que o bracket não aceita e, se o deck ainda
for rápido demais, troca as cartas mais rápidas por outras do tema. Subir
primeiro garante o que faz a lista ser do bracket pedido e só depois melhora o
resto; se não der para chegar lá, não propõe troca nenhuma.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from .card_preview import format_brl_label
from .card_roles import LAND, RAMP, SYNERGY
from .deck_brackets import BRACKETS, flag_limits
from . import i18n
from .i18n import mark, t
from .deck_selection import (
    Candidate,
    DeckBuilder,
    PriceLookup,
    basic_lands,
)
from .deck_composition import SPELL_ROLE_FILL_ORDER
from .deck_speed import SPEED_BANDS, THREAT, TUTOR, pace, read_card, speed_bracket
from .deck_themes import Theme, synergy_score
from .spellbook import Combo, front_name

MAX_UPGRADES = 10
MIN_UPGRADE_GAIN = 0.15
# Trocas só de ritmo, sem carta vetada: teto e ganho mínimo de cada uma.
MAX_PACE_SWAPS = 45
MIN_PACE_DROP = 0.05
MAX_PACE_COST = 6
# Quanto preservar a cara do deck; só cede se com o peso maior não chegar lá.
BOND_WEIGHTS = (0.6, 0.4, 0.2, 0.0)
MIN_RAMP = 4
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

# Marca os cortes de ritmo; quem mostra o motivo chama `t()`.
PACE_REASON = mark("acelera demais o deck")
# Turno estimado de uma lista de cartas (sem o comandante e sem os básicos).
TurnLookup = Callable[[list[Candidate]], float]

_FLAG_ORDER = ("land_denial", "fast_mana", "game_changers", "extra_turns")
_FLAG_LABELS = {
    "land_denial": mark("destruição ou trava de terrenos"),
    "fast_mana": mark("mana rápida"),
    "game_changers": "Game Changer",
    "extra_turns": mark("turno extra"),
}


def _cut_text(flag: str, bracket: int) -> str:
    limit = flag_limits(bracket)[flag]
    label = t(_FLAG_LABELS[flag])
    return t("{label}, o limite é {limit}", label=label, limit=limit) if limit else label


def _limit_text(flag: str, bracket: int) -> str:
    limit = flag_limits(bracket)[flag]
    label = t(_FLAG_LABELS[flag])
    if limit:
        return t(
            "{label}, o Bracket {bracket} aceita até {limit}",
            label=label,
            bracket=bracket,
            limit=limit,
        )
    return t("{label}, o Bracket {bracket} não aceita", label=label, bracket=bracket)


@dataclass
class DeckFacts:
    """O que da lista conta para o bracket. O comandante conta, mas não sai."""

    commanders: list[Candidate]
    cards: list[Candidate]
    combos: tuple[Combo, ...] = ()
    # Turno em que o deck ameaça vencer; None quando não foi estimado.
    turn: float | None = None

    @property
    def everything(self) -> list[Candidate]:
        return [*self.commanders, *self.cards]

    def with_flag(self, flag: str) -> list[Candidate]:
        return [c for c in self.everything if flag in c.flags]

    @property
    def sure_combos(self) -> list[Combo]:
        return [c for c in self.combos if c.certain]


def turn_text(turn: float) -> str:
    """8,4 (8.4 em inglês); e 10 em vez de 10,0."""
    return i18n.decimal(turn)


def _pace_text(turn: float, bracket: int) -> str:
    start = next(start for start, band in SPEED_BANDS if band == bracket)
    return t(
        "ritmo, ameaça vencer por volta do turno {turn} "
        "e o Bracket {bracket} pede {start} ou mais",
        turn=turn_text(turn),
        bracket=bracket,
        start=turn_text(start),
    )


def card_problems(facts: DeckFacts, bracket: int) -> list[str]:
    """O que nas cartas não cabe no bracket, sem olhar o ritmo."""
    found = []
    for flag, limit in flag_limits(bracket).items():
        names = [c.name for c in facts.with_flag(flag)]
        if len(names) > limit:
            found.append(f"{_limit_text(flag, bracket)}: {', '.join(names)}")
    if facts.sure_combos and not BRACKETS[bracket].two_card_combos:
        pairs = "; ".join(" + ".join(c.cards) for c in facts.sure_combos)
        found.append(
            t(
                "combo de duas cartas, o Bracket {bracket} não aceita: {pairs}",
                bracket=bracket,
                pairs=pairs,
            )
        )
    return found


def problems(facts: DeckFacts, bracket: int) -> list[str]:
    """Por que a lista não cabe no bracket; vazio quando cabe."""
    found = card_problems(facts, bracket)
    if facts.turn is not None and speed_bracket(facts.turn) > bracket:
        found.append(_pace_text(facts.turn, bracket))
    return found


def lowest_bracket(facts: DeckFacts) -> int:
    """Menor bracket que aceita a lista: o maior entre cartas e ritmo."""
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
        reason = t("combo de duas cartas")
        if partners:
            reason = t(
                "combo de duas cartas com {partners}", partners=t(" e ").join(partners[:2])
            )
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
    # Subida que não chega ao bracket: o motivo, e nenhuma troca.
    blocked: str = ""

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


def _identity_bond(card: Candidate, themes: list[Theme]) -> float:
    """Quanto a carta é a cara do deck; com tribo, a tribo pesa mais que o resto."""
    tribes = [theme for theme in themes if theme.key.startswith("tribe:")]
    if not tribes:
        return synergy_score(card.card, themes)
    return (synergy_score(card.card, tribes) > 0) + 0.2 * synergy_score(card.card, themes)


def _slower_options(
    builder: DeckBuilder,
    removable: Iterable[Candidate],
    themes: list[Theme],
    bond_weight: float,
) -> list[tuple[Candidate, Candidate]]:
    """Pares (sai, entra), do que mais desacelera ao que menos.

    Entra carta do tema do comandante; sem tema reconhecido, qualquer uma da
    mesma função. Ramp também pode virar carta do tema, mas nunca abaixo de
    `MIN_RAMP`, para o deck continuar jogável.
    """
    themed = [
        c
        for c in builder.by_role.get(SYNERGY, [])
        if synergy_score(c.card, themes) > 0
    ]
    read = {c.name: read_card(c.card) for c in removable}
    drops = {name: pace(card) for name, card in read.items()}
    bonds = {
        c.name: _identity_bond(c, themes)
        for c in (*removable, *(c for group in builder.by_role.values() for c in group))
    }
    options = []
    for old in removable:
        if read[old.name].kind not in (THREAT, TUTOR, RAMP):
            continue  # Compra e remoção quase não mexem no ritmo.
        same = builder.by_role.get(old.role, [])
        for new in themed if themed and old.role in (SYNERGY, RAMP) else same:
            if new.card["cmc"] > MAX_PACE_COST:
                continue
            drop = drops[old.name] - pace(read_card(new.card))
            if drop > MIN_PACE_DROP:
                # O que é a cara do deck sai por último e entra primeiro; depois, o preço.
                score = drop + bond_weight * (bonds[new.name] - bonds[old.name])
                score -= min(new.cost, 500.0) / 100
                options.append((score, old.name, new.name, old, new))
    options.sort(key=lambda o: (-o[0], o[1], o[2]))
    pairs, used = [], set(builder.names)
    left = {c.name for c in removable}
    spare_ramp = sum(c.role == RAMP for c in builder.chosen) - MIN_RAMP
    for _score, out, name, old, new in options:
        if out in left and name not in used:
            if old.role == RAMP and new.role != RAMP:
                if spare_ramp <= 0:
                    continue
                spare_ramp -= 1
            left.discard(out)
            used.add(name)
            pairs.append((old, new))
    return pairs[:MAX_PACE_SWAPS]


def _slow_down(
    builder: DeckBuilder,
    pairs: list[tuple[Candidate, Candidate]],
    bracket: int,
    turn_of: TurnLookup,
) -> list[Candidate]:
    """Aplica o menor número de trocas que põe o ritmo no bracket; devolve as saídas."""

    def slow_enough(count: int) -> bool:
        gone = {old.name for old, _new in pairs[:count]}
        cards = [c for c in builder.chosen if c.name not in gone]
        return speed_bracket(turn_of([*cards, *(new for _old, new in pairs[:count])])) <= bracket

    low, high = 0, len(pairs)
    if not slow_enough(high):
        # Não chega nem com todas: trocar meio deck sem mudar o bracket não serve.
        return []
    while low < high:
        middle = (low + high) // 2
        if slow_enough(middle):
            high = middle
        else:
            low = middle + 1
    for old, new in pairs[:high]:
        builder.remove(old)
        builder.add(new)
    return [old for old, _new in pairs[:high]]


def plan_descent(
    facts: DeckFacts,
    pool: list[Candidate],
    *,
    bracket: int,
    identity: set[str],
    budget: float | None,
    price_of: PriceLookup,
    turn_of: TurnLookup,
    themes: list[Theme],
    locked: frozenset[str] = frozenset(),
    banned: frozenset[str] = frozenset(),
) -> Plan:
    """Tira o que o bracket não aceita e o que deixa o deck rápido demais."""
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
    if speed_bracket(turn_of(builder.chosen)) > bracket:
        removable = [c for c in builder.chosen if c.role != LAND and c.name not in locked]
        slowed: list[Candidate] = []
        for weight in BOND_WEIGHTS:
            pairs = _slower_options(builder, removable, themes, weight)
            if budget is not None:
                pairs = [(old, new) for old, new in pairs if new.cost <= budget]
            if slowed := _slow_down(builder, pairs, bracket, turn_of):
                break
        for old in slowed:
            if old.name not in kept:
                continue  # Tinha acabado de entrar; já deu a vez a outra.
            cuts[old.name] = PACE_REASON
            outs.append(old)
            kept.discard(old.name)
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


def _routes(bracket: int) -> list[tuple[str, int]]:
    """Caminhos para a lista passar do bracket de baixo: categoria e quantidade."""
    if bracket < 3:
        return []
    below, here = flag_limits(bracket - 1), flag_limits(bracket)
    return [
        (flag, below[flag] + 1)
        for flag in ("game_changers", "fast_mana", "extra_turns")
        if below[flag] + 1 <= here[flag]
    ]


def _choose_entry(
    builder: DeckBuilder, options: list[Candidate], count: int, budget: float | None
) -> tuple[list[Candidate], float]:
    """As `count` melhores que cabem no orçamento, e quanto custa o mínimo."""
    if len(options) < count:
        return [], float("inf")
    while True:
        cheapest = sorted(options, key=lambda c: (c.cost, -c.value, c.name))[:count]
        floor = sum(c.cost for c in cheapest)
        if budget is None:
            chosen = sorted(options, key=lambda c: (-c.value, c.name))[:count]
        elif floor > budget:
            chosen = cheapest
        else:
            chosen = cheapest
            for card in sorted(options, key=lambda c: (-c.value, c.name)):
                worst = min(chosen, key=lambda c: (c.value, c.name))
                spent = sum(c.cost for c in chosen) - worst.cost + card.cost
                if card not in chosen and card.value > worst.value and spent <= budget:
                    chosen = [c for c in chosen if c is not worst] + [card]
        # O preço consultado pode desmentir a estimativa; aí a escolha recomeça.
        fresh = [c for c in chosen if not c.priced]
        if not fresh:
            total = sum(c.cost for c in chosen)
            return (chosen if budget is None or total <= budget else []), floor
        for card in fresh:
            builder.price(card)


def _enter(builder: DeckBuilder, card: Candidate, removable: list[Candidate]) -> bool:
    """Põe a carta no lugar da mais fraca da mesma função; senão, da mais fraca."""
    inside = [c for c in removable if c.name in builder.names]
    same = [c for c in inside if c.role == card.role]
    spells = [c for c in inside if c.role != LAND]
    out = min(same or spells or inside, key=lambda c: (c.value, c.name), default=None)
    if out is None or not builder.allowed(card, out):
        return False
    builder.remove(out)
    builder.add(card)
    return True


def plan_climb(
    facts: DeckFacts,
    pool: list[Candidate],
    *,
    bracket: int,
    identity: set[str],
    budget: float | None,
    price_of: PriceLookup,
    turn_of: TurnLookup,
    locked: frozenset[str] = frozenset(),
    banned: frozenset[str] = frozenset(),
) -> Plan:
    """Leva a lista até o bracket pedido, ou explica por que não dá.

    Primeiro entra o que faz a lista ser do bracket; o resto do dinheiro vai
    para até `MAX_UPGRADES` trocas pelo maior ganho de nota, dentro da função.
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
    original = {c.name for c in owned}
    removable = [c for c in owned if c.name not in locked and not c.flags]

    def start() -> DeckBuilder:
        # As do jogador também são opção: se o dinheiro acabar, a original volta.
        builder = _builder(facts, [*fresh, *owned], bracket, identity, price_of)
        for card in owned:
            builder.add(card)
        return builder

    def reached(cards: list[Candidate]) -> int:
        after = DeckFacts(facts.commanders, cards, facts.combos, turn_of(cards))
        return lowest_bracket(after)

    entry: list[Candidate] = []
    routes = _routes(bracket)
    cheapest = float("inf")
    for flag, needed in routes:
        builder = start()
        count = needed - builder.flags[flag]
        options = [c for c in fresh if flag in c.flags and builder.allowed(c)]
        entry, floor = _choose_entry(builder, options, count, budget)
        cheapest = min(cheapest, floor)
        if entry and all(_enter(builder, card, removable) for card in entry):
            break
        entry = []
    if routes and not entry:
        if cheapest < float("inf") and budget is not None and cheapest > budget:
            return Plan(
                blocked=t(
                    "não cabe em {budget}. As cartas mais baratas que achei "
                    "para a lista ser desse bracket somam {cheapest} (estimativa)",
                    budget=format_brl_label(budget),
                    cheapest=format_brl_label(cheapest),
                )
            )
        return Plan(
            blocked=t("não achei nas cores do comandante cartas que levem a lista até lá")
        )

    keep = frozenset(c.name for c in entry)
    if _routes(bracket):
        sizes = (MAX_UPGRADES, MAX_UPGRADES // 2, 0)
    else:
        # Nenhuma carta define o Bracket 2: quem leva a lista até lá é o ritmo.
        sizes = (MAX_UPGRADES // 2, MAX_UPGRADES, 2 * MAX_UPGRADES, 3 * MAX_UPGRADES)
    for size in sizes:
        builder = start()
        for card in entry:
            _enter(builder, card, removable)
        _upgrade(builder, removable, original, size - len(entry))
        for card in builder.chosen:
            builder.price(card)
        if budget is not None:
            builder.fit_budget(budget, keep)
        if reached(builder.chosen) == bracket:
            break
    else:
        return Plan(blocked=t("as trocas que achei não mudam o ritmo do deck o bastante"))

    outs = [c for c in owned if c.name not in builder.names]
    ins = [c for c in builder.chosen if c.name not in original]
    outs.sort(key=lambda c: (c.value, c.name))
    ins.sort(key=lambda c: (c.name not in keep, -c.value, c.name))
    lands_short = sum(c.role == LAND for c in outs) - sum(c.role == LAND for c in ins)
    spells = [c for c in builder.chosen if c.role != LAND]
    return _pair(outs, ins, basic_lands(spells, identity, lands_short))


def _upgrade(
    builder: DeckBuilder, removable: list[Candidate], original: set[str], count: int
) -> None:
    for _ in range(count):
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
