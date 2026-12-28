"""The weekly summary: off by default, once a week at the chosen time, and sent even when all is well."""

import asyncio
from collections.abc import Iterator
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from immissing.app import AppState, Config
from immissing.rules import AdminRules, DeviceState, PersonState, last_summary_time

SATURDAY = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
SUNDAY_9 = datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc)
WEEK = timedelta(days=7)


@pytest.fixture
def mails() -> list[tuple[str, str, str]]:
    return []


@pytest.fixture
def state(tmp_path: Path, mails: list[Any], monkeypatch: pytest.MonkeyPatch) -> Iterator[AppState]:
    monkeypatch.setenv("TZ", "UTC")
    app = AppState(Config(data_dir=tmp_path / "data", send_email=lambda config, to, subject, body: mails.append((to, subject, body))))
    app.store.set_meta("channels", [{"id": "c1", "type": "email", "name": "Email", "enabled": True, "adminOn": True,
                                     "adminAddress": "admin@example.com", "config": {}}])
    app.store.set_meta("immich_url", "https://photos.example.com")
    app.store.set_meta("immich_key", "k")
    yield app
    app.store.close()


def add(state: AppState, name: str, phone: bool = True, **fields: Any) -> None:
    person = PersonState(id=name, watching_since=fields.pop("watching_since", SATURDAY - WEEK * 8), watch=fields.pop("watch", True), **fields)
    state.store.save_person(person, email=f"{name}@example.com", name=name, in_immich=True)
    if phone:
        state.store.save_device(DeviceState(f"{name}-phone", name, "phone", "Pixel", "Android", "3.0", SATURDAY - WEEK, SATURDAY))


def turn_on(state: AppState, **choice: Any) -> None:
    state.save_admin(AdminRules(summary=True, **choice), SATURDAY)


def run(state: AppState, now: datetime) -> None:
    state.weekly_summary(now)
    asyncio.run(state.sender.process(now, state.tz, ""))


def test_off_by_default(state: AppState, mails: list[Any]) -> None:
    for days in range(15):
        run(state, SATURDAY + timedelta(days=days))
    assert mails == []


def test_once_a_week_even_when_all_is_well(state: AppState, mails: list[Any]) -> None:
    turn_on(state)
    now = SATURDAY
    while now < SATURDAY + WEEK * 2:
        add(state, "maya", last_upload=now)
        run(state, now)
        now += timedelta(minutes=15)
    assert mails == [("admin@example.com", "immissing this week: 1 of 1 backing up", "Everyone you watch is backing up. Nothing to do.")] * 2
    row = state.state()["history"][0]
    assert (row["kind"], row["about"]) == ("summary", "Weekly summary")
    assert datetime.fromisoformat(row["at"]) == SUNDAY_9 + WEEK


def test_nothing_for_a_time_already_past(state: AppState, mails: list[Any]) -> None:
    turn_on(state, summary_day=6, summary_time=time(9, 0))  # Saturday 9:00, and it's Saturday noon
    run(state, SATURDAY)
    assert mails == []
    run(state, SATURDAY + WEEK)
    assert len(mails) == 1


def test_other_admin_changes_keep_the_schedule(state: AppState, mails: list[Any]) -> None:
    turn_on(state)
    state.save_admin(AdminRules(summary=True, quiet_phones=True), SUNDAY_9 + timedelta(minutes=5))
    run(state, SUNDAY_9 + timedelta(minutes=10))
    assert len(mails) == 1


def test_sent_late_once_after_being_off(state: AppState, mails: list[Any]) -> None:
    turn_on(state)
    run(state, SUNDAY_9 + WEEK * 3 + timedelta(days=2))
    run(state, SUNDAY_9 + WEEK * 3 + timedelta(days=2, minutes=15))
    assert len(mails) == 1


def test_waits_for_a_channel(state: AppState, mails: list[Any]) -> None:
    turn_on(state)
    channels = state.store.get_meta("channels")
    state.store.set_meta("channels", [])
    run(state, SUNDAY_9)
    assert state.state()["history"] == []
    state.store.set_meta("channels", channels)
    run(state, SUNDAY_9 + timedelta(hours=1))
    assert len(mails) == 1


def test_who_is_not_backing_up(state: AppState, mails: list[Any]) -> None:
    day = timedelta(days=1)
    add(state, "ok", last_upload=SUNDAY_9 - day)
    add(state, "four", last_upload=SUNDAY_9 - 4 * day)
    add(state, "twelve", last_upload=SUNDAY_9 - 12 * day)
    add(state, "early", last_upload=SUNDAY_9 - day, steps=1)  # alerted by hand
    add(state, "nophone", phone=False, watching_since=SUNDAY_9 - day)
    add(state, "new", watching_since=SUNDAY_9 - day)
    add(state, "away", last_upload=SUNDAY_9 - 9 * day, snoozed_until=SUNDAY_9 + 5 * day)
    add(state, "unwatched", watch=False)
    turn_on(state)
    run(state, SUNDAY_9)
    _, subject, body = mails[0]
    assert subject == "immissing this week: 1 of 7 backing up"
    assert body.split("\n") == [
        "twelve: no uploads for 12 days", "four: no uploads for 4 days", "early: no uploads for 1 day",
        "nophone: no phone signed in", "new: waiting for the first upload", "away: snoozed until Fri, Jan 1",
    ]


def test_says_when_immich_is_down_or_nobody_is_watched(state: AppState, mails: list[Any]) -> None:
    turn_on(state)
    state.store.set_meta("outage_problem", "unreachable")
    run(state, SUNDAY_9)
    assert mails[0][1] == "immissing this week: 0 of 0 backing up"
    assert mails[0][2].startswith("Immich can't be reached, so this may be out of date.\nNobody is being watched.")


@pytest.mark.parametrize(("day", "at", "now", "expected"), [
    (0, time(9), "2026-12-27T09:00", "2026-12-27T09:00"),
    (0, time(9), "2026-12-27T08:59", "2026-12-20T09:00"),
    (1, time(9), "2026-12-27T12:00", "2026-12-21T09:00"),
    (6, time(23, 30), "2026-12-27T00:10", "2026-12-26T23:30"),
    (0, time(9), "2026-03-08T12:00", "2026-03-08T09:00"),  # the day the clocks change
    (0, time(9), "2026-03-15T08:59", "2026-03-08T09:00"),
])
def test_last_summary_time(day: int, at: time, now: str, expected: str) -> None:
    tz = ZoneInfo("America/New_York")
    found = last_summary_time(AdminRules(summary_day=day, summary_time=at), datetime.fromisoformat(now).replace(tzinfo=tz), tz)
    assert found == datetime.fromisoformat(expected).replace(tzinfo=tz)


def test_settings_saved_before_it_existed(state: AppState) -> None:
    old = {"when": "all", "ignoredAfter": 2, "allClear": True, "quietPhones": False, "problems": True}
    assert AdminRules.from_panel(old) == AdminRules()
    for bad in ({"summaryDay": 7}, {"summaryTime": "25:00"}, {"summaryTime": ""}):
        with pytest.raises(ValueError):
            AdminRules.from_panel({**old, **bad})
