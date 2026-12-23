"""Fluxos do Deckbuilder na interface, sem rede nem LLM reais."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from services import answers
from services.deck_assembly import total_cards
from tests.conftest import wait_for_answers, wait_for_errand
from tests.unit.test_deck_selection import ELVES, make_pool

APP = str(Path(__file__).resolve().parents[2] / "ui" / "app_page.py")


class FakeProvider:
    name = "openai"
    embed = None
    chat_answer = "# Cortes\n1x Shock\n\n# Entradas\n1x Opt"

    def quick_chat(self, system, user):
        return "Elfos crescem e atacam.\n# Ramp\n1x Carta Inventada"

    def chat_with_tools(self, *args, **kwargs):
        return self.chat_answer


@pytest.fixture
def app(isolated_data_dir, monkeypatch):
    st.cache_data.clear()
    st.cache_resource.clear()
    pool = make_pool()
    cards = {c["name"].lower(): c for c in pool}

    def info(name):
        base = cards.get(name.lower(), {"name": name, "type_line": "Instant", "oracle_text": ""})
        return {"mana_cost": "", "cmc": 1.0, "usd": 1.0, **base}

    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setattr("services.providers.get_provider", lambda settings: FakeProvider())
    monkeypatch.setattr("services.vector_db.initialize_db", lambda **kwargs: None)
    for module in ("deck_engine", "deck_upgrade", "ligamagic_prices"):
        monkeypatch.setattr(f"services.{module}.fetch_ligamagic_brl", lambda name: None)
    for module in ("deck_engine", "deck_upgrade", "scryfall_api"):
        monkeypatch.setattr(f"services.{module}.fetch_card_market_info", info)
        monkeypatch.setattr(f"services.{module}.prefetch_cards", lambda names: None)
    monkeypatch.setattr("services.scryfall_api.fetch_card_image_url", lambda name: None)
    monkeypatch.setattr("services.deck_engine.fetch_commander", lambda name: dict(ELVES))
    monkeypatch.setattr("services.deck_engine.is_valid_commander", lambda name: True)
    monkeypatch.setattr(
        "services.deck_engine.search_cards",
        lambda query, max_cards=175: [] if query == "is:gamechanger" else pool,
    )
    app = AppTest.from_file(APP, default_timeout=120).run()
    assert not app.exception
    app.session_state["app_mode"] = "Modo Deckbuilder"
    return app


def click(app, label, *, waits=True):
    next(b for b in app.button if b.label == label).click().run()
    if waits:
        wait_for_answers(app)
    assert not app.exception


def open_flow(app, flow):
    app.run()
    next(c for c in app.segmented_control if flow in c.options).set_value(flow).run()
    assert not app.exception


def generate(app):
    next(t for t in app.text_input if t.label == "Comandante").set_value("elfa")
    next(c for c in app.checkbox if "Sem limite" in c.label).check()
    click(app, "Gerar deck")


def test_quick_generation_keeps_official_list_and_notes(app):
    open_flow(app, "Geração rápida")
    generate(app)
    answer = app.session_state["deckbuilder_messages"][-1]["content"]
    assert "Elfos crescem" in answer and "Carta Inventada" not in answer
    assert "sem limite" in answer and "estimativas" in answer
    assert total_cards(app.session_state["assembled_deck"]) == 100
    # No celular aparece uma coluna por vez: depois de gerar, a do deck.
    assert app.session_state["deck_pane"] == "Deck"
    generate(app)
    assert total_cards(app.session_state["assembled_deck"]) == 100


def test_leaving_the_screen_does_not_stop_the_generation(app, monkeypatch, isolated_data_dir):
    release, built = threading.Event(), []

    def slow_intro(self, system, user):
        built.append(user)
        assert release.wait(20)
        return "Elfos crescem e atacam."

    monkeypatch.setattr(FakeProvider, "quick_chat", slow_intro)
    open_flow(app, "Geração rápida")
    next(t for t in app.text_input if t.label == "Comandante").set_value("elfa")
    try:
        next(b for b in app.button if b.label == "Gerar deck").click().run()
        # Já está no histórico, e não há como pedir de novo.
        assert any(b.icon == "spinner" and "Geração rápida" in b.label for b in app.button)
        assert next(b for b in app.button if b.label == "Gerar deck").disabled
        app.segmented_control(key="app_mode").set_value("Configurações").run()
        app.radio(key="ui_skin").set_value("fundo").run()
        app.segmented_control(key="app_mode").set_value("Modo Deckbuilder").run()
        assert not app.exception and not app.error
        assert any("az-doing" in e.proto.body for e in app.main if e.type == "html")
        app.segmented_control(key="app_mode").set_value("Modo Juiz").run()
    finally:
        release.set()
    wait_for_answers()
    app.segmented_control(key="app_mode").set_value("Modo Deckbuilder").run()
    assert not app.exception
    assert total_cards(app.session_state["assembled_deck"]) == 100
    assert app.session_state["deck_pane"] == "Deck"
    assert len(built) == 1
    assert len(list((isolated_data_dir / "conversations").glob("*.json"))) == 1


def test_import_and_form_survive_a_visit_to_another_tab(app, monkeypatch):
    from services.archidekt import ImportedDeck

    release = threading.Event()

    def slow_fetch(link):
        assert release.wait(20)
        return ImportedDeck("Elfos", "", "https://archidekt.com/decks/1", "Tymna", "7x Forest", 7, [])

    monkeypatch.setattr("services.archidekt.fetch_archidekt_deck", slow_fetch)
    open_flow(app, "Melhorar lista")
    app.select_slider(key="upgrade_bracket").set_value(4)
    app.text_input(key="upgrade_budget").set_value("R$ 300").run()
    try:
        click(app, "Importar", waits=False)
        app.segmented_control(key="app_mode").set_value("Juiz de mesa").run()
        app.segmented_control(key="app_mode").set_value("Configurações").run()
    finally:
        release.set()
    app.segmented_control(key="app_mode").set_value("Modo Deckbuilder").run()
    wait_for_errand(app, "archidekt")
    assert app.session_state["deck_submode"] == "Melhorar lista"
    assert app.text_area[0].value == "7x Forest" and "7 cartas" in app.success[0].value
    assert app.select_slider(key="upgrade_bracket").value == 4
    assert app.text_input(key="upgrade_budget").value == "R$ 300"


def test_failed_generation_stays_in_the_conversation_and_can_be_retried(app, monkeypatch):
    real = answers.build_autopilot_deck
    calls = []

    def build(*args):
        calls.append(args)
        return real(*args) if len(calls) > 1 else {"ok": False, "error": "O Scryfall não respondeu."}

    monkeypatch.setattr(answers, "build_autopilot_deck", build)
    open_flow(app, "Geração rápida")
    generate(app)
    assert "Scryfall não respondeu" in app.error[0].value
    app.run()
    assert len(calls) == 1 and app.error
    click(app, "Tentar de novo")
    assert calls[0] == calls[1] == ("elfa", 3, None)
    assert not app.error and total_cards(app.session_state["assembled_deck"]) == 100
    roles = [m["role"] for m in app.session_state["deckbuilder_messages"]]
    assert roles == ["assistant", "user", "assistant"]


def test_pasted_list_replaces_deck_and_cuts_apply(app):
    open_flow(app, "Melhorar lista")
    app.text_area[0].set_value("14 Island\n1 Shock (M21) 159\n1 Counterspell")
    click(app, "Sugerir trocas")
    deck = {c["name"]: c["qty"] for c in app.session_state["assembled_deck"]}
    assert deck == {"Island": 14, "Counterspell": 1, "Opt": 1}
    answer = app.session_state["deckbuilder_messages"][-1]["content"]
    assert "16 cartas reconhecidas" in answer and "Abaixo do recomendado" in answer


def test_archidekt_link_fills_the_upgrade_form(app, monkeypatch):
    from services.archidekt import ArchidektError, ImportedDeck

    deck = ImportedDeck(
        name="Elfos",
        owner="fulano",
        url="https://archidekt.com/decks/123",
        commander="Tymna the Weaver",
        text="# Comandante\n1x Tymna the Weaver\n\n# Land\n7x Forest\n",
        total=8,
        notes=["1 carta(s) personalizada(s) ficaram de fora."],
    )
    monkeypatch.setattr("services.archidekt.fetch_archidekt_deck", lambda link: deck)
    monkeypatch.setattr("services.deck_upgrade.fetch_commander", lambda name: dict(ELVES))
    monkeypatch.setattr("services.deck_upgrade.fetch_card_rulings", lambda name: None)
    open_flow(app, "Melhorar lista")
    click(app, "Importar", waits=False)
    wait_for_errand(app, "archidekt")
    assert app.text_area[0].value == deck.text
    assert app.session_state["upgrade_commander"] == "Tymna the Weaver"
    assert "8 cartas" in app.success[0].value and deck.url in app.success[0].value
    assert "personalizada" in app.warning[0].value

    def refuse(link):
        raise ArchidektError("Deck não encontrado ou privado.")

    monkeypatch.setattr("services.archidekt.fetch_archidekt_deck", refuse)
    app.run()
    click(app, "Importar", waits=False)
    wait_for_errand(app, "archidekt")
    assert "privado" in app.error[0].value
    assert app.text_area[0].value == deck.text  # a falha não apaga a lista

    click(app, "Sugerir trocas")
    sections = {c["name"]: (c["section"], c["qty"]) for c in app.session_state["assembled_deck"]}
    assert sections["Tymna the Weaver"] == ("Comandante", 1)
    assert sections["Forest"] == ("Land", 7)
    assert any("# Commander\n1x Tymna the Weaver" in block.value for block in app.code)


def test_bracket_change_starts_from_a_paste_and_then_from_the_deck(app, monkeypatch):
    calls = []

    def fake_change(text, target, *, commander_name, budget):
        calls.append((text, target, commander_name, budget))
        out, into = ("Shock", "Opt") if len(calls) == 1 else ("Opt", "Ponder")
        return {
            "ok": True, "names": {}, "commanders": ["Elfa Líder"],
            "answer": f"**Bracket 4 → {target}: 1 troca.**\n\n# Cortes\n1x {out}\n\n# Entradas\n1x {into}",
        }

    monkeypatch.setattr("services.answers.change_bracket", fake_change)
    open_flow(app, "Mudar Bracket")
    app.text_area[0].set_value("14 Island\n1 Shock")
    app.text_input(key="upgrade_commander").set_value("elfa")
    click(app, "Ver trocas")
    assert calls[0][1:] == (3, "elfa", 200.0)
    deck = {c["name"]: c["section"] for c in app.session_state["assembled_deck"]}
    assert deck == {"Island": "Deck", "Opt": "Entradas", "Elfa Líder": "Comandante"}

    # Agora o deck é o da conversa: não há onde colar, nem comandante a informar.
    assert not app.text_area and not any(t.key == "upgrade_commander" for t in app.text_input)
    next(c for c in app.checkbox if "Sem limite" in c.label).check()
    click(app, "Ver trocas")
    assert "1x Elfa Líder" in calls[1][0] and "1x Opt" in calls[1][0]
    assert calls[1][3] is None
    assert {c["name"] for c in app.session_state["assembled_deck"]} == {"Island", "Ponder", "Elfa Líder"}
    from services.deck_assembly import rebuild_from_messages

    rebuilt = rebuild_from_messages(app.session_state["deckbuilder_messages"])
    assert {c["name"] for c in rebuilt} == {"Island", "Ponder", "Elfa Líder"}
