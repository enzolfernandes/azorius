"""Voz no chat: campo de mensagem com microfone e leitura das respostas."""

from __future__ import annotations

from collections.abc import Callable, Iterable

import streamlit as st

from services import dictation, groq_speech
from services.i18n import t
from ui import background, speech


def enable_reading() -> None:
    """Liga os botões Ouvir da página."""
    st.html(speech.SCRIPT, unsafe_allow_javascript=True)


def engine_label() -> str:
    """Onde o ditado vira texto agora, para os Ajustes."""
    if not groq_speech.is_configured():
        return t(
            "O áudio vira texto neste PC e não sai dele. Para acertar mais, crie uma chave "
            "gratuita em https://console.groq.com/keys, coloque a linha `GROQ_API_KEY=...` no "
            "arquivo `.env`, feche o Azorius e abra de novo. O áudio passa a ir para o Groq, "
            "inclusive o dos convidados."
        )
    label = t(
        "O áudio vai para o Groq, que devolve o texto. Se ele falhar, este PC faz o ditado."
    )
    if groq_speech.problem():
        label += " " + t("No último ditado: {problem}.", problem=groq_speech.problem())
    return label


def privacy_note() -> str:
    """Aviso para quem dita sem ver os Ajustes."""
    if not groq_speech.is_configured():
        return ""
    return t("O que você ditar vai para o Groq, um serviço externo, virar texto.")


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
    errand = f"dictation_{key}"
    dictated = background.take(errand)
    if dictated:
        # O campo só aceita valor novo antes de ser desenhado.
        text, error = dictated.result
        state[key] = text[:max_chars]
        if error:
            st.toast(error, icon="⚠️")
    is_dictating = background.is_running(errand)

    st.chat_input(
        placeholder,
        key=key,
        max_chars=max_chars,
        accept_audio=True,
        disabled=disabled or is_dictating,
        on_submit=lambda: _receive(state[key], errand, on_text, list(card_names)),
    )
    if is_dictating:
        background.render_wait(errand)


def _receive(sent, errand: str, on_text: Callable[[str], None], card_names: list[str]) -> None:
    if not sent:
        return
    if sent.audio is None:
        if sent.text:
            on_text(sent.text)
        return

    typed, recording = sent.text.strip(), sent.audio.getvalue()

    def transcribe() -> tuple[str, str]:
        try:
            return f"{typed} {dictation.transcribe(recording, card_names)}".strip(), ""
        except dictation.DictationError as exc:
            return typed, str(exc)

    waiting = (
        t("Preparando o ditado. Só na primeira vez, são 460 MB para baixar...")
        if dictation.needs_download()
        else t("Escrevendo o que você ditou...")
    )
    background.begin(errand, waiting, transcribe)
