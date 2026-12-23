"""Testes unitários de services.config (validação e preços BRL)."""

from __future__ import annotations

import json

import pytest

from services.config import (
    USD_BRL_RATE,
    ConfigError,
    estimate_brl_from_usd,
    load_ui_defaults,
    resolve_brl_price,
    save_ui_settings,
    settings_from_values,
)


class TestSettingsFromValues:
    def test_accepts_valid_provider(self):
        s = settings_from_values("Gemini", "  key-123  ")
        assert s.llm_provider == "gemini"
        assert s.api_key == "key-123"

    def test_rejects_unknown_provider(self):
        with pytest.raises(ConfigError, match="Provedor inválido"):
            settings_from_values("llama", "key")

    def test_rejects_empty_key(self):
        with pytest.raises(ConfigError, match="Chave de API"):
            settings_from_values("openai", "   ")


class TestEstimateBrlFromUsd:
    def test_none_and_invalid(self):
        assert estimate_brl_from_usd(None) is None
        assert estimate_brl_from_usd("abc") is None  # type: ignore[arg-type]
        assert estimate_brl_from_usd(-1.0) is None

    def test_converts_with_fixed_rate(self):
        assert estimate_brl_from_usd(2.0) == round(2.0 * USD_BRL_RATE, 2)


class TestResolveBrlPrice:
    def test_ligamagic_wins_over_usd(self):
        brl, source = resolve_brl_price(ligamagic_brl=3.5, usd=100.0)
        assert brl == 3.5
        assert source == "ligamagic"

    def test_estimated_when_ligamagic_missing(self):
        brl, source = resolve_brl_price(ligamagic_brl=None, usd=2.0)
        assert source == "estimated"
        assert brl == round(2.0 * USD_BRL_RATE, 2)

    def test_invalid_ligamagic_falls_back(self):
        brl, source = resolve_brl_price(ligamagic_brl=0, usd=1.0)
        assert source == "estimated"
        assert brl == round(1.0 * USD_BRL_RATE, 2)

    def test_both_missing(self):
        assert resolve_brl_price(ligamagic_brl=None, usd=None) == (None, None)


class TestUiSettingsPersistence:
    def test_remembers_provider_but_never_the_key(self, isolated_data_dir, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "")
        path = save_ui_settings("openai")
        assert json.loads(path.read_text(encoding="utf-8")) == {"llm_provider": "openai"}
        assert load_ui_defaults() == ("openai", "")

    def test_key_comes_from_env(self, isolated_data_dir, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "env-key")
        save_ui_settings("openai")
        assert load_ui_defaults() == ("openai", "env-key")

    def test_erases_keys_saved_by_old_versions(self, isolated_data_dir, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "")
        settings_file = isolated_data_dir / "ui_settings.json"
        settings_file.write_text(
            json.dumps({"llm_provider": "openai", "api_keys": {"openai": "sk-antiga"}}),
            encoding="utf-8",
        )
        assert load_ui_defaults() == ("openai", "")
        assert "sk-antiga" not in settings_file.read_text(encoding="utf-8")

    def test_corrupt_json_falls_back_to_env(self, isolated_data_dir, monkeypatch):
        settings_file = isolated_data_dir / "ui_settings.json"
        settings_file.write_text("{not-json", encoding="utf-8")
        monkeypatch.setenv("LLM_PROVIDER", "claude")
        monkeypatch.setenv("ANTHROPIC_API_KEY", "anth-key")
        assert load_ui_defaults() == ("claude", "anth-key")
