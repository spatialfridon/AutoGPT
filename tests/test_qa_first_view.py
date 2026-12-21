"""QA for PR #71: first-view measurement script and doc. No browser, no network."""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "measure-first-view.js"
DOC = ROOT / "docs" / "ops" / "first-view.md"
NODE = shutil.which("node")


@pytest.fixture(scope="module")
def js():
    return SCRIPT.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def doc():
    return DOC.read_text(encoding="utf-8")


# AC1: script exists, is runnable, takes dir and runs
def test_script_exists_and_executable():
    assert SCRIPT.is_file()
    assert os.access(SCRIPT, os.X_OK)


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_script_syntax_valid():
    r = subprocess.run([NODE, "--check", str(SCRIPT)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_script_usage_and_args(js):
    assert "process.argv[2]" in js and "process.argv[3]" in js
    assert "usage:" in js
    assert "process.exit(2)" in js


def test_script_emulates_slow_4g_phone_cpu_4x(js):
    assert "width: 390" in js and "height: 844" in js
    assert "isMobile: true" in js
    assert re.search(r"setCPUThrottlingRate.*rate:\s*4\b", js)
    assert re.search(r"KB_PER_S\s*=\s*200", js)  # 1.6 Mbit/s


def test_script_serves_locally_and_waits_for_server(js):
    assert "http.server" in js and "127.0.0.1" in js
    assert "waitForServer" in js
    assert "server.kill()" in js


def test_script_prints_per_run_and_median(js):
    assert "run ${i + 1}" in js
    assert "median" in js


def test_script_waits_for_main_card_number(js):
    assert "main-card" in js and "aria-busy" in js


def test_script_warns_on_unknown_files(js):
    assert "no live size for" in js


# AC2: doc content
def test_doc_explains_emulation(doc):
    for needle in ("390 x 844", "4x", "1.6 Mbit/s", "150 ms", "measure-first-view.js"):
        assert needle in doc, needle


def test_doc_records_before_and_after(doc):
    assert "15.7 s" in doc
    assert "2.3" in doc and "2.7 s" in doc


def test_doc_gives_install_and_dependency(doc):
    assert "npx playwright install chromium" in doc
    assert "phone-speed" in doc


def test_doc_and_script_agree_on_port(js, doc):
    assert "8799" in js and "8799" in doc


# Edge case: no directory given
@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_script_without_args_fails_cleanly(tmp_path):
    # Exits 2 (usage), or 1 if playwright is not installed; never hangs.
    r = subprocess.run(
        [NODE, str(SCRIPT)], capture_output=True, text=True, timeout=30, cwd=tmp_path
    )
    assert r.returncode in (1, 2)
