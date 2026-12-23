"""Ditado: do WAV do navegador ao texto, sem baixar nem rodar o modelo."""

from __future__ import annotations

import io
import wave
from types import SimpleNamespace

import numpy as np
import pytest

from services import dictation
from services.dictation import MAX_SECONDS, SAMPLE_RATE, DictationError, transcribe


def recording(seconds=1.0, *, channels=1, rate=SAMPLE_RATE, level=16384) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(np.full(int(seconds * rate) * channels, level, "<i2").tobytes())
    return out.getvalue()


class FakeWhisper:
    text = " Posso bloquear?"

    def transcribe(self, samples, **options):
        self.samples, self.options = samples, options
        return iter([SimpleNamespace(text=self.text)]), None


@pytest.fixture
def whisper(monkeypatch):
    model = FakeWhisper()
    monkeypatch.setattr(dictation, "_model", model)
    return model


def test_recording_becomes_text_with_the_cards_of_the_conversation(whisper):
    assert transcribe(recording(channels=2), ["Wall of Omens"]) == "Posso bloquear?"
    assert whisper.samples.dtype == np.float32 and whisper.samples.shape == (SAMPLE_RATE,)
    assert whisper.samples[0] == pytest.approx(0.5)
    assert whisper.options["language"] == "pt"
    # A carta da conversa fica no fim, a parte que o Whisper nunca corta.
    assert whisper.options["initial_prompt"].endswith("Wall of Omens.")


@pytest.mark.parametrize(
    "bad", [b"", b"RIFFxxxx", b"\x1aE\xdf\xa3 webm", recording(rate=8000), recording(MAX_SECONDS + 1)]
)
def test_refuses_what_is_not_a_short_recording(whisper, bad):
    with pytest.raises(DictationError):
        transcribe(bad)
    assert not hasattr(whisper, "samples")


def test_silence_and_broken_model_become_messages(whisper, monkeypatch):
    whisper.text = "  "
    with pytest.raises(DictationError, match="nenhuma fala"):
        transcribe(recording())

    def broken():
        raise OSError("C:/Users/dono/segredo")

    monkeypatch.setattr(dictation, "_load_model", broken)
    with pytest.raises(DictationError) as error:
        transcribe(recording())
    assert "segredo" not in str(error.value)


def test_warm_up_never_downloads_nor_breaks_the_app(monkeypatch, tmp_path):
    loads = []

    def load():
        loads.append(1)
        raise OSError("sem memória")

    monkeypatch.setattr(dictation, "_load_model", load)
    monkeypatch.setattr(dictation, "DICTATION_DIR", tmp_path)
    dictation.warm_up()
    assert not loads
    monkeypatch.setattr(dictation, "is_installed", lambda: True)
    dictation.warm_up()
    assert loads and not dictation._lock.locked()
