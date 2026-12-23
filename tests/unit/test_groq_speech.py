"""Ditado pelo Groq, com o modelo do PC de reserva, sem chamar a internet."""

from __future__ import annotations

import io
import wave

import numpy as np
import pytest
import requests

from services import dictation, groq_speech
from services.dictation import DictationError, transcribe
from tests.unit.test_dictation import recording
from ui import voice


class Reply:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code, self.body, self.headers = status, body, headers or {}
        self.ok = status < 400

    def json(self):
        if self.body is None:
            raise ValueError("sem JSON")
        return self.body


@pytest.fixture
def groq(monkeypatch):
    """Chave configurada; `replies` guarda o que o Groq responde, na ordem."""
    calls, replies = [], []

    def post(url, **request):
        calls.append(request)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setenv("GROQ_API_KEY", "gsk_segredo")
    monkeypatch.setattr(requests, "post", post)
    monkeypatch.setattr(dictation, "_has_speech", lambda samples: True)
    monkeypatch.setattr(dictation, "_transcribe_here", lambda samples, context: "texto do PC")
    post.calls, post.replies = calls, replies
    return post


def test_sends_only_checked_audio_and_the_cards(groq):
    groq.replies.append(Reply(body={"text": " Posso bloquear? "}))
    assert transcribe(recording(channels=2) + b"resto", ["Wall of Omens"]) == "Posso bloquear?"
    request = groq.calls[0]
    assert request["headers"] == {"Authorization": "Bearer gsk_segredo"}
    assert request["data"]["model"] == "whisper-large-v3" and request["data"]["language"] == "pt"
    assert request["data"]["prompt"].endswith("Wall of Omens.")
    sent = request["files"]["file"][1]
    assert b"resto" not in sent
    with wave.open(io.BytesIO(sent)) as wav:
        assert (wav.getnchannels(), wav.getframerate(), wav.getnframes()) == (1, 16000, 16000)


@pytest.mark.parametrize(
    ("reply", "problem"),
    [
        (requests.ConnectionError("gsk_segredo"), "sem resposta do Groq"),
        (Reply(body=None), "sem resposta do Groq"),
        (Reply(401), "chave recusada pelo Groq"),
        (Reply(500), "erro 500 no Groq"),
    ],
)
def test_failure_uses_this_pc_and_shows_why_in_settings(groq, reply, problem):
    groq.replies += [reply, Reply(body={"text": "ok"})]
    assert transcribe(recording()) == "texto do PC"
    assert problem in voice.engine_label() and "gsk_" not in voice.engine_label()
    assert transcribe(recording()) == "ok"
    assert problem not in voice.engine_label()


def test_free_limit_waits_before_asking_again(groq, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(groq_speech.time, "monotonic", lambda: now[0])
    groq.replies += [Reply(429, headers={"retry-after": "30"}), Reply(body={"text": "ok"})]
    assert transcribe(recording()) == transcribe(recording()) == "texto do PC"
    assert len(groq.calls) == 1
    now[0] += 31
    assert transcribe(recording()) == "ok"


def test_silence_is_not_sent(groq, monkeypatch):
    monkeypatch.setattr(dictation, "_has_speech", lambda samples: False)
    with pytest.raises(DictationError, match="nenhuma fala"):
        transcribe(recording())
    assert not groq.calls


def test_opening_the_app_does_not_load_the_local_model(groq, monkeypatch):
    monkeypatch.setattr(dictation, "is_installed", lambda: True)
    monkeypatch.setattr(dictation, "_load_model", lambda: pytest.fail("carregou o modelo"))
    dictation.warm_up()
    assert not groq.calls


def test_without_a_key_nothing_leaves_this_pc(groq, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", " ")
    assert transcribe(recording()) == "texto do PC"
    assert not groq.calls and not voice.privacy_note()
    assert "não sai dele" in voice.engine_label()


def test_speech_detector_hears_no_speech_in_silence():
    assert not dictation._has_speech(np.zeros(16000, np.float32))


@pytest.mark.parametrize("cards", [[], ["Sol Ring"], [f"Carta de nome bem comprido {i}" for i in range(12)]])
def test_context_fits_and_keeps_the_cards_of_the_conversation(cards):
    context = dictation._context(cards)
    assert len(context) <= dictation.MAX_CONTEXT_CHARS
    assert all(card in context for card in cards) and "tomo dano" in context
