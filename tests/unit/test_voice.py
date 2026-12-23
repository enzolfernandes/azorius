"""Voz na tela: ditar no campo de mensagem e ouvir a resposta."""

from __future__ import annotations

import html
import re

import pytest
from streamlit.testing.v1 import AppTest

from services import dictation
from services.card_preview import popover_ids
from tests.conftest import wait_for_errand
from ui import blocks, voice
from ui.speech import button, spoken


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("## Por quê\n- Pague {2}{W/U} e {T}.", "Por quê\nPague 2, branco ou azul, e virar."),
        ("1. **Declare** o bloqueio. Depois `passe`! 🔥", "1, Declare o bloqueio.\nDepois passe!"),
        ("Vale pela regra 601.2a, e só.", "Vale pela regra 601.2a, e só."),
        ("[[Fire // Ice]] custa {R}", "Fire, Ice custa vermelho"),
        ("---\n🔥", ""),
    ],
)
def test_spoken_text_has_no_markup(text, expected):
    assert spoken(text) == expected


def test_button_reads_the_verdict_and_keeps_the_explanation_apart():
    answer = "Planinauta, não. Segue bloqueado. Ele diz \"oi\" <b>já</b>."
    shown = blocks.judge_answer(answer, [], {}, popover_ids("t"))
    say, more = re.search(r'data-say="([^"]*)" data-more="([^"]*)"', shown).groups()
    assert html.unescape(say) == "Não.\nSegue bloqueado."
    assert html.unescape(more) == 'Ele diz "oi" <b>já</b>.'
    assert shown.index("az-speak") < shown.index("<details")
    assert button("🔥") == ""


def _box():
    import streamlit as st

    from ui import voice

    sent = st.session_state.setdefault("sent", [])
    voice.chat_box("Fale", key="box", card_names=["Sol Ring"], max_chars=40, on_text=sent.append)
    st.text(f"enviado: {sent}")


class Recording:
    """O que o Streamlit entrega quando a pessoa grava no campo de mensagem."""

    def __init__(self, text):
        self.text, self.audio = text, self

    def getvalue(self):
        return b"wav"


@pytest.fixture
def dictate(monkeypatch):
    """Simula a gravação: o AppTest só sabe digitar no campo."""

    def run(text, transcribe):
        import streamlit as st

        monkeypatch.setattr(dictation, "transcribe", transcribe)
        real, sends = st.chat_input, [Recording(text)]

        def chat_input(*args, **kwargs):
            value = real(*args, **kwargs)
            if sends:
                voice._receive(sends.pop(), "dictation_box", None, ["Sol Ring"])
                st.rerun()
            return value

        monkeypatch.setattr(st, "chat_input", chat_input)
        app = AppTest.from_function(_box, default_timeout=30).run()
        wait_for_errand(app, "dictation_box")
        assert not app.exception
        return app

    return run


def test_dictated_text_returns_to_the_field_instead_of_being_sent(dictate):
    heard = []

    def transcribe(recording, cards):
        heard.append((recording, list(cards)))
        return "posso bloquear com a Wall of Omens agora mesmo?"

    app = dictate("Oi,", transcribe)
    assert heard == [(b"wav", ["Sol Ring"])]
    assert app.chat_input[0].proto.value == "Oi, posso bloquear com a Wall of Omens agora mesmo?"[:40]
    assert app.text[0].value == "enviado: []"
    app.chat_input[0].set_value("Posso bloquear?").run()
    assert app.text[0].value == "enviado: ['Posso bloquear?']"


def test_failed_dictation_warns_and_keeps_what_was_typed(dictate):
    def transcribe(recording, cards):
        raise dictation.DictationError("Não ouvi nenhuma fala na gravação.")

    app = dictate("Oi,", transcribe)
    assert app.toast[0].value == "Não ouvi nenhuma fala na gravação."
    assert app.chat_input[0].proto.value == "Oi,"
