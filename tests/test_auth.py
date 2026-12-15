"""The operator's password hash, sessions and the limit on tries."""

import pytest
from pydantic import SecretStr, ValidationError

from dataguia.auth import AuthService, LoginLockedError, hash_password, verify_password
from dataguia.settings import AuthConfig, DemoConfig, Environment, Settings

PASSWORD = "una-clave-larga-de-prueba"
HASH = hash_password(PASSWORD, n=2**10, p=1)


class Clock:
    """A clock the test moves by hand."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _service(clock: Clock, **config: float) -> AuthService:
    return AuthService(AuthConfig(password_hash=SecretStr(HASH), **config), clock=clock)


def test_hash_checks_the_password_and_never_holds_it() -> None:
    assert PASSWORD not in HASH
    assert verify_password(PASSWORD, HASH)
    assert not verify_password(PASSWORD + "x", HASH)
    # The same password twice gives two hashes: each has its own salt.
    assert hash_password(PASSWORD, n=2**10, p=1) != HASH


def test_the_real_hash_is_slow_enough() -> None:
    stored = hash_password(PASSWORD)
    # One of OWASP's minimum scrypt settings, kept in the hash itself.
    assert stored.startswith("scrypt:32768:8:3:")
    assert verify_password(PASSWORD, stored)


@pytest.mark.parametrize("stored", ["", "texto", "md5:1:2:3:abc:def", "scrypt:x:8:3:abc:def"])
def test_a_malformed_hash_never_matches(stored: str) -> None:
    assert not verify_password(PASSWORD, stored)


def test_short_passwords_are_refused() -> None:
    with pytest.raises(ValueError, match="12"):
        hash_password("corta")


def test_session_works_until_it_expires() -> None:
    clock = Clock()
    auth = _service(clock, session_hours=1)
    token = auth.login("operador", PASSWORD)
    assert token is not None
    assert auth.user_for(token) == "operador"
    assert auth.user_for("otro-token") is None
    clock.now += 3599
    assert auth.user_for(token) == "operador"
    clock.now += 2
    assert auth.user_for(token) is None


def test_logout_ends_the_session() -> None:
    auth = _service(Clock())
    token = auth.login("operador", PASSWORD)
    assert token is not None
    auth.logout(token)
    assert auth.user_for(token) is None


def test_wrong_user_or_password_gets_nothing() -> None:
    auth = _service(Clock())
    assert auth.login("operador", "mala") is None
    assert auth.login("otro", PASSWORD) is None


def test_too_many_wrong_passwords_lock_the_login_for_a_while() -> None:
    clock = Clock()
    auth = _service(clock, max_failures=3, lockout_minutes=15)
    for _ in range(3):
        assert auth.login("operador", "mala") is None
    # Locked: even the right password waits, so guessing gains nothing.
    with pytest.raises(LoginLockedError) as locked:
        auth.login("operador", PASSWORD)
    assert locked.value.minutes == 15
    clock.now += 15 * 60
    assert auth.login("operador", PASSWORD) is not None


def test_old_failures_are_forgotten() -> None:
    clock = Clock()
    auth = _service(clock, max_failures=3, lockout_minutes=15)
    auth.login("operador", "mala")
    auth.login("operador", "mala")
    clock.now += 16 * 60
    auth.login("operador", "mala")
    assert auth.login("operador", PASSWORD) is not None


def test_without_a_hash_nobody_logs_in() -> None:
    assert AuthService(AuthConfig()).login("operador", PASSWORD) is None


def test_production_refuses_to_start_without_a_login() -> None:
    with pytest.raises(ValidationError, match="PASSWORD_HASH"):
        Settings(env=Environment.PRODUCTION)
    Settings(env=Environment.PRODUCTION, auth=AuthConfig(password_hash=SecretStr(HASH)))
    # The public demo runs in production with its own limits instead.
    Settings(env=Environment.PRODUCTION, demo=DemoConfig(enabled=True))


def test_an_empty_hash_in_env_means_no_login() -> None:
    assert not AuthConfig.model_validate({"password_hash": ""}).enabled
