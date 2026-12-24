"""Abre o Azorius como programa do Windows, com ícone na bandeja e sem terminal."""

import ctypes
import traceback

try:
    from ui import tray

    tray.main()
except Exception:
    # Sem terminal, um erro aqui sumiria sem deixar rastro.
    detail = traceback.format_exc()[-1500:]
    try:
        from services.i18n import t

        title = t("Azorius não abriu")
    except Exception:  # o erro pode ser justamente na importação
        title = "Azorius não abriu"
    ctypes.windll.user32.MessageBoxW(None, detail, title, 0x10)
