"""Regras da sala: código, nomes, fila, limites e fechamento."""

from __future__ import annotations

import threading
import time
from datetime import date

import pytest

from services import table_room
from services.table_room import DONE, FAILED, WAITING, DailyLimit, Reply, Room, RoomError


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


class Judge:
    """Responde só quando o teste libera; registra o que recebeu."""

    def __init__(self):
        self.gate = threading.Semaphore(0)
        self.calls = []
        self.running = 0
        self.most_at_once = 0

    def __call__(self, author, question, history, show):
        self.running += 1
        self.most_at_once = max(self.most_at_once, self.running)
        self.calls.append((author, question, history))
        try:
            assert self.gate.acquire(timeout=5)
            show("parcial")
            if question == "quebra":
                raise RuntimeError("Incorrect API key provided: sk-abc")
            return Reply(f"R: {question}")
        finally:
            self.running -= 1


@pytest.fixture
def judge():
    return Judge()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def make_room(judge, clock, tmp_path):
    def make(**kwargs):
        options = {"host_name": "Enzo", "question_limit": 10, "hours": 2} | kwargs
        daily = options.pop("daily", DailyLimit(tmp_path / "uso.json"))
        return Room(judge, clock=clock, daily=daily, **options)

    return make


@pytest.fixture
def room(make_room):
    return make_room()


def enter(room, name, token=None, address="a"):
    room.enter(room.code, name, token=token or name, address=address)


def wrong_code(room):
    return "AAAA" if room.code != "AAAA" else "BBBB"


def wait_for(condition):
    deadline = time.time() + 5
    while not condition():
        assert time.time() < deadline
        time.sleep(0.005)


def test_code_has_four_clear_letters(room):
    assert len(room.code) == 4 and set(room.code) <= set(table_room.CODE_LETTERS)


def test_everyone_sees_the_same_chat_answered_in_order(room, judge):
    enter(room, "Ana")
    enter(room, "Beto")
    room.ask("Ana", "primeira")
    room.ask("Beto", "segunda")
    wait_for(lambda: judge.calls)
    assert [e.status for e in room.exchanges()][1] == WAITING
    judge.gate.release(2)
    wait_for(lambda: all(e.status == DONE for e in room.exchanges()))
    assert [(e.author, e.answer) for e in room.exchanges()] == [
        ("Ana", "R: primeira"),
        ("Beto", "R: segunda"),
    ]
    assert judge.most_at_once == 1
    assert judge.calls[1][2] == [
        {"role": "user", "content": "Ana: primeira"},
        {"role": "assistant", "content": "R: primeira"},
    ]


def test_simultaneous_questions_respect_queue_and_limit(make_room, judge):
    room = make_room(question_limit=3)
    refused = []

    def ask(name):
        try:
            room.ask(name, "oi")
        except RoomError as exc:
            refused.append(str(exc))

    names = [f"P{n}" for n in range(10)]
    for name in names:
        enter(room, name)
    threads = [threading.Thread(target=ask, args=(name,)) for name in names]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    judge.gate.release(10)
    wait_for(lambda: all(e.status == DONE for e in room.exchanges()))
    assert len(room.exchanges()) == 3 and len(refused) == 7
    assert judge.most_at_once == 1


def test_failure_does_not_stop_the_queue(room, judge):
    enter(room, "Ana")
    room.ask("Ana", "quebra")
    room.ask("Ana", "boa")
    judge.gate.release(2)
    wait_for(lambda: room.exchanges()[1].status == DONE)
    failed = room.exchanges()[0]
    assert failed.status == FAILED and "sk-abc" in failed.warnings[0]
    assert "quebra" not in str(judge.calls[1][2])


def test_expired_or_closed_room_spends_nothing_more(room, judge, clock):
    enter(room, "Ana")
    room.ask("Ana", "primeira")
    room.ask("Ana", "na fila")
    wait_for(lambda: judge.calls)
    clock.now += 2 * 3600
    assert not room.is_open
    with pytest.raises(RoomError):
        room.ask("Ana", "tarde")
    with pytest.raises(RoomError):
        enter(room, "Beto")
    judge.gate.release(2)
    wait_for(lambda: not room._working)
    assert len(judge.calls) == 1


def test_closing_interrupts_the_answer(room, judge):
    enter(room, "Ana")
    room.ask("Ana", "primeira")
    wait_for(lambda: judge.calls)
    room.close()
    judge.gate.release()
    wait_for(lambda: not room._working)
    assert room.exchanges()[0].status == FAILED


def test_stranger_cannot_ask(room):
    with pytest.raises(RoomError):
        room.ask("token-qualquer", "oi")
    assert not room.touch("token-qualquer")


def test_names(room, clock):
    enter(room, "Ana", token="1")
    for bad in ("ana", "Enzo", "Juiz", "assistant", "  ", "x" * 25):
        with pytest.raises(RoomError):
            enter(room, bad, token="2")
    enter(room, "Ana", token="1")
    # Celular que caiu: o nome fica livre depois de alguns segundos.
    clock.now += table_room.PRESENCE_SECONDS + 1
    enter(room, "Ana", token="2")
    assert room.people() == ["Ana"]


def test_wrong_codes_block_the_address_for_a_while(room, clock):
    for _ in range(table_room.MAX_FAILURES_PER_ADDRESS):
        with pytest.raises(RoomError, match="Código errado"):
            room.enter(wrong_code(room), "X", token="x", address="mau")
    with pytest.raises(RoomError, match="Espere"):
        enter(room, "X", address="mau")
    enter(room, "Ana", address="bom")
    clock.now += table_room.ATTEMPT_WINDOW
    enter(room, "Beto", address="mau")


def test_changing_address_locks_the_door_but_not_the_table(room, judge):
    enter(room, "Ana")
    for n in range(table_room.MAX_FAILURES_TOTAL):
        with pytest.raises(RoomError):
            room.enter(wrong_code(room), "X", token="x", address=str(n))
    assert room.is_locked
    with pytest.raises(RoomError, match="trancada"):
        enter(room, "Beto", address="novo")
    room.ask("Ana", "ainda posso?")
    judge.gate.release()


def test_daily_limit_survives_a_new_room(make_room, judge, tmp_path):
    day = [date(2026, 12, 23)]
    judge.gate.release(10)

    def new_room():
        daily = DailyLimit(tmp_path / "dia.json", limit=2, today=lambda: day[0])
        room = make_room(daily=daily)
        enter(room, "Ana")
        return room

    new_room().ask("Ana", "1")
    room = new_room()
    room.ask("Ana", "2")
    with pytest.raises(RoomError, match="hoje"):
        room.ask("Ana", "3")
    day[0] = date(2026, 12, 24)
    room.ask("Ana", "3")
