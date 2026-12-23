"""Em que turno um deck ameaça vencer, por partidas solitárias simuladas.

A ideia de medir velocidade e juntar com os limites da lista é a que o
CommanderBracket publica (https://commanderbracket.app/about), assim como as
faixas de turno. A simulação e a calibração são próprias: a escala foi ajustada
com 60 decks prontos oficiais de Commander (listas do MTGJSON, 23/12/2026), que
ficam entre os turnos 8,3 e 9,6 em 80% dos casos, com mediana 8,9.

Sem adversário nem cor de mana: serve para comparar listas, não para prever
uma partida. A mesma lista dá sempre o mesmo turno.
"""

from __future__ import annotations

import random
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from .card_roles import DRAW, LAND, RAMP, SYNERGY, classify_role
from .deck_selection import popularity
from .deck_themes import Theme, synergy_score

GAMES = 300
# Cartas a mais por turno que uma fonte repetida de compra rende.
ENGINE_CARDS = 0.7
MAX_TURNS = 16
# Dano acumulado que, na calibração, equivale a ameaçar vencer. Mudar qualquer
# número deste módulo pede calibrar de novo.
DAMAGE_TO_WIN = 37.0
# Turno estimado a partir do qual cada bracket vale; abaixo do último, 5.
SPEED_BANDS: tuple[tuple[float, int], ...] = ((10.0, 1), (7.5, 2), (6.0, 3), (4.5, 4))
BORDER = 0.3

_TAPPED = re.compile(r"\benters(?: the battlefield)? tapped\b")
_MAY_ENTER_UNTAPPED = re.compile(r"\bunless\b|\bif you don't\b|\byou may pay\b")
_MANA = re.compile(r"\badd (?P<symbols>(?:\{[^}]+\})+)")
_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}
_DRAW_COUNT = re.compile(r"\bdraws? (a|an|two|three|four|five|six|seven)\b")
_REPEATS = re.compile(r"\bwhenever\b|\bat the beginning of\b|\{t\}[^.\n]*:[^.\n]*\bdraw\b")
_TUTOR = re.compile(r"\bsearch your library for (?!(?:up to \w+ |a |an )?(?:basic |\w+ or )*(?:land|plains|island|swamp|mountain|forest))")


@dataclass(frozen=True)
class SimCard:
    name: str
    cost: int
    kind: str
    # Mana por turno (ramp), cartas (compra) ou dano por turno (ameaça).
    amount: float = 0.0
    repeats: bool = False
    tapped: bool = False


TUTOR = "tutor"
OTHER = "other"
THREAT = "threat"


def is_tutor(card: dict[str, Any]) -> bool:
    return bool(_TUTOR.search((card.get("oracle_text") or "").lower()))


def enters_tapped(card: dict[str, Any]) -> bool:
    text = (card.get("oracle_text") or "").lower()
    return bool(_TAPPED.search(text)) and not _MAY_ENTER_UNTAPPED.search(text)


def _power(card: dict[str, Any]) -> float:
    try:
        return float(card.get("power") or 0)
    except ValueError:
        return 0.0


def read_card(card: dict[str, Any], themes: Sequence[Theme]) -> SimCard:
    """O que a carta faz numa partida solitária."""
    name, cost = card["name"], int(card.get("cmc") or 0)
    text = (card.get("oracle_text") or "").lower()
    role = classify_role(card)
    if role == LAND:
        return SimCard(name, 0, LAND, 1.0, tapped=enters_tapped(card))
    if role == RAMP:
        made = [len(re.findall(r"\{", m["symbols"])) for m in _MANA.finditer(text)]
        types = (card.get("type_line") or "").lower()
        lasting = "instant" not in types and "sorcery" not in types
        amount = float(min(max(made, default=1), 3))
        if not lasting and made:
            # Ritual: mana só neste turno.
            return SimCard(name, cost, RAMP, amount, repeats=False)
        slow = "creature" in types or cost >= 3
        return SimCard(name, cost, RAMP, amount if made else 1.0, repeats=True, tapped=slow)
    if is_tutor(card):
        return SimCard(name, cost, TUTOR)
    if role == DRAW:
        counts = [_WORDS.get(m, 1) for m in _DRAW_COUNT.findall(text)]
        return SimCard(name, cost, DRAW, float(max(counts, default=1)), bool(_REPEATS.search(text)))
    if role != SYNERGY:
        return SimCard(name, cost, OTHER, _power(card) * 0.7)
    # Uma carta de efeito pressiona perto do que custa; a mais jogada e a que
    # conversa com o comandante, mais do que isso.
    base = max(_power(card), 0.8 * min(cost, 8) + 0.4)
    quality = 0.45 + 1.6 * popularity(card) + 0.15 * min(1.0, synergy_score(card, themes))
    return SimCard(name, cost, THREAT, base * quality)


def _play(
    library: list[SimCard],
    commanders: Sequence[SimCard],
    combos: Sequence[frozenset[str]],
) -> int:
    """Uma partida; devolve o turno em que ela seria ganha."""
    hand, library = library[:7], library[7:]
    zone = list(commanders)
    lands = 0
    rocks = engines = damage = board = 0.0
    played: set[str] = set()
    for turn in range(1, MAX_TURNS + 1):
        for _ in range(1 + int(engines)):
            if library:
                hand.append(library.pop())
        mana = lands + rocks
        # Terreno virado no primeiro turno, desvirado daí em diante.
        drops = [c for c in hand if c.kind == LAND]
        if drops:
            drop = min(drops, key=lambda c: c.tapped == (turn > 1))
            hand.remove(drop)
            lands += 1
            mana += not drop.tapped
        damage += board
        while True:
            wanted = _nearest_combo(combos, played, hand, zone)
            # Ritual só é gasto para baixar uma peça que o mana do turno não paga.
            burst = [c for c in hand if c.kind == RAMP and not c.repeats and c.cost <= mana]
            missing = [c for c in (*hand, *zone) if c.name in wanted and c.cost > mana]
            extra = sum(c.amount - c.cost for c in burst)
            if burst and any(c.cost <= mana + extra for c in missing):
                mana += extra
                hand = [c for c in hand if c not in burst]
                continue
            options = [
                c
                for c in (*hand, *zone)
                if c.kind != LAND and c.cost <= mana and (c.kind != RAMP or c.repeats)
            ]
            if not options:
                break
            card = max(options, key=lambda c: _priority(c, turn, wanted))
            (hand if card in hand else zone).remove(card)
            mana -= card.cost
            played.add(card.name)
            if any(combo <= played for combo in combos):
                return turn
            if card.kind == RAMP:
                rocks += card.amount
                mana += 0 if card.tapped else card.amount
            elif card.kind == DRAW and card.repeats:
                engines += ENGINE_CARDS
            elif card.kind == DRAW:
                for _ in range(int(card.amount)):
                    if library:
                        hand.append(library.pop())
            elif card.kind == TUTOR:
                found = _search(library, wanted, played, hand, int(mana) + lands)
                if found is not None:
                    library.remove(found)
                    hand.append(found)
            else:
                board += card.amount
        if damage >= DAMAGE_TO_WIN:
            return turn
        # Mão cheia: fora os terrenos que sobram, saem as mais caras.
        if len(hand) > 7:
            hand = sorted(hand, key=lambda c: (c.kind == LAND, c.cost))[:7]
    return MAX_TURNS + 1


def _nearest_combo(combos, played, hand, zone) -> frozenset[str]:
    """O combo com mais peças à mão ou em jogo."""
    if not combos:
        return frozenset()
    seen = played | {c.name for c in (*hand, *zone)}
    return max(combos, key=lambda combo: (len(combo & seen) / len(combo), sorted(combo)))


def _priority(card: SimCard, turn: int, wanted: frozenset[str]) -> tuple[float, float]:
    if card.name in wanted:
        return 5, -card.cost
    if card.kind == RAMP:
        # Depois do quarto turno, pressionar rende mais do que acelerar.
        return (4 if turn <= 4 else 0, card.amount - card.cost / 4)
    if card.kind == TUTOR:
        return (3.5 if wanted else 1, -card.cost)
    if card.kind == DRAW:
        return (3 if card.repeats and turn <= 4 else 2, -card.cost)
    if card.kind == THREAT:
        return 2.5, card.amount
    # Remoção só ocupa o mana que sobraria.
    return 0.5, card.amount


def _search(library, wanted, played, hand, reach) -> SimCard | None:
    have = played | {c.name for c in hand}
    missing = [c for c in library if c.name in wanted and c.name not in have]
    if missing:
        return min(missing, key=lambda c: c.name)
    threats = [c for c in library if c.kind == THREAT and c.cost <= reach + 1]
    return max(threats, key=lambda c: (c.amount, c.name), default=None)


def estimate_win_turn(
    cards: Iterable[tuple[dict[str, Any], int]],
    commanders: Iterable[dict[str, Any]],
    themes: Sequence[Theme] = (),
    combos: Iterable[Iterable[str]] = (),
    *,
    games: int = GAMES,
) -> float:
    """Turno médio em que a lista ameaça vencer. `combos` traz nomes de cartas."""
    deck = [sim for card, qty in cards for sim in [read_card(card, themes)] * qty]
    leaders = [read_card(card, themes) for card in commanders]
    present = {c.name for c in (*deck, *leaders)}
    lines = [line for line in map(frozenset, combos) if line <= present]
    if not deck:
        return float(MAX_TURNS)
    # A ordem de entrada não pode mudar o resultado.
    deck.sort(key=lambda c: c.name)
    dice = random.Random(1)
    total = 0
    for _ in range(games):
        library = deck[:]
        dice.shuffle(library)
        total += _play(library, leaders, lines)
    return round(total / games, 1)


def speed_bracket(turn: float) -> int:
    return next((bracket for start, bracket in SPEED_BANDS if turn >= start), 5)


def pace(card: SimCard) -> float:
    """Turnos que a carta adianta (positivo) ou atrasa o deck, em média.

    Aproximação dos resultados da própria simulação, para ordenar trocas sem
    simular cada par; quem confirma o turno é `estimate_win_turn`.
    """
    if card.kind == THREAT:
        strength = card.amount / (0.8 * min(card.cost, 8) + 0.4)
        return 0.75 * strength - 0.36 - 0.05 * max(0, card.cost - 3)
    if card.kind == RAMP:
        if not card.repeats:
            return 0.0
        return 0.3 * card.amount + 0.4 - 0.4 * card.cost - 0.05 * card.tapped
    if card.kind == TUTOR:
        return 0.5 - 0.15 * card.cost
    if card.kind == DRAW:
        return -0.05 * card.cost - 0.2 * card.repeats
    return 0.0 if card.kind == LAND else -0.35
