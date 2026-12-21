"""QA for AGPT-106: credits on the About page, Zarzari name everywhere, README for copiers."""

import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
ABOUT = (SITE / "about.html").read_text(encoding="utf-8")
INDEX = (SITE / "index.html").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")

# Sources marked "Use" in docs/research/data-sources.md that the product fetches.
USED = {
    "cap": ("Official", "alert-hub.org"),
    "gdacs": ("Automatic", "gdacs.org/About/termofuse"),
    "usgs": ("Automatic", "usgs.gov/information-policies"),
    "eonet": ("unofficial", "eonet.gsfc.nasa.gov"),
    "flood": ("Model", "open-meteo.com"),
    "hapi": ("Automatic", "hdx-terms-of-service/hapi-terms-of-service"),
    "idmc": ("Automatic", "internal-displacement.org/terms-of-use"),
    "basemap": ("Base map", "openstreetmap.org/copyright"),
    "naturalearth": ("Borders", "naturalearthdata.com/about/terms-of-use"),
}


def _entry(key):
    m = re.search(r'<li class="credit" data-source="%s">(.*?)</li>' % key, ABOUT, re.S)
    assert m, key
    return m.group(1)


class _Visible(HTMLParser):
    """Collects visible text plus user-visible attributes."""

    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        for k, v in attrs:
            if k in ("alt", "title", "aria-label", "placeholder") and v:
                self.parts.append(v)
            if tag == "meta" and k == "content" and v:
                self.parts.append(v)

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def _visible(html):
    p = _Visible()
    p.feed(html)
    return " ".join(p.parts)


# AC1 ---------------------------------------------------------------
def test_credits_section_exists():
    assert "Sources and credits" in ABOUT
    assert 'id="credits-title"' in ABOUT


def test_every_used_source_has_entry_with_type_credit_terms_link():
    for key, (tag, link) in USED.items():
        e = _entry(key)
        assert 'class="type-tag' in e and tag in e, key
        assert 'class="credit-line"' in e, key
        assert re.search(r'<a href="https://[^"]*%s' % re.escape(link), e), key
        assert "<dt>Provides</dt>" in e and "<dt>Updated</dt>" in e, key


def test_required_credit_texts():
    assert "Weather data by Open-Meteo.com" in _entry("flood")
    assert "CC BY 4.0" in _entry("flood") and "GloFAS" in _entry("flood")
    assert "CC BY-IGO" in _entry("hapi")
    assert "not an official source" in _entry("eonet")
    assert "USGS" in _entry("usgs") and "Public domain" in _entry("usgs")
    assert "not reviewed by experts" in _entry("gdacs")
    assert "OpenStreetMap contributors" in _entry("basemap")
    assert "Natural Earth" in _entry("naturalearth")
    assert "IDMC" in _entry("idmc")
    assert "issuing authority" in _entry("cap")


def test_no_source_credited_that_is_switched_off_or_unused():
    section = ABOUT[ABOUT.index("credits-title") : ABOUT.index("feeds-title")]
    assert "GLIDE" not in section
    assert "ReliefWeb" not in section


def test_each_source_credited_once():
    for key in USED:
        assert ABOUT.count('data-source="%s"' % key) == 1
    assert ABOUT.count("Natural Earth terms of use") == 1


# AC2 ---------------------------------------------------------------
def test_pages_have_name_logo_favicon_title_og():
    for name, html in (("index", INDEX), ("about", ABOUT)):
        assert re.search(r"<title>[^<]*Zarzari", html), name
        assert re.search(r'og:title" content="[^"]*Zarzari', html), name
        assert re.search(r'og:image" content="https://[^"]+\.png"', html), name
        assert 'rel="icon" href="favicon.svg"' in html, name
        assert re.search(r'<img src="assets/brand/capf-logo.svg" alt="Zarzari"', html)
    assert (SITE / "favicon.svg").exists()
    assert (SITE / "assets/brand/capf-logo.svg").exists()
    assert (SITE / "assets/brand/social-card.png").exists()


def test_no_visible_capf_in_html():
    for name, html in (("index", INDEX), ("about", ABOUT)):
        assert "capf" not in _visible(html).lower(), name


def test_no_visible_capf_in_js_and_readme():
    allowed = re.compile(r"CAPF_CONFIG|capf-legend|capf-[a-z-]+\.(svg|md)", re.I)
    for name in ("app.js", "about.js"):
        text = (SITE / name).read_text(encoding="utf-8")
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        text = re.sub(r"(?m)^\s*//.*$", "", text)
        assert "capf" not in allowed.sub("", text).lower(), name
    assert "capf" not in README.lower()


# AC3 ---------------------------------------------------------------
def _section(title):
    m = re.search(r"(?ms)^## %s\n(.*?)(?=^## |\Z)" % re.escape(title), README)
    assert m, title
    return m.group(1)


def test_readme_sections_present():
    for t in (
        "What it is",
        "How it works",
        "Run it locally",
        "Copy and publish on your own GitHub Pages",
        "Optional secrets",
        "Sources and terms",
        "Limits",
    ):
        assert _section(t).strip(), t


def test_readme_opening_uses_trust_line():
    flat = " ".join(README.split())
    assert (
        "Zarzari combines official warnings with automatic and model-based "
        "signals. Every item shows its source. Always check the official "
        "source before acting." in flat
    )
    assert README.index("combines official warnings") < README.index("## What it is")


def test_readme_secrets_named_with_effect():
    s = _section("Optional secrets")
    for secret in ("HAPI_APP_IDENTIFIER", "FIRMS_MAP_KEY", "GOOGLE_FLOOD_API_KEY"):
        rows = [ln for ln in s.splitlines() if ln.startswith("| `%s`" % secret)]
        assert len(rows) == 1, secret
        cells = [c.strip() for c in rows[0].strip("|").split("|")]
        assert len(cells) == 3 and len(cells[2]) > 20, secret


def test_readme_run_locally_and_publish_steps():
    assert "./run-tests.sh" in _section("Run it locally")
    assert "site/" in _section("Run it locally")
    assert "Pages" in _section("Copy and publish on your own GitHub Pages")


def test_readme_has_no_secret_values():
    pattern = r"(?i)(key|token|identifier)\s*[:=]\s*[A-Za-z0-9]{24,}"
    assert not re.search(pattern, README)
