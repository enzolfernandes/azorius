"""Idioma de quem está olhando a tela.

`services.i18n` não conhece o Streamlit: aqui ele aprende a perguntar à sessão. Os
trechos que se atualizam sozinhos (`st.fragment`) rodam em outra linha de execução,
por isso o idioma fica guardado na sessão, e não só fixado no começo da tela.
"""

from __future__ import annotations

import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx

from services import i18n
from ui import visitors

_KEY = "_language"


def _of_this_screen() -> str | None:
    if get_script_run_ctx(suppress_warning=True) is None:
        return None
    return st.session_state.get(_KEY)


i18n.set_resolver(_of_this_screen)


def begin() -> str:
    """No começo de cada execução da tela: confere de novo de quem é a visita."""
    language = visitors.current_language()
    st.session_state[_KEY] = language
    return language


def switch_link() -> tuple[str, str]:
    """Endereço e nome do outro idioma, para quem escolhe o seu sem passar pelos Ajustes."""
    other = next(code for code in i18n.LANGUAGES if code != i18n.current())
    return f"{visitors.LANGUAGE_PATH}?l={other}", i18n.LANGUAGES[other]
