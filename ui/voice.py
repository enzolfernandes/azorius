"""Voz no chat: campo de mensagem com microfone e leitura das respostas."""

from __future__ import annotations

from collections.abc import Iterable

import streamlit as st

from services import dictation
from ui import speech


def enable_reading() -> None:
    """Liga os botões Ouvir da página."""
    st.html(speech.SCRIPT, unsafe_allow_javascript=True)


def chat_box(
    placeholder: str, *, key: str, card_names: Iterable[str] = (), max_chars: int | None = None
) -> str | None:
    """Mensagem enviada. O que foi ditado volta ao campo, para conferir antes de enviar."""
    state = st.session_state
    dictated = state.pop(f"_dictated_{key}", None)
    if dictated:
        # O campo só aceita valor novo antes de ser desenhado.
        state[key] = dictated["text"]
        if dictated["error"]:
            st.toast(dictated["error"], icon="⚠️")
    sent = st.chat_input(placeholder, key=key, max_chars=max_chars, accept_audio=True)
    if not sent:
        return None
    if sent.audio is None:
        return sent.text or None

    waiting = (
        "Escrevendo o que você ditou..."
        if dictation.is_installed()
        else "Preparando o ditado. Só na primeira vez, são 460 MB para baixar..."
    )
    spoken, error = "", ""
    with st.spinner(waiting):
        try:
            spoken = dictation.transcribe(sent.audio.getvalue(), card_names)
        except dictation.DictationError as exc:
            error = str(exc)
    text = " ".join(part for part in (sent.text.strip(), spoken) if part)
    state[f"_dictated_{key}"] = {"text": text[:max_chars], "error": error}
    st.rerun()
