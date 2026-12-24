"""Portão do app: roda antes do Streamlit em toda página, arquivo e conexão.

Quem chega de fora sem senha nem código recebe só a tela de entrada, que é HTML
puro. O Streamlit nem fica sabendo da visita.
"""

from __future__ import annotations

import html
import secrets
from base64 import b64encode
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import streamlit
from anyio import to_thread
from starlette.requests import HTTPConnection, Request
from starlette.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from services import access, generation, i18n
from services.config import load_appearance
from services.desktop import BUSY_PATH
from services.i18n import t
from services.owner_login import MAX_FIELD_CHARS, SESSION_SECONDS, LoginError
from services.table_room import CODE_LENGTH, MAX_NAME_CHARS, RoomError
from ui import blocks, skins, visitors

LOGIN_PATH, GUEST_PATH, EXIT_PATH = "/entrar", "/convidado", "/sair"
MAX_FORM_BYTES = 4096
LANGUAGE_SECONDS = 365 * 24 * 3600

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
        # Cada visitante lê o portão no próprio idioma, sem mudar o dos outros.
        language = i18n.use(visitors.language_of(role, visit.cookies))
        try:
            response = await _answer(Request(scope, receive), role)
        finally:
            i18n.reset(language)
        await (response or self._app)(scope, receive, send)


async def _answer(request: Request, role: str | None) -> Response | None:
    """Resposta do portão; None deixa o pedido seguir para o Streamlit."""
    path = request.url.path
    if path == EXIT_PATH:
        return _sign_out(request)
    if path == visitors.LANGUAGE_PATH:
        return _choose_language(request)
    if request.method == "POST" and path in (LOGIN_PATH, GUEST_PATH):
        return await _enter(request, path)
    if path == BUSY_PATH and role == visitors.OWNER:
        return PlainTextResponse(_busy_with(), headers=_HEADERS)
    if role:
        return _opening_page() if path == "/" and request.method == "GET" else None
    if path == "/" and request.method in ("GET", "HEAD"):
        return _entry_page(code=request.query_params.get("sala", ""))
    if path in (LOGIN_PATH, GUEST_PATH):
        return RedirectResponse("/", 303)
    return PlainTextResponse(t("Entre pelo endereço principal."), 401, _HEADERS)


def _busy_with() -> str:
    """O que se perde se o app fechar agora."""
    reasons = []
    if visitors.ROOM is not None and visitors.ROOM.is_open:
        reasons.append(t("Há uma sala aberta na Mesa."))
    if generation.any_running():
        reasons.append(t("Há uma resposta sendo escrita."))
    return " ".join(reasons)


def _choose_language(request: Request) -> Response:
    """Guarda o idioma neste aparelho e volta para onde a pessoa estava."""
    code = request.query_params.get("sala", "")[:CODE_LENGTH]
    back = f"/?sala={code.upper()}" if code.isalpha() else "/"
    response = RedirectResponse(back, 303, _HEADERS)
    language = i18n.valid(request.query_params.get("l"))
    if language:
        response.set_cookie(
            visitors.LANGUAGE_COOKIE, language, max_age=LANGUAGE_SECONDS, **_COOKIE
        )
    return response


async def _enter(request: Request, path: str) -> Response:
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):
        return PlainTextResponse(t("Pedido vindo de outro site."), 403, _HEADERS)
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_FORM_BYTES:
            return PlainTextResponse(t("Formulário grande demais."), 413, _HEADERS)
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
            raise RoomError(t("Nenhuma sala aberta agora."))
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

_ICON = b64encode(Path(__file__).with_name("icon.png").read_bytes()).decode()

# Sem JavaScript: o alternador são dois botões de rádio, e o CSS mostra só o
# formulário do que estiver marcado.
_ENTRY_CSS = """
*{box-sizing:border-box}
body{margin:0;min-height:100vh;min-height:100dvh;display:grid;grid-template-rows:auto 1fr;background:var(--bg);color:var(--ink);font:16.5px/1.45 var(--font),system-ui,sans-serif}
header{display:grid;place-content:center;justify-items:center;gap:12px;padding:36px 16px 30px;background:var(--bar);color:var(--on-bar)}
header .az-mascot{--s:var(--size,117px);color:inherit}
h1{font:800 32px/1.1 var(--title-font),system-ui,sans-serif;margin:0}
main{width:100%;max-width:432px;margin:0 auto;padding:28px 16px 48px}
fieldset{display:grid;grid-template-columns:1fr 1fr;gap:4px;margin:0 0 24px;padding:4px;border:1px solid var(--line);border-radius:14px;background:var(--panel)}
legend,fieldset input{position:absolute;opacity:0;pointer-events:none}
fieldset label{display:grid;place-items:center;min-height:46px;padding:0 6px;border-radius:10px;font-weight:600;color:var(--muted);cursor:pointer}
fieldset :checked+label{background:var(--accent);color:var(--on-accent)}
fieldset :focus-visible+label{outline:3px solid var(--link);outline-offset:2px}
body:has(#convidado:checked) .admin,body:has(#administrador:checked) .guest{display:none}
p{margin:0 0 18px;color:var(--muted)}
form label{display:block;font-weight:600;margin:0 0 16px}
form input{display:block;width:100%;margin-top:5px;padding:12px 13px;font:inherit;font-weight:400;color:var(--ink);background:var(--panel);border:1px solid var(--line);border-radius:10px}
form input::placeholder{color:var(--muted);opacity:1}
input[name=codigo]{text-transform:uppercase;letter-spacing:.12em}
form input:focus-visible,button:focus-visible{outline:3px solid var(--link);outline-offset:1px}
button{width:100%;margin-top:4px;padding:13px;font:inherit;font-weight:700;color:var(--on-accent);background:var(--accent);border:0;border-radius:10px;cursor:pointer}
[role=alert]{color:var(--ink);background:var(--panel);border:1px solid var(--line);border-left:4px solid var(--link);border-radius:8px;padding:10px 12px}
.lang{margin:26px 0 0;text-align:center}
.lang a{display:inline-block;padding:10px 14px;color:var(--link);font-weight:600}
@media(min-width:900px){body{grid-template:none/1fr 1fr}header{--size:min(338px,27vw);gap:26px}h1{font-size:52px}main{align-self:center}}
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
    as_admin = bool(login_error)
    look = skins.colors_css(*skins.resolve(*load_appearance()))
    other = next(language for language in i18n.LANGUAGES if language != i18n.current())
    switch = f"{visitors.LANGUAGE_PATH}?l={other}" + (f"&amp;sala={code}" if code else "")
    page = f"""<!DOCTYPE html>
<html lang="{i18n.html_code()}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Azorius</title><link rel="icon" type="image/png" href="data:image/png;base64,{_ICON}">
<style>{look}{skins.MASCOT_CSS}{_ENTRY_CSS}</style></head>
<body><header>{blocks.mascot(blocks.LOOKS)}<h1>Azorius</h1></header><main>
<fieldset><legend>{t("Entrar como")}</legend>
<input type="radio" name="papel" id="convidado"{"" if as_admin else " checked"}><label for="convidado">{t("Convidado")}</label>
<input type="radio" name="papel" id="administrador"{" checked" if as_admin else ""}><label for="administrador">{t("Administrador")}</label>
</fieldset>
<form class="guest" method="post" action="{GUEST_PATH}">
<p>{t("Para o juiz de mesa, com o código da sala.")}</p>{_alert(guest_error)}
<label>{t("Código da sala")}<input name="codigo" value="{code}" maxlength="{CODE_LENGTH}" required
 placeholder="{t("4 letras")}" autocomplete="off" autocapitalize="characters" spellcheck="false"></label>
<label>{t("Seu nome")}<input name="nome" value="{name}" maxlength="{MAX_NAME_CHARS}" required
 autocomplete="given-name"></label>
<button>{t("Entrar na mesa")}</button></form>
<form class="admin" method="post" action="{LOGIN_PATH}">
<p>{t("Para o app todo, com login e senha.")}</p>{_alert(login_error)}
<label>{t("Login")}<input name="login" value="{user}" maxlength="{MAX_FIELD_CHARS}" required
 autocomplete="username" autocapitalize="none" spellcheck="false"></label>
<label>{t("Senha")}<input name="senha" type="password" maxlength="{MAX_FIELD_CHARS}" required
 autocomplete="current-password"></label>
<button>{t("Entrar no app")}</button></form>
<p class="lang"><a href="{switch}" hreflang="{other}" lang="{other}">{i18n.LANGUAGES[other]}</a></p>
</main></body></html>"""
    failed = guest_error or login_error
    return HTMLResponse(page, 401 if failed else 200, _HEADERS)


# Abertura ----------------------------------------------------------------------

_SHELL = Path(streamlit.__file__).parent / "static" / "index.html"
_SHELL_ROOT = '<div id="root">'
_SHELL_ICON = 'href="./favicon.png"'

# Some quando chega a barra do topo, ou um aviso do Streamlit no lugar dela. Não recebe
# cliques e, se nada disso vier, sai sozinha: nenhum erro pode ficar encoberto.
_OPENING_CSS = """
#az-abrindo{position:fixed;inset:0;z-index:999999;display:grid;place-content:center;justify-items:center;gap:6px;background:var(--bg);color:var(--ink);font:17px/1.4 var(--font),system-ui,sans-serif;pointer-events:none;animation:az-abriu .3s 20s forwards}
#az-abrindo .az-mascot{--s:104px;margin:0}
body:has(.st-key-az-topo,.st-key-az-sala,[data-testid=stException],[data-testid=stAlertContainer],[role=dialog]) #az-abrindo{display:none}
@keyframes az-abriu{to{opacity:0;visibility:hidden}}
"""


def _opening_page() -> Response | None:
    """A página do Streamlit com o mascote girando até a tela chegar."""
    try:
        shell = _SHELL.read_text(encoding="utf-8")
    except OSError:
        return None
    if _SHELL_ROOT not in shell:
        return None
    look = skins.colors_css(*skins.resolve(*load_appearance()))
    opening = (
        f"<style>{look}{skins.MASCOT_CSS}{_OPENING_CSS}</style>"
        f'<div id="az-abrindo" role="status">{blocks.mascot(blocks.SPINS)}{t("Abrindo...")}</div>'
    )
    shell = shell.replace("<title>Streamlit</title>", "<title>Azorius</title>", 1)
    shell = shell.replace(_SHELL_ICON, f'href="data:image/png;base64,{_ICON}"', 1)
    shell = shell.replace(_SHELL_ROOT, opening + _SHELL_ROOT, 1)
    return HTMLResponse(shell, headers={"Cache-Control": "no-cache"})
