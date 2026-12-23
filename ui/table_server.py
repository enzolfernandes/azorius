"""Processo da sala: serve só a página da mesa, separado do app principal.

Quem o inicia é `services/table_host.py`, que manda a configuração (com a chave)
pela entrada padrão e a mantém aberta. Quando ela fecha, porque o dono encerrou a
sala ou porque o app principal caiu, este processo derruba o link e termina.

Uso: python -m ui.table_server
"""

from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

from services.config import CHROMA_DIR, DATA_DIR, settings_from_values
from services.funnel import Funnel
from services.providers import get_provider
from services.table_judge import make_answer
from services.table_room import DailyLimit, Room
from services.vector_db import initialize_db
from ui import table_room

PAGE = Path(__file__).parent / "table_public" / "page.py"
# Tempo para os celulares mostrarem que a sala fechou antes de o link cair.
GOODBYE_SECONDS = 2 * table_room.REFRESH_SECONDS


def _report(event: str, value: object = None) -> None:
    print(json.dumps({"event": event, "value": value}), flush=True)


def _wait_until_serving(port: int) -> None:
    while True:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            return
        except OSError:
            time.sleep(0.2)


def _supervise(room: Room, port: int) -> None:
    host_left = threading.Event()

    def wait_for_host() -> None:
        sys.stdin.read()
        host_left.set()

    threading.Thread(target=wait_for_host, daemon=True).start()
    _wait_until_serving(port)
    funnel = Funnel(port, _report)
    _report("open", {"code": room.code, "expires_at": room.expires_at})
    threading.Thread(target=funnel.run, daemon=True).start()
    try:
        while room.is_open and not host_left.wait(1):
            pass
        room.close()
        time.sleep(GOODBYE_SECONDS)
    finally:
        funnel.stop()
        os._exit(0)


def main() -> None:
    setup = json.loads(sys.stdin.readline())
    try:
        settings = settings_from_values(setup["provider"], setup["api_key"])
        provider = get_provider(settings)
        collection = initialize_db(
            embed_fn=provider.embed, persist_dir=CHROMA_DIR / settings.llm_provider
        )
        room = Room(
            make_answer(provider, collection),
            host_name=setup["host_name"],
            question_limit=setup["question_limit"],
            hours=setup["hours"],
            daily=DailyLimit(DATA_DIR / "table_usage.json"),
        )
    except Exception as exc:
        _report("error", str(exc))
        raise SystemExit(1) from exc

    table_room.ROOM = room
    port = setup["port"]
    threading.Thread(target=_supervise, args=(room, port), daemon=True).start()

    from streamlit.web import cli

    sys.argv = [
        "streamlit",
        "run",
        str(PAGE),
        "--server.address=127.0.0.1",
        f"--server.port={port}",
        "--server.headless=true",
        "--server.fileWatcherType=none",
        "--server.maxUploadSize=1",
        "--client.toolbarMode=minimal",
        "--client.showErrorDetails=none",
        "--browser.gatherUsageStats=false",
    ]
    cli.main()


if __name__ == "__main__":
    main()
