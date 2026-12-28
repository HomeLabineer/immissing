"""Turns what the store holds into what the admin panel shows, and back.

Saved secrets (channel passwords and tokens, secret addresses, the Immich key) never go
back to the browser. They come out as empty strings with their names listed in `saved`;
an empty string sent back means "keep what is saved".
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .rules import DeviceState, Event, PersonState, Rules
from .store import Store, rules_to_panel

# Which channel values are secret: config keys, plus "admin" / "user" for the addresses
SECRETS: dict[str, set[str]] = {
    "email": {"password"},
    "ntfy": {"token"},
    "gotify": {"admin", "user"},
    "pushover": {"token", "admin", "user"},
    "telegram": {"token"},
    "discord": {"admin", "user"},
    "slack": {"admin", "user"},
    "matrix": {"token"},
    "webhook": {"secret"},
    "other": {"admin", "user"},
}
CHANNEL_TYPES = set(SECRETS)

HISTORY_KIND = {
    "alert": "alert",
    "reminder": "reminder",
    "ignored": "ignored",
    "all_clear": "allClear",
    "quiet_phone": "quietPhone",
    "problem": "problem",
    "recovered": "recovered",
    "undelivered": "undelivered",
    "update": "update",
    "summary": "summary",
    "connected": "connected",
    "no_photos": "noPhotos",
    "noPhotos": "noPhotos",
    "allClear": "allClear",
    "quietPhone": "quietPhone",
    "test": "test",
}

PROBLEM_TEXT = {
    "unreachable": "Immich can't be reached",
    "key_rejected": "Immich refused the API key",
    "missing_permission": "The API key is missing a permission",
    "unsupported_version": "This Immich version isn't supported yet",
    "bad_response": "Immich sent something unexpected",
    "redirected": "The Immich address redirects to another server",
}


def iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def parse_iso(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise ValueError("expected a date")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("dates need a time zone")
    return parsed


# channels ---------------------------------------------------------------


def channels_raw(store: Store) -> list[dict[str, Any]]:
    value = store.get_meta("channels", [])
    return value if isinstance(value, list) else []


def channel_out(channel: dict[str, Any]) -> dict[str, Any]:
    secret = SECRETS.get(channel.get("type", ""), set())
    config = dict(channel.get("config", {}))
    saved = []
    for key in list(config):
        if key in secret and config[key]:
            config[key] = ""
            saved.append(key)
    admin_address = channel.get("adminAddress", "")
    if "admin" in secret and admin_address:
        admin_address = ""
        saved.append("admin")
    return {**channel, "config": config, "adminAddress": admin_address, "saved": saved}


def merge_channels(old: list[dict[str, Any]], incoming: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id = {c["id"]: c for c in old}
    merged = []
    for raw in incoming:
        kind = raw.get("type")
        if kind not in CHANNEL_TYPES or not isinstance(raw.get("id"), str):
            raise ValueError("unknown channel")
        before = by_id.get(raw["id"], {})
        secret = SECRETS[kind]
        config = {str(k): str(v) for k, v in dict(raw.get("config") or {}).items()}
        for key in secret:
            if key in config and not config[key] and before.get("type") == kind:
                config[key] = before.get("config", {}).get(key, "")
        admin_address = str(raw.get("adminAddress") or "")
        if "admin" in secret and not admin_address and before.get("type") == kind:
            admin_address = before.get("adminAddress", "")
        merged.append({
            "id": raw["id"],
            "type": kind,
            "name": str(raw.get("name") or kind)[:80],
            "enabled": bool(raw.get("enabled")),
            "config": config,
            "adminAddress": admin_address,
            "adminOn": bool(raw.get("adminOn")),
            "lastTest": before.get("lastTest"),
        })
    return merged


def user_secret(store: Store) -> dict[str, bool]:
    """Channel id -> whether a person's address on it is secret."""
    return {c["id"]: "user" in SECRETS.get(c.get("type", ""), set()) for c in channels_raw(store)}


# reaching a person -----------------------------------------------------------
#
# Watching someone only tracks them; their alerts go to the admin. A person is
# messaged on a channel only when the admin has switched it on for them and
# verified it: sent a test, and confirmed it arrived.


def address_for(entry: dict[str, Any], channel: dict[str, Any], email: str) -> str:
    """The address in use: what the admin typed, or the Immich email for email channels."""
    address = str(entry.get("address") or "").strip()
    return address or (email if channel.get("type") == "email" else "")


def is_verified(entry: dict[str, Any], channel: dict[str, Any], email: str) -> bool:
    current = address_for(entry, channel, email)
    return bool(entry.get("on")) and bool(current) and entry.get("verified") == current


def reach_out(store: Store, person_id: str, email: str) -> dict[str, Any]:
    known = {c["id"]: c for c in channels_raw(store)}
    out = {}
    for channel_id, entry in store.reach(person_id).items():
        channel = known.get(channel_id)
        if channel is None:
            continue
        current = address_for(entry, channel, email)
        secret = "user" in SECRETS.get(channel["type"], set())
        typed = str(entry.get("address") or "")
        out[channel_id] = {
            "on": bool(entry.get("on")),
            "address": "" if secret else typed,
            "saved": secret and bool(typed),
            "tested": bool(current) and entry.get("tested") == current,
            "testedAt": entry.get("testedAt") if entry.get("tested") == current else None,
            "verified": is_verified(entry, channel, email),
            "verifiedAt": entry.get("verifiedAt") if is_verified(entry, channel, email) else None,
        }
    return out


def update_reach(store: Store, person_id: str, email: str, incoming: dict[str, Any]) -> None:
    """Saves which channels are on and their addresses. A new address must be tested and verified again."""
    known = {c["id"]: c for c in channels_raw(store)}
    reach = store.reach(person_id)
    for channel_id, raw in dict(incoming).items():
        channel = known.get(str(channel_id))
        if channel is None or channel["type"] == "webhook" or not isinstance(raw, dict):
            continue
        entry = dict(reach.get(channel_id, {}))
        before = address_for(entry, channel, email)
        address = str(raw.get("address") or "").strip()
        if not address and "user" in SECRETS.get(channel["type"], set()):
            address = str(entry.get("address") or "")  # a saved secret is never sent back
        entry["on"] = bool(raw.get("on"))
        entry["address"] = address
        if address_for(entry, channel, email) != before:
            for key in ("tested", "testedAt", "verified", "verifiedAt"):
                entry.pop(key, None)
        reach[channel_id] = entry
    store.set_reach(person_id, reach)


def reachable(store: Store, person_id: str, email: str) -> list[str]:
    """Names of switched-on channels verified for this person."""
    known = {c["id"]: c for c in channels_raw(store) if c.get("enabled")}
    return [known[cid]["name"] for cid, entry in store.reach(person_id).items()
            if cid in known and is_verified(entry, known[cid], email)]


# people and devices -----------------------------------------------------


def person_out(store: Store, p: PersonState) -> dict[str, Any]:
    info = store.person_info(p.id) or {}
    email = info.get("email", "")
    return {
        "id": p.id,
        "name": info.get("name", ""),
        "email": email,
        "watch": p.watch,
        "items": p.baseline or 0,
        "lastUpload": iso(p.last_upload),
        "watchedSince": iso(p.watching_since),
        "snoozedUntil": iso(p.snoozed_until),
        "alerted": p.steps > 0,
        "remindersSent": max(0, p.steps - 1),
        "rules": rules_to_panel(p.rules) if p.rules else None,
        "reach": reach_out(store, p.id, email),
        # When the clock runs from: the last upload, their last device contact, or the day watching began
        "quietSince": iso(p.quiet_since),
        "backSince": iso(p.back_since) if p.back_step < 2 else None,
    }


def update_person(store: Store, person_id: str, body: dict[str, Any]) -> bool:
    person = store.person(person_id)
    info = store.person_info(person_id)
    if person is None or info is None:
        return False
    if "watch" in body:
        person.watch = bool(body["watch"])
    if "snoozedUntil" in body:
        person.snoozed_until = parse_iso(body["snoozedUntil"])
    if "rules" in body:
        person.rules = Rules.from_panel(body["rules"]) if body["rules"] else None
    store.save_person(person)
    if isinstance(body.get("reach"), dict):
        update_reach(store, person_id, info["email"], body["reach"])
    return True


def device_out(d: DeviceState) -> dict[str, Any]:
    return {
        "id": d.id,
        "userId": d.user_id,
        "kind": d.kind,
        "model": d.model,
        "system": d.system,
        "appVersion": d.app_version,
        "signedIn": iso(d.signed_in),
        "lastSeen": iso(d.last_seen),
        "gone": d.gone,
        "nickname": d.nickname,
    }


# history ----------------------------------------------------------------


def history_out(store: Store, limit: int = 500) -> list[dict[str, Any]]:
    """Every delivery, newest first, plus decisions still waiting to be sent."""
    out: list[dict[str, Any]] = []
    for r in store.db.execute("SELECT * FROM deliveries ORDER BY id DESC LIMIT ?", (limit,)):
        kind = r["kind"]
        about = r["about"]
        out.append({
            "id": f"d{r['id']}",
            "at": r["at"],
            "kind": HISTORY_KIND.get(kind, kind),
            "about": about,
            "to": r["to_label"],
            "channel": r["channel_name"],
            "ok": r["status"] == "sent",
            "status": r["status"],
            "error": r["error"] or None,
            "eventId": r["event_id"],
            "personId": r["person_id"],
            "retrying": bool(r["next_try"]) and r["status"] == "failed",
            # The text exactly as sent; none when it was skipped, or sent by a version that didn't keep it
            "message": {"subject": r["subject"], "body": r["body"] or ""} if r["subject"] is not None else None,
        })
    names = {r["id"]: r["name"] for r in store.db.execute("SELECT id, name FROM people")}
    for r in store.db.execute("SELECT * FROM events WHERE status = 'pending' ORDER BY id DESC"):
        to = " and ".join(x for x, on in (("them", r["to_user"]), ("you", r["to_admin"])) if on)
        out.append({
            "id": f"e{r['id']}",
            "at": r["at"],
            "kind": HISTORY_KIND.get(r["kind"], r["kind"]),
            "about": PROBLEM_TEXT.get(r["detail"], names.get(r["person_id"] or "", "immissing")),
            "to": to,
            "channel": "",
            "ok": True,
            "status": "queued",
            "error": None,
            "eventId": r["id"],
            "personId": r["person_id"],
            "retrying": False,
            "message": None,
        })
    out.sort(key=lambda h: h["at"], reverse=True)
    return out[:limit]
