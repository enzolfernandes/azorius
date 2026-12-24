"""Liga e desliga a abertura do Azorius junto com o Windows.

Usa a lista de programas do próprio usuário no registro, a mesma que aparece no
Gerenciador de Tarefas em Inicializar. Não pede senha de administrador.
"""

from __future__ import annotations

import sys
from pathlib import Path

from .desktop import PROJECT_ROOT

try:
    import winreg
except ImportError:  # fora do Windows
    winreg = None

# Ao ligar o PC, só o ícone aparece; o navegador fica para quando a pessoa clicar.
QUIET = "--sem-navegador"

_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
# Onde o Gerenciador de Tarefas anota o que foi desativado por lá.
_APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"


class WindowsStartup:
    def __init__(self, name: str = "Azorius", root: Path = PROJECT_ROOT):
        python = Path(sys.executable).with_name("pythonw.exe")
        self._name = name
        self._command = f'"{python}" "{root / "azorius.pyw"}" {QUIET}'

    @property
    def is_on(self) -> bool:
        if self._read(_RUN) != self._command:
            return False
        # Primeiro byte ímpar: desativado no Gerenciador de Tarefas.
        mark = self._read(_APPROVED)
        return not (mark and mark[0] % 2)

    def turn(self, on: bool) -> None:
        self._delete(_APPROVED)
        if on:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN) as key:
                winreg.SetValueEx(key, self._name, 0, winreg.REG_SZ, self._command)
        else:
            self._delete(_RUN)

    def _read(self, path: str) -> str | bytes | None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                return winreg.QueryValueEx(key, self._name)[0]
        except FileNotFoundError:
            return None

    def _delete(self, path: str) -> None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, self._name)
        except FileNotFoundError:
            pass
