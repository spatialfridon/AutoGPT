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
