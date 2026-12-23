"""Escolha das 99 cartas: nota por carta, limites do bracket e orçamento.

Determinístico e sem rede. A nota soma popularidade em Commander e sinergia
com o comandante; a curva do bracket desconta o excesso por custo. O orçamento
não entra na nota: só depois, quando a soma passa do limite, as cartas que
mais economizam por ponto perdido são trocadas.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .card_roles import LAND, SYNERGY, classify_role
from .deck_brackets import bracket_flags, flag_limits
from .deck_composition import PACKAGE_RANGES, SPELL_ROLE_FILL_ORDER, spell_role_mins
from .deck_themes import Theme, synergy_score

DECK_SIZE = 99

# Curva-alvo por bracket: terrenos (0) e magias por custo de 1 a 7 ou mais.
BRACKET_CURVES: dict[int, dict[int, int]] = {
    1: {0: 38, 1: 8, 2: 12, 3: 14, 4: 12, 5: 8, 6: 5, 7: 2},
    2: {0: 37, 1: 9, 2: 13, 3: 14, 4: 12, 5: 8, 6: 4, 7: 2},
    3: {0: 36, 1: 11, 2: 15, 3: 14, 4: 11, 5: 7, 6: 3, 7: 2},
    4: {0: 35, 1: 14, 2: 16, 3: 14, 4: 10, 5: 6, 6: 3, 7: 1},
    5: {0: 35, 1: 15, 2: 18, 3: 14, 4: 9, 5: 5, 6: 2, 7: 1},
}

LEAST_POPULAR_RANK = 30_000
SYNERGY_WEIGHT_THEME = 1.0
SYNERGY_WEIGHT_ROLE = 0.4
CURVE_PENALTY = 0.25
GAME_CHANGER_BONUS = {4: 0.3, 5: 0.4}
MIN_IMPROVEMENT = 0.02

# Terrenos não básicos e terrenos sem cor da identidade, por número de cores.
NONBASIC_LANDS = {0: 20, 1: 10, 2: 18, 3: 24, 4: 28, 5: 30}
COLORLESS_LANDS = {0: 20, 1: 6, 2: 4, 3: 2, 4: 1, 5: 1}

BASIC_BY_COLOR = {
    "W": "Plains", "U": "Island", "B": "Swamp", "R": "Mountain", "G": "Forest",
}
COLORLESS_BASIC = "Wastes"
_COLOR_BY_TYPE = {name.lower(): color for color, name in BASIC_BY_COLOR.items()}

PriceLookup = Callable[[dict[str, Any]], tuple[float | None, str | None]]


@dataclass
class Candidate:
    card: dict[str, Any]
    role: str
    value: float
    bucket: int
    flags: frozenset[str]
    estimate: float | None
    price: float | None = None
    source: str | None = None
    priced: bool = False

    @property
    def name(self) -> str:
        return self.card["name"]

    @property
    def cost(self) -> float:
        """Preço real se já consultado; senão a estimativa; sem preço, infinito."""
        known = self.price if self.priced else self.estimate
        return math.inf if known is None else known


@dataclass
class Selection:
    spells: list[Candidate]
    lands: list[Candidate]
    basics: dict[str, int]
    missing_spells: int = 0
    over_budget: bool = False
    flags: Counter = field(default_factory=Counter)

    @property
    def chosen(self) -> list[Candidate]:
        return [*self.spells, *self.lands]

    @property
    def total(self) -> float:
        return round(sum(c.price or 0.0 for c in self.chosen), 2)


def is_basic_land(card: dict[str, Any]) -> bool:
    return "basic" in (card.get("type_line") or "").lower().split("—")[0].split()


def popularity(card: dict[str, Any]) -> float:
    """1 para a carta mais jogada de Commander, 0 para as esquecidas."""
    rank = card.get("edhrec_rank")
    if not rank or rank < 1:
        return 0.0
    return max(0.0, 1 - math.log(rank) / math.log(LEAST_POPULAR_RANK))


def _spell_bucket(card: dict[str, Any]) -> int:
    return min(max(int(card.get("cmc") or 0), 1), 7)


def land_colors(card: dict[str, Any], identity: set[str]) -> set[str] | None:
    """Cores da identidade que o terreno dá; None se ele não serve ao deck."""
    text = re.sub(r"\([^)]*\)", " ", (card.get("oracle_text") or "").lower())
    produced = {c for c in card.get("produced_mana") or [] if c in BASIC_BY_COLOR}
    if "search your library" in text:
        fetched = {
            color for word, color in _COLOR_BY_TYPE.items() if re.search(rf"\b{word}\b", text)
        }
        if fetched:
            # Fetch que também busca cor de fora da identidade fica de fora.
            return fetched if fetched <= identity else None
        if "basic land" in text:
            return set(identity)
    if produced and not produced & identity:
        return None
    # Dual fora da identidade já cai no filtro de identidade de cor.
    return produced & identity


def _needs_commander_color(card: dict[str, Any]) -> bool:
    """Arcane Signet e afins não dão mana nenhum com comandante incolor."""
    text = (card.get("oracle_text") or "").lower()
    return "color in your commander's color identity" in text


def score_card(
    card: dict[str, Any],
    *,
    identity: set[str],
    themes: list[Theme],
    flags: frozenset[str],
    bonus: float = 0.0,
    estimate: Callable[[dict[str, Any]], float | None] = lambda card: None,
) -> Candidate:
    """Função e nota de uma carta, sem conferir se ela cabe no deck."""
    role = classify_role(card)
    synergy = synergy_score(card, themes)
    value = popularity(card)
    if role == LAND:
        colors = land_colors(card, identity) or set()
        card = {**card, "deck_colors": sorted(colors)}
        value += 0.2 * synergy
        if len(identity) > 1:
            value += 0.12 * len(colors)
    else:
        value += (SYNERGY_WEIGHT_THEME if role == SYNERGY else SYNERGY_WEIGHT_ROLE) * synergy
    if "game_changers" in flags:
        value += bonus
    return Candidate(card, role, value, _spell_bucket(card), flags, estimate(card))


def build_candidates(
    pool: list[dict[str, Any]],
    *,
    commander: dict[str, Any],
    themes: list[Theme],
    bracket: int,
    game_changers: frozenset[str],
    estimate: Callable[[dict[str, Any]], float | None],
    game_changer_bonus: float | None = None,
) -> list[Candidate]:
    """Cartas dentro da identidade e do bracket, com função e nota."""
    bonus = GAME_CHANGER_BONUS.get(bracket, 0.0) if game_changer_bonus is None else game_changer_bonus
    identity = {c.upper() for c in commander.get("color_identity") or []}
    limits = flag_limits(bracket)
    commander_key = (commander.get("name") or "").lower()
    seen: set[str] = {commander_key}
    result: list[Candidate] = []
    for card in pool:
        key = (card.get("name") or "").strip().lower()
        if not key or key in seen or is_basic_land(card):
            continue
        seen.add(key)
        if not {c.upper() for c in card.get("color_identity") or []} <= identity:
            continue
        flags = bracket_flags(card, game_changers)
        if any(limits[flag] == 0 for flag in flags):
            continue
        if not identity and _needs_commander_color(card):
            continue
        candidate = score_card(
            card, identity=identity, themes=themes, flags=flags, bonus=bonus, estimate=estimate
        )
        if candidate.role == LAND and land_colors(card, identity) is None:
            continue
        result.append(candidate)
    result.sort(key=lambda c: (-c.value, c.name))
    return result


def role_quotas(slots: int) -> dict[str, int]:
    """Mínimos do template; o que sobra vai para sinergia e depois ramp e remoção."""
    quotas = dict(spell_role_mins())
    order = [SYNERGY] * (PACKAGE_RANGES[SYNERGY][1] - quotas[SYNERGY])
    order += ["ramp", "removal"] * slots
    for role in order[: max(0, slots - sum(quotas.values()))]:
        quotas[role] += 1
    return quotas


class DeckBuilder:
    """Deck em montagem: aplica limites, curva e preço a cada entrada e saída."""

    def __init__(
        self,
        candidates: list[Candidate],
        bracket: int,
        identity: set[str],
        price_of: PriceLookup,
        used_flags: frozenset[str],
    ) -> None:
        self.curve = BRACKET_CURVES[bracket]
        self.limits = flag_limits(bracket)
        self.identity = identity
        self.price_of = price_of
        self.by_role: dict[str, list[Candidate]] = {}
        for candidate in candidates:
            self.by_role.setdefault(candidate.role, []).append(candidate)
        self.flags: Counter = Counter(used_flags)
        self.buckets: Counter = Counter()
        self.chosen: list[Candidate] = []
        self.names: set[str] = set()

    # --- regras ---
    def _over_curve(self, bucket: int) -> bool:
        return self.buckets[bucket] >= self.curve[bucket]

    def gain(self, new: Candidate, old: Candidate | None = None) -> float:
        """Nota ganha ao entrar `new` (no lugar de `old`), já com a curva."""
        old_value = 0.0 if old is None else old.value
        delta = new.value - old_value
        if new.role == LAND or (old is not None and old.bucket == new.bucket):
            return delta
        if self._over_curve(new.bucket):
            delta -= CURVE_PENALTY
        if old is not None and self.buckets[old.bucket] > self.curve[old.bucket]:
            delta += CURVE_PENALTY
        return delta

    def allowed(self, new: Candidate, old: Candidate | None = None) -> bool:
        if new.name in self.names:
            return False
        for flag in new.flags:
            used = self.flags[flag] - (1 if old and flag in old.flags else 0)
            if used >= self.limits[flag]:
                return False
        if new.role == LAND and not new.card["deck_colors"]:
            colorless = sum(
                1
                for c in self.chosen
                if c.role == LAND and c is not old and not c.card["deck_colors"]
            )
            return colorless < COLORLESS_LANDS[len(self.identity)]
        return True

    def add(self, candidate: Candidate) -> None:
        self.chosen.append(candidate)
        self.names.add(candidate.name)
        self.flags.update(candidate.flags)
        if candidate.role != LAND:
            self.buckets[candidate.bucket] += 1

    def remove(self, candidate: Candidate) -> None:
        self.chosen.remove(candidate)
        self.names.discard(candidate.name)
        self.flags.subtract(candidate.flags)
        if candidate.role != LAND:
            self.buckets[candidate.bucket] -= 1

    def fill(self, roles: tuple[str, ...], count: int) -> int:
        """Inclui as melhores cartas das funções dadas; devolve quantas faltaram."""
        for missing in range(count, 0, -1):
            best = max(
                (c for role in roles for c in self.by_role.get(role, []) if self.allowed(c)),
                key=self.gain,
                default=None,
            )
            if best is None:
                return missing
            self.add(best)
        return 0

    # --- preço ---
    def price(self, candidate: Candidate) -> float:
        if not candidate.priced:
            candidate.price, candidate.source = self.price_of(candidate.card)
            candidate.priced = True
        return candidate.cost

    def total(self) -> float:
        return sum(self.price(c) for c in self.chosen)

    def _swaps(self, old: Candidate):
        for new in self.by_role.get(old.role, []):
            if self.allowed(new, old):
                yield new

    def fit_budget(self, budget: float, keep: frozenset[str] = frozenset()) -> bool:
        """Troca as cartas de pior custo-benefício até a soma caber; `keep` fica."""
        while (excess := self.total() - budget) > 1e-9:
            best: tuple[float, Candidate, Candidate | None] | None = None
            for old in self.chosen:
                if old.cost <= 0 or old.name in keep:
                    continue
                options: list[Candidate | None] = [
                    new for new in self._swaps(old) if new.cost < old.cost
                ]
                if old.role == LAND:
                    options.append(None)  # vira terreno básico, de graça
                for new in options:
                    saving = min(old.cost - (new.cost if new else 0.0), excess)
                    loss = -self.gain(new, old) if new else old.value
                    # Sem preço conhecido, a economia é infinita: sai primeiro.
                    ratio = saving / max(loss, 0.01) if math.isfinite(saving) else math.inf
                    tie = new.value if new else -1.0
                    if best is None or (ratio, tie) > best[0]:
                        best = ((ratio, tie), old, new)
            if best is None:
                return False
            _, old, new = best
            # O preço real pode desmentir a estimativa; aí a busca recomeça.
            if new is not None and self.price(new) >= old.cost:
                continue
            self.remove(old)
            if new is not None:
                self.add(new)
        return True

    def spend_leftover(self, budget: float, max_lookups: int = 40) -> None:
        """Usa a folga que as trocas deixaram para recuperar cartas melhores."""
        lookups = 0
        while lookups < max_lookups:
            leftover = budget - self.total()
            best: tuple[float, Candidate, Candidate] | None = None
            for old in self.chosen:
                for new in self._swaps(old):
                    if new.cost > old.cost + leftover + 1e-9:
                        continue
                    gain = self.gain(new, old)
                    if gain > MIN_IMPROVEMENT and (best is None or gain > best[0]):
                        best = (gain, old, new)
            if best is None:
                return
            _, old, new = best
            lookups += 1
            if self.price(new) > old.cost + leftover + 1e-9:
                continue
            self.remove(old)
            self.add(new)


def basic_lands(
    spells: list[Candidate], identity: set[str], count: int
) -> dict[str, int]:
    """Básicos na proporção dos símbolos de mana das magias."""
    if count <= 0:
        return {}
    colors = [c for c in BASIC_BY_COLOR if c in identity]
    if not colors:
        return {COLORLESS_BASIC: count}
    pips = Counter(
        color
        for spell in spells
        for symbol in re.findall(r"\{([^}]+)\}", spell.card.get("mana_cost") or "")
        for color in colors
        if color in symbol.split("/")
    )
    # Uma cor sem símbolo ainda precisa de ao menos uma fonte.
    amounts = {color: int(count >= len(colors)) for color in colors}
    left = count - sum(amounts.values())
    shares = {c: left * (pips[c] + 1) / (sum(pips.values()) + len(colors)) for c in colors}
    for color in colors:
        amounts[color] += int(shares[color])
    by_fraction = sorted(colors, key=lambda c: int(shares[c]) - shares[c])
    for color in by_fraction[: count - sum(amounts.values())]:
        amounts[color] += 1
    return {BASIC_BY_COLOR[c]: n for c, n in amounts.items() if n}


def select_deck(
    candidates: list[Candidate],
    *,
    commander: dict[str, Any],
    bracket: int,
    budget: float | None,
    price_of: PriceLookup,
    game_changers: frozenset[str] = frozenset(),
    warm_prices: Callable[[list[dict[str, Any]]], None] | None = None,
) -> Selection:
    """Monta as 99 cartas. `budget` None é sem limite."""
    identity = {c.upper() for c in commander.get("color_identity") or []}
    builder = DeckBuilder(
        candidates, bracket, identity, price_of, bracket_flags(commander, game_changers)
    )
    land_slots = BRACKET_CURVES[bracket][0]
    missing = 0
    quotas = role_quotas(DECK_SIZE - land_slots)
    for role in SPELL_ROLE_FILL_ORDER:
        missing += builder.fill((role,), quotas[role])
    if missing:
        missing = builder.fill(SPELL_ROLE_FILL_ORDER, missing)
    builder.fill((LAND,), min(NONBASIC_LANDS[len(identity)], land_slots))

    if warm_prices is not None:
        warm_prices([c.card for c in builder.chosen])
    for candidate in builder.chosen:
        builder.price(candidate)
    fits = True
    if budget is not None:
        fits = builder.fit_budget(budget)
        if fits:
            builder.spend_leftover(budget)

    spells = [c for c in builder.chosen if c.role != LAND]
    lands = [c for c in builder.chosen if c.role == LAND]
    return Selection(
        spells=spells,
        lands=lands,
        basics=basic_lands(spells, identity, land_slots - len(lands)),
        missing_spells=missing,
        over_budget=not fits,
        flags=+builder.flags,
    )

