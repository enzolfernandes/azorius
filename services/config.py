"""Ponto único de configuração da aplicação.

Carrega o .env (fallback para uso solo) e expõe um objeto imutável de
configuração. A UI pode montar Settings a partir de valores da sessão sem
ler o ambiente diretamente — nenhum outro módulo deve chamar os.getenv.

O provedor escolhido na UI fica em data/ui_settings.json (local, não
versionado). A chave digitada vive só na sessão do navegador: o arquivo é
comum a todos os visitantes. Para não redigitar a chave, use o .env.
"""

import json
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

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

load_dotenv(PROJECT_ROOT / ".env")

VALID_PROVIDERS = ("gemini", "openai", "claude")

# Cotação provisória USD→BRL quando o LigaMagic não devolve preço.
# Não exibir USD ao usuário; só alimentar o motor em R$ estimado.
USD_BRL_RATE = 5.50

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


def estimate_brl_from_usd(usd: float | None) -> float | None:
    """Converte USD Scryfall → BRL com taxa fixa provisória. None se inválido."""
    if usd is None:
        return None
    try:
        value = float(usd)
    except (TypeError, ValueError):
        return None
    if value < 0:
        return None
    return round(value * USD_BRL_RATE, 2)


def resolve_brl_price(
    *,
    ligamagic_brl: float | None,
    usd: float | None,
) -> tuple[float | None, str | None]:
    """BRL final: LigaMagic tem prioridade absoluta; Scryfall só se faltar BRL.

    Diferenças vs. mercado internacional são esperadas — nunca descartar o
    preço local por parecer 'barato' demais em relação ao USD.
    Retorna (brl, source) com source in {ligamagic, estimated, None}.
    """
    try:
        brl_f = float(ligamagic_brl) if ligamagic_brl is not None else None
    except (TypeError, ValueError):
        brl_f = None

    if brl_f is not None and brl_f > 0:
        return round(brl_f, 2), "ligamagic"

    estimated = estimate_brl_from_usd(usd)
    if estimated is not None:
        return estimated, "estimated"
    return None, None


def settings_from_values(provider: str, api_key: str) -> Settings:
    """Valida provedor + chave e devolve Settings imutável."""
    normalized = provider.strip().lower()
    if normalized not in VALID_PROVIDERS:
        raise ConfigError(
            f"Provedor inválido: '{provider}'. Use um de: {', '.join(VALID_PROVIDERS)}."
        )
    key = api_key.strip()
    if not key:
        raise ConfigError(
            f"Chave de API não informada (obrigatória para provedor={normalized})."
        )
    return Settings(llm_provider=normalized, api_key=key)


def api_key_from_env(provider: str) -> str:
    """Lê do .env a chave correspondente ao provedor (pode ser string vazia)."""
    normalized = provider.strip().lower()
    if normalized not in VALID_PROVIDERS:
        return ""
    return os.getenv(_key_var_for(normalized), "").strip()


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


def _write_ui_settings(provider: str) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UI_SETTINGS_FILE.write_text(
        json.dumps({"llm_provider": provider}, indent=2) + "\n", encoding="utf-8"
    )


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
        _write_ui_settings(provider)
    return provider, api_key_from_env(provider)


def save_ui_settings(provider: str) -> Path:
    """Persiste só o provedor ativo. Chave de API nunca vai para o disco."""
    normalized = provider.strip().lower()
    if normalized not in VALID_PROVIDERS:
        raise ConfigError(
            f"Provedor inválido: '{provider}'. Use um de: {', '.join(VALID_PROVIDERS)}."
        )
    _write_ui_settings(normalized)
    return UI_SETTINGS_FILE


def load_settings() -> Settings:
    """Lê e valida preferências UI / .env (uso solo / scripts)."""
    provider, api_key = load_ui_defaults()
    try:
        return settings_from_values(provider, api_key)
    except ConfigError as exc:
        key_var = _key_var_for(provider)
        raise ConfigError(
            f"Chave de API ausente para provedor={provider} "
            f"(informe em Configurações ou defina {key_var} no .env)."
        ) from exc
