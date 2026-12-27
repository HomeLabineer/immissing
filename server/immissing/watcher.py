"""One check: read Immich, update what we remember, decide what to send.

Messages are only queued here (events with status "pending"). Sending comes later.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone, tzinfo

from .immich import ImmichClient, ImmichError, Session, Snapshot
from .rules import DeviceState, Event, PersonState, decide, decide_quiet_phone, note_phone_back, observe, pause, pause_device, start_from_last_contact
from .store import Store

log = logging.getLogger("immissing.watcher")

CHECK_EVERY_SECONDS = 15 * 60


@dataclass
class CheckResult:
    ok: bool
    at: datetime
    problem: str | None = None
    events: list[Event] = field(default_factory=list)


def _sync_devices(store: Store, person_id: str, sessions: list[Session]) -> list[DeviceState]:
    known = {d.id: d for d in store.devices(person_id)}
    seen: set[str] = set()
    for s in sessions:
        seen.add(s.id)
        device = known.get(s.id)
        if device is None:
            device = DeviceState(
                id=s.id, user_id=person_id, kind=s.kind, model=s.model, system=s.system,
                app_version=s.app_version, signed_in=s.signed_in, last_seen=s.last_seen,
            )
            known[s.id] = device
        else:
            if s.last_seen > device.last_seen:
                device.last_seen = s.last_seen
                device.quiet_since = s.last_seen
                device.quiet_told = False
            device.gone = False
            # Keep a model we already know if Immich stops sending one
            if s.model not in ("Phone", "Browser"):
                device.model = s.model
            device.system = s.system or device.system
            device.app_version = s.app_version or device.app_version
            device.kind = "phone" if device.app_version else s.kind
    for device_id, device in known.items():
        if device_id not in seen:
            device.gone = True
    for device in known.values():
        store.save_device(device)
    return list(known.values())


def apply_snapshot(store: Store, snapshot: Snapshot, now: datetime, tz: tzinfo) -> list[Event]:
    defaults, admin = store.defaults, store.admin
    events: list[Event] = []

    outage_since = store.get_time("outage_since")
    if outage_since is not None:
        gap = now - outage_since
        for p in store.people():
            pause(p, gap)
            store.save_person(p)
        for d in store.devices():
            pause_device(d, gap)
            store.save_device(d)
        store.set_time("outage_since", None)
        store.set_meta("outage_problem", None)
        if admin.problems:
            events.append(Event("recovered", now, to_admin=True, detail=str(int(gap.total_seconds()))))

    in_immich = {p.id for p in snapshot.people}
    for p in store.people():
        if p.id not in in_immich:
            store.save_person(p, in_immich=False)

    for info in snapshot.people:
        person = store.person(info.id) or PersonState(id=info.id, watching_since=now)
        uploaded = observe(person, snapshot.counts.get(info.id, 0), now)
        phones_seen = [d.last_seen for d in store.devices(info.id) if d.kind == "phone"]
        if info.id in snapshot.sessions:
            devices = _sync_devices(store, info.id, snapshot.sessions[info.id])
        else:
            devices = store.devices(info.id)
        start_from_last_contact(person, devices)
        note_phone_back(person, max(phones_seen, default=None), devices, now)
        events += decide(person, defaults, admin, now, tz, uploaded)
        if info.id in snapshot.sessions:
            for device in devices:
                event = decide_quiet_phone(device, person, defaults, admin, now, tz)
                if event:
                    store.save_device(device)
                    events.append(event)
        store.save_person(person, email=info.email, name=info.name, is_admin=info.is_admin, in_immich=True)

    store.set_time("last_check", now)
    store.set_meta("immich_version", str(snapshot.version))
    return events


def apply_problem(store: Store, error: ImmichError, now: datetime) -> list[Event]:
    """Immich unreachable or the key refused: clocks pause, only the admin hears, once."""
    events: list[Event] = []
    if store.get_time("outage_since") is None:
        store.set_time("outage_since", now)
        if store.admin.problems:
            events.append(Event("problem", now, to_admin=True, detail=error.problem.value))
    store.set_meta("outage_problem", error.problem.value)
    store.set_time("last_check", now)
    return events


async def check(store: Store, client: ImmichClient, now: datetime, tz: tzinfo) -> CheckResult:
    try:
        snapshot = await client.read()
    except ImmichError as e:
        log.warning("Immich check failed: %s", e.problem.value)
        with store.transaction():
            events = apply_problem(store, e, now)
            for event in events:
                store.add_event(event)
        return CheckResult(False, now, e.problem.value, events)
    with store.transaction():
        events = apply_snapshot(store, snapshot, now, tz)
        for event in events:
            store.add_event(event)
    return CheckResult(True, now, None, events)


async def run_forever(
    store: Store,
    make_client: Callable[[], ImmichClient | None],
    tz: tzinfo,
    every: float = CHECK_EVERY_SECONDS,
) -> None:
    """Check now, then every 15 minutes. Does nothing until Immich is set up."""
    while True:
        client = make_client()
        if client is not None:
            async with client:
                try:
                    await check(store, client, datetime.now(timezone.utc), tz)
                except Exception:  # keep watching even if one check goes wrong
                    log.exception("Check crashed")
        await asyncio.sleep(every)
