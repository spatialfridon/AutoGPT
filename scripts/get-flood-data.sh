#!/usr/bin/env bash
# Copy the newest river flood signals (artifact "flood-data" from the
# flood-data workflow, twice a day) into <site>/data/: flood_signals.json,
# flood_status.json and flood_points.json (the river points with their
# thresholds). Never fails the build: without a successful run the site is
# built without flood signals and status.json says so.
# Usage: scripts/get-flood-data.sh <site-dir>   (needs GH_TOKEN, GITHUB_REPOSITORY)
set -euo pipefail
dest="${1:?site folder}/data"
run_id=$(gh api "repos/$GITHUB_REPOSITORY/actions/workflows/flood-data.yml/runs?status=success&per_page=1" \
  --jq '.workflow_runs[0].id // empty' 2>/dev/null || true)
if [ -z "$run_id" ]; then
  echo "No flood data yet (no successful flood-data run)."
  exit 0
fi
tmp=$(mktemp -d)
if gh run download "$run_id" --repo "$GITHUB_REPOSITORY" --name flood-data --dir "$tmp"; then
  mkdir -p "$dest"
  for f in flood_signals.json flood_status.json flood_points.json; do
    [ -e "$tmp/$f" ] && cp "$tmp/$f" "$dest/$f"
  done
  echo "Flood data from run $run_id"
else
  echo "Could not download flood data from run $run_id; building without it."
fi
rm -rf "$tmp"
exit 0
