"""Print a short Markdown report of a built data folder (for the run summary).

Usage: python scripts/data-report.py _site/data
Shows totals, alerts per severity, failed feeds and a sample of 10 alerts from
different countries that QA compares with the official originals.
"""

import collections
import json
import sys
from pathlib import Path


def main(folder: str) -> None:
    data = Path(folder)
    status = json.loads((data / "status.json").read_text(encoding="utf-8"))
    features = json.loads((data / "alerts.geojson").read_text(encoding="utf-8"))[
        "features"
    ]
    print(f"### {status['alerts']} alerts in {status['countries']} countries")
    print(
        f"Generated {status['generated']}. Feeds: {status['feeds_ok']} ok, "
        f"{status['feeds_failed']} failed, {status['alerts_unreadable']} unreadable "
        f"alert files, {status['duration_seconds']} s."
    )
    sev = collections.Counter(f["properties"]["severity"] for f in features)
    shaped = sum(1 for f in features if f["properties"]["area_shape"])
    print(
        f"\nSeverity: {dict(sev)}. With area shape: {shaped}, without: {len(features) - shaped}."
    )
    print("\n#### Failed feeds")
    for item in status["failed"]:
        error = item["error"][:150].replace("`", "'")
        print(f"- {item['source_id']}: `{error}`")
    print("\n#### Feeds with unreadable alert files")
    worst = sorted(status["sources"], key=lambda s: -s.get("unreadable", 0))
    for s in [s for s in worst if s.get("unreadable")][:10]:
        example = s.get("unreadable_example", "")[:200].replace("`", "'")
        print(f"- {s['source_id']}: {s['unreadable']} (`{example}`)")
    print("\n#### QA sample (one alert per country)")
    seen = set()
    for f in features:
        p = f["properties"]
        if p["country_code"] in seen:
            continue
        seen.add(p["country_code"])
        line = (
            f"{p['country']} | {p['authority']} | {p['event']} | {p['severity']}/"
            f"{p['urgency']}/{p['certainty']} | sent {p['sent']} | expires "
            f"{p['expires']} | shape {p['area_shape']} | {p['link']}"
        )
        print("- `" + line.replace("`", "'") + "`")
        if len(seen) == 10:
            break


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "_site/data")
