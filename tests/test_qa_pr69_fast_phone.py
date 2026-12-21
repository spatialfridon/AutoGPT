"""QA for PR #69 (cards load first). Static checks, no browser, no network."""

import re
from pathlib import Path

SITE = Path(__file__).resolve().parents[1] / "site"
HTML = (SITE / "index.html").read_text(encoding="utf-8")
JS = (SITE / "app.js").read_text(encoding="utf-8")


def fn(name):
    start = JS.index(f"  function {name}(")
    return JS[start : JS.index("\n  }\n", start) + 5]


def test_ac1_sources_start_before_alert_file():
    body = fn("load")
    assert body.index("loadSources()") < body.index("loadData()")


def test_ac1_cards_do_not_wait_for_alerts_or_boundaries():
    body = fn("loadSources")
    assert "loadData" not in body and "loadBoundaries" not in body
    assert "alerts.geojson" not in body and "areas.geojson" not in body
    assert "renderCards();" in body
    assert "state.sourcesReady = true" in body


def test_ac2_late_alerts_apply_cap_outlines_share_view():
    body = fn("sourcesAfterAlerts")
    for call in ("renderSources()", "drawSources()", "applyShareView()"):
        assert call in body
    assert "capTick()" in body
    assert "sourcesAfterAlerts();" in fn("load")
    assert "if (state.ready) sourcesAfterAlerts();" in fn("loadSources")


def test_ac2_ticks_kept_when_alerts_arrive():
    body = fn("sourcesAfterAlerts")
    assert "initialTicks()" not in body
    assert "state.sources = " not in body
    assert "if (!capWas && state.sourceInfo.cap.available) capTick();" in body


def test_ac2_before_ready_is_noop():
    assert "if (!state.ready) return;" in fn("sourcesAfterAlerts")


def test_ac3_situation_requested_once():
    assert re.search(
        r'<link rel="preload" href="data/situation.json" as="fetch" crossorigin',
        HTML,
    )
    assert JS.count('"data/situation.json"') == 1
    assert 'getJson("data/situation.json", "default")' in JS
    assert 'cacheMode || "no-cache"' in JS
    assert "if (state.sourcesLoading) return state.sourcesLoading;" in fn(
        "loadSources"
    )


def test_ac3_retry_does_not_double_request_figures():
    assert "loadSources();" in fn("load")


def test_failed_figures_allow_retry():
    assert "state.sourcesLoading = null;" in fn("loadSources")
