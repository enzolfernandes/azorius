"""Persistência local de conversas (Juiz, Decks e Mesa).

Armazena JSON em `data/conversations/`. Módulo puro — a UI só orquestra.
"""

from __future__ import annotations

import json
import threading
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

from services.config import DATA_DIR
from services.i18n import mark, t

CONVERSATIONS_DIR = DATA_DIR / "conversations"

MODE_JUDGE = "judge"
MODE_DECKBUILDER = "deckbuilder"
MODE_TABLE = "table"

# Fica gravado assim no arquivo; a lista mostra no idioma de quem olha.
UNTITLED = mark("Nova conversa")
_NAMELESS = mark("Conversa")

# A tela e as gerações em segundo plano mexem nos mesmos arquivos.
_lock = threading.RLock()


@dataclass
class Conversation:
    id: str
    mode: str
    title: str
    messages: list[dict] = field(default_factory=list)
    card_history: list[dict] = field(default_factory=list)
    assembled_deck: list[dict] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_dir() -> Path:
    CONVERSATIONS_DIR.mkdir(parents=True, exist_ok=True)
    return CONVERSATIONS_DIR


def _path_for(conversation_id: str) -> Path:
    return ensure_dir() / f"{conversation_id}.json"


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def new_conversation(mode: str, title: str = UNTITLED) -> Conversation:
    now = _now_iso()
    return Conversation(
        id=new_id(),
        mode=mode,
        title=title[:80] or UNTITLED,
        messages=[],
        card_history=[],
        assembled_deck=[],
        created_at=now,
        updated_at=now,
    )


def save_conversation(conversation: Conversation) -> Path:
    conversation.updated_at = _now_iso()
    return _write(conversation)


def update_conversation(conversation_id: str, change: Callable[[Conversation], None]) -> bool:
    """Lê, muda e salva sem que outra gravação entre no meio. False se ela foi apagada.

    O título acompanha a primeira pergunta até a pessoa escolher outro nome.
    """
    with _lock:
        conversation = load_conversation(conversation_id)
        if conversation is None:
            return False
        automatic = conversation.title == title_from_messages(conversation.messages, UNTITLED)
        change(conversation)
        if automatic:
            conversation.title = title_from_messages(conversation.messages, UNTITLED)
        save_conversation(conversation)
        return True


def rename_conversation(conversation_id: str, title: str) -> None:
    """Troca o nome sem mudar a data, para a conversa não pular para o topo da lista."""
    title = " ".join(title.split())[:80]
    with _lock:
        conversation = load_conversation(conversation_id)
        if conversation and title:
            conversation.title = title
            _write(conversation)


def _write(conversation: Conversation) -> Path:
    path = _path_for(conversation.id)
    text = json.dumps(conversation.to_dict(), ensure_ascii=False, indent=2)
    with _lock:
        path.write_text(text, encoding="utf-8")
    return path


def exists(conversation_id: str) -> bool:
    return _path_for(conversation_id).is_file()


def unanswered(messages: list[dict]) -> dict | None:
    """A última pergunta, se ainda não tem resposta."""
    return messages[-1] if messages and messages[-1].get("role") == "user" else None


def load_conversation(conversation_id: str) -> Conversation | None:
    path = _path_for(conversation_id)
    if not path.is_file():
        return None
    try:
        with _lock:
            data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    raw_cards = data.get("card_history") or []
    cards: list[dict] = [c for c in raw_cards if isinstance(c, dict) and c.get("name")]
    raw_deck = data.get("assembled_deck") or []
    deck: list[dict] = [
        e
        for e in raw_deck
        if isinstance(e, dict) and e.get("name") and int(e.get("qty") or 0) > 0
    ]
    return Conversation(
        id=data.get("id", conversation_id),
        mode=data.get("mode", MODE_JUDGE),
        title=data.get("title", _NAMELESS),
        messages=list(data.get("messages") or []),
        card_history=cards,
        assembled_deck=deck,
        created_at=data.get("created_at", ""),
        updated_at=data.get("updated_at", ""),
    )


def list_conversations(mode: str | None = None) -> list[Conversation]:
    ensure_dir()
    items: list[Conversation] = []
    for path in CONVERSATIONS_DIR.glob("*.json"):
        conv = load_conversation(path.stem)
        if conv is None:
            continue
        if mode and conv.mode != mode:
            continue
        items.append(conv)
    items.sort(key=lambda c: c.updated_at or c.created_at, reverse=True)
    return items


def mentions(conversation: Conversation, query: str | None) -> bool:
    """A busca olha o nome e as mensagens."""
    texts = [conversation.title, *(str(m.get("content") or "") for m in conversation.messages)]
    return (query or "").strip().casefold() in "\n".join(texts).casefold()


def age_label(updated_at: str, today: date | None = None) -> str:
    """Grupo da conversa na lista, pela data do computador."""
    try:
        day = datetime.fromisoformat(updated_at).astimezone().date()
    except ValueError:
        return t("Mais antigas")
    days = ((today or date.today()) - day).days
    if days <= 0:
        return t("Hoje")
    if days == 1:
        return t("Ontem")
    if days <= 7:
        return t("Últimos 7 dias")
    return t("Últimos 30 dias") if days <= 30 else t("Mais antigas")


def delete_conversation(conversation_id: str) -> bool:
    path = _path_for(conversation_id)
    with _lock:
        if not path.is_file():
            return False
        path.unlink()
    return True


def shown_title(conversation: Conversation) -> str:
    """Título para a tela: só o que o app deu é traduzido, não o que a pessoa escreveu."""
    title = conversation.title or _NAMELESS
    return t(title) if title in (UNTITLED, _NAMELESS) else title


def title_from_messages(messages: list[dict], fallback: str = _NAMELESS) -> str:
    for msg in messages:
        if msg.get("role") == "user" and msg.get("content"):
            text = str(msg["content"]).strip().replace("\n", " ")
            return (text[:60] + "…") if len(text) > 60 else text or fallback
    return fallback
