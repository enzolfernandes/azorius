"""Página da sala: entrada do convidado e o chat comum.

Roda no processo de `ui/table_server.py`, que não tem deckbuilder, Configurações
nem conversas salvas.
"""

from __future__ import annotations

import html
import secrets

import streamlit as st

from services import access
from services.mana_symbols import (
    MANA_SYMBOL_CSS,
    replace_mana_symbols,
    replace_mana_symbols_escaped,
)
from services.table_judge import CARD_MENTION
from services.table_room import (
    ANSWERING,
    CODE_LENGTH,
    FAILED,
    MAX_NAME_CHARS,
    MAX_QUESTION_CHARS,
    WAITING,
    Exchange,
    Room,
    RoomError,
)

REFRESH_SECONDS = 2

# Definida por `ui/table_server.py` antes de a página abrir.
ROOM: Room | None = None


def visitor_is_host() -> bool:
    return access.is_local_visit(st.context.ip_address, st.context.headers)


def _token() -> str:
    """Identidade desta aba na sala; fica só no servidor."""
    return st.session_state.setdefault("table_token", secrets.token_hex(16))


def render() -> None:
    st.title("⚖️ Juiz de mesa")
    room = ROOM
    if room is None or not room.is_open:
        st.info("A sala fechou.")
        return
    is_host = visitor_is_host()
    if is_host:
        room.join_as_host(_token())
    elif not room.touch(_token()):
        _render_entry(room)
        return
    _render_chat(room, is_host=is_host)


def _render_entry(room: Room) -> None:
    with st.form("table_entry"):
        code = st.text_input(
            "Código da sala",
            value=st.query_params.get("sala", "")[:CODE_LENGTH].upper(),
            max_chars=CODE_LENGTH,
            placeholder="4 letras",
        )
        name = st.text_input(
            "Seu nome",
            value=st.query_params.get("nome", "")[:MAX_NAME_CHARS],
            max_chars=MAX_NAME_CHARS,
        )
        submitted = st.form_submit_button("Entrar", type="primary", width="stretch")
    if not submitted:
        return
    address = access.visitor_address(st.context.ip_address, st.context.headers)
    try:
        room.enter(code, name, token=_token(), address=address)
    except RoomError as exc:
        st.error(str(exc))
        return
    # Se o celular perder a conexão, o formulário volta preenchido.
    st.query_params.update(sala=room.code, nome=name.strip())
    st.rerun()


# Chat comum -----------------------------------------------------------------


def _render_chat(room: Room, *, is_host: bool) -> None:
    question = st.chat_input("Pergunte ao juiz", max_chars=MAX_QUESTION_CHARS, key="table_question")
    if question:
        try:
            room.ask(_token(), question)
        except RoomError as exc:
            st.toast(str(exc), icon="⚠️")
    st.html(MANA_SYMBOL_CSS)
    _live_chat(room, is_host)


@st.fragment(run_every=REFRESH_SECONDS)
def _live_chat(room: Room, is_host: bool) -> None:
    if not room.is_open or not room.touch(_token()):
        st.rerun()
    st.caption(
        f"Na sala: {_plain(', '.join(room.people()))} · "
        f"Perguntas restantes: {room.questions_left}"
    )
    if is_host and room.is_locked:
        st.warning(
            "Alguém errou o código vezes demais e a entrada foi trancada. Quem já está "
            "dentro continua; para receber mais gente, encerre e abra outra sala."
        )
    exchanges = room.exchanges()
    if not exchanges:
        st.caption("Todos aqui veem as mesmas perguntas e respostas. Cite as cartas pelo nome.")
    for exchange in exchanges:
        _render_exchange(exchange, is_host)


def _plain(text: str) -> str:
    """Texto de convidado sem efeito de markdown."""
    return "".join(f"\\{c}" if c in r"\`*_{}[]()#+-.!|<>~$:" else c for c in text)


def _safe_answer(text: str) -> str:
    """Markdown da resposta, sem HTML nem imagens vindas do texto do modelo."""
    return replace_mana_symbols(text.replace("<", "&lt;").replace("![", "!\\["))


def _render_exchange(exchange: Exchange, is_host: bool) -> None:
    with st.chat_message(exchange.author):
        body = replace_mana_symbols_escaped(CARD_MENTION.sub(r"\1", exchange.question))
        st.html(
            f"<strong>{html.escape(exchange.author)}</strong>"
            f'<div style="white-space: pre-wrap; overflow-wrap: anywhere">{body}</div>'
        )
    with st.chat_message("assistant"):
        if exchange.status == WAITING:
            st.caption("Na fila.")
        elif exchange.status == FAILED:
            st.error("O juiz não conseguiu responder. Mande a pergunta de novo.")
        elif not exchange.answer:
            st.caption("O juiz está consultando as regras...")
        else:
            st.markdown(_safe_answer(exchange.answer), unsafe_allow_html=True)
            if exchange.status == ANSWERING:
                st.caption("Escrevendo...")
        images = [card for card in exchange.cards if card.get("image_url")]
        if images:
            with st.expander("Cartas: " + _plain(", ".join(c["name"] for c in images))):
                with st.container(horizontal=True):
                    for card in images:
                        st.image(card["image_url"], width=220, alt=card["name"])
        if exchange.warnings and exchange.status != FAILED:
            st.caption("O juiz teve dificuldade para achar cartas ou regras; confira a resposta.")
        # O detalhe do erro pode trazer pedaços da chave: só o dono vê.
        if is_host:
            for warning in exchange.warnings:
                st.caption(f"Detalhe, só para você: {_plain(warning)}")
