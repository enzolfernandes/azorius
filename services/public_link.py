"""Mantém o link público do app aberto enquanto o dono quiser.

O Tailscale roda sob um processo auxiliar (`services/funnel.py`) preso a este por
um canal: se o app cair, mesmo de forma brusca, o auxiliar percebe e tira o link do ar.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from dataclasses import dataclass, replace

from .config import PROJECT_ROOT
from .i18n import t


@dataclass(frozen=True)
class LinkState:
    on: bool = False
    url: str = ""
    # Endereço do Tailscale para liberar o Funnel, se ele pedir.
    approve_url: str = ""
    problem: str = ""


class PublicLink:
    def __init__(self, command: list[str] | None = None):
        self._command = command or [sys.executable, "-m", "services.funnel"]
        self._lock = threading.RLock()
        self._process: subprocess.Popen | None = None
        self._state = LinkState()

    @property
    def state(self) -> LinkState:
        return self._state

    def start(self, port: int) -> None:
        with self._lock:
            self.stop()
            try:
                process = subprocess.Popen(
                    [*self._command, str(port)],
                    cwd=PROJECT_ROOT,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except OSError as exc:
                self._state = LinkState(problem=t("O link não abriu: {error}", error=exc))
                return
            self._process = process
            self._state = LinkState(on=True)
            threading.Thread(target=self._listen, args=(process,), daemon=True).start()

    def stop(self) -> None:
        with self._lock:
            process, self._process = self._process, None
            self._state = LinkState()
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
                event, value = message["event"], str(message["value"])
            except (ValueError, KeyError, TypeError):
                continue
            self._update(process, event, value)
        self._update(process, "exit", "")

    def _update(self, process: subprocess.Popen, event: str, value: str) -> None:
        with self._lock:
            if process is not self._process:
                return
            if event == "link":
                self._state = LinkState(on=True, url=value)
            elif event == "approve":
                self._state = replace(self._state, approve_url=value)
            elif event == "link_error":
                self._state = LinkState(on=True, problem=value)
            elif event == "exit":
                self._state = LinkState(problem=self._state.problem or t("O link público caiu."))
