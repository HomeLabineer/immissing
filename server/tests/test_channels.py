"""Channel addresses for Apprise, and the webhook."""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import apprise
import pytest

from immissing.channels import apprise_url, send_apprise, send_webhook, tidy
from immissing.mail import SendError


def ch(kind: str, **config: str) -> dict[str, Any]:
    return {"id": "c", "type": kind, "name": kind, "config": config}


@pytest.mark.parametrize(
    ("channel", "to", "expected"),
    [
        (ch("ntfy", server="https://ntfy.example.com", token="tk_abc"), "family photos", "ntfys://ntfy.example.com/family%20photos?token=tk_abc"),
        (ch("ntfy", server="http://10.1.2.3:8080"), "walt", "ntfy://10.1.2.3:8080/walt"),
        (ch("ntfy"), "walt", "ntfys://ntfy.sh/walt"),
        (ch("gotify", server="https://gotify.example.com"), "Aapp_token", "gotifys://gotify.example.com/Aapp_token"),
        (ch("pushover", token="apptoken123"), "userkey456", "pover://userkey456@apptoken123"),
        (ch("telegram", token="123456:ABC-def"), "-100123", "tgram://123456:ABC-def/-100123"),
        (ch("discord"), "https://discord.com/api/webhooks/1/abc", "https://discord.com/api/webhooks/1/abc"),
        (ch("slack"), "https://hooks.slack.com/services/T0/B0/xyz", "https://hooks.slack.com/services/T0/B0/xyz"),
        (ch("matrix", server="https://matrix.example.com", token="syt_tok"), "!room:example.com", "matrixs://syt_tok@matrix.example.com/%21room%3Aexample.com"),
        (ch("other"), "mailto://someone@example.com", "mailto://someone@example.com"),
    ],
)
def test_addresses_apprise_understands(channel: dict[str, Any], to: str, expected: str) -> None:
    url = apprise_url(channel, to)
    assert url == expected
    assert apprise.Apprise().add(url), url


def test_missing_pieces_are_explained() -> None:
    with pytest.raises(SendError, match="application token"):
        apprise_url(ch("pushover"), "user")
    with pytest.raises(SendError, match="no address"):
        apprise_url(ch("ntfy"), "  ")
    with pytest.raises(SendError, match="Discord webhook"):
        apprise_url(ch("discord"), "not a url")


def test_apprise_failure_is_short_and_secret_free() -> None:
    channel = ch("ntfy", server="http://127.0.0.1:9", token="tk_secret_value")
    with pytest.raises(SendError) as e:
        send_apprise(channel, "walt", "s", "b")
    assert "tk_secret_value" not in str(e.value)
    assert "WARNING" not in str(e.value) and "\n" not in str(e.value)


def test_tidy_repeats() -> None:
    assert tidy("Domain not verified #MS1 Domain not verified #MS1") == "Domain not verified #MS1"
    assert tidy("one  two\nthree") == "one two three"


class Hook(BaseHTTPRequestHandler):
    received: list[tuple[str, dict[str, Any]]] = []

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers["Content-Length"])
        Hook.received.append((self.headers.get("Authorization", ""), json.loads(self.rfile.read(length))))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args: Any) -> None:
        pass


@pytest.fixture
def hook() -> Iterator[str]:
    server = HTTPServer(("127.0.0.1", 0), Hook)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/hook"
    server.shutdown()


def test_webhook_posts_json(hook: str) -> None:
    Hook.received.clear()
    send_webhook(ch("webhook", secret="Bearer abc"), hook, "Walt: no uploads", "Body", {"event": "alert", "person": "Walt"})
    assert Hook.received == [("Bearer abc", {"subject": "Walt: no uploads", "body": "Body", "event": "alert", "person": "Walt"})]
    with pytest.raises(SendError, match="must start with"):
        send_webhook(ch("webhook"), "ftp://x", "s", "b", {})
