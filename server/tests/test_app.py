"""The web app, end to end, against the fake Immich."""

from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from immissing.app import Config, create_app

from .fake_immich import KEY, FakeImmich

H = {"X-immissing": "1"}
NOW = datetime.now(timezone.utc)


@pytest.fixture
def fake() -> FakeImmich:
    fake = FakeImmich()
    fake.add_user("maya", "Maya Lindqvist", "maya@example.com", count=50)
    fake.add_user("walt", "Walt Brennan", "walt@example.com", count=10)
    fake.add_session("maya", "m-phone", "iPhone17,1", "iOS", "3.3.0", NOW - timedelta(days=9), NOW - timedelta(hours=1))
    fake.add_session("maya", "m-web", "Firefox", "Linux", None, NOW - timedelta(days=9), NOW - timedelta(days=2))
    return fake


@pytest.fixture
def web(tmp_path: Path) -> Path:
    root = tmp_path / "web"
    (root / "_app" / "immutable").mkdir(parents=True)
    (root / "index.html").write_text("<html>panel</html>")
    (root / "_app" / "immutable" / "app.js").write_text("console.log(1)")
    return root


@pytest.fixture
def client(tmp_path: Path, fake: FakeImmich, web: Path) -> Iterator[TestClient]:
    config = Config(data_dir=tmp_path / "data", web_dir=web, check_every=3600, transport=fake.transport)
    with TestClient(create_app(config)) as c:
        yield c


def setup_code(c: TestClient) -> str:
    code = c.app.state.immissing.auth.setup_code  # type: ignore[attr-defined]
    assert code
    return str(code)


def signed_up(c: TestClient) -> None:
    r = c.post("/api/setup", json={"code": setup_code(c), "username": "admin", "password": "correct horse battery"}, headers=H)
    assert r.status_code == 200, r.text


def connected(c: TestClient) -> dict:
    signed_up(c)
    r = c.put("/api/immich", json={"url": "https://photos.example.com", "apiKey": KEY}, headers=H)
    assert r.status_code == 200, r.text
    return r.json()


def test_health_and_session(client: TestClient) -> None:
    assert client.get("/api/health").json()["ok"] is True
    assert client.get("/api/session").json() == {"setupNeeded": True, "signedIn": False}


def test_everything_else_needs_login(client: TestClient) -> None:
    assert client.get("/api/state").status_code == 401
    assert client.put("/api/rules", json={}, headers=H).status_code == 401


def test_changes_need_the_header(client: TestClient) -> None:
    r = client.post("/api/setup", json={"code": setup_code(client), "username": "a", "password": "x" * 12})
    assert r.status_code == 403


def test_setup_code_and_password_rules(client: TestClient) -> None:
    assert client.post("/api/setup", json={"code": "AAAA-AAAA", "username": "admin", "password": "x" * 12}, headers=H).status_code == 400
    assert client.post("/api/setup", json={"code": setup_code(client), "username": "admin", "password": "short"}, headers=H).status_code == 400
    code = setup_code(client).lower().replace("-", "")  # forgiving about case and the dash
    assert client.post("/api/setup", json={"code": code, "username": "admin", "password": "x" * 12}, headers=H).status_code == 200
    assert client.get("/api/session").json() == {"setupNeeded": False, "signedIn": True}
    # Only once
    assert client.post("/api/setup", json={"code": code, "username": "b", "password": "y" * 12}, headers=H).status_code == 409


def test_login_logout_and_lockout(client: TestClient) -> None:
    signed_up(client)
    client.post("/api/logout", headers=H)
    assert client.get("/api/state").status_code == 401
    assert client.post("/api/login", json={"username": "Admin", "password": "correct horse battery"}, headers=H).status_code == 200
    assert client.get("/api/state").status_code == 200
    client.post("/api/logout", headers=H)
    for _ in range(5):
        assert client.post("/api/login", json={"username": "admin", "password": "wrong password!"}, headers=H).status_code == 401
    assert client.post("/api/login", json={"username": "admin", "password": "correct horse battery"}, headers=H).status_code == 429


def test_check_connection(client: TestClient) -> None:
    signed_up(client)
    ok = client.post("/api/immich/check", json={"url": "https://photos.example.com", "apiKey": KEY}, headers=H).json()
    assert ok == {"ok": True, "message": "Immich 3.3.4, 2 people"}
    bad = client.post("/api/immich/check", json={"url": "https://photos.example.com", "apiKey": "nope"}, headers=H).json()
    assert bad == {"ok": False, "message": "Immich refused the API key"}


def test_connect_imports_people_unwatched(client: TestClient) -> None:
    state = connected(client)
    assert [(u["name"], u["watch"], u["items"]) for u in state["users"]] == [("Maya Lindqvist", False, 50), ("Walt Brennan", False, 10)]
    assert {d["id"]: d["kind"] for d in state["devices"]} == {"m-phone": "phone", "m-web": "browser"}
    assert state["status"]["connected"] is True and state["status"]["immichVersion"] == "3.3.4"
    assert KEY not in client.get("/api/state").text


def test_edit_a_person(client: TestClient) -> None:
    connected(client)
    until = (NOW + timedelta(days=3)).isoformat()
    rules = {"alertAfter": {"amount": 1, "unit": "weeks"}, "repeatEvery": {"amount": 2, "unit": "days"}, "backAfter": {"amount": 1, "unit": "days"}, "maxRepeats": 3,
             "quietHours": True, "quietFrom": "21:00", "quietTo": "08:00", "allClear": True, "tellUser": False}
    r = client.put("/api/users/walt", json={"watch": True, "snoozedUntil": until, "rules": rules}, headers=H)
    assert r.status_code == 200
    walt = next(u for u in client.get("/api/state").json()["users"] if u["id"] == "walt")
    assert walt["watch"] is True and walt["rules"] == rules
    assert datetime.fromisoformat(walt["snoozedUntil"]) == datetime.fromisoformat(until)
    assert client.put("/api/users/nobody", json={"watch": True}, headers=H).status_code == 404
    assert client.put("/api/users/walt", json={"rules": {"alertAfter": 3}}, headers=H).status_code == 400


def test_channel_secrets_never_come_back(client: TestClient) -> None:
    connected(client)
    channel = {"id": "c1", "type": "email", "name": "Family email", "enabled": True, "adminOn": True,
               "adminAddress": "admin@example.com",
               "config": {"host": "smtp.example.com", "port": "587", "security": "starttls",
                          "username": "photos", "password": "smtp-password-not-real", "from": "photos@example.com"}}
    out = client.put("/api/channels", json={"channels": [channel]}, headers=H).json()[0]
    assert out["config"]["password"] == "" and out["saved"] == ["password"]
    assert "smtp-password-not-real" not in client.get("/api/state").text
    # Sending the masked copy back keeps the saved password
    out["name"] = "Email"
    client.put("/api/channels", json={"channels": [out]}, headers=H)
    store = client.app.state.immissing.store  # type: ignore[attr-defined]
    assert store.get_meta("channels")[0]["config"]["password"] == "smtp-password-not-real"
    assert store.get_meta("channels")[0]["name"] == "Email"


def test_secret_addresses_are_masked(client: TestClient) -> None:
    connected(client)
    client.put("/api/channels", json={"channels": [{"id": "po", "type": "pushover", "name": "Pushover", "enabled": True,
                                                    "adminOn": False, "adminAddress": "", "config": {"token": "t"}}]}, headers=H)
    client.put("/api/users/maya", json={"reach": {"po": {"on": True, "address": "user-key-not-real"}}}, headers=H)
    maya = next(u for u in client.get("/api/state").json()["users"] if u["id"] == "maya")
    assert maya["reach"]["po"] == {"on": True, "address": "", "saved": True, "tested": False, "testedAt": None,
                                   "verified": False, "verifiedAt": None}
    client.put("/api/users/maya", json={"reach": {"po": {"on": True, "address": ""}}}, headers=H)
    store = client.app.state.immissing.store  # type: ignore[attr-defined]
    assert store.reach("maya")["po"]["address"] == "user-key-not-real"


def test_devices(client: TestClient) -> None:
    connected(client)
    assert client.put("/api/devices/m-phone", json={"nickname": "Maya's phone"}, headers=H).status_code == 200
    assert client.delete("/api/devices/m-phone", headers=H).status_code == 409
    devices = {d["id"]: d for d in client.get("/api/state").json()["devices"]}
    assert devices["m-phone"]["nickname"] == "Maya's phone"


def test_rules_admin_messages_settings(client: TestClient) -> None:
    state = connected(client)
    rules = {**state["rules"], "maxRepeats": 0}
    assert client.put("/api/rules", json=rules, headers=H).status_code == 200
    admin = {**state["admin"], "quietPhones": True}
    assert client.put("/api/admin", json=admin, headers=H).status_code == 200
    assert client.put("/api/settings", json={"timeZone": "Europe/Oslo"}, headers=H).status_code == 200
    assert client.put("/api/settings", json={"timeZone": "Mars/Base"}, headers=H).status_code == 400
    messages = {"user": {"alert": {"subject": "s", "body": "b"}}, "admin": {}}
    assert client.put("/api/messages", json={"messages": messages, "channelMessages": {}}, headers=H).status_code == 200
    after = client.get("/api/state").json()
    assert after["rules"]["maxRepeats"] == 0 and after["admin"]["quietPhones"] is True
    assert after["timeZone"] == "Europe/Oslo" and after["messages"] == messages


def test_problem_shows_in_status(client: TestClient, fake: FakeImmich) -> None:
    connected(client)
    fake.down = True
    state = client.post("/api/refresh", headers=H).json()
    assert state["status"]["problem"] == "Immich can't be reached"
    assert [h["kind"] for h in state["history"]] == ["problem"]
    fake.down = False
    state = client.post("/api/refresh", headers=H).json()
    assert state["status"]["problem"] is None
    assert [h["kind"] for h in state["history"]] == ["recovered", "problem"]


def test_password_change_signs_others_out(client: TestClient) -> None:
    signed_up(client)
    assert client.put("/api/password", json={"current": "nope", "new": "x" * 12}, headers=H).status_code == 400
    assert client.put("/api/password", json={"current": "correct horse battery", "new": "a much longer one"}, headers=H).status_code == 200
    assert client.get("/api/state").status_code == 200  # this browser got a new session
    client.post("/api/logout", headers=H)
    assert client.post("/api/login", json={"username": "admin", "password": "a much longer one"}, headers=H).status_code == 200


def test_serves_the_panel(client: TestClient) -> None:
    assert client.get("/").text == "<html>panel</html>"
    assert client.get("/users/maya").text == "<html>panel</html>"
    r = client.get("/_app/immutable/app.js")
    assert r.text == "console.log(1)" and "immutable" in r.headers["cache-control"]
    assert client.get("/../../etc/passwd").text == "<html>panel</html>"
    assert client.get("/api/nothing").status_code == 404


async def test_many_saves_at_once(tmp_path: Path, fake: FakeImmich) -> None:
    """The panel saves several people at the same moment. Every one must get through."""
    import asyncio

    import httpx

    app = create_app(Config(data_dir=tmp_path / "data", check_every=3600, transport=fake.transport))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            code = app.state.immissing.auth.setup_code
            assert (await c.post("/api/setup", json={"code": code, "username": "admin", "password": "x" * 12}, headers=H)).status_code == 200
            assert (await c.put("/api/immich", json={"url": "https://photos.example.com", "apiKey": KEY}, headers=H)).status_code == 200
            for _ in range(20):
                results = await asyncio.gather(*(
                    c.put(f"/api/users/{pid}", json={"watch": True}, headers=H) for pid in ("maya", "walt") * 5
                ))
                assert [r.status_code for r in results] == [200] * 10


def test_test_buttons_and_verifying_a_person(tmp_path: Path, fake: FakeImmich) -> None:
    sent: list[tuple[str, str]] = []

    def fake_mail(cfg: dict, to: str, subject: str, body: str) -> None:
        sent.append((to, subject))

    config = Config(data_dir=tmp_path / "data", check_every=3600, transport=fake.transport, send_email=fake_mail)
    with TestClient(create_app(config)) as c:
        connected(c)
        channel = {"id": "c1", "type": "email", "name": "Email", "enabled": True, "adminOn": True,
                   "adminAddress": "admin@example.com", "config": {"host": "smtp.example.com", "from": "photos@example.com"}}
        c.put("/api/channels", json={"channels": [channel]}, headers=H)

        r = c.post("/api/channels/c1/test", headers=H).json()
        assert r == {"results": [{"channel": "Email", "ok": True, "error": ""}]}
        assert sent == [("admin@example.com", "immissing test")]
        assert c.post("/api/admin/test", headers=H).status_code == 200

        # A person: switch email on, test, then confirm it arrived
        assert c.post("/api/users/maya/channels/c1/verify", headers=H).status_code == 409
        c.put("/api/users/maya", json={"reach": {"c1": {"on": True, "address": ""}}}, headers=H)
        assert c.post("/api/users/maya/channels/c1/test", headers=H).json()["results"][0]["ok"] is True
        assert sent[-1] == ("maya@example.com", "immissing test")
        maya = next(u for u in c.get("/api/state").json()["users"] if u["id"] == "maya")
        assert (maya["reach"]["c1"]["tested"], maya["reach"]["c1"]["verified"]) == (True, False)
        assert c.post("/api/users/maya/channels/c1/verify", headers=H).status_code == 200
        maya = next(u for u in c.get("/api/state").json()["users"] if u["id"] == "maya")
        assert maya["reach"]["c1"]["verified"] is True

        assert c.post("/api/users/walt/alert-now", headers=H).status_code == 409
        r = c.post("/api/users/maya/alert-now", headers=H).json()
        assert r["results"][0]["ok"] is True and sent[-1][0] == "maya@example.com"
        maya = next(u for u in c.get("/api/state").json()["users"] if u["id"] == "maya")
        assert maya["alerted"] is True  # so the panel never shows her as backing up

        history = c.get("/api/state").json()["history"]
        assert [h["kind"] for h in history][:4] == ["alert", "test", "test", "test"]
        # History carries the text as it was sent
        assert history[0]["message"]["subject"] == sent[-1][1]
        assert "Maya" in history[0]["message"]["body"] and "{" not in history[0]["message"]["body"]
        assert history[1]["message"]["subject"] == "immissing test"
        assert c.get("/api/state").json()["channels"][0]["lastTest"]["ok"] is True


def test_old_addresses_become_unverified_channels(tmp_path: Path) -> None:
    from immissing.rules import PersonState
    from immissing.store import Store

    path = tmp_path / "old.db"
    store = Store(path)
    store.save_person(PersonState(id="p", watching_since=NOW), email="p@example.com", name="P")
    store.set_contact("p", {"c1": "", "c2": "x"}, {"c1": False, "c2": True})
    store.set_meta("reach_migrated", None)
    store.close()
    store = Store(path)  # migrates on open
    assert store.reach("p") == {"c1": {"on": True, "address": ""}}
