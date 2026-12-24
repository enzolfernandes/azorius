"""HTML da tela: veredito, regras tocáveis, deck e os três visuais."""

from __future__ import annotations

import itertools
import re
from pathlib import Path
from xml.etree import ElementTree

import pytest

from services.card_preview import linkify_known_cards, popover_ids
from services.vector_db import rule_texts
from ui import blocks, skins

WALL = {"name": "Wall of Omens", "image_url": "https://img/wall.jpg"}


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (
            "Planinauta, não. O atacante segue bloqueado. Ele não causa dano.",
            ("Não", "O atacante segue bloqueado.", "Ele não causa dano."),
        ),
        ("**Sim.** Você compra a carta.\n\nFim.", ("Sim", "Você compra a carta.", "Fim.")),
        ("Planinauta, sim.\n\nVocê compra. Fim.", ("Sim", "Você compra.", "Fim.")),
        ("Depende.", ("Depende", "", "")),
        # Formato pedido no prompt do juiz.
        (
            "Planinauta, sim: 1 de dano basta.\n\nPela regra 702.2b, ela é destruída.\n\nVale também com atropelar.",
            ("Sim", "1 de dano basta.", "Pela regra 702.2b, ela é destruída.\n\nVale também com atropelar."),
        ),
        (
            "Planinauta, não tenho certeza: falta o texto da carta, mas o provável é que sim.",
            ("", "Não tenho certeza: falta o texto da carta, mas o provável é que sim.", ""),
        ),
        # "Não é possível" não é uma resposta de sim ou não.
        ("Não é possível responder. Diga a carta.", ("", "Não é possível responder.", "Diga a carta.")),
        ("Pela regra 704.5f, ela morre. Ok.", ("", "Pela regra 704.5f, ela morre.", "Ok.")),
        ("## Resposta\nTexto.", ("", "", "## Resposta\nTexto.")),
        ("- item um.\n- item dois.", ("", "", "- item um.\n- item dois.")),
        ("x" * 300 + ". Fim.", ("", "", "X" + "x" * 299 + ". Fim.")),
        ("", ("", "", "")),
    ],
)
def test_split_verdict(answer, expected):
    assert blocks.split_verdict(answer) == expected


def test_known_cards_and_rules_open_on_tap(sample_rules_text):
    rules = rule_texts(sample_rules_text)
    assert "601.2a" in rules["601.2"] and rules["601.2a"].startswith("601.2a To propose")
    out = linkify_known_cards(
        "Wall of Omens segue a 601.2a, não a 999.9.", [WALL], rules, popover_ids("t")
    )
    targets = re.findall(r'popovertarget="([^"]+)">', out)
    assert targets == re.findall(r' id="([^"]+)"', out) == ["az-t-1", "az-t-2"]
    assert "To propose the casting" in out and WALL["image_url"] in out
    assert "a 999.9." in out


def test_long_explanation_starts_closed():
    answer = blocks.judge_answer("Planinauta, não. Segue bloqueado. Ele não causa dano.", [], {}, popover_ids("t"))
    top, closed = answer.split('<details class="az-more">')
    assert "Segue bloqueado." in top and "Ele não causa dano." in closed
    # Sem frase principal não há o que deixar à vista; sem resto, nada a fechar.
    for text in ("## Resposta\nTexto.", "Sim. Você compra."):
        assert "<details" not in blocks.judge_answer(text, [], {}, popover_ids("t"))


def test_cards_shown_are_the_ones_asked_about():
    ring, lotus = {"name": "Sol Ring"}, {"name": "Black Lotus"}
    known, compared = [lotus, ring], "Diferente do Sol Ring, a Black Lotus é sacrificada."
    show = blocks.cards_of_answer
    assert show("E se eu copiar ela?", compared, known, ["Black Lotus"]) == [lotus]
    # Conversa antiga, sem as cartas guardadas; e pergunta que não cita carta.
    assert show("Como funciona a black lotus?", compared, known, None) == [lotus]
    assert show("Qual artefato dá mais mana?", compared, known, []) == [ring, lotus]
    assert blocks.consulted_cards([[ring], [lotus, ring]]) == [lotus, ring]


def test_draft_shows_only_the_verdict_once_it_is_ready():
    draft = [blocks.judge_draft(t, popover_ids("t")) for t in ("Planinauta, não. Segue", "Planinauta, não. Segue assim. Ele não")]
    assert "az-verdict" not in draft[0] and "Segue" in draft[0]
    assert "Segue assim." in draft[1] and "Ele não" not in draft[1]


def test_text_from_outside_is_escaped():
    evil = "<img src=x onerror=alert(1)>"
    ids = popover_ids("t")
    row = {"qty": 1, "name": evil, "image_url": None, "line_brl": 1.0}
    html = "".join(
        [
            blocks.message(evil, author=evil),
            blocks.card_history([{**WALL, "name": evil}, {"name": evil}], ids),
            blocks.judge_answer(f"{evil}. {evil}", [{**WALL, "name": evil}], {}, ids),
            blocks.deck_list([(evil, [row])], ids),
            blocks.deck_piles([(evil, [row])], ids),
            blocks.deck_header(row, cards=1, total=1, missing=0, ids=ids),
        ]
    )
    assert "<img src=x" not in html


def test_mana_curve_ignores_lands():
    rows = [
        {"qty": 30, "type_line": "Basic Land — Island", "cmc": 0.0},
        {"qty": 2, "type_line": "Instant", "cmc": 1.0},
        {"qty": 1, "type_line": "Creature // Land", "cmc": 9.0},
    ]
    counts = re.findall(r"<div>(\d+)<i", blocks.mana_curve(rows))
    assert counts == ["2", "0", "0", "0", "0", "0", "1"]
    assert blocks.mana_curve(rows[:1]) == ""


def _luminance(color: str) -> float:
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


@pytest.mark.parametrize(
    ("skin_id", "side"), list(itertools.product(skins.SKINS, ("light", "dark")))
)
def test_every_palette_is_readable(skin_id, side):
    colors = dict(zip(skins._TOKENS, getattr(skins.SKINS[skin_id], side), strict=True))
    pairs = [(t, b) for t in ("ink", "muted", "link") for b in ("bg", "panel")]
    pairs += [("on-accent", "accent"), ("on-bar", "bar"), ("ink", "mine")]
    for text, background in pairs:
        a, b = sorted((_luminance(colors[text]), _luminance(colors[background])), reverse=True)
        assert (a + 0.05) / (b + 0.05) >= 4.5, (text, background)


def test_saved_look_that_no_longer_exists_falls_back():
    assert skins.resolve("sumiu", {"faixa": "xadrez"}) == ("faixa", "auto")
    assert skins.resolve("fundo", {}) == ("fundo", "escuro")
    assert "prefers-color-scheme" in skins.css("faixa", "auto")
    assert "prefers-color-scheme" not in skins.css("faixa", "escuro")


def test_swap_rows_show_both_cards_and_fold_the_long_tail():
    swap = {"out": "Sai <b>", "why_out": "Game Changer", "into": "Muralha", "why_in": ""}
    images = {"muralha": "https://img/muralha.jpg"}
    shown = blocks.swap_rows([swap] * (blocks.VISIBLE_SWAPS + 2), images, popover_ids("t"))
    assert 'src="https://img/muralha.jpg"' in shown
    assert "Sai <b>" not in shown and "az-noart" in shown  # sem imagem, o nome no lugar
    assert "Mais 2 trocas" in shown
    assert "<details" not in blocks.swap_rows([swap], images, popover_ids("t"))


def test_card_grid_folds_after_twelve():
    cards = [{"name": f"c{i}", "image_url": f"https://img/{i}.jpg"} for i in range(14)]
    assert "Mais 2 cartas" in blocks.card_grid(cards, popover_ids("t"))
    assert blocks.card_grid([], popover_ids("t")) == ""


def test_waits_show_the_mascot_in_the_right_mood():
    loading = blocks.progress("Lendo <o> deck...")
    assert 'class="az-mascot spins"' in loading and "Lendo &lt;o&gt; deck..." in loading
    assert 'class="az-mascot thinks"' in blocks.progress("Analisando...", blocks.THINKS)
    assert 'class="az-mascot looks"' in blocks.empty("Qual é a dúvida?", "Conte a jogada.")


@pytest.mark.parametrize("skin_id", list(skins.SKINS))
def test_every_look_animates_the_mascot_and_the_native_spinner(skin_id):
    css = skins.css(skin_id, skins.AUTO)
    assert "--mascot:url(" in css
    # O giro vale para as esperas do app e para o `st.spinner` do Streamlit.
    assert ":is(.az-mascot.spins,[data-testid=stSpinnerIcon])::before{animation:az-spin" in css
    assert "@keyframes az-blink" in css and "@keyframes az-ponder" in css


def test_readme_shows_the_animated_mascot():
    root = Path(__file__).resolve().parents[2]
    image = re.search(r'<img src="([^"]+)"', (root / "README.md").read_text(encoding="utf-8"))
    drawing = ElementTree.parse(root / image.group(1)).getroot()
    assert drawing.tag.endswith("svg")
    style = next(e.text for e in drawing.iter() if e.tag.endswith("style"))
    assert "@keyframes blink" in style and "@keyframes look" in style
