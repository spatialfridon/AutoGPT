"""Read the Alert-Hub.org CAP source list.

Only the fields the map needs are kept. Contact names and e-mail addresses in
the list are dropped on purpose and never written anywhere.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Source:
    source_id: str
    authority: str
    country_code: str
    country: str
    language: str
    feed_urls: tuple[str, ...]
    register_url: str = ""
    official: bool = True
    operating: bool = True
    extra: dict = field(default_factory=dict, compare=False, hash=False)


def _split_name(name: str) -> tuple[str, str]:
    """'Bahrain: Meteorological Directorate' -> ('Bahrain', 'Meteorological ...')."""
    if ":" in name:
        country, authority = name.split(":", 1)
        return country.strip(), authority.strip()
    return "", name.strip()


def parse_source_list(text: str) -> list[Source]:
    """Parse the source list JSON (Alert-Hub.org / WMO SWIC format)."""
    data = json.loads(text)
    sources = []
    for item in data.get("sources", []):
        raw = item.get("source", item)
        langs = raw.get("byLanguage") or [{}]
        name = langs[0].get("name") or raw.get("sourceId", "")
        country, authority = _split_name(name)
        feeds = tuple(
            u.strip() for u in (raw.get("capAlertFeed") or "").split(",") if u.strip()
        )
        if not feeds:
            continue
        sources.append(
            Source(
                source_id=raw.get("sourceId", ""),
                authority=authority or name,
                country_code=(raw.get("authorityCountry") or "").upper(),
                country=country,
                language=langs[0].get("code") or "",
                feed_urls=feeds,
                register_url=raw.get("registerUrl") or "",
                official=bool(raw.get("sourceIsOfficial")),
                operating=(raw.get("capAlertFeedStatus") or "operating") == "operating",
            )
        )
    return sources


def official_sources(sources: list[Source]) -> list[Source]:
    """Keep only official, operating sources."""
    return [s for s in sources if s.official and s.operating]
