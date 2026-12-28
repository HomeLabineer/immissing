"""The web app: the admin panel's API, the panel itself, and the background check."""

from __future__ import annotations

import asyncio
import logging
import os
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse

from . import __version__
from .auth import MIN_PASSWORD, Auth, PasswordTooShort
from . import mail, updates
from .diagnostics import RecentLog, report
from .immich import ImmichClient, ImmichError, api_base
from .panel import (
    PROBLEM_TEXT,
    channel_out,
    channels_raw,
    device_out,
    history_out,
    iso,
    merge_channels,
    person_out,
    update_person,
)
from .rules import AdminRules, Event, Rules, in_quiet_hours, last_summary_time
from .messages import DEFAULT_HELP_URL, PLACEHOLDERS
from .sender import Result, Sender, SendFn
from .store import Store, admin_to_panel, rules_to_panel
from .watcher import CHECK_EVERY_SECONDS, check

log = logging.getLogger("immissing")
COOKIE = "immissing_session"
UPDATE_EVERY = timedelta(days=1)


@dataclass
class Config:
    data_dir: Path
    web_dir: Path | None = None
    check_every: float = CHECK_EVERY_SECONDS
    # Tests pass a fake Immich and a fake mail server here
    transport: Callable[[], httpx.AsyncBaseTransport | None] = lambda: None
    send_email: SendFn = mail.send
    # Tests answer for GitHub here
    update_transport: Callable[[], httpx.AsyncBaseTransport | None] = lambda: None

    @classmethod
    def from_env(cls) -> Config:
        web = os.environ.get("IMMISSING_WEB_DIR")
        return cls(
            data_dir=Path(os.environ.get("IMMISSING_DATA_DIR", "/data")),
            web_dir=Path(web) if web else None,
        )


class AppState:
    """Shared state for one running app."""

    def __init__(self, config: Config) -> None:
        self.config = config
        config.data_dir.mkdir(parents=True, exist_ok=True)
        db_path = config.data_dir / "immissing.db"
        self.store = Store(db_path)
        with suppress(OSError):
            os.chmod(db_path, 0o600)
        self.auth = Auth(self.store)
        self.sender = Sender(self.store, config.send_email)
        self.lock = asyncio.Lock()
        self.wake = asyncio.Event()
        self.recent = RecentLog()

    # settings ----------------------------------------------------------------

    @property
    def immich_url(self) -> str:
        return os.environ.get("IMMICH_URL") or self.store.get_meta("immich_url", "")

    @property
    def url_from_env(self) -> bool:
        return bool(os.environ.get("IMMICH_URL"))

    def choose_connection(self, url: str, key: str) -> tuple[str, str]:
        """The address and key to use for what was typed. IMMICH_URL always wins, and the saved key
        only ever goes to the saved address. ValueError says what is missing."""
        saved = self.immich_url
        url = saved if self.url_from_env else url.strip().rstrip("/") or saved
        if not self.url_from_env and not url.startswith(("http://", "https://")):
            raise ValueError("The Immich address starts with http:// or https://")
        if key and not self.key_from_secret:
            return url, key
        if not self.immich_key:
            raise ValueError("Enter the Immich address and an API key.")
        if self.key_from_secret:
            if saved and api_base(url) != api_base(saved):
                raise ValueError("The API key comes from a Docker secret, so change the address with IMMICH_URL.")
        elif not saved or api_base(url) != api_base(saved):
            raise ValueError("To use another address, paste the API key again. The saved one only goes to the saved address.")
        return url, self.immich_key

    @property
    def key_from_secret(self) -> bool:
        return bool(os.environ.get("IMMICH_API_KEY_FILE"))

    @property
    def immich_key(self) -> str:
        path = os.environ.get("IMMICH_API_KEY_FILE")
        if path:
            try:
                return Path(path).read_text().strip()
            except OSError:
                log.error("Can't read the API key file named in IMMICH_API_KEY_FILE")
                return ""
        return str(self.store.get_meta("immich_key", ""))

    @property
    def tz_name(self) -> str:
        return self.store.get_meta("timezone") or os.environ.get("TZ") or "UTC"

    @property
    def tz(self) -> ZoneInfo:
        try:
            return ZoneInfo(self.tz_name)
        except (ZoneInfoNotFoundError, ValueError):
            return ZoneInfo("UTC")

    def client(self) -> ImmichClient | None:
        url, key = self.immich_url, self.immich_key
        if not url or not key:
            return None
        return ImmichClient(url, key, transport=self.config.transport())

    # checking ----------------------------------------------------------------

    async def check_now(self) -> None:
        """Read Immich, decide, then send what was decided."""
        client = self.client()
        async with self.lock:
            if client is not None:
                async with client:
                    await check(self.store, client, datetime.now(timezone.utc), self.tz)
            try:
                self.weekly_summary(datetime.now(timezone.utc))
            except Exception:  # never let this stop the alerts
                log.exception("Weekly summary crashed")
            await self.sender.process(datetime.now(timezone.utc), self.tz, self.immich_url)

    # weekly summary --------------------------------------------------------------

    def save_admin(self, admin: AdminRules, now: datetime) -> None:
        before = self.store.admin
        self.store.admin = admin
        if (admin.summary, admin.summary_day, admin.summary_time) != (before.summary, before.summary_day, before.summary_time):
            self.store.set_time("summary_after", now)  # the next one is at the new time, never one already past

    def weekly_summary(self, now: datetime) -> None:
        """Queues the summary once its time has come. If immissing was off then, it goes out once it's back."""
        admin = self.store.admin
        if not admin.summary or not self.immich_url or not self.immich_key or not self.sender.admin_targets():
            return
        after = self.store.get_time("summary_after")
        if after is not None and last_summary_time(admin, now, self.tz) <= after:
            return
        with self.store.transaction():
            self.store.set_time("summary_after", now)
            if after is not None:
                self.store.add_event(Event("summary", now, to_admin=True))

    # updates -------------------------------------------------------------------

    @property
    def update_check(self) -> bool:
        """The daily check. Off until the admin turns it on."""
        return self.store.get_meta("update_check") is True

    def update(self) -> dict[str, Any] | None:
        """The last answer, compared with the version running now, so it clears itself after updating."""
        latest = self.store.get_meta("update_latest")
        return {"latest": latest, "newer": updates.newer(latest, __version__)} if latest else None

    async def ask_for_update(self) -> None:
        self.store.set_meta("update_latest", await updates.latest(self.config.update_transport()))

    async def daily_update_check(self, now: datetime) -> None:
        """Once a day if turned on: ask GitHub, and queue one message to the admin per new version."""
        if not self.update_check or in_quiet_hours(self.store.defaults, now.astimezone(self.tz)):
            return
        asked = self.store.get_time("update_asked")
        if asked is None or now - asked >= UPDATE_EVERY:
            self.store.set_time("update_asked", now)  # before asking, so a failure waits a day too
            try:
                await self.ask_for_update()
            except updates.UpdateError as e:
                log.warning("Update check failed: %s", e)
        found = self.update()
        # Turned off while GitHub was answering, or no channel reaches the admin yet: say nothing
        if not self.update_check or not found or not found["newer"] or not self.sender.admin_targets():
            return
        if self.store.get_meta("update_told") != found["latest"]:
            with self.store.transaction():
                self.store.set_meta("update_told", found["latest"])
                self.store.add_event(Event("update", now, to_admin=True, detail=found["latest"]))

    async def loop(self) -> None:
        while True:
            try:
                await self.daily_update_check(datetime.now(timezone.utc))
            except Exception:  # never let this stop the watching
                log.exception("Update check crashed")
            try:
                await self.check_now()
            except Exception:  # keep watching even if one check goes wrong
                log.exception("Check crashed")
            with suppress(TimeoutError):
                await asyncio.wait_for(self.wake.wait(), timeout=self.config.check_every)
            self.wake.clear()

    # what the panel sees -------------------------------------------------------

    def status(self) -> dict[str, Any]:
        problem = self.store.get_meta("outage_problem")
        return {
            "version": __version__,
            "connected": bool(self.immich_url and self.immich_key),
            "keyFromSecret": self.key_from_secret,
            "urlFromEnv": self.url_from_env,
            "lastCheck": iso(self.store.get_time("last_check")),
            "problem": PROBLEM_TEXT.get(problem, problem) if problem else None,
            "outageSince": iso(self.store.get_time("outage_since")),
            "immichVersion": self.store.get_meta("immich_version"),
            "checkEveryMinutes": round(self.config.check_every / 60),
            "helpUrl": self.store.get_meta("help_url", "") or "",
            # Who messages tell people to ask: own choice (may be empty), and Immich's admin account
            "helpContact": self.store.get_meta("help_contact") or {"name": "", "email": ""},
            "immichAdmin": self.sender.immich_admin(),
            "defaultHelpUrl": DEFAULT_HELP_URL,
            "updateCheck": self.update_check,
            "update": self.update(),
        }

    def diagnostics(self, with_log: bool = True) -> str:
        return report(self.store, datetime.now(timezone.utc), self.tz, self.immich_url,
                      connected=bool(self.immich_url and self.immich_key),
                      check_minutes=round(self.config.check_every / 60), recent=self.recent if with_log else None)

    def state(self) -> dict[str, Any]:
        store = self.store
        return {
            "now": iso(datetime.now(timezone.utc)),
            "status": self.status(),
            "username": (self.auth.account or {}).get("username", ""),
            "users": [person_out(store, p) for p in store.people()],
            "devices": [device_out(d) for d in store.devices()],
            "rules": rules_to_panel(store.defaults),
            "admin": admin_to_panel(store.admin),
            "channels": [channel_out(c) for c in channels_raw(store)],
            "messages": store.get_meta("messages"),
            "channelMessages": store.get_meta("channel_messages", {}),
            "history": history_out(store),
            "immichUrl": self.immich_url,
            "timeZone": self.tz_name,
        }


def create_app(config: Config | None = None) -> FastAPI:
    config = config or Config.from_env()
    app_state = AppState(config)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        log.addHandler(app_state.recent)
        code = app_state.auth.ensure_setup_code()
        if code:
            log.warning("")
            log.warning("  Setup code: %s", code, extra={"private": True})
            log.warning("  Open the panel and enter it to create your login.")
            log.warning("")
        task = asyncio.create_task(app_state.loop())
        yield
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        log.removeHandler(app_state.recent)
        app_state.store.close()

    app = FastAPI(title="immissing", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.immissing = app_state

    @app.middleware("http")
    async def guard(request: Request, call_next: Callable[[Request], Any]) -> Response:
        # Changes need a custom header, which a form on another site can't send
        if request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD"):
            if request.headers.get("x-immissing") != "1":
                return JSONResponse({"detail": "Missing request header"}, status_code=403)
        response: Response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    # async on purpose: a plain function would run on a worker thread and use the
    # database connection at the same time as the request it guards
    async def signed_in(request: Request) -> None:
        if not app_state.auth.session_valid(request.cookies.get(COOKIE)):
            raise HTTPException(401, "Sign in first")

    def set_cookie(request: Request, response: Response, token: str) -> None:
        https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        response.set_cookie(COOKIE, token, max_age=30 * 86400, httponly=True, samesite="strict", secure=https, path="/")

    async def body(request: Request) -> dict[str, Any]:
        try:
            data = await request.json()
        except ValueError as e:
            raise HTTPException(400, "Expected JSON") from e
        if not isinstance(data, dict):
            raise HTTPException(400, "Expected an object")
        return data

    # open to anyone ------------------------------------------------------------

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {"ok": True, "version": __version__}

    @app.get("/api/session")
    async def session(request: Request) -> dict[str, Any]:
        return {
            "setupNeeded": app_state.auth.setup_needed,
            "signedIn": app_state.auth.session_valid(request.cookies.get(COOKIE)),
        }

    @app.post("/api/setup")
    async def setup(request: Request, response: Response) -> dict[str, Any]:
        data = await body(request)
        client = request.client.host if request.client else "?"
        if not app_state.auth.setup_needed:
            raise HTTPException(409, "Already set up")
        if app_state.auth.too_many_attempts(client):
            raise HTTPException(429, "Too many tries. Wait 15 minutes.")
        if not app_state.auth.code_matches(str(data.get("code", ""))):
            app_state.auth.record_failure(client)
            raise HTTPException(400, "That setup code doesn't match the one in the container log.")
        username = str(data.get("username", "")).strip()
        if not username:
            raise HTTPException(400, "Choose a username.")
        try:
            app_state.auth.create_account(username, str(data.get("password", "")))
        except PasswordTooShort as e:
            raise HTTPException(400, f"The password needs at least {MIN_PASSWORD} characters.") from e
        app_state.auth.clear_failures(client)
        set_cookie(request, response, app_state.auth.start_session())
        log.info("Login created")
        return {"ok": True}

    @app.post("/api/login")
    async def login(request: Request, response: Response) -> dict[str, Any]:
        data = await body(request)
        client = request.client.host if request.client else "?"
        if app_state.auth.too_many_attempts(client):
            raise HTTPException(429, "Too many tries. Wait 15 minutes.")
        if not app_state.auth.verify(str(data.get("username", "")), str(data.get("password", ""))):
            app_state.auth.record_failure(client)
            await asyncio.sleep(1)
            raise HTTPException(401, "Wrong username or password.")
        app_state.auth.clear_failures(client)
        set_cookie(request, response, app_state.auth.start_session())
        return {"ok": True}

    @app.post("/api/logout")
    async def logout(request: Request, response: Response) -> dict[str, Any]:
        token = request.cookies.get(COOKIE)
        if token:
            app_state.auth.end_session(token)
        response.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    # signed in only ------------------------------------------------------------

    auth = [Depends(signed_in)]

    @app.get("/api/state", dependencies=auth)
    async def state() -> dict[str, Any]:
        return app_state.state()

    @app.post("/api/refresh", dependencies=auth)
    async def refresh() -> dict[str, Any]:
        await app_state.check_now()
        return app_state.state()

    def connection(data: dict[str, Any]) -> tuple[str, str]:
        try:
            return app_state.choose_connection(str(data.get("url") or ""), str(data.get("apiKey") or "").strip())
        except ValueError as e:
            raise HTTPException(400, str(e)) from e

    @app.post("/api/immich/check", dependencies=auth)
    async def immich_check(request: Request) -> dict[str, Any]:
        data = await body(request)
        url, key = connection(data)
        async with ImmichClient(url, key, transport=config.transport()) as client:
            try:
                snapshot = await client.read()
            except ImmichError as e:
                text = PROBLEM_TEXT.get(e.problem.value, e.problem.value)
                if e.detail and e.problem.value in ("missing_permission", "unsupported_version"):
                    text = f"{text}: {e.detail.removeprefix('/')}"
                if e.problem.value == "redirected":
                    text = f"This address redirects to {e.detail}. The key wasn't sent there. If that's your Immich, enter it as the address."
                return {"ok": False, "message": text}
        people = len(snapshot.people)
        return {"ok": True, "message": f"Immich {snapshot.version}, {people} {'person' if people == 1 else 'people'}"}

    @app.put("/api/immich", dependencies=auth)
    async def immich_save(request: Request) -> dict[str, Any]:
        data = await body(request)
        url, key = connection(data)
        # Also when IMMICH_URL locks it: if that is removed later, the key still belongs to this address
        app_state.store.set_meta("immich_url", url)
        if not app_state.key_from_secret:
            app_state.store.set_meta("immich_key", key)
        await app_state.check_now()
        return app_state.state()

    @app.put("/api/users/{person_id}", dependencies=auth)
    async def user_save(person_id: str, request: Request) -> dict[str, bool]:
        data = await body(request)
        try:
            with app_state.store.transaction():
                found = update_person(app_state.store, person_id, data)
        except (KeyError, TypeError, ValueError) as e:
            raise HTTPException(400, f"Can't save that: {e}") from e
        if not found:
            raise HTTPException(404, "No such user")
        return {"ok": True}

    @app.put("/api/devices/{device_id}", dependencies=auth)
    async def device_save(device_id: str, request: Request) -> dict[str, bool]:
        data = await body(request)
        device = next((d for d in app_state.store.devices() if d.id == device_id), None)
        if device is None:
            raise HTTPException(404, "No such device")
        device.nickname = str(data.get("nickname", ""))[:80].strip()
        app_state.store.save_device(device)
        return {"ok": True}

    @app.delete("/api/devices/{device_id}", dependencies=auth)
    async def device_forget(device_id: str) -> dict[str, bool]:
        if not app_state.store.forget_device(device_id):
            raise HTTPException(409, "Only signed-out devices can be forgotten")
        return {"ok": True}

    @app.put("/api/rules", dependencies=auth)
    async def rules_save(request: Request) -> dict[str, bool]:
        try:
            app_state.store.defaults = Rules.from_panel(await body(request))
        except (KeyError, TypeError, ValueError) as e:
            raise HTTPException(400, f"Can't save those rules: {e}") from e
        return {"ok": True}

    @app.put("/api/admin", dependencies=auth)
    async def admin_save(request: Request) -> dict[str, bool]:
        try:
            app_state.save_admin(AdminRules.from_panel(await body(request)), datetime.now(timezone.utc))
        except (KeyError, TypeError, ValueError) as e:
            raise HTTPException(400, f"Can't save that: {e}") from e
        return {"ok": True}

    @app.put("/api/channels", dependencies=auth)
    async def channels_save(request: Request) -> list[dict[str, Any]]:
        data = await body(request)
        try:
            merged = merge_channels(channels_raw(app_state.store), list(data.get("channels", [])))
        except (KeyError, TypeError, ValueError) as e:
            raise HTTPException(400, f"Can't save channels: {e}") from e
        app_state.store.set_meta("channels", merged)
        return [channel_out(c) for c in merged]

    @app.get("/api/diagnostics", dependencies=auth)
    async def diagnostics() -> dict[str, str]:
        return {"report": app_state.diagnostics()}

    @app.put("/api/messages", dependencies=auth)
    async def messages_save(request: Request) -> dict[str, bool]:
        data = await body(request)
        if not isinstance(data.get("messages"), dict) or not isinstance(data.get("channelMessages"), dict):
            raise HTTPException(400, "Expected messages and channelMessages")
        app_state.store.set_meta("messages", data["messages"])
        app_state.store.set_meta("channel_messages", data["channelMessages"])
        return {"ok": True}

    @app.put("/api/settings", dependencies=auth)
    async def settings_save(request: Request) -> dict[str, bool]:
        data = await body(request)
        if "timeZone" in data:
            tz = str(data["timeZone"])
            if tz not in available_timezones():
                raise HTTPException(400, "Unknown time zone")
            if tz != app_state.tz_name:
                app_state.store.set_time("summary_after", datetime.now(timezone.utc))  # no second summary for the same day
            app_state.store.set_meta("timezone", tz)
        if "helpContact" in data:
            contact = data["helpContact"] or {}
            if not isinstance(contact, dict):
                raise HTTPException(400, "Expected a name and an email")
            name, email = str(contact.get("name") or "").strip()[:80], str(contact.get("email") or "").strip()[:120]
            if email and "@" not in email:
                raise HTTPException(400, "That isn't an email address")
            app_state.store.set_meta("help_contact", {"name": name, "email": email} if name or email else None)
        if "helpUrl" in data:
            url = str(data["helpUrl"] or "").strip()
            if url and not url.startswith(("http://", "https://")):
                raise HTTPException(400, "The help page address starts with http:// or https://")
            app_state.store.set_meta("help_url", url or None)
        if "updateCheck" in data:
            if not isinstance(data["updateCheck"], bool):
                raise HTTPException(400, "Expected on or off")
            app_state.store.set_meta("update_check", data["updateCheck"])
            if data["updateCheck"]:
                app_state.wake.set()  # the first check runs now, not in 15 minutes
        return {"ok": True}

    @app.post("/api/updates/check", dependencies=auth)
    async def update_check_now() -> dict[str, Any] | None:
        try:
            await app_state.ask_for_update()
        except updates.UpdateError as e:
            raise HTTPException(502, str(e)) from e
        return app_state.update()

    @app.post("/api/messages/test", dependencies=auth)
    async def wording_test(request: Request) -> dict[str, Any]:
        data = await body(request)
        audience, kind = str(data.get("audience", "")), str(data.get("kind", ""))
        if audience not in ("user", "admin") or kind not in ("alert", "reminder", "connected", "noPhotos", "allClear"):
            raise HTTPException(400, "Unknown message")
        unknown = sorted({m for m in re.findall(r"\{([^{}]*)\}", f"{data.get('subject', '')} {data.get('body', '')}")} - set(PLACEHOLDERS))
        if unknown:
            raise HTTPException(400, f"immissing can't fill in {', '.join('{' + u + '}' for u in unknown)}")
        try:
            found = await app_state.sender.test_wording(
                str(data.get("channelId") or "") or None, audience, kind, str(data.get("personId", "")),
                str(data.get("subject", "")), str(data.get("body", "")),
                datetime.now(timezone.utc), app_state.tz, app_state.immich_url,
            )
        except ValueError as e:
            raise HTTPException(404, str(e)) from e
        if not found:
            raise HTTPException(409, "No channel reaches you yet")
        return results(found)

    def results(found: list[Result]) -> dict[str, Any]:
        return {"results": [{"channel": r.channel, "ok": r.ok, "error": r.error} for r in found]}

    @app.post("/api/channels/{channel_id}/test", dependencies=auth)
    async def channel_test(channel_id: str) -> dict[str, Any]:
        return results([await app_state.sender.test_channel(channel_id, datetime.now(timezone.utc))])

    @app.post("/api/admin/test", dependencies=auth)
    async def admin_test() -> dict[str, Any]:
        found = await app_state.sender.test_admin(datetime.now(timezone.utc))
        if not found:
            raise HTTPException(409, "No channel reaches you yet")
        return results(found)

    @app.post("/api/users/{person_id}/channels/{channel_id}/test", dependencies=auth)
    async def person_channel_test(person_id: str, channel_id: str) -> dict[str, Any]:
        """Sends one test to the person. The admin then asks them whether it arrived."""
        return results([await app_state.sender.test_person_channel(person_id, channel_id, datetime.now(timezone.utc))])

    @app.post("/api/users/{person_id}/alert-now", dependencies=auth)
    async def person_alert_now(person_id: str) -> dict[str, Any]:
        """Sends the person their alert now, on every channel switched on for them."""
        found = await app_state.sender.alert_now(person_id, datetime.now(timezone.utc), app_state.tz, app_state.immich_url)
        if not found:
            raise HTTPException(409, "Switch a channel on for them first")
        return results(found)

    @app.post("/api/users/{person_id}/channels/{channel_id}/verify", dependencies=auth)
    async def person_channel_verify(person_id: str, channel_id: str) -> dict[str, bool]:
        """The admin confirms the test arrived."""
        if not app_state.sender.verify_person_channel(person_id, channel_id, datetime.now(timezone.utc)):
            raise HTTPException(409, "Send them a test to this address first")
        return {"ok": True}

    @app.put("/api/password", dependencies=auth)
    async def password_save(request: Request, response: Response) -> dict[str, bool]:
        data = await body(request)
        account = app_state.auth.account or {}
        if not app_state.auth.verify(account.get("username", ""), str(data.get("current", ""))):
            raise HTTPException(400, "The current password is wrong.")
        try:
            app_state.auth.set_password(str(data.get("new", "")))
        except PasswordTooShort as e:
            raise HTTPException(400, f"The password needs at least {MIN_PASSWORD} characters.") from e
        set_cookie(request, response, app_state.auth.start_session())
        return {"ok": True}

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "DELETE"])
    async def api_missing(rest: str) -> None:
        raise HTTPException(404, "Not found")

    # the panel -----------------------------------------------------------------

    if config.web_dir is not None:
        web_root = config.web_dir.resolve()
        index = web_root / "index.html"

        @app.get("/{path:path}", include_in_schema=False)
        async def panel(path: str) -> FileResponse:
            target = (web_root / path).resolve()
            if path and target.is_file() and target.is_relative_to(web_root):
                cache = "public, max-age=31536000, immutable" if "/_app/immutable/" in f"/{path}" else "no-cache"
                return FileResponse(target, headers={"Cache-Control": cache})
            return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return app
