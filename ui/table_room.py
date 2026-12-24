"""Chat da sala do juiz de mesa, para o convidado e para o dono.

O convidado chega aqui já com o código conferido por `ui/gate.py`. Do que o
dono configurou, a tela dele só lê o visual.
"""

from __future__ import annotations

import json
import secrets

import streamlit as st

from services.card_preview import popover_ids
from services.config import load_appearance
from services.conversations import Conversation
from services.i18n import mark, t
from services.mana_symbols import MANA_SYMBOL_CSS
from services.table_history import host_of, saved_exchanges
from services.table_judge import CARD_MENTION
from services.table_room import (
    ANSWERING,
    FAILED,
    MAX_QUESTION_CHARS,
    WAITING,
    Exchange,
    Room,
    RoomError,
)
from ui import blocks, language, skins, visitors, voice
from ui.rules import official_rules

REFRESH_SECONDS = 2
JUDGE_NAME = mark("Juiz")


def _look() -> tuple[str, str]:
    """Visual escolhido pelo dono nos Ajustes."""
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
        st.html(f'<div class="az-brand">{blocks.mascot()}Azorius</div>')
        # Cada convidado escolhe o próprio idioma; o do administrador não muda.
        address, other = language.switch_link()
        st.html(
            f'<div class="az-room">{note} · <a href="{address}" target="_self">{other}</a>'
            f' · <a href="/sair" target="_self">{t("Sair")}</a></div>'
        )


def _render_end(text: str) -> None:
    _render_top(t("Juiz de mesa"))
    st.info(text)
    st.html(f'<a href="/sair" target="_self">{t("Voltar à entrada")}</a>')


def render_as_guest() -> None:
    """Página inteira do convidado."""
    room = visitors.ROOM
    if room is None or not room.is_open:
        _render_end(t("A sala fechou."))
        return
    _render_top(t("Sala <b>{code}</b>", code=room.code))
    voice.enable_reading()
    _render_chat(room, visitors.guest_token(), is_host=False)


def render_as_host(room: Room) -> None:
    """Chat dentro do app do dono."""
    token = st.session_state.setdefault("table_token", secrets.token_hex(16))
    room.join_as_host(token)
    _render_chat(room, token, is_host=True)


def render_signed_out() -> None:
    """A senha mudou, o acesso venceu ou outra sala abriu com esta aba ainda aberta."""
    _render_end(t("Seu acesso terminou. Entre de novo para continuar."))


def render_saved(conversation: Conversation) -> None:
    """Uma sala encerrada, só para leitura."""
    exchanges = saved_exchanges(conversation)
    cards = blocks.consulted_cards([e.cards for e in exchanges])
    if cards:
        st.html(blocks.card_history(cards, popover_ids("mesa-consultadas")))
    for index, exchange in enumerate(exchanges):
        _render_exchange(index, exchange, me=host_of(conversation), is_host=True, is_live=False)


# Chat comum -----------------------------------------------------------------


def _render_chat(room: Room, token: str, *, is_host: bool) -> None:
    def ask(question: str) -> None:
        try:
            room.ask(token, question)
        except RoomError as exc:
            st.toast(str(exc), icon="⚠️")

    with st.container(key="az-entrada"):
        voice.chat_box(
            t("Pergunte ao juiz"),
            key="table_question",
            card_names=[c["name"] for e in reversed(room.exchanges()) for c in e.cards],
            max_chars=MAX_QUESTION_CHARS,
            on_text=ask,
        )
    _live_chat(room, token, is_host)


@st.fragment(run_every=REFRESH_SECONDS)
def _live_chat(room: Room, token: str, is_host: bool) -> None:
    changed_look = not is_host and _look() != st.session_state.get("table_look")
    signed_out = is_host and visitors.current_role() != visitors.OWNER
    if not room.is_open or not room.touch(token) or changed_look or signed_out:
        st.rerun()
    st.caption(
        t(
            "Na sala: {people} · Perguntas restantes: {left}",
            people=_plain(", ".join(room.people())),
            left=room.questions_left,
        )
    )
    if is_host and room.is_locked:
        st.warning(
            t(
                "Alguém errou o código vezes demais e a entrada foi trancada. Quem já está "
                "dentro continua; para receber mais gente, encerre e abra outra sala."
            )
        )
    exchanges = room.exchanges()
    if not exchanges:
        st.html(
            blocks.empty(
                t("Qual é a dúvida?"),
                t(
                    "Todos aqui veem as mesmas perguntas e respostas, e elas ficam salvas para "
                    "quem abriu a sala. Cite as cartas pelo nome."
                )
                + " "
                + voice.privacy_note(),
            )
        )
        return
    # O lugar existe mesmo vazio, para a primeira carta não deslocar a conversa.
    history_spot = st.empty()
    consulted = blocks.consulted_cards([e.cards for e in exchanges])
    if consulted:
        history_spot.html(blocks.card_history(consulted, popover_ids("mesa-consultadas")))
    me = room.name_of(token)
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
        # Sem "<" no script: o Streamlit descarta inteiro o que parece ter outra tag dentro.
        "const near=m&&m.clientHeight>m.scrollHeight-m.scrollTop-m.clientHeight;"
        f"if({json.dumps(mine or first)}||near)q?.scrollIntoView({{block:'start'}})}},60)</script>",
        unsafe_allow_javascript=True,
    )


def _plain(text: str) -> str:
    """Texto de convidado sem efeito de markdown."""
    return "".join(f"\\{c}" if c in r"\`*_{}[]()#+-.!|<>~$:" else c for c in text)


def _without_brackets(text: str) -> str:
    return CARD_MENTION.sub(r"\1", text)


def _render_exchange(
    index: int, exchange: Exchange, *, me: str, is_host: bool, is_live: bool = True
) -> None:
    question = blocks.message(
        _without_brackets(exchange.question), mine=exchange.author == me, author=exchange.author
    )
    st.html(f'<div class="az-anchor" id="{_anchor(index)}">{question}</div>')
    answer = _without_brackets(exchange.answer)
    if exchange.status == WAITING:
        st.html(blocks.progress(t("Na fila."), blocks.LOOKS))
    elif exchange.status == FAILED:
        failed = t("O juiz não conseguiu responder.")
        st.error(f"{failed} {t('Mande a pergunta de novo.')}" if is_live else failed)
    elif not answer:
        st.html(blocks.progress(t("O juiz está consultando as regras..."), blocks.THINKS))
    elif exchange.status == ANSWERING:
        draft = blocks.judge_draft(answer, popover_ids(f"mesa{index}"), author=t(JUDGE_NAME))
        # Só com a palavra de abertura ainda não há o que mostrar.
        if draft:
            st.html(draft)
        st.html(blocks.progress(t("Escrevendo..."), blocks.THINKS))
    else:
        rules, _ = official_rules()
        st.html(
            blocks.judge_answer(
                answer,
                exchange.cards,
                rules,
                popover_ids(f"mesa{index}"),
                author=t(JUDGE_NAME),
                language=exchange.lang,
            )
        )
    if exchange.warnings and exchange.status != FAILED:
        st.caption(
            t("O juiz teve dificuldade para achar cartas ou regras; confira a resposta.")
        )
    # O detalhe do erro pode trazer pedaços da chave: só o dono vê.
    if is_host:
        for warning in exchange.warnings:
            st.caption(t("Detalhe, só para você: {detail}", detail=_plain(warning)))
