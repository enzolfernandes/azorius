"""Restrições oficiais de cada bracket de Commander.

Fonte: anúncio da Wizards de 14/12/2026
(https://magic.wizards.com/en/news/announcements/commander-brackets-beta-update-december-14-2026).
Combos de duas cartas, vetados nos brackets 1 a 3, não são detectáveis pelo
texto da carta: quem os encontra é o `spellbook.py`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_NO_LIMIT = 99

PERMANENT_FAST_MANA = frozenset(
    name.lower()
    for name in (
        "Ancient Tomb", "Chrome Mox", "Gaea's Cradle", "Gemstone Caverns",
        "Grim Monolith", "Lion's Eye Diamond", "Mana Vault", "Mishra's Workshop",
        "Mox Amber", "Mox Diamond", "Mox Opal", "Serra's Sanctum",
    )
)
_LAND_DENIAL_NAMES = frozenset(
    name.lower()
    for name in (
        "Armageddon", "Back to Basics", "Blood Moon", "Decree of Annihilation",
        "Hokori, Dust Drinker", "Impending Disaster", "Jokulhaups", "Magus of the Moon",
        "Obliterate", "Ravages of War", "Rising Waters", "Ruination", "Stasis",
        "Static Orb", "Sunder", "Winter Moon", "Winter Orb",
    )
)
_LAND_DENIAL = re.compile(
    r"\bdestroy all (?:nonbasic )?lands\b|\bdestroy all permanents\b"
    r"|\beach player sacrifices (?:all|\w+) lands\b"
    r"|\blands don't untap\b|\breturn all lands\b|\bnonbasic lands are\b"
)
_EXTRA_TURN = re.compile(r"\bextra turns?\b")


@dataclass(frozen=True)
class BracketRules:
    game_changers: int
    fast_mana: int
    extra_turns: int
    land_denial: bool
    two_card_combos: bool
    # Turnos que a mesa espera jogar antes de alguém perder; None sem expectativa.
    turns: int | None


BRACKETS: dict[int, BracketRules] = {
    1: BracketRules(0, 0, 1, False, False, 9),
    2: BracketRules(0, 0, 1, False, False, 8),
    3: BracketRules(3, 0, 1, False, False, 7),
    4: BracketRules(6, 3, _NO_LIMIT, False, True, 5),
    5: BracketRules(_NO_LIMIT, _NO_LIMIT, _NO_LIMIT, True, True, None),
}


def bracket_flags(card: dict[str, Any], game_changers: frozenset[str]) -> frozenset[str]:
    """Categorias restritas em que a carta se encaixa."""
    name = (card.get("name") or "").strip().lower()
    text = (card.get("oracle_text") or "").lower()
    flags: set[str] = set()
    if name in game_changers or card.get("game_changer"):
        flags.add("game_changers")
    if name in PERMANENT_FAST_MANA:
        flags.add("fast_mana")
    if _EXTRA_TURN.search(text) and "can't take extra turns" not in text:
        flags.add("extra_turns")
    if name in _LAND_DENIAL_NAMES or _LAND_DENIAL.search(text):
        flags.add("land_denial")
    return frozenset(flags)


def flag_limits(bracket: int) -> dict[str, int]:
    rules = BRACKETS[bracket]
    return {
        "game_changers": rules.game_changers,
        "fast_mana": rules.fast_mana,
        "extra_turns": rules.extra_turns,
        "land_denial": _NO_LIMIT if rules.land_denial else 0,
    }
