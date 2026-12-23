"""As telas: convidado na sala, dono na sala e painel no app principal."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from services.config import save_appearance, save_ui_settings
from services.table_host import CLOSED, OPEN, TableState
from services.table_room import DONE, DailyLimit, Reply, Room
from ui import skins, table_panel, table_room

ROOT = Path(__file__).resolve().parents[2]


def answer(author, question, history, show):
    if "quebra" in question:
        raise RuntimeError("Incorrect API key provided: sk-abc")
    return Reply("Planinauta, <img src=x> ![x](https://mau/pixel) sim.")


@pytest.fixture
def room(monkeypatch, tmp_path):
    room = Room(
        answer, host_name="Enzo", question_limit=5, hours=1, daily=DailyLimit(tmp_path / "u.json")
    )
    monkeypatch.setattr(table_room, "ROOM", room)
    monkeypatch.setattr(table_room, "visitor_is_host", lambda: False)
    return room


def page():
    app = AppTest.from_file(str(ROOT / "ui" / "table_public" / "page.py"), default_timeout=30).run()
    assert not app.exception
    return app


def join(app, code, name):
    app.text_input[0].set_value(code)
    app.text_input[1].set_value(name)
    app.button[0].click().run()
    assert not app.exception
    return app


def content(app):
    return " ".join(str(e.value) for e in [*app.markdown, *app.html, *app.caption, *app.error])


def test_two_guests_share_one_chat(room):
    ana, beto = join(page(), room.code.lower(), "Ana"), join(page(), room.code, "Beto")
    ana.chat_input[0].set_value("Posso <b>bloquear</b>?").run()
    deadline = time.time() + 5
    while room.exchanges()[0].status != DONE:
        assert time.time() < deadline
        time.sleep(0.01)
    seen = content(beto.run())
    assert "Ana" in seen and "&lt;b&gt;bloquear" in seen
    assert "&lt;img" in seen and 'src="https://mau' not in seen and "<img src=x" not in seen


def test_room_wears_the_look_chosen_in_the_app(room, isolated_data_dir):
    save_ui_settings("openai")
    save_appearance("fundo", {"fundo": "claro"})
    app = page()
    assert skins.css("fundo", "claro") in content(app)
    # O convidado não tem onde trocar o visual nem ver o provedor.
    assert not app.radio and not app.segmented_control and "openai" not in content(app)

    join(app, room.code, "Ana")
    save_appearance("decreto", {"decreto": "escuro"})
    app.run()
    assert skins.css("decreto", "escuro") in content(app)


def test_wrong_code_shows_nothing(room):
    room.join_as_host("t")
    room.ask("t", "segredo da mesa")
    app = join(page(), "AAAA" if room.code != "AAAA" else "BBBB", "Ana")
    assert app.error and not app.chat_input
    assert "segredo" not in content(app)


def test_only_the_host_sees_error_details(room, monkeypatch):
    ana = join(page(), room.code, "Ana")
    ana.chat_input[0].set_value("quebra").run()
    time.sleep(0.2)
    guest_view = content(ana.run())
    assert "não conseguiu responder" in guest_view and "API key" not in guest_view
    monkeypatch.setattr(table_room, "visitor_is_host", lambda: True)
    host = page()
    assert host.chat_input and "API key" in content(host)


def test_closed_room(room):
    app = join(page(), room.code, "Ana")
    room.close()
    app.run()
    assert "fechou" in app.info[0].value and not app.chat_input


def test_room_page_never_touches_private_data():
    """A página pública não pode importar conversas nem telas do app principal."""
    import subprocess
    import sys

    code = (
        "import sys, tests.fake_table_server; "
        "print([m for m in sys.modules if m in "
        "('app', 'services.conversations', 'services.deck_engine')])"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == "[]"


class FakeHost:
    def __init__(self):
        self.state = TableState()
        self.started = None

    def start(self, settings, **options):
        self.started = (settings, options)
        self.state = TableState(
            OPEN, code="KQZM", expires_at=time.time() + 60, local_url="http://127.0.0.1:8502",
            public_url="https://pc.exemplo.ts.net:8443",
        )

    def stop(self):
        self.state = TableState(CLOSED)


def test_host_opens_and_closes_from_the_app(isolated_data_dir, monkeypatch):
    host = FakeHost()
    monkeypatch.setattr(table_panel, "HOST", host)
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setattr("services.vector_db.initialize_db", lambda **kwargs: None)

    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    app.segmented_control(key="app_mode").set_value("Juiz de mesa").run()
    assert not app.exception
    app.text_input[0].set_value("Enzo")
    next(b for b in app.button if b.label.startswith("Abrir sala")).click().run()
    assert not app.exception
    assert host.started[0].api_key == "x" and host.started[1]["host_name"] == "Enzo"
    assert app.metric[0].value == "KQZM"
    assert app.code[0].value == "https://pc.exemplo.ts.net:8443"
    next(b for b in app.button if b.label == "Encerrar sala").click().run()
    assert host.state.status == CLOSED
