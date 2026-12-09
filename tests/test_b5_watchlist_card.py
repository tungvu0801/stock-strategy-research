"""B5: the Command Center watchlist card must keep its text clear of its Check and Analyze buttons (AC-1, AC-2).

Renders the REAL frontend/command_center.js, command_center.css and style.css in headless Microsoft Edge with the
Stage 2.8D harness (its page, home() and render()), fed with the REAL /api/insights/home response of the 2.7F route
fixture, at widths 1024, 1200, 1280, 1366, 1440, 1536 and 1920 (height 900). For every visible .cc-wcard:
  (i)  no text-holding element (an element with a non-empty own text node, outside .cc-actions) intersects the
       rectangle of the Check or Analyze button by more than 0.5 px, measured on the element's border box and on the
       painted rectangles of its own text nodes;
  (ii) every such element, its own text and both buttons lie inside the card's border box (0.5 px tolerance).
No visible card at a width is a failure. Only a missing Edge installation ends the module without running it.

Safety: one Edge process in a fresh tempfile.mkdtemp profile, started from an argument list (no shell string), bound
to a 127.0.0.1 debug port, loading only a local file page whose fetch() is stubbed; every wait is bounded; the
process is terminated (then killed) and the profile removed in finally.
"""
import shutil
import socket
import subprocess
import tempfile
import time
import json
import urllib.request
from pathlib import Path

import pytest

from test_command_center_27f import client  # noqa: F401  (2.7F route fixture: 4 holdings, watchlist NVDA + AMD)
from test_stock_view_28c import EDGE, Browser
from test_workspace_28d import FRONT, PAGE, home, render

WIDTHS = (1024, 1200, 1280, 1366, 1440, 1536, 1920)
HEIGHT = 900
TOL = 0.5

MEASURE = r"""(() => {
  const R = (q) => ({ l: q.left, t: q.top, r: q.right, b: q.bottom });
  const shown = (e) => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
  const name = (e) => e.tagName.toLowerCase() + (e.getAttribute('class') ? '.' + e.getAttribute('class').trim().split(/\s+/).join('.') : '');
  const cards = [...document.querySelectorAll('#dash-beginner .cc-wcard')].filter((c) => c.offsetParent !== null && shown(c));
  return cards.map((card) => {
    const item = card.querySelector('[data-sym]');
    const buttons = [...card.querySelectorAll('button[data-quick], button[data-analyze-w]')].filter(shown)
      .map((b) => ({ name: b.textContent.trim(), box: R(b.getBoundingClientRect()) }));
    const texts = [];
    for (const e of card.querySelectorAll('*')) {
      if (e.closest('.cc-actions') || !shown(e)) continue;
      const own = [...e.childNodes].filter((n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim() !== '');
      if (!own.length) continue;
      const rects = [R(e.getBoundingClientRect())];
      for (const n of own) {
        const g = document.createRange();
        g.selectNodeContents(n);
        for (const q of g.getClientRects()) if (q.width > 0 && q.height > 0) rects.push(R(q));
      }
      texts.push({ el: name(e), text: own.map((n) => n.textContent.trim()).join(' '), rects });
    }
    return { sym: item ? item.dataset.sym : null, box: R(card.getBoundingClientRect()), buttons, texts };
  });
})()"""


@pytest.fixture(scope="module")
def wdash():
    """Module scope, like the 2.8D dash fixture: it only talks to the local Edge debug port."""
    if EDGE is None:
        pytest.skip("Microsoft Edge is not installed; rendering tests need a real browser")
    from websockets.sync.client import connect
    tmp = Path(tempfile.mkdtemp(prefix="b5wc-"))
    try:
        page = tmp / "dash.html"
        page.write_text(PAGE.replace("{FRONT}", FRONT.as_uri()), encoding="utf-8")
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
                yield Browser(ws, page.as_uri())
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def overlaps(a, b):
    return min(a["r"], b["r"]) - max(a["l"], b["l"]) > TOL and min(a["b"], b["b"]) - max(a["t"], b["t"]) > TOL


def inside(a, box):
    return (a["l"] >= box["l"] - TOL and a["t"] >= box["t"] - TOL
            and a["r"] <= box["r"] + TOL and a["b"] <= box["b"] + TOL)


@pytest.mark.parametrize("width", WIDTHS)
def test_watchlist_card_text_stays_clear_of_its_buttons_and_inside_the_card(client, wdash, width):
    wdash.send("Emulation.setDeviceMetricsOverride",
               {"width": width, "height": HEIGHT, "deviceScaleFactor": 1, "mobile": False})
    render(wdash, home(client))
    assert wdash.js("innerWidth") == width
    cards = wdash.js(MEASURE)
    assert cards, f"{width}px: no visible .cc-wcard rendered"
    problems = []
    for c in cards:
        where = f"{width}px {c['sym']}"
        if sorted(b["name"] for b in c["buttons"]) != ["Analyze", "Check"]:
            problems.append(f"{where}: expected the visible Check and Analyze buttons, got {[b['name'] for b in c['buttons']]}")
        if not c["texts"]:
            problems.append(f"{where}: no text-holding element measured")
        for b in c["buttons"]:
            if not inside(b["box"], c["box"]):
                problems.append(f"{where}: button {b['name']} {b['box']} leaves the card {c['box']}")
        for t in c["texts"]:
            for r in t["rects"]:
                for b in c["buttons"]:
                    if overlaps(r, b["box"]):
                        problems.append(f"{where}: {t['el']} {t['text']!r} {r} overlaps button {b['name']} {b['box']}")
                if not inside(r, c["box"]):
                    problems.append(f"{where}: {t['el']} {t['text']!r} {r} leaves the card {c['box']}")
    assert not problems, "\n".join(problems)
