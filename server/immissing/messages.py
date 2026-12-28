"""What messages say. The admin can change the wording of alerts, reminders and all clears
per channel in the panel; immissing's own notes to the admin have fixed wording.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, tzinfo
from typing import Any

Wording = dict[str, dict[str, dict[str, str]]]  # audience -> kind -> {subject, body}

PLACEHOLDERS = (
    "name", "email", "last_upload", "days", "app_last_seen", "immich_url", "repeat_number", "help_url", "phone_note",
    "admin_name", "admin_email", "admin_contact",
)

# Where {help_url} points until the admin chooses another page
DEFAULT_HELP_URL = "https://docs.immich.app/features/mobile-backup"

DEFAULTS: Wording = {
    "user": {
        "alert": {
            "subject": "immissing your photos, {name}",
            "body": "Hi {name}, no new photos from your phone have reached Immich since {last_upload}. {phone_note}"
            "If you've taken any since then, open the Immich app and check that backup is on. "
            "Tips for your phone: {help_url} Need a hand? Ask {admin_contact}.",
        },
        "reminder": {
            "subject": "Still immissing your photos, {name}",
            "body": "Hi {name}, it's been {days} days since your last photo reached Immich. {phone_note}"
            "Open the Immich app and check that backup is on. "
            "Tips for your phone: {help_url} Need a hand? Ask {admin_contact}.",
        },
        "connected": {
            "subject": "Your phone is connected, {name}",
            "body": "Hi {name}, your phone is connected to Immich again, and we're waiting for its first new photo. Tap the cloud icon at the top of the Immich app and make sure Enable Backup is on. Backup may also need Wi-Fi or a charger, so it can take a day or two. To help it along, leave the Immich app open on Wi-Fi with the phone plugged in. Need a hand? Ask {admin_contact}.",
        },
        "noPhotos": {
            "subject": "Your phone is connected, {name}, but no photos yet",
            "body": "Hi {name}, your phone is connected to Immich, but no new photos have arrived yet. If you've taken any, the usual cause is the main backup switch. Open the Immich app, tap the cloud icon at the top and make sure Enable Backup is on. The other backup settings do nothing until it is. If it's already on, backup may be waiting for Wi-Fi or a charger, so try leaving the app open on Wi-Fi with the phone plugged in. If you haven't taken any, there's nothing to do. Tips for your phone: {help_url} Need a hand? Ask {admin_contact}.",
        },
        "allClear": {
            "subject": "Your photos are back, {name}",
            "body": "Hi {name}, you're connected to Immich and at least one new photo has been backed up. Nothing else to do.",
        },
    },
    "admin": {
        "alert": {
            "subject": "{name}: no uploads for {days} days",
            "body": "{name} has had no new uploads since {last_upload}. {phone_note}Their Immich app last made contact: {app_last_seen}.",
        },
        "reminder": {
            "subject": "{name}: still no uploads, reminder {repeat_number}",
            "body": "{name} has now gone {days} days without an upload. {phone_note}Their Immich app last made contact: {app_last_seen}.",
        },
        "connected": {
            "subject": "{name}: phone connected, waiting for the first upload",
            "body": "{name}'s phone is in contact with Immich again. No new uploads since {last_upload}.",
        },
        "noPhotos": {
            "subject": "{name}: phone connected, but no photos",
            "body": "{name}'s phone is in contact with Immich (last on {app_last_seen}), but there are no new uploads since {last_upload}. Check Enable Backup in their app first: it's easy to miss, and the other backup settings do nothing without it. Otherwise they took no photos, or backup lost its permission or is waiting for Wi-Fi or a charger.",
        },
        "allClear": {
            "subject": "{name}: uploads are back",
            "body": "{name} is connected to Immich and at least one new photo has been backed up.",
        },
    },
}

# Event kinds -> which editable message they use
EDITABLE = {"alert": "alert", "reminder": "reminder", "ignored": "reminder", "connected": "connected", "no_photos": "noPhotos", "all_clear": "allClear"}

_PLACEHOLDER = re.compile(r"\{([^{}]*)\}")


def fill(text: str, values: dict[str, str]) -> str:
    return _PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), text)


def day(when: datetime, tz: tzinfo) -> str:
    """Sat, Dec 20"""
    local = when.astimezone(tz)
    return f"{local:%a, %b} {local.day}"


@dataclass(frozen=True)
class Message:
    subject: str
    body: str


def wording(saved: Any, channel_saved: Any, audience: str, kind: str) -> Message:
    """A channel's own wording, else the wording for all channels, else the default."""
    for source in (channel_saved, saved, DEFAULTS):
        try:
            entry = source[audience][kind]
            if entry.get("body", "").strip():
                return Message(str(entry.get("subject", "")), str(entry["body"]))
        except (KeyError, TypeError, AttributeError):
            continue
    raise KeyError(f"{audience}/{kind}")


def person_values(
    *,
    name: str,
    audience: str,
    last_upload: datetime | None,
    watching_since: datetime,
    app_last_seen: datetime | None,
    immich_url: str,
    repeat: int,
    now: datetime,
    tz: tzinfo,
    last_contact: datetime | None = None,
    contact_by_phone: bool = True,
    phone_signed_in: bool = True,
    email: str = "",
    admin_name: str = "",
    admin_email: str = "",
) -> dict[str, str]:
    user = audience == "user"
    if last_upload:
        since, since_text = last_upload, day(last_upload, tz)
    elif last_contact and last_contact < watching_since:
        # Nothing can upload without connecting, so their last contact is the latest an upload can be
        since = last_contact
        if contact_by_phone:
            how = "your phone last reached Immich" if user else "their phone last reached Immich"
        else:
            how = "you last used Immich" if user else "they last used Immich"
        since_text = f"{day(last_contact, tz)}, when {how}"
    else:
        since, since_text = watching_since, f"we started watching on {day(watching_since, tz)}"
    contact = admin_contact(admin_name, admin_email)
    if phone_signed_in:
        phone_note = ""
    elif user:
        address = f"enter the server address {immich_url}, and " if immich_url else ""
        phone_note = (
            "No phone of yours is signed in to Immich, so nothing can back up. To set it up, install the Immich app, "
            f"{address}sign in with {email or 'your email address'}, then turn on backup. "
            f"Forgot your password? Ask {contact} to reset it. "
        )
    else:
        phone_note = "No phone of theirs is signed in to Immich. "
    return {
        "name": (name.split()[0] if name.split() else name) if user else name,
        "email": email,
        "admin_name": admin_name or "your Immich admin",
        "admin_email": admin_email,
        "admin_contact": contact,
        "last_upload": since_text,
        "phone_note": phone_note,
        "days": str(max(0, (now - since).days)),
        "app_last_seen": day(app_last_seen, tz) if app_last_seen else "never",
        "immich_url": immich_url,
        "repeat_number": str(max(1, repeat)),
    }


def admin_contact(name: str, email: str) -> str:
    """'Sam Example (sam@example.com)', or a fallback when Immissing knows neither."""
    if name and email:
        return f"{name} ({email})"
    return name or email or "your Immich admin"


# immissing's own notes to the admin -------------------------------------------


def test_message(channel_name: str) -> Message:
    return Message(
        "immissing test",
        f"This is a test from immissing. If you can read it, {channel_name} works.",
    )


def quiet_phone_message(person: str, device: str, last_seen: datetime, tz: tzinfo) -> Message:
    return Message(
        f"{person}: {device} has gone quiet",
        f"{person}'s {device} hasn't connected to Immich since {day(last_seen, tz)}. "
        "Their photos may still be arriving from another device.",
    )


def problem_message(problem: str) -> Message:
    return Message(
        f"immissing: {problem}",
        f"{problem}. immissing keeps trying, and every upload clock is paused until it works again, "
        "so nobody gets an alert because of it.",
    )


def recovered_message(gap: str) -> Message:
    return Message(
        "immissing: Immich is back",
        f"immissing can reach Immich again after {gap}. The upload clocks are running again.",
    )


def undelivered_message(what: str, person: str, channel: str, error: str) -> Message:
    return Message(
        f"immissing couldn't reach {person}",
        f"The {what} for {person} by {channel} didn't go out: {error}",
    )


def summary_message(fine: int, watched: int, lines: list[str], problem: str | None) -> Message:
    """The weekly summary. The panel shows the same text as a preview (weeklySummary in store.svelte.ts)."""
    body = lines or ["Everyone you watch is backing up. Nothing to do." if watched else "Nobody is being watched. Switch people on under Users."]
    if problem:
        body = [f"{problem}, so this may be out of date.", *body]
    return Message(f"immissing this week: {fine} of {watched} backing up", "\n".join(body))


def update_message(latest: str, running: str, page: str) -> Message:
    return Message(
        f"immissing {latest} is available",
        f"You have {running}. To update, pull the new image and restart the container. "
        f"You can turn off these messages in Settings > Updates. What's new: {page}",
    )
