"""Whole checks against the fake Immich, with a real SQLite file and made-up time."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from immissing.immich import ImmichClient
from immissing.rules import AdminRules, Rules
from immissing.store import Store
from immissing.watcher import check

from .fake_immich import KEY, FakeImmich

TZ = ZoneInfo("Etc/GMT+5")  # five hours behind UTC, no daylight saving
START = datetime(2026, 3, 2, 17, 0, tzinfo=timezone.utc)
DAY = timedelta(days=1)


def family() -> FakeImmich:
    fake = FakeImmich()
    fake.add_user("maya", "Maya Lindqvist", "maya@example.com", count=500)
    fake.add_user("walt", "Walt Brennan", "walt@example.com", count=80)
    fake.add_session("maya", "m-phone", "iPhone17,1", "iOS", "3.3.0", START - 90 * DAY, START - timedelta(hours=1))
    fake.add_session("maya", "m-web", "Safari", "macOS", None, START - 9 * DAY, START - 2 * DAY)
    fake.add_session("walt", "w-phone", "Pixel 9", "Android", "3.3.0", START - 40 * DAY, START)
    return fake


async def tick(store: Store, fake: FakeImmich, now: datetime):
    async with ImmichClient("https://photos.example.com", KEY, transport=fake.transport()) as c:
        return await check(store, c, now, TZ)


def new_store(path: Path) -> Store:
    store = Store(path / "immissing.db")
    store.defaults = Rules(quiet_hours=False)
    return store


async def test_import_watches_nobody(tmp_path: Path) -> None:
    store, fake = new_store(tmp_path), family()
    for day in range(10):
        result = await tick(store, fake, START + day * DAY)
        assert result.ok and result.events == []
    people = store.people()
    assert [p.watch for p in people] == [False, False]
    assert store.person_info("maya")["name"] == "Maya Lindqvist"
    assert store.get_meta("immich_version") == "3.3.4"


async def test_alert_reminder_restart_and_all_clear(tmp_path: Path) -> None:
    store, fake = new_store(tmp_path), family()
    await tick(store, fake, START)
    walt = store.person("walt")
    walt.watch = True
    store.save_person(walt)

    assert (await tick(store, fake, START + 3 * DAY - timedelta(minutes=15))).events == []
    alert = (await tick(store, fake, START + 3 * DAY)).events
    assert [(e.kind, e.person_id) for e in alert] == [("alert", "walt")]

    # Restart in the middle of an alert: nothing is sent twice, the reminder still comes
    store.close()
    store = Store(tmp_path / "immissing.db")
    assert (await tick(store, fake, START + 4 * DAY)).events == []
    reminder = (await tick(store, fake, START + 5 * DAY)).events
    assert [(e.kind, e.repeat) for e in reminder] == [("reminder", 1)]

    fake.counts["walt"] += 3
    clear = (await tick(store, fake, START + 5 * DAY + timedelta(hours=1))).events
    assert [e.kind for e in clear] == ["all_clear"]
    assert store.person("walt").last_upload == START + 5 * DAY + timedelta(hours=1)
    assert [e.kind for e in store.events("pending")] == ["alert", "reminder", "all_clear"]


async def test_outage_pauses_and_tells_admin_once(tmp_path: Path) -> None:
    store, fake = new_store(tmp_path), family()
    await tick(store, fake, START)
    walt = store.person("walt")
    walt.watch = True
    store.save_person(walt)

    fake.down = True
    first = await tick(store, fake, START + DAY)
    assert not first.ok and first.problem == "unreachable"
    assert [e.kind for e in first.events] == ["problem"]
    assert (await tick(store, fake, START + 2 * DAY)).events == []

    fake.down = False
    back = await tick(store, fake, START + 3 * DAY)
    assert [e.kind for e in back.events] == ["recovered"]
    # Two days down don't count: the alert comes at day 5, not day 3
    assert (await tick(store, fake, START + 5 * DAY - timedelta(minutes=15))).events == []
    assert [e.kind for e in (await tick(store, fake, START + 5 * DAY)).events] == ["alert"]


async def test_people_found_later_start_unwatched(tmp_path: Path) -> None:
    store, fake = new_store(tmp_path), family()
    await tick(store, fake, START)
    fake.add_user("kit", "Kit Nakamura", "kit@example.com", count=3)
    await tick(store, fake, START + DAY)
    kit = store.person("kit")
    assert kit.watch is False and kit.watching_since == START + DAY


async def test_removed_from_immich(tmp_path: Path) -> None:
    store, fake = new_store(tmp_path), family()
    await tick(store, fake, START)
    fake.users = [u for u in fake.users if u["id"] != "walt"]
    await tick(store, fake, START + DAY)
    assert [p.id for p in store.people()] == ["maya"]
    assert store.person_info("walt")["in_immich"] == 0


async def test_devices_are_remembered(tmp_path: Path) -> None:
    store, fake = new_store(tmp_path), family()
    await tick(store, fake, START)
    devices = {d.id: d for d in store.devices("maya")}
    assert devices["m-phone"].kind == "phone" and devices["m-web"].kind == "browser"

    # Maya signs out of the browser: Immich drops it, immissing keeps it as gone
    fake.sessions["maya"] = [s for s in fake.sessions["maya"] if s["id"] != "m-web"]
    await tick(store, fake, START + DAY)
    devices = {d.id: d for d in store.devices("maya")}
    assert devices["m-web"].gone is True
    assert store.forget_device("m-phone") is False  # still signed in
    assert store.forget_device("m-web") is True
    assert [d.id for d in store.devices("maya")] == ["m-phone"]


async def test_quiet_phone_alert(tmp_path: Path) -> None:
    store, fake = new_store(tmp_path), family()
    store.admin = AdminRules(quiet_phones=True)
    await tick(store, fake, START)
    for pid in ("maya", "walt"):
        p = store.person(pid)
        p.watch = True
        store.save_person(p)

    # Maya keeps uploading from her phone; Walt's phone goes silent, but his photos still
    # arrive (say, from a tablet signed in through the browser)
    for hour in range(0, 3 * 24 + 1, 6):
        now = START + timedelta(hours=hour)
        fake.touch("maya", "m-phone", now)
        fake.counts["walt"] += 1
        fake.counts["maya"] += 1
        result = await tick(store, fake, now)
        quiet = [e for e in result.events if e.kind == "quiet_phone"]
        if quiet:
            break
    assert [(e.person_id, e.device_id, e.to_admin, e.to_user) for e in quiet] == [("walt", "w-phone", True, False)]

    # Once per quiet spell
    assert [e for e in (await tick(store, fake, now + DAY)).events if e.kind == "quiet_phone"] == []

    # The phone comes back, then goes quiet again: told again
    fake.touch("walt", "w-phone", now + DAY)
    await tick(store, fake, now + DAY + timedelta(minutes=15))
    later = now + 4 * DAY + timedelta(minutes=15)
    fake.counts["walt"] += 1
    again = [e for e in (await tick(store, fake, later)).events if e.kind == "quiet_phone"]
    assert len(again) == 1


async def test_settings_round_trip(tmp_path: Path) -> None:
    store = new_store(tmp_path)
    rules = Rules(alert_after=2 * DAY, repeat_every=timedelta(hours=12), max_repeats=0)
    store.defaults = rules
    store.admin = AdminRules(when="ignored", ignored_after=3, quiet_phones=True)
    store.close()
    store = Store(tmp_path / "immissing.db")
    assert store.defaults == rules
    assert store.admin == AdminRules(when="ignored", ignored_after=3, quiet_phones=True)


async def test_clock_starts_at_the_last_contact(tmp_path: Path) -> None:
    """Silent devices bound the last upload: an alert can be due as soon as watching starts."""
    store, fake = new_store(tmp_path), FakeImmich()
    fake.add_user("wren", "Wren Example", "wren@example.com", count=900)
    fake.add_session("wren", "w-phone2", "Phone", "Android", "3.3.3", START - 300 * DAY, START - 60 * DAY)
    fake.add_session("wren", "w-web", "Chrome", "Linux", None, START - 90 * DAY, START - 16 * DAY)
    await tick(store, fake, START)
    wren = store.person("wren")
    assert wren.quiet_since == START - 16 * DAY  # the browser was the last contact
    wren.watch = True
    store.save_person(wren)
    events = (await tick(store, fake, START + timedelta(minutes=15))).events
    assert [(e.kind, e.person_id) for e in events] == [("alert", "wren")]


async def test_contact_after_watching_began_changes_nothing(tmp_path: Path) -> None:
    store, fake = new_store(tmp_path), family()
    await tick(store, fake, START)
    assert store.person("maya").quiet_since == START - timedelta(hours=1)  # her phone, an hour before
    fake.touch("maya", "m-phone", START + DAY)
    await tick(store, fake, START + DAY)
    assert store.person("maya").quiet_since == START - timedelta(hours=1)


async def alerted_walt(tmp_path: Path) -> tuple[Store, FakeImmich]:
    """Walt's phone was silent when his alert went out on day 3."""
    store, fake = new_store(tmp_path), family()
    await tick(store, fake, START)
    walt = store.person("walt")
    walt.watch = True
    store.save_person(walt)
    assert [e.kind for e in (await tick(store, fake, START + 3 * DAY)).events] == ["alert"]
    return store, fake


async def test_phone_back_but_no_photos(tmp_path: Path) -> None:
    store, fake = await alerted_walt(tmp_path)
    back = START + 4 * DAY
    fake.touch("walt", "w-phone", back)
    assert (await tick(store, fake, back)).events == []  # held in case a photo follows
    back += timedelta(minutes=30)
    [event] = (await tick(store, fake, back)).events
    assert (event.kind, event.to_user, event.to_admin) == ("connected", True, True)
    assert (await tick(store, fake, back + timedelta(minutes=15))).events == []  # said once
    # The reminder due on day 5 waits while backup gets its chance
    assert (await tick(store, fake, START + 5 * DAY)).events == []
    [event] = (await tick(store, fake, back + 2 * DAY)).events
    assert (event.kind, event.to_user, event.to_admin) == ("no_photos", True, True)
    # Said once; the reminder then counts from here
    assert (await tick(store, fake, back + 3 * DAY)).events == []
    [event] = (await tick(store, fake, back + 4 * DAY)).events
    assert (event.kind, event.repeat) == ("reminder", 1)


async def test_new_phone_signed_in_counts_as_back(tmp_path: Path) -> None:
    store, fake = await alerted_walt(tmp_path)
    fake.add_session("walt", "w-new", "SM-S721U1", "Android", "3.4.2", START + 4 * DAY, START + 4 * DAY)
    # Also when the sign-in happened before this version was running
    assert [e.kind for e in (await tick(store, fake, START + 4 * DAY + timedelta(hours=3))).events] == []
    assert [e.kind for e in (await tick(store, fake, START + 4 * DAY + timedelta(hours=4))).events] == ["connected"]
    fake.counts["walt"] += 1
    assert [e.kind for e in (await tick(store, fake, START + 5 * DAY)).events] == ["all_clear"]
    assert store.person("walt").back_since is None
    assert (await tick(store, fake, START + 7 * DAY)).events == []


async def test_phone_that_never_left_gets_ordinary_reminders(tmp_path: Path) -> None:
    store, fake = await alerted_walt(tmp_path)
    fake.touch("walt", "w-phone", START + DAY)
    await tick(store, fake, START + 3 * DAY + timedelta(minutes=15))
    assert store.person("walt").back_since is None
    assert [e.kind for e in (await tick(store, fake, START + 5 * DAY)).events] == ["reminder"]


async def test_phone_signed_out_again_cancels_it(tmp_path: Path) -> None:
    store, fake = await alerted_walt(tmp_path)
    fake.touch("walt", "w-phone", START + 4 * DAY - timedelta(minutes=30))
    await tick(store, fake, START + 4 * DAY - timedelta(minutes=30))
    assert [e.kind for e in (await tick(store, fake, START + 4 * DAY)).events] == ["connected"]
    fake.sessions["walt"] = []
    assert [e.kind for e in (await tick(store, fake, START + 6 * DAY)).events] == ["reminder"]


async def test_photos_with_the_first_contact_skip_the_connected_note(tmp_path: Path) -> None:
    store, fake = await alerted_walt(tmp_path)
    fake.touch("walt", "w-phone", START + 4 * DAY)
    fake.counts["walt"] += 5
    assert [e.kind for e in (await tick(store, fake, START + 4 * DAY)).events] == ["all_clear"]


async def test_connected_note_waits_for_quiet_hours(tmp_path: Path) -> None:
    store, fake = await alerted_walt(tmp_path)
    store.defaults = Rules()
    night = START + 3 * DAY + timedelta(hours=12)  # midnight local time
    fake.touch("walt", "w-phone", night)
    assert (await tick(store, fake, night)).events == []
    assert [e.kind for e in (await tick(store, fake, night + timedelta(hours=8))).events] == ["connected"]


async def test_photo_soon_after_connecting_sends_one_message(tmp_path: Path) -> None:
    store, fake = await alerted_walt(tmp_path)
    back = START + 4 * DAY
    fake.touch("walt", "w-phone", back)
    assert (await tick(store, fake, back)).events == []
    fake.counts["walt"] += 1
    assert [e.kind for e in (await tick(store, fake, back + timedelta(minutes=15))).events] == ["all_clear"]
    assert (await tick(store, fake, back + timedelta(hours=1))).events == []
