// Task AO P1 (D-16): the proof of the live path. trader_view.js runs here against a stubbed page, a stubbed Lightweight Charts and a stubbed WebSocket;
// the stream's own "candles" and "candle" frames go through its real onmessage. With product_ui.js's real view attached (aoAttach), every bar the chart
// is given under 1W is a 15-minute bucket built by aoAggregate15m, never a 1-minute bar; under 6M and 1Y the chart is given nothing at all; a view that
// throws or answers anything but a list draws nothing. Without a view (the positive control) the chart draws main's 1-minute bars, as on main.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const PUI = require("../../frontend/product_ui.js");

const FRONT = path.join(__dirname, "..", "..", "frontend");
const SRC = fs.readFileSync(path.join(FRONT, "trader_view.js"), "utf8");

function page() {
  const els = new Map(), calls = [], sockets = [];
  const elem = (id) => {
    const e = { id, className: "", innerHTML: "", textContent: "", value: "", title: "", disabled: false, dataset: {}, style: {}, attrs: {},
                classList: { _s: new Set(), add(c) { this._s.add(c); }, remove(c) { this._s.delete(c); }, toggle(c, on) { if (on === undefined ? !this._s.has(c) : on) this._s.add(c); else this._s.delete(c); }, contains: (c) => c === "active" || e.classList._s.has(c) },
                addEventListener() {}, setAttribute(k, v) { e.attrs[k] = String(v); }, getAttribute(k) { return e.attrs[k] || null; }, focus() {}, querySelector: () => null, querySelectorAll: () => [],
                closest: () => null, getContext: () => new Proxy({}, { get: () => () => {} }), width: 900, height: 380 };
    return e;
  };
  const document = { getElementById: (id) => { if (!els.has(id)) els.set(id, elem(id)); return els.get(id); }, querySelector: () => null, querySelectorAll: () => [], addEventListener() {} };
  const series = (name) => {
    let data = [];
    return { setData(d) { calls.push([name, "set", d.map((x) => ({ ...x }))]); data = d.slice(); },
             update(b) { calls.push([name, "update", { ...b }]); if (data.length && data[data.length - 1].time === b.time) data[data.length - 1] = b; else data.push(b); },
             data: () => Array.from(data), applyOptions() {} };                     // this realm's array (the page's arrays have the page's prototypes)
  };
  const chart = { candles: series("candles"), volume: series("volume"), xhair: null, opts: [], fits: 0, scrolls: 0 };
  const LightweightCharts = { createChart: () => ({ addCandlestickSeries: () => chart.candles, addHistogramSeries: () => chart.volume, priceScale: () => ({ applyOptions() {} }),
                                                    timeScale: () => ({ fitContent() { chart.fits += 1; }, scrollToRealTime() { chart.scrolls += 1; } }),
                                                    subscribeCrosshairMove(fn) { chart.xhair = fn; }, applyOptions(o) { chart.opts.push(o); } }) };
  class WebSocket { constructor(url) { this.url = url; this.readyState = 0; this.sent = []; sockets.push(this); } send(m) { this.sent.push(JSON.parse(m)); } close() { this.readyState = 3; if (this.onclose) this.onclose(); } }
  WebSocket.OPEN = 1; WebSocket.CONNECTING = 0;
  const sandbox = { document, LightweightCharts, WebSocket, location: { protocol: "http:", host: "127.0.0.1:1" }, fetch: () => Promise.reject(new Error("offline in this test")),
                    setTimeout: () => 0, clearTimeout: () => {}, console, TraderCore: require("../../frontend/trader_core.js"), TraderRender: require("../../frontend/trader_render.js") };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(SRC, sandbox, { filename: "trader_view.js" });
  return { sandbox, calls, sockets, chart, els };
}
const settle = async () => { for (let i = 0; i < 6; i += 1) await new Promise((r) => setImmediate(r)); };
const NOW = Math.floor(Date.now() / 60000) * 60;
const minute = (t, i) => ({ time: t, open: 100 + i, high: 101 + i, low: 99 + i, close: 100.5 + i, volume: 10 + i, final: true });
const minutes = (n, end) => Array.from({ length: n }, (_, i) => minute(end - (n - 1 - i) * 60, i));

async function boot(viewTf) {
  const p = await (async () => { const x = page(); await settle(); return x; })();
  const tv = p.sandbox.TraderView;
  const ws = p.sockets[0];
  ws.readyState = 1; ws.onopen();
  ws.onmessage({ data: JSON.stringify({ type: "hello", mode: "simulated", source: "simulator" }) });
  const prevTv = globalThis.TraderView;
  globalThis.TraderView = tv;                                                   // product_ui.js reads Trader View's state through its global, as on the page
  const store = PUI.aoChartStore();
  store.tf = viewTf || "1D"; store.cache = {}; store.loading = {}; store.error = {}; store.sym = null; store.win = null;
  return { p, tv, ws, store, restore: () => { if (prevTv === undefined) delete globalThis.TraderView; else globalThis.TraderView = prevTv; } };
}
const send = (ws, m) => ws.onmessage({ data: JSON.stringify(m) });
const drawn = (p, from) => p.calls.slice(from).filter(([name]) => name === "candles");
const barsOf = (call) => (call[1] === "set" ? call[2] : [call[2]]);

test("P1 D-16 positive control: with no view attached, trader_view.js draws main's 1-minute bars from the stream (as on main); the footnote no longer claims 1-minute candles only", async () => {
  const { p, tv, ws, restore } = await boot("1D");
  try {
    assert.equal(tv.state.active, "AAPL");
    const m = minutes(30, NOW - 60);
    const c0 = p.calls.length;
    send(ws, { type: "candles", symbol: "AAPL", candles: m });
    send(ws, { type: "candle", symbol: "AAPL", ...minute(NOW, 99), final: false });
    const times = drawn(p, c0).flatMap(barsOf).map((b) => b.time);
    assert.ok(times.some((t) => t % 900 !== 0), "raw minutes are drawn without a view");
    assert.deepEqual(tv.aoShown().times, [...m.map((x) => x.time), NOW]);
    assert.ok(p.els.get("tv-footnote").textContent.includes("Candles are built from 1-minute bars; volume below."));
    assert.ok(p.chart.scrolls > 0 && p.chart.fits === 0);                     // main's scroll, untouched while no view is attached
  } finally { restore(); }
});

test("P1 D-16: under 1W every bar the chart is given, at load and for each live candle, is a 15-minute bucket aggregated from the minutes; never a minute bar, never a minute object", async () => {
  const { p, tv, ws, store, restore } = await boot("1W");
  try {
    tv.aoAttach({ view: PUI.aoChartView, after: () => {} });
    store.cache.AAPL = { at: Date.now(), bars: minutes(120, NOW - 3600 * 3) };
    const m = minutes(240, NOW - 60);
    const c0 = p.calls.length;
    send(ws, { type: "candles", symbol: "AAPL", candles: m });
    for (let i = 0; i < 20; i += 1) send(ws, { type: "candle", symbol: "AAPL", ...minute(NOW + 60 * Math.floor(i / 4), 200 + i), final: false });   // the same minute updated, then new minutes
    const calls = drawn(p, c0);
    assert.ok(calls.length >= 20, String(calls.length));
    const all = calls.flatMap(barsOf);
    assert.ok(all.length > 0 && all.every((b) => b.time % 900 === 0), "only 15-minute boundaries are drawn");
    const minuteObjs = new Set([...m, ...store.cache.AAPL.bars]);
    assert.ok(all.every((b) => !minuteObjs.has(b)));
    const want = PUI.aoAggregate15m(PUI.aoMergeMinutes(store.cache.AAPL.bars, [...m, ...Array.from({ length: 5 }, (_, k) => minute(NOW + 60 * k, 200 + k * 4 + 3))]));
    assert.deepEqual(tv.aoShown().times, want.map((b) => b.time));
    const lastDrawn = p.chart.candles.data().slice(-1)[0], lastWant = want[want.length - 1];
    assert.deepEqual([lastDrawn.open, lastDrawn.high, lastDrawn.low, lastDrawn.close], [lastWant.open, lastWant.high, lastWant.low, lastWant.close]);
    assert.ok(calls.some(([, kind]) => kind === "update"), "live candles update the last bucket in place");
  } finally { restore(); }
});

test("P1 D-16: under 6M and 1Y the chart is given nothing at load or for any live candle (zero bars, zero volume), whatever the stream sends", async () => {
  for (const tf of ["6M", "1Y"]) {
    const { p, tv, ws, store, restore } = await boot(tf);
    try {
      tv.aoAttach({ view: PUI.aoChartView, after: () => {} });
      store.cache.AAPL = { at: Date.now(), bars: minutes(500, NOW - 3600) };
      const c0 = p.calls.length;
      send(ws, { type: "candles", symbol: "AAPL", candles: minutes(240, NOW - 60) });
      for (let i = 0; i < 10; i += 1) send(ws, { type: "candle", symbol: "AAPL", ...minute(NOW + 60 * i, i), final: false });
      const all = p.calls.slice(c0).flatMap(barsOf);
      assert.deepEqual(all, [], tf);
      assert.deepEqual([tv.aoShown().bars, tv.aoShown().volume], [0, 0], tf);
      assert.ok(tv.state.candles > 200, "the stream's minutes are still held (FEED and the legacy states read them)");
    } finally { restore(); }
  }
});

test("P1 D-16: 1D on the simulator draws its newest 390 minutes and the live minute as a minute (the same interval), updated in place; a view that throws or answers anything but a list draws nothing", async () => {
  const { p, tv, ws, store, restore } = await boot("1D");
  try {
    tv.aoAttach({ view: PUI.aoChartView, after: () => {} });
    store.cache.AAPL = { at: Date.now(), bars: minutes(600, NOW - 60) };
    send(ws, { type: "candles", symbol: "AAPL", candles: minutes(240, NOW - 60) });
    assert.equal(tv.aoShown().bars, 390);
    send(ws, { type: "candle", symbol: "AAPL", ...minute(NOW, 7), final: false });   // a new minute: the 390-minute window slides, so it is redrawn
    const c0 = p.calls.length;
    send(ws, { type: "candle", symbol: "AAPL", ...minute(NOW, 8), final: false });   // the same minute again: updated in place
    const upd = drawn(p, c0);
    assert.ok(upd.length >= 1 && upd.every(([, kind]) => kind === "update"), "a live minute is an in-place update, as on main");   // QA-7: at least one draw
    assert.deepEqual(upd.map(([, , b]) => [b.time, b.close]), [[NOW, minute(NOW, 8).close]]);   // the new close value, in that minute
    assert.equal(tv.aoShown().times.slice(-1)[0], NOW);
    for (const bad of [() => { throw new Error("boom"); }, () => "not a list", () => null]) {
      tv.aoAttach({ view: bad });
      assert.deepEqual([tv.aoShown().bars, tv.aoShown().volume], [0, 0]);
      send(ws, { type: "candle", symbol: "AAPL", ...minute(NOW + 60, 9), final: false });
      assert.equal(tv.aoShown().bars, 0);
    }
  } finally { restore(); }
});

test("P1 D-7, D-16: aoAttach hands product_ui.js the hovered time only (never a chart object), applies the ET axis and crosshair formatters, and calls after() with the drawn bars after each paint", async () => {
  const { p, tv, ws, store, restore } = await boot("1D");
  try {
    const seen = [], hovered = [];
    const r = tv.aoAttach({ view: PUI.aoChartView, after: (bars, sym) => seen.push([bars.length, sym]), crosshair: (t) => hovered.push(t), timeFormat: PUI.aoTimeFormat });
    assert.deepEqual([r.chart, r.crosshair], [true, true]);                    // (r is from the page's realm: its fields are compared)
    p.chart.xhair({ time: 1763649000, point: { x: 1, y: 1 }, seriesData: new Map() });
    p.chart.xhair(undefined);
    assert.deepEqual(hovered, [1763649000, null]);
    const o = p.chart.opts[0];
    assert.equal(o.localization.timeFormatter(1763649000), "Thu 20 Nov 09:30 ET");
    assert.equal(o.timeScale.tickMarkFormatter(1763649000, 3), "09:30");
    store.cache.AAPL = { at: Date.now(), bars: minutes(10, NOW - 60) };
    seen.length = 0;
    send(ws, { type: "candles", symbol: "AAPL", candles: minutes(5, NOW - 60) });
    assert.deepEqual(seen, [[10, "AAPL"]]);
    assert.ok(p.chart.fits > 0, "a view's redraw fits the window");
  } finally { restore(); }
});

// F3 (m3p1b, QA-8 and FR L-3): the history read under a stubbed clock and a controllable fetch. Every GET is recorded and answered (or not) by the test;
// the clock is product_ui.js's Date.now, moved by hand. The live path is the real one: trader_view.js's paints call product_ui.js's aoChartAfter
function readsUnderTest() {
  const gets = [], realNow = Date.now, realFetch = globalThis.fetch, realLs = Object.getOwnPropertyDescriptor(globalThis, "localStorage");
  let now = realNow();
  Object.defineProperty(globalThis, "localStorage", { configurable: true, writable: true, value: { getItem: () => null, setItem: () => {} } });   // the timeframe write (D-14), inert here
  globalThis.fetch = (url, opts) => new Promise((resolve, reject) => {
    gets.push({ url: String(url), method: (opts && opts.method) || "GET",
                answer: (candles) => resolve({ ok: true, status: 200, json: () => Promise.resolve({ candles }) }), fail: (m) => reject(new Error(m)) });
  });
  Date.now = () => now;
  return { gets, at: () => now, wait: (ms) => { now += ms; }, restore: () => {
    Date.now = realNow;
    if (realFetch === undefined) delete globalThis.fetch; else globalThis.fetch = realFetch;
    delete globalThis.localStorage;
    if (realLs) Object.defineProperty(globalThis, "localStorage", realLs);
  } };
}
const loadAgainPress = () => PUI.aoOnChartClick({ target: { closest: () => ({ dataset: { aoAct: "reload" } }) } });   // the overlay button's own handler
const stateOf = (store, tv) => PUI.aoChartModel(store, tv.state, Date.now()).state;

async function bootReads(tf) {
  const b = await boot(tf);
  const r = readsUnderTest();
  b.store.gen = {}; b.store.superseded = 0;
  PUI.state.chartKind = "OK";
  return { ...b, r, restore: () => { r.restore(); PUI.state.chartKind = null; b.restore(); } };
}

test("P1 F3: a history read with no answer is LOADING, then at 15 s by the clock ERROR with Load again (no timer, no automatic read); Load again sends exactly one GET per press, only past the deadline, re-checked in the handler", async () => {
  const { p, tv, ws, store, r, restore } = await bootReads("1D");
  try {
    tv.aoAttach({ view: PUI.aoChartView, after: PUI.aoChartAfter });
    send(ws, { type: "candles", symbol: "AAPL", candles: minutes(30, NOW - 60) });
    for (let i = 0; i < 5; i += 1) send(ws, { type: "candle", symbol: "AAPL", ...minute(NOW, i), final: false });
    assert.deepEqual(r.gets.map((g) => [g.method, g.url]), [["GET", "/api/terminal/candles/AAPL?limit=2000"]]);   // one read; every later paint is guarded
    r.wait(8001);
    assert.deepEqual([stateOf(store, tv).kind, stateOf(store, tv).text], ["LOADING", "Chart history is taking longer than 8 s to load."]);
    assert.equal(loadAgainPress(), undefined);
    assert.equal(r.gets.length, 1);                                                               // inside the deadline: the press sends nothing
    r.wait(6998);                                                                                 // 14.999 s
    assert.equal(stateOf(store, tv).kind, "LOADING");
    assert.equal(PUI.aoChartLoadAgain("AAPL", Date.now()), false);
    r.wait(1);                                                                                    // 15 s
    assert.deepEqual(stateOf(store, tv), { kind: "ERROR", title: "Chart history did not arrive within 15 s.", text: "Nothing shown is from another timeframe.", act: "reload", actText: "Load again" });
    for (let i = 0; i < 5; i += 1) send(ws, { type: "candle", symbol: "AAPL", ...minute(NOW + 60, i), final: false });
    PUI.aoTfSelect("1W"); PUI.aoTfSelect("1D");
    assert.equal(r.gets.length, 1);                                                               // no automatic new read: paints and timeframe switches keep the flag
    assert.equal(tv.aoShown().bars, 0);                                                           // nothing drawn while no history arrived
    loadAgainPress();
    assert.deepEqual(r.gets.map((g) => g.url), ["/api/terminal/candles/AAPL?limit=2000", "/api/terminal/candles/AAPL?limit=2000"]);   // exactly one new GET
    assert.deepEqual([store.gen.AAPL, store.superseded, store.loading.AAPL], [1, 1, Date.now()]);
    loadAgainPress(); loadAgainPress();
    assert.equal(r.gets.length, 2);                                                               // the new read is inside its own deadline
    assert.equal(stateOf(store, tv).kind, "LOADING");
    r.gets[1].answer(minutes(200, NOW - 60));
    await settle();
    assert.deepEqual([stateOf(store, tv).kind, !!store.cache.AAPL, store.loading.AAPL, tv.aoShown().bars > 0], ["OK", true, 0, true]);
    loadAgainPress();
    assert.equal(r.gets.length, 2);                                                               // history cached: the press sends nothing
  } finally { restore(); }
});

test("P1 F3: a superseded read's late answer, success or failure, is ignored entirely (no cache, no error, no flag, no repaint); an answer before any Load again is accepted", async () => {
  for (const how of ["answer", "fail"]) {
    const { p, tv, ws, store, r, restore } = await bootReads("1D");
    try {
      tv.aoAttach({ view: PUI.aoChartView, after: PUI.aoChartAfter });
      send(ws, { type: "candles", symbol: "AAPL", candles: minutes(30, NOW - 60) });
      r.wait(15000);
      loadAgainPress();
      assert.equal(r.gets.length, 2, how);
      const before = { calls: p.calls.length, loading: store.loading.AAPL, error: store.error.AAPL, tf: store.tf, sym: store.sym, active: tv.state.active, cached: !!store.cache.AAPL };
      if (how === "answer") r.gets[0].answer(minutes(300, NOW - 60)); else r.gets[0].fail("HTTP 503");
      await settle();
      assert.deepEqual({ calls: p.calls.length, loading: store.loading.AAPL, error: store.error.AAPL, tf: store.tf, sym: store.sym, active: tv.state.active, cached: !!store.cache.AAPL }, before, how);
      assert.deepEqual([store.superseded, stateOf(store, tv).kind, tv.aoShown().bars], [0, "LOADING", 0], how);   // only the count of unanswered superseded reads goes down
      r.gets[1].fail("HTTP 502");                                                                 // the current read's own failure is said
      await settle();
      assert.deepEqual([stateOf(store, tv).title, store.loading.AAPL], ["Chart history did not load.", 0], how);
    } finally { restore(); }
  }
  // the control: with no Load again, an answer after the deadline is real data for the same symbol and is accepted
  const { tv, ws, store, r, restore } = await bootReads("1D");
  try {
    tv.aoAttach({ view: PUI.aoChartView, after: PUI.aoChartAfter });
    send(ws, { type: "candles", symbol: "AAPL", candles: minutes(30, NOW - 60) });
    r.wait(20000);
    assert.equal(stateOf(store, tv).kind, "ERROR");
    r.gets[0].answer(minutes(200, NOW - 60));
    await settle();
    assert.deepEqual([stateOf(store, tv).kind, !!store.cache.AAPL, r.gets.length, tv.aoShown().bars > 0], ["OK", true, 1, true]);
  } finally { restore(); }
});

test("P1 F3: the cap (owner: at most two outstanding unanswered reads): with one superseded read unanswered, the timed-out state shows no button and says why and a press sends nothing; once it answers the button returns and exactly one GET follows; a Load again chain never has more than 2 unanswered reads", async () => {
  const { tv, ws, store, r, restore } = await bootReads("1D");
  const answered = new Set();
  const outstanding = () => r.gets.filter((g, i) => !answered.has(i)).length;
  try {
    tv.aoAttach({ view: PUI.aoChartView, after: PUI.aoChartAfter });
    send(ws, { type: "candles", symbol: "AAPL", candles: minutes(30, NOW - 60) });
    r.wait(15000); loadAgainPress();
    assert.deepEqual([r.gets.length, store.superseded, PUI.aoChartCapped(), outstanding()], [2, 1, true, 2]);
    r.wait(15000);                                                                                // the new read times out too, the first still unanswered
    assert.deepEqual(stateOf(store, tv), { kind: "ERROR", title: "Chart history did not arrive within 15 s.",
      text: "Nothing shown is from another timeframe. Load again is not offered while an earlier chart history read on this page has not answered.", act: null, actText: "" });
    loadAgainPress();
    assert.equal(PUI.aoChartLoadAgain("AAPL", Date.now()), false);
    assert.deepEqual([r.gets.length, outstanding()], [2, 2]);                                     // at the cap: nothing sent, whatever calls the handler
    r.gets[0].fail("aborted"); answered.add(0);                                                   // the superseded read answers (late, ignored)
    await settle();
    assert.deepEqual([store.superseded, PUI.aoChartCapped(), stateOf(store, tv).act], [0, false, "reload"]);   // the button returns
    loadAgainPress();
    assert.deepEqual([r.gets.length, store.superseded, outstanding()], [3, 1, 2]);                // exactly one GET; still 2 unanswered at most
    loadAgainPress(); r.wait(15000); loadAgainPress();
    assert.deepEqual([r.gets.length, outstanding()], [3, 2]);                                     // capped again: the chain stays at 2
    r.gets[1].answer(minutes(100, NOW - 60)); answered.add(1);                                    // a late success: ignored, frees the cap
    await settle();
    assert.deepEqual([store.superseded, !!store.cache.AAPL, stateOf(store, tv).act], [0, false, "reload"]);
    r.gets[2].answer(minutes(100, NOW - 60)); answered.add(2);                                    // the current read answers: the chart recovers
    await settle();
    assert.deepEqual([stateOf(store, tv).kind, !!store.cache.AAPL, r.gets.length, outstanding()], ["OK", true, 3, 0]);
  } finally { restore(); }
});

test("P1 F3 (FR L-3): with 6M stored the page reads nothing; the first switch to 1D with no cache sends exactly one GET, and later switches none", async () => {
  const { tv, ws, store, r, restore } = await bootReads("6M");
  try {
    tv.aoAttach({ view: PUI.aoChartView, after: PUI.aoChartAfter });
    send(ws, { type: "candles", symbol: "AAPL", candles: minutes(30, NOW - 60) });
    for (let i = 0; i < 3; i += 1) send(ws, { type: "candle", symbol: "AAPL", ...minute(NOW, i), final: false });
    PUI.aoTfSelect("1Y");
    assert.equal(r.gets.length, 0);                                                               // 6M and 1Y read nothing
    PUI.aoTfSelect("1D");
    assert.deepEqual(r.gets.map((g) => [g.method, g.url]), [["GET", "/api/terminal/candles/AAPL?limit=2000"]]);
    for (const tf of ["1W", "1H", "6M", "1D"]) PUI.aoTfSelect(tf);
    assert.equal(r.gets.length, 1);                                                               // in flight: no second read
    r.gets[0].answer(minutes(100, NOW - 60));
    await settle();
    for (const tf of ["1W", "1H", "1Y", "1D"]) PUI.aoTfSelect(tf);
    assert.deepEqual([r.gets.length, !!store.cache.AAPL], [1, true]);                             // cached: no read
  } finally { restore(); }
});

test("P1 D-16 source: every draw in trader_view.js sits in setCandles, updateCandle or aoLive, and each draws the view's bars while a view is attached; no new socket send, request or markup", () => {
  const code = SRC.replace(/\r\n/g, "\n");
  const fnBody = (name) => { const i = code.indexOf(`  function ${name}(`); return code.slice(i, code.indexOf("\n  }\n", i) + 4); };
  const sites = (s) => (s.match(/st\.(series|volume)\.(setData|update)\(|drawFallback\(/g) || []).length;
  const outside = code.replace(fnBody("setCandles"), "").replace(fnBody("updateCandle"), "").replace(fnBody("aoLive"), "").replace(fnBody("drawFallback"), "");
  assert.equal(sites(outside), 0, "no draw outside the three paths");
  assert.ok(fnBody("setCandles").includes("const aoBars = aoViewOf(list);") && fnBody("setCandles").includes("st.series.setData(aoBars.map(bar)); st.volume.setData(aoBars.map(vol));") && fnBody("setCandles").includes("else drawFallback(aoBars);"));
  assert.ok(fnBody("updateCandle").includes("if (aoChart.view) aoLive(list);"));
  assert.ok(fnBody("aoViewOf").includes("return Array.isArray(aoOut) ? aoOut : []; } catch (aoE) { return []; }"));
  assert.equal((code.match(/ws\.send\(/g) || []).length, 1);
  assert.equal((code.match(/fetch\(/g) || []).length, 3);                                        // main's config, symbols and state reads only
  const added = code.slice(code.indexOf("  function aoViewOf("), code.indexOf("  function drawFallback(")) + fnBody("aoAttach");
  assert.doesNotMatch(added, /innerHTML|fetch\(|WebSocket|localStorage|setTimeout|setInterval|subscribe\(|switchTo|\bpost\b/i);
});
