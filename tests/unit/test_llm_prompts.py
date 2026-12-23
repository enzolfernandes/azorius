"""Instruções enviadas à IA: o tom é um só e o formato é o que o app sabe ler."""

from __future__ import annotations

import re

import pytest

from services import llm_engine
from services.decklist_parse import parse_decklist_text
from ui.blocks import split_verdict

PROMPTS = {
    "juiz": llm_engine.SYSTEM_PROMPT,
    "deck": llm_engine.DECKBUILDER_SYSTEM_PROMPT,
    "melhoria": llm_engine.DECKBUILDER_UPGRADE_SYSTEM_PROMPT,
}


@pytest.mark.parametrize("name", PROMPTS)
def test_every_mode_gets_the_same_answer_style(name):
    assert llm_engine.RESPONSE_STYLE in PROMPTS[name]


def test_judge_examples_fit_the_verdict_shown_on_screen():
    examples = re.findall(r'"(Planinauta, [^"]{5,})"', llm_engine.SYSTEM_PROMPT)
    assert [split_verdict(example)[0] for example in examples] == ["Não", "Sim"]
    assert all(split_verdict(example)[1] for example in examples)


def test_deck_answer_in_the_requested_order_is_read_as_a_list():
    parsed = parse_decklist_text(
        "⚠️ Três wipes a mais atrasam seu plano.\n\n# Cortes\n1x Wrath of God\n\n"
        "# Entradas\n1x Sol Ring\n\n- Acelera o comandante.\n\n1. Diga o orçamento."
    )
    assert [(b.title, b.cards) for b in parsed.blocks] == [
        ("Cortes", [(1, "Wrath of God")]),
        ("Entradas", [(1, "Sol Ring")]),
    ]
    assert "atrasam" in parsed.prose_before and "orçamento" in parsed.prose_after
