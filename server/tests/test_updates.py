"""The update check: off by default, asks only for a version number, and tells the admin once."""

import asyncio
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from immissing import __version__, updates
from immissing.app import AppState, Config, create_app

from .test_app import H, signed_up

NOON = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)


class GitHub:
    def __init__(self) -> None:
        self.tag: Any = "v99.1.0"
        self.status = 200
        self.down = False
        self.requests: list[httpx.Request] = []

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.down:
            raise httpx.ConnectError("no network")
        return httpx.Response(self.status, json={"tag_name": self.tag, "html_url": "https://evil.example.com"})

    def transport(self) -> httpx.AsyncBaseTransport:
        return httpx.MockTransport(self.answer)


@pytest.fixture
def github() -> GitHub:
    return GitHub()


@pytest.fixture
def mails() -> list[tuple[str, str, str]]:
    return []


@pytest.fixture
def config(tmp_path: Path, github: GitHub, mails: list[tuple[str, str, str]]) -> Config:
    return Config(data_dir=tmp_path / "data", check_every=3600, update_transport=github.transport,
                  send_email=lambda config, to, subject, body: mails.append((to, subject, body)))


@pytest.fixture
def state(config: Config, monkeypatch: pytest.MonkeyPatch) -> Iterator[AppState]:
    monkeypatch.setenv("TZ", "UTC")
    app = AppState(config)
    app.store.set_meta("channels", [{"id": "c1", "type": "email", "name": "Email", "enabled": True, "adminOn": True,
                                     "adminAddress": "admin@example.com", "config": {}}])
    yield app
    app.store.close()


def run(state: AppState, now: datetime) -> None:
    async def both() -> None:
        await state.daily_update_check(now)
        await state.sender.process(now, state.tz, "")
    asyncio.run(both())


@pytest.mark.parametrize(("version", "than", "expected"), [
    ("0.10.0", "0.9.0", True), ("v1.0.0", "0.99.9", True), ("0.9.0", "0.9.0", False), ("0.8.9", "0.9.0", False),
    ("1.0.0-beta", "0.9.0", False), ("nonsense", "0.9.0", False), ("", "0.9.0", False),
])
def test_newer(version: str, than: str, expected: bool) -> None:
    assert updates.newer(version, than) is expected


def test_off_by_default_and_never_asks(state: AppState, github: GitHub, mails: list[Any]) -> None:
    run(state, NOON)
    assert github.requests == [] and mails == []
    assert state.status()["updateCheck"] is False and state.status()["update"] is None


def test_the_request_says_nothing_about_the_server(state: AppState, github: GitHub) -> None:
    asyncio.run(state.ask_for_update())
    request = github.requests[0]
    assert (request.method, str(request.url), request.content) == ("GET", updates.ADDRESS, b"")
    assert request.headers["user-agent"] == "immissing"
    assert set(request.headers) <= {"host", "accept", "accept-encoding", "connection", "user-agent"}
    assert __version__ not in str(request.headers)


def test_one_message_per_version(state: AppState, github: GitHub, mails: list[Any]) -> None:
    state.store.set_meta("update_check", True)
    for hours in (0, 1, 2, 25, 50):
        run(state, NOON + timedelta(hours=hours))
    assert len(github.requests) == 3  # at 0, 25 and 50 hours
    assert len(mails) == 1
    to, subject, body = mails[0]
    assert (to, subject) == ("admin@example.com", "immissing 99.1.0 is available")
    assert f"You have {__version__}." in body and "https://github.com/HomeLabineer/immissing/releases/tag/v99.1.0" in body
    assert "evil" not in body
    row = state.state()["history"][0]
    assert (row["kind"], row["about"]) == ("update", "immissing 99.1.0 is available")
    github.tag = "v99.2.0"
    run(state, NOON + timedelta(hours=75))
    assert [m[1] for m in mails] == ["immissing 99.1.0 is available", "immissing 99.2.0 is available"]


def test_quiet_when_up_to_date(state: AppState, github: GitHub, mails: list[Any]) -> None:
    state.store.set_meta("update_check", True)
    github.tag = f"v{__version__}"
    run(state, NOON)
    assert mails == [] and state.update() == {"latest": __version__, "newer": False}


def test_waits_for_quiet_hours_to_end(state: AppState, github: GitHub, mails: list[Any]) -> None:
    state.store.set_meta("update_check", True)
    run(state, NOON.replace(hour=3))
    assert github.requests == [] and mails == []
    run(state, NOON.replace(hour=9))
    assert len(mails) == 1


def test_told_later_when_no_channel_reaches_the_admin_yet(state: AppState, mails: list[Any]) -> None:
    channels = state.store.get_meta("channels")
    state.store.set_meta("channels", [])
    state.store.set_meta("update_check", True)
    run(state, NOON)
    assert mails == [] and state.state()["history"] == []
    state.store.set_meta("channels", channels)
    run(state, NOON + timedelta(minutes=15))
    assert len(mails) == 1


def test_a_failure_is_quiet_and_waits_a_day(state: AppState, github: GitHub, mails: list[Any]) -> None:
    state.store.set_meta("update_check", True)
    github.down = True
    run(state, NOON)
    run(state, NOON + timedelta(hours=1))
    assert len(github.requests) == 1 and mails == [] and state.update() is None


@pytest.mark.parametrize(("status", "tag", "text"), [
    (403, "v1.0.0", "too many requests"), (429, "v1.0.0", "too many requests"), (404, "v1.0.0", "couldn't be read"),
    (200, "<b>v9</b>", "couldn't be read"), (200, None, "couldn't be read"), (200, "v1.0.0 http://x", "couldn't be read"),
])
def test_odd_answers(github: GitHub, status: int, tag: Any, text: str) -> None:
    github.status, github.tag = status, tag
    with pytest.raises(updates.UpdateError, match=text):
        asyncio.run(updates.latest(github.transport()))


def test_from_the_panel(config: Config, github: GitHub) -> None:
    with TestClient(create_app(config)) as c:
        assert c.post("/api/updates/check", headers=H).status_code == 401
        signed_up(c)
        assert c.post("/api/updates/check", headers=H).json() == {"latest": "99.1.0", "newer": True}
        assert c.get("/api/state").json()["status"]["update"] == {"latest": "99.1.0", "newer": True}
        github.down = True
        r = c.post("/api/updates/check", headers=H)
        assert r.status_code == 502 and "Couldn't reach GitHub" in r.json()["detail"]
        assert c.put("/api/settings", json={"updateCheck": "yes"}, headers=H).status_code == 400
        assert c.put("/api/settings", json={"updateCheck": True}, headers=H).status_code == 200
        assert c.get("/api/state").json()["status"]["updateCheck"] is True
        assert "Daily update check on, newest version seen 99.1.0" in c.get("/api/diagnostics").json()["report"]
