"""Importar e exportar decks do Archidekt, sem rede."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
import requests

from services import archidekt
from services.archidekt import (
    ArchidektError,
    deck_id_from_link,
    fetch_archidekt_deck,
    format_archidekt_export,
)
from services.deck_assembly import extract_entries_from_text, merge_entries
from services.decklist_parse import normalize_pasted_text, parse_pasted_sections

LINK = "https://archidekt.com/decks/123/meu_deck"


def card(name, categories, qty=1, **extra):
    """Carta no formato que a API devolve, só com os campos usados."""
    oracle = {"name": name, "layout": "normal", "types": ["Creature"], "defaultCategory": None}
    oracle.update(extra.pop("oracle", {}))
    return {
        "quantity": qty,
        "categories": categories,
        "companion": False,
        "deletedAt": None,
        "card": {"oracleCard": oracle},
        **extra,
    }


def deck(cards, categories=(), **extra):
    names = {"Commander": True, "Sideboard": True, "Maybeboard": False, **dict(categories)}
    return {
        "id": 123,
        "name": "Meu deck",
        "private": False,
        "owner": {"username": "fulano"},
        "categories": [{"name": n, "includedInDeck": inside} for n, inside in names.items()],
        "cards": cards,
        "customCards": [],
        **extra,
    }


@pytest.fixture
def site(monkeypatch):
    """Resposta única do site; `site.calls` guarda o que foi pedido."""
    state = SimpleNamespace(calls=[], status=200, payload=None, error=None)

    def get(url, **kwargs):
        state.calls.append(url)
        if state.error:
            raise state.error

        def json():
            if state.payload is None:
                raise ValueError("não é JSON")
            return state.payload

        return SimpleNamespace(status_code=state.status, json=json)

    monkeypatch.setattr(archidekt.requests, "get", get)
    return state


def imported(site, cards, categories=(), **extra):
    site.payload = deck(cards, categories, **extra)
    return fetch_archidekt_deck(LINK)


@pytest.mark.parametrize(
    "link",
    [
        LINK,
        "archidekt.com/decks/123",
        "  https://www.archidekt.com/decks/123#comentarios ",
        "http://archidekt.com/decks/123/meu_deck?view=text",
        "https://archidekt.com/api/decks/123/",
    ],
)
def test_reads_the_deck_number_from_the_link(link):
    assert deck_id_from_link(link) == 123


@pytest.mark.parametrize(
    "link",
    [
        "",
        "123",
        "https://archidekt.com/",
        "https://archidekt.com/folders/123",
        "https://moxfield.com/decks/123",
        "https://archidekt.com.exemplo.com/decks/123",
        "https://exemplo.com/?u=archidekt.com/decks/123",
        "https://[archidekt.com/decks/123",
    ],
)
def test_other_links_are_refused_without_touching_the_network(site, link):
    with pytest.raises(ArchidektError, match="link"):
        fetch_archidekt_deck(link)
    assert site.calls == []


def test_keeps_commander_quantities_and_categories(site):
    result = imported(
        site,
        [
            card("Forest", ["Land"], qty=7),
            card("Sol Ring", ["Ramp", "Artifact"]),
            card("Jorn, God of Winter // Kaldring, the Rimestaff", ["Commander"]),
        ],
    )
    assert site.calls == ["https://archidekt.com/api/decks/123/"]
    assert result.commander == "Jorn, God of Winter // Kaldring, the Rimestaff"
    assert (result.name, result.owner, result.total) == ("Meu deck", "fulano", 9)
    assert result.url == "https://archidekt.com/decks/123"
    assert parse_pasted_sections(result.text) == [
        ("Comandante", 1, "Jorn, God of Winter // Kaldring, the Rimestaff"),
        ("Land", 7, "Forest"),
        ("Ramp", 1, "Sol Ring"),
    ]


def test_leaves_out_what_is_not_in_the_deck(site):
    result = imported(
        site,
        [
            card("Opt", ["Instant", "Maybeboard"]),  # só a primeira categoria decide
            card("Negate", ["Sideboard"]),  # marcado como "no deck" por muitos usuários
            card("Shock", ["Maybeboard", "Instant"]),
            card("Winter's Chill", ["Em dúvida"]),
            card("Treasure", ["Ramp"], oracle={"layout": "token", "types": ["Token"]}),
            card("Lurrus of the Dream-Den", ["Creature"], companion=True),
            card("Duress", ["Sorcery"], deletedAt="2026-01-01T00:00:00Z"),
        ],
        {"Em dúvida": False},
    )
    assert parse_pasted_sections(result.text) == [("Instant", 1, "Opt")]
    assert result.total == 1


def test_same_card_in_two_printings_is_added_up(site):
    result = imported(
        site,
        [card("Forest", ["Land"], qty=7), card("Forest", ["Foils"], qty=2), card("Opt", ["Draw"])],
    )
    assert parse_pasted_sections(result.text) == [("Land", 9, "Forest"), ("Draw", 1, "Opt")]


def test_category_names_the_parser_reads_differently_do_not_drop_cards(site):
    result = imported(
        site,
        [
            card("Bitterblossom", ["Tokens"]),
            card("Opt", ["Cuts"]),
            card("Hardened Scales", ["+1/+1 Counters"]),
            card("Shock", ["(30) Plano"]),
        ],
    )
    text = normalize_pasted_text(result.text)
    assembled = merge_entries([], extract_entries_from_text(text))
    assert {c["name"]: c["section"] for c in assembled} == {
        "Bitterblossom": "Categoria Tokens",
        "Opt": "Outros",
        "Hardened Scales": "+1/+1 Counters",
        "Shock": "(30) Plano",
    }


def test_card_without_category_uses_the_sites_default(site):
    result = imported(
        site,
        [
            card("Mana Crypt", None, oracle={"defaultCategory": "Ramp"}),
            card("Dark Depths", [], oracle={"types": ["Land"]}),
        ],
    )
    assert parse_pasted_sections(result.text) == [("Ramp", 1, "Mana Crypt"), ("Land", 1, "Dark Depths")]


def test_partners_are_both_commanders(site):
    result = imported(
        site, [card("Tymna the Weaver", ["Commander"]), card("Thrasios, Triton Hero", ["Commander"])]
    )
    assert result.commander == "Tymna the Weaver + Thrasios, Triton Hero"


def test_warns_about_custom_cards_and_missing_commander(site):
    result = imported(site, [card("Opt", ["Draw"])], customCards=[{"name": "Inventada"}])
    assert result.commander == ""
    assert any("personalizada" in note for note in result.notes)
    assert any("comandante" in note for note in result.notes)


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_missing_or_private_deck_says_what_to_do(site, status):
    site.status, site.payload = status, {"error": "Deck not found."}
    with pytest.raises(ArchidektError, match="privado"):
        fetch_archidekt_deck(LINK)


def test_private_flag_is_respected(site):
    with pytest.raises(ArchidektError, match="privado"):
        imported(site, [card("Opt", ["Draw"])], private=True)


@pytest.mark.parametrize("status", [403, 429])
def test_refusal_by_the_site_is_not_retried(site, status):
    site.status = status  # sem JSON: é a página de bloqueio, não a API
    with pytest.raises(ArchidektError, match="recusou"):
        fetch_archidekt_deck(LINK)
    assert len(site.calls) == 1


def test_site_down(site):
    site.status = 502
    with pytest.raises(ArchidektError, match="fora do ar"):
        fetch_archidekt_deck(LINK)
    site.error = requests.ConnectionError()
    with pytest.raises(ArchidektError, match="fora do ar"):
        fetch_archidekt_deck(LINK)


@pytest.mark.parametrize("payload", [None, [], {"id": 1}, {"cards": [{"quantity": 1}]}])
def test_unexpected_answer_becomes_a_clear_error(site, payload):
    site.payload = payload
    with pytest.raises(ArchidektError, match="formato"):
        fetch_archidekt_deck(LINK)


def test_empty_deck(site):
    with pytest.raises(ArchidektError, match="nenhuma carta"):
        imported(site, [card("Opt", ["Maybeboard"])])


def test_export_uses_names_archidekt_keeps():
    text = format_archidekt_export(
        [
            {"name": "Lim-Dûl's Vault", "qty": 1, "section": "Remoção & Interação"},
            {"name": "Island", "qty": 7, "section": "Terrenos"},
            {"name": "Baral, Chief of Compliance", "qty": 1, "section": "Comandante"},
            {"name": "Opt", "qty": 1, "section": "+1/+1"},
            {"name": "Shock", "qty": 1, "section": "⚡"},
        ]
    )
    assert text == (
        "# Commander\n1x Baral, Chief of Compliance\n\n"
        "# Remocao e Interacao\n1x Lim-Dûl's Vault\n\n"
        "# Terrenos\n7x Island\n\n"
        "# 1 1\n1x Opt\n\n"
        "# Outros\n1x Shock\n"
    )


def test_export_of_empty_deck_is_empty():
    assert format_archidekt_export([]) == ""
