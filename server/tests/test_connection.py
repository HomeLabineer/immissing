"""The Immich address and key: IMMICH_URL locks the address, and the saved key stays with the saved address."""

from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from immissing.app import Config, create_app
from immissing.immich import ImmichClient, ImmichError, Problem

from .fake_immich import KEY, FakeImmich
from .test_app import H, connected, signed_up

HOME, OTHER = "https://photos.example.com", "https://other.example.com"


class Recorder:
    """Answers as Immich, and remembers which host was sent which key."""

    def __init__(self) -> None:
        self.fake = FakeImmich()
        self.fake.add_user("maya", "Maya Lindqvist", "maya@example.com", count=5)
        self.seen: set[tuple[str, str]] = set()

    def transport(self) -> httpx.AsyncBaseTransport:
        inner = self.fake.transport()

        async def answer(request: httpx.Request) -> httpx.Response:
            self.seen.add((request.url.host, request.headers["x-api-key"]))
            return await inner.handle_async_request(request)

        return httpx.MockTransport(answer)


@pytest.fixture
def immich() -> Recorder:
    return Recorder()


@pytest.fixture
def client(tmp_path: Path, immich: Recorder) -> Iterator[TestClient]:
    with TestClient(create_app(Config(data_dir=tmp_path / "data", check_every=3600, transport=immich.transport))) as c:
        yield c


def saved(c: TestClient, key: str) -> str:
    return str(c.app.state.immissing.store.get_meta(key))  # type: ignore[attr-defined]


@pytest.mark.parametrize(("method", "path"), [("POST", "/api/immich/check"), ("PUT", "/api/immich")])
def test_saved_key_never_goes_to_another_address(client: TestClient, immich: Recorder, method: str, path: str) -> None:
    connected(client)
    r = client.request(method, path, json={"url": OTHER, "apiKey": ""}, headers=H)
    assert r.status_code == 400 and "paste the API key again" in r.json()["detail"]
    assert {host for host, _ in immich.seen} == {"photos.example.com"}
    assert saved(client, "immich_url") == HOME


def test_another_address_works_with_the_key_typed_again(client: TestClient, immich: Recorder) -> None:
    connected(client)
    assert client.put("/api/immich", json={"url": OTHER, "apiKey": KEY}, headers=H).status_code == 200
    assert saved(client, "immich_url") == OTHER


@pytest.mark.parametrize("same", [HOME, HOME + "/", HOME + "/api", ""])
def test_saved_key_still_works_for_the_saved_address(client: TestClient, same: str) -> None:
    connected(client)
    assert client.post("/api/immich/check", json={"url": same, "apiKey": ""}, headers=H).json()["ok"] is True


def test_immich_url_locks_the_address(client: TestClient, immich: Recorder, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IMMICH_URL", HOME)
    signed_up(client)
    for key in (KEY, ""):  # typed the first time, saved after that
        assert client.post("/api/immich/check", json={"url": OTHER, "apiKey": KEY}, headers=H).json()["ok"] is True
        r = client.put("/api/immich", json={"url": OTHER, "apiKey": key}, headers=H)
        assert r.status_code == 200 and r.json()["immichUrl"] == HOME and r.json()["status"]["urlFromEnv"] is True
    assert {host for host, _ in immich.seen} == {"photos.example.com"}
    assert saved(client, "immich_url") == HOME


def test_key_from_a_secret_file(client: TestClient, immich: Recorder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    secret = tmp_path / "key"
    secret.write_text(KEY + "\n")
    monkeypatch.setenv("IMMICH_API_KEY_FILE", str(secret))
    signed_up(client)
    assert client.put("/api/immich", json={"url": HOME, "apiKey": ""}, headers=H).status_code == 200
    # Typing a key doesn't get around it: the secret is the one in use
    r = client.post("/api/immich/check", json={"url": OTHER, "apiKey": "typed"}, headers=H)
    assert r.status_code == 400 and "IMMICH_URL" in r.json()["detail"]
    assert immich.seen == {("photos.example.com", KEY)}
    assert saved(client, "immich_key") == "None"


def test_nothing_saved_yet(client: TestClient) -> None:
    signed_up(client)
    for data in ({"url": HOME, "apiKey": ""}, {"url": "", "apiKey": KEY}, {"url": "photos.example.com", "apiKey": KEY}):
        assert client.post("/api/immich/check", json=data, headers=H).status_code == 400


@pytest.mark.parametrize(("start", "target", "followed"), [
    ("http://photos.example.com", "https://photos.example.com", True),
    ("https://photos.example.com", "https://photos.example.com/immich", True),
    ("https://photos.example.com", "https://elsewhere.example.net", False),
    ("https://photos.example.com", "https://photos.example.com.evil.example.net", False),
    ("https://photos.example.com", "http://photos.example.com", False),
    ("https://photos.example.com", "https://photos.example.com:8443", False),
    ("http://photos.example.com:2283", "http://photos.example.com:9999", False),
    ("http://photos.example.com:2283", "https://photos.example.com", False),
    ("http://photos.example.com:2283", "http://photos.example.com:2283/immich", True),
])
async def test_the_key_never_follows_a_redirect_to_another_server(start: str, target: str, followed: bool) -> None:
    sent: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(f"{request.url.scheme}://{request.url.host}")
        if len(sent) == 1:
            return httpx.Response(302, headers={"location": f"{target}/api/server/version"})
        return httpx.Response(200, json={"major": 3, "minor": 4, "patch": 3})

    async with ImmichClient(start, KEY, transport=httpx.MockTransport(answer)) as c:
        if followed:
            assert str(await c.version()) == "3.4.3" and len(sent) == 2
            return
        with pytest.raises(ImmichError) as e:
            await c.version()
    assert e.value.problem is Problem.REDIRECTED and len(sent) == 1


def test_a_redirect_is_explained(tmp_path: Path) -> None:
    away = httpx.MockTransport(lambda r: httpx.Response(302, headers={"location": "https://elsewhere.example.net/api"}))
    with TestClient(create_app(Config(data_dir=tmp_path / "data", check_every=3600, transport=lambda: away))) as c:
        signed_up(c)
        r = c.post("/api/immich/check", json={"url": HOME, "apiKey": KEY}, headers=H).json()
        assert r["ok"] is False and "redirects to https://elsewhere.example.net." in r["message"]
        state = c.put("/api/immich", json={"url": HOME, "apiKey": KEY}, headers=H).json()
        assert state["status"]["problem"] == "The Immich address redirects to another server"


@pytest.mark.parametrize("old_address", [None, OTHER])
def test_removing_immich_url_keeps_the_key_with_its_address(client: TestClient, immich: Recorder, monkeypatch: pytest.MonkeyPatch,
                                                            old_address: str | None) -> None:
    signed_up(client)
    client.app.state.immissing.store.set_meta("immich_url", old_address)  # type: ignore[attr-defined]
    monkeypatch.setenv("IMMICH_URL", HOME)
    client.put("/api/immich", json={"url": HOME, "apiKey": KEY}, headers=H)
    monkeypatch.delenv("IMMICH_URL")
    client.post("/api/refresh", headers=H)
    assert client.post("/api/immich/check", json={"url": OTHER, "apiKey": ""}, headers=H).status_code == 400
    assert {host for host, _ in immich.seen} == {"photos.example.com"}


def test_a_saved_key_without_an_address_goes_nowhere(client: TestClient, immich: Recorder) -> None:
    signed_up(client)
    client.app.state.immissing.store.set_meta("immich_key", KEY)  # type: ignore[attr-defined]
    assert client.post("/api/immich/check", json={"url": HOME, "apiKey": ""}, headers=H).status_code == 400
    assert immich.seen == set()
