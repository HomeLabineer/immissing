"""Sending: real SMTP against a local mail server, and the outbox with a fake sender."""

import socket
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from email import message_from_bytes
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from aiosmtpd.controller import Controller

from immissing import mail
from immissing.rules import Event, PersonState, Rules
from immissing.sender import Sender, human_gap
from immissing.store import Store

TZ = ZoneInfo("Etc/GMT+5")
NOW = datetime(2026, 3, 9, 17, 0, tzinfo=timezone.utc)


# real SMTP ---------------------------------------------------------------------------


class Inbox:
    def __init__(self) -> None:
        self.messages: list[Any] = []

    async def handle_DATA(self, server: Any, session: Any, envelope: Any) -> str:  # noqa: N802
        self.messages.append((envelope.rcpt_tos, message_from_bytes(envelope.content)))
        return "250 OK"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture
def smtp() -> Iterator[tuple[Inbox, int]]:
    inbox = Inbox()
    port = free_port()
    controller = Controller(inbox, hostname="127.0.0.1", port=port)
    controller.start()
    yield inbox, port
    controller.stop()


def config(port: int, **extra: str) -> dict[str, str]:
    return {"host": "127.0.0.1", "port": str(port), "security": "none", "from": "immissing <photos@example.com>", **extra}


def test_sends_a_real_email(smtp: tuple[Inbox, int]) -> None:
    inbox, port = smtp
    mail.send(config(port), "walt@example.com", "immissing your photos, Walt", "Hi Walt, line one.\n\nLine two.")
    [(rcpt, message)] = inbox.messages
    assert rcpt == ["walt@example.com"]
    assert message["From"] == "immissing <photos@example.com>"
    assert message["Subject"] == "immissing your photos, Walt"
    assert message["Message-ID"].endswith("@example.com>")
    assert message.get_payload(decode=True).decode().replace("\r\n", "\n").strip() == "Hi Walt, line one.\n\nLine two."


def test_clear_errors() -> None:
    port = free_port()  # nothing listens here
    with pytest.raises(mail.SendError, match="refused the connection"):
        mail.send(config(port), "walt@example.com", "s", "b")
    with pytest.raises(mail.SendError, match="Can't find the mail server"):
        mail.send({**config(port), "host": "no-such-host.invalid"}, "walt@example.com", "s", "b")
    with pytest.raises(mail.SendError, match="From address"):
        mail.send({**config(port), "from": "nobody"}, "walt@example.com", "s", "b")
    with pytest.raises(mail.SendError, match="isn't an email address"):
        mail.send(config(port), "walt", "s", "b")
    with pytest.raises(mail.SendError, match="No mail server"):
        mail.send({**config(port), "host": ""}, "walt@example.com", "s", "b")


def test_starttls_missing_is_explained(smtp: tuple[Inbox, int]) -> None:
    _, port = smtp
    with pytest.raises(mail.SendError, match="doesn't offer STARTTLS"):
        mail.send(config(port, security="starttls"), "walt@example.com", "s", "b")


def test_password_never_in_errors(smtp: tuple[Inbox, int]) -> None:
    _, port = smtp
    secret = "smtp-password-not-real"
    with pytest.raises(mail.SendError) as e:
        mail.send(config(port, username="photos", password=secret), "walt@example.com", "s", "b")
    assert secret not in str(e.value)


# the outbox --------------------------------------------------------------------------


class FakeMail:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []
        self.fail_for: set[str] = set()

    def __call__(self, cfg: dict[str, Any], to: str, subject: str, body: str) -> None:
        if to in self.fail_for:
            raise mail.SendError("The mail server refused it")
        self.sent.append((to, subject, body))


EMAIL = {"id": "c1", "type": "email", "name": "Family email", "enabled": True, "adminOn": True,
         "adminAddress": "admin@example.com", "config": {"host": "smtp.example.com"}}
NTFY = {"id": "c2", "type": "ntfy", "name": "Home ntfy", "enabled": True, "adminOn": True,
        "adminAddress": "homelab", "config": {"server": "https://ntfy.example.com"}}


@pytest.fixture
def store(tmp_path: Path) -> Store:
    store = Store(tmp_path / "immissing.db")
    store.defaults = Rules(quiet_hours=False)
    store.set_meta("channels", [EMAIL])
    walt = PersonState(id="walt", watching_since=NOW - timedelta(days=10), watch=True, baseline=5)
    store.save_person(walt, email="walt@example.com", name="Walt Brennan", is_admin=False, in_immich=True)
    return store


def deliveries(store: Store) -> list[tuple[str, str, str, str]]:
    return [(r["kind"], r["to_label"], r["status"], r["error"]) for r in store.db.execute("SELECT * FROM deliveries ORDER BY id")]


def verified(store: Store, address: str = "") -> None:
    """Walt's email switched on and verified (as the panel's test + They got it would)."""
    target = address or "walt@example.com"
    store.set_reach("walt", {"c1": {"on": True, "address": address, "tested": target, "verified": target}})


async def test_no_verified_channel_means_the_admin_gets_it(store: Store) -> None:
    fake = FakeMail()
    store.set_reach("walt", {"c1": {"on": True, "address": ""}})  # on, but never verified
    store.add_event(Event("alert", NOW, "walt", to_user=True, to_admin=False))
    assert await Sender(store, fake).process(NOW, TZ, "https://photos.example.com") == 1
    assert [to for to, _, _ in fake.sent] == ["admin@example.com"]
    assert deliveries(store) == [("alert", "you", "sent", "")]
    subject, body = fake.sent[0][1:]
    assert subject == "Walt Brennan: no uploads for 10 days"
    assert "since we started watching on Fri, Feb 27" in body


async def test_a_verified_channel_reaches_the_person(store: Store) -> None:
    fake = FakeMail()
    verified(store)
    store.add_event(Event("reminder", NOW, "walt", to_user=True, to_admin=False, repeat=2))
    await Sender(store, fake).process(NOW, TZ, "https://photos.example.com")
    [(to, subject, body)] = fake.sent
    assert to == "walt@example.com"
    assert subject == "Still immissing your photos, Walt"
    assert body.startswith("Hi Walt, it's been 10 days")


async def test_own_address_and_channel_wording(store: Store) -> None:
    fake = FakeMail()
    verified(store, "walt.other@example.com")
    store.set_meta("channel_messages", {"c1": {"user": {"alert": {"subject": "Hey {name}", "body": "Short one for {name}."}}}})
    store.add_event(Event("alert", NOW, "walt", to_user=True))
    await Sender(store, fake).process(NOW, TZ, "")
    assert fake.sent == [("walt.other@example.com", "Hey Walt", "Short one for Walt.")]


async def test_a_changed_address_needs_verifying_again(store: Store) -> None:
    from immissing.panel import update_reach

    fake = FakeMail()
    verified(store)
    update_reach(store, "walt", "walt@example.com", {"c1": {"on": True, "address": "new@example.com"}})
    store.add_event(Event("alert", NOW, "walt", to_user=True))
    await Sender(store, fake).process(NOW, TZ, "")
    assert [to for to, _, _ in fake.sent] == ["admin@example.com"]


async def test_test_then_verify(store: Store) -> None:
    fake = FakeMail()
    sender = Sender(store, fake)
    store.set_reach("walt", {"c1": {"on": True, "address": ""}})
    assert sender.verify_person_channel("walt", "c1", NOW) is False  # nothing tested yet
    result = await sender.test_person_channel("walt", "c1", NOW)
    assert result.ok and fake.sent[0][0] == "walt@example.com"
    assert sender.person_targets("walt") == []  # sent is not verified
    assert sender.verify_person_channel("walt", "c1", NOW) is True
    assert [(c["id"], to) for c, to in sender.person_targets("walt")] == [("c1", "walt@example.com")]


async def test_failures_are_retried_then_the_admin_is_told(store: Store) -> None:
    fake = FakeMail()
    fake.fail_for = {"walt@example.com"}
    verified(store)
    store.add_event(Event("alert", NOW, "walt", to_user=True))
    sender = Sender(store, fake)
    await sender.process(NOW, TZ, "")
    assert deliveries(store) == [("alert", "walt@example.com", "failed", "The mail server refused it")]
    # Tries again after 15 minutes, 1 hour and 4 hours; nothing for the admin until the last one fails
    later = NOW
    for wait in (timedelta(minutes=15), timedelta(hours=1), timedelta(hours=4)):
        await sender.process(later + timedelta(minutes=1), TZ, "")
        assert fake.sent == []
        later += wait
    await sender.process(later + timedelta(minutes=1), TZ, "")
    assert [(r["kind"], r["status"]) for r in store.db.execute("SELECT * FROM deliveries ORDER BY id")] == [
        ("alert", "failed"),
        ("undelivered", "sent"),
    ]
    assert store.db.execute("SELECT attempts FROM deliveries WHERE id = 1").fetchone()[0] == 4
    assert fake.sent[0][1] == "immissing couldn't reach Walt Brennan"
    assert "The alert for Walt Brennan by Family email didn't go out" in fake.sent[0][2]


async def test_a_retry_that_works(store: Store) -> None:
    fake = FakeMail()
    fake.fail_for = {"admin@example.com"}
    store.add_event(Event("alert", NOW, "walt", to_admin=True))
    sender = Sender(store, fake)
    await sender.process(NOW, TZ, "")
    fake.fail_for = set()
    await sender.process(NOW + timedelta(minutes=16), TZ, "")
    assert deliveries(store) == [("alert", "you", "sent", "")]
    assert len(fake.sent) == 1


async def test_other_channel_types_go_through_apprise(store: Store) -> None:
    pushed: list[tuple[str, str, str]] = []

    def fake_apprise(channel: dict[str, Any], to: str, subject: str, body: str) -> None:
        pushed.append((channel["type"], to, subject))

    store.set_meta("channels", [EMAIL, NTFY])
    store.add_event(Event("problem", NOW, to_admin=True, detail="unreachable"))
    await Sender(store, FakeMail(), fake_apprise).process(NOW, TZ, "")
    assert deliveries(store) == [("problem", "you", "sent", ""), ("problem", "you", "sent", "")]
    assert pushed == [("ntfy", "homelab", "immissing: Immich can't be reached")]


async def test_no_admin_channel(store: Store) -> None:
    store.set_meta("channels", [{**EMAIL, "adminOn": False}])
    store.add_event(Event("recovered", NOW, to_admin=True, detail=str(3 * 3600)))
    await Sender(store, FakeMail()).process(NOW, TZ, "")
    assert deliveries(store) == [("recovered", "you", "skipped", "No channel reaches you")]


async def test_channel_test_records_the_result(store: Store) -> None:
    fake = FakeMail()
    sender = Sender(store, fake)
    result = await sender.test_channel("c1", NOW)
    assert result.ok and fake.sent[0][0] == "admin@example.com"
    assert store.get_meta("channels")[0]["lastTest"]["ok"] is True
    fake.fail_for = {"admin@example.com"}
    result = await sender.test_channel("c1", NOW)
    assert not result.ok and store.get_meta("channels")[0]["lastTest"]["ok"] is False


async def test_nothing_sent_twice(store: Store) -> None:
    fake = FakeMail()
    store.add_event(Event("alert", NOW, "walt", to_admin=True))
    sender = Sender(store, fake)
    await sender.process(NOW, TZ, "")
    await sender.process(NOW, TZ, "")
    assert len(fake.sent) == 1


def test_human_gap() -> None:
    assert human_gap(30) == "1 minute"
    assert human_gap(45 * 60) == "45 minutes"
    assert human_gap(3 * 3600) == "3 hours"
    assert human_gap(5 * 86400) == "5 days"


def test_help_link_in_messages(store: Store) -> None:
    sender = Sender(store, FakeMail())
    assert sender.help_url == "https://docs.immich.app/features/mobile-backup"
    store.set_meta("help_url", "https://example.com/phone-help")
    assert sender.help_url == "https://example.com/phone-help"



def test_wording_for_last_contact_and_no_phone() -> None:
    from immissing.messages import person_values

    common = dict(name="Wren Example", last_upload=None, watching_since=NOW, app_last_seen=NOW - timedelta(days=60),
                  immich_url="", repeat=1, now=NOW, tz=TZ)
    user = person_values(audience="user", last_contact=NOW - timedelta(days=60), contact_by_phone=True, **common)
    assert user["last_upload"] == "Thu, Jan 8, when your phone last reached Immich"
    assert user["days"] == "60" and user["phone_note"] == ""
    admin = person_values(audience="admin", last_contact=NOW - timedelta(days=16), contact_by_phone=False, **common)
    assert admin["last_upload"] == "Sat, Feb 21, when they last used Immich"
    none = person_values(audience="user", phone_signed_in=False, **{**common, "immich_url": "https://photos.example.com"},
                         email="wren@example.com", admin_name="Sam Admin", admin_email="sam@example.com")
    assert none["last_upload"].startswith("we started watching on")
    assert none["phone_note"] == (
        "No phone of yours is signed in to Immich, so nothing can back up. To set it up, install the Immich app, "
        "enter the server address https://photos.example.com, and sign in with wren@example.com, then turn on backup. "
        "Forgot your password? Ask Sam Admin (sam@example.com) to reset it. "
    )
    assert none["admin_contact"] == "Sam Admin (sam@example.com)"
    nobody = person_values(audience="user", **common)
    assert nobody["admin_contact"] == "your Immich admin"


async def test_alert_now_goes_out_unverified_and_counts(store: Store) -> None:
    fake = FakeMail()
    sender = Sender(store, fake)
    assert await sender.alert_now("walt", NOW, TZ, "") == []  # nothing switched on
    store.set_reach("walt", {"c1": {"on": True, "address": ""}})
    [result] = await sender.alert_now("walt", NOW, TZ, "")
    assert result.ok
    [(to, subject, body)] = fake.sent
    assert (to, subject) == ("walt@example.com", "immissing your photos, Walt")
    assert "No phone of yours is signed in to Immich" in body  # Walt has no devices here
    assert store.reach("walt")["c1"]["tested"] == "walt@example.com"
    walt = store.person("walt")
    assert (walt.steps, walt.last_step) == (1, NOW)  # the next step is a reminder
    assert deliveries(store) == [("alert", "walt@example.com", "sent", "")]


def test_help_contact_is_immich_admin_unless_set(store: Store) -> None:
    sender = Sender(store, FakeMail())
    assert sender.help_contact() == {"name": "", "email": ""}
    admin = PersonState(id="boss", watching_since=NOW)
    store.save_person(admin, email="sam@example.com", name="Sam Admin", is_admin=True, in_immich=True)
    assert sender.help_contact() == {"name": "Sam Admin", "email": "sam@example.com"}
    store.set_meta("help_contact", {"name": "The family helpdesk", "email": ""})
    assert sender.help_contact() == {"name": "The family helpdesk", "email": ""}


@pytest.mark.parametrize("kind", ["connected", "no_photos"])
async def test_phone_connected_messages(store: Store, kind: Any) -> None:
    fake = FakeMail()
    walt = store.person("walt")
    walt.watching_since, walt.quiet_since = NOW - timedelta(days=2), NOW - timedelta(days=20)
    store.save_person(walt)
    store.add_event(Event(kind, NOW, "walt", to_user=True, to_admin=True))
    await Sender(store, fake).process(NOW, TZ, "")
    assert fake.sent
    for _, subject, body in fake.sent:
        assert "connected" in subject and "{" not in subject + body
    # The dates still run from the silence, not from when watching began
    assert "Tue, Feb 17" in fake.sent[0][2]
