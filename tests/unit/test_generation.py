"""Respostas em segundo plano: uma por conversa, salvas mesmo quando falham."""

from __future__ import annotations

import threading

import pytest

from services import generation
from services.conversations import (
    MODE_JUDGE,
    delete_conversation,
    load_conversation,
    rename_conversation,
)
from tests.conftest import wait_for_answers

ID = "abc123"


@pytest.fixture(autouse=True)
def _isolated(isolated_data_dir):
    pass


def start(work, question="Posso bloquear?", **options):
    return generation.start(ID, MODE_JUDGE, question, work, **options)


def reply(text):
    def work(progress, _conversation):
        progress.save(lambda c: c.messages.append({"role": "assistant", "content": text}))

    return work


def test_question_is_saved_at_once_and_a_second_one_is_refused():
    release = threading.Event()

    def slow(progress, conversation):
        assert release.wait(20)
        reply("Sim.")(progress, conversation)

    opening = [{"role": "assistant", "content": "Olá"}]
    assert start(slow, opening=opening)
    try:
        saved = load_conversation(ID)
        assert [m["content"] for m in saved.messages] == ["Olá", "Posso bloquear?"]
        assert saved.title == "Posso bloquear?"
        assert generation.running(ID) and not start(slow, "De novo?")
        rename_conversation(ID, "Bloqueio")
    finally:
        release.set()
    wait_for_answers()
    saved = load_conversation(ID)
    assert [m["content"] for m in saved.messages] == ["Olá", "Posso bloquear?", "Sim."]
    # O nome dado durante a geração não se perde.
    assert saved.title == "Bloqueio"


@pytest.mark.parametrize(
    ("problem", "shown"),
    [(generation.GenerationError("Limite atingido."), "Limite atingido."), (KeyError("x"), "KeyError")],
)
def test_failure_is_saved_and_the_next_question_takes_its_place(problem, shown):
    def fail(_progress, _conversation):
        raise problem

    start(fail, request={"flow": "create"})
    wait_for_answers()
    (question,) = load_conversation(ID).messages
    assert shown in question["error"] and question["request"] == {"flow": "create"}
    start(reply("Sim."), "Outra?")
    wait_for_answers()
    saved = load_conversation(ID)
    assert [m["content"] for m in saved.messages] == ["Outra?", "Sim."]
    assert saved.title == "Outra?"


def test_deleting_the_conversation_stops_the_work():
    deleted, reached = threading.Event(), []

    def work(progress, _conversation):
        assert deleted.wait(20)
        progress.step("Chamando a IA...")
        reached.append("cobrado")

    start(work)
    delete_conversation(ID)
    deleted.set()
    wait_for_answers()
    assert not reached and load_conversation(ID) is None
