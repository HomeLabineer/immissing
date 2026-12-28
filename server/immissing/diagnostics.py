"""A report to paste into a public GitHub issue: enough to see what went wrong, nothing private.

It is built from counts, versions and ages. People become "Person 1". The only free text is error
messages and log lines, and every name, address and secret immissing knows is taken out of those,
along with anything that looks like an email, web or network address.
"""

from __future__ import annotations

import logging
import os
import platform
import re
import sqlite3
import traceback
from collections import deque
from datetime import datetime, timedelta, tzinfo
from importlib.metadata import PackageNotFoundError, version
from typing import Any

from . import __version__
from .panel import PROBLEM_TEXT, channels_raw, is_verified
from .rules import Rules
from .store import Store, admin_to_panel, rules_to_panel

LIBRARIES = ("fastapi", "httpx", "apprise", "uvicorn")
KEEP_LINES = 30
SINCE = timedelta(days=30)
# Settings with a fixed list of choices or a plain number: useful, and never private
PLAIN_CONFIG = ("security", "port")
# Ordinary words people use as names for channels, phones and logins; hiding them only blurs the report
ORDINARY = {"admin", "alert", "alerts", "android", "browser", "email", "home", "immich", "immissing", "iphone", "phone",
            "the", "work", "discord", "gotify", "matrix", "ntfy", "pushover", "slack", "telegram", "webhook"}


class RecentLog(logging.Handler):
    """Keeps the last warnings and errors in memory for the report."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.lines: deque[tuple[datetime, str]] = deque(maxlen=KEEP_LINES)

    def emit(self, record: logging.LogRecord) -> None:
        if getattr(record, "private", False) or not record.getMessage().strip():
            return
        text = f"{record.levelname} {record.getMessage()}"
        if record.exc_info and record.exc_info[0]:
            kind, error, trace = record.exc_info
            frames = traceback.extract_tb(trace)[-4:]
            where = " < ".join(f"{os.path.basename(f.filename)}:{f.lineno} {f.name}" for f in reversed(frames))
            text += f" | {kind.__name__}: {error} | {where}"
        self.lines.append((datetime.fromtimestamp(record.created).astimezone(), text))


# taking private things out ------------------------------------------------------

_PATTERNS = (
    (re.compile(r"[a-z][a-z0-9+.-]*://[^\s'\"<>|]+", re.I), "[address]"),
    (re.compile(r"[^\s@<>'\":,;()]+@[^\s@<>'\":,;()]+"), "[email]"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "[ip]"),
    (re.compile(r"(?<![\w:])(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{0,4}(?![\w:])", re.I), "[ip]"),
    (re.compile(r"\b(?:[a-z0-9-]+\.)+(?!py\b)[a-z]{2,}\b", re.I), "[host]"),
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f-]{22,}\b", re.I), "[id]"),
    # Anything long with digits in it could be a token
    (re.compile(r"\b(?=[\w-]*\d)[\w-]{20,}\b"), "[secret]"),
)


def private_words(store: Store, immich_url: str) -> list[str]:
    """Everything immissing knows that belongs to someone, longest first."""
    words: set[str] = {immich_url, str(store.get_meta("immich_key") or "")}
    for row in store.db.execute("SELECT id, name, email FROM people").fetchall():
        words |= {row["id"], row["name"], row["email"], *row["name"].split()}
        words |= {str(entry.get("address") or "") for entry in store.reach(row["id"]).values()}
    for device in store.devices():
        words |= {device.id, device.nickname, *device.nickname.split()}
    for channel in channels_raw(store):
        words |= {str(channel.get("name", "")), str(channel.get("adminAddress", "")), str(channel.get("id", ""))}
        words |= {str(v) for k, v in channel.get("config", {}).items() if k not in PLAIN_CONFIG}
    words |= {str(v) for v in (store.get_meta("help_contact") or {}).values()}
    words.add(str((store.get_meta("account") or {}).get("username", "")))
    return sorted((w.strip() for w in words if len(w.strip()) >= 2 and w.strip().lower() not in ORDINARY), key=len, reverse=True)


def scrub(text: str, words: list[str]) -> str:
    text = " ".join(text.split())
    for word in words:
        # Whole words only, so a person called Al doesn't break "alert"
        text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", "[private]", text, flags=re.I)
    for pattern, stand_in in _PATTERNS:
        text = pattern.sub(stand_in, text)
    return text[:400]


# the report ---------------------------------------------------------------------


def age(then: datetime | None, now: datetime) -> str:
    if then is None:
        return "never"
    minutes = int((now - then).total_seconds() // 60)
    if minutes < 0:
        return f"in {-minutes // 60} h"
    if minutes < 120:
        return f"{minutes} min ago"
    return f"{minutes // 60} h ago" if minutes < 72 * 60 else f"{minutes // 1440} days ago"


def _rules(rules: Rules) -> str:
    r = rules_to_panel(rules)

    def span(d: dict[str, Any]) -> str:
        return f"{d['amount']:g} {d['unit']}"

    quiet = f"{r['quietFrom']}-{r['quietTo']}" if r["quietHours"] else "off"
    return (f"alert after {span(r['alertAfter'])}, repeat every {span(r['repeatEvery'])}, stop after {r['maxRepeats']}, "
            f"follow up after reconnecting {span(r['backAfter'])}, quiet hours {quiet}, all clear {'on' if r['allClear'] else 'off'}")


def _version(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError:
        return "missing"


def report(store: Store, now: datetime, tz: tzinfo, immich_url: str, connected: bool, check_minutes: int,
           recent: RecentLog | None = None) -> str:
    words = private_words(store, immich_url)
    out: list[str] = []

    def section(title: str, lines: list[str]) -> None:
        out.extend(["", title, *(f"  {line}" for line in lines or ["none"])])

    offset = now.astimezone(tz).strftime("%z")
    out += [
        f"immissing {__version__}, Immich {store.get_meta('immich_version') or 'not read yet'}",
        f"Python {platform.python_version()}, {platform.system()} {platform.machine()}, SQLite {sqlite3.sqlite_version}, "
        + ", ".join(f"{name} {_version(name)}" for name in LIBRARIES),
        f"Local time UTC{offset[:3]}:{offset[3:]}, database version {store.get_meta('schema_version')}",
        f"Daily update check {'on' if store.get_meta('update_check') is True else 'off'}, newest version seen {store.get_meta('update_latest') or 'none'}",
    ]

    problem = store.get_meta("outage_problem")
    section("IMMICH", [
        f"set up: {'yes' if connected else 'no'}, address uses {immich_url.partition('://')[0] if '://' in immich_url else 'no scheme'}",
        f"key from a secret file: {'yes' if os.environ.get('IMMICH_API_KEY_FILE') else 'no'}, "
        f"address from the environment: {'yes' if os.environ.get('IMMICH_URL') else 'no'}",
        f"last check {age(store.get_time('last_check'), now)}, checks every {check_minutes} min",
        f"problem: {PROBLEM_TEXT.get(problem, 'unknown')}, since {age(store.get_time('outage_since'), now)}" if problem else "problem: none",
    ])

    admin = admin_to_panel(store.admin)
    section("RULES", [
        _rules(store.defaults),
        f"admin: {admin['when']} (ignored after {admin['ignoredAfter']}), all clear {'on' if admin['allClear'] else 'off'}, "
        f"quiet phones {'on' if admin['quietPhones'] else 'off'}, problems {'on' if admin['problems'] else 'off'}",
        f"weekly summary: {'on' if admin['summary'] else 'off'}",
        f"own wording: {'yes' if store.get_meta('messages') else 'no'}, "
        f"channels with their own: {len(store.get_meta('channel_messages') or {})}",
    ])

    channels = channels_raw(store)
    label = {c["id"]: f"{c['type']} {n}" for n, c in enumerate(channels, 1)}
    lines = []
    for c in channels:
        test = c.get("lastTest")
        plain = [f"{k} {scrub(str(c['config'][k]), words)}" for k in PLAIN_CONFIG if c.get("config", {}).get(k)]
        lines.append(", ".join([
            label[c["id"]], "on" if c.get("enabled") else "off", *plain,
            "reaches the admin" if c.get("adminOn") and c.get("adminAddress") else "not for the admin",
            f"last test {'worked' if test['ok'] else 'failed'} {age(datetime.fromisoformat(test['at']), now)}" if test else "never tested",
        ]))
    section("CHANNELS", lines)

    people = store.people()
    watched = [p for p in people if p.watch]
    lines = [f"{len(people)} in Immich, {len(watched)} watched"]
    for n, p in enumerate(watched, 1):
        email = (store.person_info(p.id) or {}).get("email", "")
        reach = store.reach(p.id)
        own = [f"{label[c['id']]} {'verified' if is_verified(reach[c['id']], c, email) else 'not verified'}"
               for c in channels if reach.get(c["id"], {}).get("on")]
        devices = store.devices(p.id)
        phones = [d for d in devices if d.kind == "phone"]
        signed_in = [d for d in phones if not d.gone]
        lines += [
            f"Person {n}: last upload {age(p.last_upload, now)}, clock from {age(p.quiet_since, now)}, "
            f"watched since {age(p.watching_since, now)}{', snoozed' if p.snoozed(now) else ''}",
            f"  messages sent this silence {p.steps}, last {age(p.last_step, now)}, "
            f"reconnected {age(p.back_since, now)} (step {p.back_step})",
            f"  phones {len(signed_in)} signed in, {len(phones) - len(signed_in)} signed out, last contact "
            f"{age(max((d.last_seen for d in phones), default=None), now)}, "
            f"app {', '.join(sorted({scrub(d.app_version or '?', words) for d in signed_in})) or 'none'}, "
            f"browsers {len(devices) - len(phones)}",
            f"  own channels: {', '.join(own) or 'none'}",
        ]
        if p.rules:
            lines.append(f"  own rules: {_rules(p.rules)}")
    section("PEOPLE", lines)

    since = (now - SINCE).isoformat()
    lines = [
        f"{r['kind']} by {r['channel_type'] or 'no channel'}: {r['status']} {r['n']}, last {age(datetime.fromisoformat(r['last']), now)}"
        for r in store.db.execute(
            "SELECT kind, channel_type, status, COUNT(*) AS n, MAX(at) AS last FROM deliveries WHERE at >= ? "
            "GROUP BY kind, channel_type, status ORDER BY last DESC", (since,))
    ]
    section("MESSAGES, LAST 30 DAYS", lines)
    lines = [
        f"{age(datetime.fromisoformat(r['at']), now)}, {r['kind']} by {r['channel_type'] or 'no channel'}, "
        f"attempt {r['attempts']}: {scrub(r['error'], words)}"
        for r in store.db.execute("SELECT * FROM deliveries WHERE error != '' ORDER BY id DESC LIMIT 10")
    ]
    section("LAST SENDING ERRORS", lines)
    if recent is not None:
        section("WARNINGS SINCE THE LAST START", [f"{age(at, now)} {scrub(text, words)}" for at, text in recent.lines])
    return "\n".join(out) + "\n"
