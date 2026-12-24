"""CLI: baixa ou atualiza o arquivo oficial de Regras Abrangentes (Comprehensive Rules).

Uso:
    python scripts/setup_rules.py
"""

import sys
from pathlib import Path

# Garante import de `services` ao rodar como script.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.config import RULES_FILE
from services.i18n import t
from services.rules_setup import RulesDownloadError, effective_date, ensure_rules_file


def main() -> int:
    try:
        print(
            t("Conferindo a versão oficial das Comprehensive Rules em data/MagicCompRules.txt ...")
        )
        path = ensure_rules_file(RULES_FILE, force_check=True)
        date = effective_date(path.read_text(encoding="utf-8")) or t("data não encontrada")
        print(t("OK: regras em {path} (em vigor desde: {date})", path=path, date=date))
        return 0
    except RulesDownloadError as exc:
        print(t("ERRO: {error}", error=exc))
        print(
            t(
                "Baixe manualmente o .txt em https://magic.wizards.com/en/rules "
                "e salve como {path}",
                path=RULES_FILE,
            )
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
