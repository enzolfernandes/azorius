"""Regras oficiais para consulta na tela, lidas uma vez por versão do arquivo."""

from __future__ import annotations

import streamlit as st

from services import config
from services.rules_setup import effective_date
from services.vector_db import rule_texts


@st.cache_resource(show_spinner=False)
def _load(path: str, modified: float) -> tuple[dict[str, str], str]:
    del modified  # só faz o cache acompanhar o arquivo
    with open(path, encoding="utf-8") as file:
        text = file.read()
    return rule_texts(text), effective_date(text) or ""


def official_rules() -> tuple[dict[str, str], str]:
    """(texto por número de regra, data de vigência); vazio se não houver arquivo."""
    try:
        return _load(str(config.RULES_FILE), config.RULES_FILE.stat().st_mtime)
    except OSError:
        return {}, ""
