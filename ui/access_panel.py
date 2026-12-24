"""Ajustes do acesso externo: login do dono, link público e aparelhos conectados."""

from __future__ import annotations

import streamlit as st

from services.i18n import t
from services.owner_login import MIN_PASSWORD_CHARS, LoginError
from ui import visitors
from ui.gate import EXIT_PATH


def render() -> None:
    st.header(t("Acesso externo"))
    if not visitors.is_on_this_computer():
        st.caption(t("O link e a senha só mudam no computador onde o Azorius roda."))
        st.html(f'<a href="{EXIT_PATH}" target="_self">{t("Sair deste aparelho")}</a>')
        return
    if not visitors.LOGIN.is_configured:
        st.caption(
            t(
                "Crie um login para usar o app inteiro pelo celular ou de outra rede. "
                "Convidados entram pelo mesmo link, só no juiz de mesa e com o código da sala."
            )
        )
        _render_password_form(t("Criar login"))
        return
    _render_link()
    if st.button(t("Desconectar todos os aparelhos"), key="sign_out_everywhere"):
        visitors.LOGIN.sign_out_everywhere()
        st.success(t("Pronto. Quem usava a senha terá de entrar de novo."))
    with st.expander(t("Trocar login ou senha")):
        st.caption(t("A troca desconecta todos os aparelhos."))
        _render_password_form(t("Trocar"))


def _render_password_form(action: str) -> None:
    with st.form("owner_login", clear_on_submit=False):
        user = st.text_input(t("Login"), value=visitors.LOGIN.user, autocomplete="username")
        password = st.text_input(
            t("Senha nova"),
            type="password",
            autocomplete="new-password",
            placeholder=t("Pelo menos {count} caracteres", count=MIN_PASSWORD_CHARS),
        )
        again = st.text_input(
            t("Repita a senha"), type="password", autocomplete="new-password"
        )
        submitted = st.form_submit_button(action, type="primary")
    if not submitted:
        return
    if password != again:
        st.error(t("As senhas estão diferentes."))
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
    st.toggle(t("Link público ligado"), key="public_link_on", on_change=_toggle_link)
    st.caption(
        t(
            "Funciona enquanto este computador estiver ligado com o Azorius aberto, "
            "e volta sozinho quando você abrir o app de novo."
        )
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
        st.warning(t("O Tailscale pede uma liberação antes de criar o link público."))
        st.link_button(t("Liberar no Tailscale"), state.approve_url)
    elif state.problem:
        st.warning(state.problem)
    else:
        st.caption(t("Criando o link público..."))
