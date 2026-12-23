"""Porta de entrada do Azorius: `streamlit run app.py`.

Serve as telas (`ui/app_page.py`) atrás do portão (`ui/gate.py`): no próprio PC o
app abre direto; pelo link público, só com senha ou com o código da sala.
"""

from __future__ import annotations

import threading
import webbrowser
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import streamlit as st
from starlette.middleware import Middleware

from services import dictation
from ui import visitors
from ui.gate import Gate

WARM_UP_AFTER_SECONDS = 15


@asynccontextmanager
async def _lifespan(_app: st.App) -> AsyncIterator[None]:
    if visitors.LOGIN.wants_link:
        visitors.open_link()
    if not st.get_option("server.headless"):
        address = f"http://127.0.0.1:{st.get_option('server.port')}"
        threading.Thread(target=webbrowser.open, args=(address,), daemon=True).start()
    # Espera a tela abrir: carregar o ditado ocupa o processador por alguns segundos.
    warm_up = threading.Timer(WARM_UP_AFTER_SECONDS, dictation.warm_up)
    warm_up.daemon = True
    warm_up.start()
    try:
        yield
    finally:
        warm_up.cancel()
        visitors.LINK.stop()


app = st.App("ui/app_page.py", lifespan=_lifespan, middleware=[Middleware(Gate)])
