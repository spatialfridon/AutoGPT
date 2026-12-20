"""AGPT-72: the build versions the page's own .css and .js links."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "stamp_assets", ROOT / "scripts" / "stamp-assets.py"
)
stamp_assets = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stamp_assets)


def test_local_css_and_js_links_get_the_version():
    html = (
        '<link href="style.css"><link href="vendor/maplibre/maplibre-gl.css">'
        '<script src="app.js"></script><script src="vendor/maplibre/maplibre-gl.js">'
    )
    out = stamp_assets.stamp(html, "abc1234")
    assert 'href="style.css?v=abc1234"' in out
    assert 'href="vendor/maplibre/maplibre-gl.css?v=abc1234"' in out
    assert 'src="app.js?v=abc1234"' in out
    assert 'src="vendor/maplibre/maplibre-gl.js?v=abc1234"' in out


def test_other_links_are_left_alone():
    html = (
        '<a href="about.html"></a><a href="https://x.org/a.js"></a>'
        '<use href="assets/icons/sprite.svg#i-bell"/><a href="#top"></a>'
    )
    assert stamp_assets.stamp(html, "abc1234") == html


def test_version_cannot_inject_markup():
    out = stamp_assets.stamp('<link href="style.css">', 'x"><script>')
    assert '"><script>' not in out


def test_every_page_link_is_stamped_in_the_built_copy_only(tmp_path):
    for page in ("index.html", "about.html"):
        (tmp_path / page).write_text((ROOT / "site" / page).read_text())
    stamp_assets.main(str(tmp_path), "abc1234")
    for page in ("index.html", "about.html"):
        built = (tmp_path / page).read_text()
        source = (ROOT / "site" / page).read_text()
        assert "?v=abc1234" in built
        assert "?v=" not in source
    assert "stamp-assets.py" in (ROOT / "scripts" / "build-site.sh").read_text()
