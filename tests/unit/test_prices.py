"""Dólar do dia (Banco Central simulado) e escolha entre preço real e estimativa."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest
import requests

from services import prices

PTAX = [{"data": "22/12/2026", "valor": "5.6635"}]


@pytest.fixture
def bcb(monkeypatch, isolated_data_dir):
    """Banco Central com fila de respostas e relógio controlado."""
    bank = SimpleNamespace(replies=[], calls=0, now=1_000_000.0)

    def get(url, **kwargs):
        bank.calls += 1
        answer = bank.replies.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: answer)

    def restart():
        monkeypatch.setattr(prices, "_current", None)
        monkeypatch.setattr(prices, "_refresh_at", 0.0)

    monkeypatch.setattr(prices.requests, "get", get)
    monkeypatch.setattr(prices.time, "time", lambda: bank.now)
    bank.restart = restart
    restart()
    return bank


def test_rate_is_downloaded_once_and_survives_a_restart(bcb):
    bcb.replies = [PTAX]
    assert prices.dollar_rate() == prices.DollarRate(5.6635, date(2026, 12, 22))
    assert prices.estimate_brl_from_usd(2.0) == 11.33
    bcb.restart()
    assert prices.dollar_rate().value == 5.6635
    assert bcb.calls == 1


def test_rate_is_renewed_when_it_expires(bcb):
    bcb.replies = [PTAX, [{"data": "23/12/2026", "valor": "5.70"}]]
    prices.dollar_rate()
    bcb.now += prices.RATE_TTL_SECONDS + 1
    assert prices.dollar_rate() == prices.DollarRate(5.7, date(2026, 12, 23))


def test_old_rate_beats_the_fixed_one_when_the_bank_is_down(bcb):
    bcb.replies = [PTAX, requests.ConnectTimeout()]
    prices.dollar_rate()
    bcb.restart()
    bcb.now += prices.RATE_TTL_SECONDS * 20
    assert prices.dollar_rate().value == 5.6635
    assert "Banco Central, 22/12/2026" in prices.describe_estimate()


@pytest.mark.parametrize(
    "answer",
    [requests.ConnectTimeout(), [], {"erro": "x"}, [{"data": "22/12/2026", "valor": "0"}],
     [{"data": "22/12/2026", "valor": "nan"}]],
)
def test_without_any_answer_uses_the_reserve_and_waits_before_retrying(bcb, answer):
    bcb.replies = [answer, PTAX]
    assert prices.dollar_rate() is prices.FALLBACK_RATE
    assert "valor de reserva" in prices.describe_estimate()
    assert bcb.calls == 1
    bcb.now += prices.RETRY_AFTER_FAILURE_SECONDS + 1
    assert prices.dollar_rate().fallback is False


@pytest.mark.parametrize("usd", [None, "abc", -1.0])
def test_estimate_rejects_invalid_prices(usd):
    assert prices.estimate_brl_from_usd(usd) is None


@pytest.mark.parametrize(
    ("liga", "usd", "expected"),
    [
        (3.5, 100.0, (3.5, "ligamagic")),
        (None, 2.0, (10.0, "estimated")),
        (0, 1.0, (5.0, "estimated")),
        (None, None, (None, None)),
    ],
)
def test_real_price_wins_and_the_estimate_is_labelled(liga, usd, expected):
    assert prices.resolve_brl_price(ligamagic_brl=liga, usd=usd) == expected
