"""Ajustes: a chave não vaza para outro visitante e o visual escolhido fica salvo."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[2] / "ui" / "app_page.py")


@pytest.fixture(autouse=True)
def no_env_keys(monkeypatch):
    st.cache_resource.clear()
    for name in ("GOOGLE_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setattr("services.vector_db.initialize_db", lambda **kwargs: None)


def _open() -> AppTest:
    app = AppTest.from_file(APP, default_timeout=60).run()
    assert not app.exception
    return app


def _apply(app: AppTest) -> AppTest:
    next(b for b in app.button if b.label == "Aplicar").click().run()
    assert not app.exception
    return app


def _go_to_settings(app: AppTest) -> AppTest:
    app.session_state["app_mode"] = "Configurações"
    app.run()
    assert not app.exception
    return app


def test_visitor_key_stays_in_own_session(isolated_data_dir):
    first = _open()
    first.text_input[0].set_value("chave-do-visitante")
    _apply(first)
    assert first.session_state.app_ready
    assert first.session_state.app_mode == "Modo Juiz"

    second = _open()
    assert second.text_input[0].value == ""
    assert second.session_state.api_key == ""
    saved = "".join(p.read_text(encoding="utf-8") for p in isolated_data_dir.rglob("*.json"))
    assert "chave-do-visitante" not in saved


def test_env_key_opens_the_judge_without_reaching_the_browser(isolated_data_dir, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "chave-do-env")
    app = _open()
    assert app.session_state.app_mode == "Modo Juiz" and app.chat_input
    _go_to_settings(app)
    assert app.text_input[0].value == ""
    _apply(app)
    assert app.session_state.api_key == "chave-do-env"
    assert "chave-do-env" not in str([e.proto for e in app.main])


def test_judge_without_key_points_to_settings(isolated_data_dir):
    app = _open()
    app.session_state["app_mode"] = "Modo Juiz"
    app.run()
    assert not app.chat_input
    next(b for b in app.button if b.label == "Abrir Ajustes").click().run()
    assert app.text_input


def test_each_look_remembers_its_own_colors(isolated_data_dir):
    app = _open()
    app.radio(key="ui_skin").set_value("fundo").run()
    app.segmented_control(key="ui_mode_fundo").set_value("claro").run()
    app.radio(key="ui_skin").set_value("decreto").run()
    app.segmented_control(key="ui_mode_decreto").set_value("escuro").run()
    assert not app.exception
    saved = json.loads((isolated_data_dir / "ui_settings.json").read_text(encoding="utf-8"))
    assert saved["skin"] == "decreto"
    assert saved["skin_modes"] == {"faixa": "auto", "fundo": "claro", "decreto": "escuro"}

    again = _open()
    assert again.radio(key="ui_skin").value == "decreto"
    assert again.segmented_control(key="ui_mode_decreto").value == "escuro"
    again.radio(key="ui_skin").set_value("fundo").run()
    assert again.segmented_control(key="ui_mode_fundo").value == "claro"
