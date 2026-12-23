"""Voz no chat: campo de mensagem com microfone e leitura das respostas."""

from __future__ import annotations

from collections.abc import Callable, Iterable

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
    placeholder: str,
    *,
    key: str,
    on_text: Callable[[str], None],
    card_names: Iterable[str] = (),
    max_chars: int | None = None,
    disabled: bool = False,
) -> None:
    """Campo de mensagem. O que foi ditado volta a ele, para conferir antes de enviar.

    `on_text` recebe a mensagem antes de a tela ser redesenhada: um toque logo em
    seguida não a perde.
    """
    state = st.session_state
    dictated = state.pop(f"_dictated_{key}", None)
    if dictated:
        # O campo só aceita valor novo antes de ser desenhado.
        state[key] = dictated["text"]
        if dictated["error"]:
            st.toast(dictated["error"], icon="⚠️")

    def submit() -> None:
        sent = state[key]
        if sent and sent.audio is None and sent.text:
            on_text(sent.text)

    sent = st.chat_input(
        placeholder,
        key=key,
        max_chars=max_chars,
        accept_audio=True,
        disabled=disabled,
        on_submit=submit,
    )
    if not sent or sent.audio is None:
        return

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
