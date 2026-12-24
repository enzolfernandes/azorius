"""Fixtures compartilhadas — sempre isolam I/O em tmp_path."""

from __future__ import annotations

import time
from datetime import date

import pytest

from services import generation, i18n, prices
from services.owner_login import OwnerLogin
from services.public_link import PublicLink
from ui import visitors


@pytest.fixture(autouse=True)
def fixed_dollar(monkeypatch):
    """Dólar a R$ 5,00: nenhum teste consulta o Banco Central."""
    monkeypatch.setattr(prices, "_current", prices.DollarRate(5.0, date(2026, 12, 22)))
    monkeypatch.setattr(prices, "_refresh_at", float("inf"))


@pytest.fixture(autouse=True)
def no_set_list(monkeypatch):
    """Nenhum teste busca a lista de coleções no Scryfall."""
    monkeypatch.setattr("services.research.list_sets", lambda: [])


@pytest.fixture(autouse=True)
def no_groq(monkeypatch):
    """Nenhum teste manda áudio ao Groq, mesmo com a chave no .env."""
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setattr("services.groq_speech._paused_until", 0.0)
    monkeypatch.setattr("services.groq_speech._problem", None)


@pytest.fixture(autouse=True)
def saved_language(monkeypatch, tmp_path):
    """Idioma lido do mesmo arquivo de `isolated_data_dir`: sem ele, português."""
    monkeypatch.setattr(i18n, "SETTINGS_FILE", tmp_path / "data" / "ui_settings.json")
    monkeypatch.setattr(i18n, "_saved", None)


@pytest.fixture
def isolated_data_dir(tmp_path, monkeypatch):
    """Redireciona DATA_DIR e caminhos derivados para um diretório temporário."""
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setattr("services.config.DATA_DIR", data)
    monkeypatch.setattr("services.config.RULES_FILE", data / "MagicCompRules.txt")
    monkeypatch.setattr("services.config.UI_SETTINGS_FILE", data / "ui_settings.json")
    monkeypatch.setattr("services.config.CHROMA_DIR", data / "chroma")
    monkeypatch.setattr("services.conversations.CONVERSATIONS_DIR", data / "conversations")
    monkeypatch.setattr(
        "services.ligamagic_prices.CACHE_DIR", data / "cache" / "ligamagic"
    )
    return data


@pytest.fixture
def sample_rules_text() -> str:
    return (
        "100.1. These Magic rules apply to any Magic game.\n"
        "100.1a A player owns a card if it is in their deck.\n"
        "100.1b Tokens are owned by the player who controlled them.\n"
        "\n"
        "601.2. To cast a spell is to take it from where it is.\n"
        "601.2a To propose the casting of a spell, a player first moves it.\n"
        "\n"
        "Glossary\n"
        "Ability — An ability is...\n"
    )


@pytest.fixture(autouse=True)
def fresh_visitors(monkeypatch, tmp_path):
    """Sem senha, sem sala e com a tela aberta pelo dono; cada teste muda o que precisar."""
    monkeypatch.setattr(visitors, "LOGIN", OwnerLogin(tmp_path / "access.json"))
    monkeypatch.setattr(visitors, "LINK", PublicLink())
    monkeypatch.setattr(visitors, "ROOM", None)
    monkeypatch.setattr(visitors, "current_role", lambda: visitors.OWNER)


def wait_for_answers(app=None, timeout: float = 20):
    """Espera as respostas em segundo plano; com `app`, redesenha a tela como o navegador faria."""
    limit = time.monotonic() + timeout
    while generation.any_running():
        assert time.monotonic() < limit, "a resposta não terminou"
        time.sleep(0.01)
    return app.run() if app is not None else None


def wait_for_errand(app, name: str):
    """Espera uma tarefa curta da sessão e redesenha a tela, se ela ainda não foi entregue."""
    key = f"_errand_{name}"
    if key in app.session_state:
        app.session_state[key]._thread.join(20)
        app.run()
    return app


@pytest.fixture(autouse=True)
def no_answer_left_behind():
    yield
    wait_for_answers()
