"""Sends through every channel type except email: Apprise for the push services, a plain
JSON POST for webhooks. Errors are short and never contain tokens.
"""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import quote, urlsplit

import apprise
import httpx

from .mail import SendError
from .panel import SECRETS

TIMEOUT = 15


def _server(value: str, plain: str, secure: str) -> tuple[str, str]:
    """('ntfys', 'ntfy.example.com:8443/base') from 'https://ntfy.example.com:8443/base'."""
    value = value.strip()
    if "://" not in value:
        value = "https://" + value
    parts = urlsplit(value)
    if not parts.hostname:
        raise SendError("The server address isn't valid")
    schema = secure if parts.scheme == "https" else plain
    return schema, (parts.netloc + parts.path.rstrip("/"))


def apprise_url(channel: dict[str, Any], to: str) -> str:
    """The Apprise address for one message to `to` (a topic, key, chat or room)."""
    kind = channel["type"]
    config = channel.get("config", {})
    to = to.strip()
    if not to:
        raise SendError("There's no address to send to")
    if kind == "ntfy":
        schema, host = _server(config.get("server") or "https://ntfy.sh", "ntfy", "ntfys")
        token = config.get("token", "").strip()
        return f"{schema}://{host}/{quote(to, safe='')}" + (f"?token={quote(token, safe='')}" if token else "")
    if kind == "gotify":
        schema, host = _server(config.get("server", ""), "gotify", "gotifys")
        return f"{schema}://{host}/{quote(to, safe='')}"
    if kind == "pushover":
        token = config.get("token", "").strip()
        if not token:
            raise SendError("The Pushover application token is missing")
        return f"pover://{quote(to, safe='')}@{quote(token, safe='')}"
    if kind == "telegram":
        token = config.get("token", "").strip()
        if not token:
            raise SendError("The bot token is missing")
        return f"tgram://{quote(token, safe=':')}/{quote(to, safe='-')}"
    if kind in ("discord", "slack"):
        if not to.startswith("https://"):
            raise SendError(f"That isn't a {kind.title()} webhook address")
        return to  # Apprise understands the services' own webhook addresses
    if kind == "matrix":
        schema, host = _server(config.get("server", ""), "matrix", "matrixs")
        token = config.get("token", "").strip()
        if not token:
            raise SendError("The Matrix access token is missing")
        return f"{schema}://{quote(token, safe='')}@{host}/{quote(to, safe='')}"
    if kind == "other":
        return to
    raise SendError(f"Can't send by {kind}")


def _secrets(channel: dict[str, Any], to: str) -> list[str]:
    """The channel's secret values, plus the address when the address itself is secret."""
    secret = SECRETS.get(channel.get("type", ""), set())
    values = [str(v) for k, v in channel.get("config", {}).items() if k in secret and v and len(str(v)) >= 4]
    if "user" in secret or "admin" in secret:
        values.append(to)
    return [v for v in values if v]


def _scrub(text: str, secrets: list[str]) -> str:
    for secret in secrets:
        text = text.replace(secret, "…")
    return text


def send_apprise(channel: dict[str, Any], to: str, subject: str, body: str) -> None:
    """Blocking. Run it in a worker thread."""
    url = apprise_url(channel, to)
    secrets = _secrets(channel, to)
    sender = apprise.Apprise()
    if not sender.add(url):
        raise SendError("Apprise doesn't understand that address. Check the channel's settings")
    with apprise.LogCapture(level=logging.WARNING, fmt="%(message)s") as captured:  # type: ignore[no-untyped-call]
        ok = sender.notify(title=subject, body=body)
    if not ok:
        lines = [line.strip() for line in captured.getvalue().splitlines() if line.strip()]
        detail = _scrub(lines[-1], secrets) if lines else "The service didn't accept the message"
        raise SendError(tidy(detail))


def send_webhook(channel: dict[str, Any], to: str, subject: str, body: str, payload: dict[str, Any]) -> None:
    """POSTs JSON to the admin's address. Blocking."""
    if not to.startswith(("http://", "https://")):
        raise SendError("The webhook address must start with http:// or https://")
    headers = {"User-Agent": "immissing"}
    secret = channel.get("config", {}).get("secret", "").strip()
    if secret:
        headers["Authorization"] = secret
    try:
        response = httpx.post(to, json={"subject": subject, "body": body, **payload}, headers=headers, timeout=TIMEOUT)
    except httpx.HTTPError as e:
        raise SendError(f"Couldn't reach the webhook: {type(e).__name__}") from e
    if response.status_code >= 300:
        raise SendError(f"The webhook answered {response.status_code}")


def tidy(text: str) -> str:
    """One line, no repeats. Some services send the same sentence twice."""
    text = " ".join(text.split())
    half = len(text) // 2
    if len(text) % 2 == 1 and text[:half] == text[half + 1 :]:
        return text[:half]
    if text[:half] == text[half:]:
        return text[:half]
    return text[:300]
