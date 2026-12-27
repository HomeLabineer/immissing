"""Checks that an Immich release still offers what immissing reads. Nothing to install.

    python scripts/check_immich_api.py            the latest release
    python scripts/check_immich_api.py v4.0.1     a certain one

Reads the API description Immich publishes with each release, so it needs no server.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

# path -> (permission, fields used from the answer; "a.b" looks inside a)
READS = {
    "/server/version": (None, ["major", "minor", "patch"]),
    "/admin/users": ("adminUser.read", ["id", "email", "name", "isAdmin", "status", "deletedAt"]),
    "/server/statistics": ("server.statistics", ["usageByUser.userId", "usageByUser.photos", "usageByUser.videos"]),
    "/libraries": ("library.read", ["id", "ownerId"]),
    "/libraries/{id}/statistics": ("library.statistics", ["photos", "videos"]),
    "/admin/users/{id}/sessions": (
        "adminSession.read", ["id", "createdAt", "updatedAt", "deviceType", "deviceOS", "appVersion"]),
}
REPO = "immich-app/immich"


def fetch(url: str) -> Any:
    headers = {"User-Agent": "immissing"}
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as response:
        return json.load(response)


def fields_of(spec: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    """The named fields of an answer, or of each entry when it is a list."""
    while True:
        if "$ref" in schema:
            schema = spec["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]]
        elif "items" in schema:
            schema = schema["items"]
        elif "allOf" in schema:
            merged: dict[str, Any] = {}
            for part in schema["allOf"]:
                merged |= fields_of(spec, part)
            return merged
        else:
            return dict(schema.get("properties", {}))


def problems(spec: dict[str, Any]) -> list[str]:
    found = []
    for path, (permission, wanted) in READS.items():
        call = spec["paths"].get(path, {}).get("get")
        if call is None:
            found.append(f"GET {path} is gone")
            continue
        if call.get("deprecated"):
            found.append(f"GET {path} is marked as going away")
        now = call.get("x-immich-permission")
        if permission and now != permission:
            found.append(f"GET {path} needs {now}, not {permission}")
        answer = call["responses"]["200"]["content"]["application/json"]["schema"]
        for name in wanted:
            schema, parts = answer, name.split(".")
            for part in parts:
                have = fields_of(spec, schema)
                if part not in have:
                    found.append(f"GET {path} no longer has {name}")
                    break
                schema = have[part]
    return found


def supported_majors() -> set[int]:
    source = (Path(__file__).parent.parent / "server/immissing/immich.py").read_text()
    match = re.search(r"^SUPPORTED_MAJORS = \(([^)]*)\)", source, re.M)
    assert match, "SUPPORTED_MAJORS not found"
    return {int(n) for n in re.findall(r"\d+", match.group(1))}


def main() -> int:
    tag = sys.argv[1] if len(sys.argv) > 1 else fetch(f"https://api.github.com/repos/{REPO}/releases/latest")["tag_name"]
    spec = fetch(f"https://raw.githubusercontent.com/{REPO}/{tag}/open-api/immich-openapi-specs.json")
    found = problems(spec)
    if int(tag.lstrip("v").split(".")[0]) not in supported_majors():
        found.insert(0, f"immissing doesn't accept Immich {tag} yet (SUPPORTED_MAJORS in immich.py)")
    for line in found:
        print(f"- {line}")
    print(f"Immich {tag}: {'needs work' if found else 'everything immissing reads is still there'}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
