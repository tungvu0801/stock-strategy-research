// Task AO M1 fixes (QA-M01-03, -06, -08, -09): one table crossing every intent fixture the executor stores (pending with no attempt P0, pending with an
// attempt P1, SUBMITTED, PARTIALLY_FILLED, FILLED, NOT_SENT, CANCELED, REJECTED) with every surface that names an order's state: the TRADE Agent and
// Position cards, the POSITIONS row and detail, the ACTIVITY timeline, the Daily Review, the Bot Activity order steps and Orders title, and the exit side of
// an EXITING card. An attempt that never left the machine, or that has no broker answer, is never "submitted" or "sent"; "submitted" only once the broker
// answered. Display only: every fixture is a payload shape the page already reads (execution/service.py card(), execution/activity.py orders()).
const { test } = require("node:test");
const assert = require("node:assert/strict");
const PUI = require("../../frontend/product_ui.js");

const text = (html) => String(html).replace(/<[^>]+>/g, " ").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/&amp;/g, "&").replace(/\s+/g, " ").trim();
const cardOf = (html, key) => { const i = html.indexOf(`data-pui-card="${key}"`); const j = html.indexOf('<div class="pui-card', i + 1); return html.slice(html.lastIndexOf('<div class="pui-card', i), j < 0 ? undefined : j); };
const T0 = "2026-10-21T15:00:00+00:00", T1 = "2026-10-21T15:00:01+00:00", T2 = "2026-10-21T15:00:31+00:00", DAY = "2026-10-21";
const base = (type, o) => Object.assign({ execution_id: `x-${type}`, intent_type: type, symbol: "AAPL", side: type === "ENTRY" ? "buy" : "sell", qty: 2, client_order_id: "c1",
                                          proposal_id: "b".repeat(32), state: "PENDING", attempt_count: 0, submitted_at: null, broker_order_id: null, broker_status: null, filled_qty: 0,
                                          filled_avg_price: null, failure_code: null, failure_text: null, outcome_class: null, created_at: T0, resolved_at: null, updated_at: T0 }, o || {});
const FX = {
  P0: {},
  P1: { attempt_count: 1, submitted_at: T1, updated_at: T1 },
  SUBMITTED: { state: "SUBMITTED", attempt_count: 1, submitted_at: T1, broker_order_id: "ord-1", broker_status: "accepted", updated_at: T1 },
  PARTIAL: { state: "PARTIALLY_FILLED", attempt_count: 1, submitted_at: T1, broker_order_id: "ord-1", broker_status: "partially_filled", filled_qty: 1, filled_avg_price: "227.10", updated_at: T2 },
  FILLED: { state: "FILLED", attempt_count: 1, submitted_at: T1, broker_order_id: "ord-1", broker_status: "filled", filled_qty: 2, filled_avg_price: "227.10", resolved_at: T2, updated_at: T2 },
  NOT_SENT: { state: "NOT_SENT", attempt_count: 1, submitted_at: T1, failure_code: "NOT_SENT", failure_text: "nothing left the machine", outcome_class: "O3", resolved_at: T2, updated_at: T2 },
  CANCELED: { state: "CANCELED", attempt_count: 1, submitted_at: T1, broker_order_id: "ord-1", broker_status: "canceled", resolved_at: T2, updated_at: T2 },
  REJECTED: { state: "REJECTED", attempt_count: 1, submitted_at: T1, broker_order_id: "ord-1", broker_status: "rejected", failure_code: "INSUFFICIENT_BUYING_POWER", outcome_class: "O5", resolved_at: T2, updated_at: T2 },
};
const NAMES = Object.keys(FX);
const ANSWERED = new Set(["SUBMITTED", "PARTIAL", "FILLED", "CANCELED", "REJECTED"]);             // the broker answered: "submitted" / "Sent to the broker" may be said
const OPEN = new Set(["P0", "P1", "SUBMITTED", "PARTIAL"]);                                        // an intent the executor keeps open
const SENT_WORDS = /submitted|(?<!not )sent to the broker|Waiting for the paper order to fill|Waiting for the exit order to fill/i;   // "not sent to the broker" is the honest form
const EXEC = { mode: "PAPER_AUTO", attention: false, attention_reasons: [], open_positions: 1, pending_entries: 0, reconciliation_healthy: true, environment: { paper: true, simulated: false },
               scheduler: { market: { regular_session: true, session_date: DAY } }, account_data: { status: "FRESH", cash_flow: { status: "FRESH" } }, cards: [], recent: [] };
const SAFE = { state: "TRADING_ALLOWED", state_label: "Trading allowed", reason_text: "", kill_switch: { active: false }, no_new_entries: { active: false }, daily_loss: { status: "OK" } };
const DOM = { stretch: "+1.8", confidence: "62", demand: "71", evidence: "LOADED", evidenceText: "strong", setupState: "READY", setupLabel: "READY FOR REVIEW", setupReason: "", blockers: [], proposalState: "REVIEWABLE" };
const CTX = { exec: EXEC, safety: SAFE, card: null, position: null, dom: DOM, symbol: "AAPL", limits: { max_hold_sessions: 5, max_open_positions: 10 }, avail: { auto: true, pause: true, stop: true }, confirm: null };
const POS = { position_id: "pos-1", symbol: "AAPL", quantity: 2, state: "OPEN", average_entry_price: "227.10", last_price: "228.00", sessions_held: 0, invalidation_price: "220.00", opened_at: T2 };

// the entry side's card, as execution/service.py card() builds it: an open intent under details.intent; a fill opens a position (IN_TRADE); an entry that
// ended NOT_SENT, CANCELED or REJECTED with nothing filled today is ATTENTION with state FAILED (shown as ENTRY FAILED)
function entryCard(n, i) {
  if (OPEN.has(n)) return { key: "ENTERING", symbol: "AAPL", state: { P0: "ENTRY_PENDING", P1: "ENTRY_PENDING", SUBMITTED: "ENTRY_SUBMITTED", PARTIAL: "ENTRY_PARTIAL" }[n], shares: 2, since: T0,
                            execution_id: i.execution_id, line: "Waiting for the paper order to fill · 2 shares", details: { intent: i } };
  if (n === "FILLED") return { key: "IN_TRADE", symbol: "AAPL", state: "POSITION_OPEN", position_id: "pos-1", execution_id: i.execution_id, shares: 2, entry: "227.10", current: "228.00",
                               line: "2 shares · entry 227.10 · now 228.00", details: { position_state: "OPEN", exit_cycle: 0, sessions_held: 0, invalidation_price: "220.00", open_intent: null, events: [] } };
  return { key: "ATTENTION", symbol: "AAPL", state: "FAILED", execution_id: i.execution_id, line: `Last paper order ${words(i.state)}`, details: { intent: i } };
}
const words = (x) => String(x).replace(/_/g, " ").toLowerCase();
const ENTRY = {
  agent: { P0: ["ENTERING", "Entry intent recorded, not sent to the broker."], P1: ["ENTERING", "Send attempt recorded. No broker answer yet."],
           SUBMITTED: ["ENTERING", "Order submitted. Waiting for broker reconciliation."], PARTIAL: ["ENTERING", "Order submitted. Waiting for broker reconciliation."],
           FILLED: ["IN TRADE", "Existing trade continues. Exit conditions monitored."], NOT_SENT: ["ENTRY FAILED", "No position opened. No automatic replacement order."],
           CANCELED: ["ENTRY FAILED", "No position opened. No automatic replacement order."], REJECTED: ["ENTRY FAILED", "No position opened. No automatic replacement order."] },
  position: { P0: "Position Entering Entry intent recorded. Not sent.", P1: "Position Entering Send attempt recorded. No status reported yet.",
              SUBMITTED: "Position Entering Order submitted. Waiting for broker fill.", PARTIAL: "Position Entering Order submitted. Waiting for broker fill." },
  row: { P0: "AAPL ENTERING Entry intent recorded, not sent to the broker. · 2 shares", P1: "AAPL ENTERING Send attempt recorded. No broker answer yet. · 2 shares",
         SUBMITTED: "AAPL ENTERING Waiting for the paper order to fill · 2 shares", PARTIAL: "AAPL ENTERING Waiting for the paper order to fill · 2 shares", FILLED: "AAPL IN TRADE",
         NOT_SENT: "AAPL NEEDS ATTENTION Last paper order not sent", CANCELED: "AAPL NEEDS ATTENTION Last paper order canceled", REJECTED: "AAPL NEEDS ATTENTION Last paper order rejected" },
  detail: { P0: "ENTRY buy 2 · pending · recorded, not sent", P1: "ENTRY buy 2 · pending · send attempt recorded, no broker answer yet", SUBMITTED: "ENTRY buy 2 · submitted · broker ord-1",
            PARTIAL: "ENTRY buy 2 · partially filled · filled 1 @ 227.10 · broker ord-1", FILLED: "ENTRY buy 2 · filled · filled 2 @ 227.10 · broker ord-1", NOT_SENT: "ENTRY buy 2 · not sent",
            CANCELED: "ENTRY buy 2 · canceled · broker ord-1", REJECTED: "ENTRY buy 2 · rejected · broker ord-1" },
  timeline: { P0: [], P1: ["AAPL · BUY send attempt recorded · 2 shares"], SUBMITTED: ["AAPL · BUY submitted · 2 shares"], PARTIAL: ["AAPL · BUY submitted · 2 shares"],
              FILLED: ["AAPL · BUY filled @ 227.10", "AAPL · BUY submitted · 2 shares"], NOT_SENT: ["AAPL · BUY not sent · not sent"],
              CANCELED: ["AAPL · BUY canceled", "AAPL · BUY submitted · 2 shares"], REJECTED: ["AAPL · BUY rejected · insufficient buying power", "AAPL · BUY submitted · 2 shares"] },
  daily: { P0: 0, P1: 0, SUBMITTED: 0, PARTIAL: 1, FILLED: 1, NOT_SENT: 0, CANCELED: 0, REJECTED: 0 },
  sentStep: { P0: null, P1: "Send attempt recorded · no broker answer yet", SUBMITTED: "Sent to the broker", PARTIAL: "Sent to the broker", FILLED: "Sent to the broker",
              NOT_SENT: "Send attempt recorded · not sent", CANCELED: "Sent to the broker", REJECTED: "Sent to the broker" },
  title: { P0: "Orders (0) · 1 intent not sent", P1: "Orders (0) · 1 without a broker answer", SUBMITTED: "Orders (1)", PARTIAL: "Orders (1)", FILLED: "Orders (1)",
           NOT_SENT: "Orders (0) · 1 intent not sent", CANCELED: "Orders (1)", REJECTED: "Orders (1)" },
};
// a Bot Activity order row, as execution/activity.py orders() builds it ("Sent to the broker" whenever submitted_at is set, the broker's own steps, a LOCAL end step)
function orderOf(n, i) {
  const steps = [{ at: T0, kind: "LOCAL", label: "Intent recorded (before any broker call)" }];
  if (i.submitted_at) steps.push({ at: T1, kind: "LOCAL", label: "Sent to the broker" });
  for (const l of { SUBMITTED: ["Submitted (received by the broker)"], PARTIAL: ["Submitted (received by the broker)", "Partially filled 1/2 @ 227.10"],
                    FILLED: ["Submitted (received by the broker)", "Filled 2/2 @ 227.10"], CANCELED: ["Submitted (received by the broker)", "Canceled or expired"],
                    REJECTED: ["Rejected by the broker"] }[n] || []) steps.push({ at: T2, kind: "BROKER", label: l });
  if (n === "NOT_SENT") steps.push({ at: T2, kind: "LOCAL", label: "Not sent: nothing left the machine" });
  return { symbol: "AAPL", type: i.intent_type, side: i.side, qty: 2, state: i.state, steps };
}
const ACT = (orders) => ({ version: "bot_activity_v1", generated_at: T2, mode: { mode: "PAPER_AUTO", label: "Paper Auto" }, worker: { state: "IDLE", label: "Idle", text: "Alive." }, progress: null,
                           last_cycle: null, tickers: [], risk: { gate: { label: "Trading allowed", allowed_new_entry: true, checks: [] }, controls: [] }, orders, positions: { bot: [], account: null }, history: [] });
const CONN = { okAt: 1, okAtIso: "2026-10-21T15:05:01Z", error: null };

test("QA-M01-09 entry side: every fixture on every surface (Agent and Position cards, POSITIONS row and detail, timeline, Daily Review, Bot Activity steps and Orders title)", () => {
  for (const n of NAMES) {
    const i = base("ENTRY", FX[n]), card = entryCard(n, i);
    // TRADE: the Agent card and the Position card
    const a = PUI.agentModel(card, "READY", "TRADING_ALLOWED", EXEC);
    assert.deepEqual([a.label, a.text], ENTRY.agent[n], n);
    const h = PUI.cardsHtml({ ...CTX, card, position: n === "FILLED" ? POS : null });
    const agent = text(cardOf(h, "agent").split("<details")[0]), pos = text(cardOf(h, "position"));
    assert.ok(agent.includes(`${ENTRY.agent[n][0]} ${ENTRY.agent[n][1]}`), `${n} | ${agent}`);
    if (ENTRY.position[n]) assert.equal(pos, ENTRY.position[n], n);
    // POSITIONS: the row and the detail
    const rows = PUI.positionCards({ ...EXEC, cards: [card] }, n === "FILLED" ? [POS] : [], [], null);
    const row = text(PUI.positionsHtml(rows));
    assert.ok(row.includes(ENTRY.row[n]), `${n} | ${row}`);
    const det = text(PUI.positionDetailsHtml({ symbol: "AAPL", agent: a.label, setup: "—", demand: "—", evidence: "—", exit: "—", risk: "Trading allowed", state: "—", invalidation: null, events: [], intents: [i] }));
    assert.ok(det.includes(ENTRY.detail[n]), `${n} | ${det}`);
    // ACTIVITY: the timeline and the Daily Review
    assert.deepEqual(PUI.timeline({ intents: [i] }).map((e) => e.text).sort(), ENTRY.timeline[n], n);
    assert.equal(PUI.dailyReview({ intents: [i] }, EXEC, SAFE, null, DAY).entries, ENTRY.daily[n], n);
    // Bot Activity: the order's steps and the Orders fold title
    const m = PUI.botActivityModel(ACT([orderOf(n, i)]), CONN);
    assert.equal(m.orders[0].steps.length > 1 ? m.orders[0].steps[1].label : null, ENTRY.sentStep[n], n);
    assert.ok(PUI.botActivityHtml(m, {}).includes(`<summary data-pui-bot-summary="orders">${ENTRY.title[n]}</summary>`), n);
    // the invariant: an intent the broker never answered is never said to be submitted or sent, on any surface
    if (!ANSWERED.has(n)) {
      const all = [agent, pos, row, det, ...PUI.timeline({ intents: [i] }).map((e) => e.text), ...m.orders[0].steps.map((s) => s.label)].join(" | ");
      assert.doesNotMatch(all, SENT_WORDS, `${n} | ${all}`);
    }
  }
});

// the exit side: the position's card (execution/service.py card(): details.position_state, details.open_intent, the position's events); an exit that ended
// NOT_SENT, REJECTED or CANCELED hands the position back to EXIT_REQUIRED with an EXIT_NOT_DONE event; a filled exit closes it (CLOSED)
function exitCard(n, line) {
  const i = base("EXIT", FX[n]);
  if (n === "FILLED") return { key: "CLOSED", symbol: "AAPL", state: "CLOSED", line: "Trade completed · +1.80 · Hard invalidation", reason: "Hard invalidation", details: {} };
  const open = OPEN.has(n);
  const events = open ? [] : [{ position_id: "pos-1", at: T2, kind: "EXIT_NOT_DONE", from_state: "EXIT_SUBMITTED", to_state: "EXIT_REQUIRED", reason: `exit intent ${i.state}`, detail: {} },
                             { position_id: "pos-1", at: T0, kind: "EXIT_REQUIRED", from_state: "OPEN", to_state: "EXIT_REQUIRED", reason: "HARD_INVALIDATION", detail: {} }];
  const c = { key: "EXITING", symbol: "AAPL", state: open ? { P0: "EXIT_PENDING", P1: "EXIT_PENDING", SUBMITTED: "EXIT_SUBMITTED", PARTIAL: "EXIT_PARTIAL" }[n] : "EXIT_REQUIRED",
              position_id: "pos-1", shares: 2, entry: "227.10", current: "219.50", reason: "Hard invalidation",
              details: { position_state: open ? "EXIT_SUBMITTED" : "EXIT_REQUIRED", exit_cycle: 1, sessions_held: 2, invalidation_price: "220.00", open_intent: open ? i : null, events } };
  return line ? { ...c, line: "2 shares · Hard invalidation" } : c;
}
const EXIT = {
  stage: { P0: "RECORDED", P1: "ATTEMPTED", SUBMITTED: "SENT", PARTIAL: "PARTIAL", NOT_SENT: "NONE", CANCELED: "NONE", REJECTED: "NONE" },
  agent: { P0: "Exit intent recorded, not sent to the broker.", P1: "Exit attempt recorded. No broker answer yet.", SUBMITTED: "Exit order submitted. Waiting for the fill.",
           PARTIAL: "Exit order partly filled. Waiting for the rest.", NOT_SENT: "Exit required. No exit order working.", CANCELED: "Exit required. No exit order working.",
           REJECTED: "Exit required. No exit order working." },
  lines: { P0: ["Exit required", "Exit intent recorded · not sent to the broker yet"], P1: ["Exit attempt recorded", "No broker answer yet"],
           SUBMITTED: ["Exit in progress", "Exit order submitted · waiting for the fill"], PARTIAL: ["Exit in progress", "Exit order partly filled · waiting for the rest"],
           NOT_SENT: ["Exit required", "No exit order working · the last exit attempt was not sent"], CANCELED: ["Exit required", "No exit order working · the last exit order was canceled"],
           REJECTED: ["Exit required", "No exit order working · the broker rejected the last exit order"] },
  daily: { P0: 0, P1: 0, SUBMITTED: 0, PARTIAL: 1, FILLED: 1, NOT_SENT: 0, CANCELED: 0, REJECTED: 0 },
};

test("QA-M01-03 / -09 exit side: the EXITING card's words come from its open EXIT intent; with none, no exit order is working and the last attempt's end is named; 'submitted' only once the broker answered", () => {
  for (const n of NAMES) {
    const i = base("EXIT", FX[n]);
    if (n === "FILLED") {                                                                           // the exit filled: the position closed
      const a = PUI.agentModel(exitCard(n), "NONE", "TRADING_ALLOWED", EXEC);
      assert.deepEqual([a.label, a.text], ["CLOSED", "Trade completed · +1.80 · Hard invalidation"]);
    } else {
      // the model, the state line without the backend's line (QA's reproduction) and with it, and the setup lines under it
      assert.equal(PUI.aoExitModel(exitCard(n)).stage, EXIT.stage[n], n);
      const bare = PUI.agentModel(exitCard(n), "NONE", "TRADING_ALLOWED", EXEC);
      assert.deepEqual([bare.label, bare.text], ["EXITING", EXIT.agent[n]], n);
      const real = PUI.agentModel(exitCard(n, true), "NONE", "TRADING_ALLOWED", EXEC);
      assert.deepEqual([real.label, real.text], ["EXITING", "2 shares · Hard invalidation"], n);         // the backend's own line (shares and exit reason), as today
      const sl = PUI.setupLines(real, DOM);
      assert.deepEqual([sl.line, sl.sub], EXIT.lines[n], n);
      const h = PUI.cardsHtml({ ...CTX, card: exitCard(n, true), position: { ...POS, state: OPEN.has(n) ? "EXIT_SUBMITTED" : "EXIT_REQUIRED", exit_reason: "HARD_INVALIDATION" } });
      const agent = text(cardOf(h, "agent").split("<details")[0]);
      assert.ok(agent.includes(`${EXIT.lines[n][0]} ${EXIT.lines[n][1]}`), `${n} | ${agent}`);
      assert.doesNotMatch(agent, /Waiting for the exit order to fill|Exit required \/ order submitted/i, n);    // QA-M01-03's two misleading lines are gone
      if (!ANSWERED.has(n)) assert.doesNotMatch(agent, SENT_WORDS, `${n} | ${agent}`);
      // POSITIONS: the row names the exit stage from the position (EXITING while an exit intent is open, else EXIT REQUIRED), never "submitted"
      const rows = PUI.positionCards({ ...EXEC, cards: [exitCard(n, true)] }, [{ ...POS, state: OPEN.has(n) ? "EXIT_SUBMITTED" : "EXIT_REQUIRED", exit_reason: "HARD_INVALIDATION" }], [], null);
      const row = text(PUI.positionsHtml(rows));
      assert.ok(row.includes(`${OPEN.has(n) ? "EXITING" : "EXIT REQUIRED"} · Hard invalidation`), `${n} | ${row}`);
      assert.doesNotMatch(row, SENT_WORDS, `${n} | ${row}`);
    }
    // the exit intent on the other surfaces: the POSITIONS detail row, the timeline (SELL), the Daily Review's Exits, the Bot Activity steps
    const det = text(PUI.positionDetailsHtml({ symbol: "AAPL", agent: "EXITING", setup: "—", demand: "—", evidence: "—", exit: "—", risk: "Trading allowed", state: "—", invalidation: null, events: [], intents: [i] }));
    assert.ok(det.includes(ENTRY.detail[n].replace("ENTRY buy", "EXIT sell")), `${n} | ${det}`);
    assert.deepEqual(PUI.timeline({ intents: [i] }).map((e) => e.text).sort(), ENTRY.timeline[n].map((t) => t.replace("BUY", "SELL")), n);
    assert.equal(PUI.dailyReview({ intents: [i] }, EXEC, SAFE, null, DAY).exits, EXIT.daily[n], n);
    const m = PUI.botActivityModel(ACT([orderOf(n, i)]), CONN);
    assert.equal(m.orders[0].steps.length > 1 ? m.orders[0].steps[1].label : null, ENTRY.sentStep[n], n);
  }
  // an EXITING card without the backend's detail is not judged; a position marked EXIT_SUBMITTED with no open intent has an unknown order state
  assert.equal(PUI.aoExitModel({ key: "EXITING", line: "3 shares · exit" }).stage, "UNREPORTED");
  assert.deepEqual(PUI.agentModel({ key: "EXITING" }, "NONE", "TRADING_ALLOWED", EXEC).text, "Exit required. Exit order state not reported.");
  assert.deepEqual(PUI.aoExitModel({ key: "EXITING", details: { position_state: "EXIT_SUBMITTED", open_intent: null, events: [] } }), { stage: "UNKNOWN", state: "", last: "" });
  const rr = PUI.aoExitModel({ key: "EXITING", details: { position_state: "EXIT_SUBMITTED", open_intent: base("EXIT", { state: "RECONCILIATION_REQUIRED", attempt_count: 1, submitted_at: T1 }), events: [] } });
  assert.deepEqual(PUI.aoExitLines(rr), { line: "Exit attempt recorded", sub: "Broker answer unknown · reconciliation required" });
  // the newest EXIT_NOT_DONE event names the last attempt; an open exit intent wins over an older one
  const two = { key: "EXITING", details: { position_state: "EXIT_REQUIRED", open_intent: null, events: [{ kind: "EXIT_NOT_DONE", at: T1, reason: "exit intent REJECTED" }, { kind: "EXIT_NOT_DONE", at: T2, reason: "exit intent NOT_SENT" }] } };
  assert.equal(PUI.aoExitModel(two).last, "NOT_SENT");
  assert.equal(PUI.aoExitModel({ ...two, details: { ...two.details, position_state: "EXIT_SUBMITTED", open_intent: base("EXIT", FX.P1) } }).stage, "ATTEMPTED");
  assert.equal(PUI.aoExitModel({ key: "EXITING", details: { position_state: "EXIT_REQUIRED", open_intent: base("ENTRY", FX.P1), events: [] } }).stage, "NONE");   // an ENTRY intent is not the exit
});

test("QA-M01-03 the EXITING words: no new user-facing label, no promise, no banned word", () => {
  const labels = Object.entries(PUI.AGENT).filter(([k]) => k.startsWith("EXITING")).map(([, v]) => v[0]);
  assert.ok(labels.length === 8 && labels.every((l) => l === "EXITING"), labels.join(","));
  const all = [...Object.entries(PUI.AGENT).filter(([k]) => k.startsWith("EXITING")).map(([, v]) => v[1]),
               ...["NONE", "RECORDED", "ATTEMPTED", "UNKNOWN", "SENT", "PARTIAL", "UNREPORTED"].flatMap((st) => ["NOT_SENT", "REJECTED", "CANCELED", "FAILED", ""].flatMap((last) => Object.values(PUI.aoExitLines({ stage: st, state: "", last }))))].join(" | ");
  assert.doesNotMatch(all, /\b(recommend\w*|probabilit\w*|buy now|you should|profitable|guarantee\w*|approved|execute|executed|win rate|price target|expected return|ready to buy|retry|regime)\b/i);
  assert.doesNotMatch(all, /will (be )?(execut|plac|submit|fill)|Waiting for the exit order to fill/i);
});
