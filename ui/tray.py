"""Ícone do Azorius na bandeja do Windows, no lugar da janela do terminal.

Aberto por `azorius.pyw`. Quem cuida do servidor é `services/desktop.py`.
"""

from __future__ import annotations

import ctypes
import subprocess
import sys
import threading
import traceback
import webbrowser
from pathlib import Path

import pystray
from PIL import Image

from services import desktop
from services.startup import QUIET, WindowsStartup

ICON = Path(__file__).with_name("icon.png")

_WM_QUERYENDSESSION = 0x0011
# MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2 | MB_SETFOREGROUND | MB_TOPMOST
_ASK = 0x4 | 0x30 | 0x100 | 0x10000 | 0x40000
_YES = 6


CLOSING, RESTARTING = "fechando", "reiniciando"


def ask_to_stop(busy: str, action: str) -> bool:
    text = f"{busy}\n\n{action} agora interrompe isso. Continuar mesmo assim?"
    return ctypes.windll.user32.MessageBoxW(None, text, "Azorius", _ASK) == _YES


class Tray:
    def __init__(
        self,
        server: desktop.Server,
        instance: desktop.SingleInstance,
        startup: WindowsStartup,
        *,
        browse: bool = True,
    ):
        self._server = server
        self._instance = instance
        self._startup = startup
        self._browse_at_first = browse
        self._lock = threading.Lock()
        self._leaving = ""
        self._asking = False
        # Muda a cada parada pedida pela pessoa; só a queda de verdade vira aviso.
        self._stops = 0
        self._browse_when_ready = False
        self._icon = pystray.Icon("azorius", Image.open(ICON), "Azorius", self._menu())
        # O pystray responde 0 a toda mensagem que não conhece, e aqui 0 quer dizer
        # "não deixe o Windows desligar".
        if hasattr(self._icon, "_message_handlers"):
            self._icon._message_handlers[_WM_QUERYENDSESSION] = lambda *_: 1

    def _menu(self) -> pystray.Menu:
        item, line = pystray.MenuItem, pystray.Menu.SEPARATOR
        return pystray.Menu(
            item("Abrir o Azorius", lambda: self.show(), default=True),
            item("Reiniciar o servidor", lambda: self._in_background(self.restart)),
            item("Ver registro de erros", lambda: self._show_log()),
            line,
            item(
                "Iniciar com o Windows",
                lambda: self.toggle_startup(),
                checked=lambda _: self._startup.is_on,
            ),
            line,
            item("Fechar o Azorius", lambda: self._in_background(self.close)),
        )

    def run(self) -> None:
        """Bloqueia até a pessoa fechar o Azorius."""
        self._icon.run(setup=self._begin)

    def _begin(self, icon: pystray.Icon) -> None:
        icon.visible = True
        self._in_background(self._instance.serve, self.show)
        if self._browse_at_first:
            self.show()
            return
        with self._lock:
            if not self._server.is_running:
                self._start()

    def show(self) -> bool:
        """Abre o app no navegador e liga o servidor, se ele caiu. False se está fechando."""
        with self._lock:
            if self._leaving == CLOSING:
                return False
            if self._leaving == RESTARTING:
                self._browse_when_ready = True
            elif not self._server.is_running:
                self._browse_when_ready = True
                self._start("Abrindo. O navegador aparece em alguns segundos.")
            elif self._server.is_ready:
                webbrowser.open(self._server.address)
            else:
                self._browse_when_ready = True
        return True

    def _start(self, notice: str = "") -> None:
        self._icon.title = "Azorius: abrindo..."
        try:
            self._server.start()
        except OSError as exc:
            self._warn(f"O Azorius não abriu: {exc}")
            return
        if notice:
            self._icon.notify(notice, "Azorius")
        self._in_background(self._follow, self._stops)

    def _follow(self, stops: int) -> None:
        """Acompanha o servidor desde a abertura até ele parar."""
        opened = self._server.wait_ready()
        if opened and stops == self._stops:
            self._icon.title = "Azorius"
            with self._lock:
                browse, self._browse_when_ready = self._browse_when_ready, False
            if browse:
                webbrowser.open(self._server.address)
            self._server.wait_exit()
        if stops == self._stops:
            self._warn("O Azorius parou." if opened else "O Azorius não abriu.")

    def _warn(self, problem: str) -> None:
        self._icon.title = "Azorius: parado"
        self._icon.notify(
            "Clique no ícone para abrir de novo. O motivo está em Ver registro de erros.", problem
        )

    def _show_log(self) -> None:
        subprocess.Popen(["notepad.exe", str(desktop.LOG_FILE)])

    def toggle_startup(self) -> None:
        try:
            self._startup.turn(not self._startup.is_on)
        except OSError as exc:
            self._icon.notify(str(exc), "O Windows não deixou mudar isso.")

    def close(self) -> None:
        if self._stop_server(CLOSING, "Fechar o Azorius"):
            self._icon.stop()

    def restart(self) -> None:
        """Reabre só o servidor. As abas abertas se reconectam sozinhas."""
        if self._stop_server(RESTARTING, "Reiniciar o servidor"):
            with self._lock:
                self._leaving = ""
                self._start("Reiniciando o servidor. As abas abertas voltam em alguns segundos.")

    def _stop_server(self, reason: str, action: str) -> bool:
        """Para o servidor, perguntando antes se algo se perderia. False se a pessoa desistir."""
        with self._lock:
            if self._asking or self._leaving:
                return False
            self._asking = True
        busy = self._server.busy_with()
        confirmed = not busy or ask_to_stop(busy, action)
        with self._lock:
            self._asking = False
            if not confirmed:
                return False
            self._leaving = reason
            self._stops += 1
        self._icon.title = f"Azorius: {reason}..."
        self._server.stop()
        return True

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
        browse = QUIET not in sys.argv
        Tray(desktop.Server(), instance, WindowsStartup(), browse=browse).run()
    except Exception:
        with desktop.LOG_FILE.open("a", encoding="utf-8") as log:
            traceback.print_exc(file=log)
        raise
