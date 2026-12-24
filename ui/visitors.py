"""Quem está usando o app: o dono, um convidado da sala ou ninguém ainda.

Guarda o que é comum a todas as abas: o login, o link público e a sala.
"""

from __future__ import annotations

from collections.abc import Mapping

import streamlit as st

from services import access, i18n
from services.config import DATA_DIR
from services.owner_login import OwnerLogin
from services.public_link import PublicLink
from services.table_room import Room

OWNER, GUEST = "owner", "guest"
OWNER_COOKIE, GUEST_COOKIE = "azorius_dono", "azorius_convidado"
LANGUAGE_COOKIE = "azorius_idioma"
# Atendido pelo portão (ui/gate.py): grava a escolha e volta para o app.
LANGUAGE_PATH = "/idioma"

LOGIN = OwnerLogin(DATA_DIR / "access.json")
LINK = PublicLink()
# Uma sala por vez. Fica aqui depois de fechar, para os convidados verem o aviso.
ROOM: Room | None = None


def role_of(ip: str | None, headers: Mapping[str, str], cookies: Mapping[str, str]) -> str | None:
    """Na dúvida, ninguém. O convidado só alcança a sala em que entrou."""
    if access.is_local_visit(ip, headers) or LOGIN.recognizes(cookies.get(OWNER_COOKIE, "")):
        return OWNER
    if ROOM is not None and ROOM.knows(cookies.get(GUEST_COOKIE, "")):
        return GUEST
    return None


def language_of(role: str | None, cookies: Mapping[str, str]) -> str:
    """O dono usa o idioma salvo nos Ajustes; os demais, o que escolheram na entrada."""
    if role == OWNER:
        return i18n.saved()
    return i18n.valid(cookies.get(LANGUAGE_COOKIE)) or i18n.saved()


def current_language() -> str:
    return language_of(current_role(), st.context.cookies)


def current_role() -> str | None:
    """Papel da aba atual, conferido de novo a cada execução da tela."""
    return role_of(st.context.ip_address, st.context.headers, st.context.cookies)


def is_on_this_computer() -> bool:
    return access.is_local_visit(st.context.ip_address, st.context.headers)


def guest_token() -> str:
    return st.context.cookies.get(GUEST_COOKIE, "")


def open_link() -> None:
    LINK.start(int(st.get_option("server.port")))
