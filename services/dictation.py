"""Ditado: transforma a gravação do microfone em texto, sem sair deste PC.

Usa o Whisper local: não gasta créditos, não manda áudio a terceiros e funciona em
qualquer navegador. O modelo é baixado uma vez, no primeiro ditado.
"""

from __future__ import annotations

import contextlib
import io
import threading
import wave
from collections.abc import Iterable

import numpy as np

from services.config import DICTATION_DIR

SAMPLE_RATE = 16_000
# Cabe no server.maxUploadSize de .streamlit/config.toml (32 KB por segundo).
MAX_SECONDS = 90
MAX_CONTEXT_CARDS = 12

_MODEL = "small"
_MODEL_REVISION = "536b0662742c02347bc0e980a01041f333bce120"
_MODEL_FILES = ("config.json", "tokenizer.json", "vocabulary.txt", "model.bin")
# O Whisper escreve certo o que já viu no contexto; sem ele, "Smothering Tithe" vira
# "motorinhos" e "tomo dano" vira "tô mudando". Se o texto passar do limite, ele corta
# o começo: por isso as cartas mais jogadas ficam no fim da lista.
_COMMON_CARDS = (
    "Wrath of God", "Farewell", "Blasphemous Act", "Dockside Extortionist", "Beast Within",
    "Heroic Intervention", "Vampiric Tutor", "Fierce Guardianship", "Teferi's Protection",
    "Esper Sentinel", "Mystic Remora", "Swiftfoot Boots", "Lightning Greaves", "Ashnod's Altar",
    "Blood Artist", "Demonic Tutor", "Path to Exile", "Lightning Bolt", "Smothering Tithe",
    "Rhystic Study", "Cyclonic Rift", "Swords to Plowshares", "Counterspell", "Command Tower",
    "Arcane Signet", "Sol Ring",
)
_GAME_TERMS = (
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
                raise DictationError("Formato de gravação não reconhecido.")
            if wav.getnframes() > MAX_SECONDS * SAMPLE_RATE:
                raise DictationError(f"Gravação longa demais. O limite é {MAX_SECONDS} segundos.")
            channels = wav.getnchannels()
            data = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
    except (wave.Error, EOFError, ValueError) as exc:
        raise DictationError("Formato de gravação não reconhecido.") from exc
    return data.reshape(-1, channels).mean(axis=1).astype(np.float32) / 32768


def _context(card_names: Iterable[str]) -> str:
    recent = list(dict.fromkeys(card_names))[:MAX_CONTEXT_CARDS]
    parts = [f"Magic: The Gathering, com cartas como {', '.join(_COMMON_CARDS)}.", _GAME_TERMS]
    if recent:
        parts.append(f"Cartas em jogo: {', '.join(recent)}.")
    return " ".join(parts)


def warm_up() -> None:
    """Carrega o modelo antes do primeiro ditado, se ele já foi baixado."""
    if is_installed():
        # Uma falha aqui aparece para a pessoa quando ela ditar.
        with contextlib.suppress(Exception), _lock:
            _load_model()


def transcribe(recording: bytes, card_names: Iterable[str] = ()) -> str:
    """Texto falado em português. `card_names`: cartas já citadas na conversa."""
    samples = _samples(recording)
    try:
        with _lock:
            segments, _ = _load_model().transcribe(
                samples, language="pt", vad_filter=True, initial_prompt=_context(card_names)
            )
            text = "".join(segment.text for segment in segments).strip()
    except Exception as exc:  # download, memória ou biblioteca nativa
        raise DictationError(
            "O ditado não funcionou no computador do Azorius. Digite a mensagem."
        ) from exc
    if not text:
        raise DictationError("Não ouvi nenhuma fala na gravação.")
    return text
