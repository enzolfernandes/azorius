"""O link vive com o app: abre, informa o endereço e cai junto."""

from __future__ import annotations

import sys
import time

import pytest

from services import funnel, i18n
from services.public_link import PublicLink


def wait_for(condition):
    deadline = time.time() + 30
    while not condition():
        assert time.time() < deadline
        time.sleep(0.05)


@pytest.fixture
def link():
    link = PublicLink([sys.executable, "-m", "tests.fake_funnel"])
    yield link
    link.stop()


def test_link_opens_and_closes(link):
    link.start(8501)
    wait_for(lambda: link.state.url)
    assert link.state.url == "https://pc.exemplo.ts.net:8443"
    process = link._process
    link.stop()
    assert process.poll() == 0 and not link.state.on


def test_link_dies_if_the_app_dies(link):
    link.start(8501)
    wait_for(lambda: link.state.url)
    process = link._process
    # Se o app cair, o sistema fecha este mesmo canal.
    process.stdin.close()
    assert process.wait(timeout=20) == 0
    wait_for(lambda: not link.state.on)


def test_missing_tailscale_reaches_the_screen(link, monkeypatch, tmp_path):
    link._command = [
        sys.executable, "-c",
        "from services import funnel; funnel._program = lambda: None; funnel.main()",
    ]
    link.start(8501)
    wait_for(lambda: link.state.problem)
    # O processo do link lê o idioma salvo no PC, que o teste não controla.
    assert link.state.problem in i18n.every(funnel.NOT_INSTALLED)
