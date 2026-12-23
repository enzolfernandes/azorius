"""Pesquisa do juiz: quando pesquisa, o que manda ao modelo e como mostra as fontes."""

from __future__ import annotations

from types import SimpleNamespace as NS
from unittest.mock import MagicMock

import pytest

from services import research, table_judge
from services.card_preview import popover_ids
from services.llm_engine import SYSTEM_PROMPT
from services.providers import (
    MAX_WEB_SEARCHES,
    ClaudeProvider,
    GeminiProvider,
    OpenAIProvider,
    ProviderError,
)
from ui import blocks, speech

SETS = [
    {"code": "sld", "name": "Secret Lair Drop", "released_at": "2019-12-02"},
    {"code": "fra", "name": "Reality Fracture", "released_at": "2026-10-02"},
]
QUESTION = "Qual é considerada a melhor carta do secret lair de Duna?"
PAGE = {"title": "Dune [Superdrop]\nreview &amp; list", "url": "https://www.site.com/dune"}


def card(name, *, printed_as="", released_at="2026-11-30", rank=None, is_new=False):
    return {
        "name": name, "printed_as": printed_as, "mana_cost": "{1}{W}", "type_line": "Creature",
        "oracle_text": "Vigilance\nTraining", "released_at": released_at, "rank": rank,
        "is_new": is_new,
    }


DUNE = [
    card("Paul Atreides, Ducal Heir", is_new=True),
    card("Blackblade Reforged", printed_as="Crysknife", rank=367),
    card("Balefire Dragon", released_at="2026-11-13"),
]


class FakeProvider:
    searches_web = True

    def __init__(self, route="{}", *, broken=None, chunks=("Planinauta, a Crysknife.",)):
        self.route, self.broken, self.chunks = route, broken, chunks
        self.calls = []

    def quick_chat(self, system, user):
        if system == research.ROUTER_PROMPT:
            self.router_input = user
            return self.route
        return '{"cards": []}'

    def embed(self, texts):
        return [[0.0]]

    def stream_chat(self, system, user):
        self.calls.append(("regras", system, user))
        yield "Planinauta, sem web."

    def stream_research(self, system, user, sources):
        self.calls.append(("web", system, user))
        if self.broken == "antes":
            raise ProviderError("web search is not enabled")
        yield from self.chunks
        if self.broken == "depois":
            raise ProviderError("caiu")
        sources += [PAGE, PAGE, {"title": "x", "url": "javascript:alert(1)"}]


@pytest.fixture(autouse=True)
def scryfall(monkeypatch):
    monkeypatch.setattr(research, "list_sets", lambda: SETS)
    monkeypatch.setattr(research, "fetch_set_cards", lambda code: (DUNE, 3026))


def ask(provider, question=QUESTION):
    notes = []
    plan = research.plan_research(provider, question, [], warnings=notes)
    text = "".join(
        research.stream_answer(provider, [], [], question, [], [], plan, warnings=notes)
    )
    return text, notes


def test_recent_set_goes_to_the_judge_with_cards_and_sources():
    provider = FakeProvider('{"pesquisar": true, "colecoes": ["SLD", "inventada"]}')
    text, notes = ask(provider)
    [(kind, system, prompt)] = provider.calls
    assert kind == "web" and system.startswith(SYSTEM_PROMPT) and "web_search" in system
    assert "fra: Reality Fracture (2026)" in provider.router_input
    assert "Lançadas em 2026-11-30:" in prompt and "Lançadas em 2026-11-13:" in prompt
    assert "Lista INCOMPLETA: só as 3 mais recentes, de 3026." in prompt
    assert "- Blackblade Reforged (impressa como Crysknife) [Commander nº 367]\n" in prompt
    assert "Paul Atreides, Ducal Heir — {1}{W} Creature. Vigilance / Training" in prompt
    assert text == (
        "Planinauta, a Crysknife.\n\nFontes da web:\n"
        "- [Dune Superdrop review & list](https://www.site.com/dune)"
    )
    assert not notes


@pytest.mark.parametrize("route", ['{"pesquisar": false, "colecoes": []}', "não sei", "{quebrado}"])
def test_rules_question_never_reaches_the_web(route):
    """O prompt das regras fica idêntico ao medido."""
    provider = FakeProvider(route)
    ask(provider, "Bloqueei com a Wall of Omens. Tomo dano?")
    [(kind, system, prompt)] = provider.calls
    assert kind == "regras" and system == SYSTEM_PROMPT and "Scryfall)\n###" not in prompt


def test_web_failure_answers_without_it_and_warns():
    provider = FakeProvider('{"pesquisar": true}', broken="antes")
    text, notes = ask(provider)
    assert text == "Planinauta, sem web." and "A pesquisa na web falhou" in notes[0]
    assert "NÃO tem pesquisa na web" in provider.calls[-1][1]


def test_failure_mid_answer_does_not_glue_two_answers():
    with pytest.raises(ProviderError, match="caiu"):
        ask(FakeProvider('{"pesquisar": true}', broken="depois"))


def test_provider_without_web_still_gets_the_card_list():
    provider = FakeProvider('{"pesquisar": true, "colecoes": ["sld"]}')
    provider.searches_web = False
    ask(provider)
    [(kind, system, prompt)] = provider.calls
    assert kind == "regras" and "NÃO tem pesquisa na web" in system and "Crysknife" in prompt


def test_missing_card_list_is_warned(monkeypatch):
    monkeypatch.setattr(research, "fetch_set_cards", lambda code: None)
    text, notes = ask(FakeProvider('{"pesquisar": false, "colecoes": ["sld"]}'))
    assert "Secret Lair Drop" in notes[0] and text


def test_table_judge_researches_too(monkeypatch):
    monkeypatch.setattr(table_judge, "query_rules", lambda *a, **k: [])
    provider = FakeProvider('{"pesquisar": true, "colecoes": ["sld"]}')
    shown = []
    reply = table_judge.make_answer(provider, None)("Ana", QUESTION, [], shown.append)
    assert "Fontes da web:" in reply.text and shown[-1] == reply.text


def test_sources_are_links_with_the_site_in_sight_and_are_not_read_aloud():
    answer = f"Planinauta, a Crysknife.\n\nMotivo.{research._format_sources([PAGE])}"
    html = blocks.judge_answer(answer, [], {}, popover_ids("t"))
    assert 'href="https://www.site.com/dune"' in html and "</a> (site.com)" in html
    assert speech.spoken(answer) == "Planinauta, a Crysknife.\nMotivo."
    forged = blocks.judge_answer("Oi.\n\n[clique](javascript:alert(1))", [], {}, popover_ids("t"))
    assert "<a " not in forged


# Contrato com as APIs, com clientes falsos ---------------------------------


def _claude_turn(text, stop_reason, citations=()):
    stream = MagicMock()
    stream.__enter__.return_value = stream
    stream.text_stream = iter([text])
    stream.get_final_message.return_value = NS(
        stop_reason=stop_reason,
        content=[NS(type="server_tool_use"), NS(type="text", text=text, citations=list(citations))],
    )
    return stream


def test_claude_searches_directly_with_a_cap_and_resumes_a_pause():
    provider = ClaudeProvider(api_key="x")
    provider._client = MagicMock()
    cited = NS(type="web_search_result_location", title="Dune", url="https://a.com")
    provider._client.messages.stream.side_effect = [
        _claude_turn("um ", "pause_turn"), _claude_turn("dois", "end_turn", [cited]),
    ]
    sources = []
    assert "".join(provider.stream_research("s", "u", sources)) == "um dois"
    assert sources == [{"title": "Dune", "url": "https://a.com"}]
    first, second = provider._client.messages.stream.call_args_list
    [tool] = first.kwargs["tools"]
    assert tool["max_uses"] == MAX_WEB_SEARCHES and tool["allowed_callers"] == ["direct"]
    assert [m["role"] for m in second.kwargs["messages"]] == ["user", "assistant"]


def test_openai_searches_through_the_responses_api():
    provider = OpenAIProvider(api_key="x")
    provider._client = MagicMock()
    note = NS(type="url_citation", title="Dune", url="https://a.com")
    provider._client.responses.create.return_value = [
        NS(type="response.created"),
        NS(type="response.output_text.delta", delta="oi"),
        NS(type="response.output_text.annotation.added", annotation=note),
    ]
    sources = []
    assert "".join(provider.stream_research("s", "u", sources)) == "oi"
    assert sources == [{"title": "Dune", "url": "https://a.com"}]
    assert provider._client.responses.create.call_args.kwargs["max_tool_calls"] == MAX_WEB_SEARCHES
    provider._client.responses.create.return_value = [NS(type="error", message="sem saldo")]
    with pytest.raises(ProviderError, match="sem saldo"):
        list(provider.stream_research("s", "u", []))


def test_only_gemini_goes_without_web():
    assert ClaudeProvider.searches_web and OpenAIProvider.searches_web
    assert not GeminiProvider.searches_web
