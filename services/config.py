"""Ponto único de configuração da aplicação.

Carrega o .env (fallback para uso solo) e expõe um objeto imutável de
configuração. A UI pode montar Settings a partir de valores da sessão sem
ler o ambiente diretamente — nenhum outro módulo deve chamar os.getenv.

O provedor e o visual escolhidos na UI ficam em data/ui_settings.json (local, não
versionado). A chave digitada vive só na sessão do navegador: o arquivo é
comum a todos os visitantes. Para não redigitar a chave, use o .env.
"""

import json
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from .i18n import t

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RULES_FILE = DATA_DIR / "MagicCompRules.txt"
UI_SETTINGS_FILE = DATA_DIR / "ui_settings.json"


def _resolve_chroma_dir() -> Path:
    """Escolhe onde persistir o ChromaDB.

    O hnswlib (motor de índice do Chroma) não grava os arquivos binários do
    índice em caminhos com caracteres não-ASCII no Windows — a escrita falha
    silenciosamente e o banco corrompe na compactação. Se o caminho do projeto
    tiver acentos (ex.: "repositórios"), usamos um diretório ASCII do usuário.
    """
    preferred = DATA_DIR / "chroma"
    try:
        str(preferred).encode("ascii")
        return preferred
    except UnicodeEncodeError:
        base = os.getenv("LOCALAPPDATA") or os.getenv("TEMP") or "."
        return Path(base) / "azorius" / "chroma"


CHROMA_DIR = _resolve_chroma_dir()
# Ao lado do Chroma pelo mesmo motivo: caminho sem acentos no Windows.
DICTATION_DIR = CHROMA_DIR.parent / "dictation"

load_dotenv(PROJECT_ROOT / ".env")

VALID_PROVIDERS = ("gemini", "openai", "claude")

_PROVIDER_KEY_VARS = {
    "gemini": "GOOGLE_API_KEY",
    "openai": "OPENAI_API_KEY",
    "claude": "ANTHROPIC_API_KEY",
}


class ConfigError(Exception):
    """Configuração ausente ou inválida."""


@dataclass(frozen=True)
class Settings:
    llm_provider: str
    api_key: str


def _key_var_for(provider: str) -> str:
    return _PROVIDER_KEY_VARS[provider]


def _invalid_provider(provider: str) -> str:
    return t(
        "Provedor inválido: '{provider}'. Use um de: {options}.",
        provider=provider,
        options=", ".join(VALID_PROVIDERS),
    )


def settings_from_values(provider: str, api_key: str) -> Settings:
    """Valida provedor + chave e devolve Settings imutável."""
    normalized = provider.strip().lower()
    if normalized not in VALID_PROVIDERS:
        raise ConfigError(_invalid_provider(provider))
    key = api_key.strip()
    if not key:
        raise ConfigError(
            t("Chave de API não informada (obrigatória para provedor={provider}).", provider=normalized)
        )
    return Settings(llm_provider=normalized, api_key=key)


def api_key_from_env(provider: str) -> str:
    """Lê do .env a chave correspondente ao provedor (pode ser string vazia)."""
    normalized = provider.strip().lower()
    if normalized not in VALID_PROVIDERS:
        return ""
    return os.getenv(_key_var_for(normalized), "").strip()


def groq_key() -> str:
    """Chave do Groq, só para o ditado. Vazia: o ditado roda neste PC."""
    return os.getenv("GROQ_API_KEY", "").strip()


def env_defaults() -> tuple[str, str]:
    """Retorna (provedor, chave) sugeridos pelo .env para pré-preencher a UI."""
    provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
    if provider not in VALID_PROVIDERS:
        provider = "gemini"
    return provider, api_key_from_env(provider)


def _read_ui_settings_file() -> dict:
    if not UI_SETTINGS_FILE.is_file():
        return {}
    try:
        data = json.loads(UI_SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_ui_settings(**changes) -> None:
    """Atualiza só o que mudou; chaves gravadas por versões antigas saem aqui."""
    data = {**_read_ui_settings_file(), **changes}
    kept = ("llm_provider", "skin", "skin_modes", "language")
    allowed = {k: data[k] for k in kept if k in data}
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UI_SETTINGS_FILE.write_text(json.dumps(allowed, indent=2) + "\n", encoding="utf-8")


def load_ui_defaults() -> tuple[str, str]:
    """Provedor lembrado pela UI (senão .env) e a chave do .env correspondente.

    Versões anteriores gravavam a chave digitada no JSON, que é compartilhado
    por todos os visitantes; se ainda houver alguma, ela é apagada aqui.
    """
    data = _read_ui_settings_file()
    provider = str(data.get("llm_provider") or "").strip().lower()
    if provider not in VALID_PROVIDERS:
        provider = env_defaults()[0]
    if "api_keys" in data or "api_key" in data:
        _write_ui_settings(llm_provider=provider)
    return provider, api_key_from_env(provider)


def save_ui_settings(provider: str) -> Path:
    """Persiste o provedor ativo. Chave de API nunca vai para o disco."""
    normalized = provider.strip().lower()
    if normalized not in VALID_PROVIDERS:
        raise ConfigError(_invalid_provider(provider))
    _write_ui_settings(llm_provider=normalized)
    return UI_SETTINGS_FILE


def load_appearance() -> tuple[str | None, dict]:
    """Visual salvo e o modo (claro, escuro, aparelho) de cada um."""
    data = _read_ui_settings_file()
    skin, modes = data.get("skin"), data.get("skin_modes")
    return skin if isinstance(skin, str) else None, modes if isinstance(modes, dict) else {}


def save_appearance(skin: str, modes: dict) -> None:
    _write_ui_settings(skin=skin, skin_modes=modes)


def save_language(language: str) -> None:
    """Idioma do dono, lido por `i18n.saved()`. Convidado escolhe o dele na entrada."""
    _write_ui_settings(language=language)


def load_settings() -> Settings:
    """Lê e valida preferências UI / .env (uso solo / scripts)."""
    provider, api_key = load_ui_defaults()
    try:
        return settings_from_values(provider, api_key)
    except ConfigError as exc:
        key_var = _key_var_for(provider)
        raise ConfigError(
            t(
                "Chave de API ausente para provedor={provider} "
                "(informe em Ajustes ou defina {key_var} no .env).",
                provider=provider,
                key_var=key_var,
            )
        ) from exc
