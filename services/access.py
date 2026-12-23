"""Separa quem está no próprio PC de quem chegou pelo link público.

Na dúvida, é visitante.
"""

from __future__ import annotations

from collections.abc import Mapping
from ipaddress import ip_address, ip_network
from urllib.parse import urlsplit

# O proxy do Tailscale também roda no PC, então o IP sozinho não basta: ele e os
# túneis se denunciam por estes cabeçalhos, que quem visita não consegue remover.
_PROXY_HEADERS = ("x-forwarded-", "forwarded", "tailscale-", "x-real-ip", "cf-")


def _is_loopback(address: str) -> bool:
    try:
        return ip_address(address).is_loopback
    except ValueError:
        return False


def is_local_visit(ip: str | None, headers: Mapping[str, str]) -> bool:
    """`ip` é None quando o Streamlit reconhece a conexão como localhost."""
    names = {name.lower(): value for name, value in headers.items()}
    if any(name.startswith(_PROXY_HEADERS) for name in names):
        return False
    if ip is not None and not _is_loopback(ip):
        return False
    try:
        host = urlsplit(f"//{names.get('host', '')}").hostname or ""
    except ValueError:
        return False
    return host == "localhost" or _is_loopback(host)


def visitor_address(ip: str | None, headers: Mapping[str, str]) -> str:
    """Endereço para contar tentativas de código e de senha.

    X-Forwarded-For só vale vindo do proxy local; numa conexão direta, quem
    visita escreveria o que quisesse ali. Em IPv6 vale a rede /64 inteira, que
    costuma ser de uma pessoa só.
    """
    address = ip or ""
    if ip is None or _is_loopback(ip):
        names = {name.lower(): value for name, value in headers.items()}
        address = names.get("x-forwarded-for", "").split(",")[-1].strip()
    try:
        parsed = ip_address(address)
    except ValueError:
        return "desconhecido"
    if parsed.version == 6:
        return str(ip_network((parsed.packed[:8] + bytes(8), 64)))
    return str(parsed)
