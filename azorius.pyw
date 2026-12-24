"""Abre o Azorius como programa do Windows, com ícone na bandeja e sem terminal."""

import ctypes
import traceback

try:
    from ui import tray

    tray.main()
except Exception:
    # Sem terminal, um erro aqui sumiria sem deixar rastro.
    ctypes.windll.user32.MessageBoxW(None, traceback.format_exc()[-1500:], "Azorius não abriu", 0x10)
