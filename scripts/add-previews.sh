#!/usr/bin/env bash
# Add a preview of every open pull request to the built site, under
# <site>/preview/pr-<number>/. Used by the pages workflow on master only.
#
# For each open pull request from this repository (not from forks) whose author
# is the owner, a member or a collaborator, it downloads
# the "preview-site" artifact of the newest successful pages run on that pull
# request's branch, built from this repository (a fork with the same branch name
# never matches), preferring the run of the current head commit. Nothing from
# the pull request is run: the files are only
# copied, then marked as a preview (noindex, banner) by mark-preview.py.
#
# Usage: scripts/add-previews.sh <site-dir>
# Needs: GH_TOKEN (actions: read, pull-requests: read), GITHUB_REPOSITORY.
# Writes "previews=<numbers>" to $GITHUB_OUTPUT when it is set.
set -euo pipefail
cd "$(dirname "$0")/.."
site="${1:?usage: add-previews.sh <site-dir>}"
repo="${GITHUB_REPOSITORY:?GITHUB_REPOSITORY is not set}"
added=()
prs=$(gh api "repos/$repo/pulls?state=open&per_page=100" \
  --jq ".[] | select(.head.repo.full_name == \"$repo\")
         | select(.author_association | IN(\"OWNER\", \"MEMBER\", \"COLLABORATOR\"))
         | \"\(.number) \(.head.ref) \(.head.sha)\"")
while read -r num branch head; do
  [ -n "${num:-}" ] || continue
  run=$(gh api -X GET "repos/$repo/actions/workflows/pages.yml/runs" \
    -f event=pull_request -f status=success -f branch="$branch" -f per_page=30 \
    --jq "[.workflow_runs[] | select(.head_repository.full_name == \"$repo\")]
          | (map(select(.head_sha == \"$head\")) + .) | first
          | select(.) | \"\(.id) \(.head_sha)\"")
  read -r run sha <<<"${run:-}"
  if [ -z "$run" ]; then
    echo "PR $num: no successful preview build yet"
    continue
  fi
  dir="$site/preview/pr-$num"
  rm -rf "$dir"
  mkdir -p "$dir"
  if gh run download "$run" -R "$repo" -n preview-site -D "$dir"; then
    python3 scripts/mark-preview.py "$dir" "$num"
    added+=("$num")
    if [ "$sha" = "$head" ]; then
      echo "PR $num: preview from run $run (head $sha)"
    else
      echo "PR $num: preview from run $run ($sha; newest head $head not built yet)"
    fi
  else
    rm -rf "$dir"
    echo "PR $num: preview artifact of run $run not available"
  fi
done <<<"$prs"
if [ -n "${GITHUB_OUTPUT:-}" ]; then
  echo "previews=${added[*]:-}" >>"$GITHUB_OUTPUT"
fi
echo "Previews added: ${added[*]:-none}"
