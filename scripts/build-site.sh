#!/usr/bin/env bash
# Build the static site: copy the page and fetch fresh alert data.
# Usage: scripts/build-site.sh [output-dir] [extra cap_alerts.fetch arguments]
# Example (with a local source list): scripts/build-site.sh _site --sources sources.json
# The output folder is created if needed; files in it are overwritten.
set -euo pipefail
cd "$(dirname "$0")/.."
out="${1:-_site}"
shift || true
mkdir -p "$out"
cp -R site/. "$out/"
python -m cap_alerts.fetch --out "$out/data" "$@"
# The fetcher must always produce both files, even when every feed failed.
test -s "$out/data/alerts.geojson"
test -s "$out/data/status.json"
echo "Site built in $out"
