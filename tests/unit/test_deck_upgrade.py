"""Auditoria da lista: comandantes parceiros."""

from __future__ import annotations

from services import deck_upgrade


def test_partners_join_their_color_identities(monkeypatch):
    colors = {"Tymna the Weaver": ["B", "W"], "Thrasios, Triton Hero": ["G", "U"]}
    monkeypatch.setattr(
        deck_upgrade,
        "fetch_commander",
        lambda name: {"name": name, "color_identity": colors[name]} if name in colors else None,
    )
    monkeypatch.setattr(deck_upgrade, "prefetch_cards", lambda names: None)

    brief, _ = deck_upgrade.build_upgrade_brief(
        "", commander_name="Tymna the Weaver + Thrasios, Triton Hero"
    )
    assert "Comandante: Tymna the Weaver + Thrasios, Triton Hero | CI: B,G,U,W" in brief

    brief, _ = deck_upgrade.build_upgrade_brief("", commander_name="Tymna the Weaver + Xyz")
    assert "Comandante informado (não resolvido): Tymna the Weaver + Xyz" in brief
