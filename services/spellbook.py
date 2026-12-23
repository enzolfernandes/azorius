"""Combos e cartas restritas de um deck, pelo Commander Spellbook.

A API é aberta: pede poucas chamadas por clique e um User-Agent com o nome do
app (https://backend.commanderspellbook.com/schema/). Sem resposta, devolve
None e o chamador avisa que os combos não foram conferidos.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import requests

ESTIMATE_URL = "https://backend.commanderspellbook.com/estimate-bracket"
HEADERS = {"User-Agent": "AzoriusDeckbuilder/0.1", "Accept": "application/json"}
REQUEST_TIMEOUT = 20

_CARD_FLAGS = {
    "gameChanger": "game_changers",
    "massLandDenial": "land_denial",
    "extraTurn": "extra_turns",
}


@dataclass(frozen=True)
class Combo:
    cards: tuple[str, ...]
    # False quando o combo pede mais que duas cartas e o site diz que ainda
    # assim pode contar como combo de duas.
    certain: bool


@dataclass(frozen=True)
class DeckReport:
    flags: dict[str, frozenset[str]]
    combos: tuple[Combo, ...]


def front_name(name: str) -> str:
    """Chave de uma carta: o site cita as de duas faces só pela frente."""
    return name.split(" // ")[0].strip().lower()


def _read(payload: dict[str, Any]) -> DeckReport:
    flags = {
        front_name(item["card"]["name"]): frozenset(
            flag for field, flag in _CARD_FLAGS.items() if item[field]
        )
        for item in payload["cards"]
    }
    combos: dict[tuple[str, ...], bool] = {}
    for item in payload["combos"]:
        if not item["arguablyTwoCard"] or not (item["relevant"] or item["borderlineRelevant"]):
            continue
        combo = item["combo"]
        cards = tuple(sorted(use["card"]["name"] for use in combo["uses"]))
        # `definitelyTwoCard` mede velocidade e custo, e desde 12/2026 a regra
        # não olha mais para isso: duas cartas que fecham o combo já contam.
        certain = bool(item["relevant"] and len(cards) <= 2 and not combo.get("requires"))
        combos[cards] = combos.get(cards, False) or certain
    return DeckReport(flags, tuple(Combo(cards, sure) for cards, sure in combos.items()))


def classify_deck(commanders: Iterable[str], cards: Iterable[str]) -> DeckReport | None:
    """Uma única chamada com o deck inteiro."""
    body = {
        "commanders": [{"card": name} for name in commanders],
        "main": [{"card": name} for name in cards],
    }
    try:
        response = requests.post(
            ESTIMATE_URL, json=body, headers=HEADERS, timeout=REQUEST_TIMEOUT
        )
        response.raise_for_status()
        return _read(response.json())
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return None
