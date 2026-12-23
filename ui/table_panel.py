"""Painel do dono no app principal: abrir a sala, ver código e link, encerrar."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

import streamlit as st

from services.config import ConfigError, Settings
from services.providers import ProviderError
from services.table_host import FAILED, OPEN, STARTING, TableHost
from services.table_room import DAILY_QUESTIONS, MAX_NAME_CHARS, RoomError, clean_name
from services.vector_db import VectorDBError

# Uma sala por vez, para o app inteiro.
HOST = TableHost()


def render(settings: Settings, prepare_rules: Callable[[], Any]) -> None:
    st.title("⚖️ Juiz de mesa")
    state = HOST.state
    if state.status in (STARTING, OPEN):
        _live_status()
        if st.button("Encerrar sala"):
            with st.spinner("Encerrando a sala e o link..."):
                HOST.stop()
            st.rerun()
        return

    if state.status == FAILED:
        st.error(state.problem)
    st.caption(
        "Um chat só para a mesa toda, com link público. Ele abre em qualquer celular, sem "
        "instalar nada, e sai do ar quando a sala fecha. As perguntas de todos usam a sua "
        f"chave: no máximo {DAILY_QUESTIONS} por dia, somando todas as salas."
    )
    with st.form("table_open"):
        name = st.text_input("Seu nome", max_chars=MAX_NAME_CHARS)
        limit = st.number_input("Máximo de perguntas", 5, DAILY_QUESTIONS, 40, step=5)
        hours = st.number_input("Fechar depois de (horas)", 1, 12, 6)
        submitted = st.form_submit_button("Abrir sala e link público", type="primary")
    if not submitted:
        return
    try:
        name = clean_name(name)
        # O índice fica pronto aqui; o processo da sala só o lê.
        prepare_rules()
        HOST.start(settings, host_name=name, question_limit=int(limit), hours=int(hours))
    except (RoomError, VectorDBError, ProviderError, ConfigError, OSError) as exc:
        st.error(str(exc))
        return
    st.rerun()


@st.fragment(run_every=2)
def _live_status() -> None:
    state = HOST.state
    if state.status not in (STARTING, OPEN):
        st.rerun()
    if state.status == STARTING:
        st.info("Abrindo a sala...")
        return
    with st.container(border=True):
        st.metric("Código da sala", state.code)
        closes = datetime.fromtimestamp(state.expires_at).strftime("%H:%M")
        st.caption(f"Fecha sozinha às {closes}, ou se este app for fechado.")
        if state.public_url:
            st.caption("Link para os convidados")
            st.code(state.public_url, language=None)
        elif state.problem:
            st.warning(f"A sala está aberta só neste computador. {state.problem}")
        elif state.approve_url:
            st.warning("O Tailscale pede uma liberação antes de criar o link público.")
            st.link_button("Liberar no Tailscale", state.approve_url)
        else:
            st.caption("Criando o link público...")
        st.link_button("Abrir o chat", state.local_url, type="primary")
