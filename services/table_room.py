"""Sala do juiz de mesa: um chat único para todos, com limites de gasto.

Módulo puro: sem Streamlit e sem LLM. Quem responde é a função `answer`
recebida ao abrir a sala. A sala vive na memória; `record` guarda a conversa.
"""

from __future__ import annotations

import copy
import json
import logging
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from . import i18n
from .i18n import t

logger = logging.getLogger(__name__)

# Sem I e O, que se confundem com 1 e 0.
CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"
CODE_LENGTH = 4

MAX_PEOPLE = 12
MAX_WAITING = 3
MAX_QUESTION_CHARS = 600
MAX_NAME_CHARS = 24
# Sem sinal da pessoa por este tempo, o nome dela fica livre.
PRESENCE_SECONDS = 15

# Códigos errados. O limite por endereço é folgado porque uma mesa no mesmo Wi-Fi
# aparece como um endereço só; o total vale para a vida da sala e barra quem
# troca de endereço: 100 chutes acertam 1 vez em cada 3.300.
ATTEMPT_WINDOW = 10 * 60
MAX_FAILURES_PER_ADDRESS = 10
MAX_FAILURES_TOTAL = 100

# Soma de todas as salas do dia.
DAILY_QUESTIONS = 100

# Nomes que fariam alguém passar pelo juiz.
_RESERVED_NAMES = {
    "juiz", "o juiz", "judge", "the judge", "azorius", "assistant", "ai", "user", "human"
}

WAITING = "waiting"
ANSWERING = "answering"
DONE = "done"
FAILED = "failed"


class RoomError(Exception):
    """Recusa com mensagem pronta para mostrar a quem pediu."""


class RoomClosed(Exception):
    """A sala fechou no meio de uma resposta."""


@dataclass
class Reply:
    text: str
    cards: list[dict] = field(default_factory=list)
    # Avisos com detalhe técnico: só para o dono da sala.
    warnings: list[str] = field(default_factory=list)


# (quem perguntou, pergunta, conversa anterior, aviso de texto parcial) -> resposta
Answer = Callable[[str, str, list[dict], Callable[[str], None]], Reply]


@dataclass
class Exchange:
    """Uma pergunta e a resposta do juiz."""

    id: int
    author: str
    question: str
    status: str = WAITING
    answer: str = ""
    cards: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    # Idioma de quem perguntou: o juiz responde nele.
    lang: str = i18n.DEFAULT


@dataclass
class _Person:
    name: str
    is_host: bool
    seen_at: float


def clean_name(raw: str) -> str:
    name = " ".join("".join(c if c.isprintable() else " " for c in raw).split())
    if not any(c.isalnum() for c in name):
        raise RoomError(t("Diga seu nome para entrar."))
    if len(name) > MAX_NAME_CHARS:
        raise RoomError(t("Use um nome de até {count} letras.", count=MAX_NAME_CHARS))
    if name.casefold() in _RESERVED_NAMES:
        raise RoomError(t("Esse nome é reservado. Escolha outro."))
    return name


class DailyLimit:
    """Teto de perguntas por dia, guardado em disco para valer entre salas."""

    def __init__(
        self, path: Path, limit: int = DAILY_QUESTIONS, today: Callable[[], date] = date.today
    ):
        self._path = path
        self._limit = limit
        self._today = today

    def _used(self) -> int:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            return int(data["perguntas"]) if data["dia"] == self._today().isoformat() else 0
        except (OSError, ValueError, KeyError, TypeError):
            return 0

    def take(self) -> bool:
        """Conta mais uma pergunta; False se o dia já acabou."""
        used = self._used()
        if used >= self._limit:
            return False
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(
            json.dumps({"dia": self._today().isoformat(), "perguntas": used + 1}),
            encoding="utf-8",
        )
        return True


class Room:
    def __init__(
        self,
        answer: Answer,
        *,
        host_name: str,
        question_limit: int,
        hours: float,
        daily: DailyLimit,
        clock: Callable[[], float] = time.time,
        record: Callable[[list[Exchange]], None] | None = None,
    ):
        self.code = "".join(secrets.choice(CODE_LETTERS) for _ in range(CODE_LENGTH))
        self.host_name = clean_name(host_name)
        self.question_limit = question_limit
        self._answer = answer
        self._daily = daily
        self._clock = clock
        self.record = record
        self._record_lock = threading.Lock()
        self.expires_at = clock() + hours * 3600
        self._closed = False
        self._lock = threading.RLock()
        self._exchanges: list[Exchange] = []
        self._people: dict[str, _Person] = {}
        self._failures: list[tuple[float, str]] = []
        self._working = False

    @property
    def is_open(self) -> bool:
        return not self._closed and self._clock() < self.expires_at

    def close(self) -> None:
        self._closed = True

    # Pessoas ---------------------------------------------------------------

    def _present(self) -> dict[str, _Person]:
        limit = self._clock() - PRESENCE_SECONDS
        return {token: p for token, p in self._people.items() if p.seen_at >= limit}

    def enter(self, code: str, name: str, *, token: str, address: str) -> None:
        """Confere o código e põe a pessoa na sala."""
        with self._lock:
            recent = self._clock() - ATTEMPT_WINDOW
            mine = sum(who == address and at > recent for at, who in self._failures)
            if len(self._failures) >= MAX_FAILURES_TOTAL:
                raise RoomError(t("A entrada foi trancada por excesso de códigos errados."))
            if mine >= MAX_FAILURES_PER_ADDRESS:
                raise RoomError(t("Muitas tentativas com código errado. Espere 10 minutos."))
            if not self.is_open or code.strip().upper() != self.code:
                self._failures.append((self._clock(), address))
                raise RoomError(t("Código errado, ou a sala já fechou."))
            name = clean_name(name)
            others = {
                p.name.casefold()
                for other, p in self._present().items()
                if other != token and not p.is_host
            }
            if name.casefold() in others | {self.host_name.casefold()}:
                raise RoomError(
                    t(
                        "Já tem {name} na sala. Se for você voltando, espere "
                        "{seconds} segundos; se não, use outro nome.",
                        name=name,
                        seconds=PRESENCE_SECONDS,
                    )
                )
            if len(others) >= MAX_PEOPLE:
                raise RoomError(t("A sala está cheia."))
            self._people[token] = _Person(name, False, self._clock())

    def join_as_host(self, token: str) -> None:
        with self._lock:
            self._people[token] = _Person(self.host_name, True, self._clock())

    @property
    def is_locked(self) -> bool:
        return len(self._failures) >= MAX_FAILURES_TOTAL

    def knows(self, token: str) -> bool:
        """A pessoa já entrou nesta sala com o código."""
        with self._lock:
            return token in self._people

    def touch(self, token: str) -> bool:
        """Marca presença; False se a pessoa não entrou nesta sala."""
        with self._lock:
            person = self._people.get(token)
            if person is None:
                return False
            person.seen_at = self._clock()
            return True

    def name_of(self, token: str) -> str:
        with self._lock:
            person = self._people.get(token)
            return person.name if person else ""

    def people(self) -> list[str]:
        """Nomes de quem está com a sala aberta agora, sem repetir."""
        with self._lock:
            return list(dict.fromkeys(p.name for p in self._present().values()))

    # Conversa --------------------------------------------------------------

    @property
    def questions_left(self) -> int:
        with self._lock:
            return max(0, self.question_limit - len(self._exchanges))

    def exchanges(self) -> list[Exchange]:
        with self._lock:
            return copy.deepcopy(self._exchanges)

    @property
    def is_answering(self) -> bool:
        with self._lock:
            return any(e.status in (WAITING, ANSWERING) for e in self._exchanges)

    def _save(self) -> None:
        if self.record is None:
            return
        # Uma gravação por vez, para uma versão velha não cobrir a nova.
        with self._record_lock:
            try:
                self.record(self.exchanges())
            except OSError:
                logger.exception("Não consegui salvar a conversa da sala")

    def ask(self, token: str, question: str) -> None:
        """Coloca a pergunta na conversa; o juiz responde uma por vez, em ordem."""
        question = question.strip()
        if not question:
            raise RoomError(t("Escreva a pergunta."))
        if len(question) > MAX_QUESTION_CHARS:
            raise RoomError(
                t("Pergunta longa demais: o limite é {count} letras.", count=MAX_QUESTION_CHARS)
            )
        with self._lock:
            person = self._people.get(token)
            if person is None or not self.is_open:
                raise RoomError(t("A sala já fechou."))
            if not self.questions_left:
                raise RoomError(t("As perguntas desta sala acabaram."))
            if sum(e.status == WAITING for e in self._exchanges) >= MAX_WAITING:
                raise RoomError(
                    t("Já há perguntas na fila. Espere o juiz responder e mande de novo.")
                )
            if not self._daily.take():
                raise RoomError(t("O limite de perguntas de hoje acabou."))
            self._exchanges.append(
                Exchange(
                    id=len(self._exchanges),
                    author=person.name,
                    question=question,
                    lang=i18n.current(),
                )
            )
            if not self._working:
                self._working = True
                threading.Thread(target=self._work, name="juiz-de-mesa", daemon=True).start()
        self._save()

    def _next_waiting(self) -> Exchange | None:
        with self._lock:
            waiting = [e for e in self._exchanges if e.status == WAITING]
            if not waiting or not self.is_open:
                self._working = False
                return None
            waiting[0].status = ANSWERING
            return waiting[0]

    def _history(self) -> list[dict]:
        with self._lock:
            done = [e for e in self._exchanges if e.status == DONE]
            return [
                message
                for e in done
                for message in (
                    {"role": "user", "content": f"{e.author}: {e.question}"},
                    {"role": "assistant", "content": e.answer},
                )
            ]

    def _work(self) -> None:
        while exchange := self._next_waiting():

            def show(text: str, exchange: Exchange = exchange) -> None:
                if self._closed:
                    raise RoomClosed
                with self._lock:
                    exchange.answer = text

            i18n.use(exchange.lang)
            try:
                reply = self._answer(exchange.author, exchange.question, self._history(), show)
                if not reply.text.strip():
                    raise ValueError(t("A IA devolveu uma resposta vazia."))
            except Exception as exc:  # a fila continua mesmo se uma resposta falhar
                with self._lock:
                    exchange.status = FAILED
                    exchange.warnings = [f"{type(exc).__name__}: {exc}"]
                self._save()
                continue
            with self._lock:
                exchange.answer = reply.text
                exchange.cards = reply.cards
                exchange.warnings = reply.warnings
                exchange.status = DONE
            self._save()
