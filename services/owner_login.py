"""Login do dono para entrar no app pelo link público.

Só o resumo da senha (scrypt) e o dos acessos abertos vão para o disco. A senha
é definida no próprio PC. Na dúvida, ninguém entra.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from collections.abc import Callable
from pathlib import Path

from .i18n import t

MIN_PASSWORD_CHARS = 10
MAX_FIELD_CHARS = 200
SESSION_SECONDS = 30 * 24 * 3600

# Erros de senha. O total barra quem troca de endereço e só atrasa logins novos:
# quem já entrou continua dentro.
ATTEMPT_WINDOW = 10 * 60
MAX_FAILURES_PER_ADDRESS = 10
MAX_FAILURES_TOTAL = 100

_SCRYPT = {"n": 2**15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024}


class LoginError(Exception):
    """Recusa com mensagem pronta para mostrar."""


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _hash(password: str, salt: str) -> str:
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **_SCRYPT).hex()


def _normalize(user: str) -> str:
    return user.strip().casefold()


class OwnerLogin:
    def __init__(self, path: Path, clock: Callable[[], float] = time.time):
        self._path = path
        self._clock = clock
        self._lock = threading.RLock()
        self._failures: list[tuple[float, str]] = []
        self._data = self._load()

    def _load(self) -> dict:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            return {
                "user": str(data["user"]),
                "salt": str(data["salt"]),
                "password": str(data["password"]),
                "sessions": {str(k): float(v) for k, v in data["sessions"].items()},
                "link": data["link"] is True,
            }
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return {}

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        draft = self._path.with_suffix(".tmp")
        draft.write_text(json.dumps(self._data, indent=2), encoding="utf-8")
        os.replace(draft, self._path)

    # Ajustes, só no PC -------------------------------------------------------

    @property
    def is_configured(self) -> bool:
        return bool(self._data)

    @property
    def user(self) -> str:
        return self._data.get("user", "")

    @property
    def wants_link(self) -> bool:
        """O dono deixou o link público ligado."""
        return self._data.get("link", False)

    def keep_link(self, on: bool) -> None:
        with self._lock:
            if self._data:
                self._data["link"] = on
                self._save()

    def set_password(self, user: str, password: str) -> None:
        """Define ou troca o login e desconecta todos os aparelhos."""
        user = user.strip()
        if not user:
            raise LoginError(t("Escolha um login."))
        if len(password) < MIN_PASSWORD_CHARS:
            raise LoginError(
                t("Use uma senha de pelo menos {count} caracteres.", count=MIN_PASSWORD_CHARS)
            )
        if len(user) > MAX_FIELD_CHARS or len(password) > MAX_FIELD_CHARS:
            raise LoginError(t("Use até {count} caracteres.", count=MAX_FIELD_CHARS))
        if _normalize(password) == _normalize(user):
            raise LoginError(t("A senha não pode ser igual ao login."))
        salt = secrets.token_hex(16)
        with self._lock:
            self._data = {
                "user": user,
                "salt": salt,
                "password": _hash(password, salt),
                "sessions": {},
                "link": self.wants_link,
            }
            self._save()

    # Acesso pelo link --------------------------------------------------------

    def sign_in(self, user: str, password: str, address: str) -> str:
        """Confere login e senha e devolve o código secreto deste aparelho."""
        attempt = (self._clock(), address)
        with self._lock:
            if not self._data:
                raise LoginError(
                    t("O administrador ainda não definiu uma senha no computador.")
                )
            recent = self._clock() - ATTEMPT_WINDOW
            self._failures = [f for f in self._failures if f[0] > recent]
            mine = sum(who == address for _, who in self._failures)
            if mine >= MAX_FAILURES_PER_ADDRESS or len(self._failures) >= MAX_FAILURES_TOTAL:
                raise LoginError(t("Muitas tentativas erradas. Espere 10 minutos."))
            # Conta antes de conferir: pedidos simultâneos não furam o limite.
            self._failures.append(attempt)
            data = self._data
        # A senha é conferida mesmo com login errado, para o tempo não contar qual errou.
        right_password = hmac.compare_digest(
            _hash(password[:MAX_FIELD_CHARS], data["salt"]), data["password"]
        )
        right_user = hmac.compare_digest(
            _normalize(user).encode(), _normalize(data["user"]).encode()
        )
        if not (right_user and right_password):
            raise LoginError(t("Login ou senha errados."))
        token = secrets.token_urlsafe(32)
        with self._lock:
            if self._data is not data:
                raise LoginError(t("A senha acabou de mudar. Tente de novo."))
            if attempt in self._failures:
                self._failures.remove(attempt)
            now = self._clock()
            sessions = {k: end for k, end in data["sessions"].items() if end > now}
            data["sessions"] = {**sessions, _digest(token): now + SESSION_SECONDS}
            self._save()
        return token

    def recognizes(self, token: str) -> bool:
        if not token:
            return False
        return self._data.get("sessions", {}).get(_digest(token), 0) > self._clock()

    def sign_out(self, token: str) -> None:
        with self._lock:
            if self._data and self._data["sessions"].pop(_digest(token), None):
                self._save()

    def sign_out_everywhere(self) -> None:
        with self._lock:
            if self._data:
                self._data["sessions"] = {}
                self._save()
