"""Mudança de bracket com cartas fictícias, sem rede."""

from __future__ import annotations

import pytest
import requests

from services import bracket_change, spellbook
from services.bracket_change import SWAP_LINE, change_bracket
from services.bracket_swaps import MAX_UPGRADES
from services.deck_assembly import extract_entries_from_text, merge_entries, rebuild_from_messages
from services.spellbook import Combo, DeckReport
from tests.unit.test_deck_selection import ELVES, card, make_pool

GAME_CHANGERS = [f"gc {i}" for i in range(8)]
EXTRA = [
    *(card(n, rank=5 + i, text="Draw two cards.", usd=10.0) for i, n in enumerate(GAME_CHANGERS)),
    card("Mana Vault", rank=3, text="{T}: Add {C}{C}{C}.", type_line="Artifact"),
    card("Armageddon", rank=900, text="Destroy all lands."),
    card("Warp A", rank=800, text="Take an extra turn after this one."),
    card("Warp B", rank=700, text="Take an extra turn after this one."),
    card("Peça A", rank=600, type_line="Creature — Elf"),
    card("Peça B", rank=500, type_line="Creature — Elf"),
    *(card(f"lerdo {i}", rank=26_000, usd=0.1, cmc=6, type_line="Creature — Elf") for i in range(60)),
    card("Trava", rank=400, type_line="Enchantment"),
]


class World:
    """Scryfall e Commander Spellbook de mentira."""

    def __init__(self):
        self.pool = make_pool()
        self.combos: list[tuple[str, ...]] = []
        self.down = False
        self.flags: dict[str, frozenset[str]] = {}
        self.calls = 0

    def classify(self, commanders, cards):
        self.calls += 1
        if self.down:
            return None
        names = {*commanders, *cards}
        return DeckReport(
            {n.lower(): self.flags.get(n, frozenset()) for n in names},
            tuple(Combo(c, True) for c in self.combos if set(c) <= names),
        )


@pytest.fixture
def world(monkeypatch):
    world = World()
    known = {c["name"].lower(): c for c in [*world.pool, *EXTRA, card("Forest", rank=1, type_line="Basic Land — Forest")]}
    known["elfa líder"] = {**card("Elfa Líder", rank=20_000), **ELVES}
    monkeypatch.setattr(bracket_change, "prefetch_cards", lambda names: None)
    monkeypatch.setattr(bracket_change, "fetch_pool_card", lambda name: known.get(name.lower()))
    monkeypatch.setattr(bracket_change, "cheapest_usd", lambda names: {})
    monkeypatch.setattr(
        bracket_change, "fetch_game_changers", lambda: frozenset([*GAME_CHANGERS, "mana vault"])
    )
    monkeypatch.setattr(
        bracket_change, "fetch_candidate_pool", lambda commander, themes, **_: ([*world.pool, *EXTRA], [])
    )
    monkeypatch.setattr(bracket_change, "classify_deck", world.classify)
    monkeypatch.setattr(
        bracket_change, "card_price", lambda c: (c["prices"]["usd"] * 5, "estimated")
    )
    return world


def deck(*names):
    lines = [f"1x {name}" for name in names]
    return "\n".join(["# Comandante", "1x Elfa Líder", "", "# Deck", *lines, "10x Forest"])


WEAK = [f"{role} {i}" for role in ("ramp", "draw", "removal") for i in range(30, 38)]


def final_names(text, result):
    entries = merge_entries([], extract_entries_from_text(text))
    after = merge_entries(entries, extract_entries_from_text(result["answer"]))
    return {c["name"]: c["qty"] for c in after}


def test_descending_removes_only_what_the_bracket_refuses(world):
    text = deck("gc 0", "gc 1", "Mana Vault", "Armageddon", "Warp A", "Warp B", *WEAK)
    result = change_bracket(text, 2)
    after = final_names(text, result)
    assert (result["before"], result["after"]) == (5, 1)
    assert not {"gc 0", "gc 1", "Mana Vault", "Armageddon"} & set(after)
    # Só um turno extra: fica o mais jogado.
    assert "Warp B" in after and "Warp A" not in after
    assert set(WEAK) <= set(after)
    assert sum(after.values()) == sum(final_names(text, {"answer": ""}).values())
    roles = [(s.out.role, s.into.role) for s in result["plan"].swaps]
    assert all(out == new for out, new in roles)


def test_bracket_3_keeps_the_three_best_game_changers(world):
    text = deck(*GAME_CHANGERS[:5], *WEAK)
    after = final_names(text, change_bracket(text, 3))
    assert {n for n in after if n in GAME_CHANGERS} == {"gc 0", "gc 1", "gc 2"}


def test_combo_loses_the_piece_shared_by_more_combos(world):
    world.combos = [("Peça A", "Trava"), ("Peça B", "Trava")]
    text = deck("Peça A", "Peça B", "Trava", *WEAK)
    result = change_bracket(text, 3)
    assert [s.out.name for s in result["plan"].swaps] == ["Trava"]
    assert "combo de duas cartas com" in result["answer"]


def test_combo_with_the_commander_cuts_the_other_card(world):
    world.combos = [("Elfa Líder", "Peça A")]
    result = change_bracket(deck("Peça A", *WEAK), 2)
    assert [s.out.name for s in result["plan"].swaps] == ["Peça A"]


def test_new_card_that_forms_a_combo_is_replaced(world):
    text = deck("gc 0", "Peça A", *WEAK)
    first = change_bracket(text, 2)["plan"].swaps[0].name
    world.combos = [("Peça A", first)]
    result = change_bracket(text, 2)
    assert result["plan"].swaps[0].name != first
    assert result["after"] <= 2


def test_commander_that_is_a_game_changer_is_reported(world, monkeypatch):
    monkeypatch.setattr(bracket_change, "fetch_game_changers", lambda: frozenset({"elfa líder"}))
    result = change_bracket(deck(*WEAK), 2)
    assert result["plan"] is None and result["after"] == 3
    assert "O comandante também conta" in result["answer"]
    assert "Não dá para chegar ao Bracket 2" in result["answer"]


def test_climbing_adds_game_changers_up_to_the_limit(world):
    text = deck(*WEAK)
    result = change_bracket(text, 3)
    after = final_names(text, result)
    assert len([n for n in after if n in GAME_CHANGERS]) == 3
    assert "Mana Vault" not in after
    assert result["after"] == 3 and len(result["plan"].swaps) <= MAX_UPGRADES
    assert sum(after.values()) == sum(final_names(text, {"answer": ""}).values())


def test_climbing_never_adds_land_denial_and_keeps_combo_pieces(world):
    world.combos = [("draw 30", "draw 31")]
    text = deck(*WEAK)
    after = final_names(text, change_bracket(text, 5))
    assert "Armageddon" not in after
    assert {"draw 30", "draw 31"} <= set(after)


def test_budget_limits_only_the_new_cards(world):
    result = change_bracket(deck(*WEAK), 3, budget=60)
    assert 0 < result["plan"].total <= 60
    assert result["after"] == 3


@pytest.mark.parametrize("target", [2, 3, 4, 5])
def test_climbing_always_reaches_the_bracket_asked_for(world, target):
    slow = [f"lerdo {i}" for i in range(20)]
    text = deck(*slow, *WEAK[8:]).replace("10x Forest", "63x Forest")
    result = change_bracket(text, target)
    assert (result["before"], result["after"]) == (1, target)
    assert f"**Bracket 1 → {target}:" in result["answer"]


@pytest.mark.parametrize("target", [3, 4, 5])
def test_climb_that_does_not_fit_the_budget_changes_nothing(world, target):
    text = deck(*WEAK)
    result = change_bracket(text, target, budget=1)
    assert result["after"] == result["before"] == 1
    assert "não cabe em R$ 1,00" in result["answer"] and "mais baratas que achei" in result["answer"]
    assert "# Entradas" not in result["answer"]
    assert final_names(text, result) == final_names(text, {"answer": ""})


def test_cheapest_way_into_bracket_4_is_used_when_money_is_short(world):
    # Quatro Game Changers custam R$ 200; dois turnos extras, R$ 10.
    result = change_bracket(deck(*WEAK), 4, budget=12)
    assert result["after"] == 4 and result["plan"].total <= 12


def test_fast_list_without_restricted_cards_goes_down_to_bracket_1(world):
    fast = [f"elf {i}" for i in range(20)]
    text = deck(*fast, *WEAK[8:]).replace("10x Forest", "63x Forest")
    result = change_bracket(text, 1)
    assert result["before"] > 1 and result["after"] == 1
    assert "Trocas de ritmo" in result["answer"]
    after = final_names(text, result)
    assert sum(after.values()) == 100


def test_answer_swap_lines_are_recognized_by_the_screen(world):
    result = change_bracket(deck("gc 0", *WEAK), 2)
    lines = [m for line in result["answer"].split("\n") if (m := SWAP_LINE.match(line))]
    assert [(m["out"], m["into"]) for m in lines] == [
        (s.out.name, s.name) for s in result["plan"].swaps
    ]
    assert lines[0]["why_out"] == "Game Changer" and lines[0]["why_in"]


def test_deck_already_there_changes_nothing(world):
    result = change_bracket(deck(*WEAK), 1)
    assert result["plan"] is None
    assert "já é Bracket 1" in result["answer"] and "# Cortes" not in result["answer"]


def test_says_when_combos_were_not_checked(world):
    world.down = True
    answer = change_bracket(deck("gc 0", *WEAK), 2)["answer"]
    assert "não conferi combos" in answer and "Combos conferidos" not in answer


def test_typed_commander_and_unknown_cards(world):
    text = "1x Elfa Líder\n1x Nada Disso\n1x draw 30"
    assert "comandante" in change_bracket(text, 2)["error"]
    result = change_bracket(text, 2, commander_name="Elfa Líder")
    assert result["ok"] and "Nada Disso" in result["answer"]
    assert "A lista tem 3 cartas" in result["answer"]


def test_pasted_list_is_rebuilt_from_the_conversation(world):
    text = deck("gc 0", *WEAK)
    result = change_bracket(text, 2)
    messages = [
        {"role": "assistant", "content": "# Deck\n1x Opt"},
        {"role": "user", "content": f"Quero mudar o bracket desta lista para 2.\n\n{text}"},
        {"role": "assistant", "content": result["answer"]},
    ]
    rebuilt = {c["name"]: c["qty"] for c in rebuild_from_messages(messages)}
    assert rebuilt == final_names(text, result)


def test_spellbook_reads_flags_and_two_card_combos(monkeypatch):
    def item(names, *, relevant=True, arguably=True, requires=()):
        return {
            "combo": {"uses": [{"card": {"name": n}} for n in names], "requires": list(requires)},
            "relevant": relevant, "borderlineRelevant": relevant, "arguablyTwoCard": arguably,
            "definitelyTwoCard": False,
        }

    payload = {
        "cards": [{"card": {"name": "Fire // Ice"}, "gameChanger": True, "massLandDenial": False,
                   "extraTurn": False}],
        "combos": [item(["B", "A"]), item(["A", "B", "C"]), item(["D", "E", "F"], arguably=False),
                   item(["G", "H"], relevant=False)],
    }

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return payload

    sent = {}
    monkeypatch.setattr(spellbook.requests, "post", lambda url, **kw: sent.update(kw) or Response())
    report = spellbook.classify_deck(["X"], ["A", "B"])
    assert report.flags == {"fire": frozenset({"game_changers"})}
    assert report.combos == (Combo(("A", "B"), True), Combo(("A", "B", "C"), False))
    assert sent["json"] == {"commanders": [{"card": "X"}], "main": [{"card": "A"}, {"card": "B"}]}

    def fail(url, **kw):
        raise requests.ConnectionError

    monkeypatch.setattr(spellbook.requests, "post", fail)
    assert spellbook.classify_deck([], ["A"]) is None
