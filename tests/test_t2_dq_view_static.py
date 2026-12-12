"""Train 2 (AO lane): static checks of the Data Quality Dashboard frontend files and of the second declared index.html edit (UI-3, D-UI-1).

These tests only READ files of this repository (no browser, no process, no network, no write). They are written before
frontend/data_quality_view.js, frontend/data_quality_view.css and the index.html edit exist: until then they fail (red run), and only
in the T2 test files. Checked:
  * data_quality_view.js and .css exist; the script exports window.DataQualityView and renders by text only;
  * the only network use is one fetch() of GET /api/data-quality/latest, without a query string, no other method or API, no timer;
  * the script creates no write control;
  * frontend/index.html differs from the base (Train 1's index.html at BASE_T2 25a0d22f) by exactly the four inserted lines of the
    second declared edit, each at its declared place and character for character; without them the file equals the base byte for
    byte (sha256), so Train 1's four lines are still there and nothing else changed.
"""
import hashlib
import re
from pathlib import Path

from test_workspace_28d import FRONT

FRONT = Path(FRONT)
JS = FRONT / "data_quality_view.js"
CSS = FRONT / "data_quality_view.css"
INDEX = FRONT / "index.html"

PATH = "/api/data-quality/latest"
BASE_INDEX_SHA256 = "a9cb884ee57849fd88b0516ca02e1f3ce532fb20b731fd854bf310d30dc0e1db"   # frontend/index.html at BASE_T2

LINK_BEFORE = '<link rel="stylesheet" href="scanner_view.css" />'
LINK_NEW = '<link rel="stylesheet" href="data_quality_view.css" />'
BUTTON_BEFORE = '  <button class="tab-btn" data-tab="scanner">Scanner</button>'
BUTTON_NEW = '  <button class="tab-btn" data-tab="dataquality">Data Quality</button>'
SECTION_BEFORE = '  <section id="tab-scanner" class="tab-panel"></section>'
SECTION_NEW = '  <section id="tab-dataquality" class="tab-panel"></section>'
SCRIPT_BEFORE = '<script src="scanner_view.js"></script>'
SCRIPT_NEW = '<script src="data_quality_view.js"></script>'


def js_code():
    """data_quality_view.js without comments, so that a word in a comment is not taken for code."""
    assert JS.is_file(), "frontend/data_quality_view.js does not exist"
    text = JS.read_text(encoding="utf-8")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)^\s*//.*$", "", text)


def test_the_view_script_and_stylesheet_exist_and_export_the_render_api():
    assert JS.is_file(), "frontend/data_quality_view.js does not exist"
    assert CSS.is_file(), "frontend/data_quality_view.css does not exist"
    code = js_code()
    assert re.search(r"window\.DataQualityView\s*=", code), "window.DataQualityView is not assigned"
    assert re.search(r"\brender\s*(:|\()", code), "no render function is defined"


def test_the_script_renders_by_text_only():
    code = js_code()
    assert "createElement" in code and "textContent" in code
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "document.writeln"):
        assert sink not in code, f"forbidden sink {sink}"
    assert not re.search(r"\beval\s*\(", code), "eval is forbidden"
    assert not re.search(r"\bnew\s+Function\b|\bFunction\s*\(", code), "Function constructor is forbidden"
    assert "srcdoc" not in code and "DOMParser" not in code and "createContextualFragment" not in code


def test_the_only_network_use_is_one_fetch_get_of_the_data_quality_path_without_a_query_string():
    code = js_code()
    args = [m.group(1).strip() for m in re.finditer(r"\bfetch\s*\(\s*([^,)]*)", code)]
    assert args, "the script does not fetch the endpoint"
    api_literals = set(re.findall(r"""['"`](/api/[^'"`]*)['"`]""", code))
    assert api_literals == {PATH}, f"API paths used: {sorted(api_literals)}"
    for arg in args:
        literal = re.fullmatch(r"""(['"`])(.*)\1""", arg)
        if literal:
            assert literal.group(2) == PATH, f"fetch target {arg} is not the data quality path"
        else:
            assert re.fullmatch(r"[A-Za-z_$][\w$]*(\.[A-Za-z_$][\w$]*)*", arg), f"fetch target {arg!r} is not a literal or a plain name"
            name = re.escape(arg.split(".")[-1])
            values = re.findall(rf"""\b{name}\b\s*[:=]\s*(['"`])([^'"`]*)\1""", code)
            assert values and all(v == PATH for _, v in values), f"fetch target {arg!r} is not defined as the data quality path"
    for other in ("XMLHttpRequest", "WebSocket", "EventSource", "sendBeacon", "importScripts", "URLSearchParams"):
        assert other not in code, f"forbidden network API {other}"
    assert not re.search(r"\bimport\s*\(", code), "dynamic import is forbidden"
    assert not re.search(r"""method\s*:\s*['"`](?!GET['"`])""", code, flags=re.I), "only GET is allowed"
    assert not re.search(r"\bbody\s*:", code), "a GET fetch carries no body"
    assert not re.search(r"https?://", code), "no absolute URL"
    assert not re.search(r"""['"`](POST|PUT|PATCH|DELETE)['"`]""", code), "no write verb"


def test_the_script_has_no_timer_and_creates_no_write_control():
    code = js_code()
    for timer in ("setInterval", "setTimeout", "requestAnimationFrame", "requestIdleCallback"):
        assert timer not in code, f"{timer} is a timer: the view must not poll"
    for word in ("createElement('form')", 'createElement("form")', "createElement('input')", 'createElement("input")',
                 "createElement('textarea')", 'createElement("textarea")', "createElement('select')", 'createElement("select")',
                 ".submit(", "FormData"):
        assert word not in code, f"{word} would be a write control"


def test_index_html_has_exactly_the_four_declared_lines_more_than_the_base():
    lines = INDEX.read_text(encoding="utf-8").splitlines(keepends=True)
    plain = [x.rstrip("\r\n") for x in lines]

    def only(text):
        hits = [i for i, x in enumerate(plain) if x == text]
        assert len(hits) == 1, f"expected exactly one line {text!r}, found {len(hits)}"
        return hits[0]

    link, button, section, script = only(LINK_NEW), only(BUTTON_NEW), only(SECTION_NEW), only(SCRIPT_NEW)
    assert plain[link - 1] == LINK_BEFORE, "the stylesheet link must follow the scanner_view.css link directly"
    assert plain[button - 1] == BUTTON_BEFORE, "the Data Quality tab button must follow the Scanner tab button directly"
    assert plain[section - 1] == SECTION_BEFORE, "the data quality section must follow the scanner section directly"
    assert plain[script - 1] == SCRIPT_BEFORE, "the script tag must follow the scanner_view.js script directly"
    inserted = {link, button, section, script}
    rest = "".join(x for i, x in enumerate(lines) if i not in inserted)
    assert hashlib.sha256(rest.encode("utf-8")).hexdigest() == BASE_INDEX_SHA256, \
        "index.html differs from the base in more than the four declared lines"
