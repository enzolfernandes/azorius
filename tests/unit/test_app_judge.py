"""Tela do juiz: pergunta, veredito, cartas citadas e conversa salva."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from services.providers import ProviderError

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
    monkeypatch.setattr("services.vector_db.query_rules", lambda *a, **k: [])
    monkeypatch.setattr(
        "services.scryfall_api.fetch_card_data",
        lambda name, question="": {
            "name": name, "image_url": "https://img/wall.jpg", "oracle_text": "",
            "mana_cost": "", "type_line": "Creature", "rulings": [],
        },
    )
    return AppTest.from_file(APP, default_timeout=60).run()


def page(app) -> str:
    assert not app.exception
    return "\n".join(e.proto.body for e in app.main if e.type == "html")


def test_answer_shows_verdict_card_and_rule_right_away(app, isolated_data_dir):
    app.chat_input[0].set_value(QUESTION).run()
    html = page(app)
    assert "<b>Não.</b>" in html and "Planinauta" not in html
    assert html.count("https://img/wall.jpg") == 3  # miniatura, ampliada e no texto
    assert "To propose the casting" in html
    saved = [json.loads(p.read_text(encoding="utf-8"))
             for p in (isolated_data_dir / "conversations").glob("*.json")]
    assert [c["name"] for c in saved[0]["card_history"]] == ["Wall of Omens"]
    # A conversa nova já aparece na lista, sem esperar a próxima pergunta.
    assert any(QUESTION[:20] in b.label for b in app.button)


def test_failure_can_be_resent_without_duplicating_the_question(app, monkeypatch):
    monkeypatch.setattr(FakeProvider, "fails", True)
    app.chat_input[0].set_value(QUESTION).run()
    assert "Limite da API" in app.error[0].value
    monkeypatch.setattr(FakeProvider, "fails", False)
    app.run()
    next(b for b in app.button if b.label == "Reenviar última mensagem").click().run()
    assert [m["role"] for m in app.session_state["judge_messages"]] == ["user", "assistant"]
    assert "<b>Não.</b>" in page(app)


def test_deleting_a_conversation_takes_two_taps(app):
    app.chat_input[0].set_value(QUESTION).run()
    next(b for b in app.button if b.label == "✕").click().run()
    assert app.session_state["judge_messages"]
    next(b for b in app.button if b.label == "Apagar?").click().run()
    assert not app.session_state["judge_messages"]
    assert "Qual é a dúvida?" in page(app)
