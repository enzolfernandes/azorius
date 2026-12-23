"""Gaveta de conversas salvas, aberta pelo botão no canto do menu.

Abre e fecha só no navegador: olhar o histórico não interrompe uma resposta em andamento.
"""

from __future__ import annotations

from collections.abc import Callable
from itertools import groupby

import streamlit as st

from services import generation
from services.conversations import (
    Conversation,
    age_label,
    delete_conversation,
    list_conversations,
    mentions,
    rename_conversation,
    unanswered,
)

RENAME, DELETE = "Renomear", "Apagar"
SEARCH_FROM = 8
MAX_SHOWN = 50
MAX_TITLE_CHARS = 80
RUNNING_LABEL = "Gerando agora"
REFRESH_SECONDS = 3

MENU_BUTTON = (
    '<button type="button" class="az-menu" aria-label="Conversas" title="Conversas"></button>'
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


def render(
    mode: str, current: str | None, open_one: Callable[[str], None], start_new: Callable[[], None]
) -> None:
    """Conversas de uma tela. `open_one` e `start_new` trocam a conversa aberta."""
    # Só se atualiza sozinha enquanto houver o que acompanhar.
    refresh = REFRESH_SECONDS if generation.any_running() else None
    st.fragment(_render_drawer, run_every=refresh)(mode, current, open_one, start_new, refresh)


def _render_drawer(
    mode: str,
    current: str | None,
    open_one: Callable[[str], None],
    start_new: Callable[[], None],
    refresh: int | None,
) -> None:
    if refresh and not generation.any_running():
        st.rerun()
    st.html(SCRIPT, unsafe_allow_javascript=True)
    with st.container(key="az-gaveta"):
        if st.button("Nova conversa", icon=":material/edit_square:", key="az-nova", width="stretch"):
            start_new()
            st.rerun()
        items = list_conversations(mode)
        if len(items) > SEARCH_FROM:
            query = st.text_input(
                "Buscar",
                key=f"{mode}_busca",
                type="search",
                placeholder="Buscar conversas",
                icon=":material/search:",
                label_visibility="collapsed",
                live=True,
            )
            items = [c for c in items if mentions(c, query)]
            if not items:
                st.caption("Nenhuma conversa encontrada.")
        elif not items:
            st.caption("Suas conversas aparecem aqui.")
        busy = {c.id for c in items if generation.running(c.id)}
        items.sort(key=lambda c: c.id not in busy)
        groups = groupby(
            items[:MAX_SHOWN],
            key=lambda c: RUNNING_LABEL if c.id in busy else age_label(c.updated_at),
        )
        for label, group in groups:
            st.caption(label)
            for conv in group:
                icon = None
                if conv.id in busy:
                    icon = "spinner"
                elif unanswered(conv.messages):
                    icon = ":material/error:"
                _render_row(conv, conv.id == current, open_one, start_new, icon)
        if len(items) > MAX_SHOWN:
            st.caption(f"Mais {len(items) - MAX_SHOWN} na busca.")


def _render_row(
    conv: Conversation,
    is_current: bool,
    open_one: Callable[[str], None],
    start_new: Callable[[], None],
    icon: str | None,
) -> None:
    state = st.session_state
    action, target = state.get("_conversation_action") or (None, None)
    if target == conv.id and action == RENAME:
        _render_rename(conv)
        return
    if target == conv.id and action == DELETE:
        _render_delete(conv, is_current, start_new)
        return
    row = f"az-{'atual' if is_current else 'conversa'}-{conv.id}"
    with st.container(key=row, horizontal=True, vertical_alignment="center", gap=None):
        if st.button(
            conv.title or "Conversa",
            key=f"az_abrir_{conv.id}",
            type="tertiary",
            width="stretch",
            icon=icon,
        ):
            open_one(conv.id)
            st.rerun()
        chosen = st.menu_button(
            "Opções",
            [RENAME, DELETE],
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
            "Nome da conversa", conv.title, max_chars=MAX_TITLE_CHARS, label_visibility="collapsed"
        )
        with st.container(horizontal=True):
            saved = st.form_submit_button("Salvar", type="primary")
            cancelled = st.form_submit_button("Cancelar")
    if saved and title.strip():
        rename_conversation(conv.id, title)
    if saved or cancelled:
        _finish_action()
        st.rerun(scope="fragment")


def _render_delete(conv: Conversation, is_current: bool, start_new: Callable[[], None]) -> None:
    with st.container(key="az-apagar"):
        st.text(f"Apagar “{conv.title}”? Não dá para desfazer.")
        with st.container(horizontal=True):
            confirmed = st.button("Apagar", key="az_apagar_sim", type="primary")
            cancelled = st.button("Cancelar", key="az_apagar_nao")
    if confirmed:
        delete_conversation(conv.id)
    if confirmed or cancelled:
        _finish_action()
    if confirmed and is_current:
        start_new()
        st.rerun()
    if confirmed or cancelled:
        st.rerun(scope="fragment")
