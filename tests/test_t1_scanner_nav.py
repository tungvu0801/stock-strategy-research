"""Train 1 (AO lane): the Market Scanner entry in MORE > Research (COORD_729/1, owner decision N, option A).

The REAL frontend/index.html is loaded in headless Microsoft Edge with the product shell (frontend/product_ui.js). A script
injected before every page load (Page.addScriptToEvaluateOnNewDocument) replaces fetch(), WebSocket, EventSource and XHR:
the two scanner-feed paths answer from the pinned T1 golden fixtures, every other fetch is rejected, no socket is opened,
so no request leaves the machine. The tests are written BEFORE the product_ui.js entry exists: until it does, the click
test and the group-order test fail (red run), and only in this file.

What is checked:
  * the two fixtures are the pinned byte copies (AC-1);
  * MORE shows every entry of the base, in its group and order, with its label and target unchanged (the only allowed
    difference is the new scanner entry);
  * MORE > Research > Market Scanner (data-pui-more "tab:scanner") is the last item of the Research group;
  * opening MORE, opening Research and clicking it makes #tab-scanner the one active, visible panel; scanner_view.js then
    issues its first GET, only after the click, to one of the two contract paths and to no other scanner path; the data of
    the fixtures is rendered; the legacy tab bar stays hidden.

Safety (AC-7): one Edge process in a fresh tempfile.mkdtemp profile, started from an argument list (no shell string),
bound to a 127.0.0.1 debug port; every wait is bounded; the process is terminated (then killed) and the temporary folder
is removed in finally. The tests only read files and write only inside that temporary folder. A missing Edge installation
skips the module (as test_b5_watchlist_card.py does): a skipped test is never a pass, the run evidence counts skips.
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

FIX = Path(__file__).resolve().parent / "fixtures" / "t1"
PINS = {
    "golden/feed_ok.json": "7975dd4fee1389fe869419fffe0625d7c7f0b584fd68c6e6522cccd307741b80",
    "golden/watchlist_ok.json": "36c9a76e46fc4cefe9f2bec1c8fd8b06c2371b85c0208b272a1fbbf3da686edf",
}
LATEST = "/api/scanner-feed/latest"
WATCHLIST = "/api/scanner-feed/watchlist"
HISTORY = "/api/scanner-feed/history"   # Train 2: the panel also reads the V2 history (T2_API_CONTRACT.md 2.4; T2_AMEND4_NOTE 3(c), AUTH COORD_799)
SCANNER_ENTRY = ("tab:scanner", "Market Scanner")

# the MORE of the base (frontend/product_ui.js, const MORE at the base commit), as rendered: group -> [(data-pui-more, label)]
BASE_GROUPS = [
    ("Research", [("action:lab", "Strategy Lab"), ("tab:strategy", "Backtests (rule builder, legacy lab)"),
                  ("tab:history", "Research History"), ("tab:setups", "Research Setups")]),
    ("System", [("action:health", "Broker Connection"), ("action:data", "Data Sources"),
                ("forward_validation.html", "Forward Validation"),
                ("tab:overview", "Market dashboard"), ("tab:agent", "AI Agent"), ("tab:watchlist", "Watchlist editor"),
                ("tab:daily", "Daily Review (research)"), ("tab:review", "Trader Review"),
                ("tab:portfolio", "Portfolio (Robinhood, read only)"), ("action:logs", "Logs")]),
    ("Settings", [("action:risk", "Risk"), ("action:automation", "Automation"), ("action:notifications", "Notifications"),
                  ("action:settings", "Advanced configuration")]),
]

STUB = r"""(function () {
  window.__fetches = []; window.__ws = [];
  var FEED = %FEED%, WL = %WL%;
  window.fetch = function (url, opts) {
    var u = String(url);
    window.__fetches.push({ url: u, method: String((opts && opts.method) || 'GET').toUpperCase() });
    if (u === '/api/scanner-feed/latest')
      return Promise.resolve(new Response(JSON.stringify(FEED), { status: 200, headers: { 'Content-Type': 'application/json' } }));
    if (u === '/api/scanner-feed/watchlist')
      return Promise.resolve(new Response(JSON.stringify(WL), { status: 200, headers: { 'Content-Type': 'application/json' } }));
    return Promise.reject(new TypeError('network disabled in this test: ' + u));
  };
  function FakeWS(url) { window.__ws.push(String(url)); this.url = String(url); this.readyState = 0; }
  FakeWS.CONNECTING = 0; FakeWS.OPEN = 1; FakeWS.CLOSING = 2; FakeWS.CLOSED = 3;
  FakeWS.prototype.send = function () {}; FakeWS.prototype.close = function () { this.readyState = 3; };
  FakeWS.prototype.addEventListener = function () {};
  window.WebSocket = FakeWS;
  window.EventSource = function () { throw new Error('EventSource disabled in this test'); };
  XMLHttpRequest.prototype.send = function () { throw new Error('XHR disabled in this test'); };
  navigator.sendBeacon = function () { return false; };
})();"""

MORE_SNAP = r"""(() => {
  const root = document.querySelector('#pui-more');
  if (!root) return null;
  return {
    groups: [...root.querySelectorAll('details.pui-more-group')].map((g) => ({
      title: g.dataset.puiGroup,
      entries: [...g.querySelectorAll('[data-pui-more]')].map((e) => [e.dataset.puiMore, e.textContent.trim()]),
    })),
    subs: [...root.querySelectorAll('summary[data-pui-sub-toggle]')].map((s) => s.textContent.trim()),
  };
})()"""

PANEL_SNAP = r"""(() => {
  const p = document.querySelector('#tab-scanner');
  const bar = document.querySelector('nav.tabs');
  const active = [...document.querySelectorAll('.tab-panel.active')].map((x) => x.id);
  return {
    active: active,
    scanner_display: p ? getComputedStyle(p).display : null,
    scanner_height: p ? p.getBoundingClientRect().height : 0,
    bar_display: bar ? getComputedStyle(bar).display : null,
    pui: document.body.classList.contains('pui'),
    status: (document.querySelector('#scanner-status') || {}).textContent || null,
    fetches: window.__fetches,
  };
})()"""


def read_fixture(rel):
    data = (FIX / rel).read_bytes()
    assert hashlib.sha256(data).hexdigest() == PINS[rel], f"{rel} is not the pinned byte copy"
    return data.decode("utf-8")


class Shell:
    def __init__(self, browser):
        self.b, self.n = browser, 0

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

    def open(self):
        self.n += 1
        self.b.send("Page.navigate", {"url": f"{(FRONT / 'index.html').as_uri()}?n={self.n}"})
        self.wait_for(f"location.search.indexOf('n={self.n}') >= 0 && document.readyState === 'complete'")
        self.wait_for("document.body.classList.contains('pui') && !!document.querySelector('#pui-nav')")

    def click(self, selector):
        assert self.b.js(f"(() => {{ const e = document.querySelector({json.dumps(selector)}); if (!e) return false; e.click(); return true; }})()"), \
            f"nothing to click: {selector}"

    def open_more(self):
        self.click('#pui-nav [data-pui-nav="more"]')
        self.wait_for("document.querySelectorAll('#pui-more [data-pui-more]').length > 0")

    def more(self):
        return self.b.js(MORE_SNAP)


@pytest.fixture(scope="module")
def shell():
    if EDGE is None:
        pytest.skip("Microsoft Edge is not installed; rendering tests need a real browser")
    from websockets.sync.client import connect
    stub = STUB.replace("%FEED%", read_fixture("golden/feed_ok.json")).replace("%WL%", read_fixture("golden/watchlist_ok.json"))
    tmp = Path(tempfile.mkdtemp(prefix="t1nav-"))
    try:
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
                b = Browser(ws, (FRONT / "index.html").as_uri())
                b.send("Page.enable")        # without it Edge does not run the injected script on a file: page
                b.send("Page.addScriptToEvaluateOnNewDocument", {"source": stub})
                yield Shell(b)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_the_two_fixtures_are_the_pinned_byte_copies():
    for rel in PINS:
        read_fixture(rel)


def test_every_base_more_entry_is_still_present_unchanged_in_its_group_and_order(shell):
    shell.open()
    shell.open_more()
    snap = shell.more()
    got = []
    for g in snap["groups"]:
        entries = [tuple(e) for e in g["entries"]]
        if g["title"] == "Research" and entries[-2:] == [SCANNER_ENTRY, ("tab:dataquality", "Data Quality")]:
            entries = entries[:-2]           # the one allowed difference (COORD_729/1), with Train 2 the two trailing entries (AUTH COORD_794)
        got.append((g["title"], entries))
    assert got == BASE_GROUPS
    assert snap["subs"] == ["Diagnostics"]


def test_the_scanner_entry_is_the_last_item_of_the_research_group(shell):
    shell.open()
    shell.open_more()
    research = [g for g in shell.more()["groups"] if g["title"] == "Research"][0]
    assert [tuple(e) for e in research["entries"]] == BASE_GROUPS[0][1] + [SCANNER_ENTRY, ("tab:dataquality", "Data Quality")]


def test_more_research_market_scanner_opens_the_scanner_panel_and_loads_only_the_contract_paths(shell):
    shell.open()
    assert shell.b.js("window.__fetches.filter((f) => f.url.indexOf('scanner') >= 0).length") == 0, \
        "nothing may fetch a scanner path before the entry is clicked"
    shell.open_more()
    shell.click('#pui-more details.pui-more-group[data-pui-group="Research"] > summary')
    shell.click('#pui-more [data-pui-more="tab:scanner"]')
    shell.wait_for("document.querySelector('#tab-scanner') && document.querySelector('#tab-scanner').classList.contains('active')")
    shell.wait_for("(window.__fetches || []).filter((f) => f.url.indexOf('scanner-feed') >= 0).length >= 3")
    shell.wait_for("((document.querySelector('#scanner-status') || {}).textContent || '') === 'Scan status: OK'")
    snap = shell.b.js(PANEL_SNAP)
    assert snap["active"] == ["tab-scanner"], "#tab-scanner must be the one active panel"
    assert snap["scanner_display"] != "none" and snap["scanner_height"] > 0, "the scanner panel must be visible"
    assert snap["bar_display"] == "none", "the legacy tab bar must stay hidden"
    assert snap["pui"] is True
    scanner_calls = [f for f in snap["fetches"] if "scanner" in f["url"]]
    assert scanner_calls, "scanner_view.js issued no request"
    assert all(f["url"] in (LATEST, WATCHLIST, HISTORY) and f["method"] == "GET" for f in scanner_calls), scanner_calls
    assert {f["url"] for f in scanner_calls} == {LATEST, WATCHLIST, HISTORY}
    assert scanner_calls[0]["url"] in (LATEST, WATCHLIST, HISTORY) and scanner_calls[0]["method"] == "GET"
