"""Whether there is a newer immissing. The only thing in here that talks to anything besides Immich and
the admin's own channels, and only when the admin clicks "Check now" or has turned the daily check on.
It never downloads or installs anything.
"""

from __future__ import annotations

import re

import httpx

ADDRESS = "https://api.github.com/repos/HomeLabineer/immissing/releases/latest"
RELEASES = "https://github.com/HomeLabineer/immissing/releases"
_VERSION = re.compile(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})", re.ASCII)


class UpdateError(Exception):
    """Why the check didn't work, in words for the panel."""


def number(version: str) -> tuple[int, ...] | None:
    """None for anything that isn't a plain 1.2.3."""
    found = _VERSION.fullmatch(version.strip())
    return tuple(int(part) for part in found.groups()) if found else None


def newer(version: str, than: str) -> bool:
    a, b = number(version), number(than)
    return a is not None and b is not None and a > b


def page(version: str) -> str:
    return f"{RELEASES}/tag/v{version}"


async def latest(transport: httpx.AsyncBaseTransport | None = None) -> str:
    """The newest release's version, such as "0.10.0"."""
    # GitHub wants a user agent. This one says nothing else, not even which version is asking.
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "immissing"}
    try:
        async with httpx.AsyncClient(transport=transport, timeout=10, follow_redirects=True) as client:
            answer = await client.get(ADDRESS, headers=headers)
    except httpx.HTTPError as e:
        raise UpdateError("Couldn't reach GitHub. Check the server's internet connection.") from e
    if answer.status_code in (403, 429):
        raise UpdateError("GitHub is getting too many requests from your network. Try again in an hour.")
    try:
        found = number(str(answer.json()["tag_name"])) if answer.status_code == 200 else None
    except (ValueError, KeyError, TypeError):
        found = None
    if found is None:
        raise UpdateError("GitHub's answer couldn't be read. Try again later.")
    return ".".join(map(str, found))
