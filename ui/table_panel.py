"""Mesa vista pelo dono: abrir a sala, chamar os convidados, conversar e encerrar."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

import streamlit as st

from services.config import DATA_DIR, ConfigError, Settings
from services.providers import ProviderError, get_provider
from services.table_judge import make_answer
from services.table_room import (
    DAILY_QUESTIONS,
    MAX_NAME_CHARS,
    DailyLimit,
    Room,
    RoomError,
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
    st.header("Juiz de mesa")
    st.caption(
        "Um chat só para a mesa toda. Os convidados entram pelo link público com o código da "
        "sala, sem instalar nada, e não veem o resto do app. As perguntas de todos usam a sua "
        f"chave: no máximo {DAILY_QUESTIONS} por dia, somando todas as salas."
    )
    with st.form("table_open"):
        name = st.text_input(
            "Seu nome", value=visitors.LOGIN.user[:MAX_NAME_CHARS], max_chars=MAX_NAME_CHARS
        )
        limit = st.number_input("Máximo de perguntas", 5, DAILY_QUESTIONS, 40, step=5)
        hours = st.number_input("Fechar depois de (horas)", 1, 12, 6)
        submitted = st.form_submit_button("Abrir sala", type="primary")
    if not submitted:
        return
    try:
        visitors.ROOM = Room(
            make_answer(get_provider(settings), prepare_rules()),
            host_name=name,
            question_limit=int(limit),
            hours=int(hours),
            daily=DailyLimit(DATA_DIR / "table_usage.json"),
        )
    except (RoomError, VectorDBError, ProviderError, ConfigError, OSError) as exc:
        st.error(str(exc))
        return
    st.rerun()


def _render_invite(room: Room, open_settings: Callable[[], None]) -> None:
    with st.container(border=True):
        st.metric("Código da sala", room.code)
        closes = datetime.fromtimestamp(room.expires_at).strftime("%H:%M")
        st.caption(f"Fecha sozinha às {closes}, ou se o app for fechado no computador.")
        if visitors.LOGIN.wants_link:
            st.caption("Link para os convidados")
            render_link_status()
        else:
            st.warning("Os convidados só entram com o link público ligado.")
            if st.button("Ligar em Ajustes"):
                open_settings()
        if st.button("Encerrar sala"):
            room.close()
            st.rerun()
