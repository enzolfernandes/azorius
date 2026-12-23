"""Atualização das regras e do índice, sem rede."""

from __future__ import annotations

import json

import pytest

from services import rules_setup
from services.rules_setup import RulesDownloadError, effective_date, ensure_rules_file
from services.vector_db import initialize_db, parse_rules_chunks


@pytest.fixture
def site(monkeypatch):
    """Site da Wizards simulado: `site["url"]` e `site["text"]`."""
    state = {"url": "https://x/v1.txt", "text": "versão 1", "downloads": 0}

    def find():
        if state["url"] is None:
            raise RulesDownloadError("fora do ar")
        return state["url"]

    def download(url, destination):
        state["downloads"] += 1
        destination.write_text(state["text"], encoding="utf-8")

    monkeypatch.setattr(rules_setup, "find_rules_txt_url", find)
    monkeypatch.setattr(rules_setup, "download_rules", download)
    return state


def expire(path):
    meta = path.with_suffix(".meta.json")
    meta.write_text(json.dumps({**json.loads(meta.read_text(encoding="utf-8")), "checked_at": 0}))


def test_new_version_replaces_old_one_after_a_week(site, tmp_path):
    path = tmp_path / "rules.txt"
    ensure_rules_file(path)
    site.update(url="https://x/v2.txt", text="versão 2")
    assert ensure_rules_file(path).read_text(encoding="utf-8") == "versão 1"
    expire(path)
    assert ensure_rules_file(path).read_text(encoding="utf-8") == "versão 2"
    expire(path)
    ensure_rules_file(path)
    assert site["downloads"] == 2


def test_site_down_keeps_current_rules(site, tmp_path):
    path = tmp_path / "rules.txt"
    ensure_rules_file(path)
    expire(path)
    site["url"] = None
    assert ensure_rules_file(path).read_text(encoding="utf-8") == "versão 1"
    with pytest.raises(RulesDownloadError):
        ensure_rules_file(path, force_check=True)
    with pytest.raises(RulesDownloadError):
        ensure_rules_file(tmp_path / "outra.txt")


def test_error_page_does_not_replace_rules(monkeypatch, tmp_path):
    path = tmp_path / "rules.txt"
    path.write_text("boas")

    class Page:
        content = b"<html>erro</html>"

        def raise_for_status(self):
            pass

    monkeypatch.setattr(rules_setup.requests, "get", lambda *a, **k: Page())
    with pytest.raises(RulesDownloadError):
        rules_setup.download_rules("https://x", path)
    assert path.read_text(encoding="utf-8") == "boas"


def test_effective_date():
    assert effective_date("These rules are effective as of November 6, 2026.") == "November 6, 2026"
    assert effective_date("nada") is None


def test_section_titles_are_not_part_of_the_previous_rule():
    text = "100.1. Regra.\n100.1a Sub.\n\n101. The Magic Golden Rules\n\n101.1. Outra."
    assert [c["text"] for c in parse_rules_chunks(text)] == [
        "100.1. Regra.\n100.1a Sub.", "101.1. Outra.",
    ]


def test_index_follows_the_file(site, tmp_path):
    path = tmp_path / "rules.txt"
    embedded = []

    def embed(texts):
        embedded.extend(texts)
        return [[float(len(t)), 1.0] for t in texts]

    def sync(text):
        embedded.clear()
        site.update(url=f"https://x/{hash(text)}", text=text)
        if path.exists():
            expire(path)
        collection = initialize_db(embed, path, tmp_path / "chroma")
        stored = collection.get(include=["documents"])
        return dict(zip(stored["ids"], stored["documents"]))

    sync("100.1. Um.\n100.2. Dois.\n100.3. Três.")
    after = sync("100.1. Um.\n100.2. Dois mudou.\n100.4. Quatro.")
    assert after == {"100.1": "100.1. Um.", "100.2": "100.2. Dois mudou.", "100.4": "100.4. Quatro."}
    assert embedded == [": 100.2. Dois mudou.", ": 100.4. Quatro."]
