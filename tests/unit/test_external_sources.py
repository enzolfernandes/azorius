"""Scryfall e LigaMagic simulados: ritmo, cache e quedas."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
import requests

from services import deck_engine, ligamagic_prices, scryfall_api


def reply(status=200, payload=None, text=""):
    return SimpleNamespace(status_code=status, json=lambda: payload, text=text)


@pytest.fixture
def scryfall(monkeypatch):
    """Fila de respostas; registra as chamadas e as esperas."""
    log = SimpleNamespace(calls=[], sleeps=[], replies=[])
    monkeypatch.setattr(scryfall_api, "_card_cache", {})
    monkeypatch.setattr(scryfall_api, "_next_request_at", 0.0)
    monkeypatch.setattr(scryfall_api.time, "sleep", log.sleeps.append)

    def call(url, **kwargs):
        log.calls.append((url, kwargs))
        return log.replies.pop(0)

    monkeypatch.setattr(scryfall_api.requests, "get", call)
    monkeypatch.setattr(scryfall_api.requests, "post", call)
    return log


def test_requests_are_half_a_second_apart_and_429_waits(scryfall):
    scryfall.replies = [reply(payload={"data": []}), reply(429), reply(payload={"data": []})]
    scryfall_api.search_cards("a")
    scryfall_api.search_cards("b")
    assert scryfall.sleeps[1] == pytest.approx(0.5, abs=0.05)
    assert scryfall.sleeps[2] >= 30


def test_search_tells_empty_from_failure(scryfall):
    scryfall.replies = [reply(404), reply(500)]
    assert scryfall_api.search_cards("x") == []
    assert scryfall_api.search_cards("x") is None


def test_search_follows_pages(scryfall):
    scryfall.replies = [
        reply(payload={"data": [{"name": "A"}], "has_more": True, "next_page": "https://p2"}),
        reply(payload={"data": [{"name": "B"}], "has_more": False}),
    ]
    assert [c["name"] for c in scryfall_api.search_cards("x")] == ["A", "B"]


def test_prefetch_saves_individual_lookups(scryfall):
    scryfall.replies = [
        reply(payload={"data": [{"name": "Fire // Ice", "cmc": 4}, {"name": "Opt", "cmc": 1}]})
    ]
    scryfall_api.prefetch_cards(["Fire // Ice", "Opt", "opt"])
    assert scryfall.calls[0][1]["json"] == {
        "identifiers": [{"name": "Fire"}, {"name": "Opt"}, {"name": "opt"}]
    }
    assert scryfall_api.fetch_card_market_info("opt")["cmc"] == 1
    assert scryfall_api.fetch_card_market_info("Fire")["name"] == "Fire // Ice"
    assert len(scryfall.calls) == 1


def test_card_whose_main_printing_has_no_price_uses_the_cheapest_one(scryfall):
    archive = {"name": "Hedron Archive", "prices": {"usd": None}}
    scryfall.replies = [
        reply(payload={"data": [archive]}),
        reply(payload={"data": [{"name": "Hedron Archive", "prices": {"usd": "0.23"}}]}),
    ]
    scryfall_api.prefetch_cards(["Hedron Archive"])
    assert scryfall_api.fetch_card_market_info("Hedron Archive")["usd"] == 0.23
    assert scryfall_api.fetch_card_market_info("Hedron Archive")["usd"] == 0.23
    assert len(scryfall.calls) == 2


def test_cheapest_price_ignores_other_cards_with_a_similar_face(scryfall):
    scryfall.replies = [reply(payload={"data": [
        {"name": "Naktamun Lorespinner // Wheel of Fortune", "prices": {"usd": "1.81"}},
        {"name": "Wheel of Fortune", "prices": {"usd": "400.01"}},
        # A mais barata às vezes só existe em foil.
        {"name": "Expedition Map", "prices": {"usd": None, "usd_foil": "1.34"}},
        {"name": "Zhulodok, Void Gorger", "prices": {"usd": None, "usd_foil": None}},
    ]})]
    names = ["Wheel of Fortune", "Expedition Map", "Zhulodok, Void Gorger"]
    assert scryfall_api.cheapest_usd(names) == {"wheel of fortune": 400.01, "expedition map": 1.34}


@pytest.fixture
def ligamagic(monkeypatch, isolated_data_dir):
    monkeypatch.setattr(ligamagic_prices, "_paused_until", 0.0)
    monkeypatch.setattr(ligamagic_prices, "_misses", {})
    calls = []

    def use(result):
        def get(url, **kwargs):
            calls.append(url)
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(ligamagic_prices.requests, "get", get)
        return calls

    return use


@pytest.mark.parametrize("result", [requests.ConnectTimeout(), reply(403), reply(429)])
def test_ligamagic_down_is_asked_only_once(ligamagic, result):
    calls = ligamagic(result)
    assert [ligamagic_prices.fetch_ligamagic_brl(n) for n in ("Opt", "Shock")] == [None, None]
    assert len(calls) == 1
    assert "estimativas" in ligamagic_prices.get_last_warning()


def test_ligamagic_price_is_cached(ligamagic):
    calls = ligamagic(reply(text='<span class="preco">R$ 1.234,50</span>'))
    assert ligamagic_prices.fetch_ligamagic_brl("Opt") == 1234.5
    assert ligamagic_prices.fetch_ligamagic_brl("Opt") == 1234.5
    assert len(calls) == 1


def test_loose_price_on_the_page_is_not_taken_as_the_card_price(ligamagic):
    ligamagic(reply(text="<p>Frete a partir de R$ 9,90</p>"))
    assert ligamagic_prices.fetch_ligamagic_brl("Opt") is None


def test_set_cards_follow_pages_and_keep_the_printed_name(scryfall, monkeypatch):
    monkeypatch.setattr(scryfall_api, "_sets_cache", {})
    knife = {"name": "Blackblade Reforged", "flavor_name": "Crysknife", "reprint": True,
             "released_at": "2026-11-30", "edhrec_rank": 367, "oracle_text": "Equip"}
    paul = {"name": "Paul Atreides, Ducal Heir", "reprint": False, "mana_cost": "{1}{W}"}
    scryfall.replies = [
        reply(payload={"data": [paul], "has_more": True, "next_page": "p2", "total_cards": 3026}),
        reply(payload={"data": [knife], "has_more": False, "total_cards": 3026}),
    ]
    cards, total = scryfall_api.fetch_set_cards("sld")
    assert total == 3026 and [c["is_new"] for c in cards] == [True, False]
    assert cards[1]["printed_as"] == "Crysknife" and cards[1]["rank"] == 367
    params = scryfall.calls[0][1]["params"]
    assert (params["order"], params["unique"]) == ("released", "prints")
    assert not scryfall_api._card_cache  # o preço da impressão especial não vaza
    assert scryfall_api.fetch_set_cards("sld")[1] == 3026 and len(scryfall.calls) == 2


def test_set_list_skips_tokens_and_digital_sets(scryfall, monkeypatch):
    monkeypatch.setattr(scryfall_api, "_sets_cache", {})
    scryfall.replies = [reply(500), reply(payload={"data": [
        {"code": "fra", "name": "Reality Fracture", "set_type": "expansion", "released_at": "2026-10-02"},
        {"code": "tfra", "name": "Reality Fracture Tokens", "set_type": "token"},
        {"code": "yfra", "name": "Alchemy", "set_type": "alchemy", "digital": True},
    ]})]
    assert scryfall_api.list_sets() == []  # a falha não fica guardada
    assert [s["code"] for s in scryfall_api.list_sets()] == ["fra"]


def test_official_notes_are_dated_cached_and_tell_failure_from_none(scryfall, monkeypatch):
    monkeypatch.setattr(scryfall_api, "_rulings_cache", {})
    scryfall.replies = [
        reply(payload={"data": [
            {"name": "Opt", "rulings_uri": "https://r/opt"}, {"name": "Shock"},
        ]}),
        reply(500),
        reply(payload={"data": [
            {"source": "wotc", "published_at": "2020-01-01", "comment": "Official."},
            {"source": "scryfall", "published_at": "2021-01-01", "comment": "Site note."},
        ]}),
    ]
    first = deck_engine.lookup_card_rulings(["Opt", "Shock"])
    assert [c["rulings"] for c in first["cards"]] == [None, []]
    for _ in range(2):
        assert scryfall_api.fetch_card_rulings("Opt")["rulings"] == ["(2020-01-01) Official."]
    assert len(scryfall.calls) == 3


def test_notes_lookup_has_a_ceiling(monkeypatch):
    monkeypatch.setattr(deck_engine, "prefetch_cards", lambda names: None)
    monkeypatch.setattr(
        deck_engine, "fetch_card_rulings", lambda name: {"name": name, "rulings": []}
    )
    names = [f"Card {i}" for i in range(deck_engine.MAX_RULINGS_CARDS + 2)]
    result = deck_engine.lookup_card_rulings([*names, names[0]])
    assert len(result["cards"]) == deck_engine.MAX_RULINGS_CARDS
    assert result["skipped"] == names[-2:]
