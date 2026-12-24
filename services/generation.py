"""Respostas da IA em segundo plano, uma por conversa.

A tela do Streamlit para o que está fazendo a cada clique. Por isso a geração roda
em uma linha de execução própria e guarda o resultado na conversa salva, que a tela
apenas mostra. Módulo puro: sem Streamlit e sem saber o que está sendo gerado.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Iterable

from . import i18n
from .conversations import (
    Conversation,
    exists,
    load_conversation,
    new_conversation,
    save_conversation,
    unanswered,
    update_conversation,
)

logger = logging.getLogger(__name__)


class GenerationError(Exception):
    """Falha com mensagem pronta para mostrar na conversa."""


class _Deleted(Exception):
    """A conversa foi apagada no meio: não há onde guardar a resposta."""


class Generation:
    """Andamento de uma resposta, lido pela tela enquanto ela é escrita."""

    def __init__(self, conversation_id: str):
        self.conversation_id = conversation_id
        self.doing = i18n.t("Começando...")
        self.draft = ""
        self.is_running = True

    def step(self, doing: str) -> None:
        """Avisa a etapa atual. Para aqui se a conversa foi apagada, e nada mais é cobrado."""
        if not exists(self.conversation_id):
            raise _Deleted
        self.doing = doing

    def show(self, text: str) -> None:
        self.step(self.doing)
        self.draft = text

    def save(self, change: Callable[[Conversation], None]) -> None:
        if not update_conversation(self.conversation_id, change):
            raise _Deleted


# Recebe o andamento e a conversa, com a pergunta por último.
Work = Callable[[Generation, Conversation], None]

_lock = threading.Lock()
_running: dict[str, Generation] = {}


def running(conversation_id: str | None) -> Generation | None:
    with _lock:
        return _running.get(conversation_id or "")


def any_running() -> bool:
    with _lock:
        return bool(_running)


def start(
    conversation_id: str,
    mode: str,
    question: str,
    work: Work,
    *,
    request: dict | None = None,
    opening: Iterable[dict] = (),
) -> bool:
    """Salva a pergunta e começa a responder. False se a conversa já espera uma resposta.

    `request` é o que basta para pedir a mesma coisa de novo depois de uma falha.
    `opening` são as mensagens que já estavam na tela de uma conversa ainda não salva.
    """
    message = {"role": "user", "content": question}
    if request:
        message["request"] = request

    def ask(conversation: Conversation) -> None:
        # A pergunta que falhou dá lugar à nova, para não ficar duplicada.
        if unanswered(conversation.messages):
            conversation.messages.pop()
        conversation.messages.append(message)

    with _lock:
        if conversation_id in _running:
            return False
        if not exists(conversation_id):
            conversation = new_conversation(mode)
            conversation.id = conversation_id
            conversation.messages = list(opening)
            save_conversation(conversation)
        update_conversation(conversation_id, ask)
        _launch(conversation_id, work)
    return True


def complete(conversation_id: str, work: Work) -> bool:
    """Completa uma conversa já respondida, sem pergunta nova."""
    with _lock:
        if conversation_id in _running or not exists(conversation_id):
            return False
        _launch(conversation_id, work)
    return True


def _launch(conversation_id: str, work: Work) -> None:
    generation = _running[conversation_id] = Generation(conversation_id)
    # A resposta sai no idioma de quem pediu, mesmo que a tela mude depois.
    threading.Thread(
        target=_run,
        args=(generation, work, i18n.current()),
        name=f"resposta-{conversation_id}",
        daemon=True,
    ).start()


def _run(generation: Generation, work: Work, language: str) -> None:
    i18n.use(language)
    try:
        conversation = load_conversation(generation.conversation_id)
        if conversation is None:
            return
        work(generation, conversation)
    except _Deleted:
        pass
    except Exception as exc:
        if isinstance(exc, GenerationError):
            problem = str(exc)
        else:
            logger.exception("A geração falhou")
            problem = i18n.t("Algo deu errado: {error}", error=f"{type(exc).__name__}: {exc}")
        _save_failure(generation.conversation_id, problem)
    finally:
        # Só depois de salvar: a tela lê a conversa assim que a geração some daqui.
        with _lock:
            _running.pop(generation.conversation_id, None)
        generation.is_running = False


def _save_failure(conversation_id: str, problem: str) -> None:
    def note(conversation: Conversation) -> None:
        question = unanswered(conversation.messages)
        if question:
            question["error"] = problem

    try:
        update_conversation(conversation_id, note)
    except OSError:
        logger.exception("Não consegui salvar a falha")
