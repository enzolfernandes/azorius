"""Português e inglês: o catálogo cobre o código, e cada visitante lê no próprio idioma."""

from __future__ import annotations

import ast
import json
import subprocess
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from services import i18n, llm_engine
from services.bracket_change import SWAP_LINE
from services.config import save_language
from services.deck_assembly import starts_quick_deck
from services.decklist_parse import CUTS_SECTION, ENTRIES_SECTION, is_entry_section
from services.i18n import EN, PT, t
from services.i18n_en import EN as CATALOG
from ui import blocks, speech, visitors

from .test_gate import FUNNEL, visitor

ROOT = Path(__file__).resolve().parents[2]
SOURCES = [
    *ROOT.glob("services/*.py"), *ROOT.glob("ui/*.py"), *ROOT.glob("scripts/*.py"),
    ROOT / "app.py", ROOT / "azorius.pyw",
]


@pytest.fixture
def english():
    token = i18n.use(EN)
    yield
    i18n.reset(token)


def _texts_in_code() -> dict[str, str]:
    """Todo texto fixo passado a `t()` ou `mark()`, com o arquivo onde aparece."""
    found = {}
    for source in SOURCES:
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Call) and node.args):
                continue
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            first = node.args[0]
            if name in ("t", "mark") and isinstance(first, ast.Constant) and isinstance(first.value, str):
                found[first.value] = f"{source.relative_to(ROOT)}:{node.lineno}"
    return found


def test_every_text_has_a_translation_and_none_is_left_over():
    in_code = _texts_in_code()
    missing = {text: where for text, where in in_code.items() if text not in CATALOG}
    assert not missing, f"sem tradução em services/i18n_en.py: {missing}"
    assert not set(CATALOG) - set(in_code), "traduções de textos que saíram do código"


def test_translations_keep_the_same_fields():
    different = [text for text, english in CATALOG.items() if i18n.fields(text) != i18n.fields(english)]
    assert not different


def test_texts_and_numbers_follow_the_language(english):
    assert t("Ajustes") == "Settings"
    assert t("Faltam {count} cartas para completar as 99.", count=3).startswith("3 cards")
    assert (i18n.money(1234.5), i18n.decimal(8.4), i18n.decimal(10.0)) == ("R$ 1,234.50", "8.4", "10")
    assert i18n.day(date(2026, 12, 23)) == "December 23, 2026"
    assert i18n.html_code() == "en-US"
    i18n.use(PT)
    assert t("Ajustes") == "Ajustes"
    assert (i18n.money(1234.5), i18n.decimal(8.4)) == ("R$ 1.234,50", "8,4")
    assert i18n.day(date(2026, 12, 23)) == "23/12/2026"


def test_saved_language_is_the_default_and_survives_bad_files(isolated_data_dir):
    assert i18n.current() == PT
    save_language(EN)
    assert i18n.current() == EN and t("Mesa") == "Table"
    saved = json.loads((isolated_data_dir / "ui_settings.json").read_text(encoding="utf-8"))
    assert saved["language"] == EN
    (isolated_data_dir / "ui_settings.json").write_text('{"language": "xx"}', encoding="utf-8")
    assert i18n.current() == PT


# --- quem lê em qual idioma -------------------------------------------------------


def test_owner_follows_settings_and_guest_follows_own_choice(isolated_data_dir):
    save_language(EN)
    cookie = {visitors.LANGUAGE_COOKIE: PT}
    assert visitors.language_of(visitors.OWNER, cookie) == EN
    assert visitors.language_of(visitors.GUEST, cookie) == PT
    assert visitors.language_of(None, cookie) == PT
    assert visitors.language_of(visitors.GUEST, {}) == EN
    assert visitors.language_of(visitors.GUEST, {visitors.LANGUAGE_COOKIE: "<script>"}) == EN


def test_entry_page_switches_language_per_device(isolated_data_dir):
    first, second = visitor(), visitor()
    page = first.get("/?sala=abcd").text
    assert '<html lang="pt-BR">' in page and "Entrar na mesa" in page
    assert 'href="/idioma?l=en&amp;sala=ABCD"' in page

    answer = first.get("/idioma?l=en&sala=abcd")
    assert answer.status_code == 303 and answer.headers["location"] == "/?sala=ABCD"
    page = first.get("/?sala=ABCD").text
    assert '<html lang="en-US">' in page and "Join the table" in page and "Entrar na mesa" not in page
    assert 'href="/idioma?l=pt&amp;sala=ABCD"' in page

    assert "Entrar na mesa" in second.get("/").text
    assert i18n.saved() == PT


def test_language_address_ignores_what_it_does_not_know(isolated_data_dir):
    client = visitor()
    answer = client.get("/idioma?l=klingon&sala=<b>")
    assert answer.status_code == 303 and answer.headers["location"] == "/"
    assert visitors.LANGUAGE_COOKIE not in answer.headers.get("set-cookie", "")
    assert "Entrar na mesa" in client.get("/").text


def test_gate_messages_come_in_the_visitor_language(isolated_data_dir):
    client = visitor()
    client.cookies.set(visitors.LANGUAGE_COOKIE, EN)
    assert client.get("/qualquer").text == "Come in through the main address."
    assert visitor().get("/qualquer").text == "Entre pelo endereço principal."


# --- a IA e o que a tela lê das respostas -----------------------------------------


def test_portuguese_judge_prompt_is_the_measured_one():
    """A versão medida (29/29) não muda: o inglês só troca as palavras de saída."""
    assert llm_engine.SYSTEM_PROMPT == llm_engine.judge_system_prompt(PT)
    before = subprocess.run(
        ["git", "show", "c72d059:services/llm_engine.py"], cwd=ROOT, capture_output=True, text=True
    )
    if before.returncode:
        pytest.skip("sem o histórico do git para comparar")
    scope: dict = {}
    tree = ast.parse(before.stdout)
    wanted = [n for n in tree.body if isinstance(n, ast.Assign) and any(
        getattr(target, "id", "") in ("RESPONSE_STYLE", "SYSTEM_PROMPT") for target in n.targets
    )]
    exec(compile(ast.Module(wanted, []), "antes", "exec"), scope)  # noqa: S102
    assert scope["SYSTEM_PROMPT"] == llm_engine.SYSTEM_PROMPT


def test_english_prompts_ask_for_english(english):
    judge = llm_engine.judge_system_prompt()
    assert '"Planeswalker, "' in judge and '"it depends"' in judge
    assert '"Planinauta, "' not in judge and '"Planeswalker, "' not in llm_engine.SYSTEM_PROMPT
    assert llm_engine.deckbuilder_system_prompt() != llm_engine.DECKBUILDER_SYSTEM_PROMPT
    assert llm_engine.deckbuilder_system_prompt(PT) == llm_engine.DECKBUILDER_SYSTEM_PROMPT
    assert "English" in llm_engine._language_reminder()
    i18n.use(PT)
    assert llm_engine._language_reminder() == ""


@pytest.mark.parametrize(
    ("answer", "verdict"),
    [
        ("Planinauta, sim. A habilidade dispara.\n\nDetalhe pela regra 603.", "Sim"),
        ("Planeswalker, yes. The ability triggers.\n\nDetail under rule 603.", "Yes"),
        ("It depends: only if you control it.\n\nSee rule 110.2.", "It depends"),
    ],
)
def test_verdict_is_found_in_both_languages(answer, verdict):
    word, sentence, rest = blocks.split_verdict(answer)
    assert word == verdict and sentence and rest


def test_saved_swaps_and_requests_are_read_in_both_languages(english):
    for line in (
        "- Sai **[[Sol Ring]]** (R$ 10,00), entra **Arcane Signet** (R$ 5,00)",
        t("- Sai **[[{name}]]**", name="Sol Ring") + " (R$ 10.00), "
        + t("entra **{name}**", name="Arcane Signet") + " (R$ 5.00)",
    ):
        assert SWAP_LINE.match(line), line
    assert starts_quick_deck("[Geração rápida] Krenko") and starts_quick_deck("[Quick build] Krenko")
    assert is_entry_section("Entradas") and is_entry_section(t(ENTRIES_SECTION))
    assert not is_entry_section(t(CUTS_SECTION))


def test_listen_button_speaks_the_language_of_the_answer(english):
    old = speech.button("Sim. A habilidade dispara.")
    assert 'data-voice="pt-BR"' in old and 'data-listen="Listen"' in old and ">Listen<" in old
    new = speech.button("Yes. It triggers.", language=EN)
    assert 'data-voice="en-US"' in new
    assert speech.spoken("{T}: add {G}", EN) != speech.spoken("{T}: add {G}", PT)


# --- Ajustes ----------------------------------------------------------------------


def test_owner_changes_language_in_settings(isolated_data_dir, monkeypatch):
    import streamlit as st

    st.cache_resource.clear()
    for name in ("GOOGLE_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setattr("services.vector_db.initialize_db", lambda **kwargs: None)

    app = AppTest.from_file(str(ROOT / "ui" / "app_page.py"), default_timeout=60).run()
    assert not app.exception
    assert any(b.label == "Aplicar" for b in app.button)
    app.segmented_control(key="ui_language").set_value(EN).run()
    assert not app.exception
    assert any(b.label == "Apply" for b in app.button)
    assert not any(b.label == "Aplicar" for b in app.button)
    assert "Idioma / Language" in [h.value for h in app.header]

    again = AppTest.from_file(str(ROOT / "ui" / "app_page.py"), default_timeout=60).run()
    assert again.segmented_control(key="ui_language").value == EN
    assert any(b.label == "Apply" for b in again.button)


# --- bandeja ----------------------------------------------------------------------


def test_tray_menu_follows_the_language_saved_in_settings(isolated_data_dir, monkeypatch):
    # Nesta ordem: test_tray escolhe o pystray de mentira antes de a bandeja carregar.
    from .test_tray import FakeServer, make, tray

    monkeypatch.setattr(tray, "LANGUAGE_CHECK_SECONDS", 0.01)
    subject = make(FakeServer(), browse=False)
    redrawn = []
    subject._icon.update_menu = lambda: redrawn.append(i18n.saved())
    subject._begin(subject._icon)
    assert [item.text for item in subject._menu().items][0] == "Abrir o Azorius"

    save_language(EN)
    for _ in range(500):
        if redrawn:
            break
        subject._gone.wait(0.01)
    assert redrawn == [EN]
    assert [item.text for item in subject._menu().items] == [
        "Open Azorius", "Restart the server", "View error log", "- - - -",
        "Start with Windows", "- - - -", "Close Azorius",
    ]
    subject._gone.set()
