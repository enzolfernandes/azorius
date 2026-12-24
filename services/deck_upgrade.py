"""Análise heurística de decklist colada (gaps por pacote).

Módulo puro: normaliza via Scryfall (identidade/oracle) e precifica em R$
via LigaMagic. Orçamento do mercado Brasil não usa USD.
Metas de pacote vêm de services.deck_composition.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from services.card_roles import LAND, classify_role
from services.deck_composition import (
    PACKAGE_LABELS_PT,
    PACKAGE_RANGES,
    format_range,
    gaps_from_counts,
)
from services.deck_engine import price_source
from services.decklist_parse import CUTS_SECTION, ENTRIES_SECTION, parse_pasted_decklist
from services.i18n import t
from services.ligamagic_prices import fetch_ligamagic_brl
from services.prices import resolve_brl_price
from services.scryfall_api import (
    fetch_card_market_info,
    fetch_card_rulings,
    fetch_commander,
    prefetch_cards,
)


_SOURCE_NOTE = {
    "ligamagic": "preços da LigaMagic",
    "estimated": "preços estimados, a LigaMagic não respondeu",
    "mixed": "parte da LigaMagic, parte estimada",
    None: "nenhum preço encontrado",
}


def normalize_decklist(text: str) -> dict[str, Any]:
    """Parse + Scryfall (nome) + LigaMagic (R$): entradas, gaps e total BRL."""
    parsed = parse_pasted_decklist(text)
    prefetch_cards([name for _qty, name in parsed])
    resolved: list[dict[str, Any]] = []
    missing: list[str] = []
    names: dict[str, str] = {}
    unpriced: list[str] = []
    by_package: dict[str, list[dict[str, Any]]] = defaultdict(list)
    total_brl = 0.0

    for qty, name in parsed:
        info = fetch_card_market_info(name)
        if info is None:
            missing.append(name)
            continue
        names[name.lower()] = info["name"]
        if "basic" in info.get("type_line", "").lower().split():
            brl, source = 0.0, None
        else:
            brl, source = resolve_brl_price(
                ligamagic_brl=fetch_ligamagic_brl(info["name"]), usd=info.get("usd")
            )
        entry = {
            "qty": qty,
            "name": info["name"],
            "mana_cost": info.get("mana_cost", ""),
            "cmc": info.get("cmc", 0.0),
            "brl": brl,
            "source": source,
            "type_line": info.get("type_line", ""),
            "oracle_text": info.get("oracle_text", ""),
        }
        if brl is None:
            unpriced.append(info["name"])
        else:
            total_brl += float(brl) * qty
        role = classify_role(entry)
        pkg = "lands" if role == LAND else role
        entry["package"] = pkg
        resolved.append(entry)
        by_package[pkg].append(entry)

    counts = {pkg: sum(c["qty"] for c in cards) for pkg, cards in by_package.items()}
    gaps = gaps_from_counts(counts)

    total_cards = sum(e["qty"] for e in resolved)
    return {
        "entries": resolved,
        "missing": missing,
        "names": names,
        "unpriced": unpriced,
        "by_package": {k: list(v) for k, v in by_package.items()},
        "counts": counts,
        "gaps": gaps,
        "total_cards": total_cards,
        "total_brl": round(total_brl, 2),
        "currency": "BRL",
        "price_source": price_source(e["source"] for e in resolved),
    }


def _fetch_commanders(names: str) -> dict[str, Any] | None:
    """Um comandante, ou parceiros "A + B" com as identidades somadas."""
    found = [fetch_commander(name) for name in names.split(" + ")]
    if not all(found):
        return None
    colors = {color for c in found for color in c.get("color_identity") or []}
    return {"name": " + ".join(c["name"] for c in found), "color_identity": sorted(colors)}


def build_upgrade_brief(
    pasted_text: str,
    *,
    commander_name: str | None = None,
    bracket: int | None = None,
    budget_note: str = "",
) -> tuple[str, dict[str, Any]]:
    """Monta contexto estruturado para o LLM no modo melhoria."""
    analysis = normalize_decklist(pasted_text)
    commander = _fetch_commanders(commander_name) if commander_name else None

    lines = ["## AUDITORIA DE DECK (Python — fatos, não inventar)"]
    if commander:
        lines.append(
            f"Comandante: {commander['name']} | CI: {','.join(commander.get('color_identity') or []) or 'C'}"
        )
        for name in commander["name"].split(" + "):
            notes = (fetch_card_rulings(name) or {}).get("rulings")
            if notes is None:
                lines.append(f"Notas oficiais de {name}: a busca falhou, não conferidas.")
            elif notes:
                lines.append(f"Notas oficiais de {name}:")
                lines += [f"- {note}" for note in notes]
    elif commander_name:
        lines.append(f"Comandante informado (não resolvido): {commander_name}")
    if bracket:
        lines.append(f"Bracket alvo: {bracket}")
    if budget_note:
        lines.append(f"Orçamento (R$ / texto do jogador): {budget_note}")

    lines.append(f"Cartas resolvidas: {analysis['total_cards']} (meta Commander ~99+1)")
    lines.append(
        f"Valor da lista: R$ {analysis['total_brl']} "
        f"(só cartas com preço; {_SOURCE_NOTE[analysis['price_source']]})"
    )
    if analysis["missing"]:
        lines.append("Não encontradas no Scryfall: " + ", ".join(analysis["missing"][:20]))
    if analysis["unpriced"]:
        lines.append(
            "Sem preço em R$ (não inventar): "
            + ", ".join(analysis["unpriced"][:20])
        )

    lines.append("### Contagem por pacote (template)")
    for pkg, (lo, hi) in PACKAGE_RANGES.items():
        have = analysis["counts"].get(pkg, 0)
        label = PACKAGE_LABELS_PT.get(pkg, pkg)
        lines.append(f"- {label} ({pkg}): {have} (alvo {format_range(lo, hi)})")
    for pkg, count in sorted(analysis["counts"].items()):
        if pkg in PACKAGE_RANGES:
            continue
        lines.append(f"- {pkg}: {count}")

    if analysis["gaps"]:
        lines.append("### Gaps (heurística vs mínimo da faixa)")
        for gap in analysis["gaps"]:
            label = PACKAGE_LABELS_PT.get(gap["package"], gap["package"])
            lines.append(
                f"- {label}: tem {gap['have']}, alvo {gap['target_label']} "
                f"(faltam ~{gap['deficit']} para o mínimo)"
            )
    else:
        lines.append("### Gaps: nenhum déficit óbvio nos pacotes medidos.")

    lines.append("### Lista atual (Nx Nome · R$ unitário)")
    for entry in analysis["entries"]:
        brl = entry.get("brl")
        price_bit = f" · R$ {brl:.2f}" if brl is not None else " · sem preço BRL"
        lines.append(f"{entry['qty']}x {entry['name']}{price_bit}")

    lines.append(
        "\n## INSTRUÇÕES\n"
        "1. Foque em upgrades por pacote com déficit; sugira cortes e entradas.\n"
        "2. Orçamento só em R$. Use tools de preço; sem preço → "
        "não invente e não mencione dólar.\n"
        f"3. Saída no formato Nx Nome: o que sai vai em `# {t(CUTS_SECTION)}` e o que entra "
        f"em `# {t(ENTRIES_SECTION)}`.\n"
        "4. Não invente cartas fora da identidade se o comandante estiver claro."
    )
    return "\n".join(lines), analysis
