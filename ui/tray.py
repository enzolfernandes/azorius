"""Ícone do Azorius na bandeja do Windows, no lugar da janela do terminal.

Aberto por `azorius.pyw`. Quem cuida do servidor é `services/desktop.py`.
"""

from __future__ import annotations

import ctypes
import subprocess
import threading
import traceback
import webbrowser
from pathlib import Path

import pystray
from PIL import Image

from services import desktop

ICON = Path(__file__).with_name("icon.png")

_WM_QUERYENDSESSION = 0x0011
# MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2 | MB_SETFOREGROUND | MB_TOPMOST
_ASK = 0x4 | 0x30 | 0x100 | 0x10000 | 0x40000
_YES = 6


def ask_to_close(busy: str) -> bool:
    text = f"{busy}\n\nFechar o Azorius agora interrompe isso. Fechar mesmo assim?"
    return ctypes.windll.user32.MessageBoxW(None, text, "Azorius", _ASK) == _YES


class Tray:
    def __init__(self, server: desktop.Server, instance: desktop.SingleInstance):
        self._server = server
        self._instance = instance
        self._lock = threading.Lock()
        self._closing = False
        self._asking = False
        self._icon = pystray.Icon(
            "azorius",
            Image.open(ICON),
            "Azorius",
            pystray.Menu(
                pystray.MenuItem("Abrir o Azorius", lambda: self.show(), default=True),
                pystray.MenuItem("Ver registro de erros", lambda: self._show_log()),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Fechar o Azorius", lambda: self._in_background(self.close)),
            ),
        )
        # O pystray responde 0 a toda mensagem que não conhece, e aqui 0 quer dizer
        # "não deixe o Windows desligar".
        if hasattr(self._icon, "_message_handlers"):
            self._icon._message_handlers[_WM_QUERYENDSESSION] = lambda *_: 1

    def run(self) -> None:
        """Bloqueia até a pessoa fechar o Azorius."""
        self._icon.run(setup=self._begin)

    def _begin(self, icon: pystray.Icon) -> None:
        icon.visible = True
        self._in_background(self._instance.serve, self.show)
        self.show()

    def show(self) -> bool:
        """Abre o app no navegador e liga o servidor, se ele caiu. False se está fechando."""
        with self._lock:
            if self._closing:
                return False
            if not self._server.is_running:
                self._start()
            elif self._server.is_ready:
                webbrowser.open(self._server.address)
            # Senão ainda está abrindo, e o navegador abre quando ele ficar pronto.
        return True

    def _start(self) -> None:
        self._icon.title = "Azorius: abrindo..."
        try:
            self._server.start()
        except OSError as exc:
            self._warn(f"O Azorius não abriu: {exc}")
            return
        self._icon.notify("Abrindo. O navegador aparece em alguns segundos.", "Azorius")
        self._in_background(self._follow)

    def _follow(self) -> None:
        opened = self._server.wait_ready()
        if opened:
            self._icon.title = "Azorius"
            webbrowser.open(self._server.address)
            self._server.wait_exit()
        if not self._closing:
            self._warn("O Azorius parou." if opened else "O Azorius não abriu.")

    def _warn(self, problem: str) -> None:
        self._icon.title = "Azorius: parado"
        self._icon.notify(
            "Clique no ícone para abrir de novo. O motivo está em Ver registro de erros.", problem
        )

    def _show_log(self) -> None:
        subprocess.Popen(["notepad.exe", str(desktop.LOG_FILE)])

    def close(self) -> None:
        with self._lock:
            if self._asking or self._closing:
                return
            self._asking = True
        busy = self._server.busy_with()
        confirmed = not busy or ask_to_close(busy)
        with self._lock:
            self._asking = False
            self._closing = confirmed
        if confirmed:
            self._icon.title = "Azorius: fechando..."
            self._server.stop()
            self._icon.stop()

    @staticmethod
    def _in_background(work, *args) -> None:
        threading.Thread(target=work, args=args, daemon=True).start()


def main() -> None:
    try:
        instance = desktop.SingleInstance()
    except desktop.AlreadyOpen:
        return
    desktop.start_log()
    try:
        Tray(desktop.Server(), instance).run()
    except Exception:
        with desktop.LOG_FILE.open("a", encoding="utf-8") as log:
            traceback.print_exc(file=log)
        raise
