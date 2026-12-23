"""Medição do juiz com provedor e índice simulados."""

from __future__ import annotations

import json
from pathlib import Path

from services import judge_eval
from services.judge_eval import (
    cited_rules,
    evaluate_question,
    read_verdict,
    stale_questions,
    summarize,
)

QUESTIONS = json.loads(
    (Path(__file__).resolve().parents[2] / "evals/judge_questions.json").read_text(encoding="utf-8")
)
ITEM = {"pergunta": "P?", "resposta": "NÃO", "regras": ["702.12"], "trecho": "indestructible"}


class FakeProvider:
    def __init__(self, answer):
        self.answer = answer

    def quick_chat(self, system, user):
        return "indestructible"

    def embed(self, texts):
        return [[1.0]]

    def stream_chat(self, system, user):
        yield self.answer


def evaluate(monkeypatch, answer, retrieved=("702.12",)):
    monkeypatch.setattr(
        judge_eval, "query_rules",
        lambda *a, **k: [{"rule_number": n, "text": f"{n}. Texto\n{n}b Sub"} for n in retrieved],
    )
    return evaluate_question(FakeProvider(answer), None, ITEM)


def test_correct_answer(monkeypatch):
    outcome = evaluate(monkeypatch, "Conforme 702.12b.\nVEREDITO: NÃO")
    assert outcome.correct and outcome.rule_found and outcome.rule_cited
    assert outcome.outside_context == []


def test_errors_are_told_apart(monkeypatch):
    outcome = evaluate(monkeypatch, "Ver 702.12b e 999.9.\n**VEREDITO: SIM**", retrieved=("100.1",))
    assert not outcome.correct and not outcome.rule_found and outcome.rule_cited
    assert outcome.outside_context == ["702.12b", "999.9"]
    assert summarize([outcome]) == {
        "questions": 1, "errors": 0, "rule_found": 0, "correct": 0, "no_verdict": 0,
        "rule_cited": 1, "cited_outside_context": 1,
    }


def test_reading_answers():
    assert read_verdict("VEREDITO: SIM\n...\nVeredito: nao") == "NÃO"
    assert read_verdict("talvez") is None
    assert cited_rules("704.5f, regra 100.1. e R$ 1100.50") == ["100.1", "704.5f"]


def test_stale_questions_are_detected():
    good = {"rule_number": "702.12", "text": "702.12. Indestructible"}
    assert stale_questions([ITEM], [good]) == []
    assert stale_questions([ITEM], [{**good, "text": "702.12. Hexproof"}])
    assert stale_questions([ITEM], [])


def test_question_file_is_well_formed():
    assert len(QUESTIONS) >= 20
    for item in QUESTIONS:
        assert set(item) == {"pergunta", "resposta", "regras", "trecho"}
        assert item["resposta"] in ("SIM", "NÃO") and item["regras"]
    assert {q["resposta"] for q in QUESTIONS} == {"SIM", "NÃO"}
