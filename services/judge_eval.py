"""Mede o juiz com perguntas de resposta conhecida.

Usa as mesmas etapas do app (reescrita da busca, recuperação e resposta) e
separa onde o erro nasce: na busca das regras ou no raciocínio do modelo.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from .llm_engine import generate_judge_ruling, rewrite_rules_query
from .providers import AIProvider
from .vector_db import JUDGE_RULES, query_rules

VERDICT_REQUEST = (
    "\n\nTermine a resposta com uma última linha contendo apenas "
    "VEREDITO: SIM ou VEREDITO: NÃO."
)
_VERDICT = re.compile(r"VEREDITO:\W*(SIM|N[ÃA]O)\b", re.IGNORECASE)
_RULE_NUMBER = re.compile(r"(?<![\d.])(\d{3}\.\d+)([a-z]?)(?![\d])")


@dataclass
class Outcome:
    question: str
    expected: str
    rules: list[str]
    search_query: str = ""
    retrieved: list[str] = field(default_factory=list)
    verdict: str | None = None
    cited: list[str] = field(default_factory=list)
    outside_context: list[str] = field(default_factory=list)
    answer: str = ""
    error: str | None = None

    @property
    def rule_found(self) -> bool:
        return bool(set(self.rules) & set(self.retrieved))

    @property
    def rule_cited(self) -> bool:
        return bool(set(self.rules) & {number.rstrip("abcdefghijklmnopqrstuvwxyz") for number in self.cited})

    @property
    def correct(self) -> bool:
        return self.verdict == self.expected


def read_verdict(answer: str) -> str | None:
    """Último veredito escrito: SIM, NÃO ou None."""
    found = _VERDICT.findall(answer or "")
    if not found:
        return None
    return "SIM" if found[-1].upper() == "SIM" else "NÃO"


def cited_rules(answer: str) -> list[str]:
    return sorted({"".join(match) for match in _RULE_NUMBER.findall(answer or "")})


def stale_questions(questions: list[dict[str, Any]], chunks: list[dict]) -> list[str]:
    """Perguntas cuja regra mudou de número ou de texto no documento atual."""
    texts = {chunk["rule_number"]: chunk["text"].lower() for chunk in chunks}
    problems = []
    for item in questions:
        absent = [rule for rule in item["regras"] if rule not in texts]
        if absent:
            problems.append(f"{item['pergunta']} (sem a regra {', '.join(absent)})")
        elif not any(item["trecho"].lower() in texts[rule] for rule in item["regras"]):
            problems.append(f"{item['pergunta']} (sem o trecho \"{item['trecho']}\")")
    return problems


def evaluate_question(
    provider: AIProvider, collection: Any, item: dict[str, Any], *, answer: bool = True
) -> Outcome:
    outcome = Outcome(item["pergunta"], item["resposta"], list(item["regras"]))
    warnings: list[str] = []
    outcome.search_query = rewrite_rules_query(
        provider, item["pergunta"], [], [], warnings=warnings
    )
    if warnings:
        outcome.error = " ".join(warnings)
    context = query_rules(
        collection, provider.embed, outcome.search_query, n_results=JUDGE_RULES
    )
    outcome.retrieved = [rule["rule_number"] for rule in context]
    if not answer:
        return outcome
    outcome.answer = "".join(
        generate_judge_ruling(provider, [], context, item["pergunta"] + VERDICT_REQUEST)
    )
    outcome.verdict = read_verdict(outcome.answer)
    outcome.cited = cited_rules(outcome.answer)
    available = set(cited_rules("\n".join(rule["text"] for rule in context)))
    outcome.outside_context = [rule for rule in outcome.cited if rule not in available]
    return outcome


def summarize(outcomes: list[Outcome], *, answered: bool = True) -> dict[str, Any]:
    """Totais; "errors" conta perguntas em que alguma chamada falhou."""
    summary: dict[str, Any] = {
        "questions": len(outcomes),
        "errors": sum(o.error is not None for o in outcomes),
        "rule_found": sum(o.rule_found for o in outcomes),
    }
    if answered:
        summary |= {
            "correct": sum(o.correct for o in outcomes),
            "no_verdict": sum(o.verdict is None for o in outcomes),
            "rule_cited": sum(o.rule_cited for o in outcomes),
            "cited_outside_context": sum(bool(o.outside_context) for o in outcomes),
        }
    return summary


def as_records(outcomes: list[Outcome]) -> list[dict[str, Any]]:
    return [
        {**asdict(o), "rule_found": o.rule_found, "rule_cited": o.rule_cited, "correct": o.correct}
        for o in outcomes
    ]
