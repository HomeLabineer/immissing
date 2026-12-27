"""Small things that are easy to forget at a release."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_version_badge_and_changelog_match() -> None:
    found = re.search(r'^version = "(.+)"$', (ROOT / "server/pyproject.toml").read_text(), re.M)
    assert found
    assert f"version: {found.group(1)} beta" in (ROOT / "docs/images/badges/version.svg").read_text(), "run scripts/badges.py"
    assert re.search(rf"^## {re.escape(found.group(1))} \(", (ROOT / "CHANGELOG.md").read_text(), re.M)
