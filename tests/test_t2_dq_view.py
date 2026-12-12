"""Train 2 (AO lane): the read-only Data Quality Dashboard (UI-3).

Contract: T2_API_CONTRACT.md section 4 (GET /api/data-quality/latest, t2_data_quality_v1), the pinned contract fixtures dq_ok,
dq_warn, dq_fail and dq_empty (AC-1), PAR1_UI_PACKAGE.md section 2 UI-3 and UI-4, decisions D-UI-2 / D-BE-9 (the response carries
scanner_feed) and D-UI-3 (no write control). The tests are written BEFORE frontend/data_quality_view.js and its stylesheet exist:
until then they fail (red run), and only in the T2 test files.

A local page loads the REAL frontend/data_quality_view.js (and data_quality_view.css) next to a tab button data-tab="dataquality" and an
empty <section id="tab-dataquality" class="tab-panel"> (the markup the declared index.html edit adds). The script renders its own
skeleton into the section on the first click of the button, loads GET /api/data-quality/latest, and exports
window.DataQualityView.render(response). Golden texts (element ids, all by textContent):
  #dq-status "Data quality status: <status>" ("UNAVAILABLE" on a failed fetch); #dq-asof "As of <as_of>" or empty when null;
  #dq-summary "Summary: <pass> pass, <warn> warn, <fail> fail"; #dq-scanner "Scanner feed: <status>" plus ", <n> min ago" when the age
  is not null (hidden when the key is absent); #dq-empty "No data quality report available." for NO_REPORT, hidden otherwise;
  #dq-observational "Observational only. Nothing in this view creates an order."; #dq-disclaimer the response's disclaimer;
  #dq-datasets one row per dataset, cells Dataset, Source, Result, Coverage, First date, Last date, Expected days, Missing days,
  Stale days, Checks; coverage "<n.n>%", null shown as "n/a", checks "<id>: <status> <count>" joined by "; " or "none".
INSUFFICIENT_DATA is shown as that word in the Result cell.

Safety (AC-7): one Edge process in a fresh tempfile.mkdtemp profile, started from an argument list (no shell string), bound to a
127.0.0.1 debug port; the page is a local file whose fetch() is replaced by a stub, so no request leaves the machine; every wait is
bounded; the process is terminated (then killed) and the temporary folder is removed in finally. The tests only read the fixture
files and write only inside that temporary folder. A missing Edge installation skips the module; a skipped test is never a pass.
"""
import hashlib
import json
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import pytest

from test_stock_view_28c import EDGE, Browser
from test_workspace_28d import FRONT

CONTRACT = Path(__file__).resolve().parent / "fixtures" / "t2" / "contract"
PINS = {
    "golden/dq_ok.json": "cb82569bd516819a68306af6ccebc9ac066d4687b3d3aa23c918c41a8294c1de",
    "golden/dq_warn.json": "2691179bbe745dd9f5a4e67326a6b454946dda991810f0f10d10c0079556bcbf",
    "golden/dq_fail.json": "e7cf391633f7c964bc9f719173eb974783d520db49f9d6ca1a7c49298d6a768c",
    "golden/dq_empty.json": "50a1abe6ea9134e8f0c57a0a8e48a713eefa59a4f275661db4759a126ee71f54",
}
PATH = "/api/data-quality/latest"
HEAD = ["Dataset", "Source", "Result", "Coverage", "First date", "Last date", "Expected days", "Missing days", "Stale days", "Checks"]
SRC = "ALPACA SINGLE_VENUE:IEX"
ROW_CORE = ["Daily bars, core 3", SRC, "PASS", "100.0%", "2026-11-24", "2026-12-09", "30", "0", "n/a", "none"]
ROW_SVG = ["<svg onload=alert(1)>", SRC, "WARN", "95.0%", "2026-11-23", "2026-12-10", "20", "1", "n/a", "DAY_JUMP_UNCLASSIFIED: WARN 1"]
ROW_BLOCK = ["ALPACA SINGLE_VENUE:IEX 33333333", SRC, "BLOCK", "100.0%", "2026-11-24", "2026-12-08", "10", "0", "n/a",
             "CORPORATE_ACTION_UNACCOUNTED: WARN 1; DUPLICATE_KEY: FAIL 1"]
ROW_INSUFFICIENT = ["Benchmarks", SRC, "INSUFFICIENT_DATA", "n/a", "n/a", "n/a", "0", "0", "n/a", "none"]
OBSERVATIONAL = "Observational only. Nothing in this view creates an order."
DISCLAIMER = "Data facts only: coverage and check counts of research data builds; no prices, no performance and no advice."
NO_REPORT = "No data quality report available."

PAGE_TEMPLATE = """<!doctype html>
<html><head><meta charset="utf-8"><title>t2 data quality view harness</title>
<link rel="stylesheet" href="{front}/data_quality_view.css">
</head><body>
<nav><button class="tab-btn" data-tab="dataquality">Data Quality</button></nav>
<section id="tab-dataquality" class="tab-panel"></section>
<script>
window.__fetches = [];
window.__dq = null;
(function () {
  var mode = new URLSearchParams(location.search).get('m');
  window.fetch = function (url, opts) {
    var u = String(url);
    window.__fetches.push({ url: u, method: String((opts && opts.method) || 'GET').toUpperCase() });
    if (u !== '/api/data-quality/latest') return Promise.reject(new Error('unexpected fetch target: ' + u));
    if (mode === 'pending') return new Promise(function () {});
    if (mode === 'fail') return Promise.reject(new Error('stubbed failure'));
    return Promise.resolve(new Response(JSON.stringify(window.__dq), { status: 200, headers: { 'Content-Type': 'application/json' } }));
  };
})();
</script>
<script src="{front}/data_quality_view.js"></script>
</body></html>
"""

SNAP = r"""(() => {
  const root = document.querySelector('#tab-dataquality');
  const scope = root || document;
  const el = (s) => scope.querySelector(s);
  const text = (s) => { const e = el(s); return e ? e.textContent : null; };
  const hidden = (s) => { const e = el(s); return e ? (e.hidden || getComputedStyle(e).display === 'none') : null; };
  const live = el('#dq-status');
  return {
    status: text('#dq-status'), asof: text('#dq-asof'), summary: text('#dq-summary'),
    scanner: text('#dq-scanner'), scanner_hidden: hidden('#dq-scanner'),
    empty: text('#dq-empty'), empty_hidden: hidden('#dq-empty'),
    observational: text('#dq-observational'), disclaimer: text('#dq-disclaimer'), refreshed: text('#dq-refreshed'),
    head: [...scope.querySelectorAll('#dq-datasets thead th')].map((c) => c.textContent.trim()),
    rows: [...scope.querySelectorAll('#dq-datasets tbody tr')].map((r) => [...r.children].map((c) => c.textContent.trim())),
    caption: text('#dq-datasets caption'),
    th_scope_all: [...scope.querySelectorAll('thead th')].every((th) => th.getAttribute('scope') === 'col'),
    aria_live: live ? live.getAttribute('aria-live') : null,
    injected: scope.querySelectorAll('img, svg, script, [onerror], [onload]').length,
    buttons: [...scope.querySelectorAll('button')].map((b) => b.id),
    write_controls: scope.querySelectorAll('form, input, textarea, select').length,
  };
})()"""


def read_fixture(rel):
    data = (CONTRACT / rel).read_bytes()
    assert hashlib.sha256(data).hexdigest() == PINS[rel], f"{rel} is not the pinned byte copy"
    return data


def golden(rel):
    return json.loads(read_fixture(rel).decode("utf-8"))


class View:
    def __init__(self, browser, base):
        self.b, self.base, self.n = browser, base, 0

    def wait_for(self, expr, timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            try:
                if self.b.js(expr):
                    return
            except RuntimeError:  # the page is being replaced
                pass
            time.sleep(0.05)
        raise AssertionError(f"timed out: {expr}")

    def open(self, mode):
        self.n += 1
        self.b.send("Page.navigate", {"url": f"{self.base}?m={mode}&n={self.n}"})
        self.wait_for(f"location.search.indexOf('n={self.n}') >= 0 && document.readyState === 'complete'")
        assert self.b.js("typeof window.DataQualityView === 'object' && typeof window.DataQualityView.render === 'function'"), \
            "window.DataQualityView.render is not defined: frontend/data_quality_view.js is missing or does not export it"

    def click(self, selector):
        assert self.b.js(f"(() => {{ const e = document.querySelector({json.dumps(selector)}); if (!e) return false; e.click(); return true; }})()"), \
            f"nothing to click: {selector}"

    def show(self, dq):
        """Open the page with a fetch that never answers, click the tab (skeleton), render the object, read the DOM."""
        self.open("pending")
        self.click('[data-tab="dataquality"]')
        self.b.js(f"window.DataQualityView.render({json.dumps(dq)}); true")
        return self.b.js(SNAP)

    def fetches(self):
        return self.b.js("window.__fetches")


@pytest.fixture(scope="module")
def view():
    if EDGE is None:
        pytest.skip("Microsoft Edge is not installed; rendering tests need a real browser")
    from websockets.sync.client import connect
    tmp = Path(tempfile.mkdtemp(prefix="t2dq-"))
    try:
        html = tmp / "dq.html"
        html.write_text(PAGE_TEMPLATE.replace("{front}", Path(FRONT).as_uri()), encoding="utf-8")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        proc = subprocess.Popen([EDGE, "--headless=new", "--disable-gpu", f"--remote-debugging-port={port}",
                                 f"--user-data-dir={tmp / 'profile'}", "--no-first-run", "--no-default-browser-check",
                                 "--disable-extensions", "--allow-file-access-from-files", "about:blank"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            target = None
            for _ in range(150):
                try:
                    target = next(t for t in json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=2))
                                  if t["type"] == "page")
                    break
                except Exception:  # noqa: BLE001 - browser still starting
                    time.sleep(0.1)
            if target is None:
                pytest.fail("Edge is installed but did not start within the bounded wait")
            with connect(target["webSocketDebuggerUrl"], max_size=2 ** 24) as ws:
                b = Browser(ws, html.as_uri())
                b.send("Page.enable")
                yield View(b, html.as_uri())
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_every_data_quality_fixture_is_the_pinned_byte_copy():
    for rel in PINS:
        read_fixture(rel)


def test_ok_report_renders_its_golden_texts(view):
    snap = view.show(golden("golden/dq_ok.json"))
    assert snap["status"] == "Data quality status: OK" and snap["asof"] == "As of 2026-12-10T21:00:00+00:00"
    assert snap["summary"] == "Summary: 1 pass, 0 warn, 0 fail" and snap["scanner"] == "Scanner feed: NO_SCAN"
    assert snap["head"] == HEAD and snap["rows"] == [ROW_CORE]
    assert snap["empty_hidden"] is True and snap["observational"] == OBSERVATIONAL and snap["disclaimer"] == DISCLAIMER


def test_warn_report_lists_the_xss_dataset_name_as_text(view):
    snap = view.show(golden("golden/dq_warn.json"))
    assert snap["summary"] == "Summary: 1 pass, 1 warn, 0 fail"
    assert snap["rows"] == [ROW_SVG, ROW_CORE]
    assert snap["injected"] == 0, "the dataset name <svg onload=alert(1)> must be shown as text and create no element"


def test_fail_report_shows_every_result_word_and_check_in_the_golden_order(view):
    snap = view.show(golden("golden/dq_fail.json"))
    assert snap["summary"] == "Summary: 1 pass, 1 warn, 1 fail"
    assert snap["rows"] == [ROW_SVG, ROW_BLOCK, ROW_INSUFFICIENT, ROW_CORE]
    assert snap["injected"] == 0


def test_an_empty_report_shows_the_empty_message_and_no_row(view):
    snap = view.show(golden("golden/dq_empty.json"))
    assert snap["status"] == "Data quality status: NO_REPORT" and (snap["asof"] or "") == ""
    assert snap["summary"] == "Summary: 0 pass, 0 warn, 0 fail" and snap["rows"] == []
    assert snap["empty"] == NO_REPORT and snap["empty_hidden"] is False


def test_the_scanner_feed_line_shows_the_age_and_is_hidden_when_the_key_is_absent(view):
    dq = golden("golden/dq_ok.json")
    dq["scanner_feed"] = {"status": "OK", "age_minutes": 30}
    assert view.show(dq)["scanner"] == "Scanner feed: OK, 30 min ago"
    del dq["scanner_feed"]
    assert view.show(dq)["scanner_hidden"] is True


def test_the_first_click_fetches_exactly_the_one_get_path_and_refresh_fetches_it_again(view):
    view.open("ok")
    view.b.js(f"window.__dq = {json.dumps(golden('golden/dq_fail.json'))}; true")
    view.click('[data-tab="dataquality"]')
    view.wait_for("document.querySelectorAll('#dq-datasets tbody tr').length === 4")
    calls = view.fetches()
    assert [c["url"] for c in calls] == [PATH] and calls[0]["method"] == "GET" and "?" not in calls[0]["url"]
    assert view.b.js(SNAP)["rows"] == [ROW_SVG, ROW_BLOCK, ROW_INSUFFICIENT, ROW_CORE]
    view.click("#dq-refresh")
    view.wait_for("window.__fetches.length === 2")
    time.sleep(1.5)
    assert [c["url"] for c in view.fetches()] == [PATH, PATH], "nothing may fetch without a click"


def test_a_failed_fetch_shows_unavailable(view):
    view.open("fail")
    view.click('[data-tab="dataquality"]')
    view.wait_for("(document.querySelector('#dq-status') || {}).textContent === 'Data quality status: UNAVAILABLE'")
    assert view.b.js(SNAP)["rows"] == []


def test_accessibility_texts_and_no_write_control(view):
    view.open("ok")
    view.b.js(f"window.__dq = {json.dumps(golden('golden/dq_ok.json'))}; true")
    view.click('[data-tab="dataquality"]')
    view.wait_for("document.querySelectorAll('#dq-datasets tbody tr').length === 1")
    snap = view.b.js(SNAP)
    assert snap["caption"] == "Datasets" and snap["th_scope_all"] is True and snap["aria_live"] == "polite"
    assert (snap["refreshed"] or "").startswith("Last refreshed: ") and len(snap["refreshed"]) > len("Last refreshed: ")
    assert snap["buttons"] == ["dq-refresh"] and snap["write_controls"] == 0
