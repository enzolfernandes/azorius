"""Montagem acumulada da decklist a partir das mensagens do Deckbuilder.

Módulo puro: parseia `# Categoria` / `Nx Nome` e consolida por nome.
"""

from __future__ import annotations

from collections import OrderedDict

from services.decklist_parse import (
    is_cut_section,
    parse_card_line,
    parse_decklist_text,
)

# Mensagens do usuário que começam um deck novo na mesma conversa.
AUTOPILOT_MARKER = "[Geração rápida]"
UPGRADE_MARKER = "Quero melhorar esta lista"
BRACKET_MARKER = "Quero mudar o bracket desta lista"


def extract_entries_from_text(text: str) -> list[tuple[str, int, str]]:
    """Extrai (seção, qty, nome) de uma mensagem."""
    parsed = parse_decklist_text(text or "")
    entries: list[tuple[str, int, str]] = []
    for block in parsed.blocks:
        for qty, name in block.cards:
            entries.append((block.title, qty, name))
    if entries:
        return entries

    # Fallback: linhas Nx Nome sem header.
    for line in (text or "").splitlines():
        card = parse_card_line(line)
        if card:
            qty, name = card
            entries.append(("Outros", qty, name))
    return entries


_BASICS = frozenset({"plains", "island", "swamp", "mountain", "forest", "wastes"})


def _key(name: str) -> str:
    """Cartas de duas faces são citadas pelo nome inteiro ou só pela frente."""
    return name.split(" // ")[0].strip().lower()


def merge_entries(
    current: list[dict],
    new_entries: list[tuple[str, int, str]],
) -> list[dict]:
    """Mescla entradas novas na lista acumulada.

    Mesmo nome (case-insensitive): mantém qty máxima e seção mais recente.
    Entradas em seções de corte ("# Cortes") saem da lista.
    """
    by_key: OrderedDict[str, dict] = OrderedDict()
    for item in current or []:
        name = (item.get("name") or "").strip()
        if not name:
            continue
        key = _key(name)
        by_key[key] = {
            "name": name,
            "qty": int(item.get("qty") or 1),
            "section": (item.get("section") or "Outros").strip() or "Outros",
        }

    for section, qty, name in new_entries:
        name = (name or "").strip()
        if not name or qty < 1:
            continue
        key = _key(name)
        section = (section or "Outros").strip() or "Outros"
        if is_cut_section(section):
            if key in by_key:
                by_key[key]["qty"] -= int(qty)
                if by_key[key]["qty"] < 1:
                    del by_key[key]
            continue
        if key in by_key and key in _BASICS and section.lower().startswith("entra"):
            # "# Entradas" com básico soma: "2x Island" são duas a mais.
            by_key[key]["qty"] += int(qty)
            continue
        if key in by_key:
            prev = by_key[key]
            by_key[key] = {
                "name": prev["name"],
                "qty": max(int(prev["qty"]), int(qty)),
                "section": section,
            }
        else:
            by_key[key] = {"name": name, "qty": int(qty), "section": section}

    return list(by_key.values())


def rebuild_from_messages(messages: list[dict]) -> list[dict]:
    """Reconstrói a lista a partir da conversa.

    Geração rápida e lista colada começam um deck novo; o resto acumula.
    """
    assembled: list[dict] = []
    for msg in messages or []:
        text = str(msg.get("content") or "")
        if msg.get("role") == "user":
            if text.startswith(AUTOPILOT_MARKER):
                assembled = []
            elif text.startswith((UPGRADE_MARKER, BRACKET_MARKER)):
                assembled = merge_entries([], extract_entries_from_text(text))
        if msg.get("role") != "assistant":
            continue
        content = msg.get("content") or ""
        assembled = merge_entries(assembled, extract_entries_from_text(content))
    return assembled


def total_cards(assembled: list[dict]) -> int:
    return sum(int(item.get("qty") or 0) for item in assembled or [])


def group_by_section(assembled: list[dict]) -> list[tuple[str, list[dict]]]:
    """Agrupa preservando ordem de primeira aparição da seção."""
    order: list[str] = []
    groups: dict[str, list[dict]] = {}
    for item in assembled or []:
        section = (item.get("section") or "Outros").strip() or "Outros"
        if section not in groups:
            groups[section] = []
            order.append(section)
        groups[section].append(item)
    for section in order:
        groups[section].sort(key=lambda c: (c.get("name") or "").lower())
    return [(section, groups[section]) for section in order]


def format_export(assembled: list[dict]) -> str:
    """Texto importável `# Seção` + `Nx Nome`."""
    lines: list[str] = []
    for section, cards in group_by_section(assembled):
        lines.append(f"# {section}")
        for card in cards:
            lines.append(f"{int(card['qty'])}x {card['name']}")
        lines.append("")
    return "\n".join(lines).rstrip() + ("\n" if lines else "")
