"""Idioma do app: português (padrão) ou inglês.

Os textos nascem em português no próprio código. `t()` devolve o texto no idioma
de quem está vendo, usando as traduções de `i18n_en.py`. Módulo puro: sem Streamlit.

De quem é o idioma, nesta ordem: o que foi fixado com `use()` (um pedido no portão,
uma resposta em segundo plano), o que a tela informa (`set_resolver`) e, por fim, o
idioma que o dono salvou nos Ajustes.
"""

from __future__ import annotations

import json
import string
from collections.abc import Callable
from contextvars import ContextVar, Token
from datetime import date
from pathlib import Path

from .i18n_en import EN as _ENGLISH

PT, EN = "pt", "en"
# Cada idioma com o próprio nome, para quem não lê o outro conseguir escolher.
LANGUAGES = {PT: "Português", EN: "English"}
DEFAULT = PT

# Não vem de services.config: a bandeja também traduz, e importá-lo lá carregaria o .env
# (ver services/desktop.py).
SETTINGS_FILE = Path(__file__).resolve().parent.parent / "data" / "ui_settings.json"

_chosen: ContextVar[str | None] = ContextVar("azorius_language", default=None)
_resolver: Callable[[], str | None] | None = None
# (arquivo, data de modificação) -> idioma salvo, para não reler a cada texto.
_saved: tuple[tuple[Path, float], str] | None = None


def valid(language: object) -> str | None:
    """O idioma, se for um dos que o app fala."""
    return language if isinstance(language, str) and language in LANGUAGES else None


def saved() -> str:
    """Idioma escolhido pelo dono nos Ajustes."""
    global _saved
    try:
        stamp = (SETTINGS_FILE, SETTINGS_FILE.stat().st_mtime)
    except OSError:
        return DEFAULT
    if _saved is None or _saved[0] != stamp:
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            language = valid(data.get("language")) if isinstance(data, dict) else None
        except (OSError, ValueError):
            language = None
        _saved = (stamp, language or DEFAULT)
    return _saved[1]


def set_resolver(resolver: Callable[[], str | None]) -> None:
    """Quem sabe o idioma de quem olha a tela agora; None quando não sabe."""
    global _resolver
    _resolver = resolver


def current() -> str:
    language = _chosen.get()
    if language is None and _resolver is not None:
        language = valid(_resolver())
    return language or saved()


def use(language: str | None) -> Token:
    """Fixa o idioma do que roda daqui em diante nesta linha de execução."""
    return _chosen.set(valid(language))


def reset(token: Token) -> None:
    _chosen.reset(token)


def mark(text: str) -> str:
    """Texto guardado em português numa constante; quem o mostra chama `t()`."""
    return text


def _translated(text: str, language: str) -> str:
    return _ENGLISH.get(text, text) if language == EN else text


def t(text: str, **values: object) -> str:
    """O texto no idioma atual. Os `{campos}` são preenchidos com `values`."""
    text = _translated(text, current())
    return text.format(**values) if values else text


def every(text: str) -> tuple[str, ...]:
    """O texto em todos os idiomas, para reconhecer o que foi escrito em qualquer um."""
    return tuple(dict.fromkeys(_translated(text, language) for language in LANGUAGES))


def fields(text: str) -> set[str]:
    """Nomes dos `{campos}` de um texto."""
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def html_code(language: str | None = None) -> str:
    """Código do idioma para o navegador: marca a página e escolhe a voz da leitura."""
    return "en-US" if (language or current()) == EN else "pt-BR"


def money(value: float) -> str:
    """Preço em reais: R$ 1.234,50 em português e R$ 1,234.50 em inglês."""
    text = f"{value:,.2f}"
    if current() == PT:
        text = text.replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {text}"


def decimal(value: float) -> str:
    """Uma casa decimal, sem o zero: 8,4 e 10 em português; 8.4 e 10 em inglês."""
    text = f"{value:.1f}".removesuffix(".0")
    return text.replace(".", ",") if current() == PT else text


def day(value: date) -> str:
    """23/12/2026 em português; December 23, 2026 em inglês."""
    if current() == PT:
        return f"{value:%d/%m/%Y}"
    return f"{_MONTHS[value.month - 1]} {value.day}, {value.year}"


_MONTHS = (
    "January", "February", "March", "April", "May", "June", "July", "August",
    "September", "October", "November", "December",
)
