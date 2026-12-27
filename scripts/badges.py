"""Draws the README's buttons, so none of them depends on an outside service.

Run it after changing the version in server/pyproject.toml; a test checks that they agree.
"""

import re
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NARROW, WIDE = "iljtfI.,:;'|! ", "mwMW@%"


def width(text: str) -> int:
    return round(sum(3.6 if c in NARROW else 9.6 if c in WIDE else 7.4 if c.isupper() else 6.4 for c in text))


def badge(name: str, left: str, right: str, colour: str) -> None:
    a, b = width(left) + 14, width(right) + 14
    label = escape(f"{left}: {right}")

    def text(x: int, w: int, t: str) -> str:
        return f'<text x="{x + w / 2:g}" y="14" textLength="{w - 14}" lengthAdjust="spacingAndGlyphs">{escape(t)}</text>'

    (ROOT / "docs/images/badges" / f"{name}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{a + b}" height="20" viewBox="0 0 {a + b} 20" role="img" aria-label="{label}">\n'
        f'<title>{label}</title>\n<clipPath id="c"><rect width="{a + b}" height="20" rx="4"/></clipPath>\n'
        f'<g clip-path="url(#c)"><rect width="{a}" height="20" fill="#3d444d"/><rect x="{a}" width="{b}" height="20" fill="{colour}"/></g>\n'
        f'<g fill="#fff" text-anchor="middle" font-family="Verdana,DejaVu Sans,Geneva,sans-serif" font-size="11">\n'
        f"{text(0, a, left)}\n{text(a, b, right)}\n</g>\n</svg>\n")


if __name__ == "__main__":
    found = re.search(r'^version = "(.+)"$', (ROOT / "server/pyproject.toml").read_text(), re.M)
    assert found, "no version in server/pyproject.toml"
    badge("version", "version", f"{found.group(1)} beta", "#b26a00")
    badge("license", "license", "AGPL 3.0 or later", "#1f7a37")
    badge("immich", "Immich", "v3 and v4", "#4250af")
    badge("ko-fi", "Ko-fi", "leave a tip", "#c93c37")
