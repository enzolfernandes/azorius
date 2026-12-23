"""A chave de um visitante não pode aparecer para o próximo."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[2] / "app.py")


@pytest.fixture(autouse=True)
def no_env_keys(monkeypatch):
    for name in ("GOOGLE_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("LLM_PROVIDER", "openai")


def _open() -> AppTest:
    app = AppTest.from_file(APP, default_timeout=60).run()
    assert not app.exception
    return app


def _apply(app: AppTest) -> AppTest:
    next(b for b in app.button if b.label == "Aplicar").click().run()
    assert not app.exception
    return app


def test_visitor_key_stays_in_own_session(isolated_data_dir):
    first = _open()
    first.text_input[0].set_value("chave-do-visitante")
    _apply(first)
    assert first.session_state.app_ready

    second = _open()
    assert second.text_input[0].value == ""
    assert second.session_state.api_key == ""
    saved = "".join(p.read_text(encoding="utf-8") for p in isolated_data_dir.rglob("*.json"))
    assert "chave-do-visitante" not in saved


def test_env_key_works_without_reaching_the_browser(isolated_data_dir, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "chave-do-env")
    app = _open()
    assert app.text_input[0].value == ""
    _apply(app)
    assert app.session_state.api_key == "chave-do-env"
