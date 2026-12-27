"""The diagnostics report: useful, and nothing private in it."""

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from immissing.diagnostics import RecentLog, report, scrub
from immissing.rules import DeviceState, PersonState
from immissing.sender import Delivery, Sender
from immissing.store import Store

from .test_app import H, client, connected, fake, web  # noqa: F401  (fixtures)

NOW = datetime(2026, 3, 9, 17, 0, tzinfo=timezone.utc)
PRIVATE = [
    "Maya", "Lindqvist", "maya@example.com", "photos.example.com", "smtp.example.net", "family-secret-topic",
    "hunter2", "tk_abc", "Family post", "Grandma", "10.20.30.40", "Sam Admin", "sam@example.org", "immich-key",
    "boss", "Europe", "Oslo", "0f8fad5b-d9cb-469f-a165-70867728950e",
]


def busy_store(tmp_path: Path) -> Store:
    store = Store(tmp_path / "immissing.db")
    pid = "0f8fad5b-d9cb-469f-a165-70867728950e"
    person = PersonState(id=pid, watching_since=NOW - timedelta(days=9), watch=True, steps=1, last_step=NOW - timedelta(days=1))
    store.save_person(person, email="maya@example.com", name="Maya Lindqvist", is_admin=False, in_immich=True)
    store.set_reach(pid, {"c1": {"on": True, "address": "", "verified": "maya@example.com"},
                          "c2": {"on": True, "address": "family-secret-topic"}})
    store.save_device(DeviceState(id="d1", user_id=pid, kind="phone", model="Pixel 9", system="Android", app_version="4.0.1",
                                  signed_in=NOW - timedelta(days=90), last_seen=NOW - timedelta(hours=5), nickname="Grandma phone"))
    store.set_meta("immich_key", "immich-key")
    store.set_meta("account", {"username": "boss", "hash": "x"})
    store.set_meta("help_contact", {"name": "Sam Admin", "email": "sam@example.org"})
    store.set_meta("immich_version", "4.0.1")
    store.set_meta("channels", [
        {"id": "c1", "type": "email", "name": "Family post", "enabled": True, "adminOn": True, "adminAddress": "sam@example.org",
         "config": {"host": "smtp.example.net", "port": "587", "security": "starttls", "username": "maya", "password": "hunter2"}},
        {"id": "c2", "type": "ntfy", "name": "ntfy", "enabled": True, "adminOn": False, "adminAddress": "",
         "config": {"server": "https://photos.example.com", "token": "tk_abc"}},
    ])
    channel = store.get_meta("channels")[0]
    Sender(store).record(Delivery(1, "alert", "Maya Lindqvist", pid, "maya@example.com", channel, "maya@example.com"), NOW, "failed",
                         "The mail server smtp.example.net (10.20.30.40) refused maya@example.com: hunter2")
    return store


def test_report_is_useful_and_private(tmp_path: Path) -> None:
    recent = RecentLog()
    logger = logging.getLogger("immissing.test-diagnostics")
    logger.addHandler(recent)
    try:
        logger.warning("alert to maya@example.com by Family post failed: Can't find smtp.example.net")
        logger.warning("Setup code: 1234", extra={"private": True})
        try:
            raise ValueError("bad answer from https://photos.example.com/api/users/Maya")
        except ValueError:
            logger.exception("Check crashed")
    finally:
        logger.removeHandler(recent)
    text = report(busy_store(tmp_path), NOW, ZoneInfo("Europe/Oslo"), "https://photos.example.com", True, 15, recent)
    for word in PRIVATE:
        assert word.lower() not in text.lower(), word
    assert "1234" not in text
    for part in ("Immich 4.0.1", "UTC+01:00", "1 in Immich, 1 watched", "Person 1: last upload never", "messages sent this silence 1",
                 "own channels: email 1 verified, ntfy 2 not verified", "phones 1 signed in", "app 4.0.1", "port 587",
                 "alert by email: failed 1", "refused [private]", "Check crashed", "ValueError", "test_diagnostics.py"):
        assert part in text, part


@pytest.mark.parametrize("raw", [
    "http://10.0.0.5:2283/api", "someone.else@mail.example", "fe80::1ff:fe23:4567:890a", "nas.local.lan", "sk-a1b2c3d4e5f6a7b8c9d0e1f2",
])
def test_unknown_addresses_and_tokens_go_too(raw: str) -> None:
    assert raw not in scrub(f"Failed at {raw} today", [])


def test_short_names_leave_other_words_alone() -> None:
    assert scrub("alert for Al failed", ["Al"]) == "alert for [private] failed"


def test_empty_install(tmp_path: Path) -> None:
    text = report(Store(tmp_path / "new.db"), NOW, ZoneInfo("UTC"), "", False, 15)
    assert "set up: no" in text and "0 in Immich, 0 watched" in text


def test_panel_needs_login(client: TestClient) -> None:  # noqa: F811
    assert client.get("/api/diagnostics").status_code == 401
    state = connected(client)
    text = client.get("/api/diagnostics").json()["report"]
    assert "2 in Immich, 0 watched" in text
    for u in state["users"]:
        assert u["email"] not in text and u["name"] not in text
    assert "photos.example.com" not in text and "Setup code" not in text
