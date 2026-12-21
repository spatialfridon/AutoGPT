"""QA for AGPT-97: finished Zarzari screen design spec, mock-ups and tokens."""

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "docs/design/AGPT-97.md"
MOCK = ROOT / "docs/design/mockups/AGPT-97"
SYSTEM = ROOT / "docs/design/system.md"
TOKENS = ROOT / "site/tokens.css"
STYLE = ROOT / "site/style.css"
SPRITE = ROOT / "site/assets/icons/sprite.svg"
COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(")


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _section(title: str) -> str:
    return _read(SPEC).split(f"## {title}", 1)[1].split("\n## ", 1)[0]


# ---- Criterion 1: the spec covers everything -------------------------------


@pytest.mark.parametrize(
    "heading",
    [
        "Desktop",
        "Phone",
        "Cards",
        "Sources panel",
        "Map layers",
        "Place view",
        "Share button",
        "Screen states",
        "Copy",
    ],
)
def test_spec_has_section(heading):
    heads = re.findall(r"^#{2,3} (.+)$", _read(SPEC), re.M)
    assert any(h.startswith(heading) for h in heads), heading


@pytest.mark.parametrize("word", ["main card", "hazard card", "countries line"])
def test_spec_names_three_card_types(word):
    assert word in _read(SPEC).lower()


@pytest.mark.parametrize("state", ["loading", "zero", "no people data", "error"])
def test_spec_card_state_table_has_each_state(state):
    rows = [ln.lower() for ln in _read(SPEC).splitlines() if ln.startswith("| ")]
    assert any(r.startswith(f"| {state}") for r in rows), state


@pytest.mark.parametrize("kind", ["official", "automatic", "model"])
def test_spec_map_layer_style_per_source_type(kind):
    section = _section("Map layers").lower()
    assert kind in section
    assert "dash" in section or "dotted" in section


def test_spec_people_fill_described():
    section = _section("Map layers").lower()
    assert "people" in section and "fill" in section
    assert "no data" in section or "no figure" in section


def test_spec_exact_trust_sentence():
    sentence = (
        "Zarzari combines official warnings with automatic and model-based "
        "signals. Every item shows its source."
    )
    assert sentence in _read(SPEC)


@pytest.mark.parametrize(
    "text",
    [
        "Share this view",
        "Link copied.",
        "No overlap with the selected sources right now",
        "The figures could not be loaded.",
        "Try again",
        "Tick all sources",
    ],
)
def test_spec_copy_table_has_core_texts(text):
    assert text in _section("Copy")


def test_spec_no_forbidden_causal_words_in_copy_table():
    table = "\n".join(
        ln for ln in _section("Copy").splitlines() if ln.startswith("|")
    ).lower()
    for w in ["because of", "due to", "affected by"]:
        assert w not in table, w


def test_spec_official_alerts_only_mentioned_as_claim_to_replace():
    for i, line in enumerate(_read(SPEC).splitlines(), 1):
        if re.search(r"official alerts?\b", line, re.I):
            assert re.search(r"replace|old|claim", line, re.I) or "…" in line, i


# ---- Criterion 2: mock-ups -------------------------------------------------


@pytest.mark.parametrize(
    "name", ["screen.html", "cards.html", "mock97.css", "mock97.js"]
)
def test_mockup_files_exist(name):
    assert (MOCK / name).is_file()


@pytest.mark.parametrize(
    "view",
    [
        "hazard",
        "countries",
        "place",
        "share",
        "loading",
        "phone-collapsed",
        "phone-sources",
    ],
)
def test_screen_mockup_supports_documented_view(view):
    assert f'"{view}"' in _read(MOCK / "mock97.js")
    assert f"screen.html?view={view}" in _read(SPEC)


def test_mockups_cover_required_screens():
    html = _read(MOCK / "screen.html")
    js = _read(MOCK / "mock97.js")
    assert "sources-panel" in html + js
    cards = _read(MOCK / "cards.html")
    for state in ["skeleton", "is-nodata", "is-zero", "is-error"]:
        assert state in cards, state


@pytest.mark.parametrize("name", ["screen.html", "cards.html"])
def test_mockup_local_links_resolve(name):
    path = MOCK / name
    html = _read(path)
    base = (path.parent / re.search(r'<base href="([^"]+)"', html).group(1)).resolve()
    for ref in re.findall(r'(?:href|src)="([^"#:]+?)(?:#[^"]*)?"', html):
        if not ref.strip() or ref.startswith(("//", "mailto")):
            continue
        assert (base / ref).exists() or (path.parent / ref).exists(), ref


@pytest.mark.parametrize("name", ["screen.html", "cards.html", "mock97.js"])
def test_mockup_icons_exist_in_sprite(name):
    ids = set(re.findall(r'<symbol id="([^"]+)"', _read(SPRITE)))
    text = _read(MOCK / name)
    used = set(re.findall(r"sprite\.svg#([\w-]+)", text))
    used.discard("i-")  # JS prefix; the names come from the ICON map
    if name.endswith(".js"):
        icon_map = re.search(r"ICON = \{(.*?)\}", text, re.S).group(1)
        used |= {"i-" + n for n in re.findall(r':\s*"([\w-]+)"', icon_map)}
    assert not used - ids, used - ids


@pytest.mark.parametrize(
    "name", ["screen.html", "cards.html", "mock97.js", "mock97.css"]
)
def test_mockups_no_hard_coded_colours(name):
    assert not COLOUR.search(_read(MOCK / name))


@pytest.mark.parametrize("name", ["screen.html", "cards.html", "mock97.js"])
def test_mockups_no_network_or_old_claim(name):
    text = _read(MOCK / name)
    assert not re.search(r'(?:src|href)="https?://', text)
    assert "official alerts" not in text.lower()


@pytest.mark.parametrize(
    "cls", ["hazard-card", "main-card", "type-tag", "card-state", "skeleton"]
)
def test_mockup_classes_defined_in_style(cls):
    assert f".{cls}" in _read(STYLE)
    assert cls in _read(MOCK / "cards.html")


# ---- Criterion 3: tokens ---------------------------------------------------


def _token_names(css: str) -> set:
    return set(re.findall(r"(?:^|[{;])\s*(--[\w-]+)\s*:", css, re.M))


NEW_TOKENS = [
    "--people-fill-1",
    "--people-fill-2",
    "--people-fill-3",
    "--people-fill-4",
    "--map-people-fill-opacity",
    "--map-people-line",
    "--map-dash-official",
    "--map-dash-automatic",
    "--map-dash-model",
    "--tag-border-official",
    "--tag-border-automatic",
    "--tag-border-model",
    "--map-symbol-size",
    "--map-symbol-stroke",
    "--map-dim-opacity",
    "--color-skeleton",
    "--motion-skeleton",
    "--text-3xl",
    "--main-card-width",
    "--hazard-card-width",
    "--hazard-card-min-height",
    "--sources-panel-width",
    "--place-width",
    "--countries-pop-width",
    "--skeleton-line",
]


@pytest.mark.parametrize("token", NEW_TOKENS)
def test_new_token_defined_and_documented(token):
    assert token in _token_names(_read(TOKENS)), f"{token} missing in tokens.css"
    assert f"`{token}`" in _read(SYSTEM), f"{token} missing in system.md"


def test_documented_people_fill_values_match_tokens_css():
    css, doc = _read(TOKENS), _read(SYSTEM).lower()
    for i in range(1, 5):
        m = re.search(rf"--people-fill-{i}:\s*(#[0-9a-fA-F]{{6}})", css)
        assert m
        assert m.group(1).lower() in doc


def test_people_fill_steps_get_lighter():
    css = _read(TOKENS)
    lum = []
    for i in range(1, 5):
        h = re.search(rf"--people-fill-{i}:\s*#([0-9a-fA-F]{{6}})", css).group(1)
        r, g, b = (int(h[j : j + 2], 16) for j in (0, 2, 4))
        lum.append(0.2126 * r + 0.7152 * g + 0.0722 * b)
    assert lum == sorted(lum) and len(set(lum)) == 4


def test_phone_text_3xl_override():
    assert len(re.findall(r"--text-3xl\s*:", _read(TOKENS))) >= 2


def test_new_style_section_has_no_colour_literals():
    section = _read(STYLE).split("Finished screen (AGPT-97)", 1)[1]
    assert not COLOUR.search(section)


def test_new_style_section_uses_only_defined_tokens():
    defined = _token_names(_read(TOKENS)) | _token_names(_read(STYLE))
    section = _read(STYLE).split("Finished screen (AGPT-97)", 1)[1]
    used = set(re.findall(r"var\((--[\w-]+)", section))
    # --sources-top is set at runtime by app.js (documented in system.md)
    used.discard("--sources-top")
    assert "`--sources-top`" in _read(SYSTEM)
    assert not used - defined, used - defined


def test_sprite_licence_note_kept_and_symbols_unique():
    text = _read(SPRITE)
    assert "ISC" in text and "lucide" in text.lower()
    ids = re.findall(r'<symbol id="([^"]+)"', text)
    assert len(ids) == len(set(ids))
    for name in [
        "waves",
        "cloud-lightning",
        "flame",
        "activity",
        "thermometer-sun",
        "snowflake",
        "circle-dot",
        "share-2",
        "link",
    ]:
        assert f"i-{name}" in ids


def _current_branch():
    """Branch under test: the PR head in GitHub Actions, else the local branch."""
    import os

    branch = os.environ.get("GITHUB_HEAD_REF", "")
    if branch:
        return branch
    r = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    return r.stdout.strip() if r.returncode == 0 else ""


def test_design_pr_does_not_touch_app_code():
    # The file-scope check is true only for the design pull request it was
    # written for. Later branches legitimately change site/app.js and
    # site/index.html; the review agent checks their file scope.
    if _current_branch() != "AGPT-97-design":
        pytest.skip("scope check applies only to the AGPT-97 design branch")
    r = subprocess.run(
        ["git", "diff", "--name-only", "origin/develop...HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        pytest.skip("origin/develop is not available to diff against")
    out = r.stdout.split()
    for f in out:
        assert not f.startswith(("cap_alerts/", ".github/")), f
        if f.startswith("site/"):
            assert f.endswith((".css", ".svg")), f


# ---- Criterion 4: the suite is runnable -------------------------------------


def test_run_tests_script_exists():
    assert (ROOT / "run-tests.sh").is_file()
