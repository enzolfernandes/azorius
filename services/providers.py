"""Factory de provedores de IA (LLM + embeddings).

Este módulo é o ponto único de injeção de dependência da aplicação: ele traduz
a configuração do .env (ou da UI) em um objeto `AIProvider` concreto
(Gemini, OpenAI ou Claude) com uma interface comum. Os demais services
(`vector_db`, `llm_engine`) recebem esse objeto como parâmetro e nunca sabem
qual provedor está por trás — trocar de provedor é alterar a configuração,
sem tocar em código.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from functools import cached_property
import importlib
import json
import re
import time
from typing import Any

from .config import Settings
from .i18n import mark, t

_TOOLS_TIMED_OUT = mark(
    "Não consegui concluir a consulta de ferramentas a tempo. "
    "Tente novamente com um pacote menor."
)

# Limite de itens por requisição nas APIs de embedding.
EMBED_BATCH_SIZE = 100

# Evita loops infinitos de function calling no Deckbuilder.
MAX_TOOL_ROUNDS = 6

# Teto de buscas na web por resposta: cada uma é cobrada à parte pelo provedor.
MAX_WEB_SEARCHES = 3


_LIBRARIES = {"gemini": "google.genai", "openai": "openai", "claude": "anthropic"}


class ProviderError(Exception):
    """Falha na comunicação com a API do provedor de IA."""


def _api_error(provider: str, exc: Exception) -> ProviderError:
    """Traduz o erro da API; destaca modelo aposentado, que exige atualização."""
    if isinstance(exc, ProviderError):
        return exc
    message = str(exc)
    # OpenAI e Anthropic expõem status_code; google-genai expõe code.
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status == 404:
        return ProviderError(
            t(
                "Modelo indisponível na API {provider}. Ele pode ter sido aposentado: "
                "atualize os modelos em services/providers.py. Detalhe: {message}",
                provider=provider,
                message=message,
            )
        )
    return _provider_error(provider, message)


def _provider_error(provider: str, message: object) -> ProviderError:
    return ProviderError(
        t("Erro na API {provider}: {message}", provider=provider, message=message)
    )


def _embedding_error(provider: str, exc: Exception) -> ProviderError:
    return ProviderError(
        t("Erro ao gerar embeddings ({provider}): {error}", provider=provider, error=exc)
    )


class AIProvider(ABC):
    """Interface comum a todos os provedores de IA.

    Dois papéis de modelo, com exigências opostas:
    - `stream_chat`: o ruling do juiz — usa o modelo mais capaz em raciocínio,
      priorizando qualidade sobre latência.
    - `quick_chat`: tarefas mecânicas (extração de cartas, reescrita de
      consulta) — usa um modelo rápido/barato.
    - `chat_with_tools`: conversa com function calling (Deckbuilder agentic).
    - `stream_research`: resposta com pesquisa na web, só onde `searches_web`.
    """

    searches_web = False

    def __init__(self, api_key: str):
        # A biblioteca do provedor só é carregada no primeiro uso (`_client`): a do
        # Claude chega a levar 10 segundos, e a tela não precisa esperar por ela.
        self._api_key = api_key

    @abstractmethod
    def stream_chat(self, system_prompt: str, user_prompt: str) -> Iterator[str]:
        """Gera o ruling em streaming, com o modelo de raciocínio."""

    @abstractmethod
    def quick_chat(self, system_prompt: str, user_prompt: str) -> str:
        """Resposta curta com o modelo utilitário (rápido e barato)."""

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        """Retorna um vetor de embedding para cada texto da lista."""

    @abstractmethod
    def chat_with_tools(
        self,
        system_prompt: str,
        messages: list[dict],
        tools: list[dict],
        execute_tool: Callable[[str, dict], str],
    ) -> str:
        """Chat com tools: executa tool_calls e devolve o texto final do assistente."""

    def stream_research(
        self, system_prompt: str, user_prompt: str, sources: list[dict]
    ) -> Iterator[str]:
        """Resposta em streaming com pesquisa na web.

        Junta em `sources` as páginas citadas, como {"title", "url"}.
        """
        raise NotImplementedError


class GeminiProvider(AIProvider):
    # Sem pesquisa na web: os termos do Google exigem exibir o widget deles junto.
    RULING_MODEL = "gemini-3.8-flash"
    UTILITY_MODEL = "gemini-3.5-flash-lite"
    EMBED_MODEL = "gemini-embedding-001"
    MAX_EMBED_RETRIES = 8
    DEFAULT_RETRY_DELAY = 60.0

    @cached_property
    def _client(self):
        from google import genai

        return genai.Client(api_key=self._api_key)

    def stream_chat(self, system_prompt: str, user_prompt: str) -> Iterator[str]:
        from google.genai import types

        try:
            stream = self._client.models.generate_content_stream(
                model=self.RULING_MODEL,
                contents=user_prompt,
                config=types.GenerateContentConfig(system_instruction=system_prompt),
            )
            for chunk in stream:
                if chunk.text:
                    yield chunk.text
        except Exception as exc:
            raise _api_error("Gemini", exc) from exc

    def quick_chat(self, system_prompt: str, user_prompt: str) -> str:
        from google.genai import types

        try:
            response = self._client.models.generate_content(
                model=self.UTILITY_MODEL,
                contents=user_prompt,
                # Gemini 3+ ignora (e vai rejeitar) temperature/top_p/top_k.
                config=types.GenerateContentConfig(system_instruction=system_prompt),
            )
            return response.text or ""
        except Exception as exc:
            raise _api_error("Gemini", exc) from exc

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), EMBED_BATCH_SIZE):
            batch = texts[start : start + EMBED_BATCH_SIZE]
            got = self._embed_with_retry(batch)
            if len(got) == len(batch):
                vectors.extend(got)
                continue
            # Alguns modelos de embedding do Gemini ignoram o lote e devolvem
            # um único vetor; nesse caso embedamos item a item.
            for text in batch:
                vectors.extend(self._embed_with_retry([text]))
        return vectors

    def _embed_with_retry(self, contents: list[str]) -> list[list[float]]:
        """Chama embed_content com retry que honra o retryDelay dos erros 429."""
        for attempt in range(self.MAX_EMBED_RETRIES):
            try:
                result = self._client.models.embed_content(
                    model=self.EMBED_MODEL, contents=contents
                )
                return [item.values for item in result.embeddings]
            except Exception as exc:
                message = str(exc)
                is_quota = "429" in message or "RESOURCE_EXHAUSTED" in message
                if not is_quota:
                    raise _embedding_error("Gemini", exc) from exc
                match = re.search(r"retry in ([\d.]+)s", message, re.IGNORECASE)
                delay = float(match.group(1)) + 2.0 if match else self.DEFAULT_RETRY_DELAY
                time.sleep(delay)
        raise ProviderError(
            t(
                "Cota de embeddings do Gemini esgotada mesmo após várias tentativas. "
                "Aguarde alguns minutos e recarregue a página para retomar a ingestão."
            )
        )

    def chat_with_tools(
        self,
        system_prompt: str,
        messages: list[dict],
        tools: list[dict],
        execute_tool: Callable[[str, dict], str],
    ) -> str:
        from google.genai import types

        declarations = []
        for tool in tools:
            declarations.append(
                types.FunctionDeclaration(
                    name=tool["name"],
                    description=tool.get("description", ""),
                    parameters=tool.get("parameters") or {"type": "object", "properties": {}},
                )
            )
        gemini_tools = [types.Tool(function_declarations=declarations)] if declarations else None

        contents: list[types.Content] = []
        for msg in messages:
            role = "model" if msg.get("role") == "assistant" else "user"
            contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=msg.get("content") or "")],
                )
            )

        try:
            for _ in range(MAX_TOOL_ROUNDS):
                response = self._client.models.generate_content(
                    model=self.RULING_MODEL,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        tools=gemini_tools,
                    ),
                )
                candidate = (response.candidates or [None])[0]
                if candidate is None or not candidate.content:
                    return (response.text or "").strip()

                parts = list(candidate.content.parts or [])
                function_calls = [
                    p.function_call for p in parts if getattr(p, "function_call", None)
                ]
                if not function_calls:
                    text_parts = [
                        p.text for p in parts if getattr(p, "text", None)
                    ]
                    if text_parts:
                        return "".join(text_parts).strip()
                    return (response.text or "").strip()

                contents.append(candidate.content)
                result_parts = []
                for call in function_calls:
                    args = dict(call.args or {})
                    result = execute_tool(call.name, args)
                    result_parts.append(
                        types.Part.from_function_response(
                            id=call.id,
                            name=call.name,
                            response={"result": result},
                        )
                    )
                contents.append(types.Content(role="user", parts=result_parts))

            return t(_TOOLS_TIMED_OUT)
        except Exception as exc:
            raise _api_error("Gemini", exc) from exc


class OpenAIProvider(AIProvider):
    # Modelo de raciocínio para o ruling: qualidade acima de latência.
    # Nota: modelos gpt-5+ não aceitam `temperature`; controlamos a
    # profundidade do raciocínio via `reasoning_effort`.
    RULING_MODEL = "gpt-5.5"
    RULING_REASONING_EFFORT = "high"
    UTILITY_MODEL = "gpt-6-luna"
    UTILITY_REASONING_EFFORT = "none"
    RESEARCH_REASONING_EFFORT = "medium"
    EMBED_MODEL = "text-embedding-3-small"
    searches_web = True

    @cached_property
    def _client(self):
        from openai import OpenAI

        return OpenAI(api_key=self._api_key)

    def stream_chat(self, system_prompt: str, user_prompt: str) -> Iterator[str]:
        try:
            stream = self._client.chat.completions.create(
                model=self.RULING_MODEL,
                reasoning_effort=self.RULING_REASONING_EFFORT,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                stream=True,
            )
            for chunk in stream:
                delta = chunk.choices[0].delta.content if chunk.choices else None
                if delta:
                    yield delta
        except Exception as exc:
            raise _api_error("OpenAI", exc) from exc

    def stream_research(
        self, system_prompt: str, user_prompt: str, sources: list[dict]
    ) -> Iterator[str]:
        try:
            # A pesquisa na web só existe na Responses API.
            stream = self._client.responses.create(
                model=self.RULING_MODEL,
                reasoning={"effort": self.RESEARCH_REASONING_EFFORT},
                instructions=system_prompt,
                input=user_prompt,
                tools=[{"type": "web_search"}],
                max_tool_calls=MAX_WEB_SEARCHES,
                store=False,
                stream=True,
            )
            for event in stream:
                if event.type == "response.output_text.delta":
                    yield event.delta
                elif event.type == "response.output_text.annotation.added":
                    note = event.annotation
                    if getattr(note, "type", None) == "url_citation":
                        sources.append({"title": note.title or "", "url": note.url})
                elif event.type == "error":
                    raise _provider_error("OpenAI", event.message)
                elif event.type == "response.failed":
                    detail = getattr(event.response.error, "message", t("sem detalhe"))
                    raise _provider_error("OpenAI", detail)
        except Exception as exc:
            raise _api_error("OpenAI", exc) from exc

    def quick_chat(self, system_prompt: str, user_prompt: str) -> str:
        try:
            response = self._client.chat.completions.create(
                model=self.UTILITY_MODEL,
                reasoning_effort=self.UTILITY_REASONING_EFFORT,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            return response.choices[0].message.content or ""
        except Exception as exc:
            raise _api_error("OpenAI", exc) from exc

    def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            vectors: list[list[float]] = []
            for start in range(0, len(texts), EMBED_BATCH_SIZE):
                batch = texts[start : start + EMBED_BATCH_SIZE]
                response = self._client.embeddings.create(
                    model=self.EMBED_MODEL, input=batch
                )
                vectors.extend(item.embedding for item in response.data)
            return vectors
        except Exception as exc:
            raise _embedding_error("OpenAI", exc) from exc

    def chat_with_tools(
        self,
        system_prompt: str,
        messages: list[dict],
        tools: list[dict],
        execute_tool: Callable[[str, dict], str],
    ) -> str:
        openai_tools = [
            {
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool.get("description", ""),
                    "parameters": tool.get("parameters")
                    or {"type": "object", "properties": {}},
                },
            }
            for tool in tools
        ]
        thread: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            *[
                {"role": m["role"], "content": m.get("content") or ""}
                for m in messages
                if m.get("role") in ("user", "assistant")
            ],
        ]
        try:
            for _ in range(MAX_TOOL_ROUNDS):
                kwargs: dict[str, Any] = {
                    "model": self.RULING_MODEL,
                    "messages": thread,
                    "tools": openai_tools,
                }
                # gpt-5.5: function tools no /v1/chat/completions exigem
                # reasoning_effort="none" (high/medium quebram com 400).
                if self.RULING_MODEL.startswith("gpt-5"):
                    kwargs["reasoning_effort"] = (
                        "none" if openai_tools else self.RULING_REASONING_EFFORT
                    )
                response = self._client.chat.completions.create(**kwargs)
                message = response.choices[0].message
                tool_calls = message.tool_calls or []
                if not tool_calls:
                    return (message.content or "").strip()

                thread.append(
                    {
                        "role": "assistant",
                        "content": message.content or "",
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.function.name,
                                    "arguments": tc.function.arguments or "{}",
                                },
                            }
                            for tc in tool_calls
                        ],
                    }
                )
                for tc in tool_calls:
                    try:
                        args = json.loads(tc.function.arguments or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    if not isinstance(args, dict):
                        args = {}
                    result = execute_tool(tc.function.name, args)
                    thread.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": result,
                        }
                    )

            return t(_TOOLS_TIMED_OUT)
        except Exception as exc:
            raise _api_error("OpenAI", exc) from exc


class ClaudeProvider(AIProvider):
    """Claude (Anthropic) para chat; embeddings locais (MiniLM via Chroma).

    A API da Anthropic não oferece embeddings. Para manter uma única chave
    (`ANTHROPIC_API_KEY`) e um índice Chroma separado (`chroma/claude`), o
    RAG usa a DefaultEmbeddingFunction do ChromaDB.
    """

    RULING_MODEL = "claude-sonnet-5-6"
    UTILITY_MODEL = "claude-haiku-5-5"
    RULING_EFFORT = "high"
    RESEARCH_EFFORT = "medium"
    # O limite inclui o raciocínio do modelo, além da resposta.
    RULING_MAX_TOKENS = 32000
    TOOLS_MAX_TOKENS = 16000
    UTILITY_MAX_TOKENS = 4096
    searches_web = True

    def __init__(self, api_key: str):
        super().__init__(api_key)
        self._embedder = None

    @cached_property
    def _client(self):
        from anthropic import Anthropic

        return Anthropic(api_key=self._api_key)

    @staticmethod
    def _raise_if_refused(response: Any) -> None:
        if response.stop_reason == "refusal":
            raise ProviderError(t("O Claude recusou esta pergunta. Tente reformulá-la."))

    def stream_chat(self, system_prompt: str, user_prompt: str) -> Iterator[str]:
        try:
            with self._client.messages.stream(
                model=self.RULING_MODEL,
                max_tokens=self.RULING_MAX_TOKENS,
                system=system_prompt,
                output_config={"effort": self.RULING_EFFORT},
                messages=[{"role": "user", "content": user_prompt}],
            ) as stream:
                for text in stream.text_stream:
                    if text:
                        yield text
                self._raise_if_refused(stream.get_final_message())
        except Exception as exc:
            raise _api_error("Claude", exc) from exc

    def stream_research(
        self, system_prompt: str, user_prompt: str, sources: list[dict]
    ) -> Iterator[str]:
        thread: list[dict[str, Any]] = [{"role": "user", "content": user_prompt}]
        try:
            for _ in range(MAX_TOOL_ROUNDS):
                with self._client.messages.stream(
                    model=self.RULING_MODEL,
                    max_tokens=self.RULING_MAX_TOKENS,
                    system=system_prompt,
                    output_config={"effort": self.RESEARCH_EFFORT},
                    # Cada busca faz o modelo reler tudo; com cache, a releitura sai a 5% do preço.
                    cache_control={"type": "ephemeral"},
                    tools=[
                        {
                            "type": "web_search_20260318",
                            "name": "web_search",
                            "max_uses": MAX_WEB_SEARCHES,
                            # Busca direta: cada trecho citado volta com a página de origem.
                            "allowed_callers": ["direct"],
                        }
                    ],
                    messages=thread,
                ) as stream:
                    yield from stream.text_stream
                    final = stream.get_final_message()
                self._raise_if_refused(final)
                for block in final.content:
                    for cited in getattr(block, "citations", None) or []:
                        if getattr(cited, "type", None) == "web_search_result_location":
                            sources.append({"title": cited.title or "", "url": cited.url})
                if final.stop_reason != "pause_turn":
                    return
                thread.append({"role": "assistant", "content": final.content})
        except Exception as exc:
            raise _api_error("Claude", exc) from exc

    def quick_chat(self, system_prompt: str, user_prompt: str) -> str:
        try:
            response = self._client.messages.create(
                model=self.UTILITY_MODEL,
                max_tokens=self.UTILITY_MAX_TOKENS,
                thinking={"type": "disabled"},
                output_config={"effort": "low"},
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            )
            self._raise_if_refused(response)
            parts = [
                block.text
                for block in response.content
                if getattr(block, "type", None) == "text" and getattr(block, "text", None)
            ]
            return "".join(parts)
        except Exception as exc:
            raise _api_error("Claude", exc) from exc

    def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            if self._embedder is None:
                from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

                self._embedder = DefaultEmbeddingFunction()
            vectors: list[list[float]] = []
            for start in range(0, len(texts), EMBED_BATCH_SIZE):
                batch = texts[start : start + EMBED_BATCH_SIZE]
                vectors.extend(self._embedder(batch))
            return vectors
        except Exception as exc:
            raise _embedding_error("Claude, local", exc) from exc

    def chat_with_tools(
        self,
        system_prompt: str,
        messages: list[dict],
        tools: list[dict],
        execute_tool: Callable[[str, dict], str],
    ) -> str:
        claude_tools = [
            {
                "name": tool["name"],
                "description": tool.get("description", ""),
                "input_schema": tool.get("parameters")
                or {"type": "object", "properties": {}},
            }
            for tool in tools
        ]
        thread: list[dict[str, Any]] = [
            {"role": m["role"], "content": m.get("content") or ""}
            for m in messages
            if m.get("role") in ("user", "assistant")
        ]
        # Claude exige que a conversa comece com user.
        if not thread or thread[0]["role"] != "user":
            thread.insert(0, {"role": "user", "content": "(início da oficina)"})

        try:
            for _ in range(MAX_TOOL_ROUNDS):
                response = self._client.messages.create(
                    model=self.RULING_MODEL,
                    max_tokens=self.TOOLS_MAX_TOKENS,
                    system=system_prompt,
                    output_config={"effort": self.RULING_EFFORT},
                    tools=claude_tools,
                    messages=thread,
                )
                self._raise_if_refused(response)
                tool_uses = [
                    block
                    for block in response.content
                    if getattr(block, "type", None) == "tool_use"
                ]
                text_parts = [
                    block.text
                    for block in response.content
                    if getattr(block, "type", None) == "text"
                    and getattr(block, "text", None)
                ]
                if response.stop_reason != "tool_use" or not tool_uses:
                    return "".join(text_parts).strip()

                thread.append({"role": "assistant", "content": response.content})
                tool_results = []
                for block in tool_uses:
                    args = dict(getattr(block, "input", None) or {})
                    result = execute_tool(block.name, args)
                    tool_results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result,
                        }
                    )
                thread.append({"role": "user", "content": tool_results})

            return t(_TOOLS_TIMED_OUT)
        except Exception as exc:
            raise _api_error("Claude", exc) from exc


def preload(provider_name: str) -> None:
    """Carrega a biblioteca do provedor, para a primeira pergunta não esperar por ela."""
    importlib.import_module(_LIBRARIES[provider_name])


def get_provider(settings: Settings) -> AIProvider:
    """Factory: instancia o provedor concreto a partir das configurações."""
    if settings.llm_provider == "gemini":
        return GeminiProvider(api_key=settings.api_key)
    if settings.llm_provider == "claude":
        return ClaudeProvider(api_key=settings.api_key)
    return OpenAIProvider(api_key=settings.api_key)
