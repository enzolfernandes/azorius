"""O juiz da mesa monta a resposta com as mesmas etapas do Modo Juiz."""

from services import table_judge


class FakeProvider:
    def __init__(self):
        self.prompt = ""

    def quick_chat(self, system, user):
        return "replacement effects"

    def embed(self, texts):
        return [[0.0]]

    def stream_chat(self, system, user):
        self.prompt = user
        yield "Planinauta, "
        yield "sim."


def test_answer_uses_cards_rules_and_table_history(monkeypatch):
    cards = {
        "Sol Ring": {
            "name": "Sol Ring", "type_line": "Artifact", "mana_cost": "{1}",
            "oracle_text": "{T}: Add {C}{C}.", "rulings": ["(2020-01-01) Sol note."],
            "image_url": "https://img/sol",
        },
        "Opt": {
            "name": "Opt", "type_line": "Instant", "mana_cost": "{U}", "oracle_text": "Scry 1.",
            "rulings": None, "image_url": None,
        },
    }
    monkeypatch.setattr(table_judge, "fetch_card_data", lambda name, question: cards.get(name))
    monkeypatch.setattr(
        table_judge, "query_rules",
        lambda *a, **k: [{"rule_number": "614.1", "text": "Some continuous effects"}],
    )
    provider = FakeProvider()
    shown = []
    reply = table_judge.make_answer(provider, None)(
        "Ana", "[[Sol Ring]], [[Opt]] e [[Carta Falsa]]?",
        [{"role": "user", "content": "Beto: antes"}], shown.append,
    )
    assert reply.text == "Planinauta, sim." and shown == ["Planinauta, ", "Planinauta, sim."]
    assert reply.cards == [
        {"name": "Sol Ring", "image_url": "https://img/sol"},
        {"name": "Opt", "image_url": None},
    ]
    assert reply.warnings == ["Não consegui conferir as notas oficiais de Opt."]
    for part in ("Ana pergunta:", "Beto: antes", "614.1", "{T}: Add", "Carta Falsa", "Sol note.", "não foram conferidas"):
        assert part in provider.prompt
