"""Página da sala: entrada do convidado e o chat comum.

Roda no processo de `ui/table_server.py`, que não tem deckbuilder, Ajustes
nem conversas salvas. Do que o dono configurou, a sala só lê o visual.
"""

from __future__ import annotations

import json
import secrets

import streamlit as st

from services import access
from services.card_preview import linkify_known_cards, popover_ids
from services.config import load_appearance
from services.mana_symbols import MANA_SYMBOL_CSS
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
from ui import blocks, skins
from ui.rules import official_rules

REFRESH_SECONDS = 2

# Definida por `ui/table_server.py` antes de a página abrir.
ROOM: Room | None = None


def visitor_is_host() -> bool:
    return access.is_local_visit(st.context.ip_address, st.context.headers)


def _token() -> str:
    """Identidade desta aba na sala; fica só no servidor."""
    return st.session_state.setdefault("table_token", secrets.token_hex(16))


def _look() -> tuple[str, str]:
    """Visual escolhido pelo dono nos Ajustes do app; a sala só o lê."""
    return skins.resolve(*load_appearance())


def _render_top(note: str) -> None:
    look = st.session_state["table_look"] = _look()
    st.html(f"<style>{skins.css(*look)}{skins.ROOM_CSS}</style>")
    st.html(MANA_SYMBOL_CSS)
    with st.container(
        key="az-sala",
        horizontal=True,
        vertical_alignment="center",
        horizontal_alignment="distribute",
    ):
        st.html('<div class="az-brand">Azorius</div>')
        st.html(f'<div class="az-room">{note}</div>')


def render() -> None:
    room = ROOM
    inside = room is not None and room.is_open and (visitor_is_host() or room.touch(_token()))
    _render_top(f"Sala <b>{room.code}</b>" if inside else "Juiz de mesa")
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
    st.header("Entre na mesa")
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
    with st.container(key="az-entrada"):
        question = st.chat_input(
            "Pergunte ao juiz", max_chars=MAX_QUESTION_CHARS, key="table_question"
        )
    if question:
        try:
            room.ask(_token(), question)
        except RoomError as exc:
            st.toast(str(exc), icon="⚠️")
    _live_chat(room, is_host)


@st.fragment(run_every=REFRESH_SECONDS)
def _live_chat(room: Room, is_host: bool) -> None:
    changed_look = _look() != st.session_state.get("table_look")
    if not room.is_open or not room.touch(_token()) or changed_look:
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
        st.html(
            blocks.empty(
                "Qual é a dúvida?",
                "Todos aqui veem as mesmas perguntas e respostas. Cite as cartas pelo nome.",
            )
        )
        return
    me = room.name_of(_token())
    for index, exchange in enumerate(exchanges):
        _render_exchange(index, exchange, me=me, is_host=is_host)
    _follow_last_question(len(exchanges) - 1, mine=exchanges[-1].author == me)


def _anchor(index: int) -> str:
    return f"az-mesa-pergunta-{index}"


def _follow_last_question(index: int, *, mine: bool) -> None:
    """Leva à pergunta nova, menos quem subiu a tela para ler uma resposta antiga."""
    # Quem acabou de entrar vai direto à última pergunta.
    first = st.session_state.setdefault("table_first_seen", index) == index
    # O texto só muda quando chega pergunta; sem mudança o navegador não repete a rolagem.
    st.html(
        "<script>setTimeout(()=>{"
        f"const q=document.getElementById({json.dumps(_anchor(index))});"
        "const m=q?.closest('[data-testid=stMain]');"
        "const near=m&&m.scrollHeight-m.scrollTop-m.clientHeight<m.clientHeight;"
        f"if({json.dumps(mine or first)}||near)q?.scrollIntoView({{block:'start'}})}},60)</script>",
        unsafe_allow_javascript=True,
    )


def _plain(text: str) -> str:
    """Texto de convidado sem efeito de markdown."""
    return "".join(f"\\{c}" if c in r"\`*_{}[]()#+-.!|<>~$:" else c for c in text)


def _without_brackets(text: str) -> str:
    return CARD_MENTION.sub(r"\1", text)


def _render_exchange(index: int, exchange: Exchange, *, me: str, is_host: bool) -> None:
    question = blocks.message(
        _without_brackets(exchange.question), mine=exchange.author == me, author=exchange.author
    )
    st.html(f'<div class="az-anchor" id="{_anchor(index)}">{question}</div>')
    answer = _without_brackets(exchange.answer)
    if exchange.status == WAITING:
        st.caption("Na fila.")
    elif exchange.status == FAILED:
        st.error("O juiz não conseguiu responder. Mande a pergunta de novo.")
    elif not answer:
        st.caption("O juiz está consultando as regras...")
    elif exchange.status == ANSWERING:
        writing = linkify_known_cards(
            blocks.without_opening(answer), [], {}, popover_ids(f"mesa{index}")
        )
        st.html(blocks.reply(writing))
        st.caption("Escrevendo...")
    else:
        rules, _ = official_rules()
        st.html(
            blocks.judge_answer(answer, exchange.cards, rules, popover_ids(f"mesa{index}"))
        )
    if exchange.warnings and exchange.status != FAILED:
        st.caption("O juiz teve dificuldade para achar cartas ou regras; confira a resposta.")
    # O detalhe do erro pode trazer pedaços da chave: só o dono vê.
    if is_host:
        for warning in exchange.warnings:
            st.caption(f"Detalhe, só para você: {_plain(warning)}")
