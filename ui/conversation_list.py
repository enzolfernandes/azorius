"""Gaveta de conversas salvas, aberta pelo botão no canto do menu.

Abre e fecha só no navegador: olhar o histórico não interrompe uma resposta em andamento.
"""

from __future__ import annotations

from collections.abc import Callable
from itertools import groupby

import streamlit as st

from services import generation
from services.conversations import (
    MODE_DECKBUILDER,
    MODE_JUDGE,
    MODE_TABLE,
    Conversation,
    age_label,
    delete_conversation,
    list_conversations,
    mentions,
    rename_conversation,
    shown_title,
    unanswered,
)
from services.i18n import mark, t
from services.table_history import conversation_of
from ui import visitors

RENAME, DELETE = mark("Renomear"), mark("Apagar")
SEARCH_FROM = 8
MAX_SHOWN = 50
MAX_TITLE_CHARS = 80
RUNNING_LABEL = mark("Gerando agora")
REFRESH_SECONDS = 3
# De que aba é a conversa, quando a lista mistura abas.
MODE_ICONS = {
    MODE_JUDGE: ":material/gavel:",
    MODE_DECKBUILDER: ":material/playing_cards:",
    MODE_TABLE: ":material/groups:",
}


def menu_button() -> str:
    label = t("Conversas")
    return (
        f'<button type="button" class="az-menu" aria-label="{label}" title="{label}"></button>'
        '<div class="az-veil"></div>'
    )


# Um só ouvinte para a página toda, porque o Streamlit redesenha os botões.
# Escolher ou começar uma conversa fecha a gaveta; renomear e apagar, não.
SCRIPT = """<script>(()=>{
if(window.azDrawer)return;window.azDrawer=true;
const root=document.documentElement;
document.addEventListener('click',e=>{
  const hit=s=>e.target.closest&&e.target.closest(s);
  if(hit('.az-menu'))root.classList.toggle('az-open');
  else if(hit('.az-veil')||hit('.st-key-az-gaveta [class*=_abrir_] button')||hit('.st-key-az-gaveta .st-key-az-nova button'))root.classList.remove('az-open')},true);
document.addEventListener('keydown',e=>{if(e.key==='Escape')root.classList.remove('az-open')});
})()</script>"""


def _is_running(conversation_id: str) -> bool:
    if generation.running(conversation_id):
        return True
    room = visitors.ROOM
    return conversation_of(room) == conversation_id and room.is_answering


def _any_running() -> bool:
    room = visitors.ROOM
    return generation.any_running() or (conversation_of(room) is not None and room.is_answering)


def render(
    mode: str | None,
    current: str | None,
    open_one: Callable[[Conversation], None],
    close_current: Callable[[], None],
    *,
    can_start: bool = True,
) -> None:
    """Conversas de uma aba e o que as outras estão gerando; sem `mode`, as de todas."""
    # Só se atualiza sozinha enquanto houver o que acompanhar.
    refresh = REFRESH_SECONDS if _any_running() else None
    drawer = st.fragment(_render_drawer, run_every=refresh)
    drawer(mode, current, open_one, close_current, can_start, refresh)


def _render_drawer(
    mode: str | None,
    current: str | None,
    open_one: Callable[[Conversation], None],
    close_current: Callable[[], None],
    can_start: bool,
    refresh: int | None,
) -> None:
    if refresh and not _any_running():
        st.rerun()
    st.html(SCRIPT, unsafe_allow_javascript=True)
    with st.container(key="az-gaveta"):
        if can_start and st.button(
            t("Nova conversa"), icon=":material/edit_square:", key="az-nova", width="stretch"
        ):
            close_current()
            st.rerun()
        items = list_conversations()
        busy = {c.id for c in items if _is_running(c.id)}
        items = [c for c in items if mode in (None, c.mode) or c.id in busy]
        if len(items) > SEARCH_FROM:
            query = st.text_input(
                t("Buscar"),
                key=f"{mode or 'todas'}_busca",
                type="search",
                placeholder=t("Buscar conversas"),
                icon=":material/search:",
                label_visibility="collapsed",
                live=True,
            )
            items = [c for c in items if mentions(c, query)]
            if not items:
                st.caption(t("Nenhuma conversa encontrada."))
        elif not items:
            st.caption(t("Suas conversas aparecem aqui."))
        items.sort(key=lambda c: c.id not in busy)
        groups = groupby(
            items[:MAX_SHOWN],
            key=lambda c: t(RUNNING_LABEL) if c.id in busy else age_label(c.updated_at),
        )
        for label, group in groups:
            st.caption(label)
            for conv in group:
                icon = None if conv.mode == mode else MODE_ICONS.get(conv.mode)
                if conv.id in busy:
                    icon = "spinner"
                elif unanswered(conv.messages):
                    icon = ":material/error:"
                _render_row(conv, conv.id == current, open_one, close_current, icon)
        if len(items) > MAX_SHOWN:
            st.caption(t("Mais {count} na busca.", count=len(items) - MAX_SHOWN))


def _render_row(
    conv: Conversation,
    is_current: bool,
    open_one: Callable[[Conversation], None],
    close_current: Callable[[], None],
    icon: str | None,
) -> None:
    state = st.session_state
    action, target = state.get("_conversation_action") or (None, None)
    if target == conv.id and action == RENAME:
        _render_rename(conv)
        return
    if target == conv.id and action == DELETE:
        _render_delete(conv, is_current, close_current)
        return
    row = f"az-{'atual' if is_current else 'conversa'}-{conv.id}"
    with st.container(key=row, horizontal=True, vertical_alignment="center", gap=None):
        if st.button(
            shown_title(conv),
            key=f"az_abrir_{conv.id}",
            type="tertiary",
            width="stretch",
            icon=icon,
        ):
            open_one(conv)
            st.rerun()
        chosen = st.menu_button(
            t("Opções"),
            [RENAME, DELETE],
            format_func=t,
            key=f"az_opcoes_{conv.id}",
            type="tertiary",
            icon=":material/more_horiz:",
        )
    if chosen:
        state._conversation_action = (chosen, conv.id)
        st.rerun(scope="fragment")


def _finish_action() -> None:
    st.session_state.pop("_conversation_action", None)


def _render_rename(conv: Conversation) -> None:
    with st.form(f"az_renomear_{conv.id}", border=False):
        title = st.text_input(
            t("Nome da conversa"),
            shown_title(conv),
            max_chars=MAX_TITLE_CHARS,
            label_visibility="collapsed",
        )
        with st.container(horizontal=True):
            saved = st.form_submit_button(t("Salvar"), type="primary")
            cancelled = st.form_submit_button(t("Cancelar"))
    if saved and title.strip():
        rename_conversation(conv.id, title)
    if saved or cancelled:
        _finish_action()
        st.rerun(scope="fragment")


def _render_delete(
    conv: Conversation, is_current: bool, close_current: Callable[[], None]
) -> None:
    with st.container(key="az-apagar"):
        st.text(t("Apagar “{title}”? Não dá para desfazer.", title=shown_title(conv)))
        with st.container(horizontal=True):
            confirmed = st.button(t("Apagar"), key="az_apagar_sim", type="primary")
            cancelled = st.button(t("Cancelar"), key="az_apagar_nao")
    if confirmed:
        delete_conversation(conv.id)
    if confirmed or cancelled:
        _finish_action()
    if confirmed and is_current:
        close_current()
        st.rerun()
    if confirmed or cancelled:
        st.rerun(scope="fragment")
