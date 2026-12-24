"""CLI: mede o juiz com as perguntas de evals/judge_questions.json.

Usa o provedor e a chave do .env e faz duas chamadas de LLM por pergunta
(uma com --so-busca).

Uso:
    python scripts/evaluate_judge.py [--limite 5] [--so-busca]
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Garante import de `services` ao rodar como script.
sys.path.insert(0, str(ROOT))

from services import i18n
from services.config import CHROMA_DIR, DATA_DIR, RULES_FILE, ConfigError, load_settings
from services.judge_eval import (
    Outcome,
    as_records,
    evaluate_question,
    stale_questions,
    summarize,
)
from services.providers import ProviderError, get_provider
from services.rules_setup import effective_date
from services.vector_db import VectorDBError, initialize_db, parse_rules_chunks


def main() -> int:
    parser = argparse.ArgumentParser(description="Mede os acertos do juiz.")
    parser.add_argument("--limite", type=int, help="usa só as primeiras N perguntas")
    parser.add_argument("--so-busca", action="store_true", help="mede só a busca das regras")
    args = parser.parse_args()
    # As perguntas e o gabarito estão em português; a medição vale para esse prompt.
    i18n.use(i18n.PT)

    questions = json.loads((ROOT / "evals/judge_questions.json").read_text(encoding="utf-8"))
    questions = questions[: args.limite]
    try:
        settings = load_settings()
        provider = get_provider(settings)
        print("Preparando o índice de regras...")
        collection = initialize_db(
            embed_fn=provider.embed, persist_dir=CHROMA_DIR / settings.llm_provider
        )
    except (ConfigError, ProviderError, VectorDBError) as exc:
        print(f"ERRO: {exc}")
        return 1

    rules_text = RULES_FILE.read_text(encoding="utf-8") if RULES_FILE.exists() else ""
    stale = stale_questions(questions, parse_rules_chunks(rules_text))
    if stale:
        print("Perguntas desatualizadas em relação às regras atuais, fora da medição:")
        print("\n".join(f"  - {problem}" for problem in stale))
        questions = [q for q in questions if not any(s.startswith(q["pergunta"]) for s in stale)]

    outcomes: list[Outcome] = []
    for number, item in enumerate(questions, 1):
        try:
            outcome = evaluate_question(provider, collection, item, answer=not args.so_busca)
        except (ProviderError, VectorDBError) as exc:
            outcome = Outcome(item["pergunta"], item["resposta"], item["regras"], error=str(exc))
        outcomes.append(outcome)
        marks = [f"regra {'achada' if outcome.rule_found else 'NÃO achada'}"]
        if not args.so_busca:
            marks.insert(0, "certo" if outcome.correct else f"ERRADO ({outcome.verdict})")
        if outcome.error:
            marks.append(f"falha: {outcome.error}")
        print(f"[{number}/{len(questions)}] {' · '.join(marks)} · {item['pergunta']}")

    summary = summarize(outcomes, answered=not args.so_busca)
    total = summary["questions"]
    print(f"\nRegra certa entre as recuperadas: {summary['rule_found']}/{total}")
    if not args.so_busca:
        print(f"Resposta certa: {summary['correct']}/{total}")
        print(f"Citou a regra certa: {summary['rule_cited']}/{total}")
        print(f"Citou regra que não recebeu: {summary['cited_outside_context']}/{total}")
        print(f"Sem veredito: {summary['no_verdict']}/{total}")
    print(f"Com falha de chamada: {summary['errors']}/{total}")

    report = DATA_DIR / "evals" / f"{datetime.now():%Y%m%d-%H%M%S}-{settings.llm_provider}.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(
        json.dumps(
            {
                "provider": settings.llm_provider,
                "rules_effective": effective_date(rules_text),
                "summary": summary,
                "stale": stale,
                "outcomes": as_records(outcomes),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Detalhes em {report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
