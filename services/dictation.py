"""Ditado: transforma a gravação do microfone em texto.

Com chave do Groq no .env, a transcrição é feita lá, por um modelo que acerta mais.
Sem chave, sem internet ou no limite gratuito, usa o Whisper deste PC, que não manda
áudio a terceiros. O modelo local é baixado uma vez, quando for preciso.
"""

from __future__ import annotations

import contextlib
import io
import threading
import wave
from collections.abc import Iterable

import numpy as np

from services import groq_speech, i18n
from services.config import DICTATION_DIR
from services.i18n import mark, t

SAMPLE_RATE = 16_000
# Cabe no server.maxUploadSize de .streamlit/config.toml (32 KB por segundo).
MAX_SECONDS = 90
MAX_CONTEXT_CARDS = 12
# O Groq aceita 224 tokens de contexto, e nomes de cartas rendem uns 3 caracteres cada.
MAX_CONTEXT_CHARS = 600

_MODEL = "small"
_MODEL_REVISION = "536b0662742c02347bc0e980a01041f333bce120"
_MODEL_FILES = ("config.json", "tokenizer.json", "vocabulary.txt", "model.bin")
# O Whisper escreve certo o que já viu no contexto; sem ele, "Smothering Tithe" vira
# "motorinhos" e "tomo dano" vira "tô mudando". O que passa do limite
# sai pelo começo: por isso as cartas mais jogadas ficam no fim da lista.
_COMMON_CARDS = (
    "Wrath of God", "Farewell", "Blasphemous Act", "Dockside Extortionist", "Beast Within",
    "Heroic Intervention", "Vampiric Tutor", "Fierce Guardianship", "Teferi's Protection",
    "Esper Sentinel", "Mystic Remora", "Swiftfoot Boots", "Lightning Greaves", "Ashnod's Altar",
    "Blood Artist", "Demonic Tutor", "Path to Exile", "Lightning Bolt", "Smothering Tithe",
    "Rhystic Study", "Cyclonic Rift", "Swords to Plowshares", "Counterspell", "Command Tower",
    "Arcane Signet", "Sol Ring",
)
_GAME_TERMS = mark(
    "O jogador fala português: bloqueei, ataquei, tomo dano, conjurar mágica, pilha, gatilho, "
    "exilar, sacrificar, comandante, planinauta, token indestrutível, fichas, trample, atropelar, "
    "deathtouch, toque mortífero, vínculo com a vida."
)

_lock = threading.Lock()
_model = None


class DictationError(Exception):
    """Gravação que não virou texto; a mensagem pode ir para a tela."""


def is_installed() -> bool:
    return all((DICTATION_DIR / name).is_file() for name in _MODEL_FILES)


def _load_model():
    global _model
    if _model is None:
        # Import tardio: pesa na abertura do app e só serve a quem dita.
        from faster_whisper import WhisperModel, download_model

        if not is_installed():
            download_model(_MODEL, output_dir=str(DICTATION_DIR), revision=_MODEL_REVISION)
        _model = WhisperModel(str(DICTATION_DIR), device="cpu", compute_type="int8")
    return _model


def _samples(recording: bytes) -> np.ndarray:
    # Só WAV simples: a gravação pode vir de um convidado, e um decodificador
    # geral aceitaria qualquer tipo de arquivo.
    try:
        with wave.open(io.BytesIO(recording)) as wav:
            if wav.getsampwidth() != 2 or wav.getframerate() != SAMPLE_RATE:
                raise DictationError(t("Formato de gravação não reconhecido."))
            if wav.getnframes() > MAX_SECONDS * SAMPLE_RATE:
                raise DictationError(
                    t("Gravação longa demais. O limite é {seconds} segundos.", seconds=MAX_SECONDS)
                )
            channels = wav.getnchannels()
            data = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
    except (wave.Error, EOFError, ValueError) as exc:
        raise DictationError(t("Formato de gravação não reconhecido.")) from exc
    return data.reshape(-1, channels).mean(axis=1).astype(np.float32) / 32768


def _context(card_names: Iterable[str]) -> str:
    recent = list(dict.fromkeys(card_names))[:MAX_CONTEXT_CARDS]
    ending = t(_GAME_TERMS)
    if recent:
        ending += " " + t("Cartas em jogo: {names}.", names=", ".join(recent))
    for first in range(len(_COMMON_CARDS)):
        common = ", ".join(_COMMON_CARDS[first:])
        text = t("Magic: The Gathering, com cartas como {common}.", common=common) + f" {ending}"
        if len(text) <= MAX_CONTEXT_CHARS:
            return text
    return ending[-MAX_CONTEXT_CHARS:]


def _has_speech(samples: np.ndarray) -> bool:
    # Em silêncio o Whisper inventa frases, e o envio gastaria o limite gratuito.
    from faster_whisper.vad import get_speech_timestamps

    return bool(get_speech_timestamps(samples))


def _as_wav(samples: np.ndarray) -> bytes:
    """Só o áudio já conferido sai deste PC, nunca o arquivo como chegou."""
    out = io.BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes((samples * 32767).astype("<i2").tobytes())
    return out.getvalue()


def needs_download() -> bool:
    return not groq_speech.is_available() and not is_installed()


def warm_up() -> None:
    """Prepara o primeiro ditado. Com o Groq, poupa a memória do modelo local."""
    # Uma falha aqui aparece para a pessoa quando ela ditar.
    with contextlib.suppress(Exception):
        if groq_speech.is_configured():
            _has_speech(np.zeros(SAMPLE_RATE, np.float32))
        elif is_installed():
            with _lock:
                _load_model()


def _transcribe_here(samples: np.ndarray, context: str) -> str:
    with _lock:
        segments, _ = _load_model().transcribe(
            samples, language=i18n.current(), vad_filter=True, initial_prompt=context
        )
        return "".join(segment.text for segment in segments).strip()


def transcribe(recording: bytes, card_names: Iterable[str] = ()) -> str:
    """Texto falado no idioma de quem dita. `card_names`: cartas já citadas na conversa."""
    samples = _samples(recording)
    context = _context(card_names)
    try:
        text = None
        if groq_speech.is_available():
            text = (
                groq_speech.transcribe(_as_wav(samples), context) if _has_speech(samples) else ""
            )
        if text is None:
            text = _transcribe_here(samples, context)
    except Exception as exc:  # download, memória ou biblioteca nativa
        raise DictationError(
            t("O ditado não funcionou no computador do Azorius. Digite a mensagem.")
        ) from exc
    if not text:
        raise DictationError(t("Não ouvi nenhuma fala na gravação."))
    return text
