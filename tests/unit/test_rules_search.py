"""Busca por sub-regra: acha o fim das regras longas e devolve a regra inteira."""

from __future__ import annotations

import json
import time

import chromadb
import pytest

from services.vector_db import (
    COLLECTION_NAME,
    initialize_db,
    parse_rules_chunks,
    query_rules,
    search_pieces,
)

WORDS = ("legend", "poison", "token", "attack", "stack")
RULES = """704. State-Based Actions

704.5. The state-based actions are as follows:

704.5c If a player has ten poison counters, that player loses.

704.5d If a token is in another zone, it ceases to exist.
Example: A token dies.

704.5j If a player controls two legend permanents, one is kept.

508. Declare Attackers Step

508.1. The active player declares attack.
"""


def embed(texts):
    """Lê só o começo do texto, como o modelo local, e conta palavras-chave."""
    return [[t[:120].lower().count(w) + 0.01 for w in WORDS] for t in texts]


@pytest.fixture
def rules(tmp_path):
    path = tmp_path / "rules.txt"
    path.write_text(RULES, encoding="utf-8")
    path.with_suffix(".meta.json").write_text(
        json.dumps({"url": "x", "checked_at": time.time()}), encoding="utf-8"
    )
    return path


def test_pieces_keep_examples_and_ignore_other_rules():
    chunk = parse_rules_chunks(RULES)[0]
    assert chunk["title"] == "State-Based Actions"
    pieces = search_pieces(chunk)
    assert list(pieces) == ["704.5", "704.5c", "704.5d", "704.5j"]
    assert pieces["704.5d"].endswith("Example: A token dies.")
    citing = {"rule_number": "100.1", "text": "100.1. Um.\n704.5 citada no exemplo"}
    assert list(search_pieces(citing)) == ["100.1"]


def test_end_of_long_rule_is_found_and_comes_back_whole(rules, tmp_path):
    collection = initialize_db(embed, rules, tmp_path / "chroma")
    best = query_rules(collection, embed, "legend", n_results=1)[0]
    assert best == {"rule_number": "704.5", "text": parse_rules_chunks(RULES)[0]["text"]}


def test_each_rule_takes_a_single_slot(rules, tmp_path):
    collection = initialize_db(embed, rules, tmp_path / "chroma")
    found = [r["rule_number"] for r in query_rules(collection, embed, "legend", n_results=2)]
    assert found == ["704.5", "508.1"]
    assert len(query_rules(collection, embed, "legend", n_results=8)) == 2


def test_index_from_previous_version_is_rebuilt(rules, tmp_path):
    client = chromadb.PersistentClient(path=str(tmp_path / "chroma"))
    old = client.get_or_create_collection(COLLECTION_NAME, metadata={"hnsw:space": "cosine"})
    chunks = parse_rules_chunks(RULES)
    old.add(
        ids=[c["rule_number"] for c in chunks],
        documents=[c["text"] for c in chunks],
        embeddings=embed([c["text"] for c in chunks]),
        metadatas=[{"rule_number": c["rule_number"]} for c in chunks],
    )
    embedded = []

    def counting(texts):
        embedded.extend(texts)
        return embed(texts)

    collection = initialize_db(counting, rules, tmp_path / "chroma")
    assert len(embedded) == collection.count() == 5
    initialize_db(counting, rules, tmp_path / "chroma")
    assert len(embedded) == 5
