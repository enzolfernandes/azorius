"""Portão do app: roda antes do Streamlit em toda página, arquivo e conexão.

Quem chega de fora sem senha nem código recebe só a tela de entrada, que é HTML
puro. O Streamlit nem fica sabendo da visita.
"""

from __future__ import annotations

import html
import secrets
from urllib.parse import parse_qs, urlsplit

from anyio import to_thread
from starlette.requests import HTTPConnection, Request
from starlette.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from services import access
from services.config import load_appearance
from services.owner_login import MAX_FIELD_CHARS, SESSION_SECONDS, LoginError
from services.table_room import CODE_LENGTH, MAX_NAME_CHARS, RoomError
from ui import skins, visitors

LOGIN_PATH, GUEST_PATH, EXIT_PATH = "/entrar", "/convidado", "/sair"
MAX_FORM_BYTES = 4096

_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; img-src data:; form-action 'self'; "
        "base-uri 'none'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
    "X-Robots-Tag": "noindex, nofollow",
}
_COOKIE = {"httponly": True, "secure": True, "samesite": "lax", "path": "/"}


class Gate:
    def __init__(self, app: ASGIApp):
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self._app(scope, receive, send)
            return
        visit = HTTPConnection(scope)
        role = visitors.role_of(
            visit.client.host if visit.client else "", visit.headers, visit.cookies
        )
        if scope["type"] == "websocket":
            if role:
                await self._app(scope, receive, send)
            else:
                await send({"type": "websocket.close", "code": 1008})
            return
        response = await _answer(Request(scope, receive), role)
        await (response or self._app)(scope, receive, send)


async def _answer(request: Request, role: str | None) -> Response | None:
    """Resposta do portão; None deixa o pedido seguir para o Streamlit."""
    path = request.url.path
    if path == EXIT_PATH:
        return _sign_out(request)
    if request.method == "POST" and path in (LOGIN_PATH, GUEST_PATH):
        return await _enter(request, path)
    if role:
        return None
    if path == "/" and request.method in ("GET", "HEAD"):
        return _entry_page(code=request.query_params.get("sala", ""))
    if path in (LOGIN_PATH, GUEST_PATH):
        return RedirectResponse("/", 303)
    return PlainTextResponse("Entre pelo endereço principal.", 401, _HEADERS)


async def _enter(request: Request, path: str) -> Response:
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):
        return PlainTextResponse("Pedido vindo de outro site.", 403, _HEADERS)
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_FORM_BYTES:
            return PlainTextResponse("Formulário grande demais.", 413, _HEADERS)
    fields = parse_qs(body.decode("utf-8", "replace"))
    form = {key: values[0] for key, values in fields.items()}
    address = access.visitor_address(
        request.client.host if request.client else None, request.headers
    )
    response = RedirectResponse("/", 303, _HEADERS)
    if path == LOGIN_PATH:
        user = form.get("login", "")
        try:
            token = await to_thread.run_sync(
                visitors.LOGIN.sign_in, user, form.get("senha", ""), address
            )
        except LoginError as exc:
            return _entry_page(user=user, login_error=str(exc))
        response.set_cookie(visitors.OWNER_COOKIE, token, max_age=SESSION_SECONDS, **_COOKIE)
        response.delete_cookie(visitors.GUEST_COOKIE, **_COOKIE)
        return response
    code, name = form.get("codigo", ""), form.get("nome", "")
    room = visitors.ROOM
    token = secrets.token_urlsafe(32)
    try:
        if room is None:
            raise RoomError("Nenhuma sala aberta agora.")
        room.enter(code, name, token=token, address=address)
    except RoomError as exc:
        return _entry_page(code=code, name=name, guest_error=str(exc))
    response.set_cookie(visitors.GUEST_COOKIE, token, **_COOKIE)
    return response


def _sign_out(request: Request) -> Response:
    visitors.LOGIN.sign_out(request.cookies.get(visitors.OWNER_COOKIE, ""))
    response = RedirectResponse("/", 303, _HEADERS)
    response.delete_cookie(visitors.OWNER_COOKIE, **_COOKIE)
    response.delete_cookie(visitors.GUEST_COOKIE, **_COOKIE)
    return response


# Tela de entrada -------------------------------------------------------------

_ENTRY_CSS = """
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16.5px/1.45 var(--font),system-ui,sans-serif}
header{background:var(--bar);color:var(--on-bar);font-weight:800;font-size:20px;line-height:1.1;padding:17px max(16px,calc(50vw - 394px))}
main{max-width:820px;margin:auto;padding:28px 16px 48px;display:grid;gap:36px}
h1{font:700 26px/1.15 var(--title-font),system-ui,sans-serif;margin:0 0 4px}
p{margin:0 0 16px;color:var(--muted)}
label{display:block;font-weight:600;margin:0 0 14px}
input{display:block;width:100%;margin-top:5px;padding:12px 13px;font:inherit;font-weight:400;color:var(--ink);background:var(--panel);border:1px solid var(--line);border-radius:10px}
input[name=codigo]{text-transform:uppercase;letter-spacing:.12em}
input:focus-visible,button:focus-visible{outline:3px solid var(--link);outline-offset:1px}
button{width:100%;padding:13px;font:inherit;font-weight:700;color:var(--on-accent);background:var(--accent);border:0;border-radius:10px;cursor:pointer}
[role=alert]{color:var(--ink);background:var(--panel);border:1px solid var(--line);border-left:4px solid var(--link);border-radius:8px;padding:10px 12px}
@media(min-width:700px){main{grid-template-columns:1fr 1fr;gap:56px;padding-top:56px}}
"""


def _alert(text: str) -> str:
    return f'<p role="alert">{html.escape(text)}</p>' if text else ""


def _entry_page(
    *,
    code: str = "",
    name: str = "",
    user: str = "",
    guest_error: str = "",
    login_error: str = "",
) -> HTMLResponse:
    code = html.escape(code[:CODE_LENGTH].upper())
    name = html.escape(name[:MAX_NAME_CHARS])
    user = html.escape(user[:MAX_FIELD_CHARS])
    look = skins.colors_css(*skins.resolve(*load_appearance()))
    page = f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Azorius</title><style>{look}{_ENTRY_CSS}</style></head>
<body><header>Azorius</header><main>
<form method="post" action="{GUEST_PATH}">
<h1>Entrar como convidado</h1><p>Para o juiz de mesa, com o código da sala.</p>{_alert(guest_error)}
<label>Código da sala<input name="codigo" value="{code}" maxlength="{CODE_LENGTH}" required
 placeholder="4 letras" autocomplete="off" autocapitalize="characters" spellcheck="false"></label>
<label>Seu nome<input name="nome" value="{name}" maxlength="{MAX_NAME_CHARS}" required
 autocomplete="given-name"></label>
<button>Entrar na mesa</button></form>
<form method="post" action="{LOGIN_PATH}">
<h1>Entrar com senha</h1><p>Para o dono: juiz, decks e ajustes.</p>{_alert(login_error)}
<label>Login<input name="login" value="{user}" maxlength="{MAX_FIELD_CHARS}" required
 autocomplete="username" autocapitalize="none" spellcheck="false"></label>
<label>Senha<input name="senha" type="password" maxlength="{MAX_FIELD_CHARS}" required
 autocomplete="current-password"></label>
<button>Entrar no app</button></form>
</main></body></html>"""
    failed = guest_error or login_error
    return HTMLResponse(page, 401 if failed else 200, _HEADERS)
