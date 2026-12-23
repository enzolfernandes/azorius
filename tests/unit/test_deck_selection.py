"""Escolha das 99 cartas com um conjunto fictício e determinístico."""

from __future__ import annotations

import pytest

from services import deck_engine
from services.deck_assembly import extract_entries_from_text
from services.deck_brackets import bracket_flags
from services.deck_selection import (
    BRACKET_CURVES,
    build_candidates,
    land_colors,
    role_quotas,
    select_deck,
)
from services.deck_themes import commander_themes, synergy_score

ELVES = {
    "name": "Elfa Líder", "color_identity": ["G", "B"], "type_line": "Legendary Creature — Elf Noble",
    "oracle_text": "Whenever Elfa Líder attacks, create a 1/1 green Elf Warrior creature token.",
}
TEXTS = {
    "ramp": "{T}: Add {G}.",
    "draw": "Draw two cards.",
    "removal": "Destroy target creature.",
    "board_wipe": "Destroy all creatures.",
}


def card(name, *, rank, usd=1.0, cmc=2, text="", type_line="Sorcery", identity=("G",), **extra):
    return {
        "name": name, "color_identity": list(identity), "mana_cost": "{1}{G}", "cmc": cmc,
        "prices": {"usd": usd}, "type_line": type_line, "oracle_text": text,
        "edhrec_rank": rank, "produced_mana": [], "game_changer": False, **extra,
    }


def make_pool():
    pool = []
    for role, text in TEXTS.items():
        for i in range(40):
            # As mais jogadas são as mais caras.
            pool.append(card(f"{role} {i}", rank=10 + i * 40, usd=round(20 / (i + 1), 2),
                             cmc=1 + i % 6, text=text))
    for i in range(80):
        pool.append(card(f"elf {i}", rank=100 + i * 60, usd=round(30 / (i + 1), 2), cmc=1 + i % 6,
                         type_line="Creature — Elf Druid"))
        pool.append(card(f"staple {i}", rank=1 + i, usd=0.1, cmc=1 + i % 6, type_line="Creature — Bear"))
    for i in range(40):
        pool.append(card(f"land {i}", rank=5 + i * 30, usd=3.0, cmc=0, type_line="Land",
                         identity=("G", "B"), produced_mana=["G", "B"]))
        pool.append(card(f"rock land {i}", rank=2 + i, cmc=0, type_line="Land", identity=(),
                         produced_mana=["C"]))
    return pool


def run(bracket=3, budget=None, pool=None, price_of=None, commander=ELVES, game_changers=frozenset()):
    price_of = price_of or (lambda c: (c["prices"]["usd"], "ligamagic"))
    candidates = build_candidates(
        pool or make_pool(), commander=commander, themes=commander_themes(commander),
        bracket=bracket, game_changers=game_changers, estimate=lambda c: c["prices"]["usd"],
    )
    return select_deck(candidates, commander=commander, bracket=bracket, budget=budget,
                       price_of=price_of, game_changers=game_changers)


def size(selection):
    return len(selection.chosen) + sum(selection.basics.values())


@pytest.mark.parametrize("bracket", [1, 2, 3, 4, 5])
def test_every_bracket_gives_99_cards_in_role_quotas(bracket):
    selection = run(bracket)
    assert size(selection) == 99 and selection.missing_spells == 0
    lands = BRACKET_CURVES[bracket][0]
    assert len(selection.lands) + sum(selection.basics.values()) == lands
    for role, amount in role_quotas(99 - lands).items():
        assert sum(c.role == role for c in selection.spells) == amount


def test_unlimited_budget_picks_best_not_cheapest():
    names = {c.name for c in run().chosen}
    assert {"ramp 0", "draw 0", "removal 0", "board_wipe 0", "elf 0"} <= names


def test_commander_theme_beats_generic_staples():
    synergy = [c.name for c in run().spells if c.role == "synergy"]
    assert all(name.startswith("elf") for name in synergy)


def test_budget_is_only_a_ceiling():
    free = run()
    assert run(budget=free.total + 1).total == free.total
    assert run(budget=1_000_000).total == free.total


@pytest.mark.parametrize("budget", [60, 120, 200])
def test_budget_is_respected_and_mostly_used(budget):
    selection = run(budget=budget)
    assert not selection.over_budget
    assert budget * 0.85 <= selection.total <= budget
    assert size(selection) == 99


def test_impossible_budget_is_reported():
    assert run(budget=1).over_budget


def test_real_price_overrides_estimate():
    """A estimativa promete barato; a loja cobra caro em todas as cartas "ramp"."""
    def price_of(c):
        factor = 10 if c["name"].startswith("ramp") else 1
        return c["prices"]["usd"] * factor, "ligamagic"

    selection = run(budget=300, price_of=price_of)
    assert not selection.over_budget
    assert sum(price_of(c.card)[0] for c in selection.chosen) <= 300


def test_card_without_price_leaves_only_when_there_is_a_limit():
    def price_of(c):
        return (None, None) if c["name"] == "ramp 0" else (c["prices"]["usd"], "ligamagic")

    assert "ramp 0" in {c.name for c in run(price_of=price_of).chosen}
    assert "ramp 0" not in {c.name for c in run(budget=500, price_of=price_of).chosen}


@pytest.mark.parametrize("bracket,limit", [(1, 0), (2, 0), (3, 3), (4, 6), (5, 10)])
def test_game_changer_limits(bracket, limit):
    names = frozenset(f"elf {i}" for i in range(10))
    used = [c for c in run(bracket, game_changers=names).chosen if c.name in names]
    assert len(used) == limit


def test_bracket_changes_curve_and_land_denial():
    def average(selection):
        return sum(c.card["cmc"] for c in selection.spells) / len(selection.spells)

    assert average(run(5)) < average(run(1))
    armageddon = card("Armageddon", rank=1, text="Destroy all lands.")
    pool = [*make_pool(), armageddon]
    assert "Armageddon" not in {c.name for c in run(4, pool=pool).chosen}
    assert "Armageddon" in {c.name for c in run(5, pool=pool).chosen}
    assert bracket_flags({"name": "Mana Vault"}, frozenset()) == {"fast_mana"}


def test_off_color_cards_and_useless_lands_stay_out():
    pool = [
        *make_pool(),
        card("azul", rank=1, text="Draw two cards.", identity=("U",)),
        card("fetch azul", rank=1, type_line="Land", identity=(),
             text="{T}, Sacrifice: Search your library for an Island or Forest card"),
    ]
    selection = run(pool=pool)
    names = {c.name for c in selection.chosen}
    assert not names & {"azul", "fetch azul"}
    assert sum(name.startswith("rock land") for name in names) <= 4
    assert set(selection.basics) == {"Forest", "Swamp"}
    assert land_colors({"oracle_text": "Search your library for a basic land card"}, {"G"}) == {"G"}


def test_colorless_commander_gets_wastes():
    pool = [{**c, "color_identity": []} for c in make_pool()]
    commander = {"name": "X", "color_identity": [], "type_line": "Legendary Creature — Eldrazi", "oracle_text": ""}
    selection = run(pool=pool, commander=commander)
    assert size(selection) == 99 and set(selection.basics) == {"Wastes"}


def test_colorless_commander_skips_rocks_that_need_a_color():
    commander = {"name": "X", "color_identity": [], "type_line": "Legendary Creature — Eldrazi", "oracle_text": ""}
    signet = card("Arcane Signet", rank=2, identity=(), type_line="Artifact",
                  text="{T}: Add one mana of any color in your commander's color identity.")
    names = {c.name for c in candidates_for([signet], commander)}
    assert names == set()
    assert {c.name for c in candidates_for([signet], ELVES)} == {"Arcane Signet"}


def candidates_for(pool, commander):
    return build_candidates(
        pool, commander=commander, themes=[], bracket=3, game_changers=frozenset(),
        estimate=lambda c: c["prices"]["usd"],
    )


def themes_of(type_line, text, name="Fulano, Teste"):
    return {t.key for t in commander_themes({"name": name, "type_line": type_line, "oracle_text": text})}


def test_themes_read_from_commander_text():
    assert themes_of("Legendary Creature — Dragon Wizard",
                     "This spell can't be countered.\nWhenever you draw a card, Fulano deals 1 damage to any target.\n"
                     "Whenever a player casts an instant or sorcery spell, you draw a card.") >= {
        "draw_matters", "spells", "burn"}
    assert "tribe:elf" in themes_of("Legendary Creature — Elf", "Tap ten untapped Elves you control: win.")
    assert "tribe:elf" not in themes_of("Legendary Creature — Elf", "Flying")
    assert "tribe:merfolk" in themes_of("Legendary Creature — Merfolk", "Other Merfolk you control get +1/+1.")
    assert themes_of("Legendary Creature — Bear", "") == set()
    # Descartar como custo (Kozilek) não pede mais cartas que descartam.
    assert "discard" not in themes_of("Legendary Creature — Eldrazi",
                                      "Discard a card with mana value X: Counter target spell with mana value X.")
    assert "discard" in themes_of("Legendary Creature — Rat", "Whenever an opponent discards a card, draw a card.")


def test_synergy_ignores_reminder_text():
    themes = commander_themes(ELVES)
    assert synergy_score({"type_line": "Creature — Elf", "oracle_text": ""}, themes) >= 1
    assert synergy_score({"type_line": "Instant", "oracle_text": "Draw. (Elf)"}, themes) == 0


# --- motor completo, com o Scryfall e a LigaMagic simulados ---

@pytest.fixture
def fake_services(monkeypatch):
    pool = make_pool()

    def search(query, max_cards=175):
        return [] if query == "is:gamechanger" else pool

    monkeypatch.setattr(deck_engine, "search_cards", search)
    monkeypatch.setattr(deck_engine, "fetch_commander", lambda name: dict(ELVES))
    monkeypatch.setattr(deck_engine, "is_valid_commander", lambda name: True)
    monkeypatch.setattr(deck_engine, "fetch_ligamagic_brl", lambda name: None)
    monkeypatch.setattr(deck_engine, "cheapest_usd", lambda names: {})
    return monkeypatch


def test_engine_exports_100_cards_and_says_what_it_does_not_know(fake_services):
    result = deck_engine.build_autopilot_deck("elfa", 3, None)
    assert result["ok"]
    entries = extract_entries_from_text(result["export"])
    assert sum(qty for _section, qty, _name in entries) == 100
    notes = " ".join(result["notes"])
    assert "tribo Elf" in notes and "estimativas" in notes and "Game Changers" in notes


def test_engine_looks_for_another_printing_when_price_is_missing(fake_services):
    pool = make_pool()
    pool[0]["prices"]["usd"] = None
    asked = []

    def cheapest(names):
        asked.extend(names)
        return {pool[0]["name"].lower(): 2.0}

    fake_services.setattr(deck_engine, "search_cards", lambda query, max_cards=175: pool)
    fake_services.setattr(deck_engine, "cheapest_usd", cheapest)
    deck_engine.fetch_candidate_pool(dict(ELVES), [])
    assert asked == [pool[0]["name"]] and pool[0]["prices"]["usd"] == 2.0


def test_engine_errors_are_explicit(fake_services):
    assert "Não cabe" in deck_engine.build_autopilot_deck("elfa", 3, 5.0)["error"]
    fake_services.setattr(deck_engine, "search_cards", lambda query, max_cards=175: None)
    assert "Scryfall" in deck_engine.build_autopilot_deck("elfa", 3, None)["error"]
    fake_services.setattr(deck_engine, "is_valid_commander", lambda name: False)
    assert "não pode ser comandante" in deck_engine.build_autopilot_deck("elfa", 3, None)["error"]


def test_price_source_is_honest():
    assert deck_engine.price_source(["ligamagic", "ligamagic"]) == "ligamagic"
    assert deck_engine.price_source(["ligamagic", "estimated"]) == "mixed"
    assert deck_engine.price_source([None]) is None
