from datetime import datetime, timedelta, timezone

import pytest

from immissing.immich import ImmichClient, ImmichError, Problem, api_base

from .fake_immich import KEY, FakeImmich

NOW = datetime(2026, 3, 2, 12, 0, tzinfo=timezone.utc)


def client(fake: FakeImmich, key: str = KEY) -> ImmichClient:
    return ImmichClient("https://photos.example.com", key, transport=fake.transport())


def test_api_base() -> None:
    assert api_base("photos.example.com") == "http://photos.example.com/api"
    assert api_base("https://photos.example.com/") == "https://photos.example.com/api"
    assert api_base("https://photos.example.com/api/") == "https://photos.example.com/api"


@pytest.mark.parametrize("version", [(3, 3, 4), (3, 4, 3), (4, 0, 0)])
async def test_reads_people_counts_and_sessions(version: tuple[int, int, int]) -> None:
    fake = FakeImmich(version=version)
    fake.add_user("u1", "Maya Lindqvist", "maya@example.com", count=120)
    fake.add_user("u2", "Walt Brennan", "walt@example.com", count=40)
    fake.add_session("u1", "s1", "iPhone17,1", "iOS", "3.3.0", NOW - timedelta(days=90), NOW - timedelta(hours=2))
    fake.add_session("u1", "s2", "Firefox", "Linux", None, NOW - timedelta(days=9), NOW - timedelta(days=1))
    async with client(fake) as c:
        snap = await c.read()
    assert str(snap.version) == ".".join(map(str, version))
    assert [p.name for p in snap.people] == ["Maya Lindqvist", "Walt Brennan"]
    assert snap.counts == {"u1": 120, "u2": 40}
    phone, browser = snap.sessions["u1"]
    assert (phone.kind, phone.model, phone.app_version) == ("phone", "iPhone17,1", "3.3.0")
    assert (browser.kind, browser.model) == ("browser", "Firefox")
    assert phone.last_seen == NOW - timedelta(hours=2)
    assert snap.sessions["u2"] == []


async def test_external_libraries_are_not_uploads() -> None:
    fake = FakeImmich()
    fake.add_user("u1", "Maya", "maya@example.com", count=1000)
    fake.libraries = [{"id": "lib1", "ownerId": "u1", "photos": 700, "videos": 100}]
    async with client(fake) as c:
        snap = await c.read()
    assert snap.counts["u1"] == 200


async def test_deleted_accounts_are_left_out() -> None:
    fake = FakeImmich()
    fake.add_user("u1", "Maya", "maya@example.com")
    fake.add_user("u2", "Gone", "gone@example.com", deletedAt="2026-02-01T00:00:00Z", status="deleted")
    async with client(fake) as c:
        snap = await c.read(with_sessions=False)
    assert [p.id for p in snap.people] == ["u1"]


async def test_v4_empty_names_and_devices_fall_back() -> None:
    fake = FakeImmich(version=(4, 0, 0))
    fake.add_user("u1", None, "theo@example.com")
    fake.add_session("u1", "s1", None, None, "4.0.0", NOW, NOW)
    fake.add_session("u1", "s2", None, None, None, NOW, NOW)
    async with client(fake) as c:
        snap = await c.read()
    assert snap.people[0].name == "theo@example.com"
    phone, browser = snap.sessions["u1"]
    assert (phone.kind, phone.model, phone.system) == ("phone", "Phone", "")
    assert (browser.kind, browser.model) == ("browser", "Browser")


async def test_wrong_key() -> None:
    fake = FakeImmich()
    async with client(fake, key="wrong") as c:
        with pytest.raises(ImmichError) as e:
            await c.read()
    assert e.value.problem is Problem.KEY_REJECTED


async def test_missing_permission_names_the_read() -> None:
    fake = FakeImmich()
    fake.add_user("u1", "Maya", "maya@example.com")
    fake.status_override["/api/admin/users/u1/sessions"] = 403
    async with client(fake) as c:
        with pytest.raises(ImmichError) as e:
            await c.read()
    assert e.value.problem is Problem.MISSING_PERMISSION
    assert e.value.detail == "adminSession.read"


async def test_unreachable() -> None:
    fake = FakeImmich(down=True)
    async with client(fake) as c:
        with pytest.raises(ImmichError) as e:
            await c.read()
    assert e.value.problem is Problem.UNREACHABLE


async def test_server_error_counts_as_unreachable() -> None:
    fake = FakeImmich()
    fake.status_override["/api/server/statistics"] = 502
    async with client(fake) as c:
        with pytest.raises(ImmichError) as e:
            await c.read()
    assert e.value.problem is Problem.UNREACHABLE


async def test_proxy_page_instead_of_json() -> None:
    fake = FakeImmich(html=True)
    async with client(fake) as c:
        with pytest.raises(ImmichError) as e:
            await c.read()
    assert e.value.problem is Problem.BAD_RESPONSE


@pytest.mark.parametrize("version", [(2, 9, 0), (5, 0, 0)])
async def test_unsupported_versions(version: tuple[int, int, int]) -> None:
    fake = FakeImmich(version=version)
    async with client(fake) as c:
        with pytest.raises(ImmichError) as e:
            await c.read()
    assert e.value.problem is Problem.UNSUPPORTED_VERSION


async def test_key_never_in_errors() -> None:
    fake = FakeImmich()
    fake.status_override["/api/admin/users"] = 418
    async with client(fake) as c:
        with pytest.raises(ImmichError) as e:
            await c.read()
    assert KEY not in str(e.value)
