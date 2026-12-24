"""CLI (Windows): cria na Área de Trabalho o atalho que abre o Azorius na bandeja.

Uso, com o mesmo Python em que as dependências foram instaladas:
    python scripts/create_shortcut.py
"""

import os
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
# Garante import de `services` ao rodar como script.
sys.path.insert(0, str(ROOT))

from services.i18n import t  # noqa: E402

ICON = ROOT / "data" / "azorius.ico"

# Os caminhos vão por variáveis de ambiente, para acentos e aspas não quebrarem o comando.
_COMMAND = """
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$folder = if ($env:AZ_FOLDER) { $env:AZ_FOLDER } else { [Environment]::GetFolderPath('Desktop') }
$path = Join-Path $folder 'Azorius.lnk'
$link = (New-Object -ComObject WScript.Shell).CreateShortcut($path)
$link.TargetPath = $env:AZ_PYTHON
$link.Arguments = '"' + $env:AZ_APP + '"'
$link.WorkingDirectory = $env:AZ_ROOT
$link.IconLocation = $env:AZ_ICON
$link.Description = 'Azorius'
$link.Save()
$path
"""


def main() -> int:
    if sys.platform != "win32":
        print(t("ERRO: o atalho é só para Windows. Use: streamlit run app.py"))
        return 1
    ICON.parent.mkdir(exist_ok=True)
    Image.open(ROOT / "ui" / "icon.png").save(ICON)
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command", _COMMAND],
        env={
            **os.environ,
            "AZ_FOLDER": sys.argv[1] if len(sys.argv) > 1 else "",
            "AZ_PYTHON": str(Path(sys.executable).with_name("pythonw.exe")),
            "AZ_APP": str(ROOT / "azorius.pyw"),
            "AZ_ROOT": str(ROOT),
            "AZ_ICON": str(ICON),
        },
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode or not result.stdout.strip():
        print(t("ERRO: o atalho não foi criado."), result.stderr.strip())
        return 1
    print(f"OK: {result.stdout.strip()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
