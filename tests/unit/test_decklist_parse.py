"""Testes unitários do parser de decklists."""

from __future__ import annotations

import pytest

from services.decklist_parse import (
    is_cut_section,
    normalize_pasted_text,
    parse_card_line,
    parse_decklist_text,
    parse_pasted_decklist,
    parse_pasted_sections,
)


class TestParseCardLine:
    def test_basic_qty(self):
        assert parse_card_line("1x Sol Ring") == (1, "Sol Ring")

    def test_uppercase_x_and_tags(self):
        assert parse_card_line("2X Path to Exile (cmm) [Removal]") == (2, "Path to Exile")

    def test_invalid(self):
        assert parse_card_line("") is None
        assert parse_card_line("# Ramp") is None
        assert parse_card_line("Sol Ring") is None


class TestParseDecklistText:
    def test_blocks_and_prose(self):
        text = (
            "Aqui vai o pacote de ramp:\n"
            "\n"
            "# Ramp\n"
            "1x Sol Ring\n"
            "1x Arcane Signet\n"
            "\n"
            "Depois olhamos draw.\n"
            "# Draw\n"
            "1x Rhystic Study\n"
        )
        parsed = parse_decklist_text(text)
        assert parsed.has_structured_list
        assert "pacote de ramp" in parsed.prose_before
        assert [b.title for b in parsed.blocks] == ["Ramp", "Draw"]
        assert parsed.blocks[0].cards == [(1, "Sol Ring"), (1, "Arcane Signet")]
        assert parsed.blocks[1].cards == [(1, "Rhystic Study")]

    def test_blank_line_ends_block(self):
        text = "# Lands\n1x Island\n\ntexto depois\n"
        parsed = parse_decklist_text(text)
        assert len(parsed.blocks) == 1
        assert parsed.blocks[0].cards == [(1, "Island")]
        assert "texto depois" in parsed.prose_after

    def test_empty_header_block_discarded(self):
        text = "# Empty\n\n# Real\n1x Forest\n"
        parsed = parse_decklist_text(text)
        assert [b.title for b in parsed.blocks] == ["Real"]


class TestParsePastedDecklist:
    def test_mixed_formats(self):
        text = "# Ignore\n1x Sol Ring\nCounterspell\n\n2x Negate\n"
        assert parse_pasted_decklist(text) == [
            (1, "Sol Ring"),
            (1, "Counterspell"),
            (2, "Negate"),
        ]

    def test_quantity_without_x_keeps_the_number(self):
        assert parse_pasted_decklist("14 Island\n1 Sol Ring") == [
            (14, "Island"),
            (1, "Sol Ring"),
        ]

    def test_moxfield_and_arena_exports(self):
        text = (
            "Commander\n1 Niv-Mizzet, Parun (GRN) 192 *F*\n\n"
            "Deck\n1 Sol Ring (CMM) 464\n1 Fire // Ice (MH2) 290\n10 Island (UST) 213a\n4 Island\n"
            "\nSideboard\n1 Negate\n"
        )
        assert parse_pasted_decklist(text) == [
            (1, "Niv-Mizzet, Parun"),
            (1, "Sol Ring"),
            (1, "Fire // Ice"),
            (14, "Island"),
        ]

    def test_counted_headings_and_bullets(self):
        text = "Terrenos (36)\n- 2 Island\nCriaturas (1):\n* 1x Baral, Chief of Compliance [Ramp]"
        assert parse_pasted_sections(text) == [
            ("Terrenos", 2, "Island"),
            ("Criaturas", 1, "Baral, Chief of Compliance"),
        ]

    def test_archidekt_export_keeps_categories_and_drops_out_of_deck_cards(self):
        text = (
            "1x Abominable Treefolk (mh1) 194 [Creature,Tap Down,Interaction]\n"
            "1x Arcum's Astrolabe (plst) MH1-220 [Maybeboard{noDeck}{noPrice}] ^Don't Have,#f47373^\n"
            "1x Winter's Chill (ice) 107 [RLY DEBATING{noDeck}{noPrice}]\n"
            "1x Negate (m20) 69 [Sideboard]\n"
            "1x Opt (dom) 60 [Instant,Maybeboard{noDeck}{noPrice}]\n"
            "1x Bitterblossom (mma) 1 [Tokens]\n"
            "1x Jorn, God of Winter // Kaldring, the Rimestaff (khm) 317 *F* [Commander{top}]\n"
            "7x Snow-Covered Forest (mh1) 254 [Land]\n"
            "1x Snow-Covered Forest (sld) 5 *F* [Foils]\n"
            "1x Shock (m21) 159 [Cuts]\n"
        )
        assert parse_pasted_sections(text) == [
            ("Creature", 1, "Abominable Treefolk"),
            ("Instant", 1, "Opt"),
            ("Categoria Tokens", 1, "Bitterblossom"),
            ("Comandante", 1, "Jorn, God of Winter // Kaldring, the Rimestaff"),
            ("Land", 8, "Snow-Covered Forest"),
            ("Outros", 1, "Shock"),
        ]

    def test_normalized_text_reads_back_the_same(self):
        text = "Deck\n14 Ilha\n1 Sol Ring"
        normalized = normalize_pasted_text(text, {"ilha": "Island"})
        assert normalized == "# Deck\n14x Island\n1x Sol Ring"
        assert parse_pasted_decklist(normalized) == [(14, "Island"), (1, "Sol Ring")]


@pytest.mark.parametrize(
    "title,expected",
    [("Cortes", True), ("Saídas (3)", True), ("Sugestões de corte:", True), ("Cuts", True),
     ("Remoções", False), ("Entradas", False), ("Entradas após os cortes", False), ("", False)],
)
def test_cut_sections(title, expected):
    assert is_cut_section(title) is expected
