"""Pequenas esperas que não podem se perder se a pessoa trocar de aba.

O resultado fica guardado na sessão e é entregue quando ela volta à tela. As respostas
da IA não passam por aqui: vão para a conversa salva, por `services.generation`.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

import streamlit as st

from services import i18n
from ui import blocks

logger = logging.getLogger(__name__)


class Errand:
    def __init__(self, doing: str, work: Callable[[], Any]):
        self.doing = doing
        self.result: Any = None
        self.error: Exception | None = None
        # `work` não pode tocar na sessão: roda fora da tela, no idioma de quem pediu.
        self._thread = threading.Thread(
            target=self._run, args=(work, i18n.current()), daemon=True
        )
        self._thread.start()

    @property
    def is_running(self) -> bool:
        return self._thread.is_alive()

    def _run(self, work: Callable[[], Any], language: str) -> None:
        i18n.use(language)
        try:
            self.result = work()
        except Exception as exc:
            logger.info("Tarefa em segundo plano falhou", exc_info=True)
            self.error = exc


def _key(name: str) -> str:
    return f"_errand_{name}"


def begin(name: str, doing: str, work: Callable[[], Any]) -> None:
    """Um segundo pedido igual é ignorado enquanto o primeiro não termina."""
    if not is_running(name):
        st.session_state[_key(name)] = Errand(doing, work)


def is_running(name: str) -> bool:
    errand = st.session_state.get(_key(name))
    return errand is not None and errand.is_running


def take(name: str) -> Errand | None:
    """O que terminou, uma vez só."""
    if _key(name) not in st.session_state or is_running(name):
        return None
    return st.session_state.pop(_key(name))


@st.fragment(run_every=0.5)
def render_wait(name: str) -> None:
    errand = st.session_state.get(_key(name))
    if errand is None or not errand.is_running:
        st.rerun()
    st.html(blocks.progress(errand.doing))
