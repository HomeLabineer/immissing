"""The Immich address and key: IMMICH_URL locks the address, and the saved key stays with the saved address."""

from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from immissing.app import Config, create_app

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
    assert saved(client, "immich_url") == "None"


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
