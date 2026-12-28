"""The upload clock and the alert rules. Plain logic: no Immich, no database, no clock of its own.

Everything takes `now` as an argument, so tests can run weeks in milliseconds.

How the clock works:
- The clock starts when immissing first sees a person. Immich does not tell an admin when
  someone else last uploaded, so until the first new upload we count from then.
- A higher count means an upload just happened. A lower count (deletions) resets the
  baseline and leaves the clock alone.
- When Immich is unreachable, every clock pauses: nobody could upload, so that time
  doesn't count against them.
- People are tracked, not phones. Someone with two phones is fine if either uploads.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Any, Literal

AdminWhen = Literal["all", "ignored", "never"]
Standing = Literal["ok", "missing", "no_phone", "waiting", "snoozed"]
EventKind = Literal["alert", "reminder", "ignored", "all_clear", "quiet_phone", "problem", "recovered", "undelivered", "connected", "no_photos", "update", "summary"]

# A phone silent for this long, then seen again, has "come back"
PHONE_SILENT = timedelta(days=2)
# Hold the "connected" note this long: if a photo arrives first, one all clear says it all
CONNECTED_HOLD = timedelta(minutes=30)

UNITS = {"hours": timedelta(hours=1), "days": timedelta(days=1), "weeks": timedelta(weeks=1)}


def duration(value: Any) -> timedelta:
    """Accepts the panel's {"amount": 3, "unit": "days"}, or a timedelta."""
    if isinstance(value, timedelta):
        return value
    amount, unit = value["amount"], value["unit"]
    if unit not in UNITS or not isinstance(amount, (int, float)) or amount <= 0:
        raise ValueError(f"bad duration {value!r}")
    return amount * UNITS[unit]


def clock_time(value: Any) -> time:
    return value if isinstance(value, time) else time.fromisoformat(value)


@dataclass
class Rules:
    """Server-wide defaults. A person can have their own copy."""

    alert_after: timedelta = timedelta(days=3)
    repeat_every: timedelta = timedelta(days=2)
    max_repeats: int = 3  # 0 means keep reminding until uploads resume
    back_after: timedelta = timedelta(days=2)  # phone back in contact, still no photos; backup may wait for Wi-Fi or a charger
    quiet_hours: bool = True
    quiet_from: time = time(21, 0)
    quiet_to: time = time(8, 0)
    all_clear: bool = True
    tell_user: bool = True  # no longer used: whether a person is messaged depends on their own channels

    @classmethod
    def from_panel(cls, raw: dict[str, Any]) -> Rules:
        return cls(
            alert_after=duration(raw["alertAfter"]),
            repeat_every=duration(raw["repeatEvery"]),
            max_repeats=max(0, int(raw["maxRepeats"])),
            back_after=duration(raw["backAfter"]) if raw.get("backAfter") else timedelta(days=2),
            quiet_hours=bool(raw["quietHours"]),
            quiet_from=clock_time(raw["quietFrom"]),
            quiet_to=clock_time(raw["quietTo"]),
            all_clear=bool(raw["allClear"]),
            tell_user=bool(raw.get("tellUser", True)),
        )


@dataclass
class AdminRules:
    """What the admin hears about. Server-wide."""

    when: AdminWhen = "all"
    ignored_after: int = 2  # used when `when` is "ignored"
    all_clear: bool = True
    quiet_phones: bool = False
    problems: bool = True
    summary: bool = False  # one message a week, sent even when all is well
    summary_day: int = 0  # 0 is Sunday, as in the panel
    summary_time: time = time(9, 0)

    @classmethod
    def from_panel(cls, raw: dict[str, Any]) -> AdminRules:
        when = raw["when"]
        if when not in ("all", "ignored", "never"):
            raise ValueError(f"bad admin setting {when!r}")
        day = int(raw.get("summaryDay", 0))
        if not 0 <= day <= 6:
            raise ValueError(f"bad day {day!r}")
        return cls(
            when=when,
            ignored_after=max(1, int(raw["ignoredAfter"])),
            all_clear=bool(raw["allClear"]),
            quiet_phones=bool(raw["quietPhones"]),
            problems=bool(raw["problems"]),
            summary=bool(raw.get("summary", False)),
            summary_day=day,
            summary_time=clock_time(raw.get("summaryTime", "09:00")),
        )


@dataclass
class PersonState:
    id: str
    watching_since: datetime
    watch: bool = False  # people start unwatched, so nobody is messaged by surprise
    snoozed_until: datetime | None = None
    rules: Rules | None = None  # None means the server defaults
    baseline: int | None = None
    last_upload: datetime | None = None  # shown to people; None until the first one we see
    quiet_since: datetime | None = None  # timing reference; moved forward by Immich outages
    steps: int = 0  # 0 = no alert yet, 1 = alert sent, 2+ = reminders sent too
    last_step: datetime | None = None
    admin_told: bool = False
    back_since: datetime | None = None  # a phone made contact again after the alert, no upload yet
    back_step: int = 0  # 1 = told it is connected, 2 = told no photos came; each once per silence

    def __post_init__(self) -> None:
        if self.quiet_since is None:
            self.quiet_since = self.last_upload or self.watching_since

    def snoozed(self, now: datetime) -> bool:
        return self.snoozed_until is not None and now < self.snoozed_until


@dataclass
class DeviceState:
    id: str
    user_id: str
    kind: str
    model: str
    system: str
    app_version: str | None
    signed_in: datetime
    last_seen: datetime
    gone: bool = False
    nickname: str = ""
    quiet_since: datetime | None = None  # like PersonState.quiet_since
    quiet_told: bool = False

    def __post_init__(self) -> None:
        if self.quiet_since is None:
            self.quiet_since = self.last_seen


@dataclass(frozen=True)
class Event:
    kind: EventKind
    at: datetime
    person_id: str | None = None
    device_id: str | None = None
    to_user: bool = False
    to_admin: bool = False
    repeat: int = 0  # 0 for the first alert, then the reminder number
    detail: str = ""


def observe(person: PersonState, count: int, now: datetime) -> bool:
    """Feed one reading of a person's count. True when it shows a new upload."""
    if person.baseline is None:
        person.baseline = count
        return False
    if count > person.baseline:
        person.baseline = count
        person.last_upload = now
        person.quiet_since = now
        return True
    if count < person.baseline:
        person.baseline = count  # deletions: new baseline, clock untouched
    return False


def pause(person: PersonState, gap: timedelta) -> None:
    """Immich was unreachable for `gap`: that time doesn't count."""
    assert person.quiet_since is not None
    person.quiet_since += gap
    if person.last_step is not None:
        person.last_step += gap
    if person.back_since is not None:
        person.back_since += gap


def pause_device(device: DeviceState, gap: timedelta) -> None:
    assert device.quiet_since is not None
    device.quiet_since += gap


def in_quiet_hours(rules: Rules, local: datetime) -> bool:
    if not rules.quiet_hours or rules.quiet_from == rules.quiet_to:
        return False
    t = local.time().replace(tzinfo=None)
    start, end = rules.quiet_from, rules.quiet_to
    if start < end:
        return start <= t < end
    return t >= start or t < end  # wraps past midnight


def last_summary_time(admin: AdminRules, now: datetime, tz: tzinfo) -> datetime:
    """The latest moment, up to now, that the weekly summary was set for."""
    local = now.astimezone(tz)
    days_ago = (local.isoweekday() % 7 - admin.summary_day) % 7

    def on(date: date) -> datetime:
        # In UTC, so a time the clocks skip in spring is a real moment (an hour later) and not "already past"
        return datetime.combine(date, admin.summary_time, tz).astimezone(timezone.utc)

    latest = local.date() - timedelta(days=days_ago)
    return on(latest) if on(latest) <= now else on(latest - timedelta(days=7))


def standing(person: PersonState, defaults: Rules, phone_signed_in: bool, now: datetime) -> Standing:
    """How a watched person is doing, the same as their badge in the panel."""
    if person.snoozed(now):
        return "snoozed"
    assert person.quiet_since is not None
    rules = person.rules or defaults
    if person.steps > 0 or now - (person.last_upload or person.quiet_since) >= rules.alert_after:
        return "missing"
    if person.last_upload is None:
        return "waiting" if phone_signed_in else "no_phone"
    return "ok"


def _user_gets_step(rules: Rules, step: int) -> bool:
    """The person's copy. Whether it can reach them is decided at sending: without a verified
    channel of their own it goes to the admin instead."""
    return step == 0 or rules.max_repeats == 0 or step <= rules.max_repeats


def _admin_gets_step(rules: Rules, admin: AdminRules, step: int) -> bool:
    if admin.when == "all":
        return step == 0 or rules.max_repeats == 0 or step <= rules.max_repeats
    if admin.when == "ignored":
        # Told once the person has let `ignored_after` reminders go by without an upload
        return step == admin.ignored_after + 1
    return False


def _steps_left(rules: Rules, admin: AdminRules, step: int) -> bool:
    if rules.max_repeats == 0 or step <= rules.max_repeats:
        return True
    return admin.when == "ignored" and step <= admin.ignored_after + 1


def decide(
    person: PersonState,
    defaults: Rules,
    admin: AdminRules,
    now: datetime,
    tz: tzinfo,
    uploaded: bool,
) -> list[Event]:
    """What to send for one person after a reading. Updates the person's state."""
    rules = person.rules or defaults

    if uploaded:
        events: list[Event] = []
        if person.steps > 0:
            to_user = person.watch and rules.all_clear
            to_admin = person.admin_told and admin.all_clear
            if to_user or to_admin:
                events.append(Event("all_clear", now, person.id, to_user=to_user, to_admin=to_admin))
        person.steps, person.last_step, person.admin_told = 0, None, False
        person.back_since, person.back_step = None, 0
        return events

    if not person.watch or person.snoozed(now):
        return []

    if person.back_since is not None and person.back_step < 2:
        # First: connected, waiting for an upload. Then backup gets time to run before the follow-up.
        # Reminders wait too: they may have just fixed it.
        wait = CONNECTED_HOLD if person.back_step == 0 else rules.back_after
        if now - person.back_since < wait or in_quiet_hours(rules, now.astimezone(tz)):
            return []
        person.back_step += 1
        person.back_since = person.last_step = now  # the wait, and the next reminder, count from here
        tell_admin = admin.when == "all"
        person.admin_told = person.admin_told or tell_admin
        return [Event("connected" if person.back_step == 1 else "no_photos", now, person.id, to_user=True, to_admin=tell_admin)]

    step = person.steps
    if not _steps_left(rules, admin, step):
        return []
    assert person.quiet_since is not None
    if step == 0:
        due = now - person.quiet_since >= rules.alert_after
    else:
        assert person.last_step is not None
        due = now - person.last_step >= rules.repeat_every
    if not due:
        return []
    if in_quiet_hours(rules, now.astimezone(tz)):
        return []  # held until quiet hours end

    to_user = _user_gets_step(rules, step)
    to_admin = _admin_gets_step(rules, admin, step)
    person.steps += 1
    person.last_step = now
    person.admin_told = person.admin_told or to_admin
    if not (to_user or to_admin):
        return []
    if to_user:
        kind: EventKind = "alert" if step == 0 else "reminder"
    else:
        kind = "alert" if step == 0 else ("ignored" if admin.when == "ignored" else "reminder")
    return [Event(kind, now, person.id, to_user=to_user, to_admin=to_admin, repeat=step)]


def note_phone_back(person: PersonState, seen_before: datetime | None, devices: list[DeviceState], now: datetime) -> None:
    """After an alert: a silent phone made contact again, or a phone was signed in. If photos still
    don't arrive, that is a different problem from a silent phone, with its own messages."""
    if person.steps == 0 or person.back_step == 2:
        return
    phones = [d for d in devices if d.kind == "phone" and not d.gone]
    if not phones:
        person.back_since = None  # signed out again: nothing is connected
        return
    if person.back_since is not None:
        return
    seen = max(d.last_seen for d in phones)
    signed_in = max(d.signed_in for d in phones)
    just_signed_in = person.last_step is not None and signed_in > person.last_step
    if just_signed_in or (seen_before is not None and seen - seen_before >= PHONE_SILENT):
        person.back_since = now


def start_from_last_contact(person: PersonState, devices: list[DeviceState]) -> bool:
    """A phone or browser can't upload without connecting to Immich. So while no upload has been
    seen, and every device of theirs went silent before watching began, count from their last
    contact instead of from the day watching began. True when it moved the clock.

    Uploads made with an API key (immich-go, the CLI) don't show up as devices; any upload seen
    later resets the clock as usual."""
    if person.last_upload is not None or person.steps > 0 or not devices:
        return False
    latest = max(d.last_seen for d in devices)
    assert person.quiet_since is not None
    if latest < person.watching_since and latest < person.quiet_since:
        person.quiet_since = latest
        return True
    return False


def decide_quiet_phone(
    device: DeviceState,
    person: PersonState,
    defaults: Rules,
    admin: AdminRules,
    now: datetime,
    tz: tzinfo | None = None,
) -> Event | None:
    """A phone that went silent, told to the admin only, once per quiet spell, outside quiet hours."""
    if not admin.quiet_phones or device.kind != "phone" or device.gone or device.quiet_told:
        return None
    if not person.watch or person.snoozed(now):
        return None
    if person.admin_told:
        return None  # the admin already knows this person's uploads stopped
    rules = person.rules or defaults
    assert device.quiet_since is not None
    if now - device.quiet_since < rules.alert_after:
        return None
    if tz is not None and in_quiet_hours(rules, now.astimezone(tz)):
        return None  # held until quiet hours end
    device.quiet_told = True
    return Event("quiet_phone", now, person.id, device.id, to_admin=True)


__all__ = [
    "AdminRules",
    "DeviceState",
    "Event",
    "PersonState",
    "Rules",
    "decide",
    "decide_quiet_phone",
    "duration",
    "in_quiet_hours",
    "last_summary_time",
    "note_phone_back",
    "observe",
    "pause",
    "pause_device",
    "standing",
    "start_from_last_contact",
]
