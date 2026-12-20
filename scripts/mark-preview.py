"""Mark a copied site as a pull request preview.

Adds <meta name="robots" content="noindex"> and a fixed banner ("Preview of pull
request #N. Not the live Zarzari site.") to every HTML page in the folder, so a
preview is never mistaken for, or indexed as, the live site.

Usage: python3 scripts/mark-preview.py <preview-dir> <pr-number>
"""

import re
import sys
from pathlib import Path

MARK = "capf-preview-banner"


def banner(number: int) -> str:
    return (
        f'<div id="{MARK}" role="note" style="position:fixed;z-index:9999;'
        "left:0;right:0;bottom:0;padding:6px 12px;font:600 13px/1.4 system-ui,"
        'sans-serif;background:#f5c84c;color:#111;text-align:center">'
        f"Preview of pull request #{number}. Not the live Zarzari site. "
        '<a href="../../" style="color:#111">Open the live site</a></div>'
    )


def mark_html(text: str, number: int) -> str:
    if MARK in text:
        return text
    meta = '<meta name="robots" content="noindex">'
    text, n = re.subn(r"(<head[^>]*>)", r"\1" + meta, text, count=1, flags=re.I)
    if n == 0:
        text = meta + text
    text, n = re.subn(
        r"(<body[^>]*>)",
        lambda m: m.group(1) + banner(number),
        text,
        count=1,
        flags=re.I,
    )
    if n == 0:
        text += banner(number)
    return text


def main(argv: list[str]) -> int:
    folder, number = Path(argv[1]), int(argv[2])
    for page in folder.rglob("*.html"):
        page.write_text(
            mark_html(page.read_text(encoding="utf-8"), number), encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
