"""O ícone da bandeja: abrir, avisar quando para e perguntar antes de fechar."""

from __future__ import annotations

import os
import threading

import pytest

os.environ.setdefault("PYSTRAY_BACKEND", "dummy")
from ui import tray  # noqa: E402


class FakeServer:
    address = "http://127.0.0.1:8501"

    def __init__(self, opens=True, busy=""):
        self.starts, self.opens, self.busy = 0, opens, busy
        self.is_running = False
        self.exited = threading.Event()

    @property
    def is_ready(self):
        return self.is_running and self.opens

    def start(self):
        self.starts += 1
        self.is_running = True
        self.exited.clear()

    def wait_ready(self):
        self.is_running = self.opens
        return self.opens

    def wait_exit(self):
        assert self.exited.wait(10)

    def crash(self):
        self.is_running = False
        self.exited.set()

    stop = crash

    def busy_with(self):
        return self.busy


class FakeIcon:
    def __init__(self):
        self.title, self.notes, self.stopped = "", [], False

    def notify(self, message, title):
        self.notes.append(title)

    def stop(self):
        self.stopped = True


@pytest.fixture
def pages(monkeypatch):
    opened = []
    monkeypatch.setattr(tray.webbrowser, "open", opened.append)
    return opened


def make(server):
    subject = tray.Tray(server, instance=None)
    subject._icon = FakeIcon()
    threads = []

    def run(work, *args):
        threads.append(threading.Thread(target=work, args=args, daemon=True))
        threads[-1].start()

    subject._in_background = run
    subject.settle = lambda: [thread.join(10) for thread in threads]
    return subject


def wait_for(condition):
    for _ in range(500):
        if condition():
            return
        threading.Event().wait(0.01)
    raise AssertionError("não aconteceu")


def test_opens_once_and_shows_again(pages):
    server = FakeServer()
    subject = make(server)
    assert subject.show()
    wait_for(lambda: pages)
    assert subject.show()
    assert server.starts == 1 and pages == [server.address] * 2
    server.crash()


def test_crash_is_announced_and_a_click_reopens(pages):
    server = FakeServer()
    subject = make(server)
    subject.show()
    wait_for(lambda: pages)
    server.crash()
    subject.settle()
    assert subject._icon.notes[-1] == "O Azorius parou."
    assert "parado" in subject._icon.title
    subject.show()
    wait_for(lambda: len(pages) == 2)
    assert server.starts == 2
    server.crash()


def test_failure_to_open_is_announced(pages):
    subject = make(FakeServer(opens=False))
    subject.show()
    subject.settle()
    assert subject._icon.notes[-1] == "O Azorius não abriu." and not pages


@pytest.mark.parametrize(
    "busy, answer, closes", [("", None, True), ("Há uma sala.", False, False), ("Há uma sala.", True, True)]
)
def test_closing_asks_only_when_something_would_be_lost(pages, monkeypatch, busy, answer, closes):
    asked = []
    monkeypatch.setattr(tray, "ask_to_close", lambda text: asked.append(text) or answer)
    server = FakeServer(busy=busy)
    subject = make(server)
    subject.show()
    wait_for(lambda: pages)
    subject.close()
    assert asked == ([busy] if busy else [])
    assert subject._icon.stopped is closes and server.is_running is not closes
    # Fechando, um novo clique no atalho espera a vez em vez de achar que abriu.
    assert subject.show() is not closes
    server.crash()
    subject.settle()
    assert "O Azorius parou." not in subject._icon.notes or not closes
