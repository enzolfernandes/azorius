"""Única página que o link público alcança. Aberta por `ui/table_server.py`.

Fica numa pasta só dela: o Streamlit publica sozinho qualquer pasta `pages/` vizinha.
"""

import streamlit as st

from ui import table_room

st.set_page_config(page_title="Juiz de mesa", page_icon="⚖️", layout="centered")
table_room.render()
