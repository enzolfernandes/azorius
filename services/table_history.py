"""Conversa da Mesa guardada no histórico do dono. Módulo puro: sem Streamlit."""

from __future__ import annotations

from .conversations import (
    MODE_TABLE,
    Conversation,
    new_conversation,
    save_conversation,
    update_conversation,
)
from .i18n import DEFAULT
from .table_room import DONE, FAILED, Exchange, Room


class Recorder:
    """Salva a sala a cada pergunta e a cada resposta."""

    def __init__(self, host_name: str):
        self._host_name = host_name
        self._conversation = new_conversation(MODE_TABLE)
        self.conversation_id = self._conversation.id
        self._created = False

    def __call__(self, exchanges: list[Exchange]) -> None:
        def write(saved: Conversation) -> None:
            saved.messages = [m for e in exchanges for m in self._messages(e)]
            cards = {c["name"]: c for e in exchanges for c in e.cards}
            saved.card_history = list(cards.values())

        if not self._created:
            save_conversation(self._conversation)
            self._created = True
        # Se o dono apagou a conversa com a sala aberta, ela não volta.
        update_conversation(self.conversation_id, write)

    def _messages(self, exchange: Exchange) -> list[dict]:
        question = {
            "role": "user",
            "content": exchange.question,
            "author": exchange.author,
            "host": exchange.author == self._host_name,
        }
        if exchange.status != DONE:
            return [question]
        answer = {"role": "assistant", "content": exchange.answer, "cards": exchange.cards}
        if exchange.warnings:
            answer["notes"] = exchange.warnings
        if exchange.lang != DEFAULT:
            answer["lang"] = exchange.lang
        return [question, answer]


def conversation_of(room: Room | None) -> str | None:
    """A conversa salva de uma sala ainda aberta."""
    if room is None or not room.is_open:
        return None
    return getattr(room.record, "conversation_id", None)


def saved_exchanges(conversation: Conversation) -> list[Exchange]:
    """Perguntas e respostas de uma sala encerrada; a que ficou sem resposta vem como falha."""
    exchanges: list[Exchange] = []
    for message in conversation.messages:
        if message.get("role") == "user":
            exchanges.append(
                Exchange(
                    id=len(exchanges),
                    author=message.get("author") or "",
                    question=message["content"],
                    status=FAILED,
                )
            )
        elif exchanges:
            last = exchanges[-1]
            last.status = DONE
            last.answer = message["content"]
            last.cards = message.get("cards") or []
            last.warnings = message.get("notes") or []
            last.lang = message.get("lang") or DEFAULT
    return exchanges


def host_of(conversation: Conversation) -> str:
    return next((m["author"] for m in conversation.messages if m.get("host")), "")
