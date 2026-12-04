// Task AO M2a, AO-5 (DESIGN_AO_TRADING_TERMINAL_UI.md): risk and health visibility in the product shell, display only. The status bar's market-feed cue and
// ENGINE cue, "Emergency Stop active (since, by)" from a fresh server view only, "last known · read failed at HH:MM" for a failed Paper Bot read, "RISK STATUS
// NOT LOADED YET" for a page whose Risk Controls panel never mounted, the reason beside each disabled Risk card control, the Risk card's daily-loss progress
// and stop / pause metadata; the bar keeps its four segments and its one Stop, and renders the Stop even when the AO part fails (Coordinator requirement 3).
const { test } = require("node:test");
const assert = require("node:assert/strict");
const PUI = require("../../frontend/product_ui.js");

const text = (html) => String(html).replace(/<[^>]+>/g, " ").replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/&amp;/g, "&").replace(/\s+/g, " ").trim();
const BANNED = /\b(recommend\w*|probabilit\w*|buy now|you should|profitable|guarantee\w*|approved|execute|executed|win rate|price target|expected return|ready to buy|retry|regime)\b/i;
const PROMISE = /will (be )?(execut|plac|submit|fill)/i;
const T0 = Date.UTC(2026, 10, 13, 15, 0, 0);                                         // 15:00 UTC
const EXEC = { mode: "MONITOR_ONLY", attention: false, attention_reasons: [], open_positions: 0, reconciliation_healthy: true, environment: { paper: true, simulated: true },
               scheduler: { market: { regular_session: true, session_date: "2026-11-13" } }, account_data: { status: "FRESH", cash_flow: { status: "FRESH" } }, cards: [] };
function view(over) {
  return Object.assign({ state: "TRADING_ALLOWED", state_label: "Trading allowed", allowed_new_entry: true, reason_text: "", evaluated_at: "2026-11-13T15:00:00+00:00",
                         daily_loss: { status: "OK", daily_loss_pct: "0.42", threshold_pct: "3.00" }, kill_switch: { active: false }, no_new_entries: { active: false } }, over || {});
}
// RiskControls.status()'s fields (risk_controls.js:108-116), a full read 0 s old by default
const RC = (over) => Object.assign({ loading: false, uncertain: false, pending: {}, error: null, outcomes: {}, lastGoodAt: T0, announce: null, openOrders: null, latchKill: null,
                                     latchLast: null, latchShown: false, stopPressedAt: null, stopActive: false, preempting: false, now: T0 }, over || {});
// the bar's rc input as aoBarInputs builds it from RiskControls.status()
const RCIN = (rc) => ({ lastGoodAt: rc.lastGoodAt, error: rc.error, now: rc.now, latchKill: rc.latchKill, uncertain: rc.uncertain });
const ALLOWED = view();
const KILLED = view({ state: "HALTED", state_label: "New entries stopped", allowed_new_entry: false, reason_text: "Emergency stop active",
                      kill_switch: { active: true, activated_at: "2026-11-13T14:02:00+00:00", activated_by: "dashboard", reason: "operator stop" } });
const PAUSED = view({ state: "NO_NEW_ENTRIES", state_label: "New automatic entries paused", allowed_new_entry: false,
                      no_new_entries: { active: true, activated_at: "2026-11-13T13:50:00+00:00", activated_by: "dashboard" } });
const DAILY = view({ state: "HALTED", state_label: "New automatic entries stopped", allowed_new_entry: false, reason_text: "Daily loss limit reached",
                     daily_loss: { status: "TRIGGERED", daily_loss_pct: "3.10", threshold_pct: "3.00", triggered_at: "2026-11-13T14:05:00+00:00" } });
const UNKNOWN_KILL = view({ state: "UNKNOWN", state_label: "Risk status unknown", allowed_new_entry: false, kill_switch: { active: true } });
const eff = (sv, rc) => PUI.effectiveSafety(sv, rc === undefined ? RC() : rc);
const TV = (over) => Object.assign({ active: "NVDA", visible: true, connState: "connected", lastTime: Math.floor(T0 / 1000) - 60, subscribed: "NVDA" }, over || {});
const AO = (over) => Object.assign({ tv: TV(), act: null, conn: null, pb: { data: true, error: null, errAt: null, okAt: T0 - 5000 }, rc: RCIN(RC()), preempting: false, now: T0 }, over || {});
const bar = (ao, extra) => PUI.barModel(Object.assign({ ao }, extra || {}));
const segAttr = (h) => [...h.matchAll(/data-pui-seg="([a-z]+)"/g)].map((m) => m[1]);
const buttonsOf = (h) => [...h.matchAll(/<button[^>]*?\sdata-pui="([^"]+)"/g)].map((m) => m[1]);
const aoBarText = (h, key) => { const m = h.match(new RegExp(`data-ao-bar="${key}"[^>]*>([^<]*)<`)); return m ? m[1] : null; };
const STOP_BUTTON = /<button type="button" class="pui-seg bad pui-bar-stop" data-pui="stop-bar"[^>]*>Emergency Stop<\/button>/;
const WORKER_TEXT = { STOPPED: "The bot worker is not running in this server process: the dashboard is connected, but no cycle runs.", STALE: "No heartbeat for 400 s (expected about every 60 s): the worker may be stuck.",
                      STANDBY: "Another Stock Agent process holds the executor lease; this worker waits and does not trade.", DISABLED: "The executor loop is off: no cycle runs and nothing is monitored.",
                      ERROR: "The last cycle raised an error.", IDLE: "Alive; waiting for the next scheduled run.", RUNNING: "A cycle is in progress.", STARTING: "Starting." };
const W = (state, label) => ({ worker: { state, label, text: WORKER_TEXT[state] }, auto_run: {} });

test("AO-5 FEED (FR-1): never claims streaming: a connected, subscribed stream on TRADE reads FEED CONNECTED (neutral); the server's UNKNOWN_SYMBOL and MARKET_UNAVAILABLE and no candles after the loading grace read amber; connecting, reconnecting, disconnected, idle outside TRADE and not started say so, in every section", () => {
  const f = (tv) => PUI.aoFeedModel(tv, T0).text;
  assert.equal(f(TV()), "FEED CONNECTED");
  assert.equal(PUI.aoFeedModel(TV(), T0).cls, "");                                                // neutral: the subscribe message was sent, not accepted
  assert.doesNotMatch(PUI.aoFeedModel(TV(), T0).title, /stream(ing)?\b.*\bdata (is|are) (flowing|arriving)|streaming/i);
  // the server's own answers for the active ticker, as Trader View shows them (#tv-qstate, trader_render.js quoteView)
  assert.deepEqual([f(TV({ quote: "NO DATA" })), PUI.aoFeedModel(TV({ quote: "NO DATA" }), T0).cls], ["FEED NO DATA", "warn"]);                    // UNKNOWN_SYMBOL
  assert.deepEqual([f(TV({ quote: "FEED UNAVAILABLE" })), PUI.aoFeedModel(TV({ quote: "FEED UNAVAILABLE" }), T0).cls], ["FEED UNAVAILABLE", "warn"]);   // MARKET_UNAVAILABLE / feed error
  assert.equal(f(TV({ quote: "INVALID SYMBOL" })), "FEED NO DATA");
  for (const q of ["", "LOADING", "STALE", null]) assert.equal(f(TV({ quote: q })), "FEED CONNECTED", String(q));
  // no candles: amber once the chart's loading grace (8 s, PENDING_GRACE_MS) has passed or nothing is pending; while loading, still CONNECTED
  assert.equal(f(TV({ candles: 0, pendingCandles: true, pendingSince: T0 - 3000 })), "FEED CONNECTED");
  assert.equal(f(TV({ candles: 0, pendingCandles: true, pendingSince: T0 - 9000 })), "FEED NO DATA");
  assert.equal(f(TV({ candles: 0, pendingCandles: true, pendingSince: null })), "FEED CONNECTED");
  assert.equal(f(TV({ candles: 0, pendingCandles: false, pendingSince: null })), "FEED NO DATA");
  assert.equal(f(TV({ candles: 120, pendingCandles: false })), "FEED CONNECTED");
  assert.equal(f(TV({ candles: null, pendingCandles: false })), "FEED CONNECTED");                 // an unknown count is not judged
  assert.equal(f(TV({ visible: false, quote: "NO DATA" })), "FEED IDLE");                           // outside TRADE nothing is subscribed: IDLE wins
  assert.equal(f(TV({ connState: "reconnecting" })), "FEED RECONNECTING");
  assert.equal(f(TV({ connState: "connecting" })), "FEED CONNECTING");                              // FR-14: the first connection
  assert.equal(PUI.aoFeedModel(TV({ connState: "connecting" }), T0).cls, "");
  assert.equal(f(TV({ connState: "disconnected" })), "FEED DISCONNECTED");
  assert.equal(f(TV({ visible: false })), "FEED IDLE");                                          // outside TRADE the page does not subscribe
  assert.equal(f(TV({ visible: false, connState: "disconnected" })), "FEED DISCONNECTED");        // a dropped stream reads as such outside TRADE too
  // Final Review m2a2 L-1: outside TRADE trader_view.js's backoff timer does not connect (scheduleReconnect checks st.visible), so a state left at
  // "reconnecting" or "connecting" there is not connected: FEED DISCONNECTED in amber, never RECONNECTING
  for (const cs of ["reconnecting", "connecting"]) {
    const x = PUI.aoFeedModel(TV({ visible: false, connState: cs }), T0);
    assert.deepEqual([x.text, x.cls], ["FEED DISCONNECTED", "warn"], cs);
    assert.ok(x.title.includes("reconnects when TRADE opens") && !/is reconnecting/.test(x.title), x.title);
  }
  assert.equal(f(TV({ visible: true, connState: "reconnecting" })), "FEED RECONNECTING");          // on TRADE the timer does reconnect
  // QA m2a2 INFO-1 / Final Review I-5: FEED UNAVAILABLE also follows a failed load, so its title never claims a server report
  assert.ok(!/server reports/.test(PUI.aoFeedModel(TV({ quote: "FEED UNAVAILABLE" }), T0).title + PUI.aoFeedModel(TV({ quote: "NO DATA" }), T0).title));
  assert.equal(f(TV({ active: null, visible: false })), "FEED NOT STARTED");
  // Final Review m2a3 L-2: TRADE open, no ticker chosen yet (Trader View's boot awaits two reads first): FEED STARTING, never "it starts when TRADE opens"
  const starting = PUI.aoFeedModel(TV({ active: null, visible: true }), T0);
  assert.deepEqual([starting.text, starting.cls], ["FEED STARTING", ""]);
  assert.ok(starting.title.includes("TRADE is open") && !starting.title.includes("when TRADE opens"), starting.title);
  // m2a4 L-4: amber once the chart's own loading grace (PENDING_GRACE_MS, 8 s) has passed since this page first saw it (AO's store; no timer)
  assert.deepEqual([PUI.aoFeedModel(TV({ active: null, visible: true, startingSince: T0 - 7000 }), T0).cls, PUI.aoFeedModel(TV({ active: null, visible: true, startingSince: T0 - 9000 }), T0).cls], ["", "warn"]);
  assert.ok(PUI.aoFeedModel(TV({ active: null, visible: true, startingSince: T0 - 9000 }), T0).title.includes("for more than 8 s"));
  assert.equal(PUI.aoFeedModel(TV({ active: null, visible: true, startingSince: null }), T0).cls, "");   // never noted: not judged
  assert.match(require("node:fs").readFileSync(require("node:path").join(__dirname, "..", "..", "frontend", "product_ui.js"), "utf8"), /const PENDING_GRACE_MS = 8000;/);   // the "8 s" in the title
  assert.equal(f(null), "FEED —");
  // connected on TRADE but the ticker not subscribed (a reconnect after a drop outside TRADE, trader_view.js): no data arrives, never "streaming"
  assert.equal(f(TV({ subscribed: null })), "FEED NOT SUBSCRIBED");
  assert.equal(f(TV({ subscribed: "AMD" })), "FEED NOT SUBSCRIBED");
  assert.equal(PUI.aoFeedModel(TV({ subscribed: null })).cls, "warn");
  assert.equal(f(TV({ subscribed: undefined })), "FEED CONNECTED");                             // a caller without the field is not judged
  assert.equal(f(TV({ visible: false, subscribed: null })), "FEED IDLE");
  assert.ok(PUI.aoFeedModel(TV(), T0).title.includes("Last bar shown: 14:59 UTC (NVDA)."), PUI.aoFeedModel(TV(), T0).title);
  assert.ok(!PUI.aoFeedModel(TV({ lastTime: null }), T0).title.includes("Last bar"));
  const hostile = PUI.statusHtml(EXEC, eff(ALLOWED), { bar: bar(AO({ tv: TV({ active: `<img src=x onerror="alert(1)">`, subscribed: `<img src=x onerror="alert(1)">`, quote: "NO DATA" }) })) });
  assert.ok(!/<img|onerror="/i.test(hostile) && aoBarText(hostile, "feed") === "FEED NO DATA");
  const h = PUI.statusHtml(EXEC, eff(ALLOWED), { bar: bar(AO({ tv: TV({ visible: false, connState: "disconnected" }) })) });
  assert.equal(aoBarText(h, "feed"), "FEED DISCONNECTED");
  assert.ok(h.indexOf('data-ao-bar="feed"') > h.indexOf('data-pui-seg="system"') && h.indexOf('data-ao-bar="feed"') < h.indexOf('data-pui-seg="auto"'));
  assert.equal(aoBarText(PUI.statusHtml(EXEC, eff(ALLOWED), { bar: PUI.barModel({}) }), "feed"), null);   // no AO inputs (the existing callers): nothing rendered
});

test("AO-5 ENGINE: always one segment, so the bar never reflows when the first Bot Activity read lands: '—' until read, then the worker state the backend reports (or its first reported condition) and the read time; amber for a reported condition, an unknown state and an old read (which says 'last known' in its text); never a stop, a pause or an exit", () => {
  const conn = { okAt: T0 - 4000, error: null };
  const cue = (act, c) => PUI.aoEngineCue(act, c === undefined ? conn : c, T0);
  const tc = (x) => [x.text, x.cls];
  assert.deepEqual(tc(cue(null)), ["ENGINE —", ""]);                                              // never read: a placeholder in the reserved place, no claim
  assert.deepEqual(tc(cue(null, null)), ["ENGINE —", ""]);
  // Final Review m2a2 L-2: a read that failed before any payload arrived says so, in amber, with a true title (never "not read yet")
  const failedFirst = cue(null, { error: "HTTP 500" });
  assert.deepEqual(tc(failedFirst), ["ENGINE · read failed", "warn"]);
  assert.ok(failedFirst.title.includes("The Bot Activity read failed on this page (HTTP 500)") && !failedFirst.title.includes("not been read"), failedFirst.title);
  assert.deepEqual(tc(cue(undefined, { okAt: null, okAtIso: null, error: "Failed to fetch" })), ["ENGINE · read failed", "warn"]);
  // Final Review m2a2 I-1: the title says the time is the read time
  assert.ok(cue(W("IDLE", "Idle")).title.endsWith("The time shown is when this page last read Bot Activity."), cue(W("IDLE", "Idle")).title);
  assert.ok(!cue(W("IDLE", "Idle"), { okAt: null, error: "x" }).title.includes("The time shown"));   // no read time shown ("—"): no such sentence
  assert.deepEqual(tc(cue(W("STOPPED", "Not running"))), ["ENGINE · not running · 14:59 UTC", "warn"]);
  assert.deepEqual(tc(cue(W("STOPPED"))), ["ENGINE · not running · 14:59 UTC", "warn"]);           // no label: still the backend's meaning, never the bare state word
  assert.deepEqual(tc(cue(W("STALE", "Stale"))), ["ENGINE · stale · 14:59 UTC", "warn"]);
  assert.deepEqual(tc(cue(W("STANDBY", "Standby"))), ["ENGINE · standby · 14:59 UTC", "warn"]);
  assert.deepEqual(tc(cue(W("DISABLED", "Off"))), ["ENGINE · off · 14:59 UTC", "warn"]);
  assert.deepEqual(tc(cue(W("ERROR", "Error"))), ["ENGINE · error · 14:59 UTC", "warn"]);
  for (const [st, word] of [["RUNNING", "working"], ["IDLE", "idle"], ["STARTING", "starting"]]) assert.deepEqual(tc(cue(W(st, st))), [`ENGINE · ${word} · 14:59 UTC`, ""], st);   // the backend's labels (activity.py WORKER)
  assert.equal(cue({ worker: { state: "STALE", label: "Stopped for good" } }).text, "ENGINE · stale · 14:59 UTC");   // a fixed set of words: never the payload's label
  assert.deepEqual(tc(cue({ worker: {} })), ["ENGINE · unknown · 14:59 UTC", "warn"]);              // a state the page does not know is never called healthy (FR-12: amber)
  for (const st of ["constructor", "toString", "__proto__", 7]) assert.equal(cue({ worker: { state: st } }).text, "ENGINE · unknown · 14:59 UTC", String(st));
  assert.equal(cue({ worker: { state: "IDLE" }, auto_run: { supervisor: { last_error: "lease lost" } } }).text, "ENGINE · supervisor error · 14:59 UTC");
  assert.equal(cue({ worker: { state: "IDLE" }, auto_run: { preflight: { status: "DEGRADED", blocking: [] } } }).text, "ENGINE · preflight degraded · 14:59 UTC");
  assert.deepEqual(tc(cue({ worker: { state: "IDLE" }, auto_run: { preflight: { status: "READY" } } })), ["ENGINE · idle · 14:59 UTC", ""]);
  assert.equal(cue({ worker: { state: "IDLE" }, auto_run: { startup: { demoted: true, code: "LEASE_HELD" } } }).text, "ENGINE · start-up Monitor only · 14:59 UTC");
  assert.deepEqual(tc(cue({ worker: { state: "IDLE" }, auto_run: { startup: { demoted: false } } })), ["ENGINE · idle · 14:59 UTC", ""]);
  // FR-2: an old read (a failed read, or one over 30 s old: Bot Activity is read on TRADE only) says "last known" in its text, in amber, and in its title
  for (const c of [{ okAt: T0 - 4000, error: "HTTP 500" }, { okAt: T0 - 31000, error: null }]) {
    for (const [act, words] of [[W("STALE", "Stale"), "stale"], [W("IDLE", "Idle"), "idle"], [W("RUNNING", "Working"), "working"]]) {
      const x = cue(act, c);
      assert.deepEqual(tc(x), [`ENGINE · last known ${words} · 14:59 UTC`, "warn"], JSON.stringify(c));
      assert.ok(x.title.includes("last known"), x.title);
    }
  }
  assert.deepEqual(tc(cue(W("IDLE", "Idle"), { okAt: T0 - 29000, error: null })), ["ENGINE · idle · 14:59 UTC", ""]);   // a current read: no mark
  assert.ok(!cue(W("STALE", "Stale")).title.includes("last known"));
  assert.equal(cue(W("STALE", "Stale"), { okAt: null, error: "x" }).text, "ENGINE · last known stale · —");
  const both = cue({ worker: { state: "STOPPED", label: "Not running", text: WORKER_TEXT.STOPPED }, auto_run: { supervisor: { last_error: "lease lost" } } });
  assert.equal(both.text, "ENGINE · not running +1 · 14:59 UTC");                                 // one width: the first condition and how many more; all are in the title
  assert.ok(both.title.includes(WORKER_TEXT.STOPPED) && both.title.includes("Supervisor error: lease lost"), both.title);
  const four = cue({ worker: { state: "STOPPED" }, auto_run: { supervisor: { last_error: "x" }, preflight: { status: "BLOCKED", blocking: ["ACCOUNT"] }, startup: { demoted: true } } });
  assert.equal(four.text, "ENGINE · not running +3 · 14:59 UTC");
  const states = [null, W("STOPPED"), W("STALE"), W("STANDBY"), W("DISABLED"), W("ERROR"), W("RUNNING"), W("IDLE"), W("STARTING"), { worker: {} },
                  { worker: { state: "IDLE" }, auto_run: { supervisor: { last_error: "x" } } }, { worker: { state: "IDLE" }, auto_run: { preflight: { status: "DEGRADED" } } },
                  { worker: { state: "IDLE" }, auto_run: { startup: { demoted: true } } }, { worker: { state: "STOPPED" }, auto_run: { startup: { demoted: true }, supervisor: { last_error: "x" } } }];
  const old = { okAt: T0 - 60000, error: "HTTP 500" };
  for (const a of states.concat([four])) for (const c of [conn, old]) assert.ok(cue(a, c).text.length <= 53, cue(a, c).text);   // every visible text fits the reserved width (product_ui.css; ao_m2_layout)
  // QA m2a2 LOW-1: a preflight status outside READY, DEGRADED and BLOCKED reads "preflight unknown" (not the 54-character "preflight not ready +1");
  // every combination of the four conditions, current and old, stays within 53 characters
  assert.equal(cue({ worker: { state: "IDLE" }, auto_run: { preflight: { status: "WARMING" }, startup: { demoted: true } } }, old).text, "ENGINE · last known preflight unknown +1 · 14:59 UTC");
  const workers = [{}, ...Object.keys(WORKER_TEXT).map((st) => ({ state: st })), { state: "NEW_STATE" }];
  const sups = [undefined, { last_error: "x" }], pres = [undefined, { status: "READY" }, { status: "DEGRADED" }, { status: "BLOCKED" }, { status: "WARMING" }], ups = [undefined, { demoted: true }];
  let longest = "";
  for (const wk of workers) for (const sp of sups) for (const pf of pres) for (const up of ups) for (const c of [conn, old, { error: "x" }]) {
    const t = cue({ worker: wk, auto_run: { supervisor: sp, preflight: pf, startup: up } }, c).text;
    if (t.length > longest.length) longest = t;
  }
  assert.ok(longest.length <= 53, longest);
  assert.ok(cue(null, { error: "x" }).text.length <= 53);
  const all = states.concat([four]).flatMap((a) => [cue(a), cue(a, old)]).map((x) => `${x.text} ${x.title}`).join(" | ");
  assert.doesNotMatch(all, /STOPPED|SYSTEM STOPPED|Trading stopped|paus|Emergency|exit/i);         // never reads as an Emergency Stop or a pause (Coordinator requirement 4)
  const h = PUI.statusHtml(EXEC, eff(ALLOWED), { bar: bar(AO({ act: W("STOPPED", "Not running"), conn })) });
  assert.ok(/<span class="pui-seg ao-engine warn" data-ao-bar="engine" title="[^"]*">ENGINE · not running · 14:59 UTC<\/span>/.test(h), h);
  assert.ok(/<span class="pui-seg ao-engine" data-ao-bar="engine" title="[^"]*">ENGINE —<\/span>/.test(PUI.statusHtml(EXEC, eff(ALLOWED), { bar: bar(AO()) })));   // before the read: reserved, neutral
});

test("AO-5 'Emergency Stop active (since, by)': in the bar and on the Risk card only while a fresh server view shows the kill; never from an uncertain or last-known view, a server UNKNOWN default or under the banner; the latch overlay names no actor", () => {
  const fresh = PUI.statusHtml(EXEC, eff(KILLED), { bar: bar(AO()) });
  assert.equal(aoBarText(fresh, "stop-active"), "Emergency Stop active since 14:02 UTC · set by dashboard");
  // no AO inputs (no RiskControls.status() to prove the full read fresh, FR4-M1): the kill alone, no view parts
  assert.equal(aoBarText(PUI.statusHtml(EXEC, eff(KILLED), { bar: PUI.barModel({}) }), "stop-active"), "Emergency Stop active");
  // FR-12: a stop set on another day carries its date
  const days = PUI.statusHtml(EXEC, eff(KILLED), { bar: bar(AO({ now: Date.UTC(2026, 10, 15, 9, 0, 0) })) });
  assert.equal(aoBarText(days, "stop-active"), "Emergency Stop active since 2026-11-13 14:02 UTC · set by dashboard");
  assert.equal(PUI.aoRiskMeta(eff(PAUSED), RC(), Date.UTC(2026, 10, 14, 1, 0, 0)).pause, "New automatic entries paused since 2026-11-13 13:50 UTC · by dashboard");
  assert.equal(PUI.aoRiskMeta(eff(PAUSED), RC(), T0).pause, "New automatic entries paused since 13:50 UTC · by dashboard");
  assert.equal(PUI.aoSinceText("not a time", T0), "—");
  const confirmed = PUI.statusHtml(EXEC, eff(KILLED), { bar: PUI.barModel({ rc: RC({ outcomes: { stop: { result: "CONFIRMED" } } }), killShown: true, ao: AO() }) });
  assert.equal(aoBarText(confirmed, "stop-active"), "since 14:02 UTC · set by dashboard");       // right after the outcome "Emergency Stop active"
  assert.ok(text(confirmed).includes("Emergency Stop active since 14:02 UTC · set by dashboard"), text(confirmed));
  const unc = PUI.statusHtml(EXEC, eff(KILLED, RC({ uncertain: true })), { bar: PUI.barModel({ rc: RC({ uncertain: true, outcomes: { stop: { result: "CONFIRMED" } } }), ao: AO() }) });
  assert.equal(aoBarText(unc, "stop-active"), null);
  assert.ok(!/(^|[^:] )Emergency Stop active\b(?!\.)/.test(text(unc).replace("Last known: Emergency Stop active.", "")), text(unc));   // the pinned present-tense rule, with AO inputs
  assert.equal(aoBarText(PUI.statusHtml(EXEC, eff(view({ state: "UNKNOWN", state_label: "Risk status unknown" })), { bar: bar(AO()) }), "stop-active"), null);
  assert.equal(aoBarText(PUI.statusHtml(EXEC, eff(KILLED), { bar: PUI.barModel({ scriptsMissing: true, ao: AO() }) }), "stop-active"), null);   // the banner wins (one message)
  const latchRc = RC({ latchShown: true, latchKill: { active: true, at: T0 - 2000, activated_at: "2026-11-13T14:03:00+00:00" } });
  const latch = PUI.effectiveSafety(ALLOWED, latchRc);
  assert.equal(PUI.aoKillParts(latch, T0, latchRc).line, "Emergency Stop active since 14:03 UTC");
  assert.equal(PUI.aoKillParts({ ...latch, kill_switch: { ...latch.kill_switch, activated_by: "an older stop" } }, T0, latchRc).line, "Emergency Stop active since 14:03 UTC");
  assert.equal(PUI.aoKillParts(eff(ALLOWED), T0, RC()), null);
  assert.equal(PUI.aoRiskMeta(eff(KILLED), RC(), T0).kill, "Emergency Stop active since 14:02 UTC · set by dashboard · operator stop");
  assert.equal(PUI.aoRiskMeta(eff(KILLED, RC({ uncertain: true })), RC(), T0).kill, "");
});

test("AO-5 a Stop press on this page still being decided: its own outcome line speaks; AO adds no 'Emergency Stop active' to the bar or the Risk card until the outcome is confirmed (harness risk_controls_presses B28 reads the phrase as the confirmed outcome)", () => {
  const phrase = (h) => (text(h).match(/Emergency Stop active/g) || []).length;
  const undecided = [{ result: "PENDING", at: T0 }, { result: "PENDING", at: T0 - 11000 }, { result: "NOT_CONFIRMED", errored: true }, { result: "CONFIRMED", note: "posted-unread" },
                     { result: "CONFIRMED", note: "error-but-active" }];
  for (const stop of undecided) {
    const rc = RC({ outcomes: { stop }, now: T0, latchLast: { active: true } });
    for (const sv of [eff(KILLED, rc), PUI.effectiveSafety(ALLOWED, { ...rc, latchShown: true, latchKill: { active: true, activated_at: "2026-11-13T14:03:00+00:00" } })]) {
      const h = PUI.statusHtml(EXEC, sv, { bar: PUI.barModel({ rc, killShown: true, ao: AO(), now: T0 }) });
      assert.equal(aoBarText(h, "stop-active"), null, JSON.stringify(stop));                  // the kill shows in the view (a latch read too), the outcome is not decided
      assert.match(h, STOP_BUTTON);
      assert.equal(PUI.aoRiskMeta(sv, rc).kill, "", JSON.stringify(stop));
      const card = text(PUI.cardsHtml({ exec: EXEC, safety: sv, card: null, position: null, dom: {}, symbol: "NVDA", limits: null, avail: { auto: true, clear: true }, confirm: null, rc }));
      assert.ok(!card.includes("Emergency Stop active since") && !card.includes('data-ao-risk-line="kill"'), card);
      assert.equal(phrase(h), phrase(PUI.statusHtml(EXEC, sv, { bar: PUI.barModel({ rc, killShown: true, now: T0 }) })), JSON.stringify(stop));   // the bar says what it said without AO
    }
    assert.equal(PUI.aoStopUndecided(RC({ outcomes: { stop } })), true, JSON.stringify(stop));
  }
  assert.deepEqual([PUI.aoStopUndecided(RC()), PUI.aoStopUndecided(RC({ outcomes: { stop: { result: "CONFIRMED" } } })), PUI.aoStopUndecided(null)], [false, false, false]);
  // decided: the confirmed outcome line, then AO's since and by; another tab's notice keeps its own line alone
  const ok = PUI.statusHtml(EXEC, eff(KILLED), { bar: PUI.barModel({ rc: RC({ outcomes: { stop: { result: "CONFIRMED" } } }), killShown: true, ao: AO() }) });
  assert.equal(aoBarText(ok, "stop-active"), "since 14:02 UTC · set by dashboard");
  assert.equal(PUI.aoRiskMeta(eff(KILLED), RC({ outcomes: { stop: { result: "CONFIRMED" } } }), T0).kill, "Emergency Stop active since 14:02 UTC · set by dashboard · operator stop");
  const other = PUI.statusHtml(EXEC, eff(KILLED), { bar: PUI.barModel({ rc: RC({ announce: "Emergency Stop pressed in another tab." }), killShown: true, ao: AO() }) });
  assert.equal(aoBarText(other, "stop-active"), null);
});

test("AO-5 a failed Paper Bot read: one line on the bar's message line (below the Stop's line, FR-3) naming every segment that rests on that read (PAPER, MARKET and AUTO, and SYSTEM, or under a fresh HALTED gate the SYSTEM details other than the safety gate; Final Review m2a2 M-1, QA m2a3 M1), and on the Paper Auto row; nothing inside the segments' line; a failed action alone, an old but not failed read and a fresh read add nothing (FR-4); a failed action after a failed read keeps the note and its time (m2a3 L-3)", () => {
  const failed = AO({ pb: { data: true, error: "Paper bot status unavailable (HTTP 503).", errAt: T0 - 60000, okAt: T0 - 120000 } });
  const ALL = "Paper Bot status: last known · read failed at 14:59 UTC · PAPER, MARKET, SYSTEM and AUTO show the last read";
  const NO_SYS = "Paper Bot status: last known · read failed at 14:59 UTC · PAPER, MARKET, AUTO and the SYSTEM details other than the safety gate show the last read";
  const h = PUI.statusHtml({ ...EXEC, mode: "PAPER_AUTO" }, eff(ALLOWED), { bar: bar(failed) });
  // M-1's scenario: SYSTEM HEALTHY and MARKET OPEN come from the failed read too, so the note names them
  assert.ok(text(h).includes("SYSTEM HEALTHY") && text(h).includes("MARKET OPEN") && text(h).includes("SIMULATED PAPER"), text(h));
  assert.equal(aoBarText(h, "paper-bot"), ALL);
  assert.ok(h.indexOf('data-ao-bar="paper-bot"') > h.indexOf('<span class="ao-bar-break"') && h.indexOf('<span class="ao-bar-break"') > h.indexOf('data-pui="stop-bar"'));   // after the break: the Stop's line is unchanged
  assert.match(h, /data-pui-seg="auto">AUTO ON<\/span><\/span>/);                                  // the AUTO group as on main: no mark beside it
  assert.ok(!/auto-last-known|system-last-known|ao-mark/.test(h));
  // SYSTEM DEGRADED (account data from the read), the executor's own stop, a gate that is uncertain or UNKNOWN: SYSTEM still rests on the read
  const degraded = PUI.statusHtml({ ...EXEC, account_data: { status: "STALE", cash_flow: { status: "FRESH" } } }, eff(ALLOWED), { bar: bar(failed) });
  assert.ok(text(degraded).includes("SYSTEM DEGRADED") && aoBarText(degraded, "paper-bot") === ALL, text(degraded));
  const att = PUI.statusHtml({ ...EXEC, attention: true, attention_reasons: ["RECONCILIATION_REQUIRED"] }, eff(ALLOWED), { bar: bar(failed) });
  assert.ok(aoBarText(att, "paper-bot") === ALL && text(att).includes("NEW AUTOMATIC ENTRIES STOPPED"), text(att));
  const unc = PUI.statusHtml(EXEC, eff(ALLOWED, RC({ uncertain: true, error: "HTTP 500" })), { bar: bar(failed) });
  assert.ok(text(unc).includes("RISK STATUS UNCERTAIN") && aoBarText(unc, "paper-bot") === ALL, text(unc));   // a fresh executor stop would read NEW AUTOMATIC ENTRIES STOPPED
  const unknown = PUI.statusHtml(EXEC, eff(view({ state: "UNKNOWN", state_label: "Risk status unknown", allowed_new_entry: false })), { bar: bar(failed) });
  assert.ok(text(unknown).includes("RISK STATUS UNKNOWN") && aoBarText(unknown, "paper-bot") === ALL, text(unknown));
  // a fresh HALTED gate (the kill, or the daily-loss halt) sets SYSTEM's text alone, whatever the executor's fields say: the segment is current, but its
  // details below the safety gate line are not, so the note names them (QA m2a3 M1), with the details open or closed
  for (const [ex, sv, sys] of [[EXEC, KILLED, "NEW ENTRIES STOPPED"], [{ ...EXEC, attention: true }, KILLED, "NEW ENTRIES STOPPED"], [EXEC, DAILY, "NEW AUTOMATIC ENTRIES STOPPED"],
                               [{ ...EXEC, attention: true, reconciliation_healthy: false }, DAILY, "NEW AUTOMATIC ENTRIES STOPPED"]]) {
    const g = PUI.statusHtml(ex, eff(sv), { bar: bar(failed) });
    assert.ok(text(g).includes(sys) && aoBarText(g, "paper-bot") === NO_SYS, text(g));
    assert.equal(PUI.systemModel(ex, eff(sv)).text, PUI.systemModel({ ...EXEC, attention: !ex.attention, reconciliation_healthy: true, account_data: {} }, eff(sv)).text);   // the executor's fields cannot change it
  }
  // QA m2a3 M1's scenario: SYSTEM's details open under a fresh daily-loss halt, "Reconciliation healthy" from the failed read: the note covers it
  const open = PUI.statusHtml(EXEC, eff(DAILY), { sysOpen: true, bar: bar(failed) });
  assert.ok(text(open).includes("Reconciliation healthy") && text(open).includes("Safety gate:") && aoBarText(open, "paper-bot") === NO_SYS, text(open));
  assert.equal(aoBarText(PUI.statusHtml(EXEC, eff(DAILY), { sysOpen: false, bar: bar(failed) }), "paper-bot"), NO_SYS);   // the same words, open or closed
  // the gate is not fresh (uncertain with a last-known HALTED): SYSTEM is named
  const lkHalt = PUI.statusHtml(EXEC, eff(KILLED, RC({ uncertain: true, lastKnown: { label: "New entries stopped", at: T0 - 60000 } })), { bar: bar(failed) });
  assert.equal(aoBarText(lkHalt, "paper-bot"), ALL);
  assert.equal(PUI.aoBarModel(bar(failed), EXEC, eff(ALLOWED), PUI.systemModel(EXEC, eff(ALLOWED))).sysLastKnown, true);
  assert.equal(PUI.aoBarModel(bar(failed), EXEC, eff(KILLED), PUI.systemModel(EXEC, eff(KILLED))).sysLastKnown, false);
  // FR-4: a failed action alone (paper_bot.js act(), no read failure noted: errAt null) is not a failed read
  for (const err of ["Enable Paper Auto failed (HTTP 409).", "Stop New Trades failed (HTTP 500).", "x"]) {
    assert.equal(aoBarText(PUI.statusHtml(EXEC, eff(ALLOWED), { bar: bar(AO({ pb: { data: true, error: null, errAt: null } })) }), "paper-bot"), null, err);
    assert.equal(PUI.aoPbModel({ data: true, error: err, errAt: null }).lastKnown, false, err);
    assert.equal(PUI.aoPbReadFailed(err), false, err);
    // m2a3 L-3: after a failed read (errAt noted), a failed action keeps the data last known and the note's time (aoBarInputs passes error null for it)
    assert.deepEqual(PUI.aoPbModel({ data: true, error: null, errAt: T0 - 60000 }), { lastKnown: true, text: "Paper Bot status: last known · read failed at 14:59 UTC" }, err);
  }
  assert.equal(PUI.aoPbReadFailed("Paper bot status unavailable (Failed to fetch)."), true);
  // m2a3 L-3, the tracker itself (a stub PaperBot.state with the real field names): a read failure notes its time once; a failed action keeps it; only an
  // empty error clears it; a failed action alone never sets it
  const prevPb = globalThis.PaperBot;
  try {
    const st = { data: { mode: "MONITOR_ONLY" }, error: "Stop New Trades failed (HTTP 500).", timer: null };
    globalThis.PaperBot = { state: st };
    PUI.aoTrackPaperBot(T0 - 90000);
    assert.equal(PUI.aoStore().pbErrAt, null);                                                      // an action failure alone
    assert.equal(PUI.aoStore().pbSeenAt, T0 - 90000);                                               // m2a5 L-2: when this page first saw the data object
    st.error = "Paper bot status unavailable (HTTP 503).";
    PUI.aoTrackPaperBot(T0 - 60000);
    PUI.aoTrackPaperBot(T0 - 50000);
    assert.equal(PUI.aoStore().pbErrAt, T0 - 60000);                                                // the first failure's time, kept
    st.error = "Stop New Trades failed (HTTP 500).";
    PUI.aoTrackPaperBot(T0 - 40000);
    assert.equal(PUI.aoStore().pbErrAt, T0 - 60000);                                                // a failed action keeps it
    // QA m2a4 I-3: a read that succeeded (paper_bot.js puts a new data object in state.data) and then a failed action, both inside one render gap: the
    // data is the new read's, so the note goes (the error text alone would have kept it)
    st.data = { mode: "MONITOR_ONLY", fresh: true };
    st.error = "Enable Paper Auto failed (HTTP 409).";
    PUI.aoTrackPaperBot(T0 - 30000);
    assert.equal(PUI.aoStore().pbErrAt, null);
    assert.equal(PUI.aoStore().pbSeenAt, T0 - 30000);                                               // a new data object: its own seen time
    PUI.aoTrackPaperBot(T0 - 25000);
    assert.equal(PUI.aoStore().pbSeenAt, T0 - 30000);                                               // the same object later: unchanged
    // a new read failure over that newer data: its own time, not the older one
    st.error = "Paper bot status unavailable (HTTP 503).";
    PUI.aoTrackPaperBot(T0 - 20000);
    assert.equal(PUI.aoStore().pbErrAt, T0 - 20000);
    st.error = null;
    PUI.aoTrackPaperBot(T0);
    assert.equal(PUI.aoStore().pbErrAt, null);                                                      // a read (or an action) that succeeded clears it
  } finally {
    if (prevPb === undefined) delete globalThis.PaperBot; else globalThis.PaperBot = prevPb;
    PUI.aoStore().pbErrAt = null; PUI.aoStore().pbSeenAt = null; PUI.aoStore().pbSeenData = null; PUI.aoStore().pbErrData = null;
  }
  // m2a3 L-1: before TRADE has opened (paper_bot.js's timer null), the data comes from POSITIONS' reads only: the bar says so; a failed read still wins
  const notPolled = AO({ pb: { data: true, error: null, errAt: null, polled: false } });
  assert.equal(aoBarText(PUI.statusHtml(EXEC, eff(ALLOWED), { bar: bar(notPolled) }), "paper-bot"), "Paper Bot status: read on POSITIONS only, until TRADE opens");   // m2a4 L-3: no cadence
  // Final Review m2a5 L-2: with when this page first saw the data, AO's own observation ("seen at", never "read at")
  const seen = AO({ pb: { data: true, error: null, errAt: null, polled: false, seenAt: T0 - 120000 } });
  assert.equal(aoBarText(PUI.statusHtml(EXEC, eff(ALLOWED), { bar: bar(seen) }), "paper-bot"), "Paper Bot status: read on POSITIONS only, until TRADE opens · this read seen at 14:58 UTC");
  assert.ok(!/read at/.test(aoBarText(PUI.statusHtml(EXEC, eff(ALLOWED), { bar: bar(seen) }), "paper-bot")));
  assert.equal(aoBarText(PUI.statusHtml(EXEC, eff(ALLOWED), { bar: bar(AO({ pb: { ...failed.pb, polled: false } })) }), "paper-bot"), ALL);
  assert.equal(aoBarText(PUI.statusHtml(EXEC, eff(ALLOWED), { bar: bar(AO({ pb: { data: true, error: null, errAt: null, polled: true } })) }), "paper-bot"), null);
  assert.equal(PUI.aoPbModel({ data: false, polled: false }).text, "");                               // nothing read: nothing said
  assert.equal(PUI.aoPbRowLine({ aoBar: notPolled }), "");                                            // not last known: the Paper Auto row is unchanged
  const aged = AO({ pb: { data: true, error: null, errAt: null, okAt: T0 - 46000 } });
  assert.equal(aoBarText(PUI.statusHtml(EXEC, eff(ALLOWED), { bar: bar(aged) }), "paper-bot"), null);   // only a failed read is last known: time alone never adds a line
  const fresh = PUI.statusHtml(EXEC, eff(ALLOWED), { bar: bar(AO()) });
  assert.ok(!fresh.includes('data-ao-bar="paper-bot"') && !fresh.includes("last known"));
  const held = PUI.statusHtml(EXEC, eff(ALLOWED), { bar: bar(AO({ pb: failed.pb, preempting: true })) });
  assert.ok(!held.includes('data-ao-bar="paper-bot"'));                                             // J-04 holds the reads on purpose and the bar says so: the line waits
  assert.equal(PUI.aoPbModel({ data: false, error: "Paper bot status unavailable (x)." }).lastKnown, false);   // nothing read yet: nothing is called last known
  assert.deepEqual(PUI.aoPbModel({ data: true, error: null, errAt: null, okAt: 0 }), { lastKnown: false, text: "" });   // an old read that did not fail
  const ctl = PUI.controlsHtml({ ...EXEC, mode: "PAPER_AUTO" }, eff(ALLOWED), { auto: true, pause: true, stop: true }, null, { aoBar: failed });
  assert.ok(text(ctl).includes("Automatic paper entries enabled. Paper Bot status: last known · read failed at 14:59 UTC"), text(ctl));
  assert.ok(!text(PUI.controlsHtml(EXEC, eff(ALLOWED), {}, null, { aoBar: AO() })).includes("last known"));
});

test("AO-5 a Risk Controls panel that never mounted reads RISK STATUS NOT LOADED YET and 'Risk status not read on this page; it is read when TRADE opens.' (Final Review m2a3 L-4); a mounted panel, a failed read, a last-known state or no module keep today's words", () => {
  const NOT_READ = "Risk status not read on this page; it is read when TRADE opens.";
  const rcNever = { loading: false, uncertain: true, pending: {}, error: null, outcomes: {}, lastGoodAt: null };
  const e = PUI.effectiveSafety(null, rcNever);
  const prev = globalThis.RiskControls;
  try {
    globalThis.RiskControls = { state: { el: null }, status: () => rcNever };
    assert.equal(PUI.systemModel(EXEC, e).text, "RISK STATUS NOT LOADED YET");
    assert.equal(PUI.systemModel(EXEC, e).level, "UNCERTAIN");                                       // the level (colour, priority) is unchanged
    assert.equal(PUI.automationTrading(e), `UNKNOWN · ${NOT_READ}`);
    assert.equal(PUI.controlsModel(EXEC, e, {}, {}).trading.text, NOT_READ);
    const st = text(PUI.statusHtml(EXEC, e, { sysOpen: true, bar: PUI.barModel({ rc: rcNever }) }));
    assert.ok(st.includes("RISK STATUS NOT LOADED YET") && st.includes(`Safety gate: ${NOT_READ}`) && !/RISK STATUS UNCERTAIN|Could not confirm/.test(st), st);
    assert.equal(PUI.aoRiskMeta(e).daily, "");                                                       // no daily-loss line for a page that read nothing
    globalThis.RiskControls.state.el = {};                                                          // mounted: a read failed or aged
    assert.equal(PUI.systemModel(EXEC, e).text, "RISK STATUS UNCERTAIN");
    globalThis.RiskControls.state.el = null;
    assert.equal(PUI.systemModel(EXEC, PUI.effectiveSafety(null, { ...rcNever, error: "Risk controls unavailable (HTTP 500)." })).text, "RISK STATUS UNCERTAIN");
    assert.equal(PUI.systemModel(EXEC, PUI.effectiveSafety(ALLOWED, { ...rcNever, lastGoodAt: T0 })).text, "RISK STATUS UNCERTAIN");
    assert.equal(PUI.systemModel(EXEC, PUI.effectiveSafety(null, { ...rcNever, loading: true })).text, "SYSTEM —");   // the first read on its way
  } finally {
    if (prev === undefined) delete globalThis.RiskControls; else globalThis.RiskControls = prev;
  }
  assert.equal(PUI.systemModel(EXEC, e).text, "RISK STATUS UNCERTAIN");                             // no module (this Node process): the pinned words
  assert.equal(PUI.automationTrading(PUI.effectiveSafety(null, null)), "UNKNOWN · Could not confirm the current state.");
});

test("AO-5 the Risk card: daily-loss progress against its limit, the limit reached, unavailable data named, never 0 for a missing number; stop and pause metadata; below the three control rows; current only while the full risk read itself is fresh (the matrix test below covers the other rows)", () => {
  const meta = (sv, rc) => { const r = rc === undefined ? RC() : rc; return PUI.aoRiskMeta(eff(sv, r), r, T0); };
  assert.deepEqual(meta(ALLOWED), { daily: "Daily loss 0.42% of the 3.00% limit", meter: { value: "0.42", max: "3.00" }, kill: "", pause: "" });
  assert.equal(meta(DAILY).daily, "Daily loss limit reached (limit 3.00%) since 14:05 UTC · now 3.10%");      // no trigger value in the payload: none shown
  assert.deepEqual(meta(DAILY).meter, { value: "3.00", max: "3.00" });
  // a latched halt whose loss has since come back (the harness world): the loss that reached the limit, then today's loss, never "reached: 0.00%"
  const latched = view({ state: "HALTED", daily_loss: { status: "TRIGGERED", daily_loss_pct: "0.00", threshold_pct: "3.0", triggered_loss_pct: "6.00", latched: true, triggered_at: "2026-11-13T09:09:55+00:00" } });
  assert.equal(meta(latched).daily, "Daily loss limit reached at 6.00% (limit 3.00%) since 09:09 UTC · now 0.00%");
  assert.equal(meta(view({ daily_loss: { status: "TRIGGERED", threshold_pct: "3.00", triggered_loss_pct: "3.20" } })).daily, "Daily loss limit reached at 3.20% (limit 3.00%)");   // no current value: none shown
  assert.equal(meta(view({ daily_loss: { status: "UNAVAILABLE", code: "BASELINE_MISSING" } })).daily, "Daily loss unavailable (baseline missing)");
  assert.equal(meta(view({ daily_loss: { status: "OK", threshold_pct: "3.00" } })).daily, "Daily loss unavailable");   // no number: never 0
  assert.equal(meta(view({ daily_loss: { status: "OK", daily_loss_pct: "0.00", threshold_pct: "3.00" } })).daily, "Daily loss 0.00% of the 3.00% limit");   // a real 0 is shown
  assert.equal(meta(view({ daily_loss: {} })).daily, "");
  assert.equal(meta(PAUSED).pause, "New automatic entries paused since 13:50 UTC · by dashboard");
  assert.equal(meta(ALLOWED, RC({ uncertain: true })).daily, "Daily loss: unknown while the risk status is uncertain.");
  assert.deepEqual(meta(null, RC({ loading: true, uncertain: true, lastGoodAt: null })), { daily: "", meter: null, kill: "", pause: "" });   // checking: nothing at all
  const card = PUI.cardsHtml({ exec: EXEC, safety: eff(DAILY), card: null, position: null, dom: {}, symbol: "NVDA", limits: null, avail: { auto: true, pause: true, stop: true }, confirm: null, rc: RC() });
  assert.ok(card.indexOf("data-ao-risk") > card.indexOf('data-pui-row="stop"') && card.indexOf("data-ao-risk") < card.indexOf('data-pui-fold="risk"'));
  assert.match(card, /<meter class="ao-meter" min="0" max="3\.00" value="3\.00" aria-label="Daily loss toward the limit"><\/meter>/);
  const killed = PUI.cardsHtml({ exec: EXEC, safety: eff(KILLED), card: null, position: null, dom: {}, symbol: "NVDA", limits: null, avail: { auto: true, clear: true }, confirm: null, rc: RC() });
  assert.match(text(killed), /Emergency Stop active since (2026-11-13 )?14:02 UTC · set by dashboard · operator stop/);   // the card's clock: today's date
});

// Final Review m2a4 FR4-M1, Step 0 D: the source matrix (design section 6, item 27). Each case builds RiskControls.status() the way risk_controls.js does
// (stale() :86, latchFresh() :89, uncertain() :90, overlayOn() :95, status() :108-116) and the view through the shell's real effectiveSafety, then
// calls AO's real models. A field is current only while its own source read is fresh
test("AO-5 source matrix (FR4-M1): the Risk card's daily loss, meter, pause and kill parts, the bar's stop line and the failed-read note's SYSTEM scope, per full-read and latch state", () => {
  const STALE = 65000;                                                                              // risk_controls.js STALE_MS (pinned below)
  const KV = view({ state: "HALTED", state_label: "New entries stopped", allowed_new_entry: false, reason_text: "Emergency stop active",
                    kill_switch: { active: true, activated_at: "2026-11-13T14:02:00+00:00", activated_by: "dashboard", reason: "operator stop" },
                    no_new_entries: { active: true, activated_at: "2026-11-13T13:50:00+00:00", activated_by: "dashboard" } });    // a view that shows the kill
  const PV = view({ no_new_entries: { active: true, activated_at: "2026-11-13T13:50:00+00:00", activated_by: "dashboard" } });   // a view that does not
  const LATCH = (age) => ({ active: true, at: T0 - age, activated_at: "2026-11-13T14:58:00+00:00" });   // a counted latch read's state.latchKill (:186)
  // risk_controls.js's own rules over its state, as status() reports them
  const status = ({ data, lastGoodAt, error = null, latchKill = null, now = T0, outcomes = {} }) => {
    const stale = !data || !!error || lastGoodAt == null || now - lastGoodAt > STALE;           // readOk is false exactly while error is set (:165-166)
    const latchFresh = !!latchKill && now - latchKill.at <= STALE;
    const killShown = !!data && !!data.kill_switch && data.kill_switch.active === true;
    return RC({ uncertain: stale && !latchFresh, error, lastGoodAt, latchKill, latchShown: latchFresh && !killShown, now, outcomes });
  };
  const row = (st) => {
    const rc = status(st), sv = PUI.effectiveSafety(st.data, rc);
    const m = PUI.aoRiskMeta(sv, rc, T0);
    const barHtml = PUI.statusHtml(EXEC, sv, { bar: PUI.barModel({ rc, killShown: !!(sv.kill_switch && sv.kill_switch.active === true), ao: AO({ rc: RCIN(rc) }) }) });
    return { rc, sv, m, bar: aoBarText(barHtml, "stop-active") };
  };
  const LK = " · last known, not confirmed by a current full risk read";
  const CUR = { daily: "Daily loss 0.42% of the 3.00% limit", meter: { value: "0.42", max: "3.00" }, pause: "New automatic entries paused since 13:50 UTC · by dashboard" };
  const OLD = { daily: CUR.daily + LK, meter: null, pause: CUR.pause + LK };
  const FRESH = T0 - 20000, OLDREAD = T0 - 3 * 3600000;

  // R1 (negative control) full read fresh, no latch, no kill: everything current, the meter shown
  let r = row({ data: PV, lastGoodAt: FRESH });
  assert.deepEqual(r.m, { ...CUR, kill: "" }, "R1");
  assert.equal(r.bar, null, "R1 bar");
  // R2 (negative control) full read fresh, no latch, the view shows the kill: its own since, actor and reason
  r = row({ data: KV, lastGoodAt: FRESH });
  assert.deepEqual(r.m, { ...CUR, kill: "Emergency Stop active since 14:02 UTC · set by dashboard · operator stop" }, "R2");
  assert.equal(r.bar, "Emergency Stop active since 14:02 UTC · set by dashboard", "R2 bar");
  // R3 full read fresh and a fresh latch, the view shows the kill (no overlay): the fresh view's own parts
  r = row({ data: KV, lastGoodAt: FRESH, latchKill: LATCH(5000) });
  assert.ok(r.rc.uncertain === false && r.rc.latchShown === false && r.sv.latch === undefined, "R3 shape");
  assert.deepEqual(r.m, { ...CUR, kill: "Emergency Stop active since 14:02 UTC · set by dashboard · operator stop" }, "R3");
  // R4 full read fresh, then a fresh latch over a view without the kill (the overlay): the kill from the latch alone, the daily loss and pause still current
  r = row({ data: PV, lastGoodAt: FRESH, latchKill: LATCH(5000) });
  assert.ok(r.sv.latch === true, "R4 shape");
  assert.deepEqual(r.m, { ...CUR, kill: "Emergency Stop active since 14:58 UTC" }, "R4");
  assert.equal(r.bar, "Emergency Stop active since 14:58 UTC", "R4 bar");
  // R5 (FR3-M1) full read 3 h old, a fresh latch over a view without the kill: last known, no time, no meter; the kill from the latch
  r = row({ data: PV, lastGoodAt: OLDREAD, latchKill: LATCH(5000) });
  assert.ok(r.rc.uncertain === false && r.sv.latch === true, "R5 shape");
  assert.deepEqual(r.m, { ...OLD, kill: "Emergency Stop active since 14:58 UTC" }, "R5");
  // R6 (FR4-M1) full read 3 h old, a fresh latch, and the stale view itself shows the kill: no overlay, no latch flag, and still nothing current from the view
  r = row({ data: KV, lastGoodAt: OLDREAD, latchKill: LATCH(5000) });
  assert.ok(r.rc.uncertain === false && r.rc.latchShown === false && r.sv.latch === undefined && r.sv.uncertain === false, "R6 shape (the m2a4 miss)");
  assert.deepEqual(r.m, { ...OLD, kill: "Emergency Stop active since 14:58 UTC" }, "R6");        // the latch's own activated_at; no actor, no reason
  assert.equal(r.bar, "Emergency Stop active since 14:58 UTC", "R6 bar");
  // R6b the same with the latch read carrying no activated_at: the kill alone, never the stale view's time
  r = row({ data: KV, lastGoodAt: OLDREAD, latchKill: { ...LATCH(5000), activated_at: null } });
  assert.equal(r.m.kill, "Emergency Stop active", "R6b");
  // R7 full read 3 h old, no latch: uncertain; R8 the latch expired: uncertain again
  for (const [name, latchKill] of [["R7", null], ["R8", LATCH(STALE + 1000)]]) {
    r = row({ data: KV, lastGoodAt: OLDREAD, latchKill });
    assert.deepEqual(r.m, { daily: "Daily loss: unknown while the risk status is uncertain.", meter: null, kill: "", pause: "" }, name);
    assert.equal(r.bar, null, `${name} bar`);
  }
  // R9 the last full read failed (error set, lastGoodAt only 20 s old): stale (readOk false); with a fresh latch, as R6
  r = row({ data: KV, lastGoodAt: FRESH, error: "Risk controls unavailable (HTTP 500)." });
  assert.equal(r.m.daily, "Daily loss: unknown while the risk status is uncertain.", "R9");
  r = row({ data: KV, lastGoodAt: FRESH, error: "Risk controls unavailable (HTTP 500).", latchKill: LATCH(5000) });
  assert.deepEqual(r.m, { ...OLD, kill: "Emergency Stop active since 14:58 UTC" }, "R9 latch");
  // R10 no full read ever on this page, a fresh latch: the overlay over nothing; no view lines at all
  r = row({ data: null, lastGoodAt: null, latchKill: LATCH(5000) });
  assert.deepEqual(r.m, { daily: "", meter: null, kill: "Emergency Stop active since 14:58 UTC", pause: "" }, "R10");
  // R11 a POST body replaced the view (applyView(res.view, false): state.data moves, lastGoodAt does not, risk_controls.js:258, :284). With a fresh
  // lastGoodAt it is current; with an old one it is last known, and no time is claimed (the body is newer than lastGoodAt: m2a4 L-1)
  assert.deepEqual(row({ data: KV, lastGoodAt: FRESH }).m.daily, CUR.daily, "R11a");
  r = row({ data: KV, lastGoodAt: OLDREAD, latchKill: LATCH(3000) });
  assert.ok(r.m.daily === CUR.daily + LK && !/\d\d:\d\d UTC/.test(r.m.daily.slice(CUR.daily.length)), "R11b: no time after the last-known mark");
  // R12 the latest counted latch read said "not saved" (latchKill null, :190) over a stale view: uncertain
  assert.equal(row({ data: KV, lastGoodAt: OLDREAD, latchKill: null }).m.kill, "", "R12");

  // transitions
  // T1 latch, then a full read that shows the kill (lastGoodAt now; applyView keeps the latch, :137): R6 -> R3
  assert.equal(row({ data: KV, lastGoodAt: OLDREAD, latchKill: LATCH(5000) }).m.meter, null, "T1 before");
  assert.deepEqual(row({ data: KV, lastGoodAt: T0, latchKill: LATCH(5000) }).m.meter, CUR.meter, "T1 after");
  // T2 latch, then a full read that shows the stop cleared (applyView drops the latch, :137): R5 -> R1
  assert.equal(row({ data: PV, lastGoodAt: T0, latchKill: null }).m.kill, "", "T2 after");
  // T3 a full read, then a latch: R1 -> R4 (the daily loss stays current: the latch did not age it)
  assert.deepEqual(row({ data: PV, lastGoodAt: FRESH, latchKill: LATCH(1000) }).m.meter, CUR.meter, "T3");
  // T4 the latch ages past STALE_MS with no newer full read: R6 -> R8
  assert.equal(row({ data: KV, lastGoodAt: OLDREAD, latchKill: LATCH(STALE - 1000) }).m.kill, "Emergency Stop active since 14:58 UTC", "T4 before");
  assert.equal(row({ data: KV, lastGoodAt: OLDREAD, latchKill: LATCH(STALE + 1) }).m.kill, "", "T4 after");
  // T5 the full read ages past STALE_MS with no latch: R2 -> R7
  assert.equal(row({ data: KV, lastGoodAt: T0 - STALE }).m.meter !== null, true, "T5 before (65 s: still fresh, as stale() :86)");
  assert.equal(row({ data: KV, lastGoodAt: T0 - STALE - 1 }).m.kill, "", "T5 after");
  // T6 a second Stop press while the latch holds the kill (stopFlow :275-276: outcomes.stop PENDING): the bar and card stop lines wait; the daily
  // loss and pause keep their own freshness
  r = row({ data: KV, lastGoodAt: OLDREAD, latchKill: LATCH(5000), outcomes: { stop: { result: "PENDING", at: T0 } } });
  assert.deepEqual(r.m, { ...OLD, kill: "" }, "T6");
  assert.equal(r.bar, null, "T6 bar");

  // the failed Paper Bot read's note: under a fresh HALTED gate it leaves the SYSTEM segment out; under the latch alone the gate line is the stale view's, so
  // SYSTEM is named whole
  const failed = AO({ pb: { data: true, error: "Paper bot status unavailable (HTTP 503).", errAt: T0 - 60000 } });
  const note = (st) => { const rc = status(st); return aoBarText(PUI.statusHtml(EXEC, PUI.effectiveSafety(st.data, rc), { bar: PUI.barModel({ ao: { ...failed, rc: RCIN(rc) } }) }), "paper-bot"); };
  assert.ok(note({ data: KV, lastGoodAt: FRESH }).endsWith("· PAPER, MARKET, AUTO and the SYSTEM details other than the safety gate show the last read"), "note R2");
  assert.ok(note({ data: KV, lastGoodAt: OLDREAD, latchKill: LATCH(5000) }).endsWith("· PAPER, MARKET, SYSTEM and AUTO show the last read"), "note R6");
  assert.ok(note({ data: PV, lastGoodAt: OLDREAD, latchKill: LATCH(5000) }).endsWith("· PAPER, MARKET, SYSTEM and AUTO show the last read"), "note R5");

  // aoRiskFullFresh itself, against the module's constant
  const src = require("node:fs").readFileSync(require("node:path").join(__dirname, "..", "..", "frontend", "risk_controls.js"), "utf8");
  assert.match(src, /const STALE_MS = 65000;/);                                                     // the mirrored 65 s
  assert.match(src, /function stale\(\) \{ return !state\.data \|\| !state\.readOk \|\| state\.lastGoodAt == null \|\| now\(\) - state\.lastGoodAt > STALE_MS; \}/);
  assert.match(src, /if \(good\) \{ state\.readOk = true; state\.lastGoodAt = now\(\); state\.error = null;/);   // error null exactly while readOk
  assert.equal(PUI.aoRiskFullFresh(RC({ lastGoodAt: T0 - STALE })), true);
  assert.equal(PUI.aoRiskFullFresh(RC({ lastGoodAt: T0 - STALE - 1 })), false);
  assert.equal(PUI.aoRiskFullFresh(RC({ error: "x" })), false);
  assert.equal(PUI.aoRiskFullFresh(RC({ lastGoodAt: null })), false);
  assert.equal(PUI.aoRiskFullFresh(null), false);
  assert.equal(PUI.aoRiskFullFresh({ lastGoodAt: T0 - 1000, error: null }, T0), true);             // no now in the input: the caller's clock
});

test("AO-5 a reason beside every disabled Risk card control (Paper Auto, Pause / Resume, Clear) with aria-describedby; none beside an enabled control; Emergency Stop is never disabled", () => {
  const why = (h) => Object.fromEntries([...h.matchAll(/data-ao-why="([a-z]+)">([^<]*)</g)].map((m) => [m[1], m[2]]));
  const legacy = (over) => ({ aoLegacy: Object.assign({ pending: {}, pbBusy: false, riskPanel: true, botPanel: true }, over || {}), aoRc: RC() });   // a fresh full read
  const ctl = (exec, sv, avail, opts) => PUI.controlsHtml(exec || EXEC, sv, avail, null, opts || legacy());
  assert.deepEqual(why(ctl(null, eff(ALLOWED), { auto: true, pause: true, resume: true, stop: true, clear: true })), {});
  const stopping = ctl(null, eff(ALLOWED), { auto: true, pause: false, stop: true }, legacy({ pending: { stop: true } }));
  assert.deepEqual(why(stopping), { trading: "Available again once the Emergency Stop request has finished." });
  // the reason is a .pui-sub line: shown in the default layout, folded away with the card's other sub-lines in the View details strip (an existing rule),
  // where the button's title and aria-describedby still carry it
  assert.match(stopping, /data-pui="pause" disabled aria-describedby="ao-why-trading" title="Available again once the Emergency Stop request has finished\.">Pause New Trades<\/button><span class="pui-sub ao-ctl-why" id="ao-why-trading" data-ao-why="trading">/);
  // Final Review m2a3 L-7: the row's own pending request (Pause / Resume are one row) is named as its own; another row's as another's
  assert.deepEqual(why(ctl(null, eff(PAUSED), { auto: true, resume: false, stop: true }, legacy({ pending: { pause: true } }))), { trading: "The request from this control is still being sent." });
  assert.deepEqual(why(ctl(null, eff(PAUSED), { auto: true, resume: false, stop: true }, legacy({ pending: { clear: true } }))), { trading: "Another risk control request is still being sent." });
  assert.deepEqual(why(ctl(null, eff(KILLED), { auto: true, pause: true, clear: false }, legacy({ pending: { clear: true } }))), { stop: "The request from this control is still being sent." });
  assert.deepEqual(why(ctl(null, eff(KILLED), { auto: true, pause: true, clear: false }, legacy({ pending: { resume: true } }))), { stop: "Another risk control request is still being sent." });
  // Resume under a server UNKNOWN gets the specific reason, as Clear does
  const unknownPaused = view({ state: "UNKNOWN", state_label: "Risk status unknown", allowed_new_entry: false, no_new_entries: { active: true } });
  assert.equal(PUI.controlsModel(EXEC, eff(unknownPaused), {}, {}).trading.action, "resume");
  assert.deepEqual(why(ctl(null, eff(unknownPaused), { auto: true, resume: false, stop: true })), { trading: "Resume needs a risk status the server can read; it reports the status as unknown." });
  assert.deepEqual(why(ctl(null, eff(view({ state: "UNKNOWN", state_label: "Risk status unknown" })), { auto: true, pause: false, stop: true })), { trading: "The Risk Controls panel does not offer this action right now." });   // Pause: not the Resume reason
  assert.deepEqual(why(ctl(null, eff(null, RC({ loading: true, uncertain: true, lastGoodAt: null })), { auto: true, pause: false, stop: true })), { trading: "Checking risk controls…" });
  assert.deepEqual(why(ctl(null, eff(ALLOWED), { auto: true, pause: false, stop: true }, legacy({ riskPanel: false }))), { trading: "The Risk Controls panel has not loaded yet." });
  assert.deepEqual(why(ctl(null, eff(UNKNOWN_KILL), { auto: true, pause: true, clear: false })), { stop: "Clear needs a risk status the server can read; it reports the status as unknown." });
  // Final Review m2a5 L-1 (Appendix A.3): certain through the latch alone (a fresh latch over a stale view that shows the kill in a server UNKNOWN), the
  // UNKNOWN is the last full read's: the past tense; a fresh full read keeps the present
  const latchOnly = RC({ lastGoodAt: T0 - 3 * 3600000, latchKill: { active: true, at: T0 - 5000, activated_at: "2026-11-13T14:58:00+00:00" } });
  const sv6 = PUI.effectiveSafety(UNKNOWN_KILL, latchOnly);
  assert.ok(sv6.uncertain === false && sv6.state === "UNKNOWN", "R6 with an UNKNOWN view");
  const past = { auto: true, pause: true, clear: false };
  assert.deepEqual(why(ctl(null, sv6, past, { ...legacy(), aoRc: latchOnly })), { stop: "Clear needs a risk status the server can read; the last full risk read reported the status as unknown." });
  assert.deepEqual(why(ctl(null, eff(UNKNOWN_KILL), past, { ...legacy(), aoRc: null })), { stop: "Clear needs a risk status the server can read; the last full risk read reported the status as unknown." });   // no status: not proven fresh
  assert.deepEqual(why(ctl(null, eff(KILLED), { auto: true, clear: false }, legacy({ pending: { stop: true } }))), { stop: "Available again once the Emergency Stop request has finished." });
  const pending = PUI.controlsHtml(EXEC, eff(ALLOWED), { auto: true, pause: true, stop: true }, null, { autoPending: { kind: "enable", since: T0 }, ...legacy() });
  assert.ok(!/data-pui="auto-(on|off)"/.test(pending) && !pending.includes('data-ao-why="auto"'));   // a Paper Auto change being read back shows no button at all (autoModel): nothing disabled to explain
  assert.equal(PUI.aoControlWhy(eff(ALLOWED), { autoPending: {}, aoLegacy: null }).auto, "Waiting for the Paper Auto status after the last change.");
  assert.deepEqual(why(ctl(null, eff(ALLOWED), { auto: false, pause: true, stop: true }, legacy({ pbBusy: true }))), { auto: "A Paper Auto request is still being sent." });
  assert.deepEqual(why(ctl(null, eff(ALLOWED), { auto: false, pause: true, stop: true }, legacy({ botPanel: false }))), { auto: "The Paper Bot panel has not loaded yet." });
  assert.deepEqual(why(ctl(null, eff(ALLOWED), { auto: false, pause: true, stop: true }, { aoLegacy: null })), { auto: "The Paper Bot panel does not offer this action right now." });   // no page state (Node)
  const noStop = ctl(null, eff(ALLOWED), { auto: true, pause: true, stop: false });
  assert.match(noStop, /data-pui="stop">Emergency Stop<\/button>/);                                 // Emergency Stop is never disabled, whatever the legacy button says
  assert.ok(!noStop.includes('data-ao-why="stop"'));
  for (const h of [stopping, noStop]) for (const m of h.matchAll(/aria-describedby="([^"]+)"/g)) assert.ok(h.includes(`id="${m[1]}"`), m[1]);
});

test("AO-5 the bar keeps its contracts with AO inputs: four [data-pui-seg], buttons SYSTEM and the Emergency Stop only, AO items as data-ao-bar spans, none of the words the harness forbids in the bar", () => {
  const ao = AO({ act: W("STOPPED", "Not running"), conn: { okAt: T0 - 1000 }, pb: { data: true, error: "Paper bot status unavailable (HTTP 503).", errAt: T0, okAt: T0 - 90000 } });
  for (const sv of [eff(ALLOWED), eff(KILLED), eff(PAUSED), eff(DAILY), eff(null, RC({ uncertain: true, lastGoodAt: null })), eff(ALLOWED, RC({ uncertain: true }))]) {
    const h = PUI.statusHtml({ ...EXEC, mode: "PAPER_AUTO" }, sv, { bar: bar(ao) });
    assert.deepEqual(segAttr(h), ["paper", "market", "system", "auto"]);
    assert.deepEqual(buttonsOf(h), ["system", "stop-bar"]);
    assert.match(h, STOP_BUTTON);
    const items = [...h.matchAll(/data-ao-bar="[a-z-]+"[^>]*>([^<]*)</g)].map((m) => m[1]).join(" | ");
    assert.doesNotMatch(items, /ACCOUNT|TRADING ALLOWED|NEW TRADES PAUSED|NEW AUTOMATIC ENTRIES PAUSED|SYSTEM HEALTHY|NEW (AUTOMATIC )?ENTRIES STOPPED|SYSTEM STOPPED|Trading stopped/);
  }
});

test("AO-1 a bar message (J-04's outcome lines and fallback, AO's own lines, the paused and partial notes) starts a line of its own after the tagline, so it never shares the Emergency Stop's line and never moves it; no message, no break; the banner as before", () => {
  const BREAK = '<span class="ao-bar-break" aria-hidden="true"></span>';
  const breaks = (h) => h.split(BREAK).length - 1;
  const firstMsg = (h) => h.search(/<span class="pui-bar-msg|<div class="pui-banner" data-pui-bar-fallback/);
  assert.equal(breaks(PUI.statusHtml(EXEC, eff(ALLOWED), { bar: bar(AO()) })), 0);                                  // nothing to say: the bar as it was
  assert.equal(breaks(PUI.statusHtml(EXEC, eff(ALLOWED), { bar: PUI.barModel({}) })), 0);                           // no AO inputs either
  const failed = AO({ pb: { data: true, error: "Paper bot status unavailable (HTTP 503).", errAt: T0 } });
  const cases = {
    "AO's stop line": PUI.statusHtml(EXEC, eff(KILLED), { bar: bar(AO()) }),
    "a failed Paper Bot read": PUI.statusHtml(EXEC, eff(ALLOWED), { bar: bar(failed) }),
    "J-04 confirmed, then AO's since and by": PUI.statusHtml(EXEC, eff(KILLED), { bar: PUI.barModel({ rc: RC({ outcomes: { stop: { result: "CONFIRMED" } } }), killShown: true, ao: AO() }) }),
    "J-04 sending": PUI.statusHtml(EXEC, eff(ALLOWED), { bar: PUI.barModel({ rc: RC({ outcomes: { stop: { result: "PENDING", at: T0 } } }), now: T0, ao: AO() }) }),
    "J-04 NOT confirmed (fallback)": PUI.statusHtml(EXEC, eff(ALLOWED), { bar: PUI.barModel({ rc: RC({ outcomes: { stop: { result: "NOT_CONFIRMED", errored: true } } }), ao: AO() }) }),
    "J-04 paused": PUI.statusHtml(EXEC, eff(ALLOWED), { bar: PUI.barModel({ rc: RC({ preempting: true }), ao: AO() }) }),
    "part of the page": PUI.statusHtml(EXEC, eff(ALLOWED), { bar: PUI.barModel({ tabsDead: true, ao: AO() }) }),
    "no AO inputs, J-04 sending": PUI.statusHtml(EXEC, eff(ALLOWED), { bar: PUI.barModel({ rc: RC({ outcomes: { stop: { result: "PENDING", at: T0 } } }), now: T0 }) }),
  };
  for (const [name, h] of Object.entries(cases)) {
    assert.equal(breaks(h), 1, name);
    const at = h.indexOf(BREAK);
    assert.ok(at > h.indexOf("data-pui-tagline") && firstMsg(h) === at + BREAK.length, name);                       // right after the tagline, right before the first message
    assert.ok(h.indexOf('data-pui="stop-bar"') < h.indexOf("data-pui-tagline"), name);                               // the Stop stays on the line before
    assert.match(h, STOP_BUTTON, name);
  }
  assert.ok(text(cases["J-04 confirmed, then AO's since and by"]).includes("Emergency Stop active since 14:02 UTC · set by dashboard"));   // the two still read as one line
  // Final Review m2a3 L-5: with the bar's Stop confirmation open, AO's own lines come after it, so their arrival never moves "Confirm Emergency Stop";
  // J-04's lines stay before it, where main has them
  // (no break element of AO's own before the confirmation either: an empty flex line would add the bar's row gap above it)
  for (const [name, sv, extra] of [["a failed Paper Bot read", eff(ALLOWED), {}], ["part of the page, then AO's line", eff(ALLOWED), { tabsDead: true }]]) {
    const h = PUI.statusHtml(EXEC, sv, { bar: PUI.barModel({ confirm: true, ao: failed, ...extra }) });
    const conf = h.indexOf('data-pui="stop-bar-confirm"');
    assert.ok(conf > 0 && h.indexOf('data-ao-bar="paper-bot"') > conf && breaks(h) === (extra.tabsDead ? 1 : 0), name);
    if (extra.tabsDead) assert.ok(h.indexOf(BREAK) < h.indexOf("data-pui-bar-partial") && h.indexOf("data-pui-bar-partial") < h.indexOf('data-pui-confirm="stop-bar"'), name);   // main's line keeps its place
    const without = PUI.statusHtml(EXEC, sv, { bar: PUI.barModel({ confirm: true, ao: AO(), ...extra }) });   // the same inputs, the Paper Bot read fresh
    assert.ok(!without.includes('data-ao-bar="paper-bot"'), name);
    assert.equal(h.slice(0, conf), without.slice(0, without.indexOf('data-pui="stop-bar-confirm"')), name);   // everything up to the button is the same with or without AO's line
  }
  const stopOpen = PUI.statusHtml(EXEC, eff(KILLED), { bar: PUI.barModel({ confirm: true, ao: AO() }) });
  assert.ok(stopOpen.indexOf('data-ao-bar="stop-active"') > stopOpen.indexOf('data-pui="stop-bar-confirm"') && breaks(stopOpen) === 0, "AO's stop line");
  // the confirmation closed: AO's line alone still starts a line of its own, after one break
  const closed = PUI.statusHtml(EXEC, eff(ALLOWED), { bar: PUI.barModel({ ao: failed }) });
  assert.ok(breaks(closed) === 1 && firstMsg(closed) === closed.indexOf(BREAK) + BREAK.length);
  const banner = PUI.statusHtml(EXEC, eff(KILLED), { bar: PUI.barModel({ scriptsMissing: true, ao: AO() }) });
  assert.equal(breaks(banner), 0);                                                                                   // the banner is a full-width block of its own, as before
  const css = require("node:fs").readFileSync(require("node:path").join(__dirname, "..", "..", "frontend", "product_ui.css"), "utf8");
  assert.match(css, /\n\.ao-bar-break \{ flex-basis: 100%; \}/);                                                     // a whole flex line of the bar, no content, nothing else
});

test("AO-5 the Emergency Stop renders even when the AO part fails: throwing or malformed AO inputs and a throwing view field leave the bar with its Stop (requirement 3)", () => {
  const boom = { get tv() { throw new Error("tv"); } };
  const inputs = [boom, "garbage", 42, [], { tv: 7, act: "x", conn: [], pb: { data: true, error: {}, errAt: "x", okAt: {} }, now: "soon" },
                  { tv: { active: { toString() { throw new Error("symbol"); } }, visible: true, connState: "connected" } },
                  { act: { get worker() { throw new Error("worker"); } }, conn: { okAt: T0 } }, { pb: { get data() { throw new Error("pb"); } } }];
  for (const ao of inputs) {
    for (const sv of [eff(ALLOWED), eff(KILLED), eff(null, null)]) {
      const h = PUI.statusHtml(EXEC, sv, { bar: PUI.barModel({ ao }) });
      assert.match(h, STOP_BUTTON);
    }
  }
  const trap = { ...KILLED, kill_switch: { active: true, get activated_at() { throw new Error("activated_at"); } } };
  assert.match(PUI.statusHtml(EXEC, PUI.effectiveSafety(trap, RC()), { bar: PUI.barModel({ ao: AO() }) }), STOP_BUTTON);
  assert.deepEqual(PUI.aoBarModel({ ao: boom }, EXEC, eff(ALLOWED), null), { feed: null, engine: null, stop: "", pb: "", pbLastKnown: false, sysLastKnown: false });
  assert.deepEqual(PUI.aoRiskMeta(trap, RC(), T0), { daily: "", meter: null, kill: "", pause: "" });   // a fresh read reads the throwing field: the neutral result
  assert.doesNotThrow(() => PUI.aoRiskMeta(trap));                                                  // no status: the view's own kill fields are not read at all
  assert.doesNotThrow(() => PUI.cardsHtml({ exec: EXEC, safety: PUI.effectiveSafety(trap, RC()), card: null, position: null, dom: {}, symbol: "NVDA", limits: null, avail: {}, confirm: null, rc: RC() }));
  assert.equal(PUI.aoBarInputs(), null);                                                            // no page in this process: no throw
  assert.equal(PUI.aoPbRowLine({ aoBar: { get pb() { throw new Error("pb"); } } }), "");
  assert.deepEqual(PUI.aoControlWhy(eff(ALLOWED), { get aoLegacy() { throw new Error("legacy"); } }), { auto: "", trading: "", stop: "" });
  // the never-mounted check on the SYSTEM segment's path: a Risk Controls module that throws when read leaves today's words and the Stop
  const rcNever = { loading: false, uncertain: true, pending: {}, error: null, outcomes: {}, lastGoodAt: null };
  const prev = globalThis.RiskControls;
  try {
    globalThis.RiskControls = { get state() { throw new Error("state"); }, status: () => rcNever };
    const e = PUI.effectiveSafety(null, rcNever);
    assert.equal(PUI.aoRiskNotLoaded(e), false);
    assert.equal(PUI.systemModel(EXEC, e).text, "RISK STATUS UNCERTAIN");
    assert.match(PUI.statusHtml(EXEC, e, { sysOpen: true, bar: PUI.barModel({ rc: rcNever, ao: AO() }) }), STOP_BUTTON);
  } finally {
    if (prev === undefined) delete globalThis.RiskControls; else globalThis.RiskControls = prev;
  }
});

test("AO-5 XSS: hostile server and page strings (kill and pause actors and reasons, worker label and text, preflight, supervisor error, the ticker, a Paper Bot error) render escaped", () => {
  const H = `<img src=x onerror="alert(1)">'&`;
  const sv = view({ state: "HALTED", state_label: H, kill_switch: { active: true, activated_at: H, activated_by: H, reason: H }, no_new_entries: { active: true, activated_at: H, activated_by: H },
                    daily_loss: { status: "UNAVAILABLE", code: H } });
  const ao = AO({ tv: TV({ active: H }), act: { worker: { state: "STALE", label: H, text: H }, auto_run: { supervisor: { last_error: H }, preflight: { status: H, blocking: [H] }, startup: { demoted: true, code: H } } },
                  conn: { okAt: T0, error: H }, pb: { data: true, error: `Paper bot status unavailable (${H}).`, errAt: T0, okAt: T0 } });
  const raw = (h) => /<img|onerror="/i.test(h);
  for (const b of [bar(ao), PUI.barModel({ ao, rc: RC({ outcomes: { stop: { result: "CONFIRMED" } } }), killShown: true })]) {
    const st = PUI.statusHtml({ ...EXEC, attention: true, mode: "PAPER_AUTO" }, eff(sv), { sysOpen: true, bar: b });
    assert.ok(!raw(st), st.slice(0, 400));
  }
  const cards = PUI.cardsHtml({ exec: EXEC, safety: eff(sv), card: null, position: null, dom: {}, symbol: "NVDA", limits: null, avail: { auto: false, pause: false, clear: false }, confirm: null, rc: RC() });
  assert.ok(!raw(cards), cards.slice(0, 400));
  const ctl = PUI.controlsHtml(EXEC, eff(sv), { auto: false, pause: false, clear: false }, null, { aoBar: ao, aoLegacy: { pending: {}, pbBusy: true, riskPanel: true, botPanel: true } });
  assert.ok(!raw(ctl), ctl.slice(0, 400));
});

test("AO-5 wording: no banned word or promise in any AO text; the first-load state says no 'could not confirm'; nothing claims a stop while the page is uncertain", () => {
  const conn = { okAt: T0 - 4000, error: null };
  const texts = [];
  for (const tv of [TV(), TV({ connState: "reconnecting" }), TV({ connState: "connecting" }), TV({ connState: "disconnected" }), TV({ visible: false }), TV({ active: null }), TV({ subscribed: null }),
                    TV({ quote: "NO DATA" }), TV({ quote: "FEED UNAVAILABLE" }), TV({ candles: 0, pendingCandles: false }), TV({ visible: false, connState: "reconnecting" }), null]) { const f = PUI.aoFeedModel(tv, T0); texts.push(f.text, f.title); }
  for (const s of ["STOPPED", "STALE", "STANDBY", "DISABLED", "ERROR", "IDLE", "RUNNING"]) { const x = PUI.aoEngineCue(W(s, s), { okAt: T0 - 40000, error: "x" }, T0); texts.push(x.text, x.title); }
  texts.push(PUI.aoEngineCue(null, null, T0).text, PUI.aoEngineCue(null, null, T0).title, PUI.aoEngineCue(null, { error: "e" }, T0).text, PUI.aoEngineCue(null, { error: "e" }, T0).title);
  texts.push(PUI.aoEngineCue({ worker: { state: "IDLE" }, auto_run: { preflight: { status: "WARMING" } } }, { okAt: T0 }, T0).title);
  for (const sv of [ALLOWED, KILLED, PAUSED, DAILY, UNKNOWN_KILL]) { const m = PUI.aoRiskMeta(eff(sv)); texts.push(m.daily, m.kill, m.pause); }
  for (const pb of [{ data: true, error: "Paper bot status unavailable (e).", errAt: T0 }]) texts.push(PUI.aoPbModel(pb).text);
  texts.push(aoBarText(PUI.statusHtml({ ...EXEC, attention: true }, eff(ALLOWED), { bar: bar(AO({ pb: { data: true, error: "Paper bot status unavailable (e).", errAt: T0 } })) }), "paper-bot"));
  const w = PUI.aoControlWhy(eff(UNKNOWN_KILL), { autoPending: {}, aoLegacy: { pending: { stop: true }, pbBusy: true, riskPanel: false, botPanel: false } });
  texts.push(w.auto, w.trading, w.stop, PUI.aoControlWhy(eff(ALLOWED), { aoLegacy: null }).trading, "Risk status not read on this page; it is read when TRADE opens.", "RISK STATUS NOT LOADED YET", "last known",
             "Paper Bot status: read on POSITIONS only, until TRADE opens", PUI.aoFeedModel(TV({ active: null }), T0).title,
             PUI.aoFeedModel(TV({ active: null, startingSince: T0 - 9000 }), T0).title, " · last known, not confirmed by a current full risk read",
             PUI.aoControlWhy(eff(UNKNOWN_KILL), { aoRc: null, aoLegacy: { pending: {}, pbBusy: false, riskPanel: true, botPanel: true } }).stop);
  const all = texts.join(" | ");
  assert.doesNotMatch(all, BANNED);
  assert.doesNotMatch(all, PROMISE);
  assert.doesNotMatch(all, /\bimmediately\b|all new entries|exits continue|SYSTEM STOPPED|Trading stopped|exits? (are |remain )?(blocked|disabled|stopped)/i);   // risk_controls_view / product_ui pins
  const rc = RC({ loading: true, uncertain: true, lastGoodAt: null }), e = PUI.effectiveSafety(null, rc);
  const first = text(PUI.statusHtml(EXEC, e, { bar: PUI.barModel({ rc, ao: AO() }) })) + " " +
    text(PUI.cardsHtml({ exec: EXEC, safety: e, card: null, position: null, dom: {}, symbol: "NVDA", limits: null, avail: {}, confirm: null, rc }));
  assert.ok(!first.includes("Could not confirm") && !first.includes("could not be confirmed") && !/RISK STATUS UNCERTAIN/.test(first), first.slice(0, 400));
});
