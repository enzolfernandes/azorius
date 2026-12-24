"""O Azorius sem terminal: servidor preso à bandeja, registro e uma instância só."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time

import pytest

from services import desktop

# Um servidor de mentira que responde como o Streamlit e fecha com a bandeja.
FAKE = """
import http.server, os, sys
from services import desktop
desktop.stop_with_parent()
print("subiu com acentuação", file=sys.stderr, flush=True)
class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers()
        self.wfile.write("Há uma sala aberta.".encode() if self.path == desktop.BUSY_PATH else b"ok")
port = int(next(a for a in sys.argv if "server.port" in a).split("=")[1])
try:
    http.server.HTTPServer(("127.0.0.1", port), Page).serve_forever()
except KeyboardInterrupt:
    print("fechou direito", flush=True)
"""


@pytest.fixture
def log_file(tmp_path):
    return tmp_path / "logs" / "azorius.log"


@pytest.fixture
def server(log_file):
    desktop.start_log(log_file)
    server = desktop.Server([sys.executable, "-c", FAKE], log_file)
    yield server
    server.stop()


def test_server_opens_reports_and_closes_cleanly(server, log_file):
    assert not server.is_running and server.busy_with() == ""
    server.start()
    assert server.wait_ready() and server.is_ready
    assert server.busy_with() == "Há uma sala aberta."
    server.stop()
    assert not server.is_running
    log = log_file.read_text(encoding="utf-8")
    assert "Azorius aberto em" in log and "subiu com acentuação" in log and "fechou direito" in log


def test_restart_keeps_the_address_for_open_tabs(server):
    server.start()
    assert server.wait_ready()
    address = server.address
    server.stop()
    server.start()
    assert server.wait_ready() and server.address == address


def test_server_dies_with_the_tray(tmp_path):
    """Se o ícone cair de forma brusca, o servidor não fica órfão."""
    tray = (
        "import os, sys; from pathlib import Path; from services import desktop\n"
        f"log = Path({str(tmp_path / 'a.log')!r}); desktop.start_log(log)\n"
        f"s = desktop.Server([sys.executable, '-c', {FAKE!r}], log); s.start(); s.wait_ready()\n"
        "print(s._port, flush=True); os._exit(1)"
    )
    done = subprocess.run(
        [sys.executable, "-c", tray], cwd=desktop.PROJECT_ROOT, capture_output=True, text=True
    )
    orphan = desktop.Server()
    orphan._port = int(done.stdout)
    deadline = time.monotonic() + 20
    while orphan._get("/") is not None:
        assert time.monotonic() < deadline, "o servidor ficou órfão"
        time.sleep(0.1)


def test_failure_to_open_stays_in_the_log(log_file):
    desktop.start_log(log_file)
    server = desktop.Server([sys.executable, "-c", "raise SystemExit('faltou algo')"], log_file)
    server.start()
    assert not server.wait_ready()
    assert "faltou algo" in log_file.read_text(encoding="utf-8")


def test_previous_log_is_kept_once(log_file):
    for text in ("primeira", "segunda", "terceira"):
        desktop.start_log(log_file)
        log_file.write_text(text)
    kept = log_file.with_name("azorius-anterior.log")
    assert (kept.read_text(), log_file.read_text()) == ("segunda", "terceira")
    assert len(list(log_file.parent.iterdir())) == 2


def test_busy_port_is_skipped(server):
    server.start()
    assert server.wait_ready()
    assert desktop._free_port() != server._port


def test_outside_the_tray_nothing_is_tied(monkeypatch):
    monkeypatch.delenv(desktop.TIED_VAR, raising=False)
    before = threading.active_count()
    desktop.stop_with_parent()
    assert threading.active_count() == before


def test_second_opening_shows_the_first(tmp_path):
    shown = threading.Event()
    first = desktop.SingleInstance(tmp_path)
    threading.Thread(
        target=first.serve, args=(lambda: shown.set() or True,), daemon=True
    ).start()
    with pytest.raises(desktop.AlreadyOpen):
        desktop.SingleInstance(tmp_path)
    assert shown.wait(5)
    # Outra pasta é outro Azorius.
    desktop.SingleInstance(tmp_path / "outra").close()


def test_opening_while_the_first_closes_waits_for_the_place(tmp_path):
    ready = tmp_path / "pronto"
    code = (
        "import sys, threading, time; from pathlib import Path; from services import desktop\n"
        "one = desktop.SingleInstance(Path(sys.argv[1]))\n"
        "threading.Thread(target=one.serve, args=(lambda: False,), daemon=True).start()\n"
        "Path(sys.argv[2]).touch(); time.sleep(2); one.close()"
    )
    closing = subprocess.Popen(
        [sys.executable, "-c", code, str(tmp_path), str(ready)], cwd=desktop.PROJECT_ROOT
    )
    while not ready.exists():
        time.sleep(0.05)
    desktop.SingleInstance(tmp_path).close()
    assert closing.wait(10) == 0


@pytest.mark.skipif(os.name != "nt", reason="atalho do Windows")
def test_shortcut_points_to_the_program(tmp_path):
    script = desktop.PROJECT_ROOT / "scripts" / "create_shortcut.py"
    folder = tmp_path / "Área de Trabalho"
    folder.mkdir()
    done = subprocess.run([sys.executable, str(script), str(folder)], capture_output=True)
    assert done.returncode == 0, done.stdout
    assert (folder / "Azorius.lnk").exists()
