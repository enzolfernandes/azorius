"""Função de cada carta no deck (ramp, compra, remoção...) pelo texto oficial.

Heurística única, usada na geração rápida e na auditoria de listas. Lê só os
efeitos: textos de lembrete e a condição dos gatilhos ("Whenever X,") são
ignorados, para "Whenever an opponent draws a card" não contar como compra.
"""

from __future__ import annotations

import re
from typing import Any

LAND = "land"
RAMP = "ramp"
DRAW = "draw"
REMOVAL = "removal"
BOARD_WIPE = "board_wipe"
SYNERGY = "synergy"

_REMINDER = re.compile(r"\([^)]*\)")
_TRIGGER = re.compile(r"\b(?:when|whenever|if)\b[^,.\n]*,")
_PERMANENT = r"(?:creature|permanent|artifact|enchantment|planeswalker|land|nonland|battle)s?"

_WIPE = re.compile(
    r"\b(?:destroy|exile) (?:all|each) (?!cards?\b|(?:opponent['’]s )?graveyards?\b)"
    r"|\ball (?:other )?creatures get -"
    r"|\beach (?:other )?creature gets -"
    r"|\bdamage to each (?:other )?creature\b(?! blocking)"
    r"|\breturn (?:all|each) (?!(?:other )?cards?\b)[^.]*" + _PERMANENT + r"[^.]*owners?['’]"
    r"|\bdestroys? the rest\b|\bsacrifices? the rest\b"
)
_TARGETED = re.compile(
    r"\b(?:destroy|exile) (?:up to \w+ )?(?:another |other )?target [^.]*"
    r"|\breturn (?:up to \w+ )?(?:another )?target [^.]*to (?:its|their) owners?['’]s? hands?"
)
_REMOVAL_OTHER = re.compile(
    r"\bcounter target\b"
    r"|\bfights?\b"
    r"|\bdamage to (?:any target|(?:up to \w+ )?target (?!player|opponent))"
    r"|\btarget creature gets -"
    r"|\bowner of target [^.]*shuffles"
    r"|\b(?:player|opponent) sacrifices an? (?!land|treasure|token)"
)
_RAMP = re.compile(
    r"\badds? (?:\{|(?:an amount|x|one|two|three|four|five|that much|twice)\b[^.]*mana)"
    r"|\bcreates? [^.]*\btreasure tokens?\b"
    r"|\bsearch(?:es)? (?:your|their) library for [^.]*\b(?:land|plains|island|swamp|mountain|forest)\b"
    r"[^.]*\bbattlefield\b"
    r"|\bplay (?:an|one|two|up to \w+) additional lands?\b"
    r"|\bput (?:a|up to \w+|that|those) (?:basic )?lands? cards? [^.]*onto the battlefield"
)
_DRAW = re.compile(
    r"\bdraws? (?:an?|x|two|three|four|five|six|seven|that many|\w+ additional|cards equal)\b"
    r"(?=[^.]*\b(?:cards?|equal)\b)"
    r"|\blook at the top [^.]*(?:\.[^.]*)?into your hand"
    r"|\breveal the top [^.]*(?:\.[^.]*)?into your hand"
    r"|\bexile the top [^.]*\. [^.]*\bmay (?:play|cast)\b"
)
_OPPONENT_DRAWS = re.compile(r"\b(?:target opponent|each opponent|an opponent) (?:may )?draws? [^.]*")


def _effects(card: dict[str, Any]) -> str:
    text = card.get("oracle_text") or ""
    if "land" in (card.get("type_line") or "").partition("//")[2].lower():
        # Mágica // terreno: o mana do verso é do terreno, não faz dela um ramp.
        text = text.partition("\n---\n")[0]
    text = _REMINDER.sub(" ", text.lower())
    return _TRIGGER.sub(" ", text)


def is_land(card: dict[str, Any]) -> bool:
    """Terreno pela face da frente: mágica // terreno conta como mágica."""
    return "land" in (card.get("type_line") or "").split("//")[0].lower()


def _is_targeted_removal(text: str) -> bool:
    for match in _TARGETED.finditer(text):
        clause = match.group(0)
        # Recuperar do cemitério e "piscar" a própria criatura não são remoção.
        if "graveyard" in clause or "you control" in clause or "you own" in clause:
            continue
        if re.search(_PERMANENT, clause) or "spell" in clause:
            return True
    return bool(_REMOVAL_OTHER.search(text))


def classify_role(card: dict[str, Any]) -> str:
    """Uma função por carta, na ordem: terreno, limpeza, remoção, ramp, compra."""
    if is_land(card):
        return LAND
    text = _effects(card)
    if _WIPE.search(text):
        return BOARD_WIPE
    if _is_targeted_removal(text):
        return REMOVAL
    if _RAMP.search(text):
        return RAMP
    if _DRAW.search(_OPPONENT_DRAWS.sub(" ", text)):
        return DRAW
    return SYNERGY
