"""Ritmo do deck por partidas simuladas, com cartas fictícias."""

from __future__ import annotations

from services.deck_speed import enters_tapped, estimate_win_turn, is_tutor, speed_bracket
from tests.unit.test_deck_selection import card

FOREST = card("Forest", rank=1, type_line="Basic Land — Forest")
LEADER = card("Líder", rank=500, cmc=4, type_line="Creature — Elf")


def creatures(count, *, rank, cmc, prefix="bicho"):
    return [(card(f"{prefix} {i}", rank=rank, cmc=cmc, type_line="Creature — Elf"), 1) for i in range(count)]


def turn(cards, **kwargs):
    return estimate_win_turn([*cards, (FOREST, 37)], [LEADER], **kwargs)


def test_same_list_gives_the_same_turn_in_any_order():
    deck = [*creatures(30, rank=900, cmc=2), *creatures(32, rank=5000, cmc=5, prefix="grande")]
    assert turn(deck) == turn(deck[::-1])


def test_popular_cards_and_fast_mana_make_the_deck_faster():
    weak = turn(creatures(62, rank=20_000, cmc=4))
    strong = turn(creatures(62, rank=100, cmc=4))
    rocks = [
        (card(f"pedra {i}", rank=100, cmc=1, text="{T}: Add {C}{C}.", type_line="Artifact"), 1)
        for i in range(8)
    ]
    assert strong < weak
    assert turn([*creatures(54, rank=100, cmc=4), *rocks]) < strong


def test_two_card_combo_with_tutors_wins_earlier():
    tutors = [
        (card(f"tutor {i}", rank=100, cmc=1, text="Search your library for a card.", type_line="Sorcery"), 1)
        for i in range(8)
    ]
    deck = [*creatures(54, rank=5000, cmc=3), *tutors]
    assert turn(deck, combos=[("bicho 0", "bicho 1")]) < turn(deck) - 1
    # Combo que não está inteiro na lista não conta.
    assert turn(deck, combos=[("bicho 0", "Ausente")]) == turn(deck)


def test_bands_split_every_bracket():
    assert [speed_bracket(t) for t in (10, 9.9, 7.5, 7.4, 6, 5.9, 4.5, 4.4)] == [1, 2, 2, 3, 3, 4, 4, 5]


def test_reads_tapped_lands_and_tutors():
    assert enters_tapped(card("a", rank=1, text="This land enters tapped."))
    assert not enters_tapped(card("b", rank=1, text="This land enters tapped unless you control a Forest."))
    assert is_tutor(card("c", rank=1, text="Search your library for a creature card, reveal it."))
    assert not is_tutor(card("d", rank=1, text="Search your library for a basic land card."))
