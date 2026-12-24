"""O que o comandante quer: tribos e temas lidos do texto dele.

Cada tema tem um padrão que o reconhece no comandante, outro que reconhece as
cartas que o ajudam e uma busca no Scryfall para trazer candidatas.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .i18n import mark, t

_REMINDER = re.compile(r"\([^)]*\)")

# Tipos usados como tribo. Os subtipos do próprio comandante entram à parte.
_TRIBES = """
Advisor Ally Angel Ape Archer Artificer Assassin Astartes Avatar Barbarian Bat Bear Beast Berserker
Bird Boar Cat Centaur Cleric Construct Cyberman Dalek Demon Detective Devil Dinosaur Djinn Dog Dragon
Drake Druid Dwarf Eldrazi Elemental Elephant Elf Faerie Fox Frog Fungus Gargoyle Giant Gnome Goblin God
Golem Gorgon Griffin Halfling Hamster Horror Horse Human Hydra Illusion Insect Jackal Kavu Kithkin Knight
Kobold Kor Kraken Leviathan Lizard Merfolk Mercenary Minion Minotaur Monk Mouse Mutant Myr Necron
Nightmare Ninja Noble Octopus Ogre Ooze Orc Otter Ox Peasant Pegasus Phoenix Phyrexian Pilot Pirate Plant
Praetor Rabbit Raccoon Ranger Rat Rebel Robot Rogue Samurai Saproling Satyr Scarecrow Scout Serpent Shade
Shaman Shapeshifter Shark Skeleton Sliver Snake Soldier Specter Sphinx Spider Spirit Spy Squid Squirrel
Survivor Thopter Tiefling Toy Treefolk Troll Turtle Tyranid Unicorn Vampire Vedalken Villain Wall Warlock
Warrior Werewolf Whale Wizard Wolf Wraith Wurm Zombie
""".split()

_IRREGULAR_PLURALS = {"Mouse": "Mice", "Fungus": "Fungi", "Ox": "Oxen"}


def _plural(tribe: str) -> str:
    if tribe in _IRREGULAR_PLURALS:
        return _IRREGULAR_PLURALS[tribe]
    if tribe.endswith("y"):
        return tribe[:-1] + "ies"
    if tribe.endswith(("lf", "rf")):
        return tribe[:-1] + "ves"
    if tribe.endswith(("s", "x", "ch", "sh")):
        return tribe + "es"
    return tribe + "s"


@dataclass(frozen=True)
class Theme:
    key: str
    label: str  # em português; quem mostra usa `name`
    card_pattern: re.Pattern[str]
    query: str
    tribe: str = ""

    @property
    def name(self) -> str:
        """O tema no idioma de quem lê."""
        return t(self.label, tribe=self.tribe)


# chave, rótulo, padrão no comandante, padrão na carta, busca no Scryfall
_THEMES: tuple[tuple[str, str, str, str, str], ...] = (
    (
        "tokens", mark("fichas"),
        r"\bcreates?\b[^.]*\btokens?\b|\btokens? you control\b|\bpopulate\b",
        r"\bcreates?\b[^.]*\bcreature tokens?\b|\bcreature tokens? you control\b|\bpopulate\b"
        r"|\btwice that many\b[^.]*\btokens?\b|\bcreatures you control get \+",
        '(o:"creature token" or o:"creature tokens" or o:"creatures you control get")',
    ),
    (
        "counters", mark("marcadores +1/+1"),
        r"\+1/\+1 counters?|\bproliferate\b",
        r"\+1/\+1 counters?|\bproliferate\b|\bcounters? on (?:it|them|target creature)\b",
        '(o:"+1/+1 counter" or o:proliferate)',
    ),
    (
        "graveyard", mark("cemitério"),
        r"\b(?:from|in|into) (?:your|a|any|their) graveyards?\b|\bmills?\b",
        r"\bfrom your graveyard\b|\bin your graveyard\b|\bmills? \w+|\binto your graveyard\b",
        '(o:"from your graveyard" or o:mill or o:"into your graveyard")',
    ),
    (
        "sacrifice", mark("sacrifício"),
        r"\bsacrifices?\b|\b(?:creature|creatures) (?:you control )?dies?\b|\bdies\b",
        r"\bsacrifice (?:a|an|another|one|x|any number of) (?:other )?(?:creature|permanent|artifact|token)"
        r"|\bwhenever [^.]*\bdies\b",
        '(o:"sacrifice a creature" or o:"sacrifice another" or (o:whenever o:dies))',
    ),
    (
        "artifacts", mark("artefatos"),
        r"\bartifacts?\b",
        r"\bartifacts? (?:you control|spells?|enters)\b|\bfor each artifact\b|\baffinity for artifacts\b"
        r"|\bwhenever [^.]*\bartifact\b|\bartifact creature tokens?\b",
        '(o:"artifacts you control" or o:"artifact spell" or o:"artifact you control" or o:"artifact enters")',
    ),
    (
        "enchantments", mark("encantamentos"),
        r"\benchantments?\b|\bauras?\b",
        r"\benchantments? (?:you control|spells?|enters)\b|\bconstellation\b|\bfor each enchantment\b"
        r"|\baura (?:spells?|cards?)\b|\benchant creature\b",
        '(o:"enchantment you control" or o:"enchantments you control" or o:"enchantment spell"'
        " or o:constellation or (t:aura o:\"enchanted creature gets\"))",
    ),
    (
        "spells", mark("mágicas instantâneas e feitiços"),
        r"\binstants?\b|\bsorcer(?:y|ies)\b|\bnoncreature spells?\b|\bprowess\b|\bmagecraft\b",
        r"\binstant (?:and|or) sorcery\b|\bnoncreature spells?\b|\bmagecraft\b|\bprowess\b"
        r"|\bcopy target [^.]*spell\b|\binstant or sorcery\b",
        '(o:"instant or sorcery" or o:"instant and sorcery" or o:magecraft or o:"noncreature spell")',
    ),
    (
        "draw_matters", mark("compra de cartas"),
        r"\bwhenever [^.]*\bdraws? (?:a|your|their|one or more) [^.]*cards?\b|\bcards? in (?:your|their) hands?\b"
        r"|\bno maximum hand size\b",
        r"\bwhenever you draw\b|\bcards? in your hand\b|\bno maximum hand size\b"
        r"|\bdraws? (?:two|three|four|x|seven|that many) cards\b|\bwhenever [^.]*\bdraws a card\b",
        '(o:"whenever you draw" or o:"cards in your hand" or o:"no maximum hand size" or o:"draw three cards")',
    ),
    (
        "lifegain", mark("ganho de vida"),
        r"\bgains? (?:\w+ )?life\b|\blifelink\b",
        r"\bwhenever you gain life\b|\byou gain (?:\w+ )?life\b|\blifelink\b",
        '(o:"whenever you gain life" or o:"you gain" or keyword:lifelink)',
    ),
    (
        "lands", mark("terrenos"),
        r"\blandfall\b|\blands? (?:you control )?enters?\b|\badditional lands?\b|\bplay (?:a )?lands?\b"
        r"|\blands? cards?\b|\blands you control\b",
        r"\blandfall\b|\blands? you control enters?\b|\badditional lands?\b|\blands? cards? from your graveyard\b"
        r"|\bfor each land you control\b|\bnumber of lands you control\b|\bwhenever a land\b",
        '(keyword:landfall or o:"additional land" or o:"land you control enters" or o:"lands you control")',
    ),
    (
        "equipment", mark("equipamentos"),
        r"\bequip(?:ment|ped)?\b",
        r"\bequip(?:ment|ped)?\b",
        "(t:equipment or o:equipment)",
    ),
    (
        "blink", mark("entrada no campo e blink"),
        r"\bexile [^.]*\bthen return\b|\bpermanents? [^.]*enters?\b[^.]*\btriggers? an additional time\b"
        r"|\breturn (?:it|that card|them) to the battlefield under\b",
        r"\bexile [^.]*\bthen return\b|\btriggers? an additional time\b|\bwhen (?:this|\w+)[^.]* enters,",
        '(o:"then return" or o:"additional time" or (t:creature o:"when" o:"enters, draw"))',
    ),
    (
        "discard", mark("descarte"),
        # "Descarte um card: ..." é custo; não pede mais cartas que descartam.
        r"\bdiscards?\b(?![^.:\n]*:)|\bmadness\b",
        r"\bdiscards? (?:a|two|their|your|that|x|one or more)\b|\bwhenever [^.]*discards?\b|\bmadness\b",
        '(o:"discards a card" or o:"whenever you discard" or o:"discard a card" or keyword:madness)',
    ),
    (
        "combat", mark("ataque e dano de combate"),
        r"\bcombat damage to (?:a|one or more) (?:player|opponent)s?\b|\bwhenever [^.]*\battacks?\b"
        r"|\badditional combat phase\b",
        r"\bwhenever [^.]*\battacks?\b|\bcombat damage to (?:a|one or more) (?:player|opponent)s?\b"
        r"|\badditional combat phase\b|\bcan't be blocked\b|\bdouble strike\b",
        '(o:"deals combat damage to a player" or o:"can\'t be blocked" or o:"additional combat phase"'
        ' or o:"double strike" or o:"creatures you control attack")',
    ),
    (
        "burn", mark("dano direto"),
        r"\bdeals? (?:\d+|x|that much|\w+) damage to (?:each opponent|any target|target player|each player|that player)\b",
        r"\bdeals? (?:\d+|x|that much|\w+) damage to (?:each opponent|each player|any target|that player)\b"
        r"|\bdamage (?:plus|instead)\b|\bdeals double that damage\b",
        '(o:"damage to each opponent" or o:"damage to any target" or o:"double that damage")',
    ),
    (
        "planeswalkers", mark("planeswalkers"),
        r"\bplaneswalkers?\b|\bloyalty\b",
        r"\bplaneswalkers? (?:you control|spells?)\b|\bloyalty\b|\bproliferate\b",
        "(t:planeswalker or o:loyalty or o:proliferate)",
    ),
    (
        "big_mana", mark("criaturas grandes"),
        r"\bpower (?:4|5|6|7) or greater\b|\btotal power\b|\bgreatest power\b|\bmana value (?:5|6|7|8) or greater\b",
        r"\bpower (?:4|5|6|7) or greater\b|\bgreatest power\b|\btotal power\b|\bequal to (?:its|that creature's) power\b",
        '(o:"power 4 or greater" or o:"greatest power" or (t:creature pow>=6))',
    ),
)


def _tribe_theme(tribe: str) -> Theme:
    word = re.escape(tribe.lower())
    plural = re.escape(_plural(tribe).lower())
    return Theme(
        key=f"tribe:{tribe.lower()}",
        label=mark("tribo {tribe}"),
        tribe=tribe,
        card_pattern=re.compile(
            rf"\b(?:{word}|{plural})\b|\bchoose a creature type\b|\bchosen type\b"
        ),
        query=f'(t:"{tribe.lower()}" or o:"{tribe.lower()}" or o:"{_plural(tribe).lower()}")',
    )


def commander_themes(commander: dict[str, Any]) -> list[Theme]:
    """Tribos citadas no texto do comandante e temas reconhecidos nele."""
    name = commander.get("name") or ""
    text = _REMINDER.sub(" ", commander.get("oracle_text") or "")
    # O próprio nome pode conter um tipo ("Krenko, Mob Boss" não, "Elf King" sim).
    for alias in {name, *name.split(" // "), name.split(",")[0]}:
        if alias.strip():
            text = text.replace(alias.strip(), "~")

    themes: list[Theme] = []
    own_types = re.findall(
        r"[A-Z][A-Za-z'-]+", (commander.get("type_line") or "").partition("—")[2]
    )
    for tribe in dict.fromkeys([*own_types, *_TRIBES]):
        if re.search(rf"\b(?:{re.escape(tribe)}|{re.escape(_plural(tribe))})\b", text):
            themes.append(_tribe_theme(tribe))

    lowered = text.lower()
    for key, label, commander_pattern, card_pattern, query in _THEMES:
        if re.search(commander_pattern, lowered):
            themes.append(Theme(key, label, re.compile(card_pattern), query))
    return themes


def synergy_score(card: dict[str, Any], themes: list[Theme]) -> float:
    """0 sem relação com o comandante; 1 com um tema; até 1,5 com vários."""
    if not themes:
        return 0.0
    text = _REMINDER.sub(
        " ", f"{card.get('type_line') or ''}\n{card.get('oracle_text') or ''}".lower()
    )
    hits = sum(1 for theme in themes if theme.card_pattern.search(text))
    return 0.0 if hits == 0 else min(1.5, 0.75 + 0.25 * hits)
