// Task AO P1 (Chart and Trade Layout; CHART_UX_DESIGN_NOTE_2026-11-22 with decisions D-1 to D-16): the chart's timeframes as pure, Node-tested rules. The
// timeframe model and its storage (allow-list, 1D for anything else or a storage error), the windows (real data: New York regular sessions; the simulator: no
// sessions), the 15-minute aggregation (no interpolation), the coverage and state texts, freshness, the legend and the ET labels, the selector's keys, and the
// source and CSS checks: one new read, two storage lines, no markup string, no timer, nothing that toggles main's chart-empty state or touches the Stop.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const PUI = require("../../frontend/product_ui.js");

const FRONT = path.join(__dirname, "..", "..", "frontend");
const JS = fs.readFileSync(path.join(FRONT, "product_ui.js"), "utf8").replace(/\r\n/g, "\n");
const CSS = fs.readFileSync(path.join(FRONT, "product_ui.css"), "utf8").replace(/\r\n/g, "\n");
const P1 = JS.slice(JS.indexOf("  // Task AO P1 (Chart and Trade Layout"), JS.indexOf("  // Task AO P1: end of the chart timeframes"));
const P1_CSS = CSS.slice(CSS.indexOf("/* Task AO P1 (Chart and Trade Layout"));
const T = (iso) => Date.parse(iso) / 1000;
const bar = (t, i = 0, v = 10) => ({ time: t, open: 100 + i, high: 102 + i, low: 98 + i, close: 101 + i, volume: v, final: true });
const run = (startIso, n, step = 60) => Array.from({ length: n }, (_, i) => bar(T(startIso) + i * step, i));
const BANNED = /\brecommend|\bprobabilit|buy now|you should|\bprofitable\b|\bguarantee|\bapproved\b|\bexecuted?\b|\bwin rate\b|\bprice target\b|\bexpected return\b|\bready to buy\b|retry|\bregime\b/i;

test("P1 timeframe model (D-14): the allow-list 1H 1D 1W 6M 1Y; anything else is 1D; 6M and 1Y are kept as chosen with no interval", () => {
  for (const tf of ["1H", "1D", "1W", "6M", "1Y"]) assert.deepEqual([PUI.aoTimeframeModel(tf).tf, PUI.aoTimeframeModel(tf).valid], [tf, true]);
  for (const bad of ["5Y", "", " 1D", "1d", "toString", "constructor", null, undefined, 1, {}, ["1W"]]) assert.deepEqual([PUI.aoTimeframeModel(bad).tf, PUI.aoTimeframeModel(bad).valid], ["1D", false], String(bad));
  assert.deepEqual(["1H", "1D", "1W", "6M", "1Y"].map((t) => [PUI.aoTimeframeModel(t).available, PUI.aoTimeframeModel(t).interval]),
                   [[true, "1-min bars"], [true, "1-min bars"], [true, "15-min bars"], [false, null], [false, null]]);
});

test("P1 storage (D-14): read once inside try / catch (the key pui.chart.timeframe; invalid, missing or a throwing storage gives 1D, and a read never writes); a write stores only an allowed value and a throwing storage is ignored", () => {
  const prev = globalThis.localStorage;
  try {
    const writes = [];
    const mk = (v) => ({ getItem: (k) => { assert.equal(k, "pui.chart.timeframe"); return v; }, setItem: (k, x) => writes.push([k, x]) });
    for (const [v, want] of [["1W", "1W"], ["6M", "6M"], ["1Y", "1Y"], ["5Y", "1D"], [null, "1D"], ["", "1D"], ["1h", "1D"]]) { globalThis.localStorage = mk(v); assert.equal(PUI.aoTfRead(), want, String(v)); }
    assert.deepEqual(writes, []);                                                                 // nothing is written on a read
    globalThis.localStorage = { getItem() { throw new Error("SecurityError"); }, setItem() { throw new Error("QuotaExceeded"); } };
    assert.equal(PUI.aoTfRead(), "1D");
    assert.doesNotThrow(() => PUI.aoTfWrite("1W"));
    Object.defineProperty(globalThis, "localStorage", { configurable: true, get() { throw new Error("denied"); } });
    assert.equal(PUI.aoTfRead(), "1D");
    assert.doesNotThrow(() => PUI.aoTfWrite("1W"));
    delete globalThis.localStorage;
    globalThis.localStorage = mk("1D");
    PUI.aoTfWrite("1W"); PUI.aoTfWrite("junk");
    assert.deepEqual(writes, [["pui.chart.timeframe", "1W"], ["pui.chart.timeframe", "1D"]]);
  } finally { delete globalThis.localStorage; if (prev !== undefined) globalThis.localStorage = prev; }
  // the two storage lines, exactly (D-14: the owner's two-line exemption), and no other storage anywhere in P1
  const lines = P1.split("\n").filter((l) => /localStorage|sessionStorage|indexedDB|document\.cookie/.test(l) && !/^\s*\/\//.test(l)).map((l) => l.trim());
  assert.deepEqual(lines, ['try { return aoTimeframeModel(G.localStorage.getItem("pui.chart.timeframe")).tf; } catch (aoE) { return "1D"; }',
                           'try { G.localStorage.setItem("pui.chart.timeframe", aoTimeframeModel(aoTf).tf); } catch (aoE) { /* this page view keeps the choice */ }']);
  assert.doesNotMatch(P1.replace(/^\s*\/\/.*$/gm, "").replace(lines[0], "").replace(lines[1], ""), /localStorage|sessionStorage|indexedDB|cookie/);
  assert.equal(JS.split("\n").filter((l) => l.includes("pui.chart.timeframe")).length, 2);
});

test("P1 time: New York time for bars (EST and EDT), the regular session 09:30 <= t < 16:00 on weekdays by the clock, and the axis / crosshair labels (D-7)", () => {
  assert.deepEqual((({ tz, wd, date, hm, min }) => ({ tz, wd, date, hm, min }))(PUI.aoEt(T("2025-11-20T14:30:00Z"))), { tz: "ET", wd: "Thu", date: "2025-11-20", hm: "09:30", min: 570 });
  assert.equal(PUI.aoEt(T("2026-07-01T13:30:00Z")).hm, "09:30");                                 // EDT
  assert.equal(PUI.aoRth(PUI.aoEt(T("2025-11-20T14:29:00Z"))), false);
  assert.equal(PUI.aoRth(PUI.aoEt(T("2025-11-20T14:30:00Z"))), true);
  assert.equal(PUI.aoRth(PUI.aoEt(T("2025-11-20T20:59:00Z"))), true);
  assert.equal(PUI.aoRth(PUI.aoEt(T("2025-11-20T21:00:00Z"))), false);
  assert.equal(PUI.aoRth(PUI.aoEt(T("2025-11-22T15:00:00Z"))), false);                           // Saturday
  assert.equal(PUI.aoEt(null), null);
  const t = T("2025-11-20T14:31:00Z");
  assert.deepEqual([0, 1, 2, 3, 4, "crosshair"].map((k) => PUI.aoTimeFormat(t, k)), ["2025", "Nov", "20 Nov", "09:31", "09:31", "Thu 20 Nov 09:31 ET"]);
});

test("P1 windows on real data (D-3, D-4): 1D is the newest New York date with regular-session bars, without the previous session or extended hours (pre-market Monday still shows Friday); 1H is the 60 one-minute slots ending at the current minute; 1W the newest five sessions", () => {
  const thu = run("2025-11-20T14:30:00Z", 390), fri = run("2025-11-21T14:30:00Z", 390);
  const ext = [...run("2025-11-21T12:00:00Z", 30), ...run("2025-11-21T21:00:00Z", 30), ...run("2025-11-24T13:00:00Z", 20)];   // Fri pre / after hours, Mon pre-market
  const all = PUI.aoMergeMinutes([...thu, ...fri, ...ext], []);
  const d = PUI.aoSelectWindow(all, "1D", "real", Date.parse("2025-11-24T13:30:00Z"));
  assert.deepEqual([d.minutes.length, d.days, d.bars[0].time, d.bars[d.bars.length - 1].time], [390, ["2025-11-21"], T("2025-11-21T14:30:00Z"), T("2025-11-21T20:59:00Z")]);
  // the control: a rule taking the newest bar's own date would pick Monday, which has no regular-session bar
  assert.equal(PUI.aoEt(all[all.length - 1].time).date, "2025-11-24");
  const h = PUI.aoSelectWindow(all, "1H", "real", Date.parse("2025-11-21T15:30:20Z"));
  assert.deepEqual([h.minutes.length, h.minutes[0].time, h.minutes[59].time, h.ext], [60, T("2025-11-21T14:31:00Z"), T("2025-11-21T15:30:00Z"), false]);
  const gaps = PUI.aoSelectWindow(all.filter((b, i) => i % 3), "1H", "real", Date.parse("2025-11-21T15:30:20Z"));
  assert.ok(gaps.minutes.length < 60 && gaps.minutes.length > 30);
  assert.equal(PUI.aoSelectWindow(all, "1H", "real", Date.parse("2025-11-22T16:00:00Z")).minutes.length, 0);   // Saturday: the last hour has no bar
  assert.equal(PUI.aoSelectWindow(all, "1H", "real", Date.parse("2025-11-21T12:20:00Z")).ext, true);
  const days6 = ["17", "18", "19", "20", "21", "24"].flatMap((dd) => run(`2025-11-${dd}T14:30:00Z`, 390));
  const w = PUI.aoSelectWindow(PUI.aoMergeMinutes(days6, []), "1W", "real", Date.parse("2025-11-24T21:30:00Z"));
  assert.deepEqual([w.days, w.bars.length, w.partial], [["2025-11-18", "2025-11-19", "2025-11-20", "2025-11-21", "2025-11-24"], 130, false]);
  const w4 = PUI.aoSelectWindow(PUI.aoMergeMinutes([...thu, ...fri], []), "1W", "real", Date.parse("2025-11-21T21:30:00Z"));
  assert.deepEqual([w4.days.length, w4.partial, w4.bars.length], [2, true, 52]);
});

test("P1 windows on the simulator (D-3): no exchange sessions: 1D its newest 390 minutes, 1W all its minutes (always a PARTIAL WEEK), 1H the clock window; 6M and 1Y nothing for any input", () => {
  const sim = PUI.aoMergeMinutes(run("2025-11-22T03:00:00Z", 500), []);                          // a Saturday night: no session at all
  assert.equal(PUI.aoSelectWindow(sim, "1D", "simulated", Date.parse("2025-11-22T11:20:00Z")).bars.length, 390);
  const w = PUI.aoSelectWindow(sim, "1W", "simulated", Date.parse("2025-11-22T11:20:00Z"));
  assert.deepEqual([w.minutes.length, w.partial, w.bars.every((b) => b.time % 900 === 0)], [500, true, true]);
  assert.equal(PUI.aoSelectWindow(sim, "1H", "simulated", Date.parse("2025-11-22T11:19:30Z")).bars.length, 60);
  for (let k = 0; k < 50; k += 1) {
    const rnd = Array.from({ length: 1 + Math.floor(Math.random() * 300) }, (_, i) => bar(T("2025-11-20T14:30:00Z") + Math.floor(Math.random() * 9000) * 60, i));
    for (const tf of ["6M", "1Y", "5Y"]) for (const mode of ["real", "simulated", ""]) assert.deepEqual(PUI.aoSelectWindow(PUI.aoMergeMinutes(rnd, rnd), tf, mode, Date.now()).bars, []);
  }
});

test("P1 aggregation (1W): 15-minute buckets on 15-minute boundaries, O the first open, H the highest, L the lowest, C the last close, V the sum; a gap stays a gap; only the last bucket is in progress, and only while the clock is inside its window (F2: no clock, no label); new objects only", () => {
  const m = [bar(T("2025-11-21T14:30:00Z"), 0, 5), bar(T("2025-11-21T14:31:00Z"), 4, 7), bar(T("2025-11-21T14:44:00Z"), -3, 1), bar(T("2025-11-21T15:15:00Z"), 1, 2), bar(T("2025-11-21T15:16:00Z"), 2, 3)];
  const b = PUI.aoAggregate15m(m, Date.parse("2025-11-21T15:20:30Z"));                            // the clock inside the 15:15 bucket (10:15-10:29 ET)
  assert.deepEqual(b.map((x) => [x.time, x.open, x.high, x.low, x.close, x.volume, x.minutes, x.progress]),
                   [[T("2025-11-21T14:30:00Z"), 100, 106, 95, 98, 13, 3, false], [T("2025-11-21T15:15:00Z"), 101, 104, 99, 103, 5, 2, true]]);   // 14:45 and 15:00 have no minute: no bucket
  const prog = (now) => PUI.aoAggregate15m(m, now).map((x) => x.progress);
  assert.deepEqual(prog(Date.parse("2025-11-21T15:15:00Z")), [false, true]);                     // the window's first second
  assert.deepEqual(prog(Date.parse("2025-11-21T15:29:59Z")), [false, true]);                     // its last second
  assert.deepEqual(prog(Date.parse("2025-11-21T15:30:00Z")), [false, false]);                    // a closed bucket: the clock has left its window
  assert.deepEqual(prog(Date.parse("2025-11-22T16:00:00Z")), [false, false]);                    // the next day
  for (const none of [undefined, null, NaN, "x"]) assert.deepEqual(prog(none), [false, false], String(none));   // no clock: fail closed
  // QA-4: a sparse symbol's last regular-session bar at 15:58 ET, read on Saturday: never in progress
  const sat = PUI.aoAggregate15m([bar(T("2025-11-21T20:45:00Z")), bar(T("2025-11-21T20:58:00Z"), 1)], Date.parse("2025-11-22T15:00:00Z"));
  assert.deepEqual(sat.map((x) => [x.minutes, x.progress]), [[2, false]]);
  assert.equal(PUI.aoAggregate15m([bar(T("2025-11-21T20:45:00Z")), bar(T("2025-11-21T20:58:00Z"), 1)], Date.parse("2025-11-21T20:59:10Z"))[0].progress, true);   // the positive control: 15:59 ET that day
  for (let k = 0; k < 30; k += 1) {
    const rnd = PUI.aoMergeMinutes(Array.from({ length: 200 }, (_, i) => bar(T("2025-11-20T14:30:00Z") + Math.floor(Math.random() * 3000) * 60, i, i)), []);
    const out = PUI.aoAggregate15m(rnd);
    assert.ok(out.every((x) => x.time % 900 === 0 && !rnd.includes(x)));
    assert.equal(out.reduce((s, x) => s + x.volume, 0), rnd.reduce((s, x) => s + x.volume, 0));
    assert.equal(out.reduce((s, x) => s + x.minutes, 0), rnd.length);
  }
});

test("P1 coverage texts: what the window holds, never more (1H N of 60, 1D the session date, 1W the range and the trading days, the simulator said as such)", () => {
  const fri = run("2025-11-21T14:30:00Z", 390), thu = run("2025-11-20T16:42:00Z", 258);
  const now = Date.parse("2025-11-22T15:00:00Z");
  const real = (tf, bars, n = now) => PUI.aoCoverageText(PUI.aoSelectWindow(PUI.aoMergeMinutes(bars, []), tf, "real", n), n);
  assert.equal(real("1D", fri), "Last session · Fri 21 Nov · regular session 09:30–16:00 ET");
  assert.equal(real("1D", fri, Date.parse("2025-11-21T18:00:00Z")), "Today · Fri 21 Nov · regular session 09:30–16:00 ET");
  // F5 (QA-3, FR L-6): the true cause (the page's own 2000-bar read, extended hours included) and the true count ("have bars"); a first session cut mid-day
  // says where it starts
  assert.equal(real("1W", [...thu, ...fri]), "1W · showing 20 Nov 11:42 → 21 Nov 16:00 ET · 2 of 5 trading days have bars · first day from 11:42 (the chart reads the latest 2000 one-minute bars, extended hours included; the feed keeps about 5 calendar days)");
  const thuFull = run("2025-11-20T14:30:00Z", 390);
  assert.equal(real("1W", [...thuFull, ...fri]), "1W · showing 20 Nov 09:30 → 21 Nov 16:00 ET · 2 of 5 trading days have bars (the chart reads the latest 2000 one-minute bars, extended hours included; the feed keeps about 5 calendar days)");
  const cut = [...run("2025-11-20T23:00:00Z", 60), ...run("2025-11-21T18:07:00Z", 113)];   // Thu after hours only (no session), Fri from 13:07 ET
  assert.equal(real("1W", cut), "1W · showing 21 Nov 13:07 → 21 Nov 15:00 ET · 1 of 5 trading days have bars · first day from 13:07 (the chart reads the latest 2000 one-minute bars, extended hours included; the feed keeps about 5 calendar days)");
  // the 2000 in the text is the read's own limit (the getJson line, read from the source)
  const limit = /getJson\(`\/api\/terminal\/candles\/\$\{encodeURIComponent\(aoSym\)\}\?limit=(\d+)`\)/.exec(P1);
  const said = /the chart reads the latest (\d+) one-minute bars/.exec(P1);
  assert.ok(limit && said && limit[1] === said[1] && limit[1] === "2000", JSON.stringify([limit && limit[1], said && said[1]]));
  assert.equal(real("1H", fri.filter((b, i) => i % 2), Date.parse("2025-11-21T15:30:20Z")), "Last hour · 30 of 60 minutes have bars");
  const sim = PUI.aoMergeMinutes(run("2025-11-22T11:12:00Z", 259), []);
  assert.equal(PUI.aoCoverageText(PUI.aoSelectWindow(sim, "1W", "simulated", now), now), "1W · SIMULATED · 22 Nov 06:12 → 22 Nov 10:31 ET · 4 h 19 min of simulated minutes (no trading sessions)");
  assert.equal(PUI.aoCoverageText(PUI.aoSelectWindow(sim, "1D", "simulated", now), now), "SIMULATED · latest 259 minutes (no exchange sessions)");
  for (const tf of ["6M", "1Y"]) assert.equal(PUI.aoCoverageText(PUI.aoSelectWindow(sim, tf, "simulated", now), now), "");
  assert.doesNotMatch(P1, /390-bar session|1 of 5 days/);                                         // D-3: the note's wrong simulator claim appears nowhere
});

test("P1 states: UNAVAILABLE (6M, 1Y) first, then main's own empty state (LEGACY), ERROR, LOADING, EMPTY, OK; the texts word for word; Load again, never Retry; an error never names another timeframe", () => {
  const S = (o) => PUI.aoChartStateModel({ tf: "1D", sym: "NVDA", real: true, legacyKind: "OK", cached: true, error: null, count: 10, now: 1e6, ...o });
  assert.deepEqual(S({ tf: "6M", legacyKind: "NO_DATA", cached: false, error: "x" }), { kind: "UNAVAILABLE", title: "6M history is not available in this build.",
    text: "The app has only ~5 days of 1-minute bars and no daily-bar source yet, so no 6-month chart is shown, and none is substituted.", act: "show1d", actText: "Show 1D" });
  assert.equal(S({ tf: "1Y" }).text, "The app has only ~5 days of 1-minute bars and no daily-bar source yet, so no 1-year chart is shown, and none is substituted.");
  for (const k of ["CLOSED", "NO_DATA", "DISCONNECTED"]) assert.equal(S({ legacyKind: k, cached: false, error: "HTTP 503" }).kind, "LEGACY", k);
  const err = S({ cached: false, error: "HTTP 503" });
  assert.deepEqual(err, { kind: "ERROR", title: "Chart history did not load.", text: "Couldn't load chart history (HTTP 503). Nothing shown is from another timeframe.", act: "reload", actText: "Load again" });
  assert.doesNotMatch(err.title + err.text, /\b(1H|1D|1W|6M|1Y)\b/);
  assert.deepEqual(S({ tf: "1W", cached: false }), { kind: "LOADING", title: "Loading 1W · NVDA…", text: "", act: null, actText: "" });
  assert.equal(S({ cached: false, loadingSince: 1e6 - 9000 }).text, "Chart history is taking longer than 8 s to load.");
  // F3: the 15 s deadline by the clock (AO_HISTORY_WAIT_MS), evaluated by the render; Load again below the cap of superseded reads, else no button and why
  const late = { kind: "ERROR", title: "Chart history did not arrive within 15 s.", text: "Nothing shown is from another timeframe.", act: "reload", actText: "Load again" };
  const atCap = { kind: "ERROR", title: "Chart history did not arrive within 15 s.",
                  text: "Nothing shown is from another timeframe. Load again is not offered while an earlier chart history read on this page has not answered.", act: null, actText: "" };
  assert.deepEqual(S({ cached: false, loadingSince: 1e6 - 14999, capped: false }), { kind: "LOADING", title: "Loading 1D · NVDA…", text: "Chart history is taking longer than 8 s to load.", act: null, actText: "" });
  assert.deepEqual(S({ cached: false, loadingSince: 1e6 - 15000, capped: false }), late);
  assert.deepEqual(S({ tf: "1W", cached: false, loadingSince: 1e6 - 60000, capped: false }), late);   // the text never names a timeframe
  assert.deepEqual(S({ cached: false, loadingSince: 1e6 - 15000, capped: true }), atCap);
  assert.deepEqual(S({ cached: false, loadingSince: 1e6 - 15000 }), atCap);                       // the cap not known: no button (fail closed)
  assert.equal(S({ cached: true, loadingSince: 1e6 - 15000, capped: false }).kind, "OK");         // history cached: no deadline
  assert.equal(S({ cached: false, error: "HTTP 503", loadingSince: 1e6 - 15000, capped: false }).title, "Chart history did not load.");   // a failure is said as such
  assert.equal(S({ tf: "6M", cached: false, loadingSince: 1e6 - 15000, capped: false }).kind, "UNAVAILABLE");
  assert.equal(S({ legacyKind: "NO_DATA", cached: false, loadingSince: 1e6 - 15000, capped: false }).kind, "LEGACY");
  for (const s of [late, atCap]) { assert.doesNotMatch(`${s.title} ${s.text} ${s.actText}`, BANNED); assert.doesNotMatch(s.title + s.text, /\b(1H|1D|1W|6M|1Y)\b/); }
  assert.equal((P1.match(/const AO_HISTORY_WAIT_MS = 15000;/g) || []).length, 1);
  assert.equal(S({ legacyKind: "LOADING" }).kind, "LOADING");
  assert.deepEqual(S({ tf: "1H", count: 0, sessionOpen: false }), { kind: "EMPTY", title: "No bars in the last hour.", text: "Market closed: try 1D (last session).", act: "show1d", actText: "Show 1D" });
  assert.equal(S({ tf: "1H", count: 0, sessionOpen: true }).text, "No 1-minute bars for NVDA in the last 60 minutes.");
  assert.deepEqual(S({ tf: "1W", count: 0 }), { kind: "EMPTY", title: "No regular-session bars for NVDA in the minute history.", text: "", act: "show1d", actText: "Show 1D" });
  assert.deepEqual([S({ count: 0 }).act, S({ count: 0, real: false }).title], [null, "No bars for NVDA in the minute history."]);
  assert.equal(S({}).kind, "OK");
  for (const tf of ["1H", "1D", "1W", "6M", "1Y"]) for (const o of [{ cached: false, error: "e" }, { cached: false }, { count: 0 }, {}]) {
    const s = S({ tf, ...o });
    assert.doesNotMatch(`${s.title} ${s.text} ${s.actText}`, BANNED);
  }
  assert.doesNotMatch(P1, /retry/i);
});

test("P1 freshness (D-12): STALE when the stream is not connected, or the newest bar ended more than 5 minutes ago in today's open session by the clock (the simulator: any time); a holiday or a closed market is never STALE", () => {
  const F = (o) => PUI.aoStaleModel({ conn: "connected", real: true, ...o });
  const at = (iso) => Date.parse(iso);
  assert.deepEqual(F({ conn: "reconnecting", last: T("2025-11-21T15:30:00Z"), now: at("2025-11-21T15:31:00Z") }), { stale: true, text: "STALE · stream disconnected · last bar 10:30 ET" });
  assert.deepEqual(F({ last: T("2025-11-21T15:30:00Z"), now: at("2025-11-21T15:37:30Z") }), { stale: true, text: "STALE · last bar 10:30 ET · 6 min ago" });
  assert.deepEqual(F({ last: T("2025-11-21T15:30:00Z"), now: at("2025-11-21T15:33:30Z") }), { stale: false, text: "last bar 10:30 ET · 2 min ago" });
  assert.deepEqual(F({ last: T("2025-11-21T20:59:00Z"), now: at("2025-11-22T15:00:00Z") }), { stale: false, text: "last bar 15:59 ET Fri · market closed (clock-based)" });
  assert.deepEqual(F({ last: T("2025-11-26T20:59:00Z"), now: at("2025-11-27T16:00:00Z") }), { stale: false, text: "last bar 15:59 ET Wed · no bar from today's session yet (clock-based)" });   // Thanksgiving
  assert.equal(PUI.aoStaleModel({ conn: "connected", real: false, last: T("2025-11-22T03:00:00Z"), now: at("2025-11-22T03:10:00Z") }).stale, true);
  assert.deepEqual(F({ last: null, now: at("2025-11-21T15:00:00Z") }), { stale: false, text: "no bar yet" });
});

test("P1 legend: OHLCV and the bar's time in New York; a 15-minute bucket names its window, how many of its minutes have bars and whether it is in progress; the clock decides both live labels (F2: \"current minute\" only in the clock's current minute, \"in progress\" only while the clock is inside the bucket; no clock, no label)", () => {
  const live = { time: T("2025-11-21T15:31:00Z"), open: 1, high: 2.5, low: 0.5, close: 2, volume: 12345.4, final: false };
  const plain = "O 1.00 H 2.50 L 0.50 C 2.00 V 12,345 · Fri 21 Nov 10:31 ET";
  assert.equal(PUI.aoLegendText(live, true, Date.parse("2025-11-21T15:31:40Z")), `${plain} · current minute`);   // positive: the clock's own minute
  assert.equal(PUI.aoLegendText(live, true, Date.parse("2025-11-21T15:31:00Z")), `${plain} · current minute`);
  assert.equal(PUI.aoLegendText(live, true, Date.parse("2025-11-21T15:35:10Z")), plain);          // FR L-1: a bar 4 min old on an open market, not final: its time only
  assert.equal(PUI.aoLegendText(live, true, Date.parse("2025-11-21T15:32:00Z")), plain);          // the next minute has begun
  assert.equal(PUI.aoLegendText(live, true, Date.parse("2025-11-22T15:31:30Z")), plain);          // Saturday: never live
  for (const none of [undefined, null, NaN]) assert.equal(PUI.aoLegendText(live, true, none), plain, String(none));   // no clock: fail closed
  assert.equal(PUI.aoLegendText({ ...live, final: true }, true, Date.parse("2025-11-21T15:31:40Z")), plain);           // a final bar is not live
  assert.equal(PUI.aoLegendText({ time: T("2025-11-21T15:31:00Z"), open: 1, high: 2, low: 1, close: 2, volume: 3, final: false }, false, Date.parse("2025-11-21T15:31:40Z")), "O 1.00 H 2.00 L 1.00 C 2.00 V 3 · Fri 21 Nov 10:31 ET");   // not the newest
  const mins = [bar(T("2025-11-21T15:30:00Z")), bar(T("2025-11-21T15:33:00Z"), 1)];
  const head = "O 100.00 H 103.00 L 98.00 C 102.00 V 20 · Fri 21 Nov 10:30–10:44 ET · 15-min bucket · 2 of 15 minutes have bars";
  const [k] = PUI.aoAggregate15m(mins, Date.parse("2025-11-21T15:34:10Z"));
  assert.equal(PUI.aoLegendText(k, true, Date.parse("2025-11-21T15:34:10Z")), `${head} · in progress`);   // positive: the clock inside the bucket
  assert.equal(PUI.aoLegendText(k, true, Date.parse("2025-11-21T15:45:00Z")), head);              // the same object, rendered after its window closed
  assert.equal(PUI.aoLegendText(k, true), head);                                                   // no clock
  const [closed] = PUI.aoAggregate15m(mins, Date.parse("2025-11-21T15:50:00Z"));
  assert.equal(PUI.aoLegendText(closed, true, Date.parse("2025-11-21T15:50:00Z")), head);          // a closed bucket
  const [sat] = PUI.aoAggregate15m([bar(T("2025-11-21T20:45:00Z")), bar(T("2025-11-21T20:58:00Z"), 1)], Date.parse("2025-11-22T15:00:00Z"));
  assert.ok(!PUI.aoLegendText(sat, true, Date.parse("2025-11-22T15:00:00Z")).includes("in progress"));   // QA-4: 15:58 ET read on Saturday
  assert.equal(PUI.aoLegendText(null), "");
});

test("P1 keys (D-15): the selector's arrows, Home and End choose a timeframe only on the selector, never with any confirmation open, on a repeat or with Ctrl, Alt or Meta; Escape ends Expand only after the confirmations and the help (exhaustive, against an oracle)", () => {
  const CTX = { editable: false, barConfirm: false, cardConfirm: false, legacyArmed: false, held: false, help: false, modal: false, selector: false, expanded: false };
  const MOVE = { ArrowLeft: "prev", ArrowUp: "prev", ArrowRight: "next", ArrowDown: "next", Home: "first", End: "last" };
  const oracle = (e, c) => {
    if (e.key === "Escape") {
      if (e.altKey || e.ctrlKey || e.metaKey || c.held !== false) return null;
      return c.barConfirm ? "escape:bar" : c.cardConfirm ? "escape:card" : c.help ? "escape:help" : c.expanded ? "escape:expand" : null;
    }
    if (Object.prototype.hasOwnProperty.call(MOVE, e.key)) return c.selector && !c.barConfirm && !c.cardConfirm && !e.repeat && !e.altKey && !e.ctrlKey && !e.metaKey ? `tf:${MOVE[e.key]}` : null;
    return "other";
  };
  let n = 0;
  for (const key of ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End", "Escape", "constructor"]) for (let m = 0; m < 32; m += 1) for (let b = 0; b < 64; b += 1) {
    const e = { key, code: key, altKey: !!(m & 1), ctrlKey: !!(m & 2), metaKey: !!(m & 4), shiftKey: !!(m & 8), repeat: !!(m & 16), isComposing: false };
    const c = { ...CTX, selector: !!(b & 1), barConfirm: !!(b & 2), cardConfirm: !!(b & 4), help: !!(b & 8), expanded: !!(b & 16), editable: !!(b & 32) };
    const r = PUI.aoKeyAction(e, c), want = oracle(e, c);
    const got = r === null ? null : r.kind === "tf" ? `tf:${r.move}` : r.kind === "escape" ? `escape:${r.which}` : `?${JSON.stringify(r)}`;
    if (want !== "other") assert.equal(got, want, JSON.stringify([key, m, b]));
    else assert.equal(got, null, key);
    n += 1;
  }
  assert.ok(n > 16000);
  assert.equal(PUI.aoKeyAction({ key: "ArrowRight" }, { ...CTX, selector: true }).move, "next");
  assert.equal(PUI.aoKeyAction({ key: "ArrowRight" }, { selector: true }), null);                 // an unknown context counts as a confirmation
});

test("P1 selection: choosing a timeframe stores it and redraws through Trader View; the arrows wrap and focus the chosen radio; Expand never turns on while a confirmation is open, and only in the default layout (F4)", () => {
  const prevTv = globalThis.TraderView, prevLs = globalThis.localStorage, prevDoc = globalThis.document;
  const draws = [], writes = [];
  const layout = { collapsed: true };
  try {
    globalThis.document = { body: { classList: { contains: (c) => c === "pui-collapsed" && layout.collapsed } } };   // body.pui-collapsed: the default layout
    globalThis.TraderView = { state: { active: "NVDA", mode: "simulated", connState: "connected" }, aoRepaint() { draws.push(1); return true; } };
    globalThis.localStorage = { getItem: () => null, setItem: (k, v) => writes.push([k, v]) };
    const c = PUI.aoChartStore();
    c.nodes = null; c.tf = "1D";
    assert.equal(PUI.aoTfSelect("1W"), true);
    assert.equal(PUI.aoTfSelect("5Y"), false);
    assert.deepEqual([c.tf, draws.length, writes], ["1W", 1, [["pui.chart.timeframe", "1W"]]]);
    c.tf = "1Y"; assert.equal(PUI.aoTfKey("next"), "1H");
    c.tf = "1H"; assert.equal(PUI.aoTfKey("prev"), "1Y");
    assert.equal(PUI.aoTfKey("first"), "1H");
    assert.equal(PUI.aoTfKey("last"), "1Y");
    PUI.state.confirm = "stop";
    assert.equal(PUI.aoChartExpand(true), false);
    assert.equal(c.expanded, false);
    PUI.state.confirm = null; PUI.state.barConfirm = true;
    assert.equal(PUI.aoChartExpand(true), false);
    PUI.state.barConfirm = false;
    // F4: View details (no body.pui-collapsed) refuses Expand; the key context's expanded is true only in the default layout, so Escape never acts there
    const btn = { tagName: "BUTTON", closest: () => null };
    layout.collapsed = false;
    assert.deepEqual([PUI.aoChartDefaultLayout(), PUI.aoChartExpand(true), c.expanded, PUI.aoKeyContext(btn).expanded], [false, false, false, false]);
    layout.collapsed = true;
    assert.equal(PUI.aoChartExpand(true), true);
    assert.equal(PUI.aoChartExpanded(), true);
    assert.equal(PUI.aoKeyContext(btn).expanded, true);
    assert.deepEqual(PUI.aoKeyAction({ key: "Escape", code: "Escape" }, PUI.aoKeyContext(btn)), { kind: "escape", which: "expand" });
    layout.collapsed = false;                                                                      // to View details with Expand on: it stays on, unused
    assert.deepEqual([PUI.aoChartExpanded(), PUI.aoKeyContext(btn).expanded, PUI.aoKeyAction({ key: "Escape", code: "Escape" }, PUI.aoKeyContext(btn))], [true, false, null]);
    assert.equal(PUI.aoChartExpand(true), false);
    layout.collapsed = true;                                                                       // and back: what the user left
    assert.deepEqual([PUI.aoChartExpanded(), PUI.aoKeyContext(btn).expanded], [true, true]);
    delete globalThis.document;
    assert.deepEqual([PUI.aoChartDefaultLayout(), PUI.aoKeyContext(btn).expanded], [false, false]);   // no page: no default layout
    assert.equal(PUI.aoChartExpand(false), true);
    assert.equal(PUI.aoChartExpanded(), false);
  } finally {
    PUI.state.confirm = null; PUI.state.barConfirm = false;
    if (prevTv === undefined) delete globalThis.TraderView; else globalThis.TraderView = prevTv;
    if (prevLs === undefined) delete globalThis.localStorage; else globalThis.localStorage = prevLs;
    if (prevDoc === undefined) delete globalThis.document; else globalThis.document = prevDoc;
  }
});

test("P1 view and model: nothing is drawn for 6M and 1Y or before this symbol's history arrived; the model's title names the symbol, timeframe, interval and zone; the legend and coverage show only with bars", () => {
  const prevTv = globalThis.TraderView;
  try {
    const now = Math.floor(Date.now() / 60000) * 60;
    globalThis.TraderView = { state: { active: "NVDA", mode: "simulated", connState: "connected", lastCandle: { time: now } } };
    const c = PUI.aoChartStore();
    c.cache = {}; c.error = {}; c.loading = {}; c.sym = null; c.tf = "1D"; c.forced = null;
    const stream = Array.from({ length: 30 }, (_, i) => bar(now - (29 - i) * 60, i));
    assert.deepEqual(PUI.aoChartView(stream, "NVDA"), []);                                        // no history yet: LOADING, nothing drawn
    PUI.state.chartKind = "OK";
    assert.equal(PUI.aoChartModel(c, globalThis.TraderView.state, Date.now()).state.kind, "LOADING");
    c.cache.NVDA = { at: Date.now(), bars: stream.slice(0, 10) };
    assert.equal(PUI.aoChartView(stream, "NVDA").length, 30);
    const m = PUI.aoChartModel(c, globalThis.TraderView.state, Date.now());
    assert.deepEqual([m.state.kind, m.title, m.partial, !!m.legend, m.coverage], ["OK", `NVDA · 1D · 1-min bars · ${PUI.aoEt(now).tz}`, false, true, "SIMULATED · latest 30 minutes (no exchange sessions)"]);
    for (const tf of ["6M", "1Y"]) {
      c.tf = tf;
      assert.deepEqual(PUI.aoChartView(stream, "NVDA"), []);
      const u = PUI.aoChartModel(c, globalThis.TraderView.state, Date.now());
      assert.deepEqual([u.state.kind, u.legend, u.coverage, u.title.endsWith("daily bars not available · ET")], ["UNAVAILABLE", "", "", true]);
    }
    c.tf = "1W";
    PUI.aoChartView(stream, "NVDA");
    assert.equal(PUI.aoChartModel(c, globalThis.TraderView.state, Date.now()).partial, true);
    c.forced = "EMPTY";
    assert.equal(PUI.aoChartModel(c, globalThis.TraderView.state, Date.now()).state.kind, "EMPTY");
    c.forced = "STALE";
    assert.equal(PUI.aoChartModel(c, globalThis.TraderView.state, Date.now()).fresh.stale, true);
    c.forced = null; c.tf = "1D";
  } finally { PUI.state.chartKind = null; if (prevTv === undefined) delete globalThis.TraderView; else globalThis.TraderView = prevTv; }
});

test("P1 source: one new read (GET /api/terminal/candles/{symbol}?limit=2000), no POST, socket, timer or markup string; only Trader View's aoAttach and aoRepaint are called; main's chart-empty state is never toggled; the radio group is built with roles and aria-checked", () => {
  assert.ok(P1.length > 10000, String(P1.length));
  const code = P1.replace(/^\s*\/\/.*$/gm, "");
  assert.equal((code.match(/getJson\(/g) || []).length, 1);
  assert.equal((code.match(/aoChartLoad\(/g) || []).length, 2);                                   // its definition and its one call, aoChartAfter's guard (Load again redraws into it)
  assert.ok(code.includes("getJson(`/api/terminal/candles/${encodeURIComponent(aoSym)}?limit=2000`)"));
  assert.deepEqual(code.match(/\/api\/[^`"']*/g), ["/api/terminal/candles/${encodeURIComponent(aoSym)}?limit=2000"]);
  for (const bad of [/\bfetch\s*\(/, /POST|method\s*:/, /WebSocket|EventSource|sendBeacon|XMLHttpRequest/, /setTimeout|setInterval|requestAnimationFrame|Observer\b/, /innerHTML|outerHTML|insertAdjacentHTML|document\.write/,
                     /pui-chart-empty/, /\.click\(|dispatchEvent|clickLegacy|onAction|runAutoAction/, /\b(RiskControls|PaperBot)\b/, /\bstate\.\w+\s*=(?!=)/, /stopPropagation|preventDefault/, BANNED]) {
    assert.doesNotMatch(code, bad, String(bad));
  }
  assert.deepEqual([...new Set(code.match(/TraderView\.\w+/g))].sort(), ["TraderView.aoAttach", "TraderView.aoRepaint", "TraderView.state"]);   // calls: aoAttach, aoRepaint; the rest a read of its state
  assert.equal((code.match(/addEventListener\(/g) || []).length, 2);                               // the header's and the overlay's clicks, on AO's own nodes
  assert.ok(code.includes('aoGroup.setAttribute("role", "radiogroup"); aoGroup.setAttribute("aria-label", "Chart timeframe");') && code.includes('aoB.setAttribute("role", "radio"); aoB.setAttribute("aria-checked", "false");'));
  assert.equal((code.match(/document\.body\.classList\.toggle\(/g) || []).length, 2);            // ao-expanded and ao-wl-open only
  assert.ok(/aoChartTick\(\);/.test(JS.slice(JS.indexOf("function aoTick()"), JS.indexOf("function aoBarInputs()"))));
  assert.equal((JS.match(/\bsetHtml\(/g) || []).length, 3);                                        // risk_controls_view pin: no new setHtml
});

test("P1 CSS: appended after M2c; every rule's subject is an ao- class or one of the declared layout rules; no layer at or above the status bar (z-index < 30), no !important, nothing on the status bar, its Stop or the safety panels; the only hides are AO's own, the folded or expanded watchlist and the 1m quote label; main's chart-empty rules untouched", () => {
  assert.ok(CSS.indexOf("/* Task AO P1 (Chart and Trade Layout") > CSS.indexOf("/* Task AO M2c (AO-8b)"));
  const rules = [];
  const body = P1_CSS.replace(/\/\*[\s\S]*?\*\//g, "");
  for (const m of body.matchAll(/(@media[^{]+)\{((?:[^{}]*\{[^{}]*\})*[^{}]*)\}|([^{}@]+)\{([^{}]*)\}/g)) {
    if (m[1]) for (const r of m[2].matchAll(/([^{}]+)\{([^{}]*)\}/g)) rules.push([m[1].trim(), r[1].trim(), r[2].trim()]);
    else rules.push(["", m[3].trim(), m[4].trim()]);
  }
  const DECLARED = new Set([
    "body.pui.pui-collapsed #tab-trader .tv", "body.pui.pui-collapsed #tab-trader .tv > *", "body.pui.pui-collapsed #tab-trader .tv > .tv-top", "body.pui.pui-collapsed #tab-trader .tv > .tv-grid",
    "body.pui.pui-collapsed #tab-trader .tv > #pui-bot-activity", "body.pui.pui-collapsed #tab-trader .tv > #pui-decision", "body.pui.pui-collapsed #pui-cards", "body.pui.pui-collapsed #pui-cards > .pui-focus",
    "body.pui.pui-collapsed #pui-cards > .pui-card.risk", "body.pui.pui-collapsed #pui-cards > .pui-card.agent", "body.pui.pui-collapsed #pui-cards > .pui-card.position",
    "body.pui.pui-collapsed:not(.pui-chart-empty) .tv-chart-wrap", "body.pui.pui-collapsed .tv-quote > .tv-ba:has(> #tv-candle)", "body.pui.pui-collapsed .tv-grid > .tv-center",
    "body.pui.pui-collapsed:not(.ao-wl-open) .tv-grid", "body.pui.pui-collapsed:not(.ao-wl-open) .tv-left", "body.pui.pui-collapsed .ao-chart-wl",
    "body.pui.pui-collapsed.ao-expanded #tab-trader .tv", "body.pui.pui-collapsed.ao-expanded .tv-grid", "body.pui.pui-collapsed.ao-expanded .tv-left", "body.pui.pui-collapsed.ao-expanded .ao-chart-wl"]);
  assert.ok(rules.length >= 40, String(rules.length));
  for (const [, sel, decl] of rules) {
    for (const s of sel.split(",").map((x) => x.trim())) {
      const subject = s.split(/\s*[\s>+~]\s*/).pop();
      assert.ok(/^\.ao-[a-z0-9-]+(\.ao-[a-z0-9-]+|:[a-z-]+)*$/.test(subject) || DECLARED.has(s), s);
    }
    assert.doesNotMatch(sel, /pui-status|pui-bar-stop|tv-safety|tv-bot|data-pui=|pui-nav/, sel);
    assert.doesNotMatch(decl, /!important|position\s*:\s*(fixed|sticky)|z-index\s*:\s*([3-9]\d|\d{3,})|transform|translate|visibility|opacity\s*:\s*0?\.[0-4]\d*\s*;/, `${sel} { ${decl} }`);
    if (/pointer-events\s*:\s*none/.test(decl)) assert.equal(sel, ".ao-chart-legend");              // the legend only: the crosshair reaches the chart through it
    if (/display\s*:\s*none/.test(decl)) assert.ok(/\.ao-off|\.ao-chart-wl|\.tv-left|:has\(> #tv-candle\)|^body\.pui:not\(\.pui-collapsed\) \.ao-chart-exp$/.test(sel), sel);
  }
  assert.ok(body.includes("body.pui.pui-collapsed:not(.pui-chart-empty) .tv-chart-wrap { flex: 0 0 auto; height: clamp(420px, 62vh, 820px); }"));
  assert.ok(body.includes("body.pui.pui-collapsed #pui-cards { display: contents; }"));
  assert.ok(/"chart risk" "chart position" "chart \." "agent \."/.test(body));                      // D-1: the Risk card first in the rail, then Position; H1b: the Agent card under the chart (1101 px and wider, unchanged)
  // F1 (owner, m3p1b): one column (1100 px and below) and Expand: Risk, then Agent, then Position below the chart; both grid strings, and no other order left
  assert.equal(body.split('grid-template-areas: "top" "focus" "chart" "risk" "agent" "position" "bot" "dec"').length - 1, 2);
  assert.doesNotMatch(body, /"agent" "risk"/);
  // F4: the Expand button shows only in the default layout (the one AO hide outside it; its subject is AO's own button)
  assert.equal(rules.filter(([, sel]) => sel.includes(".ao-chart-exp")).map(([m, sel, decl]) => `${m}|${sel}|${decl}`).join("\n"), "|body.pui:not(.pui-collapsed) .ao-chart-exp|display: none;");
  assert.deepEqual(body.match(/z-index\s*:\s*\d+/g), ["z-index: 3", "z-index: 3"]);                // the legend and the state overlay, below the bar (30) and inside the frame
  const before = CSS.slice(0, CSS.indexOf("/* Task AO P1 (Chart and Trade Layout"));
  for (const r of ["#pui-chart-empty:empty { display: none; }", "body.pui.pui-chart-empty .tv-grid { height: auto; }", "body.pui.pui-chart-empty .tv-chart-wrap { flex: 0 0 auto; height: 250px; min-height: 250px; }"]) assert.ok(before.includes(r), r);
  assert.doesNotMatch(P1_CSS.replace(/\/\*[\s\S]*?\*\//g, "").split(":not(.pui-chart-empty)").join(""), /pui-chart-empty/);   // P1 never styles main's empty state (only :not() of the body flag)
  assert.doesNotMatch(before, /ao-chart|ao-tf|ao-expanded|ao-wl-open/);                           // appended only
});
