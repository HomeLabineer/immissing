"""One admin login. Passwords are hashed with scrypt; sessions are random tokens kept hashed.

A fresh install prints a one-time setup code in the container log, so a stranger who
finds the page first can't claim it.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from .store import Store

MIN_PASSWORD = 8
SESSION_DAYS = 30
SCRYPT = {"n": 2**15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024, "dklen": 32}
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, digest = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    candidate = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **SCRYPT)
    return hmac.compare_digest(candidate.hex(), digest)


def new_setup_code() -> str:
    raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
    return f"{raw[:4]}-{raw[4:]}"


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class PasswordTooShort(ValueError):
    pass


class Auth:
    def __init__(self, store: Store) -> None:
        self.store = store
        self.setup_code: str | None = None
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        store.db.execute(
            "CREATE TABLE IF NOT EXISTS sessions ("
            " token_hash TEXT PRIMARY KEY, created TEXT NOT NULL, expires TEXT NOT NULL)"
        )

    # account --------------------------------------------------------------

    @property
    def account(self) -> dict[str, str] | None:
        value = self.store.get_meta("account")
        return value if isinstance(value, dict) else None

    @property
    def setup_needed(self) -> bool:
        return self.account is None

    def ensure_setup_code(self) -> str | None:
        """Called at start. Returns a code to print when nobody has claimed this install."""
        if self.setup_needed:
            self.setup_code = self.setup_code or new_setup_code()
            return self.setup_code
        self.setup_code = None
        return None

    def code_matches(self, code: str) -> bool:
        if self.setup_code is None:
            return False
        typed = code.strip().upper().replace(" ", "")
        if "-" not in typed and len(typed) == 8:
            typed = f"{typed[:4]}-{typed[4:]}"
        return hmac.compare_digest(typed, self.setup_code)

    def create_account(self, username: str, password: str) -> None:
        if len(password) < MIN_PASSWORD:
            raise PasswordTooShort
        self.store.set_meta("account", {"username": username.strip(), "hash": hash_password(password)})
        self.setup_code = None
        self.end_all_sessions()

    def set_password(self, password: str) -> None:
        account = self.account
        if account is None or len(password) < MIN_PASSWORD:
            raise PasswordTooShort
        self.store.set_meta("account", {**account, "hash": hash_password(password)})
        self.end_all_sessions()

    def verify(self, username: str, password: str) -> bool:
        account = self.account
        if account is None:
            return False
        name_ok = hmac.compare_digest(username.strip().lower(), account["username"].lower())
        password_ok = check_password(password, account["hash"])
        return name_ok and password_ok

    # attempts -------------------------------------------------------------

    def too_many_attempts(self, client: str, now: float | None = None) -> bool:
        """At most 5 failed sign-ins per address in 15 minutes."""
        now = time.monotonic() if now is None else now
        recent = self._failures[client]
        while recent and now - recent[0] > 15 * 60:
            recent.popleft()
        return len(recent) >= 5

    def record_failure(self, client: str, now: float | None = None) -> None:
        self._failures[client].append(time.monotonic() if now is None else now)

    def clear_failures(self, client: str) -> None:
        self._failures.pop(client, None)

    # sessions -------------------------------------------------------------

    def start_session(self, now: datetime | None = None) -> str:
        now = now or datetime.now(timezone.utc)
        token = secrets.token_urlsafe(32)
        self.store.db.execute(
            "INSERT INTO sessions (token_hash, created, expires) VALUES (?, ?, ?)",
            (_token_hash(token), now.isoformat(), (now + timedelta(days=SESSION_DAYS)).isoformat()),
        )
        return token

    def session_valid(self, token: str | None, now: datetime | None = None) -> bool:
        if not token:
            return False
        now = now or datetime.now(timezone.utc)
        row = self.store.db.execute(
            "SELECT expires FROM sessions WHERE token_hash = ?", (_token_hash(token),)
        ).fetchone()
        if row is None:
            return False
        if datetime.fromisoformat(row["expires"]) <= now:
            self.end_session(token)
            return False
        return True

    def end_session(self, token: str) -> None:
        self.store.db.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))

    def end_all_sessions(self) -> None:
        self.store.db.execute("DELETE FROM sessions")
