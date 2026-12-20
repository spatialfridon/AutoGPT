"""Add a version to every local .css and .js link of the built pages.

GitHub Pages lets browsers cache files for 10 minutes. Without a version, a
browser can combine a new page with an old stylesheet or script right after
a release. The version (the commit id) makes every release load a matching set.

Usage: python scripts/stamp-assets.py SITE_DIR VERSION
Only the built copy is changed; the sources in site/ are not.
"""

import re
import sys
from pathlib import Path

LINK = re.compile(r'(\b(?:src|href)=")(?![a-z]+:|//|#)([^"?#]+\.(?:css|js))(")')


def stamp(html: str, version: str) -> str:
    version = re.sub(r"[^0-9A-Za-z._-]", "", version)
    return LINK.sub(lambda m: f"{m.group(1)}{m.group(2)}?v={version}{m.group(3)}", html)


def main(site: str, version: str) -> None:
    for page in sorted(Path(site).glob("*.html")):
        page.write_text(
            stamp(page.read_text(encoding="utf-8"), version), encoding="utf-8"
        )


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
