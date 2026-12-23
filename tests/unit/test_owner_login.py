"""Login do dono: senha fora do disco, limite de tentativas e aparelhos conectados."""

import pytest

from services import owner_login
from services.owner_login import LoginError, OwnerLogin

PASSWORD = "jace-chandra-42"


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def login(tmp_path, clock):
    login = OwnerLogin(tmp_path / "access.json", clock)
    login.set_password("Enzo", PASSWORD)
    return login


def test_password_opens_and_never_reaches_the_disk(login, tmp_path, clock):
    token = login.sign_in(" enzo ", PASSWORD, "1.1.1.1")
    assert login.recognizes(token)
    saved = (tmp_path / "access.json").read_text(encoding="utf-8")
    assert PASSWORD not in saved and token not in saved
    # Reabrir o app não desconecta o celular.
    assert OwnerLogin(tmp_path / "access.json", clock).recognizes(token)


@pytest.mark.parametrize(
    ("user", "password"), [("Enzo", "errada-errada"), ("Outro", PASSWORD), ("", ""), ("Enzo", "")]
)
def test_wrong_login_says_the_same_thing(login, user, password):
    with pytest.raises(LoginError, match="Login ou senha errados"):
        login.sign_in(user, password, "1.1.1.1")


def test_no_password_lets_nobody_in(tmp_path):
    login = OwnerLogin(tmp_path / "nada.json")
    assert not login.is_configured and not login.recognizes("") and not login.wants_link
    with pytest.raises(LoginError):
        login.sign_in("", "", "1.1.1.1")


@pytest.mark.parametrize("content", ["", "[]", "{}", '{"user": "x", "sessions": {}}', '{"sessions": 1}'])
def test_broken_file_lets_nobody_in(tmp_path, content):
    path = tmp_path / "access.json"
    path.write_text(content, encoding="utf-8")
    assert not OwnerLogin(path).is_configured


@pytest.mark.parametrize(("user", "password"), [("", PASSWORD), ("Enzo", "curta"), ("jacebeleren", "JaceBeleren")])
def test_weak_choices_are_refused(tmp_path, user, password):
    with pytest.raises(LoginError):
        OwnerLogin(tmp_path / "a.json").set_password(user, password)


def fail(login, times, address):
    for n in range(times):
        with pytest.raises(LoginError):
            login.sign_in("Enzo", "errada-errada", address(n) if callable(address) else address)


def test_guessing_blocks_the_address_for_a_while(login, clock, monkeypatch):
    monkeypatch.setattr(owner_login, "_hash", lambda password, salt: login._data["password"] if password == PASSWORD else "x")
    fail(login, 10, "9.9.9.9")
    with pytest.raises(LoginError, match="Muitas tentativas"):
        login.sign_in("Enzo", PASSWORD, "9.9.9.9")
    assert login.sign_in("Enzo", PASSWORD, "1.1.1.1")
    clock.now += owner_login.ATTEMPT_WINDOW + 1
    assert login.sign_in("Enzo", PASSWORD, "9.9.9.9")


def test_changing_address_does_not_help_and_spares_who_is_in(login, monkeypatch):
    token = login.sign_in("Enzo", PASSWORD, "1.1.1.1")
    monkeypatch.setattr(owner_login, "_hash", lambda *a: "x")
    fail(login, 100, lambda n: f"9.9.9.{n}")
    with pytest.raises(LoginError, match="Muitas tentativas"):
        login.sign_in("Enzo", PASSWORD, "2.2.2.2")
    assert login.recognizes(token)


def test_access_ends(login, clock):
    phone, tablet = (login.sign_in("Enzo", PASSWORD, "1.1.1.1") for _ in range(2))
    login.sign_out(phone)
    assert not login.recognizes(phone) and login.recognizes(tablet)
    login.sign_out_everywhere()
    assert not login.recognizes(tablet)

    phone = login.sign_in("Enzo", PASSWORD, "1.1.1.1")
    login.keep_link(True)
    login.set_password("Enzo", "outra-senha-longa")
    assert not login.recognizes(phone) and login.wants_link

    phone = login.sign_in("Enzo", "outra-senha-longa", "1.1.1.1")
    clock.now += owner_login.SESSION_SECONDS + 1
    assert not login.recognizes(phone)
