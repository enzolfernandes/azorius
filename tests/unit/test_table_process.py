"""O processo da sala de verdade: abre, responde na porta e morre com o dono."""

from __future__ import annotations

import sys
import time
import urllib.request

import pytest

from services import table_host
from services.config import Settings
from services.table_host import CLOSED, FAILED, OPEN, TableHost


@pytest.fixture
def host(isolated_data_dir, monkeypatch):
    monkeypatch.setattr(table_host, "DATA_DIR", isolated_data_dir)
    host = TableHost([sys.executable, "-m", "tests.fake_table_server"])
    yield host
    host.stop()


def start(host, provider="openai"):
    host.start(Settings(provider, "chave-secreta"), host_name="Enzo", question_limit=5, hours=1)


def wait_for(host, status):
    deadline = time.time() + 60
    while host.state.status != status:
        assert time.time() < deadline, host.state
        time.sleep(0.1)


def test_room_process_opens_and_ends_with_its_host(host, isolated_data_dir):
    start(host)
    process = host._process
    wait_for(host, OPEN)
    assert len(host.state.code) == 4
    with urllib.request.urlopen(host.state.local_url, timeout=10) as page:
        assert page.status == 200
    assert "chave-secreta" not in " ".join(process.args)

    # Se o app principal cair, o sistema fecha este mesmo canal.
    process.stdin.close()
    assert process.wait(timeout=20) == 0
    wait_for(host, CLOSED)
    assert "chave-secreta" not in (isolated_data_dir / "table_room.log").read_text("utf-8")


def test_bad_setup_is_reported(host):
    start(host, provider="inexistente")
    wait_for(host, FAILED)
    assert "Provedor inválido" in host.state.problem
