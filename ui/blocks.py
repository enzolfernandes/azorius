"""Blocos de HTML da tela: veredito, mensagens, deck e curva.

Módulo puro: recebe dados prontos e devolve HTML já escapado. As classes `az-*`
ganham aparência em `ui/skins.py`.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterator

from services.card_preview import (
    card_html,
    format_brl_label,
    linkify_inline,
    linkify_known_cards,
)
from services.i18n import t
from services.mana_symbols import replace_mana_symbols_escaped
from ui import speech

# O prompt do juiz manda abrir toda resposta com esta palavra, para conferência. Nos dois
# idiomas: a conversa fica no idioma em que foi escrita (ver `_JUDGE_WORDS` em llm_engine).
_OPENING = re.compile(r"^\s*(?:Planinauta|Planeswalker)\s*,\s*", re.IGNORECASE)
_SHORT_ANSWER = re.compile(
    r"^(sim|não|depende|yes|no|it depends)\s*[,.:;!]\s*", re.IGNORECASE
)
_SENTENCE = re.compile(r"^(.+?[.!?])(?=\s|$)")
MAX_VERDICT_CHARS = 240
STRIP_CARDS = 4
LONG_MESSAGE_LINES = 12
VISIBLE_SWAPS = 8
GRID_CARDS = 12


def _capitalize(text: str) -> str:
    return text[:1].upper() + text[1:]


def split_verdict(answer: str) -> tuple[str, str, str]:
    """Separa a resposta em (Sim/Não/Depende, frase principal, resto).

    Sem uma primeira frase curta em prosa, devolve só o resto.
    """
    text = _OPENING.sub("", answer or "").strip()
    first, _, others = text.partition("\n")
    plain = first.replace("**", "").strip()
    word = ""
    short = _SHORT_ANSWER.match(plain)
    if short:
        word = _capitalize(short.group(1).lower())
        plain = plain[short.end():].strip()
        if not plain:
            following, _, remaining = others.strip().partition("\n")
            if following and not following.lstrip().startswith(("#", "-", "*", "|", "1.")):
                plain, others = following.replace("**", "").strip(), remaining
    sentence = _SENTENCE.match(plain)
    is_prose = not plain.startswith(("#", "- ", "* ", "|", "```"))
    if plain and is_prose and sentence and len(sentence.group(1)) <= MAX_VERDICT_CHARS:
        rest = f"{_capitalize(plain[sentence.end():].strip())}\n{others}".strip()
        return word, _capitalize(sentence.group(1)), rest
    if word:
        return word, "", f"{_capitalize(plain)}\n{others}".strip()
    return "", "", _capitalize(text)


def without_opening(answer: str) -> str:
    """Resposta sem a palavra de conferência, para mostrar enquanto é escrita."""
    return _capitalize(_OPENING.sub("", answer or ""))


def cards_in_text(text: str, cards: list[dict]) -> list[dict]:
    """Cartas conhecidas citadas no texto, na ordem em que aparecem."""
    lowered = text.lower()
    found = [(lowered.find((c.get("name") or "\0").lower()), i, c) for i, c in enumerate(cards)]
    return [card for position, _, card in sorted(found, key=lambda f: f[:2]) if position >= 0]


def cards_of_answer(
    asked: str, answer: str, cards: list[dict], names: list[str] | None
) -> list[dict]:
    """Cartas da pergunta. A resposta pode citar outras, só de comparação; elas ficam no texto.

    `names` são as cartas identificadas na pergunta; conversas antigas não as guardaram.
    Pergunta sem carta ("qual carta faz isso?") mostra as da resposta.
    """
    by_name = {(c.get("name") or "").lower(): c for c in cards}
    of_question = [by_name[n.lower()] for n in names or [] if n.lower() in by_name]
    return of_question or cards_in_text(asked, cards) or cards_in_text(answer, cards)


def consulted_cards(groups: list[list[dict]]) -> list[dict]:
    """Cartas de todas as respostas, sem repetir, da mais recente para a mais antiga."""
    unique: dict[str, dict] = {}
    for card in (card for group in reversed(groups) for card in group):
        unique.setdefault(card["name"].lower(), card)
    return list(unique.values())


def card_history(cards: list[dict], ids: Iterator[str], *, beside: bool = True) -> str:
    """Cartas consultadas: coluna à esquerda ou, sem espaço para ela, gaveta que um botão abre.

    `beside=False` deixa só a gaveta, para telas que já ocupam a esquerda.
    """
    if not cards:
        return ""
    target = next(ids)
    pictures = "".join(_picture(c["name"], c.get("image_url"), ids) for c in cards)
    return (
        f'<div class="az-history{" beside" if beside else ""}">'
        f'<button type="button" popovertarget="{target}">'
        f'{t("Cartas ({count})", count=len(cards))}</button>'
        f'<div class="az-drawer" id="{target}" popover="auto" '
        f'role="group" aria-label="{t("Cartas consultadas")}">{pictures}'
        f'<button type="button" class="az-close" popovertarget="{target}" '
        f'popovertargetaction="hide">{t("Fechar")}</button></div></div>'
    )


def _verdict(word: str, sentence: str, strip: str, ids: Iterator[str]) -> str:
    big = f"<b>{word}.</b>" if word else ""
    phrase = f"<p>{linkify_inline(sentence, [], {}, ids)}</p>" if sentence else ""
    return f'<div class="az-verdict"><div class="az-verdict-top">{big}{phrase}</div>{strip}</div>'


def _picture(name: str, image: str | None, ids: Iterator[str]) -> str:
    """Imagem da carta, que amplia no toque; sem imagem, o nome no lugar dela."""
    label = html.escape(name, quote=True)
    face = (
        f'<img src="{html.escape(image, quote=True)}" alt="{label}" loading="lazy">'
        if image
        else f'<span class="az-noart">{label}</span>'
    )
    return card_html(name, image, ids, face=face)


def card_strip(cards: list[dict], ids: Iterator[str]) -> str:
    """Até quatro cartas lado a lado."""
    shown = [c for c in cards if c.get("image_url")][:STRIP_CARDS]
    pictures = "".join(_picture(c["name"], c["image_url"], ids) for c in shown)
    return f'<div class="az-strip">{pictures}</div>' if pictures else ""


def _folded(label: str, body: str) -> str:
    return f'<details class="az-more"><summary>{html.escape(label)}</summary>{body}</details>'


def card_grid(cards: list[dict], ids: Iterator[str]) -> str:
    """Imagens de um pacote de cartas; as que passam de doze abrem no toque."""

    def grid(group: list[dict]) -> str:
        pictures = "".join(_picture(c["name"], c.get("image_url"), ids) for c in group)
        return f'<div class="az-grid">{pictures}</div>'

    if not cards:
        return ""
    rest = cards[GRID_CARDS:]
    more = _folded(t("Mais {count} cartas", count=len(rest)), grid(rest)) if rest else ""
    return grid(cards[:GRID_CARDS]) + more


def swap_rows(swaps: list[dict[str, str]], images: dict[str, str], ids: Iterator[str]) -> str:
    """Trocas com as duas imagens: a que sai, apagada, e a que entra.

    `images` vai do nome em minúsculas ao endereço da imagem.
    """

    def row(swap: dict[str, str]) -> str:
        out, new = swap["out"], swap["into"]
        why_out = f"<small>{html.escape(swap['why_out'])}</small>" if swap["why_out"] else ""
        why_in = f"<small>{html.escape(swap['why_in'])}</small>" if swap["why_in"] else ""
        return (
            f'<div class="az-swap"><div class="out">{_picture(out, images.get(out.lower()), ids)}</div>'
            f'<div>{_picture(new, images.get(new.lower()), ids)}</div>'
            f"<p><span>{t('Sai')}</span> <s>{html.escape(out)}</s>{why_out}"
            f"<span>{t('Entra')}</span> <b>{html.escape(new)}</b>{why_in}</p></div>"
        )

    rest = swaps[VISIBLE_SWAPS:]
    shown = "".join(map(row, swaps[:VISIBLE_SWAPS]))
    more = (
        _folded(t("Mais {count} trocas", count=len(rest)), "".join(map(row, rest)))
        if rest
        else ""
    )
    return f'<div class="az-swaps">{shown}{more}</div>'


def _author(name: str) -> str:
    return f"<small>{html.escape(name)}</small>" if name else ""


def _judge_bubble(body: str, author: str) -> str:
    return f'<div class="az-msg az-judge">{_author(author)}{body}</div>' if body else ""


def judge_answer(
    answer: str,
    cards: list[dict],
    rules: dict[str, str],
    ids: Iterator[str],
    *,
    author: str = "",
    language: str | None = None,
) -> str:
    """Balão do juiz: veredito e cartas à vista; a explicação abre no toque.

    `language` é o idioma em que a resposta foi escrita, para a leitura em voz alta.
    """
    word, sentence, rest = split_verdict(answer)
    strip = card_strip(cards, ids)
    if not (word or sentence):
        body = linkify_known_cards(rest, cards, rules, ids)
        return _judge_bubble(strip + body + speech.button(rest, language=language), author)
    verdict = f"{word}. {sentence}" if word else sentence
    top = _verdict(word, sentence, strip, ids) + speech.button(verdict, rest, language=language)
    more = (
        _folded(t("Explicação"), linkify_known_cards(rest, cards, rules, ids)) if rest else ""
    )
    return _judge_bubble(top + more, author)


def folded_list(body: str) -> str:
    return _folded(t("Listas e preços"), body)


def judge_draft(answer: str, ids: Iterator[str], *, author: str = "") -> str:
    """Resposta ainda sendo escrita; pronta a frase principal, mostra só ela."""
    word, sentence, rest = split_verdict(answer)
    if sentence and rest:
        return _judge_bubble(_verdict(word, sentence, "", ids), author)
    return _judge_bubble(linkify_known_cards(without_opening(answer), [], {}, ids), author)


def reply(body: str) -> str:
    """Balão de resposta com HTML já pronto."""
    return f'<div class="az-msg">{body}</div>'


def message(text: str, *, mine: bool = False, author: str = "") -> str:
    """Balão de conversa com texto puro."""
    first, _, rest = text.strip().partition("\n")
    body = replace_mana_symbols_escaped(text.strip())
    if rest.count("\n") >= LONG_MESSAGE_LINES:
        # Uma lista colada inteira empurraria a resposta para longe.
        body = f"<details><summary>{html.escape(first)}</summary>{html.escape(rest.strip())}</details>"
    return f'<div class="az-msg{" mine" if mine else ""}">{_author(author)}{body}</div>'


def _price(row: dict) -> str:
    return format_brl_label(row.get("line_brl"))


def estimate_note(rows: list[dict]) -> str:
    estimated = sum(1 for r in rows if r.get("estimated"))
    if not estimated:
        return ""
    return t(
        "{count} preço(s) são estimativas, porque a LigaMagic não informou o valor real.",
        count=estimated,
    )


def list_total(rows: list[dict]) -> str:
    """Total de uma lista, com o que ficou de fora ou é estimado."""
    total = sum(r["line_brl"] or 0 for r in rows)
    missing = sum(r["line_brl"] is None for r in rows)
    notes = [t("{count} carta(s) sem preço, fora do total.", count=missing)] if missing else []
    notes += [estimate_note(rows)] if estimate_note(rows) else []
    small = f"<small>{' '.join(notes)}</small>" if notes else ""
    shown = t("Total desta lista: {total}", total=format_brl_label(total))
    return f'<p class="az-total">{shown}{small}</p>'


def _section_title(title: str, rows: list[dict]) -> str:
    count = sum(int(r["qty"]) for r in rows)
    total = sum(r["line_brl"] or 0 for r in rows)
    return f"<h4>{html.escape(title)} <span>{count} · {format_brl_label(total)}</span></h4>"


def deck_list(sections: list[tuple[str, list[dict]]], ids: Iterator[str]) -> str:
    """Deck em texto: quantidade, nome (abre a carta) e preço."""
    parts = []
    for title, rows in sections:
        lines = "".join(
            f'<div class="az-row"><b>{int(r["qty"])}</b>'
            f'{card_html(r["name"], r.get("image_url"), ids)}<em>{_price(r)}</em></div>'
            for r in rows
        )
        long = ' class="long"' if len(rows) > 14 else ""
        parts.append(f"<section{long}>{_section_title(title, rows)}{lines}</section>")
    return f'<div class="az-list">{"".join(parts)}</div>'


def deck_piles(sections: list[tuple[str, list[dict]]], ids: Iterator[str]) -> str:
    """Deck em pilhas de imagens; o preço aparece na carta ampliada."""
    parts = []
    for title, rows in sections:
        cards = []
        for r in rows:
            image = r.get("image_url")
            name = html.escape(r["name"], quote=True)
            face = (
                f'<img src="{html.escape(image, quote=True)}" alt="{name}" loading="lazy">'
                if image
                else f"<span>{name}</span>"
            )
            card = card_html(r["name"], image, ids, face=face, note=f"{r['name']}, {_price(r)}")
            if int(r["qty"]) > 1:
                badge = f'<span class="az-qty">{int(r["qty"])}x</span>'
                card = card.removesuffix("</span>") + badge + "</span>"
            cards.append(card)
        parts.append(f"<section>{_section_title(title, rows)}{''.join(cards)}</section>")
    return f'<div class="az-piles">{"".join(parts)}</div>'


def deck_header(commander: dict | None, *, cards: int, total: float, missing: int, ids: Iterator[str]) -> str:
    title = html.escape(commander["name"]) if commander else t("Seu deck")
    art = ""
    if commander and commander.get("image_url"):
        url = html.escape(commander["image_url"], quote=True)
        art = card_html(
            commander["name"], commander["image_url"], ids, face=f'<img src="{url}" alt="{title}">'
        )
    unpriced = f"<p>{t('{count} sem preço', count=missing)}</p>" if missing else ""
    count = t("{count} de 100 cartas", count=cards)
    price = t("{total} no total", total=format_brl_label(total))
    return (
        f'<div class="az-head">{art}<div><h1>{title}</h1><p>{count}</p>'
        f"<p>{price}</p>{unpriced}</div></div>"
    )


def mana_curve(rows: list[dict]) -> str:
    """Quantas cartas há em cada custo de mana, sem os terrenos."""
    counts = [0] * 8
    for r in rows:
        if "land" in (r.get("type_line") or "").split("//")[0].lower() or r.get("cmc") is None:
            continue
        counts[min(int(r["cmc"]), 7)] += int(r["qty"])
    if not any(counts):
        return ""
    top, first = max(counts), 0 if counts[0] else 1
    bars = "".join(
        f'<div>{n}<i style="height:{round(44 * n / top)}px"></i>'
        f"<span>{'7+' if cost == 7 else cost}</span></div>"
        for cost, n in enumerate(counts[first:], first)
    )
    return f'<div class="az-curve" role="img" aria-label="{t("Curva de mana")}">{bars}</div>'


# Humores do mascote (`ui/skins.py`): carregando, pensando e esperando a pessoa.
SPINS, THINKS, LOOKS = "spins", "thinks", "looks"


def mascot(mood: str = "") -> str:
    """O símbolo com vida; sem humor, só pisca."""
    return f'<span class="az-mascot {mood}" aria-hidden="true"></span>'


def progress(text: str, mood: str = SPINS) -> str:
    """Etapa de uma espera: o mascote gira ao carregar e matuta enquanto a IA responde."""
    return f'<div class="az-doing" role="status">{mascot(mood)}{html.escape(text)}</div>'


def empty(title: str, text: str) -> str:
    return (
        f'<div class="az-empty">{mascot(LOOKS)}<b>{html.escape(title)}</b>'
        f"{html.escape(text)}</div>"
    )
