"""Whisper large-v3 no Groq: áudio em texto pela internet, com o plano gratuito.

Quando não dá certo, `transcribe` devolve None e o ditado usa o modelo do PC.
"""

from __future__ import annotations

import time

import requests

from services import i18n
from services.config import groq_key
from services.i18n import mark, t

URL = "https://api.groq.com/openai/v1/audio/transcriptions"
MODEL = "whisper-large-v3"
TIMEOUT = (5, 30)
DEFAULT_PAUSE = 60

_paused_until = 0.0
# Texto em português e seus campos: quem lê o aviso pode usar outro idioma.
_problem: tuple[str, dict] | None = None


def is_configured() -> bool:
    return bool(groq_key())


def is_available() -> bool:
    return is_configured() and time.monotonic() >= _paused_until


def problem() -> str:
    """Por que o último ditado não passou pelo Groq; vazio se deu certo."""
    return t(_problem[0], **_problem[1]) if _problem else ""


def _pause_seconds(response: requests.Response) -> float:
    try:
        return max(1.0, float(response.headers.get("retry-after", "")))
    except ValueError:
        return DEFAULT_PAUSE


def transcribe(wav: bytes, context: str) -> str | None:
    global _paused_until, _problem
    if not is_available():
        return None
    try:
        response = requests.post(
            URL,
            headers={"Authorization": f"Bearer {groq_key()}"},
            files={"file": ("ditado.wav", wav, "audio/wav")},
            data={
                "model": MODEL,
                "language": i18n.current(),
                "temperature": "0",
                "prompt": context,
            },
            timeout=TIMEOUT,
        )
        if response.ok:
            text = str(response.json()["text"]).strip()
            _problem = None
            return text
    except (requests.RequestException, ValueError, KeyError, TypeError):
        _problem = (mark("sem resposta do Groq"), {})
        return None
    if response.status_code == 429:
        _paused_until = time.monotonic() + _pause_seconds(response)
        _problem = (mark("limite gratuito atingido"), {})
    elif response.status_code in (401, 403):
        _problem = (mark("chave recusada pelo Groq"), {})
    else:
        _problem = (mark("erro {status} no Groq"), {"status": response.status_code})
    return None
