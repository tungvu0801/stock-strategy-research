"""Train 1 (AO lane): static checks of the Market Scanner V1 frontend files (AC-3, AC-7 of TRAIN1_TASK.md; contract 8 and 9).

These tests only READ files of this repository (no browser, no process, no network, no write). They are written before
frontend/scanner_view.js, frontend/scanner_view.css and the index.html edit exist: until then they fail (red run).

Checked:
  * scanner_view.js and scanner_view.css exist; scanner_view.js exports window.ScannerView and renders by text only
    (createElement and textContent; none of innerHTML, outerHTML, insertAdjacentHTML, document.write or eval);
  * the only network use is fetch() to the two GET paths of the contract: no other API path, no other method, no
    XMLHttpRequest, WebSocket, EventSource, sendBeacon or dynamic import, and no timer (no polling);
  * frontend/index.html differs from the base by exactly the four inserted lines of contract section 9, each at its
    declared place and character for character; without them the file equals the base byte for byte (sha256);
  * command_center.js, app.js and style.css equal the base byte for byte (sha256 of BASE_T1 94959f68).
"""
import hashlib
import re
from pathlib import Path

import pytest

from test_workspace_28d import FRONT

FRONT = Path(FRONT)
JS = FRONT / "scanner_view.js"
CSS = FRONT / "scanner_view.css"
INDEX = FRONT / "index.html"

# sha256 of the files at BASE_T1 = 94959f681a44e465c7a4175fb42419504a26928f
BASE_SHA256 = {
    "index.html": "3d26f6e8daace2f57d2adc2441d0b7fee126807d2ed23a82ae7df2537665c9eb",
    "command_center.js": "b5b5c4800392041a20e46b669a6708cd4fa484e57cab98ed88505329e093cf2c",
    "app.js": "ab59a29ad88ceeacece6a760bef2eb807d6547a82c534d0b682de80071a0638a",
    "style.css": "b28083d9153366658b9d59c59142bdd525a1d33c9843fbc9ce9789c2e40e771e",
}

PATHS = {"/api/scanner-feed/latest", "/api/scanner-feed/watchlist", "/api/scanner-feed/history"}   # Train 2 (D-T2-5 r2): the Train 2 path set

LINK_BEFORE = '<link rel="stylesheet" href="saved_scans.css" />'
LINK_NEW = '<link rel="stylesheet" href="scanner_view.css" />'
BUTTON_NEW = '  <button class="tab-btn" data-tab="scanner">Scanner</button>'
SECTION_NEW = '  <section id="tab-scanner" class="tab-panel"></section>'
SECTION_AFTER = '  <section id="tab-settings" class="tab-panel">'
SCRIPT_BEFORE = '<script src="saved_scans.js"></script>'
SCRIPT_NEW = '<script src="scanner_view.js"></script>'
# Train 2 (D-T2-5 r2): the second declared four-line edit, checked line by line in test_t2_dq_view_static.py
DQ_LINK_NEW = '<link rel="stylesheet" href="data_quality_view.css" />'
DQ_BUTTON_NEW = '  <button class="tab-btn" data-tab="dataquality">Data Quality</button>'
DQ_SECTION_NEW = '  <section id="tab-dataquality" class="tab-panel"></section>'
DQ_SCRIPT_NEW = '<script src="data_quality_view.js"></script>'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def js_code():
    """scanner_view.js without comments, so that a word in a comment is not taken for code."""
    assert JS.is_file(), "frontend/scanner_view.js does not exist"
    text = JS.read_text(encoding="utf-8")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)^\s*//.*$", "", text)


# ---- scanner_view.js / .css ------------------------------------------------------------------------------------------

def test_the_view_script_and_stylesheet_exist():
    assert JS.is_file(), "frontend/scanner_view.js does not exist"
    assert CSS.is_file(), "frontend/scanner_view.css does not exist"


def test_the_script_exports_the_pure_render_api():
    code = js_code()
    assert re.search(r"window\.ScannerView\s*=", code), "window.ScannerView is not assigned"
    assert re.search(r"\brender\s*(:|\()", code), "no render function is defined"


def test_the_script_renders_by_text_only():
    code = js_code()
    assert "createElement" in code and "textContent" in code
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "document.writeln"):
        assert sink not in code, f"forbidden sink {sink}"
    assert not re.search(r"\beval\s*\(", code), "eval is forbidden"
    assert not re.search(r"\bnew\s+Function\b|\bFunction\s*\(", code), "Function constructor is forbidden"
    assert "srcdoc" not in code and "DOMParser" not in code and "createContextualFragment" not in code


def test_the_only_network_use_is_fetch_get_of_the_two_contract_paths():
    code = js_code()
    calls = re.findall(r"\bfetch\s*\(", code)
    assert calls, "the script does not fetch the two endpoints"
    api_literals = set(re.findall(r"""['"`](/api/[^'"`]*)['"`]""", code))
    assert api_literals == PATHS, f"API paths used: {sorted(api_literals)}"
    for other in ("XMLHttpRequest", "WebSocket", "EventSource", "sendBeacon", "importScripts"):
        assert other not in code, f"forbidden network API {other}"
    assert not re.search(r"\bimport\s*\(", code), "dynamic import is forbidden"
    assert not re.search(r"""method\s*:\s*['"`](?!GET['"`])""", code, flags=re.I), "only GET is allowed"
    assert not re.search(r"\bbody\s*:", code), "a GET fetch carries no body"
    assert not re.search(r"https?://", code), "no absolute URL"


def test_every_fetch_target_is_one_of_the_two_paths_whatever_it_starts_with():
    """UI-1: the check above sees only literals that begin with /api/; this one reads every fetch( argument."""
    code = js_code()
    arg_rx = re.compile(r"\bfetch\s*\(\s*([^,)]*)")
    args = [m.group(1).strip() for m in arg_rx.finditer(code)]
    assert args, "the script does not fetch the two endpoints"
    for arg in args:
        literal = re.fullmatch(r"""(['"`])(.*)\1""", arg)
        if literal:
            assert literal.group(2) in PATHS, f"fetch target {arg} is not one of the two paths"
            continue
        assert re.fullmatch(r"[A-Za-z_$][\w$]*(\.[A-Za-z_$][\w$]*)*", arg), f"fetch target {arg!r} is not a literal or a plain name"
        name = re.escape(arg.split(".")[-1])
        values = re.findall(rf"""\b{name}\b\s*[:=]\s*(['"`])([^'"`]*)\1""", code)
        assert values, f"fetch target {arg!r} is not defined as a string literal"
        for _, value in values:
            assert value in PATHS, f"{arg} is defined as {value!r}, not one of the two paths"
    for literal in re.findall(r"""['"`]([^'"`\s]*(?:\.json|\.html|\.php|https?:)[^'"`\s]*)['"`]""", code):
        raise AssertionError(f"a URL-like literal {literal!r} is outside the two paths")


def test_the_script_has_no_timer_and_so_no_polling():
    code = js_code()
    for timer in ("setInterval", "setTimeout", "requestAnimationFrame", "requestIdleCallback"):
        assert timer not in code, f"{timer} is a timer: the view must not poll"


# ---- index.html: exactly four inserted lines -------------------------------------------------------------------------

def test_index_html_has_exactly_the_four_declared_lines_and_nothing_else_changed():
    lines = INDEX.read_text(encoding="utf-8").splitlines(keepends=True)
    plain = [x.rstrip("\r\n") for x in lines]

    def only(text):
        hits = [i for i, x in enumerate(plain) if x == text]
        assert len(hits) == 1, f"expected exactly one line {text!r}, found {len(hits)}"
        return hits[0]

    link, button, section, script = only(LINK_NEW), only(BUTTON_NEW), only(SECTION_NEW), only(SCRIPT_NEW)
    assert plain[link - 1] == LINK_BEFORE, "the stylesheet link must follow the saved_scans.css link directly"
    assert 'data-tab="watchlist"' in plain[button - 1], "the Scanner tab button must follow the Watchlist tab button"
    assert plain[section + 1] == DQ_SECTION_NEW and plain[section + 2] == SECTION_AFTER, \
        "the scanner section must stand directly before the data quality section, then the settings section"
    assert plain[script - 1] == SCRIPT_BEFORE, "the script tag must follow the saved_scans.js script directly"
    dq = {only(DQ_LINK_NEW), only(DQ_BUTTON_NEW), only(DQ_SECTION_NEW), only(DQ_SCRIPT_NEW)}
    inserted = {link, button, section, script} | dq
    rest = "".join(x for i, x in enumerate(lines) if i not in inserted)
    assert hashlib.sha256(rest.encode("utf-8")).hexdigest() == BASE_SHA256["index.html"], \
        "index.html differs from the base in more than the four declared lines"


# ---- the frontend files that must stay byte-unchanged ----------------------------------------------------------------

@pytest.mark.parametrize("name", ["command_center.js", "app.js", "style.css"])
def test_frontend_file_is_byte_unchanged_against_the_base(name):
    assert sha(FRONT / name) == BASE_SHA256[name]
