"""QA: a stale glide.json in the people-data artifact is dropped unless GLIDE is on."""

import os
import stat
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "get-people-data.sh"

FAKE_GH = """#!/bin/bash
if [ "$1" = "api" ]; then echo 123; exit 0; fi
if [ "$1" = "run" ]; then
  while [ $# -gt 0 ]; do [ "$1" = "--dir" ] && d="$2"; shift; done
  echo '{}' > "$d/glide.json"; echo '{}' > "$d/idmc.json"; exit 0
fi
exit 1
"""


def run(tmp_path, glide_enabled):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    gh = bindir / "gh"
    gh.write_text(FAKE_GH)
    gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
    env = {
        "PATH": f"{bindir}:{os.environ['PATH']}",
        "GITHUB_REPOSITORY": "o/r",
        "GH_TOKEN": "x",
    }
    if glide_enabled is not None:
        env["GLIDE_ENABLED"] = glide_enabled
    site = tmp_path / "site"
    subprocess.run(["bash", str(SCRIPT), str(site)], env=env, check=True)
    return site / "data" / "people"


@pytest.mark.parametrize("value", [None, "", "false", "TRUE", "1"])
def test_stale_glide_removed_unless_true(tmp_path, value):
    out = run(tmp_path, value)
    assert not (out / "glide.json").exists()
    assert (out / "idmc.json").exists()


def test_glide_kept_when_enabled(tmp_path):
    out = run(tmp_path, "true")
    assert (out / "glide.json").exists()
