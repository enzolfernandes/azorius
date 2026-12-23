"""Tela do juiz: pergunta, veredito, cartas citadas e conversa salva."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from services.conversations import MODE_JUDGE, new_conversation, save_conversation
from services.providers import ProviderError
from tests.conftest import wait_for_answers

APP = str(Path(__file__).resolve().parents[2] / "ui" / "app_page.py")
QUESTION = "Bloqueei com a Wall of Omens. Tomo dano?"


class FakeProvider:
    name = "openai"
    fails = False

    def quick_chat(self, system, user):
        return '{"cards": ["Wall of Omens"]}'

    def stream_chat(self, system, user):
        if self.fails:
            raise ProviderError("Limite da API atingido.")
        yield "Planinauta, não. O atacante foi bloqueado. "
        yield "A Wall of Omens segura, pela 601.2a."

    def embed(self, texts):
        return [[0.0]] * len(texts)


@pytest.fixture
def app(isolated_data_dir, monkeypatch, sample_rules_text):
    st.cache_data.clear()
    st.cache_resource.clear()
    (isolated_data_dir / "MagicCompRules.txt").write_text(sample_rules_text, encoding="utf-8")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setattr(FakeProvider, "fails", False)
    monkeypatch.setattr("services.providers.get_provider", lambda settings: FakeProvider())
    monkeypatch.setattr("services.vector_db.initialize_db", lambda **kwargs: None)
    monkeypatch.setattr("services.answers.query_rules", lambda *a, **k: [])
    monkeypatch.setattr(
        "services.answers.fetch_card_data",
        lambda name, question="": {
            "name": name, "image_url": "https://img/wall.jpg", "oracle_text": "",
            "mana_cost": "", "type_line": "Creature", "rulings": [],
        },
    )
    return AppTest.from_file(APP, default_timeout=60).run()


def ask(app, question):
    app.chat_input[0].set_value(question).run()
    wait_for_answers(app)


def page(app) -> str:
    assert not app.exception
    return "\n".join(e.proto.body for e in app.main if e.type == "html")


def test_answer_shows_verdict_card_and_rule_right_away(app, isolated_data_dir):
    ask(app, QUESTION)
    html = page(app)
    assert "<b>Não.</b>" in html and "Planinauta" not in html
    assert html.count("https://img/wall.jpg") == 5  # miniatura e ampliada, na resposta e no histórico, e no texto
    assert "To propose the casting" in html
    saved = [json.loads(p.read_text(encoding="utf-8"))
             for p in (isolated_data_dir / "conversations").glob("*.json")]
    assert [c["name"] for c in saved[0]["card_history"]] == ["Wall of Omens"]
    # A conversa nova já aparece na lista, sem esperar a próxima pergunta.
    assert any(QUESTION[:20] in b.label for b in app.button)


def test_each_answer_shows_only_its_own_cards_and_the_history_keeps_all(app, monkeypatch):
    ask(app, "Como funciona o Sol Ring?")

    def ask_lotus(self, system, user):
        cited = '"Black Lotus", "Sol Ring"' if "## RESPOSTA" in user else '"Black Lotus"'
        return '{"cards": [%s]}' % cited

    def compare(self, system, user):
        yield "Planinauta, ela gera três manas. Diferente do Sol Ring, a Black Lotus é sacrificada."

    monkeypatch.setattr(FakeProvider, "quick_chat", ask_lotus)
    monkeypatch.setattr(FakeProvider, "stream_chat", compare)
    ask(app, "Como funciona a Black Lotus?")
    bubble = next(e.proto.body for e in app.main if e.type == "html" and "três manas" in e.proto.body)
    strip = bubble.split('class="az-strip"')[1].split("az-speak")[0]
    assert "Black Lotus" in strip and "Sol Ring" not in strip
    history = page(app).split('class="az-drawer"')[1].split("az-close")[0]
    assert history.index("Black Lotus") < history.index("Wall of Omens")


def test_failure_can_be_resent_without_duplicating_the_question(app, monkeypatch):
    monkeypatch.setattr(FakeProvider, "fails", True)
    ask(app, QUESTION)
    assert "Limite da API" in app.error[0].value
    monkeypatch.setattr(FakeProvider, "fails", False)
    next(b for b in app.button if b.label == "Tentar de novo").click().run()
    wait_for_answers(app)
    assert [m["role"] for m in app.session_state["judge_messages"]] == ["user", "assistant"]
    assert "<b>Não.</b>" in page(app)


def test_question_cut_short_by_closing_the_app_can_be_asked_again(app):
    saved = new_conversation(MODE_JUDGE)
    saved.messages = [{"role": "user", "content": QUESTION}]
    save_conversation(saved)
    app.session_state["judge_conversation_id"] = saved.id
    app.run()
    assert "foi fechado" in app.error[0].value
    next(b for b in app.button if b.label == "Tentar de novo").click().run()
    wait_for_answers(app)
    assert not app.error and "<b>Não.</b>" in page(app)


def test_old_conversation_gets_its_cards_back_once(app, monkeypatch, isolated_data_dir):
    calls = []

    def quick_chat(self, system, user):
        calls.append(user)
        return '{"cards": ["Wall of Omens"]}'

    monkeypatch.setattr(FakeProvider, "quick_chat", quick_chat)
    saved = new_conversation(MODE_JUDGE)
    saved.title = "Antiga"
    saved.messages = [
        {"role": "user", "content": "E a [[Sol Ring]]?"},
        {"role": "assistant", "content": "**Sim.** Vale."},
    ]
    save_conversation(saved)
    app.run()
    next(b for b in app.button if b.label == "Antiga").click().run()
    wait_for_answers(app)
    assert not app.exception
    names = [c["name"] for c in app.session_state["card_history"]]
    assert names == ["Sol Ring", "Wall of Omens"]
    app.run()
    assert len(calls) == 1


def test_conversation_can_be_renamed_and_deleted(app, isolated_data_dir):
    ask(app, QUESTION)
    saved = next((isolated_data_dir / "conversations").glob("*.json"))

    def act(action):
        app.session_state["_conversation_action"] = (action, saved.stem)
        app.run()

    def press(label):
        next(b for b in app.button if b.label == label).click().run()

    act("Renomear")
    next(t for t in app.text_input if t.label == "Nome da conversa").set_value("Muralha")
    press("Salvar")
    # O nome escolhido sobrevive à próxima pergunta.
    ask(app, "E com atropelar?")
    assert json.loads(saved.read_text(encoding="utf-8"))["title"] == "Muralha"

    act("Apagar")
    assert saved.exists()
    press("Apagar")
    assert not saved.exists() and not app.session_state["judge_messages"]
    assert "Qual é a dúvida?" in page(app)
