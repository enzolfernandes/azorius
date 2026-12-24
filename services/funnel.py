"""Link público do app pelo Tailscale Funnel.

O Funnel roda preso a este processo (sem `--bg`): quando ele termina, mesmo de
forma brusca, o Tailscale desfaz o link. Outros serviços já publicados no PC,
em outras portas, não são tocados.

Uso: python -m services.funnel PORTA (aberto por `services/public_link.py`)
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path

from .i18n import mark, t

_WINDOWS_PATH = Path(r"C:\Program Files\Tailscale\tailscale.exe")
# O Funnel só aceita 443, 8443 e 10000; a 443 costuma já estar em uso.
PUBLIC_PORTS = (8443, 10000)
_URL = re.compile(r"https://\S+")

# O link pode cair se o PC dormir ou o Tailscale reiniciar; ele volta sozinho.
RETRY_SECONDS = 20

# Este processo não tem tela: os avisos saem no idioma que o administrador salvou.
NOT_INSTALLED = mark("Não encontrei o Tailscale neste computador.")
DROPPED = mark("O link público caiu. Tentando de novo.")


def _program() -> str | None:
    return shutil.which("tailscale") or (str(_WINDOWS_PATH) if _WINDOWS_PATH.exists() else None)


class Funnel:
    """Abre o link e avisa por `report(evento, valor)`: "link", "approve" ou "link_error"."""

    def __init__(self, app_port: int, report: Callable[[str, str], None]):
        self._app_port = app_port
        self._report = report
        self._process: subprocess.Popen | None = None
        self._stopped = False
        self._lock = threading.Lock()

    def run(self) -> None:
        """Bloqueia enquanto o link existir."""
        program = _program()
        if not program:
            self._report("link_error", t(NOT_INSTALLED))
            return
        output: list[str] = []
        for port in PUBLIC_PORTS:
            with self._lock:
                if self._stopped:
                    return
                try:
                    self._process = subprocess.Popen(
                        [program, "funnel", f"--https={port}", str(self._app_port)],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                except OSError as exc:
                    self._report("link_error", t("O Tailscale não abriu: {error}", error=exc))
                    return
            opened = False
            output = []
            for line in self._process.stdout:
                output.append(line.strip())
                found = _URL.search(line)
                if not found:
                    continue
                url = found.group(0).rstrip("/")
                if ".ts.net" in url:
                    opened = True
                    self._report("link", url)
                elif "login.tailscale.com" in url:
                    self._report("approve", url)
            self._process.wait()
            if self._stopped:
                return
            if opened:
                self._report("link_error", t(DROPPED))
                return
        detail = " ".join(line for line in output if line)[:300]
        self._report("link_error", f"{t('O Tailscale não criou o link.')} {detail}".strip())

    def stop(self) -> None:
        with self._lock:
            self._stopped = True
            if self._process and self._process.poll() is None:
                self._process.terminate()
                try:
                    self._process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self._process.kill()


def _report(event: str, value: str) -> None:
    print(json.dumps({"event": event, "value": value}), flush=True)


def main() -> None:
    funnel = Funnel(int(sys.argv[1]), _report)
    app_left = threading.Event()

    def wait_for_app() -> None:
        sys.stdin.read()
        app_left.set()
        funnel.stop()

    threading.Thread(target=wait_for_app, daemon=True).start()
    while not app_left.is_set():
        funnel.run()
        if not _program():
            return
        app_left.wait(RETRY_SECONDS)


if __name__ == "__main__":
    main()
