"""Contrato das chamadas aos provedores, com clientes falsos (sem rede)."""

from __future__ import annotations

from types import SimpleNamespace as NS
from unittest.mock import MagicMock

import pytest

from services.config import Settings
from services.llm_engine import extract_card_names_llm, rewrite_rules_query
from services.providers import (
    ClaudeProvider,
    GeminiProvider,
    OpenAIProvider,
    ProviderError,
    get_provider,
)

RETIRED = {
    "claude-sonnet-4-5",
    "gemini-2.0-flash",
    "gemini-2.5-flash",
    "gpt-4.1-mini",
}


@pytest.mark.parametrize("cls", [ClaudeProvider, GeminiProvider, OpenAIProvider])
def test_no_retired_models(cls):
    assert not {cls.RULING_MODEL, cls.UTILITY_MODEL} & RETIRED


def _claude(response) -> tuple[ClaudeProvider, MagicMock]:
    provider = ClaudeProvider(api_key="x")
    provider._client = MagicMock()
    provider._client.messages.create.return_value = response
    return provider, provider._client.messages.create


def test_claude_quick_chat_sends_no_sampling_params():
    provider, create = _claude(
        NS(stop_reason="end_turn", content=[NS(type="text", text="ok")])
    )
    assert provider.quick_chat("s", "u") == "ok"
    assert "temperature" not in create.call_args.kwargs


def test_claude_refusal_becomes_error():
    provider, _ = _claude(NS(stop_reason="refusal", content=[]))
    with pytest.raises(ProviderError, match="recusou"):
        provider.quick_chat("s", "u")


def test_openai_quick_chat_disables_reasoning():
    provider = OpenAIProvider(api_key="x")
    provider._client = MagicMock()
    provider._client.chat.completions.create.return_value = NS(
        choices=[NS(message=NS(content="ok"))]
    )
    assert provider.quick_chat("s", "u") == "ok"
    kwargs = provider._client.chat.completions.create.call_args.kwargs
    assert kwargs["reasoning_effort"] == "none"
    assert "temperature" not in kwargs


def test_gemini_tool_response_echoes_call_id():
    from google.genai import types

    call = types.Content(
        role="model",
        parts=[types.Part(function_call=types.FunctionCall(id="c1", name="f", args={}))],
    )
    final = types.Content(role="model", parts=[types.Part(text="pronto")])
    provider = GeminiProvider(api_key="x")
    provider._client = MagicMock()
    provider._client.models.generate_content.side_effect = [
        NS(candidates=[NS(content=call)], text=None),
        NS(candidates=[NS(content=final)], text="pronto"),
    ]
    tools = [{"name": "f", "description": "", "parameters": {"type": "object", "properties": {}}}]
    answer = provider.chat_with_tools(
        "s", [{"role": "user", "content": "oi"}], tools, lambda n, a: "{}"
    )
    assert answer == "pronto"
    contents = provider._client.models.generate_content.call_args.kwargs["contents"]
    assert contents[-1].parts[0].function_response.id == "c1"


def test_missing_model_error_says_what_to_do():
    provider, create = _claude(None)
    error = Exception("model: foo")
    error.status_code = 404
    create.side_effect = error
    with pytest.raises(ProviderError, match="aposentado"):
        provider.quick_chat("s", "u")


def test_auxiliary_failures_are_reported():
    provider = MagicMock()
    provider.quick_chat.side_effect = ProviderError("fora do ar")
    warnings: list[str] = []
    assert extract_card_names_llm(provider, "bolt?", warnings=warnings) == []
    assert rewrite_rules_query(provider, "bolt?", warnings=warnings) == "bolt?"
    assert len(warnings) == 2


def test_tokenizers_version_works_with_chromadb():
    """O chromadb chama estes métodos nos embeddings locais usados com o Claude."""
    from tokenizers import Tokenizer

    assert hasattr(Tokenizer, "enable_truncation") and hasattr(Tokenizer, "enable_padding")


@pytest.mark.parametrize("name", ["gemini", "openai", "claude"])
def test_opening_the_app_does_not_load_the_provider_library(name):
    provider = get_provider(Settings(llm_provider=name, api_key="chave"))
    assert "_client" not in vars(provider)
