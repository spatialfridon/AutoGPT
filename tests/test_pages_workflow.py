"""AGPT-32 and AGPT-30: the Pages workflow builds on every PR and publishes master."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = yaml.safe_load((ROOT / ".github/workflows/pages.yml").read_text())
ON = WF.get("on", WF.get(True))


def test_runs_every_30_minutes():
    crons = [c["cron"] for c in ON["schedule"]]
    minutes = crons[0].split()[0].split(",")
    assert len(minutes) == 2 and abs(int(minutes[1]) - int(minutes[0])) == 30


def test_builds_every_pull_request_to_develop_and_master():
    assert set(ON["pull_request"]["branches"]) == {"develop", "master"}


def test_publishes_only_from_master():
    assert ON["push"]["branches"] == ["master"]
    deploy = WF["jobs"]["deploy"]
    assert "refs/heads/master" in deploy["if"]
    assert "pull_request" in deploy["if"]
    assert deploy["environment"]["name"] == "github-pages"
    assert deploy["permissions"] == {"pages": "write", "id-token": "write"}


def test_build_job_uses_build_script_and_uploads_site():
    steps = WF["jobs"]["build-site"]["steps"]
    runs = " ".join(s.get("run", "") for s in steps)
    assert "scripts/build-site.sh _site" in runs
    uses = [s.get("uses", "") for s in steps]
    assert any(u.startswith("actions/upload-pages-artifact") for u in uses)


def test_no_secrets_and_read_only_by_default():
    text = (ROOT / ".github/workflows/pages.yml").read_text()
    assert "secrets." not in text
    assert WF["permissions"] == {"contents": "read"}


def test_build_script_checks_outputs():
    script = (ROOT / "scripts/build-site.sh").read_text()
    assert script.startswith("#!/usr/bin/env bash")
    assert "set -euo pipefail" in script
    assert 'test -s "$out/data/alerts.geojson"' in script
    assert 'test -s "$out/data/status.json"' in script


def test_pull_requests_keep_their_site_as_preview_artifact():
    steps = WF["jobs"]["build-site"]["steps"]
    keep = next(s for s in steps if s.get("with", {}).get("name") == "preview-site")
    assert keep["uses"].startswith("actions/upload-artifact")
    assert "pull_request" in keep["if"]
    # Fork pull requests get no preview on the live site.
    assert "head.repo.full_name == github.repository" in keep["if"]


def test_master_publish_adds_previews_and_reruns_after_pr_builds():
    # pages.yml does not trigger on its own completion; pages-preview.yml
    # starts a master run after each successful same-repo pull request build.
    assert "workflow_run" not in ON
    trig = yaml.safe_load((ROOT / ".github/workflows/pages-preview.yml").read_text())
    trig_on = trig.get("on", trig.get(True))
    assert trig_on["workflow_run"]["workflows"] == ["pages"]
    job = trig["jobs"]["publish-previews"]
    assert "workflow_run.event == 'pull_request'" in job["if"]
    assert "conclusion == 'success'" in job["if"]
    assert "head_repository.full_name == github.repository" in job["if"]
    assert job["permissions"] == {"actions": "write"}
    run = " ".join(s.get("run", "") for s in job["steps"])
    assert "gh workflow run pages.yml --ref master" in run
    assert not any("checkout" in s.get("uses", "") for s in job["steps"])
    steps = WF["jobs"]["build-site"]["steps"]
    add = next(s for s in steps if s.get("id") == "previews")
    assert add["run"] == "scripts/add-previews.sh _site"
    assert "refs/heads/master" in add["if"] and "pull_request" in add["if"]
    perms = WF["jobs"]["build-site"]["permissions"]
    assert perms == {"contents": "read", "actions": "read", "pull-requests": "read"}


def test_preview_links_job_only_comments():
    job = WF["jobs"]["preview-links"]
    assert job["needs"] == ["build-site", "deploy"]
    assert job["permissions"] == {"issues": "write", "pull-requests": "write"}
    run = " ".join(s.get("run", "") for s in job["steps"])
    assert "capf-preview" in run and "/preview/pr-" in run
    assert not any("checkout" in s.get("uses", "") for s in job["steps"])


def test_add_previews_script_copies_only_and_skips_forks():
    script = (ROOT / "scripts/add-previews.sh").read_text()
    assert "set -euo pipefail" in script
    assert "head.repo.full_name" in script
    # Only trusted authors: a preview's scripts run on the live site's origin.
    assert 'IN(\\"OWNER\\", \\"MEMBER\\", \\"COLLABORATOR\\")' in script
    assert "gh run download" in script and "-n preview-site" in script
    assert "mark-preview.py" in script


def test_add_previews_uses_only_runs_built_from_this_repository():
    script = (ROOT / "scripts/add-previews.sh").read_text()
    # A fork PR with the same branch name must never supply the preview files.
    assert 'select(.head_repository.full_name == \\"$repo\\")' in script
    assert 'select(.head_sha == \\"$head\\")' in script
    assert "per_page=1 " not in script
