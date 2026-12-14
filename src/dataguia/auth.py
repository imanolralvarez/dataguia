"""The operator's login: one account, a strong password hash, sessions that expire.

Make the hash for ``DATAGUIA_AUTH__PASSWORD_HASH`` with ``uv run python -m dataguia.auth``.
"""

import base64
import getpass
import hashlib
import hmac
import secrets
import threading
import time
from collections.abc import Callable

from dataguia.settings import AuthConfig

MIN_PASSWORD_LENGTH = 12
# One of OWASP's minimum scrypt settings (32 MB per check). Kept in each hash: can be raised.
_N, _R, _P = 2**15, 8, 3
_SALT_BYTES = 16
# ':' and not '$': docker compose would read '$' in an .env file as a variable.
_SEP = ":"
_SCHEME = "scrypt"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=2**27)


def hash_password(password: str, *, n: int = _N, p: int = _P) -> str:
    """A slow, salted fingerprint of the password. The password itself is never kept.

    Lower ``n`` and ``p`` are only for tests, where a fast hash saves minutes.
    """
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"the password needs at least {MIN_PASSWORD_LENGTH} characters")
    salt = secrets.token_bytes(_SALT_BYTES)
    digest = _scrypt(password, salt, n, _R, p)
    return _SEP.join([_SCHEME, str(n), str(_R), str(p), _b64(salt), _b64(digest)])


def verify_password(password: str, stored: str) -> bool:
    """Whether the password matches the stored fingerprint. A malformed one never matches."""
    try:
        scheme, n, r, p, salt, digest = stored.split(_SEP)
        if scheme != _SCHEME:
            return False
        expected = base64.urlsafe_b64decode(digest)
        actual = _scrypt(password, base64.urlsafe_b64decode(salt), int(n), int(r), int(p))
    except ValueError:
        return False
    return hmac.compare_digest(actual, expected)


class LoginLockedError(Exception):
    """Too many wrong passwords: login waits a while."""

    def __init__(self, minutes: int) -> None:
        super().__init__(minutes)
        self.minutes = minutes


def _fingerprint(token: str) -> str:
    # Only the token's hash is kept: a memory dump doesn't hand out live sessions.
    return hashlib.sha256(token.encode("ascii")).hexdigest()


class AuthService:
    """Checks the operator's password and remembers open sessions.

    shortcut: sessions live in memory, so a restart logs out and only one API process
    can serve them; move them to the metadata database when clients get accounts.
    """

    def __init__(self, config: AuthConfig, clock: Callable[[], float] = time.monotonic) -> None:
        self._config = config
        self._clock = clock
        self._lock = threading.Lock()
        self._sessions: dict[str, tuple[str, float]] = {}
        self._failures: list[float] = []
        self._locked_until = 0.0

    def login(self, username: str, password: str) -> str | None:
        """A new session token, or ``None`` if the user or password is wrong."""
        stored = self._config.password_hash
        if stored is None:
            return None
        now = self._clock()
        with self._lock:
            if now < self._locked_until:
                raise LoginLockedError(self._minutes_left(now))
        # The hash runs even for a wrong user, so timing doesn't tell which one failed.
        right_password = verify_password(password, stored.get_secret_value())
        right_user = hmac.compare_digest(username.encode(), self._config.username.encode())
        with self._lock:
            if not (right_password and right_user):
                self._fail(now)
                return None
            self._failures.clear()
            token = secrets.token_urlsafe(32)
            expires = now + self._config.session_hours * 3600
            self._sessions[_fingerprint(token)] = (self._config.username, expires)
            # Expired sessions are dropped here, so the dict can't grow forever.
            self._sessions = {k: v for k, v in self._sessions.items() if v[1] > now}
            return token

    def user_for(self, token: str) -> str | None:
        """The user of a live session, or ``None``."""
        with self._lock:
            session = self._sessions.get(_fingerprint(token))
        if session is None or session[1] <= self._clock():
            return None
        return session[0]

    def logout(self, token: str) -> None:
        """Close a session. Closing one that doesn't exist is fine."""
        with self._lock:
            self._sessions.pop(_fingerprint(token), None)

    def _fail(self, now: float) -> None:
        window = self._config.lockout_minutes * 60
        self._failures = [at for at in self._failures if now - at < window] + [now]
        if len(self._failures) >= self._config.max_failures:
            self._locked_until = now + window
            self._failures.clear()

    def _minutes_left(self, now: float) -> int:
        return max(1, round((self._locked_until - now) / 60))


def main() -> None:
    """Ask for a password twice and print the line to paste in ``.env``."""
    password = getpass.getpass("Contraseña / Password: ")
    if password != getpass.getpass("Otra vez / Again: "):
        raise SystemExit("No coinciden / They don't match")
    try:
        hashed = hash_password(password)
    except ValueError:
        raise SystemExit(f"Mínimo / At least {MIN_PASSWORD_LENGTH}") from None
    print(f"DATAGUIA_AUTH__PASSWORD_HASH={hashed}")  # noqa: T201 - this is the output


if __name__ == "__main__":
    main()
