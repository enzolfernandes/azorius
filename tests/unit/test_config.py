"""Testes unitários de services.config (validação e persistência)."""

from __future__ import annotations

import json

import pytest

from services.config import (
    ConfigError,
    load_appearance,
    load_ui_defaults,
    save_appearance,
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

    def test_provider_and_look_do_not_erase_each_other(self, isolated_data_dir, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "")
        assert load_appearance() == (None, {})
        save_ui_settings("openai")
        save_appearance("fundo", {"fundo": "claro"})
        save_ui_settings("openai")
        assert load_ui_defaults()[0] == "openai"
        assert load_appearance() == ("fundo", {"fundo": "claro"})

    def test_corrupt_json_falls_back_to_env(self, isolated_data_dir, monkeypatch):
        settings_file = isolated_data_dir / "ui_settings.json"
        settings_file.write_text("{not-json", encoding="utf-8")
        monkeypatch.setenv("LLM_PROVIDER", "claude")
        monkeypatch.setenv("ANTHROPIC_API_KEY", "anth-key")
        assert load_ui_defaults() == ("claude", "anth-key")
