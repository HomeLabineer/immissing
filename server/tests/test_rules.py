"""The upload clock and alert rules, run in made-up time."""

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from immissing.rules import (
    AdminRules,
    DeviceState,
    PersonState,
    Rules,
    decide,
    decide_quiet_phone,
    in_quiet_hours,
    observe,
    pause,
)

TZ = ZoneInfo("Etc/GMT+5")  # five hours behind UTC, no daylight saving
# Noon local time, well outside quiet hours
START = datetime(2026, 3, 2, 17, 0, tzinfo=timezone.utc)
DAY = timedelta(days=1)
NO_QUIET = Rules(quiet_hours=False)


def watched(**kw) -> PersonState:
    p = PersonState(id="u1", watching_since=START, watch=True, **kw)
    observe(p, 100, START)
    return p


def run(p: PersonState, rules: Rules, admin: AdminRules, until: datetime, count: int = 100,
        step: timedelta = timedelta(minutes=15)):
    """Check every 15 minutes from the last check until `until`, like the real loop."""
    events = []
    now = START
    while now <= until:
        uploaded = observe(p, count, now)
        events += decide(p, rules, admin, now, TZ, uploaded)
        now += step
    return events


def test_clock_starts_when_first_seen() -> None:
    p = watched()
    assert p.last_upload is None
    assert p.quiet_since == START
    assert run(p, NO_QUIET, AdminRules(), START + 3 * DAY - timedelta(minutes=15)) == []
    events = run(p, NO_QUIET, AdminRules(), START + 3 * DAY)
    assert [(e.kind, e.to_user, e.to_admin) for e in events] == [("alert", True, True)]


def test_reminders_then_stop() -> None:
    p = watched()
    events = run(p, NO_QUIET, AdminRules(), START + 30 * DAY)
    assert [(e.kind, e.repeat) for e in events] == [("alert", 0), ("reminder", 1), ("reminder", 2), ("reminder", 3)]
    gaps = [b.at - a.at for a, b in zip(events, events[1:])]
    assert gaps == [2 * DAY] * 3


def test_zero_repeats_means_until_uploads_resume() -> None:
    p = watched()
    rules = Rules(quiet_hours=False, max_repeats=0)
    events = run(p, rules, AdminRules(), START + 13 * DAY)
    assert len(events) == 6  # alert at day 3, reminders at 5, 7, 9, 11, 13


def test_quiet_hours_hold_until_morning() -> None:
    # Watching starts at 10 PM local time, so the alert falls due at 10 PM three days later
    late = datetime(2026, 3, 3, 3, 0, tzinfo=timezone.utc)
    p = PersonState(id="u1", watching_since=late, watch=True)
    observe(p, 5, late)
    events = []
    now = late
    while now <= late + 4 * DAY:
        events += decide(p, Rules(), AdminRules(), now, TZ, observe(p, 5, now))
        now += timedelta(minutes=15)
    first = events[0]
    local = first.at.astimezone(TZ)
    assert first.kind == "alert"
    assert local.time() == time(8, 0)
    assert local.date() == (late + 3 * DAY).astimezone(TZ).date() + timedelta(days=1)


def test_quiet_hours_wrap_midnight() -> None:
    rules = Rules()
    at = lambda h, m=0: datetime(2026, 3, 2, h, m, tzinfo=TZ)  # noqa: E731
    assert in_quiet_hours(rules, at(21))
    assert in_quiet_hours(rules, at(2))
    assert not in_quiet_hours(rules, at(8))
    assert not in_quiet_hours(rules, at(20, 59))
    assert not in_quiet_hours(Rules(quiet_hours=False), at(23))


def test_snooze() -> None:
    p = watched(snoozed_until=START + 10 * DAY)
    events = run(p, NO_QUIET, AdminRules(), START + 10 * DAY - timedelta(minutes=15))
    assert events == []
    events = run(p, NO_QUIET, AdminRules(), START + 10 * DAY)
    assert [e.kind for e in events] == ["alert"]
    assert events[0].at == START + 10 * DAY


def test_deletions_are_not_uploads() -> None:
    p = watched()
    assert observe(p, 90, START + DAY) is False
    assert p.baseline == 90
    assert p.quiet_since == START
    assert p.last_upload is None
    assert observe(p, 91, START + 2 * DAY) is True
    assert p.last_upload == START + 2 * DAY


def test_all_clear_after_upload() -> None:
    p = watched()
    run(p, NO_QUIET, AdminRules(), START + 4 * DAY)
    assert p.steps == 1
    events = decide(p, NO_QUIET, AdminRules(), START + 4 * DAY, TZ, observe(p, 101, START + 4 * DAY))
    assert [(e.kind, e.to_user, e.to_admin) for e in events] == [("all_clear", True, True)]
    assert (p.steps, p.admin_told, p.quiet_since) == (0, False, START + 4 * DAY)


def test_no_all_clear_without_an_alert() -> None:
    p = watched()
    assert decide(p, NO_QUIET, AdminRules(), START + DAY, TZ, observe(p, 101, START + DAY)) == []


def test_admin_only_when_reminders_are_ignored() -> None:
    p = watched()
    admin = AdminRules(when="ignored", ignored_after=2)
    events = run(p, NO_QUIET, admin, START + 30 * DAY)
    assert [(e.kind, e.repeat, e.to_user, e.to_admin) for e in events] == [
        ("alert", 0, True, False),
        ("reminder", 1, True, False),
        ("reminder", 2, True, False),
        ("reminder", 3, True, True),  # two reminders went by without an upload
    ]


def test_admin_told_of_ignored_reminders_beyond_the_users_last() -> None:
    p = watched()
    admin = AdminRules(when="ignored", ignored_after=3)
    events = run(p, Rules(quiet_hours=False, max_repeats=3), admin, START + 30 * DAY)
    assert [(e.kind, e.to_user, e.to_admin) for e in events][-1] == ("ignored", False, True)
    assert len(events) == 5


def test_admin_all_clear_only_if_admin_was_told() -> None:
    p = watched()
    admin = AdminRules(when="ignored", ignored_after=2)
    run(p, NO_QUIET, admin, START + 4 * DAY)
    events = decide(p, NO_QUIET, admin, START + 4 * DAY, TZ, observe(p, 101, START + 4 * DAY))
    assert [(e.to_user, e.to_admin) for e in events] == [(True, False)]


def test_the_person_copy_is_always_decided() -> None:
    """Whether it can reach them is decided at sending; Tell the user no longer exists."""
    p = watched()
    events = run(p, Rules(quiet_hours=False, tell_user=False), AdminRules(when="never"), START + 4 * DAY)
    assert [(e.kind, e.to_user, e.to_admin) for e in events] == [("alert", True, False)]


def test_unwatched_people_get_nothing() -> None:
    p = PersonState(id="u1", watching_since=START)
    observe(p, 1, START)
    assert run(p, NO_QUIET, AdminRules(), START + 30 * DAY) == []


def test_own_rules_win() -> None:
    p = watched(rules=Rules(quiet_hours=False, alert_after=DAY))
    events = run(p, NO_QUIET, AdminRules(), START + DAY)
    assert [e.kind for e in events] == ["alert"]


def test_outage_pauses_the_clock() -> None:
    p = watched()
    pause(p, 2 * DAY)
    assert run(p, NO_QUIET, AdminRules(), START + 5 * DAY - timedelta(minutes=15)) == []
    assert [e.kind for e in run(p, NO_QUIET, AdminRules(), START + 5 * DAY)] == ["alert"]


def phone(last_seen: datetime, **kw) -> DeviceState:
    return DeviceState(id="d1", user_id="u1", kind="phone", model="Pixel 9", system="Android",
                       app_version="3.3.0", signed_in=START - 90 * DAY, last_seen=last_seen, **kw)


def test_quiet_phone_once() -> None:
    p = watched()
    d = phone(START)
    admin = AdminRules(quiet_phones=True)
    assert decide_quiet_phone(d, p, NO_QUIET, admin, START + 3 * DAY - timedelta(minutes=1)) is None
    event = decide_quiet_phone(d, p, NO_QUIET, admin, START + 3 * DAY)
    assert event and (event.kind, event.to_user, event.to_admin, event.device_id) == ("quiet_phone", False, True, "d1")
    assert decide_quiet_phone(d, p, NO_QUIET, admin, START + 9 * DAY) is None


def test_quiet_phone_off_by_default_and_skips() -> None:
    p = watched()
    assert decide_quiet_phone(phone(START), p, NO_QUIET, AdminRules(), START + 9 * DAY) is None
    admin = AdminRules(quiet_phones=True)
    assert decide_quiet_phone(phone(START, gone=True), p, NO_QUIET, admin, START + 9 * DAY) is None
    browser = phone(START)
    browser.kind = "browser"
    assert decide_quiet_phone(browser, p, NO_QUIET, admin, START + 9 * DAY) is None
    snoozed = watched(snoozed_until=START + 30 * DAY)
    assert decide_quiet_phone(phone(START), snoozed, NO_QUIET, admin, START + 9 * DAY) is None
    told = watched()
    told.admin_told = True
    assert decide_quiet_phone(phone(START), told, NO_QUIET, admin, START + 9 * DAY) is None
