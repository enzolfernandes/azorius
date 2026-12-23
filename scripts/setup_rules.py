"""CLI: baixa ou atualiza o arquivo oficial de Regras Abrangentes (Comprehensive Rules).

Uso:
    python scripts/setup_rules.py
"""

import sys
from pathlib import Path

# Garante import de `services` ao rodar como script.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.config import RULES_FILE
from services.rules_setup import RulesDownloadError, effective_date, ensure_rules_file


def main() -> int:
    try:
        print("Conferindo a versão oficial das Comprehensive Rules em data/MagicCompRules.txt ...")
        path = ensure_rules_file(RULES_FILE, force_check=True)
        date = effective_date(path.read_text(encoding="utf-8")) or "data não encontrada"
        print(f"OK: regras em {path} (em vigor desde: {date})")
        return 0
    except RulesDownloadError as exc:
        print(f"ERRO: {exc}")
        print(
            "Baixe manualmente o .txt em https://magic.wizards.com/en/rules "
            f"e salve como {RULES_FILE}"
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
