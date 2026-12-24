"""Azorius como programa: o servidor roda escondido, preso a quem o abriu.

O servidor é um processo à parte. Se ele cair, o ícone da bandeja (`ui/tray.py`)
continua de pé para avisar; se o ícone cair, o servidor percebe e fecha sozinho.
Tudo o que o terminal mostrava vai para o registro em `data/logs/`.
"""

from __future__ import annotations

import hashlib
import http.client
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from datetime import datetime
from multiprocessing.connection import Client, Listener
from pathlib import Path

# Não vem de services.config: importá-lo carregaria o .env aqui, e o servidor
# reaberto herdaria a chave antiga em vez de ler a nova.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOG_FILE = PROJECT_ROOT / "data" / "logs" / "azorius.log"

FIRST_PORT = 8501
# Diz ao servidor que o canal de entrada é a corda que o prende à bandeja.
TIED_VAR = "AZORIUS_PRESO"
# O link do Tailscale leva até 15 segundos para sair do ar.
STOP_SECONDS = 25
BUSY_PATH = "/ocupado"


# Do lado do servidor --------------------------------------------------------


def stop_with_parent() -> None:
    """Fecha este servidor, como um Ctrl+C, quando a bandeja o soltar ou cair."""
    if not os.environ.pop(TIED_VAR, ""):
        return

    def wait() -> None:
        # os.read, e não sys.stdin: não trava o encerramento do Python.
        while os.read(0, 1024):
            pass
        signal.raise_signal(signal.SIGINT)

    threading.Thread(target=wait, daemon=True).start()


# Do lado da bandeja ---------------------------------------------------------


def start_log(log_file: Path = LOG_FILE) -> None:
    """Começa um registro novo e guarda o da vez anterior."""
    log_file.parent.mkdir(parents=True, exist_ok=True)
    if log_file.exists():
        log_file.replace(log_file.with_name(f"{log_file.stem}-anterior{log_file.suffix}"))


def _free_port() -> int:
    for port in range(FIRST_PORT, FIRST_PORT + 100):
        with socket.socket() as probe:
            if sys.platform != "win32":
                # Sem isto, a porta que acabou de fechar parece ocupada por um minuto.
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise OSError("nenhuma porta livre")


def _python() -> str:
    """O pythonw da bandeja não tem console; com ele, cada auxiliar abriria uma janela."""
    program = Path(sys.executable)
    if program.name.lower() == "pythonw.exe":
        return str(program.with_name("python.exe"))
    return str(program)


class Server:
    def __init__(self, command: list[str] | None = None, log_file: Path = LOG_FILE):
        self._command = command or [_python(), "-m", "streamlit", "run", "app.py"]
        self._log_file = log_file
        self._process: subprocess.Popen | None = None
        self._port = 0

    @property
    def address(self) -> str:
        return f"http://127.0.0.1:{self._port}"

    @property
    def is_running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    @property
    def is_ready(self) -> bool:
        return self.is_running and self._get("/_stcore/health") is not None

    def start(self) -> None:
        self._port = _free_port()
        # A bandeja abre o navegador; por isso o servidor sobe sem abrir (headless).
        options = [f"--server.port={self._port}", "--server.headless=true"]
        with self._log_file.open("a", encoding="utf-8") as log:
            log.write(f"\n=== Azorius aberto em {datetime.now():%d/%m/%Y %H:%M:%S} ===\n")
            log.flush()
            self._process = subprocess.Popen(
                [*self._command, *options],
                cwd=PROJECT_ROOT,
                env={**os.environ, TIED_VAR: "1", "PYTHONIOENCODING": "utf-8:replace"},
                stdin=subprocess.PIPE,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )

    def wait_ready(self) -> bool:
        """Espera o app responder. False se ele fechar antes disso."""
        while self.is_running:
            if self.is_ready:
                return True
            time.sleep(0.25)
        return False

    def wait_exit(self) -> None:
        if self._process:
            self._process.wait()

    def busy_with(self) -> str:
        """O que se perde se o app fechar agora, ou vazio."""
        return (self._get(BUSY_PATH) or "") if self.is_running else ""

    def stop(self) -> None:
        if not self._process:
            return
        try:
            self._process.stdin.close()
        except OSError:
            pass
        try:
            self._process.wait(timeout=STOP_SECONDS)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()

    def _get(self, path: str) -> str | None:
        # http.client ignora o proxy do Windows, que não alcança o próprio PC.
        connection = http.client.HTTPConnection("127.0.0.1", self._port, timeout=2)
        try:
            connection.request("GET", path)
            answer = connection.getresponse()
            return answer.read().decode("utf-8") if answer.status == 200 else None
        except (OSError, http.client.HTTPException):
            return None
        finally:
            connection.close()


class AlreadyOpen(Exception):
    """O Azorius já estava aberto e foi avisado para se mostrar."""


class SingleInstance:
    """Só um Azorius por pasta: abrir de novo traz de volta o que já está aberto.

    No Windows é um canal com nome, que some sozinho se o programa cair.
    """

    def __init__(self, folder: Path = PROJECT_ROOT, patience: float = STOP_SECONDS + 5):
        name = f"azorius-{hashlib.sha256(str(folder).lower().encode()).hexdigest()[:12]}"
        address = (
            rf"\\.\pipe\{name}"
            if sys.platform == "win32"
            else str(Path(tempfile.gettempdir()) / name)
        )
        limit = time.monotonic() + patience
        while True:
            try:
                self._listener = Listener(address)
                return
            except OSError:
                if _ask_to_show(address):
                    raise AlreadyOpen from None
                if time.monotonic() > limit:
                    raise
                # O outro está fechando: espera ele sair para tomar o lugar.
                time.sleep(0.5)

    def serve(self, show: Callable[[], bool]) -> None:
        """Atende quem tentar abrir de novo. `show` devolve False se já está fechando."""
        while True:
            try:
                with self._listener.accept() as caller:
                    if show():
                        caller.send_bytes(b"ok")
            except OSError:
                # Quem chamou desistiu no meio.
                time.sleep(0.1)

    def close(self) -> None:
        self._listener.close()


def _ask_to_show(address: str) -> bool:
    try:
        with Client(address) as other:
            return other.recv_bytes(16) == b"ok"
    except (OSError, EOFError):
        return False
