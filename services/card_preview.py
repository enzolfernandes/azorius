"""Texto do chat em HTML: nomes de cartas e números de regra que abrem ao toque.

Módulo puro de apresentação auxiliar, sem Streamlit. A arte abre no `popover`
nativo do navegador: funciona no toque e no teclado, sem JavaScript, e nenhuma
caixa da página corta a imagem.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterable, Iterator
from urllib.parse import urlsplit

from services import i18n
from services.i18n import t
from services.mana_symbols import MANA_SYMBOL_RE, mana_symbol_img_html

RULE_NUMBER = r"\d{3}\.\d{1,3}[a-z]?"
WEB_LINK = re.compile(r"\[([^\[\]]+)\]\((https?://[^\s()<>\[\]\"]+)\)")


def popover_ids(prefix: str) -> Iterator[str]:
    """Identificadores únicos na página; `prefix` separa uma mensagem da outra."""
    n = 0
    while True:
        n += 1
        yield f"az-{prefix}-{n}"


def _popover(target: str, body: str) -> str:
    # Botão de fechar à vista: nem todo celular fecha ao tocar fora.
    return (
        f'<span class="az-pop" id="{target}" popover="auto">{body}<button type="button" '
        f'popovertarget="{target}" popovertargetaction="hide">{t("Fechar")}</button></span>'
    )


def card_html(
    name: str,
    image_url: str | None,
    ids: Iterator[str],
    *,
    face: str | None = None,
    note: str = "",
) -> str:
    """Carta que abre ampliada. `face` é o HTML visível; sem ele, o nome."""
    label = html.escape(name)
    shown = face or label
    if not image_url and not note:
        return f'<span class="az-card">{shown}</span>'
    target = next(ids)
    art = (
        f'<img src="{html.escape(image_url, quote=True)}" alt="{label}" loading="lazy">'
        if image_url
        else ""
    )
    caption = f"<em>{html.escape(note)}</em>" if note else ""
    return (
        f'<span class="az-card"><button type="button" popovertarget="{target}">{shown}</button>'
        f"{_popover(target, art + caption)}</span>"
    )


def rule_html(number: str, text: str, ids: Iterator[str]) -> str:
    """Número de regra que abre o texto oficial (em inglês)."""
    target = next(ids)
    return (
        f'<span class="az-rule"><button type="button" popovertarget="{target}">{number}</button>'
        f"{_popover(target, html.escape(text))}</span>"
    )


def format_brl_label(brl: float | None) -> str:
    """R$ 12,50 (R$ 12.50 em inglês) ou — se ausente."""
    if brl is None:
        return "—"
    try:
        value = float(brl)
    except (TypeError, ValueError):
        return "—"
    return i18n.money(value)


def _name_lookup(cards: Iterable[dict]) -> dict[str, dict]:
    """Mapa lower(name) -> card (com image_url)."""
    out: dict[str, dict] = {}
    for card in cards:
        name = (card.get("name") or "").strip()
        if name:
            out[name.lower()] = card
    return out


def _format_mana_and_escape(text: str) -> str:
    """Ícones de mana + escape HTML (sem markdown)."""
    if not text:
        return ""
    slots: list[str] = []

    def _park(html_snippet: str) -> str:
        slots.append(html_snippet)
        return f"\x00{len(slots) - 1}\x00"

    working = MANA_SYMBOL_RE.sub(
        lambda m: _park(mana_symbol_img_html(m.group(0))), text
    )
    working = html.escape(working)
    for i, snippet in enumerate(slots):
        working = working.replace(f"\x00{i}\x00", snippet)
    return working


def _linkify_plain(
    text: str, lookup: dict[str, dict], rules: dict[str, str], ids: Iterator[str]
) -> str:
    """Marca cartas conhecidas, regras existentes e mana num trecho sem **negrito**."""
    names = sorted(lookup, key=len, reverse=True)
    pattern = re.compile(
        r"(?<![\w.])(?:(?P<rule>" + RULE_NUMBER + r")(?!\w)|(?P<card>"
        + ("|".join(re.escape(n) for n in names) or r"(?!)")
        + r")(?!\w))",
        re.IGNORECASE,
    )
    parts: list[str] = []
    last = 0
    for match in pattern.finditer(text):
        parts.append(_format_mana_and_escape(text[last : match.start()]))
        number = match.group("rule")
        if number:
            rule = rules.get(number)
            parts.append(rule_html(number, rule, ids) if rule else number)
        else:
            card = lookup[match.group("card").lower()]
            name = card.get("name") or match.group("card")
            parts.append(card_html(name, card.get("image_url"), ids))
        last = match.end()
    parts.append(_format_mana_and_escape(text[last:]))
    return "".join(parts)


def _link_html(label: str, url: str) -> str:
    """Link com o site sempre à vista: o rótulo pode ter vindo de uma página qualquer."""
    site = (urlsplit(url).hostname or "").removeprefix("www.")
    return (
        f'<a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">'
        f"{html.escape(label)}</a> ({html.escape(site)})"
    )


def _linkify_inline(
    text: str, lookup: dict[str, dict], rules: dict[str, str], ids: Iterator[str]
) -> str:
    """Links e negrito markdown primeiro; depois cartas, regras e mana."""
    link = WEB_LINK.search(text or "")
    if link:
        before, after = text[: link.start()], text[link.end() :]
        return (
            _linkify_inline(before, lookup, rules, ids)
            + _link_html(link.group(1), link.group(2))
            + _linkify_inline(after, lookup, rules, ids)
        )
    out: list[str] = []
    for chunk in re.split(r"(\*\*.+?\*\*)", text or ""):
        if chunk.startswith("**") and chunk.endswith("**") and len(chunk) > 4:
            out.append(f"<strong>{_linkify_plain(chunk[2:-2], lookup, rules, ids)}</strong>")
        else:
            out.append(_linkify_plain(chunk, lookup, rules, ids))
    return "".join(out)


def linkify_inline(
    text: str, cards: Iterable[dict], rules: dict[str, str], ids: Iterator[str]
) -> str:
    """Uma linha de texto, sem parágrafo em volta."""
    return _linkify_inline(text, _name_lookup(cards), rules, ids)


def linkify_known_cards(
    text: str, cards: Iterable[dict], rules: dict[str, str], ids: Iterator[str]
) -> str:
    """Converte prosa em HTML legível com cartas e regras marcadas e mana em ícones."""
    if not text:
        return ""
    lookup = _name_lookup(cards)

    def inline(value: str) -> str:
        return _linkify_inline(value, lookup, rules, ids)

    lines = text.replace("\r\n", "\n").split("\n")
    blocks: list[str] = []
    # ul: list[str]; ol: list[tuple[int, str]] (número original do markdown)
    list_buf: list = []
    list_ordered: bool | None = None

    def flush_list() -> None:
        nonlocal list_buf, list_ordered
        if not list_buf:
            return
        if list_ordered:
            items = "".join(
                f'<li value="{num}">{content}</li>' for num, content in list_buf
            )
            blocks.append(f"<ol>{items}</ol>")
        else:
            items = "".join(f"<li>{content}</li>" for content in list_buf)
            blocks.append(f"<ul>{items}</ul>")
        list_buf = []
        list_ordered = None

    for raw in lines:
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            flush_list()
            continue

        header = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if header:
            flush_list()
            level = len(header.group(1))
            blocks.append(
                f"<h{level}>{inline(header.group(2))}</h{level}>"
            )
            continue

        ul = re.match(r"^[-*]\s+(.+)$", stripped)
        if ul:
            if list_ordered is True:
                flush_list()
            list_ordered = False
            list_buf.append(inline(ul.group(1)))
            continue

        ol = re.match(r"^(\d+)\.\s+(.+)$", stripped)
        if ol:
            if list_ordered is False:
                flush_list()
            list_ordered = True
            list_buf.append((int(ol.group(1)), inline(ol.group(2))))
            continue

        flush_list()
        blocks.append(f"<p>{inline(stripped)}</p>")

    flush_list()
    return f'<div class="az-text">{"".join(blocks)}</div>'
