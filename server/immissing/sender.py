"""Sends what the watcher decided, retries what failed, and records every delivery for
the History page.

A person is messaged only on channels the admin switched on for them and verified.
Watched people without one are tracked, and their alerts go to the admin instead.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
from typing import Any

from . import __version__, channels, mail, updates
from .messages import (
    DEFAULT_HELP_URL,
    EDITABLE,
    Message,
    day,
    fill,
    person_values,
    problem_message,
    quiet_phone_message,
    recovered_message,
    summary_message,
    test_message,
    undelivered_message,
    update_message,
    wording,
)
from .panel import PROBLEM_TEXT, address_for, channels_raw, is_verified
from .rules import Event, standing
from .store import Store

log = logging.getLogger("immissing.sender")

SendFn = Callable[[dict[str, Any], str, str, str], None]
WebhookFn = Callable[[dict[str, Any], str, str, str, dict[str, Any]], None]

WHAT = {"alert": "alert", "reminder": "reminder", "ignored": "reminder", "connected": "note that their phone is connected", "no_photos": "note that no photos are arriving", "all_clear": "all clear"}
HISTORY_KIND = {"all_clear": "allClear", "quiet_phone": "quietPhone", "no_photos": "noPhotos"}
# After a failed send, try again after these waits; then give up
RETRY_AFTER = (timedelta(minutes=15), timedelta(hours=1), timedelta(hours=4))


def human_gap(seconds: float) -> str:
    minutes = max(1, int(seconds // 60))
    if minutes < 60:
        return f"{minutes} minute{'s' if minutes != 1 else ''}"
    hours = minutes // 60
    if hours < 48:
        return f"{hours} hour{'s' if hours != 1 else ''}"
    return f"{hours // 24} days"


@dataclass
class Result:
    channel: str
    ok: bool
    error: str = ""


@dataclass
class Delivery:
    event_id: int | None
    kind: str  # as History shows it
    about: str
    person_id: str | None
    to_label: str
    channel: dict[str, Any] | None
    address: str = ""
    message: Message | None = None
    payload: dict[str, Any] | None = None


class Sender:
    def __init__(self, store: Store, send_email: SendFn = mail.send, send_apprise: SendFn = channels.send_apprise,
                 send_webhook: WebhookFn = channels.send_webhook) -> None:
        self.store = store
        self.send_email = send_email
        self.send_apprise = send_apprise
        self.send_webhook = send_webhook

    # settings ------------------------------------------------------------------

    @property
    def help_url(self) -> str:
        return str(self.store.get_meta("help_url", "") or DEFAULT_HELP_URL)

    def immich_admin(self) -> dict[str, str]:
        """The admin account in Immich: the default person people are told to ask for help."""
        row = self.store.db.execute(
            "SELECT name, email FROM people WHERE is_admin = 1 AND in_immich = 1 ORDER BY name LIMIT 1"
        ).fetchone()
        return {"name": row["name"], "email": row["email"]} if row else {"name": "", "email": ""}

    def help_contact(self) -> dict[str, str]:
        """Who messages tell people to ask: the admin's own choice under Messages, else Immich's admin account."""
        own = self.store.get_meta("help_contact") or {}
        detected = self.immich_admin()
        name, email = str(own.get("name") or "").strip(), str(own.get("email") or "").strip()
        if name or email:
            return {"name": name, "email": email}
        return detected

    def channels(self) -> list[dict[str, Any]]:
        return [c for c in channels_raw(self.store) if c.get("enabled")]

    def admin_targets(self) -> list[dict[str, Any]]:
        return [c for c in self.channels() if c.get("adminOn") and str(c.get("adminAddress", "")).strip()]

    def person_targets(self, person_id: str) -> list[tuple[dict[str, Any], str]]:
        """The person's own channels: switched on, verified, and not switched off for everyone."""
        email = (self.store.person_info(person_id) or {}).get("email", "")
        reach = self.store.reach(person_id)
        out = []
        for c in self.channels():
            entry = reach.get(c["id"])
            if c["type"] != "webhook" and entry and is_verified(entry, c, email):
                out.append((c, address_for(entry, c, email)))
        return out

    # one send ------------------------------------------------------------------

    async def send(self, channel: dict[str, Any], to: str, message: Message, payload: dict[str, Any] | None = None) -> str:
        """Empty string when it went out, else why not."""
        config = dict(channel.get("config", {}))
        try:
            if channel["type"] == "email":
                await asyncio.to_thread(self.send_email, config, to, message.subject, message.body)
            elif channel["type"] == "webhook":
                await asyncio.to_thread(self.send_webhook, channel, to, message.subject, message.body, payload or {})
            else:
                await asyncio.to_thread(self.send_apprise, channel, to, message.subject, message.body)
        except mail.SendError as e:
            return channels.tidy(str(e))
        except Exception as e:  # never let one message stop the rest
            log.exception("Sending crashed")
            return f"Sending crashed: {type(e).__name__}"
        return ""

    def record(self, d: Delivery, at: datetime, status: str, error: str = "") -> int:
        retry = None
        if status == "failed" and d.event_id is not None and d.message is not None:
            retry = (at + RETRY_AFTER[0]).isoformat()
        cur = self.store.db.execute(
            "INSERT INTO deliveries (event_id, at, kind, about, to_label, channel_id, channel_name, status, error, "
            "person_id, channel_type, address, subject, body, payload, attempts, next_try) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)",
            (d.event_id, at.isoformat(), d.kind, d.about, d.to_label,
             d.channel["id"] if d.channel else None, d.channel.get("name", "") if d.channel else "",
             status, error[:300], d.person_id, d.channel["type"] if d.channel else None, d.address,
             d.message.subject if d.message else None, d.message.body if d.message else None,
             json.dumps(d.payload) if d.payload else None, retry),
        )
        return int(cur.lastrowid or 0)

    async def deliver(self, d: Delivery, at: datetime) -> str:
        assert d.channel is not None and d.message is not None
        error = await self.send(d.channel, d.address, d.message, d.payload)
        self.record(d, at, "failed" if error else "sent", error)
        if error:
            log.warning("%s to %s by %s failed: %s", d.kind, d.to_label, d.channel.get("name"), error)
        return error

    # what each event says --------------------------------------------------------

    def _person_values(self, person_id: str, audience: str, repeat: int, now: datetime, tz: tzinfo, immich_url: str) -> dict[str, str]:
        person = self.store.person(person_id)
        info = self.store.person_info(person_id) or {}
        devices = self.store.devices(person_id)
        phones = [d.last_seen for d in devices if d.kind == "phone"]
        # The clock may run from their last contact before watching began. Name the phone only if it was the phone.
        early = person.quiet_since if person and person.quiet_since and person.quiet_since < person.watching_since else None
        assert person is not None
        values = person_values(
            name=info.get("name", ""), audience=audience, last_upload=person.last_upload,
            watching_since=person.watching_since, app_last_seen=max(phones) if phones else None,
            immich_url=immich_url, repeat=repeat, now=now, tz=tz,
            last_contact=early,
            contact_by_phone=any(d.kind == "phone" and d.last_seen == early for d in devices),
            phone_signed_in=any(d.kind == "phone" and not d.gone for d in devices),
            email=info.get("email", ""),
            admin_name=self.help_contact()["name"],
            admin_email=self.help_contact()["email"],
        )
        values["help_url"] = self.help_url
        return values

    def _editable(self, audience: str, kind: str, channel_id: str, values: dict[str, str]) -> Message:
        text = wording(self.store.get_meta("messages"), self.store.get_meta("channel_messages", {}).get(channel_id), audience, kind)
        return Message(fill(text.subject, values), fill(text.body, values))

    def _fixed(self, event: Event, tz: tzinfo) -> Message:
        if event.kind == "quiet_phone":
            device = next((d for d in self.store.devices() if d.id == event.device_id), None)
            name = (self.store.person_info(event.person_id or "") or {}).get("name", "Someone")
            label = (device.nickname or device.model) if device else "a phone"
            return quiet_phone_message(name, label, device.last_seen if device else event.at, tz)
        if event.kind == "problem":
            return problem_message(PROBLEM_TEXT.get(event.detail, event.detail))
        if event.kind == "recovered":
            try:
                return recovered_message(human_gap(float(event.detail)))
            except ValueError:
                return recovered_message("a while")
        if event.kind == "undelivered":
            detail = json.loads(event.detail)
            return undelivered_message(detail["what"], detail["person"], detail["channel"], detail["error"])
        if event.kind == "update":
            return update_message(event.detail, __version__, updates.page(event.detail))
        if event.kind == "summary":
            return self.summary(event.at, tz)
        raise ValueError(f"no wording for {event.kind}")

    def summary(self, now: datetime, tz: tzinfo) -> Message:
        """Everyone watched, with a line for each person who isn't backing up, longest silence first."""
        fine = 0
        rest: list[tuple[int, datetime, str]] = []
        watched = [p for p in self.store.people() if p.watch]
        for p in watched:
            phone = any(d.kind == "phone" and not d.gone for d in self.store.devices(p.id))
            how = standing(p, self.store.defaults, phone, now)
            if how == "ok":
                fine += 1
                continue
            since = p.last_upload or p.quiet_since or p.watching_since
            if how == "missing":
                days = max(0, (now - since).days)
                text = f"no uploads for {days} day{'' if days == 1 else 's'}"
            elif how == "snoozed" and p.snoozed_until:
                text = f"snoozed until {day(p.snoozed_until, tz)}"
            else:
                text = "no phone signed in" if how == "no_phone" else "waiting for the first upload"
            name = (self.store.person_info(p.id) or {}).get("name", "")
            rest.append((("missing", "no_phone", "waiting", "snoozed").index(how), since, f"{name}: {text}"))
        problem = self.store.get_meta("outage_problem")
        return summary_message(fine, len(watched), [line for _, _, line in sorted(rest)],
                               PROBLEM_TEXT.get(problem, problem) if problem else None)

    def _about(self, event: Event, info: dict[str, Any] | None) -> str:
        if event.kind == "problem":
            return PROBLEM_TEXT.get(event.detail, event.detail)
        if event.kind == "recovered":
            return "Immich is back"
        if event.kind == "update":
            return f"immissing {event.detail} is available"
        if event.kind == "summary":
            return "Weekly summary"
        about = info["name"] if info else "immissing"
        if event.kind == "quiet_phone":
            device = next((d for d in self.store.devices() if d.id == event.device_id), None)
            if device:
                about = f"{device.nickname or device.model}, {about}"
        return about

    # the outbox ------------------------------------------------------------------

    async def process(self, now: datetime, tz: tzinfo, immich_url: str) -> int:
        """Send everything queued, then retry what is due. Returns how many events were handled."""
        handled = 0
        for round_ in range(4):  # notes about failed sends are queued while sending; pick them up too
            if round_ > 0:
                await self.retry(now)
            rows = self.store.db.execute("SELECT * FROM events WHERE status = 'pending' ORDER BY id").fetchall()
            if not rows:
                if round_ > 0:
                    break
                continue
            for r in rows:
                event = Event(kind=r["kind"], at=datetime.fromisoformat(r["at"]), person_id=r["person_id"],
                              device_id=r["device_id"], to_user=bool(r["to_user"]), to_admin=bool(r["to_admin"]),
                              repeat=r["repeat"], detail=r["detail"])
                await self._handle(r["id"], event, now, tz, immich_url)
                self.store.db.execute("UPDATE events SET status = 'done' WHERE id = ?", (r["id"],))
                handled += 1
        return handled

    async def _handle(self, event_id: int, event: Event, now: datetime, tz: tzinfo, immich_url: str) -> None:
        info = self.store.person_info(event.person_id) if event.person_id else None
        kind = HISTORY_KIND.get(event.kind, event.kind)
        about = self._about(event, info)
        payload = {"event": kind, "person": info["name"] if info else None, "email": info["email"] if info else None}

        reach = self.person_targets(event.person_id) if event.person_id else []
        # Someone with no verified channel of their own: the admin gets their alert instead
        to_admin = event.to_admin or (event.to_user and event.kind in EDITABLE and not reach)
        if to_admin:
            values = self._person_values(event.person_id, "admin", event.repeat, now, tz, immich_url) if event.kind in EDITABLE and event.person_id else None
            targets = self.admin_targets()
            if not targets:
                self.record(Delivery(event_id, kind, about, event.person_id, "you", None), now, "skipped", "No channel reaches you")
            for channel in targets:
                message = self._editable("admin", EDITABLE[event.kind], channel["id"], values or {}) if event.kind in EDITABLE else self._fixed(event, tz)
                await self.deliver(Delivery(event_id, kind, about, event.person_id, "you", channel,
                                            channel["adminAddress"], message, {**payload, "to": "admin"}), now)

        if event.to_user and event.kind in EDITABLE and event.person_id and info and reach:
            values = self._person_values(event.person_id, "user", event.repeat, now, tz, immich_url)
            for channel, address in reach:
                message = self._editable("user", EDITABLE[event.kind], channel["id"], values)
                await self.deliver(Delivery(event_id, kind, about, event.person_id, address, channel, address, message,
                                            {**payload, "to": "user"}), now)

    def _retry_address(self, row: Any, channel: dict[str, Any]) -> str:
        """Where a failed message may still go: settings can change while it waits. Empty means nowhere."""
        if row["to_label"] == "you":
            if row["kind"] == "summary" and not self.store.admin.summary:
                return ""
            return str(channel.get("adminAddress") or "").strip() if channel.get("adminOn") else ""
        entry = self.store.reach(row["person_id"] or "").get(channel["id"], {})
        email = (self.store.person_info(row["person_id"] or "") or {}).get("email", "")
        now = address_for(entry, channel, email) if entry.get("on") else ""
        return now if now == row["address"] else ""  # a new address of theirs has to be verified first

    async def retry(self, now: datetime) -> None:
        """Tries failed sends again on a growing wait; after the last try, tells the admin about people's."""
        due = self.store.db.execute(
            "SELECT * FROM deliveries WHERE status = 'failed' AND next_try IS NOT NULL AND next_try <= ? ORDER BY id",
            (now.isoformat(),),
        ).fetchall()
        known = {c["id"]: c for c in channels_raw(self.store)}
        for r in due:
            channel = known.get(r["channel_id"] or "")
            address = self._retry_address(r, channel) if channel else ""
            if channel is None or not channel.get("enabled") or r["subject"] is None or not address:
                self.store.db.execute("UPDATE deliveries SET next_try = NULL WHERE id = ?", (r["id"],))
                continue
            payload = json.loads(r["payload"]) if r["payload"] else None
            error = await self.send(channel, address, Message(r["subject"], r["body"] or ""), payload)
            attempts = r["attempts"] + 1
            if not error:
                self.store.db.execute("UPDATE deliveries SET status = 'sent', error = '', attempts = ?, next_try = NULL, at = ?, address = ? WHERE id = ?",
                                      (attempts, now.isoformat(), address, r["id"]))
                continue
            last = attempts > len(RETRY_AFTER)
            self.store.db.execute(
                "UPDATE deliveries SET error = ?, attempts = ?, next_try = ? WHERE id = ?",
                (error[:300], attempts, None if last else (now + RETRY_AFTER[attempts - 1]).isoformat(), r["id"]),
            )
            # The admin can't be told that the admin can't be reached
            if last and r["to_label"] != "you" and r["person_id"] and self.store.admin.problems:
                info = self.store.person_info(r["person_id"]) or {}
                event_kind = {"allClear": "all_clear", "noPhotos": "no_photos"}.get(r["kind"], r["kind"])
                detail = {"what": WHAT.get(event_kind, "message"), "person": info.get("name", ""), "channel": r["channel_name"], "error": error}
                self.store.add_event(Event("undelivered", now, r["person_id"], to_admin=True, detail=json.dumps(detail)))

    # tests from the panel ----------------------------------------------------------

    async def test_channel(self, channel_id: str, now: datetime) -> Result:
        channel = next((c for c in channels_raw(self.store) if c["id"] == channel_id), None)
        if channel is None:
            return Result("", False, "No such channel")
        address = str(channel.get("adminAddress", "")).strip()
        if not address:
            return Result(channel["name"], False, "Add where admin alerts go first")
        error = await self.deliver(Delivery(None, "test", "Test message", None, "you", channel, address,
                                            test_message(channel["name"]), {"event": "test", "to": "admin"}), now)
        self._remember_test(channel_id, not error, now)
        return Result(channel["name"], not error, error)

    async def test_admin(self, now: datetime) -> list[Result]:
        return [await self.test_channel(c["id"], now) for c in self.admin_targets()]

    async def test_person_channel(self, person_id: str, channel_id: str, now: datetime) -> Result:
        """Sends a test to one of a person's channels. Verifying is a separate step: the admin
        confirms it arrived, because "sent" doesn't mean it reached them."""
        info = self.store.person_info(person_id)
        channel = next((c for c in channels_raw(self.store) if c["id"] == channel_id), None)
        if info is None or channel is None:
            return Result("", False, "No such person or channel")
        reach = self.store.reach(person_id)
        entry = reach.get(channel_id)
        address = address_for(entry or {}, channel, info["email"])
        if not entry or not entry.get("on") or not address:
            return Result(channel["name"], False, "Switch this channel on for them and fill in the address first")
        error = await self.deliver(Delivery(None, "test", "Test message", person_id, address, channel, address,
                                            test_message(channel["name"]), {"event": "test", "to": "user"}), now)
        if not error:
            entry["tested"], entry["testedAt"] = address, now.isoformat()
            self.store.set_reach(person_id, reach)
        return Result(channel["name"], not error, error)

    async def alert_now(self, person_id: str, now: datetime, tz: tzinfo, immich_url: str) -> list[Result]:
        """Sends the person their alert right away, on every channel switched on for them, verified
        or not: the admin asked for it. It counts as their test, and as the alert, so reminders
        follow the rules from now on."""
        info = self.store.person_info(person_id)
        person = self.store.person(person_id)
        if info is None or person is None:
            return []
        reach = self.store.reach(person_id)
        values = self._person_values(person_id, "user", 0, now, tz, immich_url)
        results = []
        for channel in self.channels():
            entry = reach.get(channel["id"])
            address = address_for(entry or {}, channel, info["email"])
            if channel["type"] == "webhook" or not entry or not entry.get("on") or not address:
                continue
            message = self._editable("user", "alert", channel["id"], values)
            error = await self.deliver(Delivery(None, "alert", info["name"], person_id, address, channel, address, message,
                                                {"event": "alert", "to": "user", "person": info["name"]}), now)
            if not error:
                entry["tested"], entry["testedAt"] = address, now.isoformat()
            results.append(Result(channel["name"], not error, error))
        if any(r.ok for r in results):
            self.store.set_reach(person_id, reach)
            if person.steps == 0:
                person.steps, person.last_step = 1, now
                self.store.save_person(person)
        return results

    def verify_person_channel(self, person_id: str, channel_id: str, now: datetime) -> bool:
        """The admin confirms the test arrived. Only the address that was tested gets verified."""
        info = self.store.person_info(person_id)
        channel = next((c for c in channels_raw(self.store) if c["id"] == channel_id), None)
        reach = self.store.reach(person_id)
        entry = reach.get(channel_id)
        if info is None or channel is None or not entry:
            return False
        address = address_for(entry, channel, info["email"])
        if not address or entry.get("tested") != address:
            return False
        entry["verified"], entry["verifiedAt"] = address, now.isoformat()
        self.store.set_reach(person_id, reach)
        return True

    async def test_wording(self, channel_id: str | None, audience: str, kind: str, person_id: str,
                           subject: str, body: str, now: datetime, tz: tzinfo, immich_url: str) -> list[Result]:
        """Sends a message as it would go out, filled in for one person, to the admin only."""
        if self.store.person(person_id) is None:
            raise ValueError("No such user")
        values = self._person_values(person_id, audience, 1, now, tz, immich_url)
        message = Message("[Test] " + fill(subject, values), fill(body, values))
        targets = [c for c in self.admin_targets() if channel_id in (None, "", c["id"])]
        results = []
        for channel in targets:
            error = await self.deliver(Delivery(None, "test", f"Test of the {kind} wording", person_id, "you", channel,
                                                channel["adminAddress"], message, {"event": "test", "to": "admin"}), now)
            results.append(Result(channel["name"], not error, error))
        return results

    def _remember_test(self, channel_id: str, ok: bool, now: datetime) -> None:
        stored = channels_raw(self.store)
        for c in stored:
            if c["id"] == channel_id:
                c["lastTest"] = {"ok": ok, "at": now.isoformat()}
        self.store.set_meta("channels", stored)
