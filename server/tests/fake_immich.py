"""A pretend Immich server with made-up people, shaped like the v3 and v4 API."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import httpx

KEY = "test-key-not-real"


@dataclass
class FakeImmich:
    version: tuple[int, int, int] = (3, 3, 4)
    users: list[dict[str, Any]] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    libraries: list[dict[str, Any]] = field(default_factory=list)  # {"id", "ownerId", "photos", "videos"}
    sessions: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    down: bool = False
    status_override: dict[str, int] = field(default_factory=dict)  # path -> status code
    html: bool = False
    calls: list[str] = field(default_factory=list)

    def add_user(self, uid: str, name: str | None, email: str, count: int = 0, **extra: Any) -> None:
        self.users.append({
            "id": uid, "name": name, "email": email, "isAdmin": False,
            "deletedAt": None, "status": "active", **extra,
        })
        self.counts[uid] = count

    def add_session(self, uid: str, sid: str, device_type: str | None, device_os: str | None,
                    app_version: str | None, created: datetime, updated: datetime) -> None:
        self.sessions.setdefault(uid, []).append({
            "id": sid, "deviceType": device_type, "deviceOS": device_os, "appVersion": app_version,
            "createdAt": created.isoformat().replace("+00:00", "Z"),
            "updatedAt": updated.isoformat().replace("+00:00", "Z"),
            "current": False, "isPendingSyncReset": False,
        })

    def touch(self, uid: str, sid: str, when: datetime) -> None:
        for s in self.sessions[uid]:
            if s["id"] == sid:
                s["updatedAt"] = when.isoformat().replace("+00:00", "Z")

    def _route(self, path: str) -> Any:
        major, minor, patch = self.version
        if path == "/api/server/version":
            return {"major": major, "minor": minor, "patch": patch, "prerelease": None}
        if path == "/api/admin/users":
            return self.users
        if path == "/api/server/statistics":
            return {
                "photos": 0, "videos": 0, "usage": 0, "usagePhotos": 0, "usageVideos": 0,
                "usageByUser": [
                    # Split each count into photos and videos to check both are added
                    {"userId": u["id"], "userName": u["name"] or "", "photos": self.counts[u["id"]] - self.counts[u["id"]] // 4,
                     "videos": self.counts[u["id"]] // 4, "usage": 0, "usagePhotos": 0, "usageVideos": 0,
                     "quotaSizeInBytes": None}
                    for u in self.users
                ],
            }
        if path == "/api/libraries":
            return [{"id": lib["id"], "ownerId": lib["ownerId"], "name": "Library", "assetCount": 0,
                     "importPaths": [], "exclusionPatterns": [], "createdAt": "2026-01-01T00:00:00Z",
                     "updatedAt": "2026-01-01T00:00:00Z", "refreshedAt": None} for lib in self.libraries]
        if path.startswith("/api/libraries/") and path.endswith("/statistics"):
            lib_id = path.split("/")[3]
            lib = next(lib for lib in self.libraries if lib["id"] == lib_id)
            return {"photos": lib["photos"], "videos": lib["videos"], "total": lib["photos"] + lib["videos"], "usage": 0}
        if path.startswith("/api/admin/users/") and path.endswith("/sessions"):
            return self.sessions.get(path.split("/")[4], [])
        return None

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append(path)
        if self.down:
            raise httpx.ConnectError("refused", request=request)
        if request.headers.get("x-api-key") != KEY:
            return httpx.Response(401, json={"message": "Invalid API key"})
        if path in self.status_override:
            return httpx.Response(self.status_override[path], json={"message": "no"})
        if self.html:
            return httpx.Response(200, text="<html>proxy login</html>", headers={"content-type": "text/html"})
        body = self._route(path)
        if body is None:
            return httpx.Response(404, json={"message": "not found"})
        return httpx.Response(200, content=json.dumps(body), headers={"content-type": "application/json"})

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)
