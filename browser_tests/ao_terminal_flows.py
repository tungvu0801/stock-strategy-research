"""
browser_tests/ao_terminal_flows.py - Task AO browser checks (DESIGN_AO_TRADING_TERMINAL_UI.md, AO-10). M2a: the AO-1 layout and AO-5 risk and health checks,
and the AC3.4 check M1 left open (fixture-driven). M2b: the AO-8 keyboard and accessibility checks (ao_terminal_keyboard, its own side page; check names start
with AO-K). Its presses: the bar's Emergency Stop and the Risk card's Emergency Stop row, each pressed to open its confirmation only (Escape then closes it;
Confirm is never clicked or released on: AO-K10 holds a mouse button and then Space down on it and releases them off it), the section buttons, and SYSTEM
toggled by Enter; M2c adds the Keyboard help button and its Close button (AO's own) and a mouse button held on SYSTEM and released off the bar (AO-K12d,
never a click on SYSTEM); its keys are real CDP key events (Tab, Alt+1..4, Escape, Enter, Space, ?, Backspace); it shows the legacy detail modal by its
class (no request) to measure it.

Every check runs in a side page: risk_controls_panel_flows.Side, a second headless Edge with its own temporary profile, opened and closed by the flow. The main
page, its viewport, emulated media, focus, scroll, folds and stored layout preference are never touched, so the next flow (paper_bot) finds the main page
exactly as risk_controls left it. Inside the side page every state a check changes (viewport, section, folds, scroll, the injected fixture) is put back before
the next check, and the page is closed at the end. Nothing here confirms a safety action or presses a Paper Auto, order, watchlist or Trade Review control,
and nothing is written through any route: the presses are the four section buttons and two fold summaries, with a real pointer, AO-L16's one scripted click
on the hidden legacy ACTIVITY navigation tab (as another module switches a tab; a navigation tab, not a control), and AO-L17's one real pointer press on the
bar's Emergency Stop, which only opens its confirmation (sends nothing; "Confirm Emergency Stop" is never pressed). The side page loads the app like a user does (its
default ticker is subscribed, the legacy load-time reads and the dashboard's own load-time POST run), so "no POST" is measured over the flow's own interactions
after the page settled. Check names start with AO-L.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from browser_tests.risk_controls_panel_flows import Side

SECTIONS = ("trade", "positions", "activity", "more")
HOST = {"trade": "trader", "positions": "paper", "activity": "alerts", "more": "settings"}
LABEL = {"trade": "TRADE", "positions": "POSITIONS", "activity": "ACTIVITY", "more": "MORE"}
STOP = "#pui-status .pui-bar-stop"                    # the status bar's Emergency Stop: located to read its box and state, never pressed
FEED = '#pui-status [data-ao-bar="feed"]'
# the reads the shell and its panels already make of the execution and safety API (GET only); AO adds none
EXEC_READS = ("GET /api/execution", "GET /api/execution/status", "GET /api/execution/activity", "GET /api/execution/positions", "GET /api/execution/intents",
              "GET /api/execution/findings", "GET /api/execution-safety", "GET /api/execution-safety/events")
# the page's own periodic reads (app.js, setup alerts, Risk Controls, Paper Bot, the validation panel, TRADE's Bot Activity / Decision Flow / exposure reads and the
# 30 s POSITIONS and ACTIVITY refreshes): left out of the "an AO-only interaction sends nothing" windows, as the harness's POLLING list does for user actions
AO_POLLS = ("/api/health", "/api/ai/usage", "/api/alerts", "/api/market/overview", "/api/watchlist", "/api/ops", "/api/setups/alerts", "/api/setups/events",
            "/api/execution-safety", "/api/execution/status", "/api/execution/activity", "/api/execution/positions", "/api/execution/intents", "/api/execution/findings",
            "/api/proposals/history", "/api/forward-validation", "/api/unified-portfolio", "/api/decision-flow", "/api/account-refresh", "/api/strategy-registry")
AO_JS = r"""(() => { if (window.__ao) return true; window.__ao = 1;
  window.__aoBox = (sel) => { const e = document.querySelector(sel); if (!e) return null; const b = e.getBoundingClientRect(); const s = getComputedStyle(e);
    const x = b.left + b.width / 2, y = b.top + b.height / 2; const at = document.elementFromPoint(x, y);
    return { top: Math.round(b.top), bottom: Math.round(b.bottom), w: Math.round(b.width), h: Math.round(b.height), vh: innerHeight, vis: b.width > 0 && b.height > 0 && s.visibility !== 'hidden' && s.display !== 'none',
             hit: !!at && !!at.closest(sel), disabled: !!e.disabled }; };
  window.__aoInView = (sel) => { const e = document.querySelector(sel); if (!e) return false; const b = e.getBoundingClientRect(); return b.width > 0 && b.top >= 0 && b.bottom <= innerHeight + 1; };
  window.__aoOverflow = () => document.documentElement.scrollWidth > innerWidth + 1;
  window.__aoRows = () => new Set([...document.getElementById('pui-status').children].filter((e) => e.getBoundingClientRect().height > 0)
    .map((e) => { const b = e.getBoundingClientRect(); return Math.round((b.top + b.height / 2) / 6); })).size;   // flex lines: items of one line share a centre
  window.__aoWhere = () => { const nav = document.querySelector('#pui-nav button.active'); return [document.body.dataset.puiSection, location.hash, nav ? nav.dataset.puiNav : null, document.title,
    (window.TraderView && TraderView.state && TraderView.state.active) || null]; };
  return true; })()"""


def _ao_world():
    """The state the later flows depend on, read without a request: READY episodes (paper_bot's single entry), intents, broker POSTs, the mode, the safety flags."""
    from api.routes.trader_view import stream
    st = stream()
    xsvc = st.execution
    rec = st.safety.store.state()
    default = (st.symbols() or {}).get("default")
    return {"ready": sorted((e.symbol, e.state) for e in st.setups.store.open_episodes() if e.state == "READY"), "intents": len(xsvc.store.intents()),
            "broker_posts": xsvc.broker.wire().post_count(), "mode": xsvc.mode()["mode"], "kill": bool(rec.kill_active), "pause": bool(rec.pause_active),
            "daily_halt": bool(rec.daily_halt_active), "default": default, "default_setup": st.setups.current(default).state if default else None}


def _net(s, since, method=None):
    """The side page's requests from the CDP Network log after event index `since`: 'METHOD /path' (query dropped)."""
    out = []
    for e in s.b.events[since:]:
        if e.get("method") != "Network.requestWillBeSent" or "sessionId" in e:
            continue
        req = e["params"]["request"]
        url = req.get("url", "")
        if "//" not in url or "/api/" not in url:
            continue
        if method is None or req.get("method") == method:
            out.append(f'{req.get("method", "GET")} /{url.split("//", 1)[1].split("/", 1)[1].split("?", 1)[0]}')
    return out


def _frames(s, since, kind):
    """How many websocket messages of `kind` (subscribe / unsubscribe) the side page sent after event index `since`."""
    n = 0
    for e in s.b.events[since:]:
        if e.get("method") == "Network.webSocketFrameSent" and "sessionId" not in e:
            try:
                n += json.loads(e["params"]["response"]["payloadData"]).get("type") == kind
            except (ValueError, KeyError, TypeError, AttributeError):
                pass                                                               # not a JSON message of the Trader View protocol
    return n


def _not_polls(reqs):
    return [r for r in reqs if not any(r.split(" ", 1)[1].startswith(p) for p in AO_POLLS)]


def _viewport(s, w, h, mobile=False):
    if mobile:
        s.b.send("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": True})
        s.b.width, s.b.height = w, h
    else:
        s.b.viewport(w, h)                                                         # desktop metrics (mobile off): also the way back from mobile emulation
    s.pump(0.6)


def _nav(s, sec, timeout=30):
    """One real pointer press on one of the four section buttons (a navigation control, not a safety one). Never pressed again: a press that missed
    (for example because the layout moved under it) fails the flow."""
    if not s.press(f'#pui-nav [data-pui-nav="{sec}"]'):
        raise RuntimeError(f"the {LABEL[sec]} button could not be pressed")
    s.wait(f"document.body.dataset.puiSection === '{sec}' && document.getElementById('tab-{HOST[sec]}').classList.contains('active')", timeout, f"{LABEL[sec]} shown")
    s.pump(0.3)


# the boxes of the status bar's Emergency Stop and the four section buttons, in viewport pixels [left, top, width, height] (the page scrolled to its top), the
# bar's height, and (for the record only) the bottom of the page header above the bar
BOXES_JS = ("(() => { window.scrollTo(0, 0); const r = (e) => { if (!e) return null; const b = e.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), "
            "Math.round(b.width), Math.round(b.height)]; }; const o = { stop: r(document.querySelector('#pui-status .pui-bar-stop')), "
            "bar_height: Math.round(document.getElementById('pui-status').getBoundingClientRect().height), "
            "header_bottom: Math.round(document.querySelector('header.topbar').getBoundingClientRect().bottom) }; "
            "for (const k of ['trade', 'positions', 'activity', 'more']) o[k] = r(document.querySelector(`#pui-nav [data-pui-nav=\"${k}\"]`)); return o; })()")
# the reads that change the status bar's own segments (the Paper Bot status: PAPER, MARKET, SYSTEM, AUTO; the gate: SYSTEM; Bot Activity: ENGINE), held at
# the network until the first paint is measured
BAR_READS = ("/api/execution/status", "/api/execution-safety", "/api/execution/activity")
# the page header above the bar (app.js, not edited): its two pills start as "connecting…" and "AI usage: —" and take their read texts at load; at 390 px those
# texts wrap and change the header's height. They are not the bar's reads, so the first paint is measured once they have landed (the bar's reads still held)
HEADER_SETTLED = ("(() => { const a = document.getElementById('status-pill'), b = document.getElementById('ai-usage-pill'); "
                  "return !!a && !!b && a.textContent.trim() !== 'connecting…' && b.textContent.trim() !== 'AI usage: —'; })()")
# AO-L15's positive control: a style added before the page's own scripts mount the shell (a DOMContentLoaded listener registered first) that puts the bar back
# as it was before the reserved widths: no reserved width (FEED's earlier 14 em only), and the ENGINE cue shown only once a read reports a condition (amber)
# and free to wrap, as the earlier code rendered it (its text is today's, shorter one). Injected into that one page load only
PROBE_NO_RESERVED_WIDTHS = ("document.addEventListener('DOMContentLoaded', () => { const st = document.createElement('style'); st.id = 'ao-probe-widths'; "
                            "st.textContent = '#pui-status .pui-seg { min-width: auto; justify-content: normal; } #pui-status .ao-feed { min-width: 14em; justify-content: center; } "
                            "#pui-status [data-ao-bar=\"engine\"] { white-space: normal; } #pui-status [data-ao-bar=\"engine\"]:not(.warn) { display: none; }'; "
                            "document.head.appendChild(st); }, { once: true });")
BAR_KEYS = ("stop", "trade", "positions", "activity", "more", "bar_height")
# whether the bar's SYSTEM text comes from a fresh HALTED gate alone (the one case the failed-read note leaves SYSTEM out, Final Review m2a2 M-1): the page's
# own effective view, read through the shell's pure effectiveSafety() and Risk Controls' pure status()
GATE_HALTED_FRESH = "(() => { const v = ProductUI.effectiveSafety(RiskControls.state.data, RiskControls.status()); return !!v && !v.uncertain && v.state === 'HALTED'; })()"
PB_NOTE = re.compile(r"Paper Bot status: last known · read failed at \d\d:\d\d UTC · PAPER, MARKET, "
                     r"(?:(?P<sys>SYSTEM and AUTO)|AUTO and the SYSTEM details other than the safety gate) show the last read")


def _sequence(s, probe=False, failed_read=False):
    """The boxes from the bar's first paint (its own reads held) through the first reads, the first Bot Activity read included, and every section switch, in
    the side page at its current size. Returns (boxes, moved, the bar's text at first paint, after the reads)."""
    s.rules[:] = [lambda method, url, stage, p: "hold" if stage == "request" and method == "GET" and url.split("?", 1)[0].endswith(BAR_READS) else None]
    s.intercept(api=True)
    if probe:
        s.inject(PROBE_NO_RESERVED_WIDTHS)
    try:
        s.open("/")                                                                # TRADE; open() returns once the bar has painted
    finally:
        if probe:
            s.uninject()                                                           # the next page load is the product's own
    s.wait(HEADER_SETTLED, 30, "the page header's two pills read (above the bar; not one of the bar's reads)")
    held = lambda: sorted({"/" + x["url"].split("?", 1)[0].split("//", 1)[1].split("/", 1)[1] for x in s.held})   # noqa: E731
    end = time.time() + 30
    while not {"/api/execution/status", "/api/execution-safety"} <= set(held()) and time.time() < end:
        s.pump(0.2)                                                                # the Paper Bot status and gate reads are on their way, and held
    seq = {"first_paint": s.js(BOXES_JS), "held_reads": held(), "probe_style": bool(s.js("!!document.getElementById('ao-probe-widths')"))}
    first_text = (s.text("#pui-status") or "")[:200]
    s.release()                                                                    # the bar's reads go on, unchanged
    s.rules[:] = []
    s.wait("!!window.TraderView && TraderView.state.conn === 'CONNECTED' && !!(window.RiskControls && RiskControls.state.data) && !!(window.PaperBot && PaperBot.state.data) && "
           "!!ProductUI.state.botAct && /ENGINE · .+ · \\d\\d:\\d\\d UTC/.test(document.querySelector('#pui-status [data-ao-bar=\"engine\"]').innerText)", 60,
           "the first reads, the Bot Activity read included, shown in the bar")
    s.pump(2.3)
    seq["after_first_reads"] = s.js(BOXES_JS)
    read_text = (s.text("#pui-status") or "")[:200]
    for sec in ("positions", "activity", "more", "trade"):
        _nav(s, sec)
        s.pump(2.3)                                                                # the next 2 s tick renders this section's feed cue
        seq[f"after_{sec}"] = s.js(BOXES_JS)
    failed = None
    if failed_read:
        # FR-3: a failed Paper Bot status read (the request failed at the network, as a dropped connection would; nothing is written). Its line goes on the
        # bar's message line, below the Stop's line: the Stop must not move; the bar grows by that line while it shows (recorded), then all is back after
        # the next successful read (paper_bot.js reads every 10 s)
        s.rules[:] = [lambda method, url, stage, p: "fail" if stage == "request" and method == "GET" and url.split("?", 1)[0].endswith("/api/execution/status") else None]
        s.wait("!!(window.PaperBot && PaperBot.state.error && PaperBot.state.error.indexOf('Paper bot status unavailable') === 0)", 30, "a failed Paper Bot status read")
        s.pump(4.3)                                                                # two 2 s ticks: the failure noted, then its time shown
        failed = {"boxes": s.js(BOXES_JS), "line": (s.text('#pui-status [data-ao-bar="paper-bot"]') or "").strip(),
                  "gate_halted_fresh": s.js(GATE_HALTED_FRESH), "segments": [(s.text(f'#pui-status [data-pui-seg="{k}"]') or "").strip() for k in ("paper", "market", "system", "auto")]}
        s.rules[:] = []
        s.wait("!!(window.PaperBot && PaperBot.state.data && !PaperBot.state.error)", 30, "the Paper Bot status read again")
        s.pump(2.3)
        seq["after_paper_bot_recovered"] = s.js(BOXES_JS)
    s.intercept()                                                                  # Fetch off again (nothing is held)
    base = seq["first_paint"]
    moved = [[step, k, base[k], box[k]] for step, box in seq.items() if isinstance(box, dict) for k in BAR_KEYS
             if base.get(k) is None or box.get(k) is None or (any(abs(a - b) > 1 for a, b in zip(base[k], box[k])) if isinstance(base[k], list) else abs(base[k] - box[k]) > 1)]
    if failed is not None:
        seq["failed_paper_bot_read"] = failed                                      # after the moved list: only its Stop box is judged (AO-L15f)
    return seq, moved, first_text, read_text


def _stability(c, s, w, h, mobile):
    """AO-L15: at one width, the Emergency Stop and the four section buttons do not move by more than 1 px from the bar's first paint (its placeholders, the
    bar's own reads held) through the first reads, the first Bot Activity read included, and every section switch. The same sequence runs first on the bar
    as it was before the reserved widths (AO-L15c, the positive control: it must move, so the measurement sees a shift); both box sets are in the timings."""
    _viewport(s, w, h, mobile)
    name = f"{w}x{h}{' (mobile emulation)' if mobile else ''}"
    cseq, cmoved, _, _ = _sequence(s, probe=True)
    c.r.timings[f"ao_boxes_{w}x{h}_before_reserved_widths"] = cseq
    c.r.check(f"AO-L15c {name}, the positive control: the same sequence on the bar as it was before the reserved widths (a probe style in that one page load: "
              "no reserved width, the ENGINE cue only once a read reports a condition) moves the Emergency Stop, a section button or the bar's height by more than "
              "1 px (before / after: timings ao_boxes_*)", cseq["probe_style"] is True and cmoved != [], {"moved": cmoved, "probe_style": cseq["probe_style"]})
    seq, moved, first_text, read_text = _sequence(s, failed_read=mobile)
    c.r.timings[f"ao_moved_{w}x{h}"] = {"before_reserved_widths": cmoved, "with_reserved_widths": moved}
    if mobile:
        f = seq.get("failed_paper_bot_read") or {}
        fb = f.get("boxes") or {}
        note = PB_NOTE.fullmatch(f.get("line") or "")
        c.r.check(f"AO-L15f {name} (FR-3, Final Review m2a2 M-1): a failed Paper Bot status read (failed at the network, nothing written) puts its 'last known' line "
                  "on the bar's message line, naming PAPER, MARKET and AUTO, and SYSTEM (under a fresh HALTED gate, which alone sets SYSTEM's text: the SYSTEM "
                  "details other than the safety gate, QA m2a3 M1), and leaves the Emergency "
                  "Stop where it was (within 1 px); the bar grows by that line while it shows; after the next successful read every box is back (part of AO-L15's moved list)",
                  bool(fb.get("stop")) and all(abs(a - b) <= 1 for a, b in zip(seq["first_paint"]["stop"], fb["stop"])) and bool(note)
                  and isinstance(f.get("gate_halted_fresh"), bool) and (note.group("sys") is None) == f.get("gate_halted_fresh"),
                  {"stop_before_and_during": [seq["first_paint"]["stop"], fb.get("stop")], "bar_height_before_and_during": [seq["first_paint"]["bar_height"], fb.get("bar_height")],
                   "line": f.get("line"), "gate_halted_fresh": f.get("gate_halted_fresh"), "segments": f.get("segments")})
    c.r.check(f"AO-L15 {name}: from the bar's first paint (its own reads held) through the first reads, the first Bot Activity read and every section switch, the "
              "Emergency Stop, the four section buttons and the bar's height move by no more than 1 px (the boxes are in timings ao_boxes_*)",
              {"/api/execution/status", "/api/execution-safety"} <= set(seq["held_reads"]) and seq["probe_style"] is False and moved == [],
              {"moved": moved, "held_reads": seq["held_reads"], "first_paint_bar": first_text, "after_reads_bar": read_text})
    c.r.timings[f"ao_boxes_{w}x{h}"] = seq
    return seq


def _trade_ready(s, timeout=60):
    s.wait("!!window.TraderView && TraderView.state.candles > 0 && TraderView.state.conn === 'CONNECTED' && !!(window.RiskControls && RiskControls.state.data) && "
           "!!(window.PaperBot && PaperBot.state.data) && !!document.querySelector('#pui-cards [data-pui-controls]') && !!ProductUI.state.botAct", timeout,
           "TRADE with live payloads, the Bot Activity read included (the ENGINE cue settles the bar's height)")
    s.pump(2.3)                                                                    # one 2 s tick after the data arrived


def ao_terminal_layout(c):
    """Task AO M2a: the bar's layout held from its first paint through the first reads and every section switch at 1280x720 and 390 px (AO-L15, with its
    positive control AO-L15c), the sticky status bar and its Stop in every section and width (AC1.1, AC5.1), section history with Back and the subscription count of a TRADE
    click (AC1.2), the title (AC1.3), folds across the real 30 s rebuild (AC1.5), the never-read risk status (AC5.2), the feed cue with a dropped stream (AC5.3),
    no POST and no new safety or execution read over AO's interactions (AC5.5), the Risk card's daily loss and the ENGINE cue against the page's own payloads,
    the bar height at 1280x720, the wide-screen ACTIVITY, the Trade Review linkage line and Dismiss note (AC3.4, fixture-driven), and at 390x500 the bar
    Stop's confirmation brought into view (AO-L17). Read only: the one safety control touched is the bar's Emergency Stop, pressed once to open its
    confirmation (which sends nothing); its confirm button is never pressed."""
    w0 = _ao_world()
    s = Side(c, 1600, 900)
    subs, errors = None, None
    try:
        _stability(c, s, 1280, 720, False)
        _stability(c, s, 390, 844, True)
        _viewport(s, 1600, 900)
        _layout_checks(c, s)
        subs, errors = _frames(s, 0, "subscribe"), s.b.js_errors()                  # read before the page is closed
    finally:
        s.close()
    w1 = _ao_world()
    if errors is not None:
        c.r.check("AO-L14 the side page raised no uncaught script error during the flow (its load included)", errors == [], errors[:5])
    keys = ("ready", "intents", "broker_posts", "mode", "kill", "pause", "daily_halt")
    c.r.check("AO-L00 the side page changed nothing a later flow depends on: READY episodes, order intents, broker POSTs, Paper Auto's mode and the kill, pause and "
              "daily-halt flags as before (the default ticker, its setup state before and after, and the side page's subscribe messages are in the detail)",
              {k: w0[k] for k in keys} == {k: w1[k] for k in keys}, {"before": w0, "after": w1, "side_page_subscribe_messages": subs})


def _layout_checks(c, s):
    # ---- AO-L06 (AC5.2): a page whose Risk Controls panel never mounted (no TRADE yet) ------------------------------------------------------------------
    s.open("/#positions")
    s.js(AO_JS)
    s.wait("document.body.dataset.puiSection === 'positions' && !!(window.PaperBot && PaperBot.state.data)", 30, "POSITIONS with the Paper Bot status")
    s.pump(2.5)
    bar, feed = s.text("#pui-status"), (s.text(FEED) or "").strip()
    mounted, attention = s.js("!!(window.RiskControls && RiskControls.state.el)"), s.js("!!(PaperBot.state.data && PaperBot.state.data.attention)")
    want = "NEW AUTOMATIC ENTRIES STOPPED" if attention else "RISK STATUS NOT LOADED YET"      # the executor's own stop outranks the gate (systemModel)
    polled = s.js("PaperBot.state.timer != null")
    c.r.check("AO-L06 a fresh POSITIONS load (Risk Controls never mounted, no TRADE yet): the bar reads RISK STATUS NOT LOADED YET (the executor's own stop when "
              "attention is set), never RISK STATUS UNCERTAIN, and FEED NOT STARTED; Paper Bot is not polled yet, and the bar says its status is read on POSITIONS "
              "only (Final Review m2a3 L-1)",
              mounted is False and want in bar and "RISK STATUS UNCERTAIN" not in bar and feed == "FEED NOT STARTED" and polled is False
              and "Paper Bot status: read on POSITIONS only, until TRADE opens" in bar, [mounted, attention, feed, polled, bar[:400]])
    _nav(s, "trade")
    _trade_ready(s)
    bar = s.text("#pui-status")
    c.r.check("AO-L06b once TRADE opened and the panel read the server, NOT LOADED YET is gone and the feed reads FEED CONNECTED (never 'streaming': the subscribe "
              "message was sent, not proven accepted), neutral, with candles shown",
              "NOT LOADED YET" not in bar and (s.text(FEED) or "").strip() == "FEED CONNECTED" and "read on POSITIONS only" not in bar
              and s.js(f"!document.querySelector({json.dumps(FEED)}).classList.contains('ok') && TraderView.state.candles > 0") is True, bar[:300])
    mark = len(s.b.events)                                                        # the load settled: AO's own interactions start here (AO-L08)

    # ---- AO-L02 / AO-L03 (AC1.2, AC1.3): TRADE -> POSITIONS -> ACTIVITY, Back twice; the subscription count of a plain TRADE click ------------------------
    n0, f0 = s.js("history.length"), len(s.b.events)
    steps = [s.js("__aoWhere()")]
    for sec in ("positions", "activity"):
        _nav(s, sec)
        steps.append(s.js("__aoWhere()"))
    n1 = s.js("history.length")
    for sec in ("positions", "trade"):
        s.js("history.back()")
        s.wait(f"document.body.dataset.puiSection === '{sec}' && location.hash === '#{sec}'", 20, f"Back to {LABEL[sec]}")
        s.pump(0.6)
        steps.append(s.js("__aoWhere()"))
    _trade_ready(s)
    s.pump(1.0)
    back_sub, back_unsub = _frames(s, f0, "subscribe"), _frames(s, f0, "unsubscribe")
    back_posts = _net(s, f0, "POST")
    f1 = len(s.b.events)
    _nav(s, "positions")
    _nav(s, "trade")
    _trade_ready(s)
    s.pump(1.0)
    click_sub, click_unsub = _frames(s, f1, "subscribe"), _frames(s, f1, "unsubscribe")
    order = ["trade", "positions", "activity", "positions", "trade"]
    shape = [[st[0], st[1], st[2]] for st in steps]
    c.r.check("AO-L02 TRADE -> POSITIONS -> ACTIVITY by the nav, then Back twice, returns to TRADE: each step moves the hash and the active nav item, the two moves "
              "added two history entries, no POST, and the way back to TRADE sent as many subscribe and unsubscribe messages as a plain POSITIONS -> TRADE click (one each)",
              shape == [[x, f"#{x}", x] for x in order] and n1 - n0 == 2 and back_posts == [] and back_sub == click_sub and back_unsub == click_unsub
              and click_sub == 1 and click_unsub == 1,
              {"steps": shape, "history": [n0, n1], "posts": back_posts, "frames_back_sub_unsub_click_sub_unsub": [back_sub, back_unsub, click_sub, click_unsub]})
    titles = [st[3] for st in steps]
    c.r.check("AO-L03 the document title names the section shown, and the ticker on TRADE",
              all(t.startswith(LABEL[x] + " · ") for t, x in zip(titles, order)) and all(st[4] and f"TRADE · {st[4]} · " in st[3] for st in steps if st[0] == "trade"), titles)

    # ---- AO-L16 (FR-11): a tab another module switches (a setup alert, Trader View's Research action, the bar Stop's switch to TRADE do this): the hidden
    # legacy ACTIVITY tab button is clicked as such a module does; nothing else is pressed. The hash, the title and the active nav item follow (one new
    # history entry); Back returns to TRADE through the popstate line
    n2, f2 = s.js("history.length"), len(s.b.events)
    s.js("document.querySelector('.tab-btn[data-tab=\"alerts\"]').click(); true")  # a navigation tab (the ACTIVITY section's host), not a control
    s.wait("document.getElementById('tab-alerts').classList.contains('active') && location.hash === '#activity'", 10, "the cross-navigation shown")
    s.pump(0.6)
    cross, n3 = s.js("__aoWhere()"), s.js("history.length")
    s.js("history.back()")
    s.wait("document.body.dataset.puiSection === 'trade' && location.hash === '#trade' && document.getElementById('tab-trader').classList.contains('active')", 20,
           "Back to TRADE after the cross-navigation")
    _trade_ready(s)
    back_where, cross_posts = s.js("__aoWhere()"), _net(s, f2, "POST")
    c.r.check("AO-L16 a tab another module switches (the hidden legacy ACTIVITY tab button, clicked as a module does): the hash, the title and the active nav item "
              "follow with one new history entry, Back returns to TRADE with all three in step, and no POST",
              cross[0] == "activity" and cross[1] == "#activity" and cross[2] == "activity" and str(cross[3]).startswith("ACTIVITY · ") and n3 - n2 == 1
              and back_where[0] == "trade" and back_where[1] == "#trade" and back_where[2] == "trade" and str(back_where[3]).startswith("TRADE · ") and cross_posts == [],
              {"cross": cross, "history": [n2, n3], "back": back_where, "posts": cross_posts})

    # ---- AO-L01 / AO-L05 (AC1.1, AC5.1): the Stop in every section and width, at the top and scrolled to the end -------------------------------------------
    # 1600x900 and 1920x1080 too (QA-m2a-09, FR-13): from about 1522 px wide the Stop sits on the bar's first line (design section 6, D-M2-6)
    for w, h, mobile in ((1280, 720, False), (1024, 768, False), (768, 1024, False), (390, 844, True), (1600, 900, False), (1920, 1080, False)):
        _viewport(s, w, h, mobile)
        seen = {}
        for sec in SECTIONS:
            _nav(s, sec)
            top = s.js(f"__aoBox('{STOP}')")
            s.js("window.scrollTo(0, document.documentElement.scrollHeight); true")
            s.pump(0.4)
            end, scrolled, tall = s.js(f"__aoBox('{STOP}')"), s.js("Math.round(scrollY)"), s.js("document.documentElement.scrollHeight > innerHeight + 2")
            s.js("window.scrollTo(0, 0); true")
            s.pump(0.2)
            seen[sec] = [top, end, scrolled, tall]
        ok = lambda b: bool(b) and b["vis"] and b["hit"] and not b["disabled"] and b["top"] >= 0 and b["bottom"] <= b["vh"] + 1   # noqa: E731
        name = f"{w}x{h}{' (mobile emulation)' if mobile else ''}"
        c.r.check(f"AO-L05 {name}: the status bar's Emergency Stop is visible, enabled, not covered and in view in TRADE, POSITIONS, ACTIVITY and MORE, at the top and scrolled to the end",
                  all(ok(v[0]) and ok(v[1]) for v in seen.values()), seen)
        if (w, h) in ((1280, 720), (768, 1024)):
            c.r.check(f"AO-L01 {name}: after scrolling each section to its end (a taller page scrolls), the Emergency Stop is inside the viewport (the sticky status bar)",
                      all(ok(v[1]) and (v[2] > 0 or not v[3]) for v in seen.values()), {k: [v[1], v[2], v[3]] for k, v in seen.items()})
    _viewport(s, 1600, 900)
    _nav(s, "trade")
    _trade_ready(s)

    # ---- AO-L13: the status bar's height at 1280x720 with AO (its items and reserved widths) and as on main (both off: a probe style, removed at once) --------
    _viewport(s, 1280, 720)
    s.pump(2.3)
    h_with, rows_with = s.js("Math.round(document.getElementById('pui-status').getBoundingClientRect().height)"), s.js("__aoRows()")
    s.js("(() => { const st = document.createElement('style'); st.id = 'ao-probe-style'; st.textContent = '#pui-status [data-ao-bar] { display: none; } "
         "#pui-status .pui-seg { min-width: auto; justify-content: normal; }'; document.head.appendChild(st); return true; })()")
    h_without, rows_without = s.js("Math.round(document.getElementById('pui-status').getBoundingClientRect().height)"), s.js("__aoRows()")
    s.js("document.getElementById('ao-probe-style').remove(); true")
    s.pump(0.2)
    inview = [s.js(f"__aoInView('{STOP}')"), s.js("__aoInView('#pui-status [data-pui-auto]')"), s.js("__aoOverflow()")]
    # the Risk card's Stop control: recorded only. Its in-view contract is the product_ui flow's 1280x720 check on the main page (Trading allowed); here
    # the gate may still hold the daily-loss halt risk_controls latched, and the card's longer stopped text moves its rows
    card_stop = [s.js("__aoInView('#pui-cards [data-pui=\"stop\"], #pui-cards [data-pui=\"clear\"]')"), s.js("(RiskControls.state.data || {}).state || null")]
    c.r.timings["ao_bar_1280x720"] = {"with_ao_px": h_with, "rows_with_ao": rows_with, "as_on_main_px": h_without, "rows_as_on_main": rows_without}
    c.r.check("AO-L13 1280x720 TRADE: the status bar's height and rows with AO and as on main (the AO items and reserved widths off) are measured (timings "
              "ao_bar_1280x720); the bar's Stop and AUTO stay in view and nothing overflows", inview == [True, True, False],
              {"height_px_with_without": [h_with, h_without], "rows_with_without": [rows_with, rows_without], "stop_auto_overflow": inview,
               "risk_card_stop_in_view_and_gate": card_stop})
    _shot(c, s, "ao_m2_bar_1280")
    _viewport(s, 1600, 900)

    # ---- AO-L11: the Risk card's daily loss and the stop / pause metadata against the page's own server view ------------------------------------------------
    sv, unc = s.js("RiskControls.state.data"), s.js("RiskControls.status().uncertain")
    daily = (sv or {}).get("daily_loss") or {}
    line = s.text('#pui-cards [data-ao-risk-line="daily"]').strip()
    meter = s.js("(() => { const m = document.querySelector('#pui-cards [data-ao-risk-line=\"daily\"] meter'); return m ? [m.getAttribute('value'), m.getAttribute('max')] : null; })()")
    thr = daily.get("threshold_pct")
    if unc:
        want_daily = line.startswith("Daily loss: unknown")
    elif daily.get("status") == "TRIGGERED":
        want_daily = line.startswith("Daily loss limit reached") and (thr is None or f"(limit {float(thr):.2f}%)" in line)
    elif daily.get("status") == "OK" and daily.get("daily_loss_pct") is not None and thr:
        want_daily = line == f"Daily loss {float(daily['daily_loss_pct']):.2f}% of the {float(thr):.2f}% limit" and meter == [f"{min(max(float(daily['daily_loss_pct']), 0), float(thr)):.2f}", f"{float(thr):.2f}"]
    else:
        want_daily = line.startswith("Daily loss unavailable") or (not daily.get("status") and line == "")
    kill_on = bool(((sv or {}).get("kill_switch") or {}).get("active")) and not unc
    kill_line = s.text('#pui-cards [data-ao-risk-line="kill"]').strip()
    bar_stop = (s.text('#pui-status [data-ao-bar="stop-active"]') or "").strip()
    pause_on = bool(((sv or {}).get("no_new_entries") or {}).get("active")) and not unc
    c.r.check("AO-L11 the Risk card's daily-loss line matches the page's own server view, and the Emergency Stop / pause metadata show exactly when that fresh view "
              "shows them (in the bar too for the stop)",
              want_daily and (kill_line.startswith("Emergency Stop active") == kill_on) and (bool(bar_stop) == kill_on) and (bool(s.text('#pui-cards [data-ao-risk-line="pause"]').strip()) == pause_on),
              {"daily": daily, "line": line, "meter": meter, "kill": [kill_on, kill_line, bar_stop], "pause": pause_on, "uncertain": unc})
    _shot(c, s, "ao_m2_risk_card", '#pui-cards [data-pui-card="risk"]')

    # ---- AO-L12: the ENGINE cue against the page's own Bot Activity payload; it never reads as a stop or a pause ---------------------------------------------
    s.wait("!!ProductUI.state.botAct", 30, "Bot Activity read")
    s.pump(2.3)
    act = s.js("ProductUI.state.botAct") or {}
    worker, ar = act.get("worker") or {}, act.get("auto_run") or {}
    cue_expected = worker.get("state") in ("STOPPED", "STALE", "STANDBY", "DISABLED", "ERROR") or bool((ar.get("supervisor") or {}).get("last_error")) \
        or ((ar.get("preflight") or {}).get("status") not in (None, "", "READY")) or bool((ar.get("startup") or {}).get("demoted"))
    cue = (s.text('#pui-status [data-ao-bar="engine"]') or "").strip()
    amber = s.js("(() => { const e = document.querySelector('#pui-status [data-ao-bar=\"engine\"]'); return !!e && e.classList.contains('warn'); })()")
    old = cue.startswith("ENGINE · last known ")                                   # FR-2: a read over 30 s old or failed says so in its text
    c.r.check("AO-L12 the ENGINE segment reads the Bot Activity payload's worker state, or its first reported condition, with the read time; amber exactly when "
              "the payload reports a worker, supervisor, preflight or start-up condition, a state the page does not know, or the read is old ('last known' in the "
              "text); never a stop, a pause or an exit",
              amber == (cue_expected or old or worker.get("state") not in ("RUNNING", "IDLE", "STARTING", "STOPPED", "STALE", "STANDBY", "DISABLED", "ERROR"))
              and bool(re.fullmatch(r"ENGINE · .+ · \d\d:\d\d UTC", cue)) and not re.search(r"(?i)STOPPED|Trading stopped|paus|exit", cue),
              {"cue": cue, "amber": amber, "worker": worker.get("state"), "label": worker.get("label"), "preflight": (ar.get("preflight") or {}).get("status")})

    # ---- AO-L07 (AC5.3): the feed cue with a dropped stream, in every section -----------------------------------------------------------------------------
    _nav(s, "positions")
    s.wait("TraderView.state.visible === false", 10, "Trader View hidden")
    s.js("TraderView.dropSocket(); true")
    s.wait("TraderView.state.connState === 'disconnected'", 15, "the stream closed while TRADE is hidden (no reconnect outside TRADE)")
    feeds = {}
    for sec in ("positions", "activity", "more"):
        _nav(s, sec)
        s.js("ProductUI.renderStatus(); true")                                     # a render, not an action
        feeds[sec] = (s.text(FEED) or "").strip()
    _nav(s, "trade")
    s.wait("TraderView.state.connState === 'connected'", 30, "the stream reconnected on TRADE")
    s.pump(2.3)
    # trader_view.js (not edited): activate() after a drop outside TRADE reconnects without re-subscribing the active ticker, so no data arrives; the cue
    # must say so, never CONNECTED. A plain POSITIONS -> TRADE round trip (activate() with the socket open) subscribes it again
    back, back_sub = (s.text(FEED) or "").strip(), s.js("TraderView.state.subscribed === TraderView.state.active")
    if not back_sub:
        _nav(s, "positions")
        _nav(s, "trade")
    s.wait("TraderView.state.connState === 'connected' && TraderView.state.subscribed === TraderView.state.active", 30, "the stream subscribed on TRADE")
    s.pump(2.3)
    resub = (s.text(FEED) or "").strip()
    s.js("TraderView.dropSocket(); true")
    s.wait("TraderView.state.connState !== 'connected'", 10, "the stream dropped on TRADE")
    s.js("ProductUI.renderStatus(); true")
    dropped = (s.text(FEED) or "").strip()
    s.wait("TraderView.state.connState === 'connected' && TraderView.state.subscribed === TraderView.state.active", 30, "the stream back on TRADE (re-subscribed on reconnect)")
    s.pump(2.3)
    c.r.check("AO-L07 a dropped stream reads FEED DISCONNECTED in POSITIONS, ACTIVITY and MORE (TraderView.dropSocket); back on TRADE the cue matches the subscription "
              "(FEED NOT SUBSCRIBED while the reconnect left the ticker unsubscribed, else FEED CONNECTED), FEED CONNECTED once subscribed, and RECONNECTING or "
              "DISCONNECTED at the next render when it drops on TRADE",
              all(v == "FEED DISCONNECTED" for v in feeds.values()) and back == ("FEED CONNECTED" if back_sub else "FEED NOT SUBSCRIBED") and resub == "FEED CONNECTED"
              and dropped in ("FEED RECONNECTING", "FEED DISCONNECTED"),
              {"hidden": feeds, "trade_after_hidden_drop": [back, back_sub], "trade_subscribed": resub, "dropped_on_trade": dropped})
    _shot(c, s, "ao_m2_feed_connected", "#pui-status")

    # ---- AO-L04 (AC1.5): an open fold stays open across the real 30 s rebuild (POSITIONS) and across the ACTIVITY rebuild ------------------------------------
    _nav(s, "positions")
    s.wait("!!document.querySelector('#pui-positions [data-pui-closed-fold] > summary')", 30, "the closed-trades fold")
    s.pump(3.0)                                                                    # the navigation's own rebuilds (positions, then the exposure read) are done
    s.press("#pui-positions [data-pui-closed-fold] > summary")
    s.wait("document.querySelector('#pui-positions [data-pui-closed-fold]').open", 5, "fold opened")
    s.js("window.__aoFold = document.querySelector('#pui-positions [data-pui-closed-fold]'); true")
    t0 = time.time()
    s.wait("document.querySelector('#pui-positions [data-pui-closed-fold]') !== window.__aoFold", 40, "the 30 s POSITIONS rebuild")
    waited = round(time.time() - t0, 1)
    s.pump(3.0)                                                                    # the rebuild's own second render (after the exposure read) is done too
    pos_open = s.js("document.querySelector('#pui-positions [data-pui-closed-fold]').open")
    s.press("#pui-positions [data-pui-closed-fold] > summary")                     # back to closed
    s.wait("!document.querySelector('#pui-positions [data-pui-closed-fold]').open", 5, "fold closed again")
    _nav(s, "activity")
    s.wait("!!document.querySelector('#pui-activity [data-pui-alerts-fold] > summary')", 30, "the legacy alerts fold")
    s.pump(3.0)                                                                    # the navigation's own ACTIVITY render (after its eight reads) is done
    m0 = len(s.b.events)
    s.press("#pui-activity [data-pui-alerts-fold] > summary")
    s.wait("document.querySelector('#pui-activity [data-pui-alerts-fold]').open", 5, "alerts fold opened")
    s.js("window.__aoFold = document.querySelector('#pui-activity [data-pui-alerts-fold]'); ProductUI.renderActivity(); true")   # the render the 30 s refresh calls
    act_open = s.js("document.querySelector('#pui-activity [data-pui-alerts-fold]') !== window.__aoFold && document.querySelector('#pui-activity [data-pui-alerts-fold]').open")
    s.pump(0.8)
    fold_reqs = _not_polls(_net(s, m0))
    s.press("#pui-activity [data-pui-alerts-fold] > summary")
    s.wait("!document.querySelector('#pui-activity [data-pui-alerts-fold]').open", 5, "alerts fold closed again")
    c.r.check("AO-L04 an open fold stays open across a rebuild: POSITIONS' closed-trades fold across the real 30 s timer rebuild, ACTIVITY's legacy alerts fold "
              "across its rebuild; both closed again", pos_open is True and act_open is True, {"positions_open": pos_open, "activity_open": act_open, "waited_s": waited})

    # ---- AO-L10: wide screen, the ACTIVITY panel in two columns at 1920 px, one column below ----------------------------------------------------------------
    side_by_side = "(() => { const t = document.querySelector('#pui-activity > .pui-timeline').getBoundingClientRect(), v = document.querySelector('#pui-activity > .pui-validation').getBoundingClientRect(); " \
                   "return [Math.round(t.right), Math.round(v.left), Math.round(t.top), Math.round(v.top), v.left >= t.right - 1 && v.top < t.bottom]; })()"
    _viewport(s, 1920, 1080)
    s.pump(0.6)
    wide, wide_over = s.js(side_by_side), s.js("__aoOverflow()")
    _shot(c, s, "ao_m2_activity_1920", "#pui-activity")
    _viewport(s, 1600, 900)
    s.pump(0.6)
    narrow, narrow_over = s.js(side_by_side), s.js("__aoOverflow()")
    c.r.check("AO-L10 1920 px: ACTIVITY's timeline and its validation panel side by side, no overflow; 1600 px: stacked as before",
              bool(wide) and wide[4] is True and wide_over is False and bool(narrow) and narrow[4] is False and narrow_over is False, {"1920": wide, "1600": narrow})

    # ---- AO-L08 (AC5.5): POSTs and safety / execution reads over AO's own interactions after load -----------------------------------------------------------
    _nav(s, "trade")
    m1 = len(s.b.events)
    s.js("ProductUI.renderStatus(); true")                                         # an AO-only interaction: the bar's render with its AO items
    s.pump(1.0)
    bar_reqs = _not_polls(_net(s, m1))
    posts = _net(s, mark, "POST")
    reads = sorted({r for r in _net(s, mark) if r.split(" ", 1)[1].startswith(("/api/execution", "/api/execution-safety"))})
    c.r.check("AO-L08 no POST over the flow's own interactions after load (CDP Network log from the mark set once the side page settled; the dashboard's load-time "
              "POST /api/insights/home comes before it); every /api/execution and /api/execution-safety read after it is one the shell or its panels already make "
              "(no latch read, no write); the ACTIVITY fold toggle and rebuild and a bar render sent nothing beyond the page's own periodic reads",
              posts == [] and set(reads) <= set(EXEC_READS) and fold_reqs == [] and bar_reqs == [], {"posts": posts, "reads": reads, "fold_window": fold_reqs, "bar_window": bar_reqs})

    # ---- AO-L09 (AC3.4, fixture-driven, last): the Trade Review linkage line and the Dismiss note; no button pressed, no request while it is applied ----------
    _nav(s, "trade")
    _trade_ready(s)
    s.js("ProductUI.expandDetails(); true")                                        # the Trade Review card is in the detail column (View details)
    s.pump(1.0)
    sym = s.js("TraderView.state.active")
    pid = "ao-m2a-fixture-proposal"
    proposal = {"symbol": sym, "proposal_id": pid, "effective_status": "REVIEWABLE", "reference_price": "100.00", "invalidation_price": "95.00", "risk_per_share": "5.00",
                "risk_budget": "50.00", "final_qty": 10, "review_state": "UNREVIEWED", "submission_status": "NOT SUBMITTED", "mode": "simulated", "disclaimer": ""}
    intent = {"intent_type": "ENTRY", "proposal_id": pid, "symbol": sym, "state": "PENDING", "attempt_count": 0, "updated_at": "2026-11-13T14:00:00+00:00"}
    m2 = len(s.b.events)
    s.js(f"(() => {{ window.__aoSavedAct = ProductUI.state.actData; ProductUI.state.actData = {{ src: {{ intents: [{json.dumps(intent)}] }}, fv: null }}; "
         f"TraderView.applyProposal({json.dumps(proposal)}); return true; }})()")
    s.wait("!!document.querySelector('#tv-proposal [data-pui-prop-link]')", 10, "the fixture's linkage line")
    link, note = (s.text("#tv-proposal [data-pui-prop-link]") or "").strip(), (s.text("#tv-proposal [data-prop-dismiss-note]") or "").strip()   # read at once
    shown = [s.visible("#tv-proposal [data-pui-prop-link]"), s.visible("#tv-proposal [data-prop-dismiss-note]")]
    s.pump(1.0)                                                                    # then a second with the fixture applied: any request it caused would show
    applied = _net(s, m2)
    c.r.check("AO-L09 (fixture-driven) the Trade Review card for a fixture proposal with a fixture ENTRY intent from it: the linkage line and the Dismiss note show as "
              "specified; no Trade Review button pressed; while the fixture is applied no POST and no request beyond the page's own periodic reads",
              link == "Paper Auto recorded an entry intent from this proposal (recorded, not sent, updated 14:00 UTC)." and note == "Dismiss records a review state only; it does not stop Paper Auto."
              and shown == [True, True] and not [r for r in applied if r.startswith("POST ")] and _not_polls(applied) == [], {"link": link, "note": note, "shown": shown, "requests": applied})
    _shot(c, s, "ao_m2_trade_review_fixture", "#tv-proposal")
    s.js("ProductUI.state.actData = window.__aoSavedAct; ProductUI.collapseDetails(); true")

    # ---- AO-L17 (Final Review m2a2 L-3, QA m2a3 LOW-1, last): at 390x500 the bar's Stop opens its confirmation; "Confirm Emergency Stop" is below the fold
    # with the page at its top (the positive control) and can be brought into view by scrolling -----------------------------------------------------------
    # The first press only: product_ui.js onClick "stop-bar" runs openBarConfirm(), which clicks the TRADE tab already shown (app.js switches nothing, Trader
    # View's activate() re-sends no subscription for the ticker it holds) and renders the confirmation; nothing is sent until "stop-bar-confirm", which is
    # never pressed here. The page is closed right after (decision 3); the confirmation also closes itself after CONFIRM_MS.
    # M2b: the page header's height is not fixed (the hidden legacy pill, D-M2b-6, changed it), so the viewport height is taken from the measurement: the
    # confirmation's bottom with the page at its top, at 390x844, less 16 px, and never below 481 (the smallest height where the bar is sticky and capped)
    _viewport(s, 390, 844, True)
    _trade_ready(s)
    m3 = len(s.b.events)
    opened = s.press('#pui-status [data-pui="stop-bar"]')                          # one real pointer press: it opens the confirmation only
    s.wait("!!document.querySelector('#pui-status [data-pui=\"stop-bar-confirm\"]')", 10, "the bar's confirmation")
    s.pump(0.6)
    CONFIRM = '#pui-status [data-pui="stop-bar-confirm"]'
    s.js("window.scrollTo(0, 0); true")
    s.pump(0.3)
    probe = s.js(f"__aoBox('{CONFIRM}')") or {}
    h17 = max(481, int(probe.get("bottom") or 0) - 16)
    _viewport(s, 390, h17, True)
    s.js("window.scrollTo(0, 0); true")                                            # the page at its top: the bar below the page header, not yet stuck
    s.pump(0.3)
    before = s.js(f"__aoBox('{CONFIRM}')")
    s.js(f"document.querySelector('{CONFIRM}').scrollIntoView({{ block: 'nearest' }}); true")   # a scroll, the way a user brings it into view
    s.pump(0.4)
    after = s.js(f"__aoBox('{CONFIRM}')")
    bar_box = s.js("(() => { const e = document.getElementById('pui-status'), cs = getComputedStyle(e); return { height: Math.round(e.getBoundingClientRect().height), "
                   "scroll_height: e.scrollHeight, max_height: cs.maxHeight, overflow_y: cs.overflowY, position: cs.position, vh: innerHeight }; })()")
    label = (s.text(CONFIRM) or "").strip()
    sent = _net(s, m3)
    frames = [_frames(s, m3, "subscribe"), _frames(s, m3, "unsubscribe")]
    outcome = s.js("RiskControls.status().outcomes.stop || null")
    ok = lambda b: bool(b) and b["vis"] and b["hit"] and not b["disabled"] and b["top"] >= 0 and b["bottom"] <= b["vh"] + 1   # noqa: E731
    c.r.check("AO-L17 390 px wide, the height from the measurement (mobile emulation, Final Review m2a2 L-3, QA m2a3 LOW-1): one press on the bar's Emergency Stop "
              "opens its confirmation only; with the page at its top 'Confirm Emergency Stop' is out of view (the positive control), and a scroll brings it into view "
              "(visible, enabled, not covered, inside the viewport), the bar capped at the viewport's height and scrolling inside itself; no POST, no request beyond "
              "the page's own periodic reads, no subscribe or unsubscribe message, no Stop outcome (nothing was sent)",
              bool(opened) and label == "Confirm Emergency Stop" and bool(before) and not ok(before) and ok(after) and bar_box["height"] <= bar_box["vh"] + 1 and bar_box["overflow_y"] == "auto"
              and not [r for r in sent if r.startswith("POST ")] and _not_polls(sent) == [] and frames == [0, 0] and outcome is None,
              {"probe_at_844": probe, "height": h17, "before": before, "after": after, "bar": bar_box, "label": label, "requests": sent, "frames_sub_unsub": frames, "outcome": outcome})
    _shot(c, s, "ao_m2_confirm_390", "#pui-status")

    # ---- AO-L17b (QA m2a4 LOW-10, last): the cap's own scrolling. At 390x481 (the smallest capped height) a failed Paper Bot status read (failed at the
    # network, as AO-L15f does; nothing written) adds its note after the open confirmation, so the stuck bar is taller than the viewport: the note is out of
    # view until the bar scrolls inside itself (without the cap a sticky bar that tall could not be scrolled at all: the positive control), and "Confirm
    # Emergency Stop" can still be brought into view. The Stop is pressed again only to open the confirmation (it may have closed itself); nothing is sent
    _viewport(s, 390, 481, True)
    m4 = len(s.b.events)
    s.rules[:] = [lambda method, url, stage, p: "fail" if stage == "request" and method == "GET" and url.split("?", 1)[0].endswith("/api/execution/status") else None]
    s.intercept(api=True)
    s.wait("!!(window.PaperBot && PaperBot.state.error && PaperBot.state.error.indexOf('Paper bot status unavailable') === 0)", 30, "a failed Paper Bot status read")
    s.pump(2.3)                                                                    # the 2 s tick shows the note
    reopened = s.press('#pui-status [data-pui="stop-bar"]')                        # opens the confirmation only, as in AO-L17
    s.wait("!!document.querySelector('#pui-status [data-pui=\"stop-bar-confirm\"]') && !!document.querySelector('#pui-status [data-ao-bar=\"paper-bot\"]')", 10,
           "the confirmation and the failed-read note")
    s.pump(0.6)
    NOTE = '#pui-status [data-ao-bar="paper-bot"]'
    s.js("window.scrollTo(0, document.documentElement.scrollHeight); true")
    s.pump(0.3)
    s.js("document.getElementById('pui-status').scrollTo(0, 0); true")             # the bar's own scroll at its top (a scroll, not a press)
    s.pump(0.3)
    BAR_SCROLL = ("(() => { const e = document.getElementById('pui-status'); return { client: e.clientHeight, scroll: e.scrollHeight, top: Math.round(e.scrollTop), "
                  "bar_top: Math.round(e.getBoundingClientRect().top), vh: innerHeight }; })()")
    bar_before, note_before = s.js(BAR_SCROLL), s.js(f"__aoBox('{NOTE}')")
    s.js(f"document.querySelector('{NOTE}').scrollIntoView({{ block: 'nearest' }}); true")   # scrolls the bar inside itself
    s.pump(0.4)
    bar_after, note_after = s.js(BAR_SCROLL), s.js(f"__aoBox('{NOTE}')")
    s.js(f"document.querySelector('{CONFIRM}').scrollIntoView({{ block: 'nearest' }}); true")
    s.pump(0.4)
    confirm_after = s.js(f"__aoBox('{CONFIRM}')")
    note_line = (s.text(NOTE) or "").strip()
    s.rules[:] = []
    s.intercept()                                                                  # Fetch off again
    sent2 = _net(s, m4)
    frames2 = [_frames(s, m4, "subscribe"), _frames(s, m4, "unsubscribe")]
    outcome2 = s.js("RiskControls.status().outcomes.stop || null")
    c.r.check("AO-L17b 390x481 (mobile emulation, QA m2a4 LOW-10): with the confirmation open and a failed Paper Bot read's note after it, the stuck bar is taller "
              "than the viewport and scrolls inside itself: the note is out of view at the bar's own top (the positive control) and in view once the bar scrolls; "
              "'Confirm Emergency Stop' can be brought back into view; no POST, no latch read, no request beyond the page's own periodic reads, no subscribe "
              "or unsubscribe message, no Stop outcome",
              bool(reopened) and bar_before["scroll"] > bar_before["client"] + 1 and bar_before["client"] <= bar_before["vh"] + 1 and bar_before["top"] == 0
              and bool(note_before) and not ok(note_before) and ok(note_after) and bar_after["top"] > 0 and ok(confirm_after)
              and note_line.startswith("Paper Bot status: last known") and not [r for r in sent2 if r.startswith("POST ")]
              and not [r for r in sent2 if "/api/execution-safety/latch" in r] and _not_polls(sent2) == [] and frames2 == [0, 0] and outcome2 is None,
              {"bar_before": bar_before, "bar_after": bar_after, "note_before": note_before, "note_after": note_after, "confirm_after": confirm_after,
               "note": note_line, "requests": sent2, "frames_sub_unsub": frames2, "outcome": outcome2})
    _shot(c, s, "ao_m2_capped_bar_390x481", "#pui-status")                         # the page is closed right after (decision 3)


# =========================================================================================================================================
# Task AO M2b (AO-8): keyboard and accessibility, in its own side page. Keys are real CDP key events (Input.dispatchKeyEvent); the only presses are the bar's
# Emergency Stop and the Risk card's Stop row, each pressed once to open its confirmation (which sends nothing; Confirm is never clicked or released on:
# AO-K10 holds a press on it and releases it off it), and one SYSTEM toggle by key; M2c (AO-K12 to AO-K12i) adds the Keyboard help's own two buttons and
# a mouse button held on SYSTEM and released off the bar. Every check asserts no POST; the confirmation checks also assert no latch read, no socket frame
# and no Stop outcome. On the pointer listeners (m2bf L-3): product_ui.js mount has one pointerdown listener, which only sets state.pressAt; the chart
# library's mousedown listeners are display only; a press alone dispatches no click.
MODS = {"alt": 1, "ctrl": 2, "meta": 4, "shift": 8}
KEYS = {"Tab": ("Tab", "Tab", 9), "Escape": ("Escape", "Escape", 27), "Enter": ("Enter", "Enter", 13), "1": ("1", "Digit1", 49), "2": ("2", "Digit2", 50),
        "3": ("3", "Digit3", 51), "4": ("4", "Digit4", 52), "Space": (" ", "Space", 32), "?": ("?", "Slash", 191), "Backspace": ("Backspace", "Backspace", 8),
        "ArrowRight": ("ArrowRight", "ArrowRight", 39)}                          # P1: the chart's timeframe selector (D-15)


def _key_down(s, name, repeat=False):
    """m2bf: one keydown alone (no keyup yet), optionally an auto-repeat; Enter and Space carry their text, as a user's key does."""
    key, code, vk = KEYS[name]
    p = {"type": "rawKeyDown", "key": key, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk, "modifiers": MODS["shift"] if name == "?" else 0, "autoRepeat": bool(repeat)}
    if name in ("Enter", "Space"):
        p.update({"type": "keyDown", "text": "\r" if name == "Enter" else " ", "unmodifiedText": "\r" if name == "Enter" else " "})
    if name == "?":
        p.update({"type": "keyDown", "text": "?", "unmodifiedText": "/"})
    s.b.send("Input.dispatchKeyEvent", p)
    s.pump(0.2)


def _key_up(s, name):
    key, code, vk = KEYS[name]
    s.b.send("Input.dispatchKeyEvent", {"type": "keyUp", "key": key, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk, "modifiers": 0})
    s.pump(0.2)


# m2bf Step 0: capture-phase recorders on document that only push to an array ([the event, its key (Space for " ", "(r)" on a repeat) or null, its target's
# data-pui or tag name]), and the page state the ordering is judged by
REC_JS = ("(() => { window.__aoRec = []; if (window.__aoRecOn) return true; window.__aoRecOn = 1; "
          "const rec = (e) => { const t = e.target && e.target.closest ? e.target.closest('[data-pui]') : null; const k = e.type === 'keydown' || e.type === 'keyup'; "
          "window.__aoRec.push([e.type, k ? (e.key === ' ' ? 'Space' : e.key) + (e.repeat ? '(r)' : '') : null, t ? t.dataset.pui : (e.target && e.target.tagName) || null]); }; "
          "for (const t of ['pointerdown', 'mousedown', 'keydown', 'keyup', 'pointerup', 'mouseup', 'click', 'focusout']) document.addEventListener(t, rec, true); return true; })()")
EV_CODE = {"pointerdown": "pd", "mousedown": "md", "keydown": "kd", "keyup": "ku", "pointerup": "pu", "mouseup": "mu", "click": "c", "focusout": "fo"}


def _ev_line(evs):
    """m2bf2: a recorded event list in one short string, in order: code:key@target (pd pointerdown, md mousedown, kd keydown, ku keyup, pu pointerup,
    mu mouseup, c click, fo focusout)."""
    return " ".join(f"{EV_CODE.get(e[0], e[0])}:{(e[1] + '@') if e[1] else ''}{e[2]}" for e in (evs or []))


def _st_line(v, oc0):
    """m2bf2: a REC_STATE snapshot in one short string: dialog, barConfirm, pressAt (1 or 0), the bar's outcome line, the outcomes ("=" when unchanged
    from the opened snapshot's), notSent, focus."""
    if not v:
        return None
    return (f"dlg{int(bool(v['dialog']))} bc{int(v['barConfirm'] is True)} press{int(v['pressAt'] is True)} line:{v['outcome_line'] or '-'} "
            f"oc:{'=' if v['outcomes'] == oc0 else v['outcomes']} ns:{v['notSent'] or '-'} f:{v['focus']}")


def _ev_at(evs, start, pred):
    """The index of the first recorded event at or after `start` that matches `pred`, or None."""
    for i in range(start, len(evs or [])):
        if pred(evs[i]):
            return i
    return None
REC_STATE = ("(() => { const o = document.querySelector('#pui-status [data-pui-bar-outcome]'); const a = document.activeElement; "
             "return { barConfirm: ProductUI.state.barConfirm, pressAt: ProductUI.state.pressAt > 0, dialog: !!document.querySelector('#pui-status [data-pui-confirm]'), "
             "outcome_line: o ? o.textContent.trim() : null, outcomes: JSON.stringify(RiskControls.status().outcomes), notSent: ProductUI.state.notSent || null, "
             "focus: a && a.dataset ? (a.dataset.pui || a.tagName) : null }; })()")


def _key(s, name, *mods):
    """One real key press (keydown, keyup) on the side page's focused element. Enter carries its text so a focused button is activated as by a user."""
    key, code, vk = KEYS[name]
    m = sum(MODS[x] for x in mods)
    if name == "?":
        m |= MODS["shift"]                                                         # M2c: "?" is Shift+/ on the US layout the side page uses
    down = {"type": "rawKeyDown", "key": key, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk, "modifiers": m}
    if name == "Enter":
        down.update({"type": "keyDown", "text": "\r", "unmodifiedText": "\r"})
    if name == "?":
        down.update({"type": "keyDown", "text": "?", "unmodifiedText": "/"})        # carries its character, so a text field types it
    s.b.send("Input.dispatchKeyEvent", down)
    s.b.send("Input.dispatchKeyEvent", {"type": "keyUp", "key": key, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk, "modifiers": m})
    s.pump(0.3)


def _ax(s, sel):
    """The accessibility tree's role and name for one element (CDP Accessibility), or None."""
    try:
        root = s.b.send("DOM.getDocument", {"depth": 0})["root"]["nodeId"]
        nid = s.b.send("DOM.querySelector", {"nodeId": root, "selector": sel}).get("nodeId")
        if not nid:
            return None
        node = s.b.send("Accessibility.getPartialAXTree", {"nodeId": nid, "fetchRelatives": False})["nodes"][0]
        return [(node.get("role") or {}).get("value"), (node.get("name") or {}).get("value")]
    except Exception:  # noqa: BLE001 - recorded as missing
        return None


def _sent_nothing(s, since):
    sent = _net(s, since)
    return {"posts": [r for r in sent if r.startswith("POST ")], "latch": [r for r in sent if "/api/execution-safety/latch" in r], "other": _not_polls(sent),
            "frames": [_frames(s, since, "subscribe"), _frames(s, since, "unsubscribe")], "outcome": s.js("RiskControls.status().outcomes.stop || null")}


def _nothing(x):
    return x["posts"] == [] and x["latch"] == [] and x["other"] == [] and x["frames"] == [0, 0] and x["outcome"] is None


ACTIVE_KEY = "(() => { const a = document.activeElement; return a && a.dataset ? (a.dataset.pui || a.dataset.puiNav || a.id || a.tagName) : null; })()"


def ao_terminal_keyboard(c):
    """Task AO M2b (AO-8): the focus ring (AC8.1), Alt+1..4 through the four sections and never in a text field or with a confirmation open (AC8.1), Escape on
    the bar's and the Risk card's confirmations, with focus on Cancel when they open and back on their opener when they close (AC8.1), focus kept across a
    bar rebuild, 390 px with no horizontal scroll and the Stop and the navigation visible (AC8.2), names and roles in the accessibility tree (AC8.3), reduced
    motion (AC8.4), the hidden legacy pill, the legacy detail modal's close button clear of the bar (FR-7), and the M2c keyboard help (AO-K12 to AO-K12i).
    Read only; the presses are listed above."""
    w0 = _ao_world()
    s = Side(c, 1600, 900)
    errors = None
    try:
        s.open("/")
        s.js(AO_JS)
        _trade_ready(s)
        mark = len(s.b.events)
        _keyboard_checks(c, s, mark)
        errors = s.b.js_errors()
    finally:
        s.close()
    w1 = _ao_world()
    if errors is not None:
        c.r.check("AO-K00 the keyboard side page raised no uncaught script error", errors == [], errors[:5])
    keys = ("ready", "intents", "broker_posts", "mode", "kill", "pause", "daily_halt")
    c.r.check("AO-K00b the keyboard side page changed nothing a later flow depends on (READY episodes, order intents, broker POSTs, the mode, the kill, pause and "
              "daily-halt flags)", {k: w0[k] for k in keys} == {k: w1[k] for k in keys}, {"before": w0, "after": w1})


def _keyboard_checks(c, s, mark):
    ok = lambda b: bool(b) and b["vis"] and b["hit"] and not b["disabled"] and b["top"] >= 0 and b["bottom"] <= b["vh"] + 1   # noqa: E731
    # ---- AO-K01 (AC8.1): the focus ring, after a real Tab from the TRADE button -------------------------------------------------------------------------
    s.js("document.querySelector('#pui-nav [data-pui-nav=\"trade\"]').focus(); true")
    _key(s, "Tab")
    ring = s.js("(() => { const a = document.activeElement; if (!a) return null; const cs = getComputedStyle(a); return [a.dataset.puiNav || a.id || a.tagName, "
                "a.matches(':focus-visible'), cs.outlineStyle, parseFloat(cs.outlineWidth)]; })()")
    c.r.check("AO-K01 a real Tab from the TRADE button focuses the next shell control with a visible ring (:focus-visible, a solid outline of at least 2 px)",
              bool(ring) and ring[1] is True and ring[2] == "solid" and ring[3] >= 2, ring)

    # ---- AO-K02 (AC8.1): Alt+1..4 through the sections; ignored in a text field and with a confirmation open --------------------------------------------
    n0, f0 = s.js("history.length"), len(s.b.events)
    steps = []
    for k, sec in (("2", "positions"), ("3", "activity"), ("4", "more"), ("1", "trade")):
        _key(s, k, "alt")
        s.wait(f"document.body.dataset.puiSection === '{sec}' && location.hash === '#{sec}'", 20, f"Alt+{k}")
        s.pump(0.4)
        steps.append([sec, s.js("__aoWhere()"), s.js(ACTIVE_KEY), s.js("[...document.querySelectorAll('#pui-nav [aria-current=\"page\"]')].map((b) => b.dataset.puiNav)")])
    _trade_ready(s)
    n1 = s.js("history.length")
    s.js("document.getElementById('tv-input') && document.getElementById('tv-input').focus(); true")
    _key(s, "2", "alt")
    s.pump(0.6)
    in_field = s.js("document.body.dataset.puiSection")
    s.js("document.activeElement && document.activeElement.blur && document.activeElement.blur(); true")
    alt_posts = _net(s, f0, "POST")
    c.r.check("AO-K02 Alt+2, Alt+3, Alt+4 and Alt+1 open POSITIONS, ACTIVITY, MORE and TRADE (hash, active nav item with aria-current=\"page\" alone, title, one history "
              "entry each, focus on the section's button); Alt+2 typed in the ticker search does nothing; no POST",
              all(st[1][0] == st[0] and st[1][1] == f"#{st[0]}" and st[1][2] == st[0] and str(st[1][3]).startswith(LABEL[st[0]] + " · ") and st[2] == st[0] and st[3] == [st[0]]
                  for st in steps) and n1 - n0 == 4 and in_field == "trade" and alt_posts == [],
              {"steps": steps, "history": [n0, n1], "in_field": in_field, "posts": alt_posts})

    # ---- AO-K03 (AC8.1): the bar's confirmation: Cancel focused on open, Alt+N ignored, Escape closes it and focus is back on the Stop ------------------
    m = len(s.b.events)
    opened = s.press('#pui-status [data-pui="stop-bar"]')                          # one real pointer press: it opens the confirmation only (AO-L17)
    s.wait("!!document.querySelector('#pui-status [data-pui-confirm=\"stop-bar\"]')", 10, "the bar's confirmation")
    s.pump(0.6)
    on_open = s.js(ACTIVE_KEY)
    _key(s, "2", "alt")
    s.pump(0.6)
    alt_open = s.js("document.body.dataset.puiSection")
    _key(s, "Escape")
    s.wait("!document.querySelector('#pui-status [data-pui-confirm]')", 10, "the bar's confirmation closed")
    s.pump(0.4)
    after_esc, closed = s.js(ACTIVE_KEY), s.js("ProductUI.state.barConfirm === false")
    bar_sent = _sent_nothing(s, m)
    c.r.check("AO-K03 the bar's Emergency Stop pressed once: its confirmation opens with focus on Cancel (never Confirm); Alt+2 does nothing while it is open; "
              "Escape closes it without acting and focus is back on the Stop; no POST, no latch read, no socket frame, no Stop outcome",
              bool(opened) and str(on_open).endswith("cancel") and alt_open == "trade" and closed is True and after_esc == "stop-bar" and _nothing(bar_sent),
              {"focus_on_open": on_open, "alt_while_open": alt_open, "focus_after_escape": after_esc, "sent": bar_sent})

    # ---- AO-K03b: the same on the Risk card's Stop row ----------------------------------------------------------------------------------------------------
    m = len(s.b.events)
    card_open = s.press('#pui-cards [data-pui="stop"]')                            # one real pointer press: openConfirm("stop") only (onAction), nothing sent
    s.wait("!!document.querySelector('#pui-cards [data-pui-confirm]')", 10, "the Risk card's confirmation")
    s.pump(0.6)
    card_on_open = s.js(ACTIVE_KEY)
    _key(s, "Escape")
    s.wait("!document.querySelector('#pui-cards [data-pui-confirm]')", 10, "the Risk card's confirmation closed")
    s.pump(0.4)
    card_after, card_sent = s.js(ACTIVE_KEY), _sent_nothing(s, m)
    c.r.check("AO-K03b the Risk card's Emergency Stop row pressed once: its confirmation opens with focus on Cancel; Escape closes it without acting and focus is "
              "back on the row's Stop; no POST, no latch read, no socket frame, no Stop outcome",
              bool(card_open) and card_on_open == "cancel" and card_after == "stop" and _nothing(card_sent),
              {"focus_on_open": card_on_open, "focus_after_escape": card_after, "sent": card_sent})

    # ---- AO-K10 (m2bf Step 0, FR-L-1): Escape during a held press on the bar's open Stop confirmation, at 1280x720. The ordering is recorded in the page.
    # Provably nothing is sent: the press is never released on Confirm (the mouse is released off the bar, so the click goes to a common ancestor with no
    # data-pui; the Space key's focus is moved away before its keyup, so no activation), every POST is failed at the network as a backstop, and the check
    # asserts no POST was even attempted, no outcome changed and the shell's notSent stayed empty
    _viewport(s, 1280, 720)
    s.pump(0.4)
    s.rules[:] = [lambda method, url, stage, p: "fail" if stage == "request" and method == "POST" else None]
    s.intercept(api=True)
    m = len(s.b.events)
    s.js(REC_JS)
    CONF = '#pui-status [data-pui="stop-bar-confirm"]'
    probe = {}
    # the mouse case: mousedown on Confirm, Escape keydown and keyup, then the mouse released off the bar
    probe_open = s.press('#pui-status [data-pui="stop-bar"]')                    # one real first press: it opens the confirmation only (AO-L17)
    s.wait("!!document.querySelector('#pui-status [data-pui-confirm=\"stop-bar\"]')", 10, "the bar's confirmation")
    s.pump(0.6)
    probe["opened"] = s.js(REC_STATE)
    xy = s.js(f"(() => {{ const b = document.querySelector('{CONF}').getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2, innerHeight]; }})()")
    s.b.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": xy[0], "y": xy[1]})
    s.b.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": xy[0], "y": xy[1], "button": "left", "buttons": 1, "clickCount": 1})   # pressed on Confirm, never released there
    s.pump(0.2)
    probe["mouse_pressed"] = s.js(REC_STATE)
    _key(s, "Escape")
    probe["mouse_after_escape"] = s.js(REC_STATE)
    s.b.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 4, "y": xy[2] - 4, "buttons": 1})
    s.b.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": 4, "y": xy[2] - 4, "button": "left", "buttons": 0, "clickCount": 1})   # released off the bar
    s.pump(0.8)
    probe["mouse_released_off"] = s.js(REC_STATE)
    _key(s, "Escape")                                                              # no press held now: Escape closes (AC-1c)
    s.wait("!document.querySelector('#pui-status [data-pui-confirm]')", 10, "closed by Escape")
    probe["mouse_escape_free"] = s.js(REC_STATE)
    probe["mouse_events"] = s.js("window.__aoRec.slice()")
    s.js(REC_JS)                                                                   # a fresh record for the keyboard case
    # the keyboard case: Space held on Confirm, Escape, focus moved away (focusout), then the Space keyup
    probe_open2 = s.press('#pui-status [data-pui="stop-bar"]')
    s.wait("!!document.querySelector('#pui-status [data-pui-confirm=\"stop-bar\"]')", 10, "the bar's confirmation")
    s.pump(0.6)
    probe["key_opened"] = s.js(REC_STATE)
    s.js(f"document.querySelector('{CONF}').focus(); true")                       # the probe's own focus (the shell never focuses a Confirm)
    _key_down(s, "Space")
    probe["key_space_down"] = s.js(REC_STATE)
    _key(s, "Escape")
    probe["key_after_escape"] = s.js(REC_STATE)
    s.js("document.activeElement && document.activeElement.blur && document.activeElement.blur(); true")
    s.pump(0.2)
    probe["key_after_focusout"] = s.js(REC_STATE)
    _key_up(s, "Space")                                                            # the key released with focus on the page body: no activation
    s.pump(0.6)
    probe["key_space_up"] = s.js(REC_STATE)
    _key(s, "Escape")
    s.wait("!document.querySelector('#pui-status [data-pui-confirm]')", 10, "closed by Escape")
    probe["key_escape_free"] = s.js(REC_STATE)
    probe["key_events"] = s.js("window.__aoRec.slice()")
    s.rules[:] = []
    s.intercept()
    probe_sent = _sent_nothing(s, m)
    # m2bf2: the evidence split into five checks, each detail short enough to be kept whole (results.json cuts a detail at about 1,000 characters); every
    # clause of the single m2bf check is in one of them, and the ordering itself is now asserted (AO-K10b, AO-K10d)
    snaps = {k: v for k, v in probe.items() if k not in ("mouse_events", "key_events")}
    oc0 = (probe["opened"] or {}).get("outcomes")
    st = lambda k: probe.get(k) or {}                                              # noqa: E731
    held = [st("mouse_after_escape"), st("key_after_escape")]
    ME, KE = probe["mouse_events"] or [], probe["key_events"] or []
    clicks_on_confirm = [e for e in ME + KE if e[0] == "click" and str(e[2]).endswith("-confirm")]
    is_held = lambda v: bool(v.get("dialog")) and v.get("barConfirm") is True and v.get("pressAt") is True   # noqa: E731
    c.r.check("AO-K10a (m2bf Step 0, FR-L-1, the mouse case) at 1280x720 on the bar's open Stop confirmation: with the mouse button held down on Confirm, Escape "
              "does nothing (the dialog stays, the confirmation state stays open, the press stays held); after the button is released off the bar the dialog is "
              "still there; then Escape closes it. Each step's state: dlg, bc (barConfirm), press (pressAt), the outcome line, the outcomes, notSent, focus",
              bool(probe_open) and bool(st("opened").get("dialog")) and st("mouse_pressed").get("pressAt") is True and is_held(held[0])
              and bool(st("mouse_released_off").get("dialog")) and not st("mouse_escape_free").get("dialog") and st("mouse_escape_free").get("barConfirm") is not True,
              {"oc0": oc0, **{k: _st_line(snaps.get(k), oc0) for k in ("opened", "mouse_pressed", "mouse_after_escape", "mouse_released_off", "mouse_escape_free")}})
    i_md = _ev_at(ME, 0, lambda e: e[0] == "mousedown" and e[2] == "stop-bar-confirm")
    i_esc = _ev_at(ME, (i_md or 0) + 1, lambda e: e[0] == "keydown" and e[1] == "Escape") if i_md is not None else None
    i_mu = _ev_at(ME, (i_esc or 0) + 1, lambda e: e[0] == "mouseup") if i_esc is not None else None
    i_esc2 = _ev_at(ME, (i_mu or 0) + 1, lambda e: e[0] == "keydown" and e[1] == "Escape") if i_mu is not None else None
    early_up = i_md is not None and i_esc is not None and _ev_at(ME[:i_esc], i_md + 1, lambda e: e[0] in ("mouseup", "pointerup", "click")) is not None
    c.r.check("AO-K10b (m2bf Step 0, FR-L-1, the mouse case's measured ordering) the recorded events, in order: the mousedown on Confirm, then the Escape keydown "
              "with no mouseup, pointerup or click between them, then the mouseup off the bar, then the second Escape; no click on any Confirm",
              None not in (i_md, i_esc, i_mu, i_esc2) and not early_up and str(ME[i_mu][2]).endswith("-confirm") is False and clicks_on_confirm == [],
              {"idx": [i_md, i_esc, i_mu, i_esc2], "events": _ev_line(ME)})
    c.r.check("AO-K10c (m2bf Step 0, FR-L-1, the keyboard case) at 1280x720 on the bar's open Stop confirmation: with Space held down on Confirm, Escape does "
              "nothing (the dialog stays, the confirmation state stays open, the hold stays); after focus leaves Confirm and Space is released the dialog is "
              "still there; then Escape closes it. Each step's state as in AO-K10a",
              bool(probe_open2) and bool(st("key_opened").get("dialog")) and st("key_space_down").get("pressAt") is True and is_held(held[1])
              and bool(st("key_space_up").get("dialog")) and not st("key_escape_free").get("dialog") and st("key_escape_free").get("barConfirm") is not True,
              {k: _st_line(snaps.get(k), oc0) for k in ("key_opened", "key_space_down", "key_after_escape", "key_after_focusout", "key_space_up", "key_escape_free")})
    k_sd = _ev_at(KE, 0, lambda e: e[0] == "keydown" and e[1] == "Space" and e[2] == "stop-bar-confirm")
    k_esc = _ev_at(KE, (k_sd or 0) + 1, lambda e: e[0] == "keydown" and e[1] == "Escape") if k_sd is not None else None
    k_fo = _ev_at(KE, (k_esc or 0) + 1, lambda e: e[0] == "focusout" and e[2] == "stop-bar-confirm") if k_esc is not None else None
    k_su = _ev_at(KE, (k_fo or 0) + 1, lambda e: e[0] == "keyup" and e[1] == "Space") if k_fo is not None else None
    k_esc2 = _ev_at(KE, (k_su or 0) + 1, lambda e: e[0] == "keydown" and e[1] == "Escape") if k_su is not None else None
    early_su = k_sd is not None and _ev_at(KE[:k_su if k_su is not None else len(KE)], k_sd + 1, lambda e: e[0] == "keyup" and e[1] == "Space") is not None
    c.r.check("AO-K10d (m2bf Step 0, FR-L-1, the keyboard case's measured ordering) the recorded events, in order: the Space keydown on Confirm, then the Escape "
              "keydown, then Confirm's focusout, then the Space keyup off Confirm (no Space keyup before the focusout), then the second Escape; no click on any Confirm",
              None not in (k_sd, k_esc, k_fo, k_su, k_esc2) and not early_su and str(KE[k_su][2]).endswith("-confirm") is False and clicks_on_confirm == [],
              {"idx": [k_sd, k_esc, k_fo, k_su, k_esc2], "events": _ev_line(KE)})
    c.r.check("AO-K10e (m2bf Step 0, FR-L-1, nothing sent) over both cases: no POST attempted (the CDP Network log's requestWillBeSent, every POST also failed "
              "at the network), no latch read, no other request, no socket frame, no Stop outcome; in every step no outcome line, the outcomes unchanged and "
              "notSent empty",
              _nothing(probe_sent) and oc0 is not None and all(isinstance(v, dict) for v in snaps.values())
              and all(v["notSent"] is None and v["outcome_line"] is None and v["outcomes"] == oc0 for v in snaps.values() if isinstance(v, dict)),
              {"sent": probe_sent, "steps": len(snaps), "notSent": sorted({str(v.get("notSent")) for v in snaps.values() if isinstance(v, dict)}),
               "lines": sorted({str(v.get("outcome_line")) for v in snaps.values() if isinstance(v, dict)}), "oc_same": all(isinstance(v, dict) and v.get("outcomes") == oc0 for v in snaps.values())})

    # ---- AO-K11 (m2bf FR-L-2): Enter held on the bar's Emergency Stop: one Enter opens the confirmation, five auto-repeats change nothing --------------
    m = len(s.b.events)
    s.js("document.querySelector('#pui-status [data-pui=\"stop-bar\"]').focus(); true")
    _key_down(s, "Enter")                                                          # the first Enter: its native click opens the confirmation, focus to Cancel
    s.wait("!!document.querySelector('#pui-status [data-pui-confirm=\"stop-bar\"]')", 10, "the bar's confirmation")
    s.pump(0.4)
    first = s.js(ACTIVE_KEY)
    for _ in range(5):
        _key_down(s, "Enter", repeat=True)                                         # auto-repeats on the Cancel the focus moved to: ignored
    _key_up(s, "Enter")
    s.pump(0.6)
    after_repeats, still_open = s.js(ACTIVE_KEY), s.js("!!document.querySelector('#pui-status [data-pui-confirm=\"stop-bar\"]') && ProductUI.state.barConfirm === true")
    _key(s, "Escape")
    s.wait("!document.querySelector('#pui-status [data-pui-confirm]')", 10, "closed by Escape")
    enter_sent = _sent_nothing(s, m)
    c.r.check("AO-K11 (m2bf FR-L-2) Enter held on the bar's Emergency Stop: the first Enter opens its confirmation with focus on Cancel; five auto-repeated Enter "
              "keydowns leave it open with focus still on Cancel (never toggled, never confirmed); no POST, no latch read, no socket frame, no Stop outcome",
              str(first).endswith("cancel") and str(after_repeats).endswith("cancel") and still_open is True and _nothing(enter_sent),
              {"focus_after_first": first, "focus_after_repeats": after_repeats, "open": still_open, "sent": enter_sent})
    _viewport(s, 1600, 900)

    # ---- AO-K07 (FR-6): focus kept across a bar rebuild: SYSTEM toggled by Enter rebuilds the bar, focus stays on SYSTEM -----------------------------
    s.js("document.querySelector('#pui-status [data-pui=\"system\"]').focus(); true")
    m = len(s.b.events)
    _key(s, "Enter")
    s.wait("!!document.querySelector('#pui-status [data-pui-system-details]')", 10, "SYSTEM's details open")
    s.pump(0.4)
    kept_open = s.js(ACTIVE_KEY)
    _key(s, "Enter")
    s.wait("!document.querySelector('#pui-status [data-pui-system-details]')", 10, "SYSTEM's details closed")
    s.pump(0.4)
    kept_closed, sys_posts = s.js(ACTIVE_KEY), _net(s, m, "POST")
    c.r.check("AO-K07 (FR-6) SYSTEM toggled twice by Enter rebuilds the bar each time, and keyboard focus stays on SYSTEM; no POST",
              kept_open == "system" and kept_closed == "system" and sys_posts == [], {"after_open": kept_open, "after_close": kept_closed, "posts": sys_posts})
    s.js("document.activeElement && document.activeElement.blur && document.activeElement.blur(); true")

    # ---- AO-K05 (AC8.3): names and roles in the accessibility tree ----------------------------------------------------------------------------------------
    s.b.send("Accessibility.enable")
    nav = [_ax(s, f'#pui-nav [data-pui-nav="{x}"]') for x in SECTIONS]
    stop = _ax(s, STOP)
    details = s.js("[...document.querySelectorAll('#pui-positions .ao-pos-open')].length")
    m = len(s.b.events)
    reopened = s.press('#pui-status [data-pui="stop-bar"]')                        # opens the confirmation only, as in AO-K03
    s.wait("!!document.querySelector('#pui-status [data-pui-confirm=\"stop-bar\"]')", 10, "the bar's confirmation")
    dlg = _ax(s, '#pui-status [data-pui-confirm="stop-bar"]')
    _key(s, "Escape")
    s.wait("!document.querySelector('#pui-status [data-pui-confirm]')", 10, "closed")
    ax_sent = _sent_nothing(s, m)
    current = s.js("[...document.querySelectorAll('#pui-nav [data-pui-nav]')].map((b) => [b.dataset.puiNav, b.getAttribute('aria-current')])")
    c.r.check("AO-K05 (AC8.3) the accessibility tree names the four section buttons and the Emergency Stop as buttons, the open confirmation is an alertdialog named "
              "\"Emergency Stop?\", and aria-current=\"page\" marks TRADE alone; the confirmation sent nothing",
              all(n and n[0] == "button" and n[1] == LABEL[x] for n, x in zip(nav, SECTIONS)) and stop and stop[0] == "button" and stop[1] == "Emergency Stop"
              and bool(reopened) and dlg and dlg[0] == "alertdialog" and dlg[1] == "Emergency Stop?" and current == [["trade", "page"], ["positions", None], ["activity", None], ["more", None]]
              and _nothing(ax_sent), {"nav": nav, "stop": stop, "dialog": dlg, "aria_current": current, "details_buttons_in_dom": details, "sent": ax_sent})

    # ---- AO-K08: the legacy pill hidden in the product shell, its text still updated; the AI usage pill shown ---------------------------------------------
    PILLS = ("(() => { const a = document.getElementById('status-pill'), b = document.getElementById('ai-usage-pill'); return [getComputedStyle(a).display, a.textContent.trim(), "
             "getComputedStyle(b).display, b.innerText.trim(), a.className]; })()")
    pills = s.js(PILLS)
    # m2bf2: state-conditional (the harness world's own state decides which branch runs; AO-K08b forces the error state, AO-K08c the ok state)
    cls = str(pills[4]).split() if pills else []
    pill_state = "ok" if "ok" in cls else "error" if "error" in cls else "other"
    pill_rule = (pills[0] == "none" and str(pills[1]).startswith("Live")) if pill_state == "ok" else (pills[0] != "none" and bool(str(pills[1]).strip())) if pill_state == "error" else False
    c.r.check("AO-K08 the legacy status pill follows its state in the product shell: class ok (\"Live · …\") hidden, class error shown with its text (its text "
              "keeps updating); the AI usage pill always shown; the observed class is in the detail",
              bool(pills) and pill_rule and pills[2] != "none" and str(pills[3]).startswith("AI"), {"class": pills[4] if pills else None, "state": pill_state, "pills": pills})

    # ---- AO-K06 (AC8.4): reduced motion: the pulse, shimmer and flash animations stop and the two transitions go; the no-script notice keeps its reveal --
    probe = ("(() => { const mk = (cls, inner) => { const d = document.createElement('span'); for (const x of cls) d.classList.add(x); if (inner) { const i = document.createElement('span'); "
             "i.classList.add(inner); d.appendChild(i); } d.dataset.aoProbe = '1'; document.body.appendChild(d); return inner ? d.firstChild : d; }; "
             "const els = [mk(['tv-conn', 'warn'], 'tv-dot'), mk(['tv-skel-bar']), mk(['cc-flash']), mk(['pui-boot-notice'])]; "
             "const r = els.map((e) => getComputedStyle(e).animationName); r.push(getComputedStyle(mk(['tv-price'])).transitionProperty); "
             "for (const d of document.querySelectorAll('[data-ao-probe]')) d.parentNode.removeChild(d); return r; })()")
    s.b.send("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "no-preference"}]})
    s.pump(0.3)   # the plain reading sets its own preference: a machine with animations off reports reduce
    plain = s.js(probe)
    s.b.send("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "reduce"}]})
    s.pump(0.3)
    reduced = s.js(probe)
    s.b.send("Emulation.setEmulatedMedia", {"features": []})
    c.r.check("AO-K06 (AC8.4) under prefers-reduced-motion the pulse, shimmer and flash animations are none and the price transition is gone; without it they run; "
              "the no-script notice keeps its pui-boot-show reveal in both",
              bool(plain) and plain[:3] == ["tv-pulse", "tv-shimmer", "cc-flash"] and plain[3] == "pui-boot-show" and bool(reduced) and reduced[:3] == ["none", "none", "none"]
              and reduced[3] == "pui-boot-show" and reduced[4] in ("none", "all") and plain[4] != reduced[4], {"plain": plain, "reduced": reduced})

    # ---- AO-K09 (FR-7): the legacy detail modal at 1280x720 and 390x844: its close button is clear of the bar, and the bar's Stop stays reachable ---------
    # the element painted at each centre (elementFromPoint), so a failure names what covers it; boxes shortened to [top, bottom, hit] so the detail fits
    AT = ("(() => { const at = (sel) => { const e = document.querySelector(sel); if (!e) return null; const b = e.getBoundingClientRect(); "
          "const x = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); if (!x) return null; "
          "return (x.id ? '#' + x.id : x.tagName.toLowerCase()) + (typeof x.className === 'string' && x.className.trim() ? '.' + x.className.trim().split(/\\s+/).join('.') : ''); }; "
          f"return [at('#detail-close'), at('{STOP}')]; }})()")
    short = lambda b: [b["top"], b["bottom"], b["hit"]] if b else None   # noqa: E731
    for w, h, mobile in ((1280, 720, False), (390, 844, True)):
        _viewport(s, w, h, mobile)
        s.js("window.scrollTo(0, 0); true")
        s.js("document.getElementById('detail-modal').classList.remove('hidden'); true")   # shown as app.js shows it (a class); no request, nothing pressed
        s.pump(2.4)                                                                # one bar render sets the clearance
        seen = {}
        for where in ("page_top", "page_end"):
            if where == "page_end":
                s.js("window.scrollTo(0, document.documentElement.scrollHeight); true")
                s.pump(2.4)
            close_box, stop_box = s.js("__aoBox('#detail-close')"), s.js(f"__aoBox('{STOP}')")
            seen[where] = {"ok": [ok(close_box), ok(stop_box)], "close": short(close_box), "stop": short(stop_box), "at_close_stop": s.js(AT)}
        clearance, vh = s.js("document.getElementById('detail-modal').style.getPropertyValue('--ao-bar-bottom')"), h
        s.js("document.getElementById('detail-modal').classList.add('hidden'); window.scrollTo(0, 0); true")
        s.pump(0.3)
        c.r.check(f"AO-K09 {w}x{h} (FR-7) with the legacy detail modal open, page at its top and scrolled to its end: the bar's Emergency Stop is visible, not "
                  "covered and inside the viewport (the bar stays above the modal: the invariant), and so is the modal's close button",
                  all(v["ok"][1] for v in seen.values()) and all(v["ok"][0] for v in seen.values()), {"vh": vh, "clearance": clearance, **seen})
    _viewport(s, 1600, 900)

    # ---- AO-K04 (AC8.2): 390 px (mobile emulation): no horizontal page scroll; the Stop and the four section buttons visible; 44 px section buttons -------
    _viewport(s, 390, 844, True)
    phone = {}
    for sec in SECTIONS:
        _nav(s, sec)
        s.pump(0.4)
        phone[sec] = {"overflow": s.js("__aoOverflow()"), "stop": s.js(f"__aoBox('{STOP}')"),
                      "nav": [s.js(f"__aoBox('#pui-nav [data-pui-nav=\"{x}\"]')") for x in SECTIONS],
                      "wide": s.js("[...document.querySelectorAll('body *')].filter((e) => e.getBoundingClientRect().right > innerWidth + 1 && getComputedStyle(e).position !== 'fixed')"
                                   ".slice(0, 6).map((e) => (e.id ? '#' + e.id : e.tagName.toLowerCase()) + (e.className && typeof e.className === 'string' ? '.' + e.className.split(' ')[0] : ''))")}
    _viewport(s, 1600, 900)
    _nav(s, "trade")
    final_posts = _net(s, mark, "POST")
    c.r.check("AO-K04 (AC8.2) at 390x844 (mobile emulation) in TRADE, POSITIONS, ACTIVITY and MORE: no horizontal page scroll; the Emergency Stop and the four "
              "section buttons visible, enabled and not covered; each section button at least 44 px tall; and no POST over the whole keyboard flow",
              all(v["overflow"] is False and ok(v["stop"]) and all(b and b["vis"] and b["hit"] and b["h"] >= 44 for b in v["nav"]) for v in phone.values()) and final_posts == [],
              {"phone": phone, "posts": final_posts})

    _help_checks(c, s, ok)

    # ---- AO-K08b (m2bf FR-L-6): the pill's error state stays shown: a fresh page load with GET /api/health failed at the network (no write) ----------
    s.rules[:] = [lambda method, url, stage, p: "fail" if stage == "request" and method == "GET" and url.split("?", 1)[0].endswith("/api/health") else None]
    s.intercept(api=True)
    s.open("/")
    s.wait("document.getElementById('status-pill') && document.getElementById('status-pill').textContent.trim() === 'Backend unreachable'", 30, "the pill's error state")
    s.pump(0.4)
    err_pill = s.js(PILLS)
    s.rules[:] = []
    s.intercept()
    c.r.check("AO-K08b (m2bf FR-L-6) with GET /api/health failed at the network, the legacy pill reads \"Backend unreachable\" (class error) and is shown in the "
              "product shell",
              bool(err_pill) and err_pill[1] == "Backend unreachable" and "error" in err_pill[4].split() and err_pill[0] != "none", err_pill)

    # ---- AO-K08c (m2bf2, the positive control, last): the pill's ok state hidden: a fresh page load with GET /api/health answered by the side page's own
    # interception (Fetch.fulfillRequest at the request stage, so the request never reaches the backend: a display-only GET answer, no write) with alpaca and
    # the LLM configured, the only two fields app.js refreshStatus reads. The page load's own POSTs are recorded, not judged (the module docstring)
    m = len(s.b.events)
    t0 = len(s.trail)
    s.rules[:] = [lambda method, url, stage, p: ("fulfill", 200, '{"alpaca_configured": true, "llm_configured": true}')
                  if stage == "request" and method == "GET" and url.split("?", 1)[0].endswith("/api/health") else None]
    s.intercept(api=True)
    s.open("/")
    s.wait("document.getElementById('status-pill') && document.getElementById('status-pill').textContent.trim().startsWith('Live')", 30, "the pill's ok state")
    s.pump(0.4)
    ok_pill = s.js(PILLS)
    stubbed = [t[1] for t in s.trail[t0:] if t[0] and str(t[0][1]).endswith("/api/health")]
    s.rules[:] = []
    s.intercept()
    c.r.check("AO-K08c (m2bf2 FR-L-6, the positive control) with GET /api/health answered by the side page's interception as configured, the legacy pill "
              "reads \"Live · AI enabled\" (class ok) and is hidden in the product shell; the AI usage pill stays shown",
              bool(ok_pill) and ok_pill[0] == "none" and ok_pill[1] == "Live · AI enabled" and "ok" in str(ok_pill[4]).split() and ok_pill[2] != "none"
              and str(ok_pill[3]).startswith("AI") and "fulfillRequest" in stubbed,
              {"pills": ok_pill, "health": stubbed, "load_posts": _net(s, m, "POST")})


# ---- AO-K12 to AO-K12i (Task AO M2c, AO-8b): the keyboard help, in the keyboard side page. Its presses: the Keyboard help button and the panel's Close
# button (AO's own, display only), the bar's Emergency Stop twice, each only opening its confirmation (Confirm is never clicked or released on), and a mouse
# button held down on SYSTEM and released off the bar, so no click reaches SYSTEM. Its keys: "?", Escape, Backspace (to remove the "?" typed into the
# ticker search), Tab, Enter held on the TRADE section button while TRADE is shown (AO-K12h's positive control: its click only shows TRADE again), Enter
# held on Close (AO-K12h: its first keydown closes the help; its repeats are stopped before they reach the MORE button focus returns to), and Alt+2 / Alt+1
# (AO-K12i, after AO-K12g). Every POST is failed at the network as a backstop over AO-K12 to AO-K12h, and AO-K12g asserts from the CDP log that none was
# attempted; AO-K12i asserts no POST itself
SAFETY_M2C = ("No keyboard shortcut runs a trading or safety action. Emergency Stop, Clear, Pause, Resume, Paper Auto and the watchlist are only ever changed "
              "from this page by pressing their own buttons, and no shortcut places, changes or cancels an order. The Trading Terminal's Emergency Stop and Clear "
              "always ask for confirmation first; the Risk Controls panel under View details stops on its first press.")
HELP_STATE = ("(() => { const p = document.getElementById('ao-help'), b = document.getElementById('ao-help-btn'), a = document.activeElement, h = ProductUI.aoStore().help; "
              "return { open: !!p && !p.hidden, expanded: b ? b.getAttribute('aria-expanded') : null, store: !!(h && h.open), "
              "focus: a ? (a.id || (a.dataset && (a.dataset.pui || a.dataset.puiNav)) || a.tagName) : null, bar: ProductUI.state.barConfirm === true, "
              "held: ProductUI.state.pressAt > 0 }; })()")


def _help_checks(c, s, ok):
    short = lambda b: [b["top"], b["bottom"], b["hit"]] if b else None   # noqa: E731
    h0 = len(s.b.events)
    s.rules[:] = [lambda method, url, stage, p: "fail" if stage == "request" and method == "POST" else None]
    s.intercept(api=True)
    s.js("window.scrollTo(0, 0); true")
    s.pump(0.3)
    # AO-K12 (AC8b.1): a real mouse press on the button opens the panel; Escape closes it, focus back on the button
    k_open = s.press("#ao-help-btn")
    s.pump(0.4)
    k_st = s.js(HELP_STATE)
    k_ax = [_ax(s, "#ao-help"), _ax(s, "#ao-help-btn")]
    _key(s, "Escape")
    k_closed = s.js(HELP_STATE)
    c.r.check("AO-K12 (M2c AC8b.1) the Keyboard help button pressed with the mouse opens the panel (a dialog named \"Keyboard help\", aria-expanded true, focus "
              "in the panel); Escape closes it and focus returns to the button",
              bool(k_open) and k_st["open"] and k_st["store"] and k_st["expanded"] == "true" and k_st["focus"] == "ao-help" and not k_closed["open"]
              and k_closed["expanded"] == "false" and k_closed["focus"] == "ao-help-btn" and k_ax == [["dialog", "Keyboard help"], ["button", "Keyboard help"]],
              {"open": k_st, "closed": k_closed, "ax": k_ax})
    # AO-K12b (AC8b.1, D-AO8b-1): "?" from a section button opens it and Escape returns focus there; "?" in the ticker search is typed, not a shortcut;
    # "?" with the bar's confirmation open, and an auto-repeated "?", open nothing
    s.js("document.querySelector('#pui-nav [data-pui-nav=\"trade\"]').focus(); true")   # AO-K12b: the opener, focused (focus only)
    _key(s, "?")
    q_open = s.js(HELP_STATE)
    _key(s, "Escape")
    q_back = s.js(HELP_STATE)
    s.js("document.getElementById('tv-input').focus(); true")
    v0 = s.js("document.getElementById('tv-input').value")
    _key(s, "?")
    q_input = [s.js(HELP_STATE)["open"], s.js("document.getElementById('tv-input').value")]
    _key(s, "Backspace")
    v1 = s.js("document.getElementById('tv-input').value")
    s.js("document.activeElement && document.activeElement.blur && document.activeElement.blur(); true")   # AO-K12b: out of the ticker search
    q_press = s.press('#pui-status [data-pui="stop-bar"]')                          # AO-K12b: one real first press; it opens the confirmation only (AO-L17)
    s.wait("!!document.querySelector('#pui-status [data-pui-confirm=\"stop-bar\"]')", 10, "AO-K12b: the bar's confirmation")
    s.pump(0.4)
    _key(s, "?")
    q_bar = s.js(HELP_STATE)
    _key(s, "Escape")
    s.wait("!document.querySelector('#pui-status [data-pui-confirm]')", 10, "AO-K12b: closed by Escape")
    s.js("document.activeElement && document.activeElement.blur && document.activeElement.blur(); true")   # AO-K12b: focus on the page body
    _key_down(s, "?", repeat=True)
    _key_up(s, "?")
    q_rep = s.js(HELP_STATE)
    c.r.check("AO-K12b (M2c AC8b.1, D-AO8b-1) \"?\" from the TRADE button opens the help with focus in it, and Escape returns focus to TRADE; \"?\" in the ticker "
              "search is typed there and opens nothing; \"?\" with the bar's Stop confirmation open, and an auto-repeated \"?\", open nothing",
              q_open["open"] and q_open["focus"] == "ao-help" and not q_back["open"] and q_back["focus"] == "trade" and q_input[0] is False
              and q_input[1] == f"{v0}?" and v1 == v0 and bool(q_press) and q_bar["bar"] is True and not q_bar["open"] and not q_rep["open"],
              {"open": q_open["focus"], "back": q_back["focus"], "input": q_input, "restored": v1 == v0, "with_confirm": q_bar, "repeat": q_rep["open"]})
    # AO-K12c (D-M2c-3, D-M2c-5): the help open, then the bar's confirmation: Escape closes the confirmation first (focus back on the Stop, the help stays),
    # then the help (focus on the Stop, outside the panel, stays there)
    c_hb = s.press("#ao-help-btn")
    s.pump(0.4)
    c_open = s.js(HELP_STATE)
    c_press = s.press('#pui-status [data-pui="stop-bar"]')                          # AO-K12c: one real first press; it opens the confirmation only (AO-L17)
    s.wait("!!document.querySelector('#pui-status [data-pui-confirm=\"stop-bar\"]')", 10, "AO-K12c: the bar's confirmation")
    s.pump(0.4)
    c_conf = s.js(HELP_STATE)
    _key(s, "Escape")
    s.wait("!document.querySelector('#pui-status [data-pui-confirm]')", 10, "AO-K12c: closed by Escape")
    s.pump(0.3)
    c_esc1 = s.js(HELP_STATE)
    _key(s, "Escape")
    c_esc2 = s.js(HELP_STATE)
    c.r.check("AO-K12c (M2c D-M2c-3, D-M2c-5) with the help open and the bar's Stop confirmation opened over it: the first Escape closes the confirmation (focus "
              "back on the Stop, the help still open), the second closes the help and focus stays on the Stop; Confirm is never focused",
              bool(c_hb) and c_open["open"] and bool(c_press) and c_conf["open"] and c_conf["bar"] and c_conf["focus"] == "stop-bar-cancel" and c_esc1["open"] and not c_esc1["bar"]
              and c_esc1["focus"] == "stop-bar" and not c_esc2["open"] and c_esc2["focus"] == "stop-bar",
              {"open": c_open["open"], "confirm": c_conf, "esc1": c_esc1, "esc2": c_esc2})
    # AO-K12d (D-M2c-4): the help open and a mouse button held down on SYSTEM: Escape does nothing; once released (off the bar, so SYSTEM is not clicked),
    # Escape closes the help; focus, on SYSTEM since the mousedown (outside the panel), stays
    d_hb = s.press("#ao-help-btn")
    s.pump(0.4)
    sys0 = s.js("ProductUI.state.sysOpen === true")
    SYS = '#pui-status [data-pui="system"]'
    sxy = s.js(f"(() => {{ const b = document.querySelector('{SYS}').getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2, innerHeight]; }})()")
    s.b.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": sxy[0], "y": sxy[1]})   # AO-K12d: onto SYSTEM
    s.b.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": sxy[0], "y": sxy[1], "button": "left", "buttons": 1, "clickCount": 1})   # AO-K12d: held on SYSTEM
    s.pump(0.2)
    d_held = s.js(HELP_STATE)
    _key(s, "Escape")
    d_after = s.js(HELP_STATE)
    s.b.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 4, "y": sxy[2] - 4, "buttons": 1})   # AO-K12d: off the bar, still held
    s.b.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": 4, "y": sxy[2] - 4, "button": "left", "buttons": 0, "clickCount": 1})   # AO-K12d: released off the bar
    s.pump(0.8)
    d_rel = s.js(HELP_STATE)
    _key(s, "Escape")
    d_free = s.js(HELP_STATE)
    sys1 = s.js("ProductUI.state.sysOpen === true")
    c.r.check("AO-K12d (M2c D-M2c-4) with the help open and a mouse button held down on SYSTEM, Escape does nothing (the help stays open); after the release off "
              "the bar, Escape closes it and focus stays on SYSTEM; SYSTEM was never toggled",
              bool(d_hb) and d_held["open"] and d_held["held"] and d_after["open"] and d_after["held"] and d_rel["open"] and not d_rel["held"] and not d_free["open"]
              and d_free["focus"] == "system" and sys0 == sys1,
              {"held": d_held, "after_escape": d_after["open"], "released": d_rel["held"], "free": d_free, "system": [sys0, sys1]})
    # AO-K12e-390, -768, -1280, -1920 and AO-K12e-close (AC8b.4; split per width in m2c1b so no detail is cut off): with the help open, the Emergency Stop
    # is visible, enabled and not covered at 390, 768, 1280 and 1920 px, with the page at its top,
    # with the panel's end scrolled into view, and (m2c1, Final Review m2c L-5, the positive control) with the page scrolled so the bar is stuck at the top
    # and its box overlaps the panel's: the panel passes under the bar there, and the Stop is still the element hit at its centre; no horizontal scroll at
    # 390 px; then the panel's Close button closes it and focus returns to its opener
    UNDER = ("(() => { const p = document.getElementById('ao-help').getBoundingClientRect(), b = document.getElementById('pui-status').getBoundingClientRect(); "
             "return [Math.round(b.top), Math.round(b.bottom), Math.round(p.top), Math.round(p.bottom), Math.abs(b.top) < 1 && b.bottom > p.top && p.bottom > b.top]; })()")
    s.js("window.scrollTo(0, 0); true")
    e_hb = s.press("#ao-help-btn")
    s.pump(0.4)
    vis = {}
    for w, h, mobile in ((390, 844, True), (768, 1024, False), (1280, 720, False), (1920, 1080, False)):
        _viewport(s, w, h, mobile)
        s.js("window.scrollTo(0, 0); true")
        s.pump(0.8)
        top = s.js(f"__aoBox('{STOP}')")
        s.js("document.getElementById('ao-help').scrollIntoView({block: 'end'}); true")
        s.pump(0.8)
        end = s.js(f"__aoBox('{STOP}')")
        s.js("(() => { const p = document.getElementById('ao-help'), b = document.getElementById('pui-status'); "
             "window.scrollTo(0, Math.max(0, p.getBoundingClientRect().top + scrollY - b.getBoundingClientRect().height / 2)); return true; })()")   # AO-K12e: the panel under the stuck bar
        s.pump(0.8)
        under = s.js(UNDER)
        mid = s.js(f"__aoBox('{STOP}')")
        vis[f"{w}"] = {"top": short(top), "end": short(end), "under": under, "mid": short(mid), "ok": [ok(top), ok(end), ok(mid)], "open": s.js(HELP_STATE)["open"],
                       "x": s.js("__aoOverflow()") if w == 390 else None}
    _viewport(s, 1600, 900)
    s.js("window.scrollTo(0, 0); true")
    s.pump(0.4)
    e_close = s.press("#ao-help-close")
    s.pump(0.4)
    e_closed = s.js(HELP_STATE)
    # m2c1b: one check per width and one for the Close step, so no detail is cut off; together they are the single m2c1 condition, unchanged
    for w, h in ((390, 844), (768, 1024), (1280, 720), (1920, 1080)):
        v = vis[f"{w}"]
        c.r.check(f"AO-K12e-{w} (M2c AC8b.4) at {w}x{h} with the help open (opened by the Keyboard help button), the bar's Emergency Stop is visible, enabled and "
                  "not covered with the page at its top, with the panel's end scrolled into view, and with the panel scrolled under the stuck bar (under: bar top, bar "
                  "bottom, panel top, panel bottom, overlap; the positive control)" + ("; no horizontal scroll at 390 px" if w == 390 else ""),
                  bool(e_hb) and v["ok"] == [True, True, True] and v["open"] and bool(v["under"]) and v["under"][4] is True and (v["x"] is False if w == 390 else True), v)
    c.r.check("AO-K12e-close (M2c AC8b.1) after the four widths, the panel's Close button closes the help and focus returns to its opener, the Keyboard help button",
              bool(e_close) and not e_closed["open"] and e_closed["focus"] == "ao-help-btn", {"close": bool(e_close), "closed": e_closed})
    # AO-K12f (AC8b.2, AC8b.3): the rendered list is the page's own key table, row for row; the safety statement is the owner's text, word for word; the panel
    # holds text only
    f_list = s.js("(() => { const t = ProductUI.aoKeyTable().map((r) => [r.id, r.keys]); const d = [...document.querySelectorAll('#ao-help dt.ao-help-key')].map((x) => [x.dataset.aoKey, x.textContent]); "
                  "const sp = document.querySelectorAll('#ao-help .ao-help-safety'); return { same: JSON.stringify(t) === JSON.stringify(d), rows: d, "
                  "safety: sp.length === 1 ? sp[0].textContent : null, panels: document.querySelectorAll('#ao-help').length, "
                  "other: document.getElementById('ao-help').querySelectorAll('script, img, a, iframe, form, input, select, textarea').length, "
                  "buttons: [...document.getElementById('ao-help').querySelectorAll('button')].map((b) => b.id) }; })()")
    c.r.check("AO-K12f (M2c AC8b.2, AC8b.3) the panel lists exactly the page's key table (aoKeyTable), row for row; its safety statement is the owner's fixed text "
              "word for word; it holds text and one Close button only",
              bool(f_list) and f_list["same"] is True and len(f_list["rows"]) == 5 and f_list["safety"] == SAFETY_M2C and f_list["panels"] == 1 and f_list["other"] == 0
              and f_list["buttons"] == ["ao-help-close"], {**{k: v for k, v in (f_list or {}).items() if k != "safety"}, "safety_ok": bool(f_list) and f_list["safety"] == SAFETY_M2C})
    # AO-K12h (D-M2c-14): a held Enter on the help's Close acts once. First the positive control (m2c1, Final Review m2c L-6): Enter held on the TRADE
    # section button while TRADE is shown, a harmless unguarded button (its click runs go("trade") again: the section, the hash and a re-render of the TRADE
    # cards, no write and no ticker change, so no socket frame), one click per keydown, which proves CDP's repeats click a focused button. Then the guarded
    # case, with a harmless opener: the MORE section button, focused while on TRADE (focus only); "?" opens the help, Tab moves to Close, then one Enter
    # keydown, four auto-repeats and the keyup. The repeats land on MORE and are stopped, so MORE is never clicked and the section stays TRADE. The order is
    # recorded in the page (keydown, keyup and click, with their targets)
    hm = len(s.b.events)
    s.js("window.__aoHRec = []; if (!window.__aoHRecOn) { window.__aoHRecOn = 1; const rec = (e) => { const t = e.target; "
         "window.__aoHRec.push([e.type, e.key ? e.key + (e.repeat ? '(r)' : '') : null, t ? (t.id || (t.dataset && (t.dataset.pui || t.dataset.puiNav || (t.dataset.tab ? 'tab:' + t.dataset.tab : ''))) || t.tagName) : null, e.defaultPrevented]); }; "
         "for (const t of ['keydown', 'keyup', 'click']) document.addEventListener(t, rec, false); } true")   # AO-K12h: bubble-phase recorders (after AO's capture listener)
    h_line_of = lambda evs: " ".join(f"{EV_CODE.get(e[0], e[0])}:{(e[1] + '@') if e[1] else ''}{e[2]}{'!' if e[3] else ''}" for e in evs)   # noqa: E731
    s.js("document.querySelector('#pui-nav [data-pui-nav=\"trade\"]').focus(); true")   # AO-K12h control: the TRADE button, TRADE shown (focus only)
    s.js("window.__aoHRec = []; true")
    _key_down(s, "Enter")
    for _ in range(4):
        _key_down(s, "Enter", repeat=True)                                         # AO-K12h control: unguarded, so each repeat clicks TRADE again
    _key_up(s, "Enter")
    s.pump(0.6)
    p_ev = s.js("window.__aoHRec.slice()") or []
    p_clicks = [e[2] for e in p_ev if e[0] == "click"]
    p_downs = [e for e in p_ev if e[0] == "keydown"]
    p_sec = s.js("document.body.dataset.puiSection")
    s.js("document.querySelector('#pui-nav [data-pui-nav=\"more\"]').focus(); true")   # AO-K12h: the harmless opener, focused (focus only)
    _key(s, "?")
    h_open = s.js(HELP_STATE)
    _key(s, "Tab")
    h_tab = s.js(HELP_STATE)
    s.js("window.__aoHRec = []; true")
    _key_down(s, "Enter")
    for _ in range(4):
        _key_down(s, "Enter", repeat=True)
    _key_up(s, "Enter")
    s.pump(0.6)
    h_end = s.js(HELP_STATE)
    h_sec = s.js("document.body.dataset.puiSection")
    h_ev = s.js("window.__aoHRec.slice()") or []
    h_line = h_line_of(h_ev)
    h_posts = _net(s, hm, "POST")
    h_clicks = [e[2] for e in h_ev if e[0] == "click"]
    h_reps = [e for e in h_ev if e[0] == "keydown" and str(e[1]).endswith("(r)")]
    c.r.check("AO-K12h (M2c D-M2c-14) the positive control first: Enter held on the TRADE button (TRADE shown) clicks it once per keydown (5), none prevented, each "
              "click with main's own nested legacy tab click (go(\"trade\") -> openLegacy(\"trader\"): c:tab:trader, 5) and no other click; then "
              "Enter held on the help's Close (opened by \"?\" from the MORE button while on TRADE): the first keydown closes the help and focus returns to MORE; "
              "the four auto-repeats land on MORE and are all stopped, so MORE is never clicked and the section stays TRADE; no POST. Events: kd keydown, ku "
              "keyup, c click, (r) a repeat, ! default prevented",
              len(p_downs) == 5 and [x for x in p_clicks if x == "trade"] == ["trade"] * 5 and [x for x in p_clicks if x != "trade"] == ["tab:trader"] * 5
              and not any(e[3] for e in p_downs) and p_sec == "trade"
              and h_open["open"] and h_open["focus"] == "ao-help" and h_tab["focus"] == "ao-help-close" and not h_end["open"] and h_end["focus"] == "more"
              and h_sec == "trade" and h_clicks == ["ao-help-close"] and len(h_reps) == 4 and all(e[2] == "more" and e[3] is True for e in h_reps) and h_posts == [],
              {"control": h_line_of(p_ev), "open": h_open["focus"], "tab": h_tab["focus"], "end": [h_end["open"], h_end["focus"]], "section": h_sec, "events": h_line,
               "posts": h_posts})

    # AO-K12g (AC8b.5): nothing sent over AO-K12 to AO-K12f and AO-K12h
    s.rules[:] = []
    s.intercept()
    help_sent = _sent_nothing(s, h0)
    c.r.check("AO-K12g (M2c AC8b.5) over the keyboard help checks: no POST attempted (the CDP Network log's requestWillBeSent; every POST also failed at the "
              "network), no latch read, no request other than the page's own polls, no socket frame, no Stop outcome",
              _nothing(help_sent), help_sent)
    # AO-K12i (m2c1, Final Review m2c L-3): an opener in a section that is then hidden. "?" from the ticker search's Open button in TRADE (focus only; it is
    # never pressed), then Alt+2 (POSITIONS, the help stays open), then the panel's Close: the opener cannot take focus, so focus goes to the Keyboard help
    # button. After AO-K12g, since POSITIONS makes its own reads (as AO-K02); no POST
    im = len(s.b.events)
    s.js("document.querySelector('#tv-search button[type=\"submit\"]').focus(); true")   # AO-K12i: the opener in TRADE, focused (focus only)
    i_from = s.js(HELP_STATE)["focus"]
    _key(s, "?")
    i_open = s.js(HELP_STATE)
    _key(s, "2", "alt")
    s.pump(0.6)
    i_sec = s.js("document.body.dataset.puiSection")
    i_mid = s.js(HELP_STATE)
    i_close = s.press("#ao-help-close")
    s.pump(0.4)
    i_end = s.js(HELP_STATE)
    i_posts = _net(s, im, "POST")
    _key(s, "1", "alt")
    s.pump(0.6)
    c.r.check("AO-K12i (M2c m2c1 L-3) \"?\" from the ticker search's Open button in TRADE, then Alt+2 (the help stays open over POSITIONS), then the panel's Close: "
              "the opener is in a hidden section and cannot take focus, so focus goes to the Keyboard help button; no POST",
              i_open["open"] and i_sec == "positions" and i_mid["open"] and bool(i_close) and not i_end["open"] and i_end["focus"] == "ao-help-btn" and i_posts == [],
              {"from": i_from, "open": i_open["open"], "section": i_sec, "mid": i_mid["open"], "end": [i_end["open"], i_end["focus"]], "posts": i_posts})


def _shot(c, s, name, selector=None):
    """A side-page screenshot in the harness's artifact directory (the main page's c.shot is never used here)."""
    path = Path(c.out) / f"{name}.png"
    s.b.screenshot(path, selector)
    c.r.screenshots.append(path.name)


# ---------------------------------------------------------------------------------------------------------------------------------------------------------
# Task AO P1 (Chart and Trade Layout; CHART_UX_DESIGN_NOTE_2026-11-22 with decisions D-1 to D-16): the chart's timeframes, states, layout, Expand and the
# stored choice, in its own side page (a fresh profile). Its presses: the chart header's own buttons (the five timeframes, Expand, Load again), and real keys
# on the timeframe selector and Escape. The page loads as a user's does (its default ticker subscribed); no ticker is switched and nothing is written. The
# simulator has no exchange sessions (D-3): what each timeframe draws is compared with a Python oracle over the page's own minutes. Check names start AO-C.
TF_LIST = ("1H", "1D", "1W", "6M", "1Y")
UNAVAILABLE = {"6M": "6M history is not available in this build. The app has only ~5 days of 1-minute bars and no daily-bar source yet, so no 6-month chart is shown, and none is substituted.",
               "1Y": "1Y history is not available in this build. The app has only ~5 days of 1-minute bars and no daily-bar source yet, so no 1-year chart is shown, and none is substituted."}
CHART_JS = r"""(() => { window.__aoChart = () => { const w = document.querySelector('#tv-body .tv-chart-wrap'), b = w ? w.getBoundingClientRect() : null, st = document.querySelector('.ao-chart-state');
  const q = (s) => (document.querySelector(s) || {}).textContent || '';
  return { box: b ? [Math.round(b.left), Math.round(b.top), Math.round(b.width), Math.round(b.height)] : null, vh: innerHeight, title: q('.ao-chart-title'),
           radios: [...document.querySelectorAll('.ao-tf-btn')].map((x) => [x.dataset.aoTf, x.getAttribute('aria-checked')]), state: st ? st.dataset.aoChartState : null,
           overlay: !!st && !st.classList.contains('ao-off'), text: st ? st.innerText.replace(/\s+/g, ' ').trim() : '', shown: TraderView.aoShown(), cov: q('.ao-leg-cov'), ohlc: q('.ao-leg-ohlc'),
           pw: !!document.querySelector('.ao-chart-pw:not(.ao-off)'), fresh: q('.ao-chart-fresh'), expanded: document.body.classList.contains('ao-expanded'),
           empty: document.body.classList.contains('pui-chart-empty'), debug: ProductUI.aoChartDebug() }; }; return true; })()"""
SNAP = "(() => { TraderView.aoRepaint(); return __aoChart(); })()"                    # one turn: the redraw and its window read together
GEO = ("(() => { window.scrollTo(0, 0); const r = (s) => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); const cs = getComputedStyle(e); "
       "return b.width > 0 && b.height > 0 && cs.display !== 'none' ? [Math.round(b.left), Math.round(b.top), Math.round(b.right), Math.round(b.bottom)] : null; }; "
       "return { wrap: r('#tv-body .tv-chart-wrap'), left: r('#tv-body .tv-left'), risk: r('#pui-cards .pui-card.risk'), agent: r('#pui-cards .pui-card.agent'), pos: r('#pui-cards .pui-card.position'), "
       "focus: r('#pui-cards .pui-focus'), bot: r('#pui-bot-activity'), wl: r('.ao-chart-wl'), adj: !!document.querySelector('#pui-cards + #pui-bot-activity'), vh: innerHeight, "
       "overflow: document.documentElement.scrollWidth > innerWidth + 1 }; })()")
THROW_STORAGE = "Object.defineProperty(window, 'localStorage', { configurable: true, get() { throw new DOMException('blocked by the harness', 'SecurityError'); } });"


def _tf_oracle(dbg, tf):
    """What the chart must hold for one timeframe on the simulator (D-3), from the page's own minutes [time, o, h, l, c, v], written from the design."""
    mins = dbg.get("minutes") or []
    if tf not in ("1H", "1D", "1W"):
        return []
    if tf == "1D":
        return mins[-390:]
    if tf == "1H":
        end = int(dbg["now"] // 1000) // 60 * 60
        return [m for m in mins if end - 3540 <= m[0] <= end]
    out = []
    for m in mins:
        start = m[0] - m[0] % 900
        if out and out[-1][0] == start:
            k = out[-1]
            k[2], k[3], k[4], k[5] = max(k[2], m[2]), min(k[3], m[3]), m[4], k[5] + m[5]
        else:
            out.append([start, m[1], m[2], m[3], m[4], m[5]])
    return out


def _same_bars(a, b):
    return len(a) == len(b) and all(all(abs(float(x) - float(y)) < 1e-6 for x, y in zip(p, q)) for p, q in zip(a, b))


def _chart_ready(s, timeout=60):
    _trade_ready(s, timeout)
    s.js(AO_JS)
    s.js(CHART_JS)
    s.wait("!!document.querySelector('.ao-chart-head') && (ProductUI.aoChartDebug().cached || ['6M', '1Y'].includes(ProductUI.aoChartDebug().tf))", timeout,
           "the chart header and its history (6M and 1Y read none)")
    s.pump(0.5)


def _tf(s, tf):
    """One real pointer press on the chart header's own timeframe button (a display control: it changes the chart only)."""
    ok = s.press(f'.ao-tf-btn[data-ao-tf="{tf}"]')
    s.wait(f"document.querySelector('.ao-tf-btn[data-ao-tf=\"{tf}\"]').getAttribute('aria-checked') === 'true'", 10, f"{tf} chosen")
    s.pump(0.3)
    return ok


def ao_chart_timeframes(c):
    """Task AO P1: the timeframe selector (radiogroup, 1D by default on a fresh profile), what each timeframe draws against an oracle (1W only 15-minute
    buckets, 6M and 1Y nothing and the unavailable text), the frame's box the same in every timeframe and state (LOADING and ERROR for real, at the network;
    EMPTY and STALE by the display fixture; main's own compact empty state as the positive control), live candles never relabelled, the request log of the
    timeframe switches (no read, no POST, no socket frame), the layout at 390, 768, 1280, 1400 and 1920 px (chart first, the rail with the Risk card first, Bot
    Activity below), the Emergency Stop visible and uncovered at each width, Expand and Escape, the arrow keys, the legend, Expand only in the default layout
    (AO-C13), the 15 s history deadline with Load again and a late answer ignored (AO-C03c-15s), and the stored choice across reloads (an invalid value and a
    throwing storage give 1D). Read only: no ticker switch, no write."""
    w0 = _ao_world()
    s = Side(c, 1600, 900)
    errors = None
    try:
        m0 = len(s.b.events)
        s.open("/")
        _chart_ready(s)
        _chart_checks(c, s, m0)
        errors = s.b.js_errors()
    finally:
        s.close()
    w1 = _ao_world()
    if errors is not None:
        c.r.check("AO-C00 the chart side page raised no uncaught script error (its loads, the throwing storage included)", errors == [], errors[:5])
    keys = ("ready", "intents", "broker_posts", "mode", "kill", "pause", "daily_halt")
    c.r.check("AO-C00b the chart side page changed nothing a later flow depends on (READY episodes, order intents, broker POSTs, the mode, the kill, pause and "
              "daily-halt flags)", {k: w0[k] for k in keys} == {k: w1[k] for k in keys}, {"before": w0, "after": w1})


def _chart_checks(c, s, m0):
    first = s.js("__aoChart()")
    loads = [r for r in _net(s, m0) if r.startswith("GET /api/terminal/candles/")]
    c.r.check("AO-C01 a fresh profile shows 1D chosen (the one checked radio), nothing stored yet, and one history read for the page's ticker (GET "
              "/api/terminal/candles/{symbol}, once per symbol switch)", [r for r in first["radios"] if r[1] == "true"] == [["1D", "true"]] and " · 1D · " in first["title"]
              and s.js("(() => { try { return localStorage.getItem('pui.chart.timeframe'); } catch (e) { return 'threw'; } })()") is None and len(loads) == 1,
              {"radios": first["radios"], "title": first["title"], "loads": loads})
    boxes = {}
    mark = len(s.b.events)
    for tf in TF_LIST:
        _tf(s, tf)
        v = s.js(SNAP)
        boxes[tf] = v["box"]
        dbg, shown = v["debug"], v["shown"]
        want = _tf_oracle(dbg, tf)
        checked = [r[0] for r in v["radios"] if r[1] == "true"]
        if tf in ("6M", "1Y"):
            ok = checked == [tf] and shown["bars"] == 0 and shown["volume"] == 0 and v["overlay"] and v["state"] == "UNAVAILABLE" and UNAVAILABLE[tf] in v["text"] and not v["empty"]
            c.r.check(f"AO-C02-{tf}: chosen alone; the chart holds no bar and no volume; the unavailable overlay with its exact text; main's empty state untouched",
                      ok, {"checked": checked, "shown": [shown["bars"], shown["volume"]], "state": v["state"], "text": v["text"][:220], "empty": v["empty"]})
        else:
            times = shown["times"]
            ok = checked == [tf] and f" · {tf} · " in v["title"] and times == [b[0] for b in dbg["bars"]] and _same_bars(dbg["bars"], want) and not v["overlay"] and not v["empty"]
            if tf == "1W":
                ok = ok and all(t % 900 == 0 for t in times) and v["pw"] and v["cov"].startswith("1W · SIMULATED · ")
            c.r.check(f"AO-C02-{tf}: chosen alone; the chart holds exactly the oracle's bars for the page's minutes (1W: only 15-minute buckets, the PARTIAL WEEK "
                      "badge and the simulated coverage line)", ok, {"checked": checked, "title": v["title"], "n": [len(times), len(want)], "first_last": [times[:1], times[-1:]],
                                                                   "cov": v["cov"][:160], "pw": v["pw"]})
        _shot(c, s, f"ao_p1_{tf}_1600")
    sent = _sent_nothing(s, mark)
    c.r.check("AO-C05 switching through the five timeframes sent nothing: no request (the history is cached), no POST, no subscribe or unsubscribe frame",
              _nothing(sent) and [r for r in _net(s, mark) if "/api/terminal/" in r] == [], {"sent": sent, "terminal": [r for r in _net(s, mark) if "/api/terminal/" in r]})
    # live candles under 1W and 6M: never a minute bar under those labels (the simulator sends one every second)
    _tf(s, "1W")
    s.pump(3.5)
    live = s.js("__aoChart()")
    _tf(s, "6M")
    s.pump(3.5)
    live6 = s.js("__aoChart()")
    c.r.check("AO-C04 over 3.5 s of live candles, 1W holds only 15-minute buckets equal to its window and 6M holds nothing (no minute bar is drawn under either label)",
              len(live["shown"]["times"]) > 0 and all(t % 900 == 0 for t in live["shown"]["times"]) and live["shown"]["times"] == [b[0] for b in live["debug"]["bars"]]
              and live6["shown"]["bars"] == 0,
              {"1W": [len(live["shown"]["times"]), live["shown"]["times"][-2:]], "6M": live6["shown"]["bars"]})
    _tf(s, "1D")
    # the states: EMPTY and STALE by the display fixture, then main's compact empty state (the positive control: its wrap is 250 px)
    s.js("ProductUI.aoChartForce('EMPTY'); true")
    v_empty = s.js("__aoChart()")
    s.js("ProductUI.aoChartForce('STALE'); true")
    v_stale = s.js("__aoChart()")
    s.js("ProductUI.aoChartForce(null); true")
    s.js("ProductUI.renderChart(ProductUI.chartModel({ active: 'NVDA', candles: 0, pending: { candles: false }, connState: 'connected' }, false, 'SIMULATED DATA')); true")
    s.pump(0.3)
    legacy = s.js("__aoChart()")
    s.js("ProductUI.renderChart(null); true")
    s.pump(2.3)
    same = lambda a, b: bool(a) and bool(b) and all(abs(x - y) <= 1 for x, y in zip(a, b))   # noqa: E731
    base = boxes["1D"]
    c.r.check("AO-C03a the chart frame's box is the same (within 1 px) in all five timeframes and with the EMPTY overlay and the STALE badge; AO's states never set main's "
              "pui-chart-empty", all(same(base, b) for b in boxes.values()) and same(base, v_empty["box"]) and same(base, v_stale["box"]) and v_empty["state"] == "EMPTY"
              and v_empty["overlay"] and v_stale["fresh"].startswith("STALE") and not v_empty["empty"] and not v_stale["empty"],
              {"boxes": boxes, "empty": [v_empty["box"], v_empty["state"]], "stale": [v_stale["box"], v_stale["fresh"][:60]]})
    c.r.check("AO-C03b the positive control: main's own compact empty state (forced, as flows.py's check does) still changes the frame (pinned 250 px), so the "
              "measurement sees a change; AO's overlay stays off there", legacy["empty"] and abs(legacy["box"][3] - 250) <= 2 and not same(base, legacy["box"]) and not legacy["overlay"],
              {"legacy": [legacy["box"], legacy["empty"], legacy["state"]]})
    _layout_and_stop(c, s)
    _expand_keys_legend(c, s)
    _expand_view_details(c, s)
    _loading_error(c, s, boxes["1D"])
    _stored_choice(c, s)


def _layout_and_stop(c, s):
    """AO-C07 to AO-C09: the layout at five sizes (D-1, D-9) and the bar's Emergency Stop visible, enabled and uncovered at the top and with the chart under
    the stuck bar."""
    for w, h, mobile in ((1920, 1080, False), (1400, 900, False), (1280, 720, False), (768, 1024, False), (390, 844, True)):
        _viewport(s, w, h, mobile)
        s.pump(1.0)
        g = s.js(GEO)
        top = s.js(f"__aoBox('{STOP}')")
        s.js("(() => { const w = document.querySelector('#tv-body .tv-chart-wrap'); window.scrollTo(0, Math.max(0, w.getBoundingClientRect().top + scrollY - 40)); return true; })()")
        s.pump(0.4)
        under = s.js(f"__aoBox('{STOP}')")
        s.js("window.scrollTo(0, 0); true")
        card_stop = s.js("__aoInView('#pui-cards [data-pui=\"stop\"], #pui-cards [data-pui=\"clear\"]')")
        ok_stop = lambda b: bool(b) and b["vis"] and b["hit"] and not b["disabled"] and b["top"] >= 0 and b["bottom"] <= b["vh"] + 1   # noqa: E731
        wrap, risk, agent, pos = g["wrap"], g["risk"], g["agent"], g["pos"]
        wid = lambda b: b[2] - b[0]   # noqa: E731
        if w >= 1101:
            # H1b (owner, 2026-11-22): the Agent card under the chart in the chart column, the widest card; the rail Risk first (D-1), then Position
            lay = (bool(wrap and risk and agent and pos) and risk[0] >= wrap[2] and risk[1] < pos[1] and agent[1] >= wrap[3] and agent[2] <= risk[0]
                   and wid(agent) > wid(risk) and wid(agent) > wid(pos) and bool(g["bot"]) and g["bot"][1] >= max(wrap[3], agent[3], pos[3])
                   and wrap[1] < g["vh"] and (bool(g["left"]) and g["left"][2] <= wrap[0] if w >= 1500 else g["left"] is None and bool(g["wl"])))
        else:
            # F1 (owner, m3p1b): at 1100 px and below one column below the chart: the Risk card, then the Agent card, then Position (equal widths)
            lay = (bool(wrap and risk and agent and pos) and risk[1] >= wrap[3] and risk[1] < agent[1] < pos[1] and wid(agent) >= wid(risk) and wid(agent) >= wid(pos)
                   and (g["focus"] is None or g["focus"][3] <= wrap[1]) and (g["left"] is None or g["left"][1] >= wrap[3]))
        c.r.check(f"AO-C07-{w}: the bar's Emergency Stop is visible, enabled, not covered and in view at the top and with the chart under the stuck bar",
                  ok_stop(top) and ok_stop(under), {"top": top, "under": under})
        order = ("the Agent card under the chart and the widest card, the rail with the Risk card first, then Position" if w >= 1101 else
                 "below the chart the Risk card, then the Agent card, then Position (equal widths)")
        c.r.check(f"AO-C09-{w}: chart first: {'the watchlist left, ' if w >= 1500 else 'the watchlist folded, ' if w >= 1101 else 'one column, '}{order}, Bot Activity below; "
                  "'#pui-cards + #pui-bot-activity' kept; no horizontal overflow" + ("; the Risk card's Stop in view at 1280x720" if (w, h) == (1280, 720) else ""),
                  lay and g["adj"] and not g["overflow"] and (card_stop is True if (w, h) == (1280, 720) else True), {"geo": g, "risk_card_stop_in_view": card_stop})
        if w in (1920, 1400):
            c.r.check(f"AO-C08-{w}: the chart frame's top is inside the first viewport", bool(wrap) and wrap[1] < g["vh"], {"wrap": wrap, "vh": g["vh"]})
        _shot(c, s, f"ao_p1_layout_{w}")
    _viewport(s, 1600, 900)


def _expand_keys_legend(c, s):
    """AO-C10 to AO-C12: Expand (D-6: the rail moves below the chart, the watchlist hidden, Escape ends it), the selector's arrow keys (D-15) and the legend."""
    mark = len(s.b.events)
    g0 = s.js(GEO)
    pressed = s.press(".ao-chart-exp")
    s.pump(0.5)
    g1, exp1, top = s.js(GEO), s.js("__aoChart()"), s.js(f"__aoBox('{STOP}')")
    _shot(c, s, "ao_p1_expand_1600")
    _key(s, "Escape")
    exp2 = s.js("__aoChart()")
    ok = (pressed and exp1["expanded"] and s.js("document.querySelector('.ao-chart-exp').getAttribute('aria-pressed')") == "false" and not exp2["expanded"]
          and g1["wrap"][2] - g1["wrap"][0] > g0["wrap"][2] - g0["wrap"][0] + 100 and abs((g1["wrap"][3] - g1["wrap"][1]) - (g0["wrap"][3] - g0["wrap"][1])) <= 1
          and g1["left"] is None and bool(g1["risk"] and g1["agent"] and g1["pos"]) and g1["risk"][1] >= g1["wrap"][3] and g1["risk"][1] < g1["agent"][1] < g1["pos"][1]
          and bool(top) and top["vis"] and top["hit"] and not top["disabled"])
    c.r.check("AO-C10 Expand at 1600x900: the chart takes the full width at the same height, the watchlist is hidden, and below the chart come the Risk card, then the "
              "Agent card, then Position (F1); the bar's Emergency Stop stays visible, enabled and is the element hit at its centre; Escape ends Expand", ok,
              {"before": g0["wrap"], "after": g1["wrap"], "risk": g1["risk"], "agent": g1["agent"], "pos": g1["pos"], "left": g1["left"], "stop": top, "after_escape": exp2["expanded"]})
    s.js("document.querySelector('.ao-tf-btn.ao-on').focus(); true")
    before = [r[0] for r in s.js("__aoChart()")["radios"] if r[1] == "true"]
    _key(s, "ArrowRight")
    after = s.js("[[...document.querySelectorAll('.ao-tf-btn')].filter((x) => x.getAttribute('aria-checked') === 'true').map((x) => x.dataset.aoTf), document.activeElement && document.activeElement.dataset.aoTf]")
    order = list(TF_LIST)
    c.r.check("AO-C11 the selector's ArrowRight chooses and focuses the next timeframe", bool(before) and after[0] == [order[(order.index(before[0]) + 1) % 5]] and after[1] == after[0][0],
              {"before": before, "after": after})
    _tf(s, "1D")
    xy = s.js("(() => { const b = document.querySelector('#tv-body .tv-chart-wrap').getBoundingClientRect(); return [Math.round(b.left + b.width / 2), Math.round(b.top + b.height / 2)]; })()")
    s.b.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": xy[0], "y": xy[1]})   # AO-C12: a hover over the chart (moves the crosshair only)
    s.pump(0.5)
    leg = s.js("[ProductUI.aoChartStore().xTime, (document.querySelector('.ao-leg-ohlc') || {}).textContent || '']")
    c.r.check("AO-C12 the legend follows the crosshair: O H L C V and the hovered bar's time in New York", leg[0] is not None and bool(re.match(r"O \d+\.\d\d H \d+\.\d\d L \d+\.\d\d C \d+\.\d\d V [\d,]+ · ", leg[1] or "")),
              {"xTime": leg[0], "legend": leg[1]})
    sent = _sent_nothing(s, mark)
    c.r.check("AO-C10b Expand, Escape, the arrow key and the hover sent nothing: no request, no POST, no subscribe or unsubscribe frame", _nothing(sent), sent)


EXPAND_STATE = ("[ProductUI.aoChartExpanded(), document.body.classList.contains('ao-expanded'), ProductUI.aoKeyContext(document.body).expanded, "
                "document.body.classList.contains('pui-collapsed')]")


def _expand_view_details(c, s):
    """AO-C13 (F4, m3p1b): Expand only in the default layout. In View details (main's own layout switch, as AO-L09 uses it) the Expand button is not shown,
    a direct call is refused and the layout is unchanged, and Escape does nothing to Expand there (the key context's expanded is false); back in the
    default layout the button shows again with Expand off. No button is pressed; no POST and no subscribe or unsubscribe frame."""
    mark = len(s.b.events)
    shown0 = s.visible(".ao-chart-exp")
    s.js("ProductUI.expandDetails(); true")                                        # AO-C13: View details (main's own switch, this side page's own profile)
    s.pump(0.8)
    g0, st0 = s.js(GEO), s.js(EXPAND_STATE)
    hidden = not s.visible(".ao-chart-exp")
    refused = s.js("ProductUI.aoChartExpand(true)")                                # AO-C13: a direct call outside the default layout (refused)
    s.pump(0.4)
    g1, st1 = s.js(GEO), s.js(EXPAND_STATE)
    s.js("ProductUI.collapseDetails(); true")                                      # AO-C13: back to the default layout
    s.pump(0.8)
    shown1, st2 = s.visible(".ao-chart-exp"), s.js(EXPAND_STATE)
    sent = _sent_nothing(s, mark)
    near = lambda a, b: (a is None and b is None) or (bool(a) and bool(b) and all(abs(x - y) <= 1 for x, y in zip(a, b)))   # noqa: E731
    same = all(near(g0[k], g1[k]) for k in ("wrap", "left", "risk", "agent", "pos", "bot"))
    c.r.check("AO-C13 (F4) Expand only in the default layout: in View details the Expand button is not shown, a direct call is refused and changes nothing (the "
              "layout unchanged, Expand off, the key context's expanded false), and back in the default layout the button shows again; no POST, no subscribe or "
              "unsubscribe frame",
              shown0 and hidden and refused is False and same and st0 == [False, False, False, False] and st1 == [False, False, False, False] and shown1
              and st2 == [False, False, False, True] and sent["posts"] == [] and sent["frames"] == [0, 0],
              {"shown": [shown0, not hidden, shown1], "refused": refused, "states": [st0, st1, st2], "same": same, "before": g0, "after": g1, "sent": sent})


def _loading_error(c, s, base):
    """AO-C03c: LOADING and ERROR for real: the page reloads with its history read held at the network, then failed; Load again reads once and recovers."""
    s.rules[:] = [lambda method, url, stage, p: "hold" if stage == "request" and method == "GET" and "/api/terminal/candles/" in url else None]
    s.intercept(api=True)
    s.open("/")
    s.js(AO_JS)
    s.js(CHART_JS)
    s.wait("!!document.querySelector('.ao-chart-state') && document.querySelector('.ao-chart-state').dataset.aoChartState === 'LOADING'", 60, "the LOADING overlay")
    s.wait("TraderView.state.candles > 0", 60, "the stream's minutes")
    s.pump(2.3)
    loading = s.js("__aoChart()")
    s.release(lambda h: "/api/terminal/candles/" in h["url"], how="fail")
    s.wait("document.querySelector('.ao-chart-state').dataset.aoChartState === 'ERROR'", 30, "the ERROR overlay")
    error = s.js("__aoChart()")
    s.rules[:] = []
    s.intercept()
    m = len(s.b.events)
    again = s.press(".ao-chart-act")
    s.wait("ProductUI.aoChartDebug().cached && document.querySelector('.ao-chart-state').dataset.aoChartState === 'OK'", 30, "Load again")
    reads = [r for r in _net(s, m) if "/api/terminal/" in r]
    same = lambda a, b: bool(a) and bool(b) and all(abs(x - y) <= 1 for x, y in zip(a, b))   # noqa: E731
    c.r.check("AO-C03c LOADING (the read held) and ERROR (the read failed at the network) are overlays in the same frame, with nothing drawn; the ERROR text says nothing "
              "shown is from another timeframe; Load again makes exactly one read", same(base, loading["box"]) and same(base, error["box"]) and loading["shown"]["bars"] == 0
              and error["shown"]["bars"] == 0 and "Nothing shown is from another timeframe." in error["text"] and "Load again" in error["text"] and again
              and len(reads) == 1 and reads[0].startswith("GET /api/terminal/candles/"),
              {"loading": [loading["box"], loading["text"][:80]], "error": [error["box"], error["text"][:160]], "reads": reads})
    _shot(c, s, "ao_p1_error_1600")
    _history_deadline(c, s, base)


CACHE_AT = "(() => { const c = ProductUI.aoChartStore(), k = TraderView.state.active; return [c.cache[k] ? c.cache[k].at : null, c.superseded, c.loading[k] || 0]; })()"


def _history_deadline(c, s, base):
    """AO-C03c-15s (F3, m3p1b): a history read that never answers. The page reloads with its read held at the network; by the clock, at 15 s
    (AO_HISTORY_WAIT_MS, evaluated by the 2 s tick's render: no timer) the overlay says the history did not arrive, with Load again, and the page sent no
    read by itself. One real press on Load again sends exactly one new GET, which is let through, and the chart recovers; the superseded read is then let
    through late and changes nothing on the screen or in the cache (only the count of superseded unanswered reads goes back to 0)."""
    s.rules[:] = [lambda method, url, stage, p: "hold" if stage == "request" and method == "GET" and "/api/terminal/candles/" in url else None]
    s.intercept(api=True)
    m_open = len(s.b.events)
    s.open("/")
    s.js(AO_JS)
    s.js(CHART_JS)
    s.wait("!!document.querySelector('.ao-chart-state') && document.querySelector('.ao-chart-state').dataset.aoChartState === 'LOADING'", 60, "the LOADING overlay (read held)")
    s.wait("document.querySelector('.ao-chart-state').dataset.aoChartState === 'ERROR'", 45, "the 15 s deadline")
    late = s.js("__aoChart()")
    button = s.visible(".ao-chart-act")
    first = [r for r in _net(s, m_open) if r.startswith("GET /api/terminal/candles/")]
    s.rules[:] = []                                                                # the next read goes through; the held one stays held
    m = len(s.b.events)
    again2 = s.press(".ao-chart-act")
    s.wait("ProductUI.aoChartDebug().cached && document.querySelector('.ao-chart-state').dataset.aoChartState === 'OK'", 30, "Load again after the deadline")
    reads = [r for r in _net(s, m) if "/api/terminal/" in r]
    rec = s.js("__aoChart()")
    at0 = s.js(CACHE_AT)
    s.release(lambda h: "/api/terminal/candles/" in h["url"])                     # AO-C03c-15s: the superseded read, let through late
    s.wait("ProductUI.aoChartStore().superseded === 0", 30, "the superseded read's late answer")
    s.pump(0.5)
    at1, after = s.js(CACHE_AT), s.js("__aoChart()")
    s.intercept()                                                                  # Fetch off again (nothing is held)
    same = lambda a, b: bool(a) and bool(b) and all(abs(x - y) <= 1 for x, y in zip(a, b))   # noqa: E731
    c.r.check("AO-C03c-15s (F3) a read held with no answer: at 15 s by the clock the overlay says the history did not arrive, nothing drawn, Load again shown, and "
              "no read sent by itself; Load again sends exactly one new GET and the chart recovers; the superseded read's late answer changes nothing",
              late["state"] == "ERROR" and "Chart history did not arrive within 15 s. Nothing shown is from another timeframe." in late["text"] and "Load again" in late["text"]
              and button and late["shown"]["bars"] == 0 and same(base, late["box"]) and len(first) == 1 and again2 and len(reads) == 1
              and reads[0].startswith("GET /api/terminal/candles/") and rec["state"] == "OK" and rec["shown"]["bars"] > 0 and at0[1] == 1 and at0[2] == 0
              and at1[0] == at0[0] and at1[1] == 0 and after["state"] == "OK",
              {"late": [late["state"], late["text"][:160], late["box"]], "button": button, "first": first, "reads": reads, "recovered": [rec["state"], rec["shown"]["bars"]],
               "cache_at_superseded_loading": [at0, at1], "after": after["state"]})
    _shot(c, s, "ao_p1_deadline_1600")


def _stored_choice(c, s):
    """AO-C06: the stored choice (D-14): 1W and 6M come back after a reload; an invalid stored value and a throwing storage give 1D."""
    seen = {}
    for tf in ("1W", "6M"):
        _tf(s, tf)
        s.open("/")
        _chart_ready(s)
        v = s.js("__aoChart()")
        seen[tf] = [[r[0] for r in v["radios"] if r[1] == "true"], v["state"]]
    s.js("localStorage.setItem('pui.chart.timeframe', '5Y'); true")              # AO-C06: an invalid stored value
    s.open("/")
    _chart_ready(s)
    seen["5Y"] = [[r[0] for r in s.js("__aoChart()")["radios"] if r[1] == "true"]]
    s.inject(THROW_STORAGE)
    try:
        s.open("/")
        _chart_ready(s)
        seen["throws"] = [[r[0] for r in s.js("__aoChart()")["radios"] if r[1] == "true"]]
        _tf(s, "1W")
        seen["throws_pick"] = [[r[0] for r in s.js("__aoChart()")["radios"] if r[1] == "true"]]
    finally:
        s.uninject()
    c.r.check("AO-C06 the stored choice: 1W and 6M (with its unavailable overlay) come back after a reload; a stored 5Y and a storage that throws give 1D, and a "
              "choice still works without storage", seen == {"1W": [["1W"], "OK"], "6M": [["6M"], "UNAVAILABLE"], "5Y": [["1D"]], "throws": [["1D"]], "throws_pick": [["1W"]]}, seen)


# ---------------------------------------------------------------------------------------------------------------------------------------------------------
# Task AO P2 (portfolio overview; TASK_AO_P2_SCOPE_AND_DESIGN_2026-11-22, owner decisions OD-P2-1 to OD-P2-8): AO's own #ao-pf section on POSITIONS, in its
# own side page. The live page first (the harness has no user-managed source), then one 30 s POSITIONS cycle's request log, then three in-memory fixtures
# through ProductUI.aoPfForce (no request; mixed ownership, stale, unavailable and hostile strings), the Emergency Stop and the page width at five widths, and
# the live page again. It presses nothing (the page opens on #positions); the folds are opened by script in the side page only. Read only: nothing is
# written through any route. Check names start AO-P.
PF_JS = r"""(() => { const r = document.getElementById('ao-pf'); if (!r) return null;
  const t = (e) => (e ? e.textContent.replace(/\s+/g, ' ').trim() : '');
  return { next: r.nextElementSibling ? r.nextElementSibling.id : null, parent: r.parentElement ? r.parentElement.id : null,
           srcs: [...r.querySelectorAll('[data-ao-pf-src]')].map((e) => [e.dataset.aoPfSrc, e.dataset.aoPfState, e.className, t(e)]),
           groups: [...r.querySelectorAll('[data-ao-pf-group]')].map((g) => [g.dataset.aoPfGroup, t(g.querySelector('h3')), [...g.querySelectorAll('tr[data-ao-pf-row]')].map((x) => [...x.children].map(t)),
                    [...g.querySelectorAll('[data-ao-pf-state]')].map((e) => e.dataset.aoPfState), t(g)]),
           kv: Object.fromEntries([...r.querySelectorAll('[data-ao-pf-kv]')].map((e) => [e.dataset.aoPfKv, t(e)])),
           top: [...r.children].filter((e) => e.dataset && e.dataset.aoPfState).map((e) => [e.dataset.aoPfState, t(e)]),
           sym: [...r.querySelectorAll('details[data-ao-pf-fold="symbol"] tr[data-ao-pf-row]')].map((x) => [...x.children].map(t)),
           warns: [...r.querySelectorAll('[data-ao-pf-code]')].map((e) => [e.dataset.aoPfCode, t(e)]),
           folds: Object.fromEntries([...r.querySelectorAll('details[data-ao-pf-fold]')].map((d) => [d.dataset.aoPfFold, d.open])),
           text: t(r), tags: [...new Set([...r.querySelectorAll('*')].map((e) => e.tagName))].sort(), bold: [...r.querySelectorAll('b')].some((e) => e.textContent === 'bold'),
           injected: window.__aoPfX === undefined ? null : window.__aoPfX, failed: !!r.querySelector('[data-ao-pf="DISPLAY_FAILED"]') }; })()"""
PF_TAGS = {"B", "DETAILS", "DIV", "H2", "H3", "LI", "SPAN", "SUMMARY", "TABLE", "TBODY", "TD", "TH", "THEAD", "TR", "UL"}   # what aoPfBuild creates, nothing else
PF_AT = "2026-11-27T14:02:11Z"
PF_HOSTILE = "<img src=x onerror=window.__aoPfX=1>"
PF_BUILT = ("(() => { const u = document.querySelector('#ao-pf [data-ao-pf-src=\"unified\"]'); "
            "return !!ProductUI.state.unified && !!u && u.dataset.aoPfState !== 'LOADING'; })()")


def _pf(s):
    return s.js(PF_JS) or {}


def _pf_group(snap, key):
    return next((g for g in snap.get("groups") or [] if g[0] == key), None)


def _pf_fixture(kind):
    """An in-memory fixture for aoPfForce (OD-P2-8): payload shapes as the server's (execution positions, account positions, unified state), with values chosen
    so that a recomputed figure would differ from the server's (the total, a weight, a P/L) and with hostile strings in a symbol, a server text and a warning."""
    if kind == "unavailable":
        return {"posData": None, "posError": "Positions unavailable (HTTP 500).", "acctPos": None, "acctPosError": "HTTP 500", "unified": None, "unifiedError": "HTTP 502",
                "unifiedBusy": False, "unifiedReadAt": None, "exec": None, "limits": None}
    stale = kind == "stale"
    acct_rows = [{"symbol": "AAA", "qty": "10", "side": "long", "avg_entry_price": "10.00", "current_price": "11.00", "market_value": "110.00", "unrealized_pl": "10.00",
                  "management": "BOT", "management_label": "Bot-managed", "management_text": "Opened by the bot from a broker-confirmed fill."},
                 {"symbol": "BBB", "qty": "5", "side": "long", "avg_entry_price": "20.00", "current_price": "19.00", "market_value": "95.00", "unrealized_pl": None,
                  "management": "BOT_ENTRY", "management_label": "Bot entry in progress", "management_text": "The bot has an open entry order in this symbol."},
                 {"symbol": "EXT<b>bold</b>", "qty": "3", "side": "long", "avg_entry_price": "7.00", "current_price": "7.50", "market_value": "22.50", "unrealized_pl": "1.50",
                  "management": "EXTERNAL", "management_label": "External · not managed by the bot", "management_text": PF_HOSTILE},
                 {"symbol": "DUP", "qty": "1", "side": "long", "avg_entry_price": "50.00", "current_price": "51.00", "market_value": "51.00", "unrealized_pl": "1.00",
                  "management": "EXTERNAL", "management_label": "External · not managed by the bot", "management_text": PF_HOSTILE},
                 {"symbol": "NRV", "qty": "2", "side": "long", "avg_entry_price": "30.00", "current_price": "29.00", "market_value": "58.00", "unrealized_pl": "-2.00",
                  "management": "NEEDS_REVIEW", "management_label": "Not managed · needs a look", "management_text": "The bot's own trade in this symbol is closed."},
                 {"symbol": "ODD", "qty": "1", "side": "long", "avg_entry_price": "1.00", "current_price": "1.00", "market_value": "1.00", "unrealized_pl": "0.00",
                  "management": "MYSTERY", "management_label": "?", "management_text": None}]
    pos = {"positions": [{"position_id": "p1", "symbol": "AAA", "state": "OPEN", "quantity": 10, "average_entry_price": "10.00", "last_price": "11.00", "pnl_status": "VERIFIED", "pnl_display": "10.00"},
                         {"position_id": "p2", "symbol": "BBB", "state": "OPEN", "quantity": 5, "average_entry_price": "20.00", "last_price": "19.00", "pnl_status": "UNVERIFIED", "pnl_display": None},
                         {"position_id": "p3", "symbol": "ZZZ", "state": "OPEN", "quantity": 2, "average_entry_price": "5.00", "last_price": "5.10", "pnl_status": "UNKNOWN"},
                         {"position_id": "c1", "symbol": "OLD", "state": "CLOSED", "quantity": 0, "pnl_status": "VERIFIED", "pnl_display": "3.00"},
                         {"position_id": "c2", "symbol": "OLD2", "state": "CLOSED", "quantity": 0, "pnl_status": "UNVERIFIED"}]}
    fresh = {"status": "STALE", "label": "Account data stale"} if stale else {"status": "FRESH", "label": "Account data fresh"}
    acct = {"state": "LOADED", "account_label": "Simulated paper account", "source_label": "Simulated paper broker · not an Alpaca account", "refreshed_at": PF_AT, "freshness": fresh,
            "message": f"6 position(s) in the Simulated paper account.{' Account data stale: these values are from ' + PF_AT + ' and may be out of date.' if stale else ''}", "positions": acct_rows}
    syn = {"source": "FIXTURE_ACCOUNT", "account_type": "SYNTHETIC", "label": "Fixture account · SYNTHETIC (not a real account)", "state": "STALE" if stale else "LOADED",
           "message": "fixture values <i>x</i>", "refreshed_at": PF_AT}
    real_rows = [{"source": "FIXTURE_ACCOUNT", "account_type": "SYNTHETIC", "account_label": "Fixture account", "symbol": "DUP", "quantity": "4", "average_entry_price": "50.000000",
                  "current_price": "51.00", "market_value": "204.00", "unrealized_pl": None, "ownership": "USER_MANAGED", "refreshed_at": PF_AT, "sector": "Tech"},
                 {"source": "FIXTURE_ACCOUNT", "account_type": "SYNTHETIC", "account_label": "Fixture account", "symbol": "RRR", "quantity": "8", "average_entry_price": "12.00",
                  "current_price": "11.50", "market_value": "92.00", "unrealized_pl": "-4.00", "ownership": "USER_MANAGED", "refreshed_at": PF_AT, "sector": None}]
    uni = {"state": "STALE_SOURCE" if stale else "COMPLETE",
           "sources": [{"source": "SIMULATED_PAPER", "account_type": "PAPER", "label": "Simulated paper broker", "state": "STALE" if stale else "LOADED", "refreshed_at": PF_AT}, syn],
           "rows": real_rows,
           "exposure": {"basis": "ALL_SOURCES", "known_sources": ["SIMULATED_PAPER", "FIXTURE_ACCOUNT"], "missing_sources": [], "stale_sources": ["FIXTURE_ACCOUNT"] if stale else [],
                        "total_market_value": "999.99", "measure": "GROSS (sum of absolute position values; PAPER + REAL)",
                        "by_symbol": [{"symbol": "DUP", "gross_quantity": "5", "gross_market_value": "255.00", "fully_valued": True, "weight_pct": "12.34", "duplicate": True,
                                       "accounts": [{"account_type": "PAPER", "ownership": "EXTERNAL", "quantity": "1"}, {"account_type": "SYNTHETIC", "ownership": "USER_MANAGED", "quantity": "4"}]},
                                      {"symbol": "AAA", "gross_quantity": "10", "gross_market_value": "110.00", "fully_valued": False, "weight_pct": "77.77", "duplicate": False,
                                       "accounts": [{"account_type": "PAPER", "ownership": "BOT_MANAGED", "quantity": "10"}]}],
                        "by_ownership": {"BOT_MANAGED": "205.00", "EXTERNAL": "73.50", "NEEDS_REVIEW": "58.00", "USER_MANAGED": "296.00"},
                        "by_account_type": {"PAPER": "337.50", "SYNTHETIC": "296.00"}, "by_sector": [{"sector": "Tech", "market_value": "204.00", "weight_pct": "20.40"}],
                        "unclassified_market_value": "795.99", "largest": {"symbol": "AAA", "weight_pct": "77.77"}, "top5_pct": "100.00", "unvalued": [{"source": "SIMULATED_PAPER", "symbol": "BBB"}]},
           "equity": {"paper": {"equity": "100000.00", "as_of": PF_AT}, "real_external": {"equity": "5000.00", "as_of": PF_AT},
                      "note": "Paper and real money are separate accounts and are never added together."},
           "warnings": [{"code": "DUPLICATE_SYMBOL", "level": "info", "text": f"DUP {PF_HOSTILE} is held in 2 accounts"}, {"code": "CONCENTRATION", "level": "warn", "text": "AAA is 77.77% of the known invested value."}],
           "disclosure": ["Fixture account: STALE - included with values from 2026-11-27T14:02:11Z."] if stale else []}
    card = {"key": "IN_TRADE", "symbol": "AAA", "shares": 10, "entry": "10.00", "current": "11.00", "pnl_status": "VERIFIED", "pnl_display": "10.00", "pnl_pct": "10.0"}
    return {"posData": pos, "posError": "Positions unavailable (HTTP 503)." if stale else None, "acctPos": acct, "acctPosError": None, "unified": uni, "unifiedError": None,
            "unifiedBusy": False, "unifiedReadAt": None, "exec": {"cards": [card]}, "limits": None}


def _pf_force(s, kind):
    """aoPfForce with one fixture (or None: the page's own payloads again); it renders at once on POSITIONS and sends nothing."""
    fx = None if kind is None else _pf_fixture(kind)
    s.js(f"ProductUI.aoPfForce({json.dumps(fx)}) ? 1 : 0")
    s.pump(0.3)
    return _pf(s)


def ao_portfolio_center(c):
    """Task AO P2: the Portfolio overview on POSITIONS (AO-P01 to AO-P05): AO's own section directly before main's POSITIONS host, the four ownership groups
    never merged, every source's state and time, PAPER and the user-managed account's equity in two cells, unknown never shown as zero, the request log of one
    30 s POSITIONS cycle (main's reads only, no other method, no socket frame), three in-memory fixtures (mixed ownership, stale, unavailable; hostile strings
    render as text), the Emergency Stop visible and uncovered at 390 to 1920 px with no sideways scroll, and the live page again. Read only: no write."""
    w0 = _ao_world()
    s = Side(c, 1600, 900)
    errors = None
    try:
        s.open("/#positions")
        s.js(AO_JS)
        s.wait("document.body.dataset.puiSection === 'positions' && document.getElementById('tab-paper').classList.contains('active')", 30, "POSITIONS shown")
        s.wait(PF_BUILT, 40, "the overview built from the page's own unified read")
        s.pump(2.3)
        _pf_checks(c, s)
        errors = s.b.js_errors()
    finally:
        s.close()
    w1 = _ao_world()
    if errors is not None:
        c.r.check("AO-P00 the portfolio side page raised no uncaught script error (its load, the fixtures and the five widths included)", errors == [], errors[:5])
    keys = ("ready", "intents", "broker_posts", "mode", "kill", "pause", "daily_halt")
    c.r.check("AO-P00b the portfolio side page changed nothing a later flow depends on (READY episodes, order intents, broker POSTs, the mode, the kill, pause and "
              "daily-halt flags)", {k: w0[k] for k in keys} == {k: w1[k] for k in keys}, {"before": w0, "after": w1})


def _pf_checks(c, s):
    # ---- AO-P01: the live page; the harness has no user-managed source -------------------------------------------------------------------------------------
    live = _pf(s)
    srcs = {x[0]: x for x in live.get("srcs") or []}
    real, um = srcs.get("real") or [None, None, "", ""], _pf_group(live, "USER_MANAGED")
    c.r.check("AO-P01 POSITIONS shows AO's Portfolio overview directly before main's POSITIONS host, the four ownership groups in their fixed order and never merged, "
              "every source with its state; with no user-managed source in the harness that card reads unknown, not zero, its group has no row, and the unified view "
              "is never COMPLETE without it",
              live.get("next") == "pui-positions" and live.get("parent") == "tab-paper" and [g[0] for g in live.get("groups") or []] == ["BOT_MANAGED", "EXTERNAL", "NEEDS_REVIEW", "USER_MANAGED"]
              and sorted(srcs) == ["bot", "paper", "real", "unified"] and real[1] == "UNAVAILABLE" and "unknown, not zero" in real[3] and um is not None and um[2] == []
              and (srcs.get("unified") or [None, None])[1] in ("PARTIAL", "UNAVAILABLE") and not live.get("failed") and set(live.get("tags") or []) <= PF_TAGS,
              {"next": live.get("next"), "parent": live.get("parent"), "groups": [g[:2] for g in live.get("groups") or []], "srcs": live.get("srcs"), "kv": live.get("kv"), "tags": live.get("tags")})
    for w, h, mobile, name in ((1920, 1080, False, "ao_p2_live_1920"), (390, 844, True, "ao_p2_live_390")):
        _viewport(s, w, h, mobile)
        s.js("window.scrollTo(0, 0); true")
        _shot(c, s, name, "#ao-pf")
    _viewport(s, 1600, 900)

    # ---- AO-P02: one 30 s POSITIONS cycle: main's reads once each, the page's own polls, nothing else ------------------------------------------------------
    m = len(s.b.events)
    end = time.time() + 40
    while "GET /api/unified-portfolio" not in _net(s, m) and time.time() < end:
        s.pump(0.5)                                                                # a POSITIONS cycle lands: the window starts right after it
    s.wait("ProductUI.state.unifiedBusy === false", 30, "the cycle's unified read answered")
    s.pump(0.5)
    mark, b0 = len(s.b.events), s.js("ProductUI.aoPfStore().builds")
    s.pump(30.5)
    end = time.time() + 15
    while "GET /api/unified-portfolio" not in _net(s, mark) and time.time() < end:
        s.pump(0.5)
    s.wait("ProductUI.state.unifiedBusy === false", 30, "the next cycle's unified read answered")
    s.pump(2.3)
    reqs = _net(s, mark)
    gets, others = [r for r in reqs if r.startswith("GET ")], [r for r in reqs if not r.startswith("GET ")]
    counts = {p: gets.count(f"GET {p}") for p in ("/api/execution/positions", "/api/account-refresh/positions", "/api/unified-portfolio")}
    new_paths, frames = sorted(set(_not_polls(gets))), [_frames(s, mark, "subscribe"), _frames(s, mark, "unsubscribe")]
    c.r.check("AO-P02 over one 30 s POSITIONS cycle the page sends main's POSITIONS reads once each (execution positions, account positions, unified portfolio), every "
              "other GET is one of the page's own periodic reads, and there is no request of any other method and no socket frame: the overview adds no read",
              counts == {k: 1 for k in counts} and new_paths == [] and others == [] and frames == [0, 0],
              {"counts": counts, "new_paths": new_paths, "other_methods": others, "frames_sub_unsub": frames, "gets": sorted(set(gets)),
               "builds_before_after": [b0, s.js("ProductUI.aoPfStore().builds")]})

    # ---- AO-P03: the in-memory fixtures (OD-P2-8): mixed ownership, hostile strings, stale, unavailable --------------------------------------------------------
    fm = len(s.b.events)
    _viewport(s, 1280, 720)
    fx = _pf_force(s, "loaded")
    bot, ext, nrv, um, odd = (_pf_group(fx, k) for k in ("BOT_MANAGED", "EXTERNAL", "NEEDS_REVIEW", "USER_MANAGED", "PAPER:MYSTERY"))
    rows = {g[0]: {r[0]: r for r in g[2]} for g in fx.get("groups") or []}
    kv = fx.get("kv") or {}
    ok_groups = [g[0] for g in fx.get("groups") or []] == ["BOT_MANAGED", "EXTERNAL", "NEEDS_REVIEW", "USER_MANAGED", "PAPER:MYSTERY"] and all((bot, ext, nrv, um, odd))
    ok_rows = (sorted(rows.get("BOT_MANAGED", {})) == ["AAA", "BBB", "ZZZ"] and sorted(rows.get("EXTERNAL", {})) == ["DUP", "EXT<b>bold</b>"] and sorted(rows.get("NEEDS_REVIEW", {})) == ["NRV"]
               and sorted(rows.get("USER_MANAGED", {})) == ["DUP", "RRR"] and sorted(rows.get("PAPER:MYSTERY", {})) == ["ODD"])
    aaa, bbb, zzz = (rows.get("BOT_MANAGED", {}).get(k) or [""] * 9 for k in ("AAA", "BBB", "ZZZ"))
    ok_pnl = (aaa[6] == "+10.00 (+10.0%)" and aaa[7].startswith("10.00 (") and bbb[6] == "P/L unverified" and bbb[7].startswith("not reported (") and zzz[1] == "not in the account snapshot"
              and zzz[6] == "unknown" and (rows.get("USER_MANAGED", {}).get("DUP") or [""] * 7)[5].startswith("not reported (") and "0.00 (" not in bbb[7])
    ok_money = (kv.get("equity-paper", "").startswith("100000.00") and kv.get("equity-real", "").startswith("5000.00") and "5000.00" not in kv.get("equity-paper", "")
                and "100000.00" not in kv.get("equity-real", "") and kv.get("invested", "").startswith("999.99 ·") and kv.get("own-NEEDS_REVIEW") == "58.00" and kv.get("top5") == "100.00%")
    ok_exposure = [r[:4] for r in fx.get("sym") or []] == [["DUP", "5", "255.00", "12.34%"], ["AAA", "10", "110.00 (part unvalued)", "77.77%"]] and [w[0] for w in fx.get("warns") or []] == ["DUPLICATE_SYMBOL", "CONCENTRATION"]
    ok_text = (PF_HOSTILE in (ext[4] if ext else "") and not fx.get("bold") and fx.get("injected") is None and set(fx.get("tags") or []) <= PF_TAGS
               and not re.search(r"\bREAL\b", fx.get("text") or "") and "No recovery acknowledgement exists for these positions yet" in (ext[4] if ext else "")
               and "Paper orders placed by hand in this app are not told apart by the server" in (ext[4] if ext else "") and "No P/L totals." in (fx.get("text") or ""))
    c.r.check("AO-P03 a fixture with every ownership: the four groups plus an unrecognised one, never merged (DUP held in two accounts is two rows in two groups); bot "
              "rows show the bot-record P/L by status (+10.00 verified, P/L unverified, unknown) beside the broker-reported value with its source and time, a null is "
              "'not reported', never 0.00; PAPER and the SYNTHETIC account's equity in two cells, the SYNTHETIC account never called REAL; the figures are the server's "
              "strings (999.99, 12.34%, 77.77%); hostile strings render as text (no element made from them); the manual-order and R3 lines in the External group",
              ok_groups and ok_rows and ok_pnl and ok_money and ok_exposure and ok_text,
              {"groups": [g[:2] for g in fx.get("groups") or []], "rows": rows, "kv": kv, "sym": fx.get("sym"), "warns": fx.get("warns"), "tags": fx.get("tags"), "bold": fx.get("bold"),
               "injected": fx.get("injected"), "checks": [ok_groups, ok_rows, ok_pnl, ok_money, ok_exposure, ok_text]})
    _shot(c, s, "ao_p2_fixture_loaded", "#ao-pf")
    s.js("document.querySelector('#ao-pf details[data-ao-pf-fold=\"symbol\"]').open = true; true")   # a fold the user opened, in the side page only
    st = _pf_force(s, "stale")
    ss = {x[0]: x for x in st.get("srcs") or []}
    c.r.check("AO-P03b a stale fixture: the account, the SYNTHETIC account and the bot records are STALE in amber with the server's message and time (the bot records: "
              "the last read failed, an earlier read shown with this page's first-shown time), the unified view says a source is stale, and the fold the user opened "
              "stays open across the rebuild",
              [(ss.get(k) or [None, None])[1] for k in ("paper", "real", "bot", "unified")] == ["STALE", "STALE", "STALE", "STALE_SOURCE"]
              and all("ao-pf-tone-warn" in (ss.get(k) or ["", "", ""])[2] for k in ("paper", "real", "bot", "unified")) and "Last read failed" in (ss.get("bot") or ["", "", "", ""])[3]
              and "STALE" in ((_pf_group(st, "BOT_MANAGED") or [None, None, None, []])[3]) and (st.get("folds") or {}).get("symbol") is True,
              {"srcs": st.get("srcs"), "group_states": {g[0]: g[3] for g in st.get("groups") or []}, "folds": st.get("folds")})
    _shot(c, s, "ao_p2_fixture_stale", "#ao-pf")
    un = _pf_force(s, "unavailable")
    us = {x[0]: x for x in un.get("srcs") or []}
    c.r.check("AO-P03c an unavailable fixture (every read failed): each source card says its read failed and unknown, not zero; the money summary and exposure say the "
              "same; every group states it and shows no row and no zero",
              all("Read failed" in (us.get(k) or ["", "", "", ""])[3] and "unknown, not zero" in (us.get(k) or ["", "", "", ""])[3] for k in ("paper", "real", "bot", "unified"))
              and [x[0] for x in un.get("top") or []] == ["ERROR", "ERROR"] and all(g[2] == [] and "ERROR" in g[3] for g in un.get("groups") or [])
              and "0.00" not in (un.get("text") or ""), {"srcs": un.get("srcs"), "top": un.get("top"), "groups": [[g[0], g[3]] for g in un.get("groups") or []]})
    _shot(c, s, "ao_p2_fixture_unavailable", "#ao-pf")

    # ---- AO-P04: the Emergency Stop and the page width at five widths, with the loaded fixture and every fold open (the tallest and widest overview) --------
    _pf_force(s, "loaded")
    s.js("document.querySelectorAll('#ao-pf details').forEach((d) => { d.open = true; }); true")
    seen = {}
    for w, h, mobile in ((390, 844, True), (800, 900, False), (1100, 800, False), (1280, 720, False), (1920, 1080, False)):
        _viewport(s, w, h, mobile)
        s.js("window.scrollTo(0, 0); true")
        s.pump(0.3)
        top, over_top = s.js(f"__aoBox('{STOP}')"), s.js("__aoOverflow()")
        s.js("window.scrollTo(0, document.documentElement.scrollHeight); true")
        s.pump(0.4)
        endb, over_end = s.js(f"__aoBox('{STOP}')"), s.js("__aoOverflow()")
        s.js("window.scrollTo(0, 0); true")
        seen[f"{w}x{h}"] = [top, endb, over_top, over_end]
    ok = lambda b: bool(b) and b["vis"] and b["hit"] and not b["disabled"] and b["top"] >= 0 and b["bottom"] <= b["vh"] + 1   # noqa: E731
    c.r.check("AO-P04 at 390, 800, 1100, 1280 and 1920 px on POSITIONS, with the overview at its tallest (fixture, every fold open): the status bar's Emergency Stop is "
              "visible, enabled, not covered and in view at the top and scrolled to the end, and the page never scrolls sideways",
              all(ok(v[0]) and ok(v[1]) and v[2] is False and v[3] is False for v in seen.values()), seen)
    _viewport(s, 1600, 900)

    # ---- AO-P05: the fixtures sent nothing; the page's own payloads again ----------------------------------------------------------------------------------
    back = _pf_force(s, None)
    fx_reqs = _net(s, fm)
    c.r.check("AO-P05 the fixtures and the five widths sent no request of any method other than GET and no new read path, and with the fixture taken out the overview "
              "shows the page's own payloads again (four groups, no user-managed row)",
              [r for r in fx_reqs if not r.startswith("GET ")] == [] and sorted(set(_not_polls(fx_reqs))) == [] and [g[0] for g in back.get("groups") or []] == ["BOT_MANAGED", "EXTERNAL", "NEEDS_REVIEW", "USER_MANAGED"]
              and (_pf_group(back, "USER_MANAGED") or [None, None, None])[2] == [], {"requests": sorted(set(fx_reqs)), "groups": [g[:2] for g in back.get("groups") or []]})
