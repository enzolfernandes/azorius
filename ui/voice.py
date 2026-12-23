"""Voz no chat: campo de mensagem com microfone e leitura das respostas."""

from __future__ import annotations

from collections.abc import Iterable

import streamlit as st

from services import dictation, groq_speech
from ui import speech


def enable_reading() -> None:
    """Liga os botões Ouvir da página."""
    st.html(speech.SCRIPT, unsafe_allow_javascript=True)


def engine_label() -> str:
    """Onde o ditado vira texto agora, para os Ajustes."""
    if not groq_speech.is_configured():
        return (
            "O áudio vira texto neste PC e não sai dele. Para acertar mais, crie uma chave "
            "gratuita em https://console.groq.com/keys, coloque a linha `GROQ_API_KEY=...` no "
            "arquivo `.env` e reabra o app. O áudio passa a ir para o Groq, inclusive o dos "
            "convidados."
        )
    label = "O áudio vai para o Groq, que devolve o texto. Se ele falhar, este PC faz o ditado."
    if groq_speech.problem():
        label += f" No último ditado: {groq_speech.problem()}."
    return label


def privacy_note() -> str:
    """Aviso para quem dita sem ver os Ajustes."""
    if not groq_speech.is_configured():
        return ""
    return "O que você ditar vai para o Groq, um serviço externo, virar texto."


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
        "Preparando o ditado. Só na primeira vez, são 460 MB para baixar..."
        if dictation.needs_download()
        else "Escrevendo o que você ditou..."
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
