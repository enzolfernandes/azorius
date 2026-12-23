"""Só quem está no próprio PC é dono da sala."""

import pytest

from services.access import is_local_visit, visitor_address

LOCAL = {"Host": "127.0.0.1:8502"}


def test_own_pc_is_local():
    assert is_local_visit(None, LOCAL)
    assert is_local_visit("127.0.0.1", {"host": "localhost:8502"})
    assert is_local_visit("::1", {"host": "[::1]:8502"})


@pytest.mark.parametrize(
    ("ip", "headers"),
    [
        # Funnel com o Host forjado: o X-Forwarded-* quem põe é o Tailscale.
        (None, {**LOCAL, "X-Forwarded-For": "203.0.113.9"}),
        (None, {**LOCAL, "Tailscale-Funnel-Request": "?1"}),
        (None, {"Host": "pc.exemplo.ts.net:8443"}),
        ("192.168.0.20", LOCAL),
        ("lixo", LOCAL),
        (None, {}),
    ],
)
def test_everything_else_is_a_guest(ip, headers):
    assert not is_local_visit(ip, headers)


def test_attempts_are_counted_by_real_address():
    assert visitor_address(None, {"X-Forwarded-For": "203.0.113.9"}) == "203.0.113.9"
    # Conexão direta: o cabeçalho foi escrito por quem visita.
    assert visitor_address("192.168.0.20", {"X-Forwarded-For": "1.1.1.1"}) == "192.168.0.20"
    same_home = {
        visitor_address(None, {"X-Forwarded-For": f"2804:14c:1:2::{n}"}) for n in range(1, 5)
    }
    assert same_home == {"2804:14c:1:2::/64"}
