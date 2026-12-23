"""As telas: convidado na sala, dono na sala e acesso externo nos Ajustes."""

from __future__ import annotations

import re
import time
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from services.config import save_appearance, save_ui_settings
from services.public_link import LinkState
from services.table_room import DONE, DailyLimit, Reply, Room
from ui import skins, visitors

APP = str(Path(__file__).resolve().parents[2] / "ui" / "app_page.py")


def answer(author, question, history, show):
    if "quebra" in question:
        raise RuntimeError("Incorrect API key provided: sk-abc")
    return Reply("Planinauta, <img src=x> ![x](https://mau/pixel) sim.")


@pytest.fixture
def room(monkeypatch, tmp_path):
    room = Room(
        answer, host_name="Enzo", question_limit=5, hours=1, daily=DailyLimit(tmp_path / "u.json")
    )
    monkeypatch.setattr(visitors, "ROOM", room)
    return room


@pytest.fixture
def be(monkeypatch, room):
    """Assume um papel; o convidado entra na sala com o código, como pelo portão."""

    def as_guest(name):
        if not room.knows(name):
            room.enter(room.code, name, token=name, address="1.1.1.1")
        monkeypatch.setattr(visitors, "current_role", lambda: visitors.GUEST)
        monkeypatch.setattr(visitors, "guest_token", lambda: name)

    return as_guest


@pytest.fixture
def owner_key(isolated_data_dir, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "chave-do-dono")
    monkeypatch.setattr("services.vector_db.initialize_db", lambda **kwargs: None)


def page():
    app = AppTest.from_file(APP, default_timeout=60).run()
    assert not app.exception
    return app


def click(app, label):
    next(b for b in app.button if b.label == label).click().run()
    assert not app.exception
    return app


def content(app):
    return " ".join(str(e.value) for e in [*app.markdown, *app.html, *app.caption, *app.error])


def test_two_guests_share_one_chat(room, be):
    be("Ana")
    page().chat_input[0].set_value("Posso <b>bloquear</b>?").run()
    deadline = time.time() + 5
    while room.exchanges()[0].status != DONE:
        assert time.time() < deadline
        time.sleep(0.01)
    be("Beto")
    app = page()
    seen = content(app)
    assert "Ana" in seen and "&lt;b&gt;bloquear" in seen
    scroll = next(v for e in app.html if "scrollIntoView" in (v := str(e.value)))
    # O Streamlit descarta, sem aviso, script com algo parecido com outra tag dentro.
    assert not re.search(r"<[\w/!]", scroll.removeprefix("<script>").removesuffix("</script>"))
    assert "&lt;img" in seen and 'src="https://mau' not in seen and "<img src=x" not in seen


def test_guest_sees_nothing_but_the_room(be, owner_key):
    save_ui_settings("openai")
    save_appearance("fundo", {"fundo": "claro"})
    be("Ana")
    app = page()
    assert skins.css("fundo", "claro") in content(app)
    assert 'class="az-menu"' not in content(app)  # o histórico é só do dono
    assert "az-speak" in content(app) and app.chat_input[0].proto.accept_audio
    # Forjar o estado da tela não leva o convidado a outra parte do app.
    app.session_state["app_mode"] = "Configurações"
    app.run()
    assert app.chat_input and not app.exception
    assert not (app.radio or app.segmented_control or app.text_input or app.button)
    assert "openai" not in content(app) and "api_key" not in app.session_state

    save_appearance("decreto", {"decreto": "escuro"})
    app.run()
    assert skins.css("decreto", "escuro") in content(app)


def test_nobody_sees_nothing(room, monkeypatch):
    room.join_as_host("t")
    room.ask("t", "segredo da mesa")
    monkeypatch.setattr(visitors, "current_role", lambda: None)
    app = page()
    assert not (app.chat_input or app.button or app.text_input)
    assert "acesso terminou" in app.info[0].value and "segredo" not in content(app)


def test_only_the_host_sees_error_details(room, be, owner_key, monkeypatch):
    be("Ana")
    ana = page()
    ana.chat_input[0].set_value("quebra").run()
    time.sleep(0.2)
    guest_view = content(ana.run())
    assert "não conseguiu responder" in guest_view and "API key" not in guest_view
    monkeypatch.setattr(visitors, "current_role", lambda: visitors.OWNER)
    host = page()
    host.segmented_control(key="app_mode").set_value("Juiz de mesa").run()
    assert host.chat_input and "API key" in content(host)


def test_closed_room(room, be):
    be("Ana")
    app = page()
    room.close()
    app.run()
    assert "fechou" in app.info[0].value and not app.chat_input


class FakeLink:
    def __init__(self):
        self.state = LinkState()

    def start(self, port):
        self.state = LinkState(on=True, url="https://pc.exemplo.ts.net:8443")

    def stop(self):
        self.state = LinkState()


def test_owner_sets_password_link_and_room(owner_key, monkeypatch):
    link = FakeLink()
    monkeypatch.setattr(visitors, "LINK", link)
    monkeypatch.setattr(visitors, "is_on_this_computer", lambda: True)
    app = page()
    app.segmented_control(key="app_mode").set_value("Configurações").run()
    # Sem senha não há como ligar o link.
    assert not app.toggle
    fields = {f.label: f for f in app.text_input}
    fields["Login"].set_value("Enzo")
    fields["Senha nova"].set_value("jace-chandra-42")
    fields["Repita a senha"].set_value("jace-chandra-42")
    click(app, "Criar login")
    assert visitors.LOGIN.is_configured and not link.state.on

    app.toggle[0].set_value(True).run()
    assert visitors.LOGIN.wants_link
    assert app.code[0].value == "https://pc.exemplo.ts.net:8443"

    app.segmented_control(key="app_mode").set_value("Juiz de mesa").run()
    assert next(f for f in app.text_input if f.label == "Seu nome").value == "Enzo"
    click(app, "Abrir sala")
    assert app.metric[0].value == visitors.ROOM.code and app.chat_input
    assert app.code[0].value == "https://pc.exemplo.ts.net:8443"
    click(app, "Encerrar sala")
    assert not visitors.ROOM.is_open and link.state.on

    app.segmented_control(key="app_mode").set_value("Configurações").run()
    app.toggle[0].set_value(False).run()
    assert not visitors.LOGIN.wants_link and not link.state.on


def test_table_conversation_stays_in_the_history(owner_key, monkeypatch):
    monkeypatch.setattr("ui.table_panel.make_answer", lambda provider, collection: answer)
    app = page()
    app.segmented_control(key="app_mode").set_value("Juiz de mesa").run()
    app.text_input(key="table_name").set_value("Enzo")
    click(app, "Abrir sala")
    room = visitors.ROOM
    room.enter(room.code, "Ana", token="ana", address="1.1.1.1")
    app.chat_input[0].set_value("Posso bloquear?").run()
    # Já aparece nos Ajustes, com a sala ainda aberta.
    app.segmented_control(key="app_mode").set_value("Configurações").run()
    assert any(b.label == "Posso bloquear?" for b in app.button)
    room.ask("ana", "isso quebra?")
    deadline = time.time() + 5
    while room.is_answering:
        assert time.time() < deadline
        time.sleep(0.01)
    room._record_lock.acquire()  # a última gravação já terminou
    room._record_lock.release()
    room.close()

    app.run()
    click(app, "Posso bloquear?")
    assert app.session_state["app_mode"] == "Juiz de mesa"
    seen = content(app)
    assert "Ana" in seen and "isso quebra?" in seen and "não conseguiu responder" in seen
    assert "&lt;img" in seen
    # O detalhe do erro, que pode trazer pedaços da chave, não vai para o arquivo.
    assert "sk-abc" not in seen and not app.chat_input
    click(app, "Voltar à mesa")
    assert any(b.label == "Abrir sala" for b in app.button)


def test_password_and_link_change_only_on_the_computer(owner_key, monkeypatch):
    visitors.LOGIN.set_password("Enzo", "jace-chandra-42")
    monkeypatch.setattr(visitors, "is_on_this_computer", lambda: False)
    app = page()
    app.segmented_control(key="app_mode").set_value("Configurações").run()
    assert not app.exception and not app.toggle
    assert not any("enha" in f.label for f in app.text_input)
    assert "/sair" in content(app)
