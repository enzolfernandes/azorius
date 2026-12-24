"""Resposta do juiz para a sala de mesa: as mesmas etapas do Modo Juiz, sem tela."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from .i18n import t
from .llm_engine import extract_card_names_llm, rewrite_rules_query
from .providers import AIProvider
from .research import plan_research, stream_answer
from .scryfall_api import fetch_card_data
from .table_room import Answer, Reply
from .vector_db import JUDGE_RULES, query_rules

CARD_MENTION = re.compile(r"\[\[([^\[\]]+)\]\]")


def make_answer(provider: AIProvider, collection: Any) -> Answer:
    """Prende o provedor (e a chave) do dono da sala à função que responde."""

    def answer(
        author: str, question: str, history: list[dict], show: Callable[[str], None]
    ) -> Reply:
        warnings: list[str] = []
        names = [n.strip() for n in CARD_MENTION.findall(question) if n.strip()]
        if not names:
            names = extract_card_names_llm(provider, question, history, warnings=warnings)

        cards: dict[str, dict] = {}
        missing: list[str] = []
        for name in names:
            card = fetch_card_data(name, question=question)
            if card:
                cards.setdefault(card["name"], card)
            else:
                missing.append(name)
        found = list(cards.values())
        warnings += [
            t("Não consegui conferir as notas oficiais de {name}.", name=c["name"])
            for c in found
            if c["rulings"] is None
        ]

        research = plan_research(provider, question, history, warnings=warnings)
        query = rewrite_rules_query(provider, question, history, found, warnings=warnings)
        rules = query_rules(collection, provider.embed, query, n_results=JUDGE_RULES)
        text = ""
        for chunk in stream_answer(
            provider, found, rules,
            t("{author} pergunta: {question}", author=author, question=question),
            history, missing,
            research, warnings=warnings,
        ):
            text += chunk
            show(text)
        return Reply(
            text,
            cards=[{"name": c["name"], "image_url": c.get("image_url")} for c in found],
            warnings=warnings,
        )

    return answer
