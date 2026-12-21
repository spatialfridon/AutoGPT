#!/usr/bin/env bash
# Copy the newest weekly people data (artifact "people-data" from the
# people-data workflow) into <site>/data/people/. Never fails the build: when
# there is no successful run yet, the site is built without people data and
# status.json says so.
# GLIDE is switched off unless GLIDE_ENABLED is "true": a glide.json left in an
# older artifact is then removed, so no GLIDE data is published.
# Usage: scripts/get-people-data.sh <site-dir>
#   (needs GH_TOKEN, GITHUB_REPOSITORY; optional GLIDE_ENABLED)
set -uo pipefail
dest="${1:?site folder}/data/people"
run_id=$(gh api "repos/$GITHUB_REPOSITORY/actions/workflows/people-data.yml/runs?status=success&per_page=1" \
  --jq '.workflow_runs[0].id // empty' 2>/dev/null)
if [ -z "$run_id" ]; then
  echo "No people data yet (no successful people-data run)."
  exit 0
fi
mkdir -p "$dest"
if gh run download "$run_id" --repo "$GITHUB_REPOSITORY" --name people-data --dir "$dest"; then
  if [ "${GLIDE_ENABLED:-}" != "true" ] && [ -e "$dest/glide.json" ]; then
    rm -f "$dest/glide.json"
    echo "GLIDE is switched off (GLIDE_ENABLED is not true); removed glide.json."
  fi
  echo "People data from run $run_id: $(ls "$dest" | wc -l) files"
else
  echo "Could not download people data from run $run_id; building without it."
  rm -rf "$dest"
fi
exit 0
