"""Pull request previews are marked so they are never taken for the live site."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "mark_preview", ROOT / "scripts/mark-preview.py"
)
mark_preview = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mark_preview)

PAGE = "<!doctype html><html><head><title>Zarzari</title></head><body class=x><p>Hi</p></body></html>"


def test_adds_noindex_and_banner():
    out = mark_preview.mark_html(PAGE, 31)
    assert '<head><meta name="robots" content="noindex">' in out
    assert "Preview of pull request #31. Not the live Zarzari site." in out
    assert out.index("capf-preview-banner") > out.index("<body class=x>")


def test_marking_twice_changes_nothing():
    once = mark_preview.mark_html(PAGE, 7)
    assert mark_preview.mark_html(once, 7) == once


def test_marks_every_page_in_folder(tmp_path):
    (tmp_path / "about.html").write_text(PAGE, encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "index.html").write_text(PAGE, encoding="utf-8")
    (tmp_path / "app.js").write_text("<body>", encoding="utf-8")
    assert mark_preview.main(["x", str(tmp_path), "5"]) == 0
    for page in ("about.html", "sub/index.html"):
        assert "noindex" in (tmp_path / page).read_text(encoding="utf-8")
    assert (tmp_path / "app.js").read_text(encoding="utf-8") == "<body>"
