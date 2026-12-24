"""Parser de decklists no formato Azorius / Moxfield-lite.

Módulo puro: detecta cabeçalhos `# Categoria` e linhas `Nx Nome [...]`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from services.i18n import mark, t

HEADER_RE = re.compile(r"^#\s+(.+?)\s*$")
# 1x Sol Ring | 2x Path to Exile (cmm) [Removal]
CARD_LINE_RE = re.compile(
    r"^\s*(\d+)\s*[xX]\s+(.+?)\s*$"
)
# Listas coladas também usam "14 Island" (Moxfield, Arena, Archidekt). Só vale
# para texto colado: na prosa do assistente, "3 formas de vencer" não é carta.
PASTED_LINE_RE = re.compile(r"^(?:SB:\s*)?(\d+)\s*[xX]?\s+(.+?)\s*$")
# Edição e número de colecionador no fim da linha: "(CMM) 464 *F*".
_PRINTING_RE = re.compile(r"\s+\([A-Za-z0-9]{2,6}\)(?:\s+[A-Za-z0-9★†-]*\d[A-Za-z0-9★†-]*)?(?=\s|$)")
_PASTED_SECTION_RE = re.compile(
    r"^(?:#+|//)?\s*(deck|main ?deck|main ?board|commanders?|comandantes?|companion|"
    r"side ?board|maybe ?board|considering|tokens|about)\s*(?:\(\d+\))?\s*:?$",
    re.IGNORECASE,
)
# "Creatures (30)" ou "Terrenos (36):", sem marcador de seção.
_COUNTED_SECTION_RE = re.compile(r"^([^\d(]+?)\s*\(\d+\)\s*:?$")
# Seções que não fazem parte das 100 cartas.
_OUTSIDE_DECK = ("side", "maybe", "considering", "tokens", "about", "companion")
COMMANDER_SECTION = mark("Comandante")
# Títulos que a IA e o Mudar Bracket usam para o que sai e o que entra.
CUTS_SECTION = mark("Cortes")
ENTRIES_SECTION = mark("Entradas")
OUT_OF_DECK_RE = re.compile(r"^\s*(?:side|maybe)\s?board\s*$", re.IGNORECASE)
# Exportação do Archidekt: "1x Opt (dom) 60 [Instant,Draw{noDeck}] ^Tenho,#37d67a^".
# A primeira categoria decide se a carta está no deck.
_INLINE_CATEGORY_RE = re.compile(r"\[([^\[\]{},]+)((?:\{\w+\})*)[^\[\]]*\]\s*(?:\^[^^]*\^)?\s*$")
_CUT_WORDS = frozenset(
    "corte cortes cortar saída saídas saida saidas sai saem retirar cut cuts".split()
)


@dataclass
class DecklistBlock:
    title: str
    lines: list[str] = field(default_factory=list)
    cards: list[tuple[int, str]] = field(default_factory=list)  # (qty, name)


@dataclass
class ParsedDeckMessage:
    """Resultado do parse de uma mensagem do assistente."""

    prose_before: str
    blocks: list[DecklistBlock]
    prose_after: str
    raw: str

    @property
    def has_structured_list(self) -> bool:
        return bool(self.blocks)


def is_cut_section(title: str) -> bool:
    """True para blocos com cartas a retirar ("# Cortes", "# Saídas")."""
    words = re.findall(r"\w+", (title or "").lower())
    return bool(_CUT_WORDS.intersection(words)) and not is_entry_section(title)


def is_entry_section(title: str) -> bool:
    """True para o bloco do que entra no deck ("# Entradas", "# Additions")."""
    words = re.findall(r"\w+", (title or "").lower())
    return bool(words) and words[0].startswith(("entra", "addition"))


def safe_section_title(title: str) -> str:
    """Título que sobrevive à leitura da lista colada.

    "# Tokens" seria pulada e "# Cuts" retiraria as cartas do deck.
    """
    title = " ".join((title or "").split())
    if not title or is_cut_section(title):
        return t("Outros")
    if _PASTED_SECTION_RE.match(title):
        return t("Categoria {title}", title=title)
    return title


def _clean_card_name(rest: str) -> str:
    """Tira edição, acabamento e tags, deixando o nome para busca."""
    name = _PRINTING_RE.sub(" ", rest)
    name = re.sub(r"\s*\[[^\]]*\]\s*", " ", name)
    name = re.sub(r"\s*\([^)]*\)\s*", " ", name)
    name = re.sub(r"\s+\*\w+\*", " ", name)
    name = re.sub(r"\s+[#^].*$", " ", name)
    return re.sub(r"\s+", " ", name).strip()


def parse_card_line(line: str) -> tuple[int, str] | None:
    """Extrai (quantidade, nome) de uma linha Nx Nome; None se inválida."""
    match = CARD_LINE_RE.match(line.strip())
    if not match:
        return None
    qty = int(match.group(1))
    name = _clean_card_name(match.group(2))
    if qty < 1 or not name:
        return None
    return qty, name


def parse_decklist_text(text: str) -> ParsedDeckMessage:
    """Parte texto em prosa + blocos `# Header` com linhas de carta."""
    raw = text or ""
    lines = raw.splitlines()
    blocks: list[DecklistBlock] = []
    current: DecklistBlock | None = None
    before: list[str] = []
    after: list[str] = []
    seen_block = False

    for line in lines:
        header = HEADER_RE.match(line.strip())
        if header:
            seen_block = True
            if current is not None:
                blocks.append(current)
            current = DecklistBlock(title=header.group(1).strip())
            continue

        card = parse_card_line(line)
        if current is not None and card is not None:
            qty, name = card
            current.lines.append(line.rstrip())
            current.cards.append((qty, name))
            continue

        if current is not None and line.strip() == "":
            # Linha em branco encerra o bloco atual.
            blocks.append(current)
            current = None
            continue

        if current is not None and card is None and line.strip():
            # Texto solto dentro de um bloco — encerra bloco e vai para prosa.
            blocks.append(current)
            current = None
            after.append(line)
            continue

        if not seen_block:
            before.append(line)
        else:
            after.append(line)

    if current is not None:
        blocks.append(current)

    # Só considera estruturado se houver ao menos um bloco com cartas.
    blocks = [b for b in blocks if b.cards]
    return ParsedDeckMessage(
        prose_before="\n".join(before).strip(),
        blocks=blocks,
        prose_after="\n".join(after).strip(),
        raw=raw,
    )


def parse_pasted_sections(text: str) -> list[tuple[str, int, str]]:
    """Lê lista colada em (seção, quantidade, nome), somando repetições.

    Aceita "14x Island", "14 Island", "1 Sol Ring (CMM) 464" e nomes soltos.
    Sideboard, maybeboard e afins ficam de fora. Sem títulos de seção, vale a
    categoria entre colchetes no fim da linha.
    """
    section = "Deck"
    skipping = False
    order: list[tuple[str, str]] = []
    totals: dict[tuple[str, str], tuple[int, str]] = {}
    inline_sections: dict[str, str] = {}
    for line in (text or "").splitlines():
        stripped = line.strip().lstrip("-*•").strip()
        if not stripped:
            continue
        known = _PASTED_SECTION_RE.match(stripped)
        if known:
            title = known.group(1).lower()
            skipping = title.startswith(_OUTSIDE_DECK)
            section = COMMANDER_SECTION if title.startswith("com") else "Deck"
            continue
        if stripped.startswith(("#", "//")):
            skipping = False
            section = stripped.lstrip("#/").strip() or "Deck"
            continue
        counted = _COUNTED_SECTION_RE.match(stripped)
        if counted:
            skipping = False
            section = counted.group(1)
            continue
        if skipping or stripped.upper().startswith("SB:"):
            continue
        card_section = section
        inline = _INLINE_CATEGORY_RE.search(stripped)
        if inline:
            category = inline.group(1).strip()
            if "{noDeck}" in inline.group(2) or OUT_OF_DECK_RE.match(category):
                continue
            if section == "Deck":
                card_section = (
                    COMMANDER_SECTION if category == "Commander" else safe_section_title(category)
                )
        match = PASTED_LINE_RE.match(stripped)
        qty = int(match.group(1)) if match else 1
        name = _clean_card_name(match.group(2) if match else stripped)
        if qty < 1 or len(name) < 2:
            continue
        if card_section != section:
            # Outra impressão da mesma carta, mesmo em outra categoria: soma.
            card_section = inline_sections.setdefault(name.lower(), card_section)
        key = (card_section, name.lower())
        if key not in totals:
            order.append(key)
            totals[key] = (0, name)
        totals[key] = (totals[key][0] + qty, totals[key][1])
    return [(key[0], *totals[key]) for key in order]


def parse_pasted_decklist(text: str) -> list[tuple[int, str]]:
    """Lista colada como (quantidade, nome), sem as seções."""
    return [(qty, name) for _section, qty, name in parse_pasted_sections(text)]


def normalize_pasted_text(text: str, names: dict[str, str] | None = None) -> str:
    """Reescreve a lista colada no formato do app: "# Seção" e "Nx Nome".

    `names` troca o nome colado (em minúsculas) pelo oficial em inglês.
    """
    lines: list[str] = []
    current: str | None = None
    for section, qty, name in parse_pasted_sections(text):
        if section != current:
            if lines:
                lines.append("")
            lines.append(f"# {t(section) if section == COMMANDER_SECTION else section}")
            current = section
        lines.append(f"{qty}x {(names or {}).get(name.lower(), name)}")
    return "\n".join(lines)
