"""Mesa vista pelo dono: abrir a sala, chamar os convidados, conversar e encerrar."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

import streamlit as st

from services.config import DATA_DIR, ConfigError, Settings
from services.conversations import Conversation
from services.i18n import t
from services.providers import ProviderError, get_provider
from services.table_history import Recorder
from services.table_judge import make_answer
from services.table_room import (
    DAILY_QUESTIONS,
    MAX_NAME_CHARS,
    DailyLimit,
    Room,
    RoomError,
    clean_name,
)
from services.vector_db import VectorDBError
from ui import table_room, visitors
from ui.access_panel import render_link_status


def render(
    settings: Settings, prepare_rules: Callable[[], Any], open_settings: Callable[[], None]
) -> None:
    room = visitors.ROOM
    if room is not None and room.is_open:
        _render_invite(room, open_settings)
        table_room.render_as_host(room)
        return
    st.header(t("Juiz de mesa"))
    st.caption(
        t(
            "Um chat só para a mesa toda. Os convidados entram pelo link público com o código "
            "da sala, sem instalar nada, e não veem o resto do app. As perguntas de todos usam "
            "a sua chave: no máximo {limit} por dia, somando todas as salas. A conversa fica "
            "salva no histórico.",
            limit=DAILY_QUESTIONS,
        )
    )
    state = st.session_state
    if "_table_opening" in state:
        _open_room(settings, prepare_rules)
    with st.form("table_open"):
        st.text_input(
            t("Seu nome"), value=visitors.LOGIN.user[:MAX_NAME_CHARS], max_chars=MAX_NAME_CHARS,
            key="table_name",
        )
        st.number_input(
            t("Máximo de perguntas"), 5, DAILY_QUESTIONS, 40, step=5, key="table_limit"
        )
        st.number_input(t("Fechar depois de (horas)"), 1, 12, 6, key="table_hours")
        st.form_submit_button(t("Abrir sala"), type="primary", on_click=_ask_to_open)


def _ask_to_open() -> None:
    state = st.session_state
    state._table_opening = (state.table_name, int(state.table_limit), int(state.table_hours))


def _open_room(settings: Settings, prepare_rules: Callable[[], Any]) -> None:
    """O pedido fica na sessão até dar certo ou falhar: quem sair da aba o retoma ao voltar."""
    state = st.session_state
    name, limit, hours = state._table_opening
    try:
        with st.spinner(t("Abrindo a sala...")):
            room = Room(
                make_answer(get_provider(settings), prepare_rules()),
                host_name=name,
                question_limit=limit,
                hours=hours,
                daily=DailyLimit(DATA_DIR / "table_usage.json"),
                record=Recorder(clean_name(name)),
            )
    except (RoomError, VectorDBError, ProviderError, ConfigError, OSError) as exc:
        del state["_table_opening"]
        st.error(str(exc))
        return
    # Nesta ordem, sair da aba no meio não abre uma segunda sala depois.
    del state["_table_opening"]
    visitors.ROOM = room
    st.rerun()


def render_saved(conversation: Conversation, close: Callable[[], None]) -> None:
    """Sala encerrada, aberta pelo histórico."""
    with st.container(horizontal=True, vertical_alignment="center"):
        st.button(t("Voltar à mesa"), icon=":material/arrow_back:", on_click=close)
        st.caption(t("Sala encerrada. Só leitura."))
    table_room.render_saved(conversation)


def _render_invite(room: Room, open_settings: Callable[[], None]) -> None:
    with st.container(border=True):
        st.metric(t("Código da sala"), room.code)
        closes = datetime.fromtimestamp(room.expires_at).strftime("%H:%M")
        st.caption(
            t("Fecha sozinha às {time}, ou se o app for fechado no computador.", time=closes)
        )
        if visitors.LOGIN.wants_link:
            st.caption(t("Link para os convidados"))
            render_link_status()
        else:
            st.warning(t("Os convidados só entram com o link público ligado."))
            if st.button(t("Ligar em Ajustes")):
                open_settings()
        if st.button(t("Encerrar sala")):
            room.close()
            st.rerun()
