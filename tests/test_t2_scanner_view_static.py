"""Train 2 (AO lane): static checks of the Market Scanner V2 frontend files (AC-3, AC-7 of TRAIN2_TASK.draft.md; UI-1, UI-2, UI-4).

These tests only READ files of this repository (no browser, no process, no network, no write). They are written before the V2 edit
of frontend/scanner_view.js and scanner_view.css exists: until then the checks of the third path fail (red run), and only in the
T2 test files. Checked in frontend/scanner_view.js:
  * it still exports window.ScannerView and renders by text only (createElement and textContent; none of innerHTML, outerHTML,
    insertAdjacentHTML, document.write or eval);
  * the only network use is fetch() of the three GET paths /api/scanner-feed/latest, /watchlist and /history, the history path
    without a query string (D-BE-4); no other API path, method, body or network API, and no timer (no polling);
  * the frontend files that Train 2 must not touch equal the base byte for byte (sha256 of BASE_T2 25a0d22f);
  * frontend/product_ui.js is the base plus exactly one declared More entry for the Data Quality tab (D-T2-6 r2, correction round):
    two declared lines (447 and 958 of the base, the same two places Train 1's Market Scanner entry uses), pinned character for
    character; with them put back to the base lines the file equals the base byte for byte (sha256). This replaces the earlier
    "product_ui.js byte-unchanged" case of the parametrized test below.
"""
import hashlib
import re
from pathlib import Path

import pytest

from test_workspace_28d import FRONT

FRONT = Path(FRONT)
JS = FRONT / "scanner_view.js"
CSS = FRONT / "scanner_view.css"

PATHS = {"/api/scanner-feed/latest", "/api/scanner-feed/watchlist", "/api/scanner-feed/history"}

# sha256 of the files at BASE_T2 = 25a0d22f68e99b1ced69513635a5ec02caedbfe8 (AC-3: byte-unchanged in Train 2)
BASE_SHA256 = {
    "app.js": "ab59a29ad88ceeacece6a760bef2eb807d6547a82c534d0b682de80071a0638a",
    "command_center.js": "b5b5c4800392041a20e46b669a6708cd4fa484e57cab98ed88505329e093cf2c",
    "market.js": "4c96c50ebe87f773bba858f91c9780ce3f61583d0a90b3e0172de89826a971d0",
    "evidence_research.js": "2e6ceac9e0f975d567e8c948763b7a9002792e0e029efb1f8ed842c958b63e8a",
    "product_ui.css": "f0f89d5f2154ae61d1a54f1ccc5da4cee8aa945291342ddfdef9aa5443f4df63",
    "style.css": "b28083d9153366658b9d59c59142bdd525a1d33c9843fbc9ce9789c2e40e771e",
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def js_code():
    """scanner_view.js without comments, so that a word in a comment is not taken for code."""
    assert JS.is_file(), "frontend/scanner_view.js does not exist"
    text = JS.read_text(encoding="utf-8")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)^\s*//.*$", "", text)


def test_the_view_script_and_stylesheet_exist_and_export_the_render_api():
    assert JS.is_file() and CSS.is_file()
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


def test_the_only_network_use_is_fetch_get_of_the_three_paths_without_a_query_string():
    code = js_code()
    assert re.findall(r"\bfetch\s*\(", code), "the script does not fetch"
    api_literals = set(re.findall(r"""['"`](/api/[^'"`]*)['"`]""", code))
    assert api_literals == PATHS, f"API paths used: {sorted(api_literals)}"
    assert not any("?" in p for p in api_literals), "the history path takes no query parameter (D-BE-4)"
    for other in ("XMLHttpRequest", "WebSocket", "EventSource", "sendBeacon", "importScripts", "URLSearchParams"):
        assert other not in code, f"forbidden network API {other}"
    assert not re.search(r"\bimport\s*\(", code), "dynamic import is forbidden"
    assert not re.search(r"""method\s*:\s*['"`](?!GET['"`])""", code, flags=re.I), "only GET is allowed"
    assert not re.search(r"\bbody\s*:", code), "a GET fetch carries no body"
    assert not re.search(r"https?://", code), "no absolute URL"


def test_every_fetch_target_is_one_of_the_three_paths_whatever_it_starts_with():
    code = js_code()
    args = [m.group(1).strip() for m in re.finditer(r"\bfetch\s*\(\s*([^,)]*)", code)]
    assert len(args) >= 3, "the script must fetch the three endpoints"
    for arg in args:
        literal = re.fullmatch(r"""(['"`])(.*)\1""", arg)
        if literal:
            assert literal.group(2) in PATHS, f"fetch target {arg} is not one of the three paths"
            continue
        assert re.fullmatch(r"[A-Za-z_$][\w$]*(\.[A-Za-z_$][\w$]*)*", arg), f"fetch target {arg!r} is not a literal or a plain name"
        name = re.escape(arg.split(".")[-1])
        values = re.findall(rf"""\b{name}\b\s*[:=]\s*(['"`])([^'"`]*)\1""", code)
        assert values, f"fetch target {arg!r} is not defined as a string literal"
        for _, value in values:
            assert value in PATHS, f"{arg} is defined as {value!r}, not one of the three paths"
    for literal in re.findall(r"""['"`]([^'"`\s]*(?:\.json|\.html|\.php|https?:)[^'"`\s]*)['"`]""", code):
        raise AssertionError(f"a URL-like literal {literal!r} is outside the three paths")


def test_the_script_has_no_timer_and_so_no_polling():
    code = js_code()
    for timer in ("setInterval", "setTimeout", "requestAnimationFrame", "requestIdleCallback"):
        assert timer not in code, f"{timer} is a timer: the view must not poll"


def test_the_script_has_no_write_control_and_no_write_verb():
    code = js_code()
    for word in ("createElement('form')", 'createElement("form")', "createElement('input')", 'createElement("input")',
                 "createElement('textarea')", 'createElement("textarea")', ".submit(", "FormData"):
        assert word not in code, f"{word} would be a write control"
    assert not re.search(r"""['"`](POST|PUT|PATCH|DELETE)['"`]""", code), "no write verb"


@pytest.mark.parametrize("name", sorted(BASE_SHA256))
def test_frontend_file_is_byte_unchanged_against_the_base(name):
    assert sha(FRONT / name) == BASE_SHA256[name]


# ---- D-T2-6 r2: product_ui.js is the base plus exactly the declared Data Quality More entry --------------------------------

PRODUCT_UI = FRONT / "product_ui.js"
PRODUCT_UI_BASE_SHA256 = "56cceb6cd7df72fdee80e85e5962a83f77c1e85c4b9c7947fd0039d288068390"   # product_ui.js at BASE_T2

# (1-based line number in the base and in the edited file, the base line, the declared line). The entry is made the way Train 1's
# Market Scanner entry is: the tab name joins moreTabs() (line 447) and one fixed button, with no interpolated value, follows the
# Market Scanner button as the last item of the Research group in moreHtml() (line 958). The MORE constant is not edited.
MORE_ENTRY_EDITS = [
    (447,
     '  function moreTabs() { return MORE.flatMap((g) => g.items.flatMap((it) => [it.tab, ...(it.tools || []).map((t) => t.tab)].filter(Boolean))).concat(["scanner"]); }',
     '  function moreTabs() { return MORE.flatMap((g) => g.items.flatMap((it) => [it.tab, ...(it.tools || []).map((t) => t.tab)].filter(Boolean))).concat(["scanner", "dataquality"]); }'),
    (958,
     '        g.items.map(item).join("") + (g.id === "research" ? `<button type="button" data-pui-more="tab:scanner">Market Scanner</button>` : "") + (g.id === "settings" ? `<span class="pui-sub">Server-side configuration (config.py / .env). Secrets are never shown.</span>` : "") + `</details>`).join("") + `</div>` +',
     '        g.items.map(item).join("") + (g.id === "research" ? `<button type="button" data-pui-more="tab:scanner">Market Scanner</button><button type="button" data-pui-more="tab:dataquality">Data Quality</button>` : "") + (g.id === "settings" ? `<span class="pui-sub">Server-side configuration (config.py / .env). Secrets are never shown.</span>` : "") + `</details>`).join("") + `</div>` +'),
]


def test_product_ui_js_is_the_base_plus_exactly_the_declared_dataquality_more_entry():
    lines = PRODUCT_UI.read_bytes().split(b"\n")
    base_lines = list(lines)
    for number, base, declared in MORE_ENTRY_EDITS:
        declared_bytes = declared.encode("utf-8")
        assert lines.count(declared_bytes) == 1, f"the declared line {number} is not in product_ui.js exactly once"
        assert lines[number - 1] == declared_bytes, f"the declared line must stand at line {number} of product_ui.js"
        base_lines[number - 1] = base.encode("utf-8")
    assert hashlib.sha256(b"\n".join(base_lines)).hexdigest() == PRODUCT_UI_BASE_SHA256, \
        "product_ui.js differs from the base in more than the two declared lines"


def test_the_declared_dataquality_entry_is_a_fixed_button_for_the_dataquality_tab_after_the_scanner_button():
    declared = MORE_ENTRY_EDITS[1][2]
    scanner = '<button type="button" data-pui-more="tab:scanner">Market Scanner</button>'
    entry = '<button type="button" data-pui-more="tab:dataquality">Data Quality</button>'
    assert declared.count(entry) == 1 and declared.index(entry) == declared.index(scanner) + len(scanner)
    assert "${" not in entry and entry.count("<") == 2, "a fixed button: no interpolated value"
    assert MORE_ENTRY_EDITS[0][2].endswith('.concat(["scanner", "dataquality"]); }')
