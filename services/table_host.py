"""Abre e fecha o processo da sala a partir do app principal."""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import threading
from dataclasses import dataclass, replace

from .config import DATA_DIR, PROJECT_ROOT, Settings

PREFERRED_PORT = 8502

STARTING = "starting"
OPEN = "open"
CLOSED = "closed"
FAILED = "failed"


@dataclass(frozen=True)
class TableState:
    status: str = CLOSED
    code: str = ""
    expires_at: float = 0.0
    local_url: str = ""
    public_url: str = ""
    # Endereço do Tailscale para liberar o Funnel, se ele pedir.
    approve_url: str = ""
    problem: str = ""


def _free_port() -> int:
    for port in (PREFERRED_PORT, 0):
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
                return probe.getsockname()[1]
            except OSError:
                continue
    raise OSError("Nenhuma porta livre para abrir a sala.")


class TableHost:
    def __init__(self, command: list[str] | None = None):
        self._command = command or [sys.executable, "-m", "ui.table_server"]
        self._lock = threading.RLock()
        self._process: subprocess.Popen | None = None
        self._state = TableState()

    @property
    def state(self) -> TableState:
        return self._state

    def start(
        self, settings: Settings, *, host_name: str, question_limit: int, hours: float
    ) -> None:
        with self._lock:
            self.stop()
            port = _free_port()
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            with open(DATA_DIR / "table_room.log", "w", encoding="utf-8") as log:
                process = subprocess.Popen(
                    self._command,
                    cwd=PROJECT_ROOT,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=log,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            self._process = process
            self._state = TableState(STARTING, local_url=f"http://127.0.0.1:{port}")
            threading.Thread(target=self._listen, args=(process,), daemon=True).start()
            # A chave vai pela entrada padrão: argumentos aparecem na lista de processos.
            setup = {
                "provider": settings.llm_provider,
                "api_key": settings.api_key,
                "host_name": host_name,
                "question_limit": question_limit,
                "hours": hours,
                "port": port,
            }
            try:
                process.stdin.write(json.dumps(setup) + "\n")
                process.stdin.flush()
            except OSError:
                pass  # o processo já morreu; _listen registra a falha

    def stop(self) -> None:
        """Encerra a sala; o link público cai junto."""
        with self._lock:
            process, self._process = self._process, None
            self._state = TableState()
        if process is None:
            return
        try:
            process.stdin.close()
        except OSError:
            pass
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()

    def _listen(self, process: subprocess.Popen) -> None:
        for line in process.stdout:
            try:
                message = json.loads(line)
                event, value = message["event"], message["value"]
            except (ValueError, KeyError, TypeError):
                continue  # mensagens do próprio Streamlit
            self._update(process, event, value)
        self._update(process, "exit", None)

    def _update(self, process: subprocess.Popen, event: str, value) -> None:
        with self._lock:
            if process is not self._process:
                return
            state = self._state
            if event == "open":
                state = replace(state, status=OPEN, **value)
            elif event == "link":
                state = replace(state, public_url=value, approve_url="", problem="")
            elif event == "approve":
                state = replace(state, approve_url=value)
            elif event == "link_error":
                state = replace(state, public_url="", problem=value)
            elif event == "error":
                state = TableState(FAILED, problem=value)
            elif event == "exit" and state.status == STARTING:
                state = TableState(FAILED, problem="A sala não abriu. Veja data/table_room.log.")
            elif event == "exit" and state.status == OPEN:
                state = TableState()
            self._state = state
