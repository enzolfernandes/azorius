"""Download das Comprehensive Rules oficiais (Wizards).

Usado pelo CLI (`scripts/setup_rules.py`) e pelo bootstrap do Chroma. A Wizards
republica o documento a cada coleção com outro endereço, então a página oficial
é conferida uma vez por semana; se algo falhar, vale a versão que já existe.
"""

from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from .config import RULES_FILE
from .i18n import t

RULES_PAGE_URL = "https://magic.wizards.com/en/rules"

# A Wizards bloqueia requisições sem User-Agent de navegador.
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
    )
}

TXT_LINK_PATTERN = re.compile(r"MagicCompRules.*\.txt", re.IGNORECASE)


CHECK_INTERVAL_SECONDS = 60 * 60 * 24 * 7
# O documento tem milhares de regras; bem menos que isso é página de erro ou corte.
MIN_RULES = 1000
_RULE_LINE = re.compile(r"^\d{3}\.\d+[a-z]?\.? ", re.MULTILINE)
_EFFECTIVE_DATE = re.compile(r"effective as of ([A-Z][a-z]+ \d{1,2}, \d{4})")

logger = logging.getLogger(__name__)


class RulesDownloadError(Exception):
    """Falha ao localizar ou baixar o arquivo oficial de regras."""


def find_rules_txt_url() -> str:
    """Raspa a página oficial e retorna a URL atual do .txt das Comprehensive Rules."""
    try:
        response = requests.get(RULES_PAGE_URL, headers=HEADERS, timeout=30)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise RulesDownloadError(
            t("Não foi possível acessar {url}: {error}", url=RULES_PAGE_URL, error=exc)
        ) from exc

    soup = BeautifulSoup(response.text, "html.parser")
    for anchor in soup.find_all("a", href=True):
        href = anchor["href"]
        if TXT_LINK_PATTERN.search(href):
            if href.startswith("//"):
                return f"https:{href}"
            if href.startswith("/"):
                return f"https://magic.wizards.com{href}"
            return href

    raise RulesDownloadError(
        t("Nenhum link .txt das Comprehensive Rules encontrado na página oficial.")
    )


def download_rules(url: str, destination: Path) -> None:
    """Baixa o .txt em UTF-8; só substitui o atual se o conteúdo for válido."""
    try:
        response = requests.get(url, headers=HEADERS, timeout=60)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise RulesDownloadError(
            t("Falha no download de {url}: {error}", url=url, error=exc)
        ) from exc

    text = response.content.decode("utf-8-sig", errors="replace")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if len(_RULE_LINE.findall(text)) < MIN_RULES:
        raise RulesDownloadError(t("O arquivo em {url} não parece ser o das regras.", url=url))
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(".part")
    partial.write_text(text, encoding="utf-8")
    partial.replace(destination)


def effective_date(rules_text: str) -> str | None:
    """Data de vigência escrita no próprio documento (ex.: "November 6, 2026")."""
    match = _EFFECTIVE_DATE.search(rules_text[:5000])
    return match.group(1) if match else None


def _meta_path(rules_path: Path) -> Path:
    return rules_path.with_suffix(".meta.json")


def _read_meta(rules_path: Path) -> dict:
    try:
        data = json.loads(_meta_path(rules_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def ensure_rules_file(destination: Path = RULES_FILE, *, force_check: bool = False) -> Path:
    """Garante o arquivo de regras e o atualiza quando a Wizards publica outro."""
    exists = destination.exists() and destination.stat().st_size > 0
    meta = _read_meta(destination)
    if exists and not force_check:
        if time.time() - float(meta.get("checked_at") or 0) < CHECK_INTERVAL_SECONDS:
            return destination
    try:
        url = find_rules_txt_url()
        if not exists or url != meta.get("url"):
            download_rules(url, destination)
    except RulesDownloadError as exc:
        if not exists or force_check:
            raise
        logger.warning("Regras não atualizadas, usando as já baixadas: %s", exc)
        return destination
    _meta_path(destination).write_text(
        json.dumps({"url": url, "checked_at": time.time()}), encoding="utf-8"
    )
    return destination
