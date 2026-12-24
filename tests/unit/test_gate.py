"""O portão: o que cada visitante alcança antes de o Streamlit saber dele."""

from __future__ import annotations

import pytest
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.responses import PlainTextResponse
from starlette.routing import Route, WebSocketRoute
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from services.table_room import DailyLimit, Reply, Room
from ui import visitors
from ui.gate import Gate

PASSWORD = "jace-chandra-42"
PUBLIC = "https://pc.exemplo.ts.net:8443"
# O que o Tailscale acrescenta a cada pedido.
FUNNEL = {"X-Forwarded-For": "203.0.113.9", "X-Forwarded-Host": "pc.exemplo.ts.net:8443"}


async def _socket(websocket):
    await websocket.accept()
    await websocket.send_text("dentro")
    await websocket.close()


APP = Starlette(
    routes=[
        Route("/{path:path}", lambda request: PlainTextResponse("DENTRO")),
        WebSocketRoute("/_stcore/stream", _socket),
    ],
    middleware=[Middleware(Gate)],
)


def visitor(base=PUBLIC, headers=FUNNEL, address="127.0.0.1"):
    return TestClient(
        APP, base_url=base, headers=headers, client=(address, 5000), follow_redirects=False
    )


def reaches_app(client):
    # Quem entra recebe a página do Streamlit, com o mascote até a tela chegar.
    page = '<div id="root">' in client.get("/").text
    assert page == (client.get("/_stcore/health").text == "DENTRO")
    try:
        # Endereço completo: sem ele, o cliente de teste troca o Host.
        address = str(client.base_url).replace("http", "ws", 1).rstrip("/")
        with client.websocket_connect(f"{address}/_stcore/stream") as socket:
            connected = socket.receive_text() == "dentro"
    except WebSocketDisconnect:
        connected = False
    assert page == connected
    return page


@pytest.fixture
def room(monkeypatch, tmp_path):
    room = Room(
        lambda *a: Reply("Sim."), host_name="Enzo", question_limit=5, hours=1,
        daily=DailyLimit(tmp_path / "u.json"),
    )
    monkeypatch.setattr(visitors, "ROOM", room)
    return room


@pytest.fixture
def password():
    visitors.LOGIN.set_password("Enzo", PASSWORD)


def test_own_computer_needs_no_password():
    assert reaches_app(visitor("http://127.0.0.1:8501", {}))
    assert reaches_app(visitor("http://localhost:8501", {}))


def test_app_opens_behind_the_spinning_mascot(isolated_data_dir):
    page = visitor("http://127.0.0.1:8501", {}).get("/")
    opening = page.text.index('id="az-abrindo"')
    assert "az-mascot spins" in page.text[opening:] and "<title>Azorius</title>" in page.text
    # Com o ícone do Azorius desde o primeiro instante, não o do Streamlit.
    assert 'rel="shortcut icon" href="data:image/png;base64,' in page.text
    # Por cima da página do Streamlit, que vem inteira logo depois.
    assert opening < page.text.index('<div id="root">') < page.text.index("</body>")
    assert page.headers["cache-control"] == "no-cache"


def test_entry_page_shows_the_mascot(room, password):
    assert 'class="az-mascot looks"' in visitor().get("/").text


@pytest.mark.parametrize(
    "client",
    [
        visitor(),
        visitor("http://localhost:8501", FUNNEL),
        visitor("https://pc.exemplo.ts.net:8443", {}),
        visitor("http://192.168.0.2:8501", {}, "192.168.0.20"),
        visitor("http://localhost:8501", {}, "192.168.0.20"),
        visitor(headers={**FUNNEL, "Cookie": "azorius_dono=x; azorius_convidado="}),
    ],
)
def test_strangers_reach_only_the_entry_page(client, room, password):
    assert not reaches_app(client)
    page = client.get("/")
    assert page.status_code == 200 and "Código da sala" in page.text
    for path in ("/_stcore/health", "/static/index.js", "/media/a.txt", "/x", "/%2e/", "/;/"):
        answer = client.get(path)
        assert answer.status_code == 401 and "DENTRO" not in answer.text
    for method in ("POST", "PUT", "DELETE", "OPTIONS"):
        assert "DENTRO" not in client.request(method, "/").text


def test_password_opens_the_whole_app(password):
    client = visitor()
    wrong = client.post("/entrar", data={"login": "Enzo", "senha": "errada-errada"})
    assert wrong.status_code == 401 and "Login ou senha errados" in wrong.text
    assert not reaches_app(client)

    right = client.post("/entrar", data={"login": "Enzo", "senha": PASSWORD})
    assert right.status_code == 303
    cookie = right.headers["set-cookie"]
    assert all(flag in cookie for flag in ("HttpOnly", "Secure", "SameSite=lax"))
    assert reaches_app(client)
    assert visitors.role_of("127.0.0.1", FUNNEL, client.cookies) == visitors.OWNER

    stolen = dict(client.cookies)
    client.get("/sair")
    assert not reaches_app(client)
    assert visitors.role_of("127.0.0.1", FUNNEL, stolen) is None


def test_code_opens_only_the_room(room, password):
    client = visitor()
    wrong = client.post("/convidado", data={"codigo": "0000", "nome": "Ana"})
    assert wrong.status_code == 401 and not reaches_app(client)
    client.post("/convidado", data={"codigo": room.code.lower(), "nome": "Ana"})
    assert visitors.role_of("127.0.0.1", FUNNEL, client.cookies) == visitors.GUEST
    assert room.name_of(client.cookies["azorius_convidado"]) == "Ana"

    # O código do convidado não vale como senha, nem na sala seguinte.
    forged = {"azorius_dono": client.cookies["azorius_convidado"]}
    assert visitors.role_of("127.0.0.1", FUNNEL, forged) is None
    visitors.ROOM = Room(
        lambda *a: Reply("Sim."), host_name="Enzo", question_limit=5, hours=1, daily=room._daily
    )
    assert not reaches_app(client)


def test_entry_reopens_on_the_side_that_failed(password):
    client = visitor()
    guest, admin = 'id="convidado" checked', 'id="administrador" checked'
    assert guest in client.get("/").text
    failed = client.post("/entrar", data={"login": "Enzo", "senha": "errada-errada"}).text
    assert admin in failed and guest not in failed
    assert guest in client.post("/convidado", data={"codigo": "ABCD", "nome": "Ana"}).text


def test_guest_without_room():
    answer = visitor().post("/convidado", data={"codigo": "ABCD", "nome": "Ana"})
    assert "Nenhuma sala aberta" in answer.text


def test_typed_text_never_becomes_html(room, password):
    evil = '"><script>x</script>'
    client = visitor()
    for path, data in (
        ("/convidado", {"codigo": "ZZZZ", "nome": evil}),
        ("/entrar", {"login": evil, "senha": "errada-errada"}),
    ):
        assert "<script" not in client.post(path, data=data).text
    assert "<script" not in client.get("/", params={"sala": evil}).text


def test_forms_refuse_other_sites_and_floods(password):
    client = visitor()
    data = {"login": "Enzo", "senha": PASSWORD}
    assert client.post("/entrar", data=data, headers={"Origin": "https://mau.com"}).status_code == 403
    assert client.post("/entrar", data=data, headers={"Origin": PUBLIC}).status_code == 303
    assert visitor().post("/entrar", content=b"x" * 5000).status_code == 413
    assert visitor().post("/entrar", content=b"&".join([b"a=1"] * 50)).status_code == 401


def test_only_the_owner_learns_what_closing_would_interrupt(room, monkeypatch):
    here = visitor("http://127.0.0.1:8501", {})
    assert here.get("/ocupado").text == "Há uma sala aberta na Mesa."
    room.close()
    assert here.get("/ocupado").text == ""
    with monkeypatch.context() as answering:
        answering.setattr("services.generation.any_running", lambda: True)
        assert here.get("/ocupado").text == "Há uma resposta sendo escrita."
    assert visitor().get("/ocupado").status_code == 401
