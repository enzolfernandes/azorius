"""O processo real da sala com um juiz de mentira e sem Tailscale."""

import time

from services import funnel, table_judge
from ui import table_server


class FakeProvider:
    def quick_chat(self, system, user):
        return '{"cards": []}'

    def embed(self, texts):
        return [[0.0] for _ in texts]

    def stream_chat(self, system, user):
        question = user.split("## PERGUNTA ATUAL DO JOGADOR\n")[1].split("\n\nResponda")[0]
        for word in f"Planinauta, resposta para {question}".split():
            time.sleep(0.02)
            yield word + " "


funnel._program = lambda: None
table_judge.query_rules = lambda *args, **kwargs: []
table_server.get_provider = lambda settings: FakeProvider()
table_server.initialize_db = lambda **kwargs: None

if __name__ == "__main__":
    table_server.main()
