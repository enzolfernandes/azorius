"""Ajustes do acesso de fora: login do dono, link público e aparelhos conectados."""

from __future__ import annotations

import streamlit as st

from services.owner_login import MIN_PASSWORD_CHARS, LoginError
from ui import visitors
from ui.gate import EXIT_PATH


def render() -> None:
    st.header("Acesso de fora")
    if not visitors.is_on_this_computer():
        st.caption("O link e a senha só mudam no computador onde o Azorius roda.")
        st.html(f'<a href="{EXIT_PATH}" target="_self">Sair deste aparelho</a>')
        return
    if not visitors.LOGIN.is_configured:
        st.caption(
            "Crie um login para usar o app inteiro pelo celular ou de outra rede. "
            "Convidados entram pelo mesmo link, só no juiz de mesa e com o código da sala."
        )
        _render_password_form("Criar login")
        return
    _render_link()
    if st.button("Desconectar todos os aparelhos"):
        visitors.LOGIN.sign_out_everywhere()
        st.success("Pronto. Quem usava a senha terá de entrar de novo.")
    with st.expander("Trocar login ou senha"):
        st.caption("A troca desconecta todos os aparelhos.")
        _render_password_form("Trocar")


def _render_password_form(action: str) -> None:
    with st.form("owner_login", clear_on_submit=False):
        user = st.text_input("Login", value=visitors.LOGIN.user, autocomplete="username")
        password = st.text_input(
            "Senha nova",
            type="password",
            autocomplete="new-password",
            placeholder=f"Pelo menos {MIN_PASSWORD_CHARS} caracteres",
        )
        again = st.text_input("Repita a senha", type="password", autocomplete="new-password")
        submitted = st.form_submit_button(action, type="primary")
    if not submitted:
        return
    if password != again:
        st.error("As senhas estão diferentes.")
        return
    try:
        visitors.LOGIN.set_password(user, password)
    except LoginError as exc:
        st.error(str(exc))
        return
    st.rerun()


def _toggle_link() -> None:
    on = st.session_state.public_link_on
    visitors.LOGIN.keep_link(on)
    if on:
        visitors.open_link()
    else:
        visitors.LINK.stop()


def _render_link() -> None:
    st.session_state.public_link_on = visitors.LOGIN.wants_link
    st.toggle("Link público ligado", key="public_link_on", on_change=_toggle_link)
    st.caption(
        "Funciona enquanto este computador estiver ligado com o Azorius aberto, "
        "e volta sozinho quando você abrir o app de novo."
    )
    if visitors.LOGIN.wants_link:
        render_link_status()


@st.fragment(run_every=2)
def render_link_status() -> None:
    """Endereço do link, ou o que falta para ele abrir."""
    state = visitors.LINK.state
    if state.url:
        st.code(state.url, language=None)
    elif state.approve_url:
        st.warning("O Tailscale pede uma liberação antes de criar o link público.")
        st.link_button("Liberar no Tailscale", state.approve_url)
    elif state.problem:
        st.warning(state.problem)
    else:
        st.caption("Criando o link público...")
