"""QA for AGPT-95: twice-daily flood-data workflow, pages step, ops docs."""

import os
import re
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WF = ROOT / ".github" / "workflows" / "flood-data.yml"
PAGES = ROOT / ".github" / "workflows" / "pages.yml"
SCRIPT = ROOT / "scripts" / "get-flood-data.sh"
DOC = ROOT / "docs" / "ops" / "DEPLOYMENT.md"


def load(p):
    d = yaml.safe_load(p.read_text())
    d["on"] = d.get("on", d.get(True))
    return d


def steps():
    return load(WF)["jobs"]["flood"]["steps"]


def step_text(s):
    return (s.get("run") or "") + str(s.get("with") or "")


def test_schedule_twice_daily_and_dispatch():
    on = load(WF)["on"]
    assert [c["cron"] for c in on["schedule"]] == ["41 5,17 * * *"]
    assert "workflow_dispatch" in on


def test_permissions_read_only_no_secrets_no_commits():
    d = load(WF)
    assert d["permissions"] == {"contents": "read", "actions": "read"}
    text = WF.read_text()
    assert "secrets." not in text
    assert "git push" not in text and "git commit" not in text


def test_step_order_and_commands():
    joined = "\n".join(step_text(s) for s in steps())
    i_thr = joined.index("cap_alerts.build_flood_points")
    i_fc = joined.index("cap_alerts.flood --")
    assert i_thr < i_fc
    assert "--budget 4000" in joined
    assert "--previous" in joined
    assert "--out flood" in joined


def test_threshold_step_does_not_stop_forecast():
    s = next(s for s in steps() if "build_flood_points" in step_text(s))
    assert s.get("continue-on-error") is True


def test_previous_download_failure_only_warns():
    s = next(s for s in steps() if "gh run download" in step_text(s))
    assert "::warning::" in s["run"]
    assert "|| echo" in s["run"]


def test_artifact_upload_name_files_retention():
    s = steps()[-1]
    assert s["uses"].startswith("actions/upload-artifact")
    assert s["with"]["name"] == "flood-data"
    assert s["with"]["retention-days"] == 30
    for f in ("flood_points.json", "flood_signals.json", "flood_status.json"):
        assert f in s["with"]["path"]


def test_pages_step_runs_flood_script_after_people():
    ss = load(PAGES)["jobs"]["build-site"]["steps"]
    texts = [s.get("run", "") for s in ss]
    ip = next(i for i, t in enumerate(texts) if "get-people-data.sh" in t)
    iff = next(i for i, t in enumerate(texts) if "get-flood-data.sh _site" in t)
    ib = next(i for i, t in enumerate(texts) if "build-site.sh" in t)
    assert ip < iff < ib
    assert ss[iff]["name"] == "Add the newest river flood signals"
    assert "GH_TOKEN" in ss[iff]["env"]


def test_script_executable_and_has_usage():
    assert os.access(SCRIPT, os.X_OK)
    text = SCRIPT.read_text()
    assert "Usage:" in text and "set -euo pipefail" in text


def run_script(tmp_path, body):
    b = tmp_path / "bin"
    b.mkdir()
    g = b / "gh"
    g.write_text("#!/usr/bin/env bash\n" + body)
    g.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{b}:{os.environ['PATH']}",
        "GITHUB_REPOSITORY": "o/r",
        "GH_TOKEN": "x",
    }
    site = tmp_path / "site"
    site.mkdir()
    r = subprocess.run(
        [str(SCRIPT), str(site)], env=env, capture_output=True, text=True
    )
    return r, site / "data"


API = 'if [ "$1" = api ]; then echo 123; exit 0; fi\n'
FIND_DIR = 'while [ $# -gt 0 ]; do [ "$1" = --dir ] && d=$2; shift; done\n'


def test_script_no_run_exits_zero(tmp_path):
    r, data = run_script(tmp_path, "exit 0\n")
    assert r.returncode == 0
    assert not (data / "flood_signals.json").exists()


def test_script_gh_api_error_exits_zero(tmp_path):
    r, _ = run_script(tmp_path, "exit 1\n")
    assert r.returncode == 0


def test_script_download_failure_exits_zero(tmp_path):
    r, data = run_script(tmp_path, API + "exit 1\n")
    assert r.returncode == 0
    assert not (data / "flood_signals.json").exists()


def test_script_copies_three_files(tmp_path):
    body = (
        API
        + FIND_DIR
        + 'for f in flood_signals flood_status flood_points; do '
        + 'echo "{}" > "$d/$f.json"; done\n'
    )
    r, data = run_script(tmp_path, body)
    assert r.returncode == 0
    for f in ("flood_signals", "flood_status", "flood_points"):
        assert (data / f"{f}.json").is_file()


def test_script_partial_artifact_still_succeeds(tmp_path):
    body = API + FIND_DIR + 'echo "{}" > "$d/flood_status.json"\n'
    r, data = run_script(tmp_path, body)
    assert r.returncode == 0
    assert (data / "flood_status.json").is_file()
    assert not (data / "flood_points.json").exists()


def test_script_requires_site_arg():
    r = subprocess.run([str(SCRIPT)], capture_output=True, text=True)
    assert r.returncode != 0


def test_docs_section_river_flood_signals():
    text = DOC.read_text()
    m = re.search(r"^#+\s*River flood signals", text, re.M)
    assert m
    section = text[m.end() :]
    assert "flood-data" in section
    assert "Open-Meteo" in section
