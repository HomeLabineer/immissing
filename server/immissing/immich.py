"""Reads what immissing needs from Immich, with an API key that only needs five read permissions.

| Read                                   | Permission           |
|----------------------------------------|----------------------|
| GET /admin/users                       | adminUser.read       |
| GET /server/statistics                 | server.statistics    |
| GET /libraries                         | library.read         |
| GET /libraries/{id}/statistics         | library.statistics   |
| GET /admin/users/{id}/sessions         | adminSession.read    |

Works with Immich v3 and v4. In v4 a user's name and a session's device type and
system may be null, so every one of those has a fallback.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

import httpx

SUPPORTED_MAJORS = (3, 4)
TIMEOUT = httpx.Timeout(20.0, connect=10.0)


class Problem(str, Enum):
    UNREACHABLE = "unreachable"
    KEY_REJECTED = "key_rejected"
    MISSING_PERMISSION = "missing_permission"
    UNSUPPORTED_VERSION = "unsupported_version"
    BAD_RESPONSE = "bad_response"
    REDIRECTED = "redirected"


def permission_for(path: str) -> str:
    """The key permission a read needs, named the way Immich's API key screen shows it."""
    if path.startswith("/admin/users/") and path.endswith("/sessions"):
        return "adminSession.read"
    if path.startswith("/admin/users"):
        return "adminUser.read"
    if path.startswith("/server/statistics"):
        return "server.statistics"
    if path.startswith("/libraries/") and path.endswith("/statistics"):
        return "library.statistics"
    if path.startswith("/libraries"):
        return "library.read"
    return path


class ImmichError(Exception):
    def __init__(self, problem: Problem, detail: str = "") -> None:
        super().__init__(f"{problem.value}: {detail}" if detail else problem.value)
        self.problem = problem
        self.detail = detail


@dataclass(frozen=True)
class Version:
    major: int
    minor: int
    patch: int

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"

    @property
    def supported(self) -> bool:
        return self.major in SUPPORTED_MAJORS


@dataclass(frozen=True)
class Person:
    id: str
    email: str
    name: str
    is_admin: bool


@dataclass(frozen=True)
class Session:
    """One sign-in. Immich keeps no lasting device ID."""

    id: str
    user_id: str
    kind: str  # "phone" or "browser"
    model: str
    system: str
    app_version: str | None
    signed_in: datetime
    last_seen: datetime


@dataclass
class Snapshot:
    version: Version
    people: list[Person]
    # Photos plus videos per person, not counting external libraries they own
    counts: dict[str, int]
    sessions: dict[str, list[Session]] = field(default_factory=dict)


def api_base(url: str) -> str:
    """Accept the address people type (with or without /api) and return the API root."""
    url = url.strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    return url if url.endswith("/api") else url + "/api"


def parse_time(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ImmichError(Problem.BAD_RESPONSE, f"expected a date, got {type(value).__name__}")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as e:
        raise ImmichError(Problem.BAD_RESPONSE, f"bad date {value!r}") from e
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def parse_person(raw: dict[str, Any]) -> Person | None:
    """None for accounts that are deleted or being removed."""
    if raw.get("deletedAt") or raw.get("status") in ("deleted", "removing"):
        return None
    email = _text(raw.get("email"))
    return Person(
        id=str(raw["id"]),
        email=email,
        name=_text(raw.get("name")) or email,
        is_admin=bool(raw.get("isAdmin")),
    )


def parse_session(user_id: str, raw: dict[str, Any]) -> Session:
    app_version = _text(raw.get("appVersion")) or None
    model = _text(raw.get("deviceType"))
    system = _text(raw.get("deviceOS"))
    return Session(
        id=str(raw["id"]),
        user_id=user_id,
        # Only Immich's phone app reports an app version
        kind="phone" if app_version else "browser",
        model=model or ("Phone" if app_version else "Browser"),
        system=system,
        app_version=app_version,
        signed_in=parse_time(raw.get("createdAt")),
        last_seen=parse_time(raw.get("updatedAt")),
    )


class ImmichClient:
    def __init__(self, url: str, api_key: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._client = httpx.AsyncClient(
            base_url=api_base(url),
            headers={"x-api-key": api_key, "Accept": "application/json"},
            timeout=TIMEOUT,
            transport=transport,
            follow_redirects=True,
            event_hooks={"request": [self._stay_home]},
        )
        self._home = httpx.URL(api_base(url))

    async def _stay_home(self, request: httpx.Request) -> None:
        """Runs before every request, redirects included: the key never goes to another server.
        Another port counts as another server. The one move allowed is from http to https on
        the same name, both on their usual ports."""
        url, home = request.url, self._home
        same = (url.scheme, url.host, url.port) == (home.scheme, home.host, home.port)
        upgrade = (home.scheme, url.scheme) == ("http", "https") and url.host == home.host and url.port is None and home.port is None
        if not same and not upgrade:
            raise ImmichError(Problem.REDIRECTED, f"{url.scheme}://{url.netloc.decode()}")

    async def __aenter__(self) -> ImmichClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _get(self, path: str) -> Any:
        try:
            response = await self._client.get(path)
        except httpx.HTTPError as e:
            raise ImmichError(Problem.UNREACHABLE, type(e).__name__) from e
        if response.status_code == 401:
            raise ImmichError(Problem.KEY_REJECTED)
        if response.status_code == 403:
            raise ImmichError(Problem.MISSING_PERMISSION, permission_for(path))
        if response.status_code >= 500:
            raise ImmichError(Problem.UNREACHABLE, f"HTTP {response.status_code}")
        if response.status_code != 200:
            raise ImmichError(Problem.BAD_RESPONSE, f"HTTP {response.status_code} from {path}")
        try:
            return response.json()
        except ValueError as e:
            # A reverse proxy's HTML page, for example
            raise ImmichError(Problem.BAD_RESPONSE, f"not JSON from {path}") from e

    async def version(self) -> Version:
        raw = await self._get("/server/version")
        try:
            return Version(int(raw["major"]), int(raw["minor"]), int(raw["patch"]))
        except (KeyError, TypeError, ValueError) as e:
            raise ImmichError(Problem.BAD_RESPONSE, "server version") from e

    async def read(self, with_sessions: bool = True) -> Snapshot:
        version = await self.version()
        if not version.supported:
            raise ImmichError(Problem.UNSUPPORTED_VERSION, str(version))
        try:
            people = [p for p in (parse_person(u) for u in await self._get("/admin/users")) if p]
            stats = await self._get("/server/statistics")
            totals = {
                str(u["userId"]): int(u["photos"]) + int(u["videos"]) for u in stats["usageByUser"]
            }
            # Immich counts external library files in a person's totals. They are not phone
            # uploads, so take them off.
            for library in await self._get("/libraries"):
                owner = str(library["ownerId"])
                if owner in totals:
                    lib_stats = await self._get(f"/libraries/{library['id']}/statistics")
                    totals[owner] -= int(lib_stats["photos"]) + int(lib_stats["videos"])
        except (KeyError, TypeError, ValueError) as e:
            raise ImmichError(Problem.BAD_RESPONSE, f"unexpected shape: {e}") from e

        counts = {p.id: max(0, totals.get(p.id, 0)) for p in people}
        snapshot = Snapshot(version=version, people=people, counts=counts)
        if with_sessions:
            for person in people:
                raw = await self._get(f"/admin/users/{person.id}/sessions")
                try:
                    snapshot.sessions[person.id] = [parse_session(person.id, s) for s in raw]
                except (KeyError, TypeError) as e:
                    raise ImmichError(Problem.BAD_RESPONSE, f"sessions: {e}") from e
        return snapshot
