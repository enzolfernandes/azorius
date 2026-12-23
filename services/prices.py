"""Preço em R$: LigaMagic quando houver, senão estimativa pelo dólar do dia.

A cotação é a PTAX de venda do Banco Central (série 1 do SGS), que muda uma vez
por dia útil. Sem resposta do Banco Central vale a última cotação guardada e, na
falta dela, a reserva fixa.

A estimativa não leva fator de mercado. Na amostra de 23/12/2026
(evals/ligamagic_sample.csv, 20 cartas) a razão mediana entre o menor preço da
edição mostrada pela LigaMagic e a estimativa foi 0,87, com intervalo de 95% de
0,76 a 1,03: inclui 1, então um fator fixo não se sustenta. O erro mediano por carta foi de 21%.
"""

from __future__ import annotations

import json
import math
import threading
import time
from dataclasses import dataclass
from datetime import date, datetime

import requests

from services import config

PTAX_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.1/dados/ultimos/1?formato=json"
RATE_TTL_SECONDS = 60 * 60 * 6
RETRY_AFTER_FAILURE_SECONDS = 60 * 10
REQUEST_TIMEOUT = 10


@dataclass(frozen=True)
class DollarRate:
    value: float
    day: date
    fallback: bool = False


# PTAX de venda de 22/12/2026; só vale se nunca houve resposta do Banco Central.
FALLBACK_RATE = DollarRate(5.6635, date(2026, 12, 22), fallback=True)

_lock = threading.Lock()
_current: DollarRate | None = None
_refresh_at = 0.0


def _cache_file():
    return config.DATA_DIR / "cache" / "ptax.json"


def _parse_rate(day: str, value: object) -> DollarRate:
    """Levanta ValueError/TypeError se a cotação não fizer sentido."""
    rate = float(value)  # type: ignore[arg-type]
    if not math.isfinite(rate) or rate <= 0:
        raise ValueError(f"cotação inválida: {value}")
    return DollarRate(rate, datetime.strptime(day, "%d/%m/%Y").date())


def _read_cache() -> tuple[DollarRate, float] | None:
    try:
        data = json.loads(_cache_file().read_text(encoding="utf-8"))
        return _parse_rate(data["data"], data["valor"]), float(data["ts"])
    except (OSError, ValueError, TypeError, KeyError):
        return None


def _write_cache(rate: DollarRate) -> None:
    path = _cache_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {"data": rate.day.strftime("%d/%m/%Y"), "valor": rate.value, "ts": time.time()}
            ),
            encoding="utf-8",
        )
    except OSError:
        pass  # sem disco, a cotação vale só para esta execução


def _download() -> DollarRate | None:
    try:
        response = requests.get(PTAX_URL, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        latest = response.json()[-1]
        return _parse_rate(latest["data"], latest["valor"])
    except (requests.RequestException, ValueError, TypeError, KeyError, IndexError):
        return None


def dollar_rate() -> DollarRate:
    """Cotação em uso; nunca falha."""
    global _current, _refresh_at
    with _lock:
        now = time.time()
        if _current is not None and now < _refresh_at:
            return _current
        cached = _read_cache()
        if cached and 0 <= now - cached[1] < RATE_TTL_SECONDS:
            _current, _refresh_at = cached[0], cached[1] + RATE_TTL_SECONDS
            return _current
        fresh = _download()
        if fresh is not None:
            _write_cache(fresh)
            _current, _refresh_at = fresh, now + RATE_TTL_SECONDS
        else:
            _current = cached[0] if cached else (_current or FALLBACK_RATE)
            _refresh_at = now + RETRY_AFTER_FAILURE_SECONDS
        return _current


def describe_estimate() -> str:
    """Ex.: "dólar a R$ 5,66 (Banco Central, 22/12/2026), com erro típico…"."""
    rate = dollar_rate()
    value = f"{rate.value:.2f}".replace(".", ",")
    origin = "valor de reserva" if rate.fallback else "Banco Central"
    return (
        f"dólar a R$ {value} ({origin}, {rate.day:%d/%m/%Y}), "
        "com erro típico de 20% por carta (medido em 23/12/2026)"
    )


def estimate_brl_from_usd(usd: float | None) -> float | None:
    """Preço do Scryfall em dólar convertido para R$. None se inválido."""
    if usd is None:
        return None
    try:
        value = float(usd)
    except (TypeError, ValueError):
        return None
    if value < 0:
        return None
    return round(value * dollar_rate().value, 2)


def resolve_brl_price(
    *,
    ligamagic_brl: float | None,
    usd: float | None,
) -> tuple[float | None, str | None]:
    """BRL final: LigaMagic tem prioridade absoluta; Scryfall só se faltar BRL.

    Diferenças vs. mercado internacional são esperadas — nunca descartar o
    preço local por parecer 'barato' demais em relação ao USD.
    Retorna (brl, source) com source in {ligamagic, estimated, None}.
    """
    try:
        brl_f = float(ligamagic_brl) if ligamagic_brl is not None else None
    except (TypeError, ValueError):
        brl_f = None

    if brl_f is not None and brl_f > 0:
        return round(brl_f, 2), "ligamagic"

    estimated = estimate_brl_from_usd(usd)
    if estimated is not None:
        return estimated, "estimated"
    return None, None
