"""Conversas salvas: grupos por data, nome e busca."""

from __future__ import annotations

from datetime import date, datetime

import pytest

from services import conversations


@pytest.mark.parametrize(
    ("day", "label"),
    [(23, "Hoje"), (22, "Ontem"), (16, "Últimos 7 dias"), (15, "Últimos 30 dias"), (1, "Últimos 30 dias")],
)
def test_conversations_are_grouped_by_age(day, label):
    noon = datetime(2026, 12, day, 12).astimezone().isoformat()
    assert conversations.age_label(noon, today=date(2026, 12, 23)) == label


def test_undated_or_old_conversations_go_last():
    assert conversations.age_label("") == "Mais antigas"
    assert conversations.age_label("2020-01-01T12:00:00+00:00") == "Mais antigas"


def test_renaming_keeps_the_date_and_search_reads_the_messages(isolated_data_dir):
    conv = conversations.new_conversation(conversations.MODE_JUDGE, "Pergunta")
    conv.messages = [{"role": "user", "content": "Como funciona o Sol Ring?"}]
    conversations.save_conversation(conv)
    before = conv.updated_at
    conversations.rename_conversation(conv.id, "  Anel\n do sol ")
    conversations.rename_conversation(conv.id, " ")
    loaded = conversations.load_conversation(conv.id)
    assert (loaded.title, loaded.updated_at) == ("Anel do sol", before)
    assert conversations.mentions(loaded, "sol ring") and conversations.mentions(loaded, "ANEL")
    assert conversations.mentions(loaded, "") and not conversations.mentions(loaded, "lotus")
