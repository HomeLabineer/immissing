"""Everything immissing remembers, in one SQLite file under /data.

Immich forgets devices after 90 days unused or on sign-out, and never tells an admin
when someone last uploaded, so immissing keeps its own record of both.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .rules import UNITS, AdminRules, DeviceState, Event, PersonState, Rules

SCHEMA_VERSION = 3

# Columns added after a version was released: table -> (column, definition)
ADDED_COLUMNS = {
    "people": [
        ("reach", "TEXT NOT NULL DEFAULT '{}'"),
        ("back_since", "TEXT"),
        ("back_step", "INTEGER NOT NULL DEFAULT 0"),
    ],
    "deliveries": [
        ("person_id", "TEXT"),
        ("channel_type", "TEXT"),
        ("address", "TEXT"),
        ("subject", "TEXT"),
        ("body", "TEXT"),
        ("payload", "TEXT"),
        ("attempts", "INTEGER NOT NULL DEFAULT 1"),
        ("next_try", "TEXT"),
    ],
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS people (
    id             TEXT PRIMARY KEY,
    email          TEXT NOT NULL,
    name           TEXT NOT NULL,
    is_admin       INTEGER NOT NULL DEFAULT 0,
    in_immich      INTEGER NOT NULL DEFAULT 1,
    watch          INTEGER NOT NULL DEFAULT 0,
    snoozed_until  TEXT,
    rules          TEXT,
    baseline       INTEGER,
    last_upload    TEXT,
    quiet_since    TEXT NOT NULL,
    watching_since TEXT NOT NULL,
    steps          INTEGER NOT NULL DEFAULT 0,
    last_step      TEXT,
    admin_told     INTEGER NOT NULL DEFAULT 0,
    addresses      TEXT NOT NULL DEFAULT '{}',
    skips          TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS devices (
    id          TEXT PRIMARY KEY,
    user_id     TEXT NOT NULL,
    kind        TEXT NOT NULL,
    model       TEXT NOT NULL,
    system      TEXT NOT NULL,
    app_version TEXT,
    signed_in   TEXT NOT NULL,
    last_seen   TEXT NOT NULL,
    gone        INTEGER NOT NULL DEFAULT 0,
    nickname    TEXT NOT NULL DEFAULT '',
    quiet_since TEXT NOT NULL,
    quiet_told  INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS devices_user ON devices (user_id);
CREATE TABLE IF NOT EXISTS deliveries (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id     INTEGER,
    at           TEXT NOT NULL,
    kind         TEXT NOT NULL,
    about        TEXT NOT NULL,
    to_label     TEXT NOT NULL,
    channel_id   TEXT,
    channel_name TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL,
    error        TEXT NOT NULL DEFAULT '',
    person_id    TEXT,
    channel_type TEXT,
    address      TEXT,
    subject      TEXT,
    body         TEXT,
    payload      TEXT,
    attempts     INTEGER NOT NULL DEFAULT 1,
    next_try     TEXT
);
CREATE INDEX IF NOT EXISTS deliveries_event ON deliveries (event_id);
CREATE TABLE IF NOT EXISTS events (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    at        TEXT NOT NULL,
    kind      TEXT NOT NULL,
    person_id TEXT,
    device_id TEXT,
    to_user   INTEGER NOT NULL,
    to_admin  INTEGER NOT NULL,
    repeat    INTEGER NOT NULL DEFAULT 0,
    detail    TEXT NOT NULL DEFAULT '',
    status    TEXT NOT NULL DEFAULT 'pending'
);
"""


def _dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _panel_duration(value: timedelta) -> dict[str, Any]:
    for unit in ("weeks", "days", "hours"):
        amount = value / UNITS[unit]
        if amount >= 1 and amount == int(amount):
            return {"amount": int(amount), "unit": unit}
    return {"amount": value / UNITS["hours"], "unit": "hours"}


def rules_to_panel(rules: Rules) -> dict[str, Any]:
    return {
        "alertAfter": _panel_duration(rules.alert_after),
        "repeatEvery": _panel_duration(rules.repeat_every),
        "maxRepeats": rules.max_repeats,
        "backAfter": _panel_duration(rules.back_after),
        "quietHours": rules.quiet_hours,
        "quietFrom": rules.quiet_from.strftime("%H:%M"),
        "quietTo": rules.quiet_to.strftime("%H:%M"),
        "allClear": rules.all_clear,
        "tellUser": rules.tell_user,
    }


def admin_to_panel(admin: AdminRules) -> dict[str, Any]:
    return {
        "when": admin.when,
        "ignoredAfter": admin.ignored_after,
        "allClear": admin.all_clear,
        "quietPhones": admin.quiet_phones,
        "problems": admin.problems,
        "summary": admin.summary,
        "summaryDay": admin.summary_day,
        "summaryTime": admin.summary_time.strftime("%H:%M"),
    }


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        # One connection, used only from the event loop (no awaits inside a transaction)
        self.db = sqlite3.connect(self.path, isolation_level=None, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(SCHEMA)
        for table, columns in ADDED_COLUMNS.items():
            have = {r["name"] for r in self.db.execute(f"PRAGMA table_info({table})")}
            for name, definition in columns:
                if name not in have:
                    self.db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
        self.set_meta("schema_version", SCHEMA_VERSION)
        self._move_addresses_to_reach()

    def close(self) -> None:
        self.db.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")

    # meta ---------------------------------------------------------------

    def get_meta(self, key: str, default: Any = None) -> Any:
        row = self.db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return json.loads(row["value"]) if row else default

    def set_meta(self, key: str, value: Any) -> None:
        if value is None:
            self.db.execute("DELETE FROM meta WHERE key = ?", (key,))
        else:
            self.db.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, json.dumps(value)),
            )

    def get_time(self, key: str) -> datetime | None:
        return _dt(self.get_meta(key))

    def set_time(self, key: str, value: datetime | None) -> None:
        self.set_meta(key, _iso(value))

    @property
    def defaults(self) -> Rules:
        raw = self.get_meta("rules")
        return Rules.from_panel(raw) if raw else Rules()

    @defaults.setter
    def defaults(self, rules: Rules) -> None:
        self.set_meta("rules", rules_to_panel(rules))

    @property
    def admin(self) -> AdminRules:
        raw = self.get_meta("admin")
        return AdminRules.from_panel(raw) if raw else AdminRules()

    @admin.setter
    def admin(self, admin: AdminRules) -> None:
        self.set_meta("admin", admin_to_panel(admin))

    # people -------------------------------------------------------------

    def _person(self, row: sqlite3.Row) -> PersonState:
        return PersonState(
            id=row["id"],
            watching_since=_dt(row["watching_since"]),  # type: ignore[arg-type]
            watch=bool(row["watch"]),
            snoozed_until=_dt(row["snoozed_until"]),
            rules=Rules.from_panel(json.loads(row["rules"])) if row["rules"] else None,
            baseline=row["baseline"],
            last_upload=_dt(row["last_upload"]),
            quiet_since=_dt(row["quiet_since"]),
            steps=row["steps"],
            last_step=_dt(row["last_step"]),
            admin_told=bool(row["admin_told"]),
            back_since=_dt(row["back_since"]),
            back_step=row["back_step"],
        )

    def people(self, in_immich_only: bool = True) -> list[PersonState]:
        sql = "SELECT * FROM people" + (" WHERE in_immich = 1" if in_immich_only else "")
        return [self._person(r) for r in self.db.execute(sql + " ORDER BY name")]

    def person(self, person_id: str) -> PersonState | None:
        row = self.db.execute("SELECT * FROM people WHERE id = ?", (person_id,)).fetchone()
        return self._person(row) if row else None

    def person_info(self, person_id: str) -> dict[str, Any] | None:
        row = self.db.execute(
            "SELECT email, name, is_admin, in_immich, addresses, skips FROM people WHERE id = ?", (person_id,)
        ).fetchone()
        if row is None:
            return None
        info = dict(row)
        info["addresses"] = json.loads(info["addresses"])
        info["skips"] = json.loads(info["skips"])
        return info

    def _move_addresses_to_reach(self) -> None:
        """Before 2026-12-21 a person had addresses and skips. A channel the admin had switched on
        for someone becomes an entry in reach: on, but not verified, so it sends nothing yet."""
        if self.get_meta("reach_migrated"):
            return
        for row in self.db.execute("SELECT id, addresses, skips, reach FROM people").fetchall():
            reach = json.loads(row["reach"] or "{}")
            if reach:
                continue
            addresses, skips = json.loads(row["addresses"] or "{}"), json.loads(row["skips"] or "{}")
            for channel_id, address in addresses.items():
                if not skips.get(channel_id):
                    reach[channel_id] = {"on": True, "address": address}
            if reach:
                self.db.execute("UPDATE people SET reach = ? WHERE id = ?", (json.dumps(reach), row["id"]))
        self.set_meta("reach_migrated", True)

    def reach(self, person_id: str) -> dict[str, dict[str, Any]]:
        """Channels switched on for this person: {channel id: {on, address, tested, verified, ...}}."""
        row = self.db.execute("SELECT reach FROM people WHERE id = ?", (person_id,)).fetchone()
        return json.loads(row["reach"]) if row and row["reach"] else {}

    def set_reach(self, person_id: str, reach: dict[str, dict[str, Any]]) -> None:
        self.db.execute("UPDATE people SET reach = ? WHERE id = ?", (json.dumps(reach), person_id))

    def set_contact(self, person_id: str, addresses: dict[str, str], skips: dict[str, bool]) -> None:
        self.db.execute(
            "UPDATE people SET addresses = ?, skips = ? WHERE id = ?",
            (json.dumps(addresses), json.dumps(skips), person_id),
        )

    def save_person(self, p: PersonState, email: str | None = None, name: str | None = None,
                    is_admin: bool | None = None, in_immich: bool | None = None) -> None:
        exists = self.db.execute("SELECT 1 FROM people WHERE id = ?", (p.id,)).fetchone()
        values = {
            "watch": int(p.watch),
            "snoozed_until": _iso(p.snoozed_until),
            "rules": json.dumps(rules_to_panel(p.rules)) if p.rules else None,
            "baseline": p.baseline,
            "last_upload": _iso(p.last_upload),
            "quiet_since": _iso(p.quiet_since),
            "watching_since": _iso(p.watching_since),
            "steps": p.steps,
            "last_step": _iso(p.last_step),
            "admin_told": int(p.admin_told),
            "back_since": _iso(p.back_since),
            "back_step": p.back_step,
        }
        for key, value in (("email", email), ("name", name), ("is_admin", is_admin), ("in_immich", in_immich)):
            if value is not None:
                values[key] = int(value) if isinstance(value, bool) else value
        if exists:
            sets = ", ".join(f"{k} = :{k}" for k in values)
            self.db.execute(f"UPDATE people SET {sets} WHERE id = :id", {**values, "id": p.id})
        else:
            values.setdefault("email", email or "")
            values.setdefault("name", name or email or "")
            values = {"id": p.id, **values}
            cols = ", ".join(values)
            marks = ", ".join(f":{k}" for k in values)
            self.db.execute(f"INSERT INTO people ({cols}) VALUES ({marks})", values)

    # devices ------------------------------------------------------------

    def _device(self, row: sqlite3.Row) -> DeviceState:
        return DeviceState(
            id=row["id"],
            user_id=row["user_id"],
            kind=row["kind"],
            model=row["model"],
            system=row["system"],
            app_version=row["app_version"],
            signed_in=_dt(row["signed_in"]),  # type: ignore[arg-type]
            last_seen=_dt(row["last_seen"]),  # type: ignore[arg-type]
            gone=bool(row["gone"]),
            nickname=row["nickname"],
            quiet_since=_dt(row["quiet_since"]),
            quiet_told=bool(row["quiet_told"]),
        )

    def devices(self, user_id: str | None = None) -> list[DeviceState]:
        if user_id is None:
            rows = self.db.execute("SELECT * FROM devices ORDER BY last_seen")
        else:
            rows = self.db.execute("SELECT * FROM devices WHERE user_id = ? ORDER BY last_seen", (user_id,))
        return [self._device(r) for r in rows]

    def save_device(self, d: DeviceState) -> None:
        values = {
            "id": d.id,
            "user_id": d.user_id,
            "kind": d.kind,
            "model": d.model,
            "system": d.system,
            "app_version": d.app_version,
            "signed_in": _iso(d.signed_in),
            "last_seen": _iso(d.last_seen),
            "gone": int(d.gone),
            "nickname": d.nickname,
            "quiet_since": _iso(d.quiet_since),
            "quiet_told": int(d.quiet_told),
        }
        cols = ", ".join(values)
        marks = ", ".join(f":{k}" for k in values)
        updates = ", ".join(f"{k} = excluded.{k}" for k in values if k != "id")
        self.db.execute(
            f"INSERT INTO devices ({cols}) VALUES ({marks}) ON CONFLICT(id) DO UPDATE SET {updates}", values
        )

    def forget_device(self, device_id: str) -> bool:
        """Only signed-out devices can be forgotten; Immich would bring back the rest."""
        cur = self.db.execute("DELETE FROM devices WHERE id = ? AND gone = 1", (device_id,))
        return cur.rowcount > 0

    # events -------------------------------------------------------------

    def add_event(self, e: Event) -> int:
        cur = self.db.execute(
            "INSERT INTO events (at, kind, person_id, device_id, to_user, to_admin, repeat, detail) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (_iso(e.at), e.kind, e.person_id, e.device_id, int(e.to_user), int(e.to_admin), e.repeat, e.detail),
        )
        return int(cur.lastrowid or 0)

    def events(self, status: str | None = None) -> list[Event]:
        sql, args = "SELECT * FROM events", tuple[str, ...]()
        if status:
            sql, args = sql + " WHERE status = ?", (status,)
        return [
            Event(
                kind=r["kind"],
                at=_dt(r["at"]),  # type: ignore[arg-type]
                person_id=r["person_id"],
                device_id=r["device_id"],
                to_user=bool(r["to_user"]),
                to_admin=bool(r["to_admin"]),
                repeat=r["repeat"],
                detail=r["detail"],
            )
            for r in self.db.execute(sql + " ORDER BY id", args)
        ]

