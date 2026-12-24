"""Porta de entrada do Azorius: `azorius.pyw` no Windows ou `streamlit run app.py`.

Serve as telas (`ui/app_page.py`) atrás do portão (`ui/gate.py`): no próprio PC o
app abre direto; pelo link público, só com senha ou com o código da sala.
"""

from __future__ import annotations

import contextlib
import logging
import threading
import webbrowser
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import streamlit as st
from starlette.middleware import Middleware

from services import desktop, dictation, providers
from services.config import load_ui_defaults
from ui import visitors
from ui.gate import Gate

WARM_UP_AFTER_SECONDS = 5

# Com data e hora, para o registro de erros dizer quando foi.
logging.basicConfig(format="%(asctime)s %(name)s: %(message)s")


def _warm_up() -> None:
    """Carrega o que é lento enquanto a pessoa ainda escreve a primeira pergunta."""
    # Uma falha aqui aparece na tela quando a pergunta usar a biblioteca.
    with contextlib.suppress(Exception):
        providers.preload(load_ui_defaults()[0])
    dictation.warm_up()


@asynccontextmanager
async def _lifespan(_app: st.App) -> AsyncIterator[None]:
    desktop.stop_with_parent()
    if visitors.LOGIN.wants_link:
        visitors.open_link()
    if not st.get_option("server.headless"):
        address = f"http://127.0.0.1:{st.get_option('server.port')}"
        threading.Thread(target=webbrowser.open, args=(address,), daemon=True).start()
    # Espera a tela abrir, porque carregar bibliotecas disputa o processador com ela.
    warm_up = threading.Timer(WARM_UP_AFTER_SECONDS, _warm_up)
    warm_up.daemon = True
    warm_up.start()
    try:
        yield
    finally:
        warm_up.cancel()
        visitors.LINK.stop()


app = st.App("ui/app_page.py", lifespan=_lifespan, middleware=[Middleware(Gate)])
