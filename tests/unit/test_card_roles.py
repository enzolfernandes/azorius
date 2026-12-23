"""Cartas reais com função conhecida."""

from __future__ import annotations

import pytest

from services.card_roles import classify_role

CARDS = [
    ("ramp", "Artifact", "{T}: Add {C}{C}."),  # Sol Ring
    ("ramp", "Sorcery", "Search your library for a basic land card, put that card onto the battlefield tapped, then shuffle."),  # Rampant Growth
    ("ramp", "Sorcery", "Search your library for up to two basic land cards, reveal those cards, put one onto the battlefield tapped and the other into your hand, then shuffle."),  # Cultivate
    ("ramp", "Sorcery", "Search your library for a Plains, Island, Swamp, or Mountain card, put it onto the battlefield tapped, then shuffle."),  # Farseek
    ("ramp", "Creature — Elf Druid", "{T}: Add one mana of any color."),  # Birds of Paradise
    ("ramp", "Enchantment", "Whenever an opponent casts a spell, that player may pay {1}. If the player doesn't, you create a Treasure token. (It's an artifact.)"),  # Smothering Tithe
    ("draw", "Sorcery", "Draw three cards."),  # Harmonize
    ("draw", "Enchantment", "Whenever an opponent casts a spell, you may draw a card unless that player pays {1}."),  # Rhystic Study
    ("draw", "Sorcery", "You draw two cards and you lose 2 life."),  # Night's Whisper
    ("draw", "Creature — Elf", "Whenever this creature deals combat damage to a player, draw a card."),
    ("removal", "Instant", "Exile target creature. Its controller gains life equal to its power."),  # Swords
    ("removal", "Instant", "Counter target spell."),  # Counterspell
    ("removal", "Instant", "Destroy target permanent. Its controller creates a 3/3 green Beast creature token."),  # Beast Within
    ("removal", "Instant", "Return target nonland permanent you don't control to its owner's hand.\nOverload {6}{U}"),  # Cyclonic Rift
    ("removal", "Instant", "Lightning Bolt deals 3 damage to any target."),
    ("board_wipe", "Sorcery", "Destroy all creatures. They can't be regenerated."),  # Wrath of God
    ("board_wipe", "Sorcery", "As an additional cost to cast this spell, pay X life.\nAll creatures get -X/-X until end of turn."),  # Toxic Deluge
    ("board_wipe", "Sorcery", "Choose one or more —\n• Exile all artifacts.\n• Exile all creatures."),  # Farewell
    ("board_wipe", "Sorcery", "Blasphemous Act deals 13 damage to each creature."),
    ("synergy", "Creature — Human Shaman", "When this creature enters, you may return target card from your graveyard to your hand."),  # Eternal Witness
    ("synergy", "Creature — Elf Noble", "Each creature you control gets +1/+1."),
    ("synergy", "Instant", "Exile target creature you control, then return that card to the battlefield under your control."),  # Ephemerate
    ("synergy", "Creature", "Whenever an opponent draws a card, this creature deals 1 damage to that player."),
    ("synergy", "Artifact", "Exile all cards from all graveyards."),
    ("land", "Land", "{T}: Add {C}."),
    # Textos reais que a geração com dados do Scryfall classificou errado.
    ("draw", "Artifact", "Whenever you discard a card, exile that card from your graveyard.\n{2}, {T}: Draw a card, then discard a card.\n{4}, {T}, Sacrifice this artifact: Return all cards exiled with this artifact to their owner's hand."),  # Bag of Holding
    ("synergy", "Artifact — Vehicle", "{5}, Exile this Vehicle and four other artifact creatures you control: Create Mechtitan, a legendary 10/10 Construct artifact creature token. When that token leaves the battlefield, return all cards exiled with this Vehicle except this card to the battlefield tapped under their owners' control."),  # Mechtitan Core
    ("draw", "Artifact", "When this artifact enters, exile target card from a graveyard.\n{T}, Sacrifice this artifact: Exile each opponent's graveyard.\n{1}, {T}, Sacrifice this artifact: Draw a card."),  # Soul-Guide Lantern
    ("synergy", "Creature — Goblin", "Whenever another Goblin you control becomes blocked, sacrifice it. If you do, it deals 4 damage to each creature blocking it."),  # Ib Halfheart
    ("synergy", "Artifact", "Imprint — Whenever a nontoken creature dies, you may exile that card. If you do, return each other card exiled with this artifact to its owner's graveyard."),  # Mimic Vat
    ("board_wipe", "Instant", "Return all attacking creatures to their owner's hand."),  # Aetherize
    ("synergy", "Creature — Djinn Monk // Land", "Pinnacle Monk: When this creature enters, return target instant or sorcery card from your graveyard to your hand.\n---\nMystic Peak: As this land enters, you may pay 3 life. If you don't, it enters tapped.\n{T}: Add {R}."),
    ("draw", "Sorcery // Land", "Draw two cards."),
]


@pytest.mark.parametrize("role,type_line,oracle", CARDS)
def test_role(role, type_line, oracle):
    assert classify_role({"type_line": type_line, "oracle_text": oracle}) == role
