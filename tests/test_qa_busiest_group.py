"""QA for the busiest-group pull request (#70). No browser, no network."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[1] / "site"
JS = (SITE / "app.js").read_text(encoding="utf-8")
TOKENS = (SITE / "tokens.css").read_text(encoding="utf-8")


def fn(name):
    start = JS.index(f"  function {name}(")
    return JS[start : JS.index("\n  }\n", start) + 5]


def busiest(totals, available=None):
    """Run the real busiestGroup() with stubbed counts and availability."""
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    available = available or {g: True for g in totals}
    code = (
        'var PEOPLE=["in_need","ipc3","displaced"];'
        f"var T={json.dumps(totals)},A={json.dumps(available)};"
        "function groupAvailable(g){return !!A[g];}"
        "function cardCounts(g){return {total:T[g]||0};}"
        + fn("busiestGroup")
        + "console.log(JSON.stringify(busiestGroup()));"
    )
    r = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


# AC1 ---------------------------------------------------------------------------


def test_ac1_largest_total_wins():
    assert busiest({"in_need": 0, "ipc3": 5, "displaced": 900}) == "displaced"
    assert busiest({"in_need": 10, "ipc3": 500, "displaced": 20}) == "ipc3"


def test_ac1_all_zero_is_people_in_need():
    assert busiest({"in_need": 0, "ipc3": 0, "displaced": 0}) == "in_need"


def test_ac1_unavailable_group_is_skipped():
    totals = {"in_need": 1, "ipc3": 99999, "displaced": 5}
    avail = {"in_need": True, "ipc3": False, "displaced": True}
    assert busiest(totals, avail) == "displaced"


def test_ac1_in_need_unavailable_all_zero_uses_first_available():
    totals = {"in_need": 0, "ipc3": 0, "displaced": 0}
    avail = {"in_need": False, "ipc3": True, "displaced": True}
    assert busiest(totals, avail) == "ipc3"


def test_ac1_tie_keeps_earlier_group():
    assert busiest({"in_need": 7, "ipc3": 7, "displaced": 7}) == "in_need"


def test_ac1_applied_once_when_figures_load():
    assert len(re.findall(r"busiestGroup\(\)", JS)) == 2  # definition + one call
    assert "state.group = busiestGroup()" in JS


# AC2 ---------------------------------------------------------------------------


def test_ac2_shared_valid_group_is_not_overridden():
    assert re.search(
        r"if \(!state\.groupPicked && !sharedGroup\) state\.group = busiestGroup\(\)",
        JS,
    )
    assert "PEOPLE.indexOf(state.share.g) >= 0 && groupAvailable(state.share.g)" in JS


def test_ac2_shared_group_applied_by_share_view():
    assert "if (sh.g) setGroup(sh.g);" in JS


def test_ac2_visitor_pick_wins():
    assert JS.count("state.groupPicked = true") >= 2


# Also in this PR: per-group colours -----------------------------------------------


@pytest.mark.parametrize("g", ["in_need", "ipc3", "displaced"])
def test_group_colour_tokens_exist(g):
    for i in range(1, 5):
        assert re.search(rf"--people-{g}-fill-{i}:\s*(#|var\()", TOKENS)


def test_group_colours_differ():
    pat = r"--people-%s-fill-3:\s*(#[0-9a-fA-F]+)"
    cols = [re.search(pat % g, TOKENS).group(1) for g in ("ipc3", "displaced")]
    assert cols[0] != cols[1]


def test_group_colour_used_with_fallback():
    assert '"--people-" + g + "-fill-" + i' in JS
    assert 'token("--people-fill-" + i)' in JS
