// Node tests for Task AO milestone M1 (DESIGN_AO_TRADING_TERMINAL_UI.md AO-3, AO-6): execution-state accuracy in the product shell (frontend/product_ui.js)
// and the Trade Review card (frontend/trader_render.js). An entry intent with no broker answer never reads "Order submitted"; an attempt the backend marked
// NOT_SENT is never called submitted or sent and is not counted as an entry or an order; the backend's attempt counts are named send attempts; the Trade Review
// card names an entry intent Paper Auto recorded from its proposal and says what Dismiss does; the executor's own latest result stands above the page's labelled
// pre-check; the POSITIONS summary names BOT_ENTRY rows. Display only: every fixture is a payload the page already reads.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const PUI = require("../../frontend/product_ui.js");
const R = require("../../frontend/trader_render.js");

const FRONT = path.join(__dirname, "..", "..", "frontend");
const text = (html) => String(html).replace(/<[^>]+>/g, " ").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/&amp;/g, "&").replace(/\s+/g, " ").trim();
const cardOf = (html, key) => { const i = html.indexOf(`data-pui-card="${key}"`); const j = html.indexOf('<div class="pui-card', i + 1); return html.slice(html.lastIndexOf('<div class="pui-card', i), j < 0 ? undefined : j); };
const primaryPart = (card) => card.split("<details")[0];
const BANNED = /\b(recommend\w*|probabilit\w*|buy now|you should|profitable|guarantee\w*|approved|execute|executed|win rate|price target|expected return|ready to buy|retry|regime)\b/i;
const PROMISE = /will (be )?(execut|plac|submit|fill)/i;

// ---------------------------------------------------------------- fixtures: one entry intent in every state the executor stores ------------------------
const T0 = "2026-10-21T15:00:00+00:00", T1 = "2026-10-21T15:00:01+00:00", DAY = "2026-10-21";
const PID = "b".repeat(32);
const intent = (o) => Object.assign({ execution_id: "x1", intent_type: "ENTRY", symbol: "AAPL", side: "buy", qty: 2, client_order_id: "c1", proposal_id: PID, state: "PENDING",
                                      attempt_count: 0, submitted_at: null, broker_order_id: null, broker_status: null, filled_qty: 0, filled_avg_price: null, failure_code: null,
                                      failure_text: null, outcome_class: null, created_at: T0, resolved_at: null, updated_at: T0 }, o || {});
const I = {
  PENDING0: intent(),
  PENDING1: intent({ attempt_count: 1, submitted_at: T1, updated_at: T1 }),
  SUBMITTED: intent({ state: "SUBMITTED", attempt_count: 1, submitted_at: T1, broker_order_id: "ord-1", broker_status: "accepted", updated_at: T1 }),
  PARTIAL: intent({ state: "PARTIALLY_FILLED", attempt_count: 1, submitted_at: T1, broker_order_id: "ord-1", broker_status: "partially_filled", filled_qty: 1, filled_avg_price: "227.10", updated_at: T1 }),
  FILLED: intent({ state: "FILLED", attempt_count: 1, submitted_at: T1, broker_order_id: "ord-1", broker_status: "filled", filled_qty: 2, filled_avg_price: "227.10", resolved_at: T1, updated_at: T1 }),
  CANCELED: intent({ state: "CANCELED", attempt_count: 1, submitted_at: T1, broker_order_id: "ord-1", broker_status: "canceled", resolved_at: T1, updated_at: T1 }),
  REJECTED: intent({ state: "REJECTED", attempt_count: 1, submitted_at: T1, failure_code: "INSUFFICIENT_BUYING_POWER", outcome_class: "O5", resolved_at: T1, updated_at: T1 }),
  NOT_SENT: intent({ state: "NOT_SENT", attempt_count: 1, submitted_at: T1, failure_code: "NOT_SENT", failure_text: "nothing left the machine", outcome_class: "O3", resolved_at: T1, updated_at: T1 }),
  RR: intent({ state: "RECONCILIATION_REQUIRED", attempt_count: 1, submitted_at: T1, failure_code: "UNCERTAIN_CONNECTION", outcome_class: "O8", updated_at: T1 }),
};
// an ENTERING card as the Paper Bot status sends it (execution/service.py card(): the open intent under details.intent)
const entering = (i, state) => ({ key: "ENTERING", symbol: "AAPL", icon: "🟠", label: "Entering", line: "Waiting for the paper order to fill · 2 shares", state, setup_state: "READY",
                                  execution_id: "x1", shares: 2, since: T0, details: i ? { intent: i } : {} });
const AGENT_TEXT = { RECORDED: "Entry intent recorded, not sent to the broker.", ATTEMPTED: "Send attempt recorded. No broker answer yet.", UNKNOWN: "Entry intent recorded. No broker answer yet.",
                     SENT: "Order submitted. Waiting for broker reconciliation." };
const POSITION_TEXT = { RECORDED: "Entry intent recorded. Not sent.", ATTEMPTED: "Send attempt recorded. No status reported yet.", UNKNOWN: "Entry intent recorded. No status reported yet.",
                        SENT: "Order submitted. Waiting for broker fill." };
const CARDS = [["RECORDED", entering(I.PENDING0, "ENTRY_PENDING")], ["ATTEMPTED", entering(I.PENDING1, "ENTRY_PENDING")], ["UNKNOWN", entering(null, "ENTRY_PENDING")],
               ["SENT", entering(I.SUBMITTED, "ENTRY_SUBMITTED")], ["SENT", entering(I.PARTIAL, "ENTRY_PARTIAL")], ["SENT", entering(null, "ENTRY_SUBMITTED")]];

const EXEC = { mode: "MONITOR_ONLY", attention: false, attention_reasons: [], open_positions: 0, pending_entries: 0, reconciliation_healthy: true, environment: { paper: true, simulated: false },
               scheduler: { market: { regular_session: true, session_date: DAY } }, account_data: { status: "FRESH", cash_flow: { status: "FRESH" } }, cards: [], recent: [] };
const AUTO = { ...EXEC, mode: "PAPER_AUTO" };
const SAFE = { state: "TRADING_ALLOWED", state_label: "Trading allowed", reason_text: "", kill_switch: { active: false }, no_new_entries: { active: false }, daily_loss: { status: "OK" } };
const DOM = { stretch: "+1.8", confidence: "62", demand: "71", evidence: "LOADED", evidenceText: "strong", setupState: "READY", setupLabel: "READY FOR REVIEW", setupReason: "Buyer confirmation strengthened.",
              blockers: [], proposalState: "REVIEWABLE" };
const WATCH_DOM = { ...DOM, setupState: "WATCH", setupLabel: "WATCH", proposalState: "NOT_ELIGIBLE", blockers: ["demand 48 < 60"] };
const CTX = { exec: EXEC, safety: SAFE, card: null, position: null, dom: DOM, symbol: "AAPL", limits: { max_hold_sessions: 5, max_open_positions: 10, near_close_minutes: 15 },
              avail: { auto: true, pause: true, resume: true, stop: true, clear: true }, confirm: null };
const S_INTENT = { at: T0, kind: "LOCAL", label: "Intent recorded (before any broker call)" }, S_SENT = { at: T1, kind: "LOCAL", label: "Sent to the broker" };
const ACT = { version: "bot_activity_v1", generated_at: "2026-10-21T15:05:00+00:00", broker_calls: 0, mode: { mode: "PAPER_AUTO", label: "Paper Auto" },
              worker: { state: "IDLE", label: "Idle", text: "Alive.", heartbeat_at: "2026-10-21T15:04:58+00:00", heartbeat_age_s: 2, expected_every_s: 30, runs: 3 },
              progress: null, last_cycle: null, tickers: [], risk: { gate: { label: "Trading allowed", allowed_new_entry: true, checks: [] }, controls: [] },
              orders: [{ symbol: "MU", type: "ENTRY", side: "buy", qty: 1, state: "NOT_SENT", steps: [S_INTENT, S_SENT, { at: T1, kind: "LOCAL", label: "Not sent: nothing left the machine" }] },
                       { symbol: "SNDK", type: "ENTRY", side: "buy", qty: 3, state: "PARTIALLY_FILLED", steps: [S_INTENT, S_SENT, { at: "2026-10-21T15:00:02+00:00", kind: "BROKER", label: "Submitted (received by the broker)" },
                                                                                                         { at: "2026-10-21T15:00:31+00:00", kind: "BROKER", label: "Partially filled 1/3 @ 100.00" }] },
                       { symbol: "AMD", type: "ENTRY", side: "buy", qty: 2, state: "PENDING", steps: [S_INTENT] },
                       { symbol: "NVDA", type: "ENTRY", side: "buy", qty: 2, state: "PENDING", steps: [S_INTENT, S_SENT] }],
              positions: { bot: [], account: null }, history: [] };
const CONN = { okAt: Date.now(), okAtIso: "2026-10-21T15:05:01Z", error: null };   // M2b (Final Review m2a5 L-3): a current read (over 30 s old reads last known)
const ROW = { symbol: "AAPL", status: "BLOCKED", label: "Entry blocked", text: "Entry blocked: broker already holds 1 AAPL", scope: "LATEST_CYCLE", evaluated_at: "2026-10-21T14:54:30+00:00",
              at: "2026-10-21T14:54:30+00:00", reasons: [{ control: "BROKER_POSITION", label: "Already held at the broker", text: "broker already holds 1 AAPL" }] };
const SETUP_ROW = { symbol: "AAPL", status: "READY_MONITOR_ONLY", label: "Ready · Monitor only", text: "READY, but the bot is in Monitor only: entries are not evaluated.", scope: "SETUP",
                    checked_at: "2026-10-21T14:50:00+00:00", at: "2026-10-21T14:50:00+00:00", reasons: [] };
const exeOf = (h) => { const i = h.indexOf("data-pui-exec-latest="); return i < 0 ? null : h.slice(h.lastIndexOf("<div", i), h.indexOf("</div>", i) + 6); };
const preOf = (h) => { const i = h.indexOf("data-pui-exec="); return h.slice(h.lastIndexOf("<div", i), h.indexOf("</div>", i) + 6); };
const proposal = (o) => Object.assign({ symbol: "AAPL", proposal_id: PID, status: "REVIEWABLE", effective_status: "REVIEWABLE", side_label: "Long review proposal", reference_price: "172.40",
                                        invalidation_price: "166.10", risk_per_share: "6.30", risk_budget: "25.00", final_qty: 3, proposed_notional: "517.20", blockers: [], warnings: [], controls: [],
                                        review_state: "UNREVIEWED", submission_status: "NOT SUBMITTED", disclaimer: "d", mode: "simulated" }, o || {});
const NOTE = "Dismiss records a review state only; it does not stop Paper Auto.";

test("1 send stage: PENDING with no attempt is recorded, an attempt with no broker answer is attempted, broker-answered states are sent, NOT_SENT is not sent", () => {
  const st = (i) => PUI.aoSendStage(i);
  assert.deepEqual([st(I.PENDING0), st({ state: "PENDING" }), st(I.PENDING1), st({ state: "PENDING", submitted_at: T1 })], ["RECORDED", "RECORDED", "ATTEMPTED", "ATTEMPTED"]);
  assert.deepEqual([I.SUBMITTED, I.PARTIAL, I.FILLED, I.CANCELED, I.REJECTED].map(st), ["SENT", "SENT", "SENT", "SENT", "SENT"]);
  assert.deepEqual([st(I.NOT_SENT), st({ ...I.NOT_SENT, attempt_count: 0, submitted_at: null })], ["NOT_SENT", "NOT_SENT"]);   // O3 (attempt recorded) and a refused send alike
  assert.deepEqual([st(I.RR), st({ state: "FAILED" }), st({}), st(null)], ["UNKNOWN", "UNKNOWN", "UNKNOWN", "UNKNOWN"]);
  assert.deepEqual(CARDS.map(([, c]) => PUI.aoCardStage(c)), ["RECORDED", "ATTEMPTED", "UNKNOWN", "SENT", "SENT", "SENT"]);
});

test("2 Agent card, Why? and Position card: an ENTERING card whose intent has no broker answer never reads Order submitted; a sent one keeps today's words", () => {
  for (const [stage, card] of CARDS) {
    assert.deepEqual(PUI.agentModel(card, "READY", "TRADING_ALLOWED", EXEC).label, "ENTERING", stage);
    assert.equal(PUI.agentModel(card, "READY", "TRADING_ALLOWED", EXEC).text, AGENT_TEXT[stage], stage);
    const w = PUI.whyModel({ ...CTX, card });
    assert.equal(w.question, stage === "SENT" ? "Why is the order pending?" : "Why is the entry intent open?", stage);
    assert.deepEqual(w.sections[6][1], [AGENT_TEXT[stage]], stage);                             // the Why decision and the agent line say the same thing
    const h = PUI.cardsHtml({ ...CTX, card });
    const agent = cardOf(h, "agent"), pos = cardOf(h, "position");
    assert.ok(agent.includes('data-agent="ENTERING"') && text(primaryPart(agent)).includes(`ENTERING ${AGENT_TEXT[stage]}`), text(primaryPart(agent)));
    assert.equal(text(pos), `Position Entering ${POSITION_TEXT[stage]}`, stage);
    if (stage !== "SENT") {
      assert.ok(!/submitted/i.test(text(primaryPart(agent)) + " " + text(pos) + " " + w.sections[6][1].join(" ")), stage);
      assert.ok(!/broker|reconciliation/i.test(text(pos)), stage);                             // the Position card stays a simple state (harness product_ui)
    }
  }
  assert.deepEqual(Object.values(PUI.AGENT).map((x) => x[0]).filter((v, i, a) => a.indexOf(v) === i).sort(),
                   ["CLOSED", "ENTERING", "ENTRY FAILED", "EXITING", "IN TRADE", "NEEDS ATTENTION", "READY", "WATCHING"]);   // no new user-facing state label
});

test("3 POSITIONS: the ENTERING row of an intent no broker has answered uses the shell's words, not the backend's 'Waiting for the paper order to fill'", () => {
  const rows = PUI.positionCards({ ...EXEC, cards: [entering(I.PENDING0, "ENTRY_PENDING"), { ...entering(I.SUBMITTED, "ENTRY_SUBMITTED"), symbol: "MSFT" }] }, [], [], null);
  const html = PUI.positionsHtml(rows);
  const rowOf = (sym) => { const i = html.lastIndexOf('<div class="pui-pos"', html.indexOf(`data-pui-pos="${sym}"`)); const j = html.indexOf('<div class="pui-pos"', i + 1); return text(html.slice(i, j < 0 ? undefined : j)); };
  assert.ok(rowOf("AAPL").includes("AAPL ENTERING Entry intent recorded, not sent to the broker. · 2 shares"), rowOf("AAPL"));
  assert.ok(!rowOf("AAPL").includes("Waiting for the paper order to fill"));
  assert.ok(rowOf("MSFT").includes("MSFT ENTERING Waiting for the paper order to fill · 2 shares"), rowOf("MSFT"));   // sent: the backend's own line, as today
});

test("4 POSITIONS details: an intent row with no broker answer says what it is beside its state word", () => {
  const det = (i) => text(PUI.positionDetailsHtml({ symbol: "AAPL", agent: "ENTERING", setup: "—", demand: "—", evidence: "—", exit: "—", risk: "Trading allowed", state: "—", invalidation: null,
                                                     events: [], intents: [i] }));
  assert.ok(det(I.PENDING0).includes("ENTRY buy 2 · pending · recorded, not sent"), det(I.PENDING0));
  assert.ok(det(I.PENDING1).includes("ENTRY buy 2 · pending · send attempt recorded, no broker answer yet"), det(I.PENDING1));
  assert.ok(det(I.NOT_SENT).includes("ENTRY buy 2 · not sent") && !det(I.NOT_SENT).includes("recorded, not sent"), det(I.NOT_SENT));
  assert.ok(det(I.FILLED).includes("ENTRY buy 2 · filled · filled 2 @ 227.10 · broker ord-1"), det(I.FILLED));
  assert.equal(PUI.aoSendNote(I.SUBMITTED), "");
});

test("5 ACTIVITY timeline: an attempt that never left the machine is never 'submitted'; an attempt with no broker answer is a recorded attempt; answered rows keep 'submitted'", () => {
  const src = { intents: [{ ...I.NOT_SENT, symbol: "MU", qty: 1 }, { ...I.PENDING1, symbol: "AMD", submitted_at: "2026-10-21T15:01:00+00:00" }, { ...I.PENDING0, symbol: "NVDA" },
                          { ...I.SUBMITTED, symbol: "SNDK", qty: 3 }, { ...I.REJECTED, symbol: "ORCL", qty: 1 }] };
  const texts = PUI.timeline(src).map((e) => e.text);
  for (const want of ["MU · BUY not sent · not sent", "AMD · BUY send attempt recorded · 2 shares", "SNDK · BUY submitted · 3 shares", "ORCL · BUY submitted · 1 shares",
                      "ORCL · BUY rejected · insufficient buying power"]) assert.ok(texts.includes(want), `${want} | ${texts.join(" | ")}`);
  assert.ok(!texts.some((t) => /^(MU|AMD) .*submitted/.test(t)), texts.join(" | "));
  assert.ok(!texts.some((t) => t.startsWith("NVDA")), texts.join(" | "));                      // recorded only: no timestamp of an attempt, nothing invented
});

test("6 Daily Review (QA-M01-06): Entries and Exits count fills, FILLED or a recorded fill quantity, dated by the fill; an attempt, an unanswered send, a rejection or a cancel with nothing filled never counts", () => {
  const exit = (i, id) => ({ ...i, execution_id: id, intent_type: "EXIT", side: "sell" });
  const src = { transitions: [], proposals: [], positions: [], position_events: [], safety_events: [], findings: [], fv_events: [],
                intents: [{ ...I.FILLED, execution_id: "a" }, { ...I.NOT_SENT, execution_id: "b" }, { ...I.PENDING0, execution_id: "c" }, { ...I.PENDING1, execution_id: "d" },
                          { ...I.SUBMITTED, execution_id: "g" }, { ...I.PARTIAL, execution_id: "h" }, { ...I.REJECTED, execution_id: "i" }, { ...I.CANCELED, execution_id: "j" },
                          { ...I.CANCELED, execution_id: "k", filled_qty: 1 }, { ...I.RR, execution_id: "l" },
                          exit(I.NOT_SENT, "e"), exit(I.SUBMITTED, "f"), exit(I.FILLED, "m"), exit(I.REJECTED, "n"), exit(I.CANCELED, "o"), exit(I.PARTIAL, "p"),
                          { ...I.FILLED, execution_id: "q", resolved_at: "2026-10-20T19:00:00+00:00", updated_at: "2026-10-20T19:00:00+00:00" }] };   // filled yesterday
  const dr = PUI.dailyReview(src, EXEC, SAFE, null, DAY);
  assert.deepEqual([dr.entries, dr.exits], [3, 2]);                                                // a (FILLED), h (PARTIAL 1/2), k (canceled after 1 filled); m, p
  const h = PUI.activityHtml(src, EXEC, null, DAY, { safety: SAFE });
  assert.match(h, /<h4>Entries<\/h4><div class="pui-big ">3<\/div>/);                              // the labels the harness pins stay
  assert.match(h, /<h4>Exits<\/h4><div class="pui-big ">2<\/div>/);
  for (const i of [I.PENDING0, I.PENDING1, I.SUBMITTED, I.NOT_SENT, I.REJECTED, I.CANCELED, I.RR]) {
    assert.equal(PUI.dailyReview({ intents: [i] }, EXEC, SAFE, null, DAY).entries, 0, i.state);
  }
});

test("7 Bot Activity: a NOT_SENT, pending or reconciliation-required intent's 'Sent to the broker' step reads as a recorded attempt; the Orders fold counts only rows the broker answered (QA-M01-08)", () => {
  const m = PUI.botActivityModel(ACT, CONN);
  const by = Object.fromEntries(m.orders.map((o) => [o.symbol, o]));
  assert.deepEqual(by.MU.steps.map((s) => s.label), ["Intent recorded (before any broker call)", "Send attempt recorded · not sent", "Not sent: nothing left the machine"]);
  assert.deepEqual(by.NVDA.steps.map((s) => s.label), ["Intent recorded (before any broker call)", "Send attempt recorded · no broker answer yet"]);
  assert.deepEqual(by.SNDK.steps.map((s) => s.label), ["Intent recorded (before any broker call)", "Sent to the broker", "Submitted (received by the broker)", "Partially filled 1/3 @ 100.00"]);
  assert.deepEqual(by.AMD.steps.map((s) => s.label), ["Intent recorded (before any broker call)"]);
  assert.deepEqual(m.orders.map((o) => o.aoStage), ["NOT_SENT", "SENT", "RECORDED", "ATTEMPTED"]);
  assert.equal(ACT.orders[0].steps[1].label, "Sent to the broker");                              // the payload the page holds is not changed
  const html = PUI.botActivityHtml(m, { orders: true });
  assert.match(html, /<summary data-pui-bot-summary="orders">Orders \(1\) · 2 intents not sent · 1 without a broker answer<\/summary>/);
  const mu = html.slice(html.indexOf('data-pui-order="MU"'), html.indexOf('data-pui-order="SNDK"'));
  assert.ok(!mu.includes("Sent to the broker") && mu.includes("Send attempt recorded · not sent"), mu);
  const one = PUI.botActivityHtml(PUI.botActivityModel({ ...ACT, orders: [ACT.orders[1]] }, CONN), {});
  assert.match(one, /<summary data-pui-bot-summary="orders">Orders \(1\)<\/summary>/);           // every intent reached the broker: the title as it was
  const rr = PUI.botActivityModel({ ...ACT, orders: [{ symbol: "ORCL", type: "ENTRY", side: "buy", qty: 1, state: "RECONCILIATION_REQUIRED",
                                                       steps: [S_INTENT, S_SENT, { at: T1, kind: "LOCAL", label: "Reconciliation required: uncertain connection" }] }] }, CONN);
  assert.deepEqual(rr.orders[0].steps.map((s) => s.label), ["Intent recorded (before any broker call)", "Send attempt recorded · broker answer unknown", "Reconciliation required: uncertain connection"]);
  assert.match(PUI.botActivityHtml(rr, {}), /<summary data-pui-bot-summary="orders">Orders \(0\) · 1 without a broker answer<\/summary>/);
  const bad = PUI.botActivityHtml(PUI.botActivityModel({ ...ACT, orders: [{ ...ACT.orders[0], steps: [S_INTENT, S_SENT, { at: T1, kind: "LOCAL", label: "<img src=x onerror=alert(1)>" }] }] }, CONN), { orders: true });
  assert.ok(!bad.includes("<img") && bad.includes("&lt;img src=x onerror=alert(1)&gt;"));
  assert.deepEqual(PUI.aoOrdersTitle(undefined), { uncounted: 0, title: "Orders (0)" });
});

test("8 Decision Flow and history: the backend's attempt_count >= 1 counts, which include NOT_SENT O3 attempts, are named send attempts; the counts stay the backend's", () => {
  const cyc = (oi, os) => PUI.cycleModel({ cycle_id: "SE-x", at: "2026-10-27T19:59:03Z", order_intents: oi, orders_submitted: os });
  const orders = (c) => c.items.find((x) => x.key === "orders").text;
  assert.equal(orders(cyc(1, 1)), "1 order intent · 1 send attempt recorded");
  assert.equal(orders(cyc(2, 0)), "2 order intents · 0 send attempts recorded");
  assert.equal(orders(cyc(1, null)), "1 order intent · send attempts not reported");
  assert.equal(orders(cyc(null, null)), "Not available");
  const t = text(PUI.cycleItemsHtml(cyc(1, 1)));
  assert.ok(t.includes("Orders 1 order intent · 1 send attempt recorded") && !/submitted/i.test(t), t);
  const h = PUI.decisionHistoryModel({ date: "2026-10-27", day: { order_intents: 1, orders: 1, fills: 1 }, cycles: [] }, null);
  const lab = Object.fromEntries(h.strip.map((x) => [x.key, [x.label, x.value]]));
  assert.deepEqual([lab.intents, lab.orders, lab.fills], [["Order intents", "1"], ["Send attempts", "1"], ["Fills", "1"]]);
  assert.ok(!h.strip.some((x) => x.label === "Orders"));
});

test("9 forward session: the count of every intent created that day reads Order intents, never Orders", () => {
  const fwd = { ...ACT, orders: [], forward_session: { trading_date: DAY, recorded: true, cohort: { cohort_id: "FP-1", label: "FP_1" }, health: { status: "HEALTHY", final: false, reasons: [] },
                                                        paper_auto: { spans: [] }, cycles: { recorded: 3, errors: 0, worker_coverage: 1 }, candidates: 2, ready: 1, blocked: 0, orders: 1, fills: 1,
                                                        entered: 1, exited: 0, open_positions: 1, incidents: [] } };
  const t = text(PUI.botActivityHtml(PUI.botActivityModel(fwd, CONN), { forward: true }));
  assert.ok(t.includes("Order intents 1 (1 filled)") && !t.includes("Orders 1 (1 filled)"), t);
});

test("10 Trade Review: the Dismiss note sits by Dismiss, the status line stays NOT SUBMITTED, and the explanation no longer says nothing is submitted", () => {
  assert.equal(R.PROPOSAL_DISMISS_NOTE, NOTE);
  const h = R.proposalHtml(proposal());
  const i = h.indexOf(`<div class="tv-dim" data-prop-dismiss-note>${NOTE}</div>`);
  assert.ok(i > h.indexOf('data-prop="dismiss"') && i < h.indexOf("data-prop-details"), h);
  assert.match(h, /Status <b data-proposal-submission>NOT SUBMITTED<\/b>/);
  assert.ok(R.proposalHtml(proposal({ review_state: "DISMISSED" })).includes("data-prop-dismiss-note"));
  assert.ok(!R.proposalHtml(proposal({ proposal_id: null, status: "NOT_ELIGIBLE", effective_status: "NOT_ELIGIBLE" })).includes("data-prop-dismiss-note"));   // no Dismiss button, no note
  assert.ok(text(h).includes("It is not an entry signal, and reviewing it submits nothing; with Paper Auto on, an entry intent may be recorded from it."), text(h));
  assert.ok(!text(h).includes("nothing is submitted") && !/\b(buy|sell)\b/i.test(text(h)) && !BANNED.test(text(h)));
});

test("11 Trade Review link: an ENTRY intent with the card's proposal_id is named with its stored state; an EXIT intent, another proposal or no data shows nothing", () => {
  const link = (rows) => PUI.aoProposalLink(PID, [rows]);
  assert.deepEqual(link([I.PENDING0]), { stage: "RECORDED", state: "PENDING", text: "Paper Auto recorded an entry intent from this proposal (recorded, not sent, updated 15:00 UTC)." });
  for (const [i, want] of [[I.PENDING1, "send attempt recorded, no broker answer yet"], [I.SUBMITTED, "submitted"], [I.PARTIAL, "partially filled"], [I.FILLED, "filled"], [I.CANCELED, "canceled"],
                           [I.REJECTED, "rejected"], [I.NOT_SENT, "not sent"], [I.RR, "reconciliation required"]]) {
    assert.equal(link([i]).text, `Paper Auto recorded an entry intent from this proposal (${want}, updated 15:00 UTC).`, want);
  }
  assert.equal(link([{ ...I.SUBMITTED, intent_type: "EXIT" }]), null);                           // an exit carries the same proposal_id
  assert.equal(link([{ ...I.PENDING0, proposal_id: "c".repeat(32) }]), null);
  assert.deepEqual([PUI.aoProposalLink(null, [[I.PENDING0]]), PUI.aoProposalLink(PID, []), PUI.aoProposalLink(PID, [null, undefined, [null, undefined]])], [null, null, null]);
  const newest = PUI.aoProposalLink(PID, [[I.PENDING1], [{ ...I.FILLED, updated_at: "2026-10-21T15:05:00+00:00" }]]);
  assert.deepEqual([newest.stage, newest.state], ["SENT", "FILLED"]);                            // the newest stored update wins across sources
  assert.equal(link([{ ...I.PENDING0, updated_at: null }]).text, "Paper Auto recorded an entry intent from this proposal (recorded, not sent).");
  assert.equal(PUI.aoRenderProposalLink(), undefined);                                           // no document under Node: nothing is touched
});

test("12 TRADE Agent card: the executor's own latest result stands above the page's labelled pre-check; the pre-check keeps its title first and its attributes", () => {
  const h = PUI.cardsHtml({ ...CTX, exec: AUTO, aoAct: { tickers: [ROW] }, aoConn: CONN });
  assert.ok(h.includes('data-pui-exec-latest="BLOCKED"'));
  assert.equal(text(exeOf(h)), "Executor's own result: Entry blocked · Entry blocked: broker already holds 1 AAPL · evaluated 14:54:30 UTC · latest cycle");
  assert.ok(h.indexOf("data-pui-exec-latest=") < h.indexOf("data-pui-exec="));
  assert.equal(text(preOf(h)), "Entry allowed when every check passes · this page's pre-check");
  assert.ok(h.includes('data-pui-exec="ok" data-pui-blocker="ALLOWED"'));
  const off = PUI.cardsHtml({ ...CTX, aoAct: { tickers: [] } });
  assert.equal(text(preOf(off)), "Automatic entry off · Monitor only: no order is sent. Paper Auto would allow automatic paper entries. · this page's pre-check");
  assert.equal(text(exeOf(off)), "Executor's own result: No result · No executor row for AAPL in the Bot Activity read.");
  const nl = PUI.cardsHtml({ ...CTX, aoAct: null });
  assert.ok(nl.includes('data-pui-exec-latest="NOT_LOADED"'));
  assert.equal(text(exeOf(nl)), "Executor's own result: Not loaded · Bot Activity has not been read on this page yet.");
  const s = PUI.cardsHtml({ ...CTX, aoAct: { tickers: [SETUP_ROW] } });
  // QA-M01-07: a setup-state row is the setup state, not an executor evaluation: headed as such, its sentence on the card
  assert.equal(text(exeOf(s)), "Setup state: Ready · Monitor only · READY, but the bot is in Monitor only: entries are not evaluated. · setup checked 14:50:00 UTC");
  assert.ok(exeOf(s).includes('title="READY, but the bot is in Monitor only: entries are not evaluated."'));
  // an ENTRY_INTENT row reads Entry intent with the intent's own state words (the backend's label is "Entry order")
  const ent = { ...ROW, status: "ENTRY_INTENT", label: "Entry order", text: "Entry order: not sent", reasons: [] };
  const e = PUI.cardsHtml({ ...CTX, exec: AUTO, aoAct: { tickers: [ent] }, aoConn: CONN });
  assert.equal(text(exeOf(e)), "Executor's own result: Entry intent · not sent · evaluated 14:54:30 UTC · latest cycle");
  assert.equal(PUI.aoExecutorResult({ tickers: [{ ...ent, text: "Entry order: submitted (broker status accepted)" }] }, CONN, "AAPL").text, "submitted (broker status accepted)");
  assert.ok(!text(exeOf(e)).includes("Entry order"), text(exeOf(e)));
  const stale = PUI.cardsHtml({ ...CTX, exec: AUTO, aoAct: { tickers: [ROW] }, aoConn: { ...CONN, error: "timeout" } });
  assert.ok(text(exeOf(stale)).endsWith("· latest cycle · last Bot Activity read failed; this is the earlier read"), text(exeOf(stale)));
  const bad = PUI.cardsHtml({ ...CTX, exec: AUTO, aoAct: { tickers: [{ ...ROW, label: "<b>x</b>", text: "<img src=x onerror=alert(1)>" }] } });
  assert.ok(!bad.includes("<img") && bad.includes("&lt;img src=x onerror=alert(1)&gt;") && !bad.includes("<b>x</b>"));
  assert.ok(!PUI.cardsHtml({ ...CTX, dom: WATCH_DOM, aoAct: { tickers: [ROW] } }).includes("data-pui-exec-latest"));   // only beside the READY execution line
  const early = PUI.aoExecutorResult({ tickers: [{ ...ROW, scope: "EARLIER_CYCLE" }] }, CONN, "AAPL");
  assert.equal(early.when, "evaluated 14:54:30 UTC · earlier cycle, not re-evaluated since");
  // M2b (Final Review m2a5 L-3, design Appendix A.4): ENGINE's rule, a read over 30 s old is last known; at 30 s it is current; a failed read says so
  const T = Date.UTC(2026, 9, 21, 15, 6, 0);
  assert.equal(PUI.aoExecutorResult({ tickers: [ROW] }, { okAt: T - 30000, error: null }, "AAPL", T).when.includes("last known"), false);
  assert.ok(PUI.aoExecutorResult({ tickers: [ROW] }, { okAt: T - 30001, error: null }, "AAPL", T).when.endsWith("last known: the Bot Activity read is over 30 s old"));
  assert.ok(PUI.aoExecutorResult({ tickers: [] }, { okAt: T - 60000, error: null }, "AAPL", T).when.endsWith("over 30 s old"));   // the no-row case too
  assert.ok(PUI.aoExecutorResult({ tickers: [ROW] }, { okAt: T - 60000, error: "x" }, "AAPL", T).when.endsWith("last Bot Activity read failed; this is the earlier read"));
});

test("13 Why?: the Execution line is labelled as this page's pre-check", () => {
  assert.equal(PUI.whyModel({ ...CTX, dom: WATCH_DOM }).sections[6][1][1], "Execution: Automatic entry off - Monitor only: no order is sent. Paper Auto would allow automatic paper entries. (this page's pre-check)");
  assert.ok(PUI.whyModel(CTX).sections[6][1][1].endsWith("(this page's pre-check)"));
});

test("14 POSITIONS summary: the BOT_ENTRY count is named when there is one", () => {
  const ACC = { state: "LOADED", account_label: "Alpaca PAPER account", source_label: "x", freshness: { status: "FRESH", label: "Account data: Fresh" }, refreshed_at: T0, message: "",
                positions: [{ symbol: "F", qty: "1", management: "EXTERNAL", management_label: "External · not managed by the bot", management_text: "", managed: false }] };
  const sum = (counts) => text(PUI.accountPositionsHtml({ ...ACC, counts }));
  assert.ok(sum({ bot: 1, bot_entry: 1, external: 1 }).includes("1 bot-managed · 1 bot entry in progress · 1 external (the bot never trades or exits these"), sum({ bot: 1, bot_entry: 1, external: 1 }));
  assert.ok(sum({ bot: 0, bot_entry: 0, external: 1 }).includes("0 bot-managed · 1 external (") && !sum({ bot: 0, bot_entry: 0, external: 1 }).includes("bot entry in progress"));
  assert.ok(!sum({ bot: 0, external: 1 }).includes("bot entry in progress"));
});

test("15 wording: no new text carries advice, a banned word or a promise that an order will be sent", () => {
  const texts = [...Object.entries(PUI.AGENT).filter(([k]) => k.startsWith("ENTERING_") || k.startsWith("EXITING")).map(([, v]) => v[1]), R.PROPOSAL_DISMISS_NOTE, R.EXPLAIN_PROPOSAL,
                 ...["NONE", "RECORDED", "ATTEMPTED", "UNKNOWN", "SENT", "PARTIAL", "UNREPORTED"].flatMap((st) => Object.values(PUI.aoExitLines({ stage: st, state: "RECONCILIATION_REQUIRED", last: "REJECTED" }))),
                 ...CARDS.map(([, c]) => text(cardOf(PUI.cardsHtml({ ...CTX, card: c }), "position"))), ...CARDS.map(([, c]) => PUI.whyModel({ ...CTX, card: c }).question),
                 PUI.aoSendNote(I.PENDING0), PUI.aoSendNote(I.PENDING1), PUI.aoOrdersTitle(PUI.botActivityModel(ACT, CONN).orders).title,
                 ...PUI.botActivityModel(ACT, CONN).orders.flatMap((o) => o.steps.map((s) => s.label)), PUI.cycleModel({ cycle_id: "x", at: T0, order_intents: 2, orders_submitted: 1 }).items[8].text,
                 ...[null, { tickers: [] }, { tickers: [ROW] }, { tickers: [SETUP_ROW] }].flatMap((a) => { const r = PUI.aoExecutorResult(a, { error: "x" }, "AAPL"); return [r.label, r.text, r.when]; }),
                 ...[I.PENDING0, I.PENDING1, I.SUBMITTED, I.FILLED, I.NOT_SENT, I.RR].map((i) => PUI.aoProposalLink(PID, [[i]]).text),
                 text(preOf(PUI.cardsHtml(CTX))), PUI.whyModel(CTX).sections[6][1][1]];
  for (const t of texts) assert.ok(!BANNED.test(t) && !PROMISE.test(t), t);
});

test("16 source: the Task AO M1 helpers name only ao* identifiers and use no network, timer, storage or markup sink; no marker comment is added", () => {
  const JS = fs.readFileSync(path.join(FRONT, "product_ui.js"), "utf8");
  const head = "  // Task AO M1 (AO-3, AO-6), execution-state accuracy", tail = "  // Task AO M1: end of the execution-state accuracy helpers";
  const start = JS.indexOf(head), end = JS.indexOf(tail);
  assert.ok(start > 0 && end > start && JS.indexOf(head, start + 1) < 0 && JS.indexOf(tail, end + 1) < 0);
  const code = JS.slice(start, end).replace(/\/\/.*$/gm, "");
  assert.doesNotMatch(code, /innerHTML|insertAdjacentHTML|outerHTML|fetch\(|\/api\/|setInterval\(|setTimeout\(|localStorage|sessionStorage|WebSocket|EventSource|XMLHttpRequest|\.src\s*=|\.href\s*=/);
  const names = [...code.matchAll(/\b(?:function|const|let|var)\s+([A-Za-z_$][\w$]*)/g)].map((m) => m[1]);
  assert.ok(names.length >= 9 && names.every((n) => n.startsWith("ao")), names.join(","));
  for (const line of JS.split("\n").filter((l) => l.includes("Task AO M1"))) {
    assert.doesNotMatch(line, /^\s*(#|\/\/|<!--)\s*(>>>|<<<)/, line);
    for (const m of line.replace(/\/\/.*$/, "").matchAll(/\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)/g)) assert.ok(m[1].startsWith("ao") || m[1] === "exe", line);   // exe: whyModel's own line, which only gained its pre-check words
  }
  assert.equal((JS.match(/\bfetch\(/g) || []).length, 1);                                        // the shell's single read site (getJson) is unchanged
});
