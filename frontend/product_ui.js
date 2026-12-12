// Stage 6.1.1 — PRODUCT UI. Four primary sections (TRADE · POSITIONS · ACTIVITY · MORE) layered over the existing dashboard: the legacy tab
// bar is hidden, every legacy workspace stays reachable through MORE, TRADE opens by default on the Trader View with a persistent status bar
// (PAPER · MARKET · SYSTEM · AUTO), an Agent / Setup card (WATCHING · READY · ENTERING · IN TRADE · EXITING · CLOSED · ENTRY FAILED · NEEDS
// ATTENTION), a Position card, a Risk card with the Automation / Trading Controls (Paper Auto, Pause / Resume New Trades, Emergency Stop /
// Clear Emergency Stop), a compact chart empty state and one diagnostics line; the legacy panels become "View details".
// Display only: every number comes from the existing read-only state (Paper Bot, Risk Controls, Trader View) or the existing GET routes. Every
// action delegates to the existing Risk Controls / Paper Bot buttons (the same POSTs, the same persisted semantics): Paper Auto enable and Clear
// Emergency Stop keep their legacy two-click confirmation (the shell shows the explanation first, then performs the legacy clicks), Emergency Stop
// gets an explanatory confirmation in front of the legacy one-click button, Disable Auto / Pause / Resume are direct. Nothing here decides a state
// or forces one: SYSTEM HEALTHY / DEGRADED / STOPPED and every control status are display summaries of the gate, account, cash-flow,
// reconciliation and attention fields. Loaded as a classic script (window.ProductUI) and required by the node tests.
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module && module.exports) module.exports = api;
  root.ProductUI = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";
  const G = typeof globalThis !== "undefined" ? globalThis : (typeof window !== "undefined" ? window : {});
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const words = (x) => (x == null || x === "" ? "" : String(x).replace(/_/g, " ").toLowerCase());
  const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);
  const num = (x) => { const n = Number(x); return x == null || x === "" || !isFinite(n) ? null : n; };
  const money = (x) => { const n = num(x); return n == null ? "—" : `${n > 0 ? "+" : ""}${n.toFixed(2)}`; };
  const hm = (iso) => (iso ? String(iso).slice(11, 16) : "—");
  const day = (iso) => (iso ? String(iso).slice(0, 10) : "");

  const NAV = [{ id: "trade", label: "TRADE", host: "trader" }, { id: "positions", label: "POSITIONS", host: "paper" }, { id: "activity", label: "ACTIVITY", host: "alerts" }, { id: "more", label: "MORE", host: "settings" }];
  const HOST_OF = { trader: "trade", paper: "positions", alerts: "activity", settings: "more" };
  const TAGLINE = "Paper trading only. Strategy and risk decisions are deterministic. Live trading is disabled.";
  const DEFAULT = "trade";
  const MAX_HOLD_DEFAULT = 5;
  const PENDING_GRACE_MS = 8000;                                               // "Loading candles" longer than this is shown as unavailable
  const CONFIRM_MS = 20000;                                                    // an open confirmation panel closes by itself
  // the user-facing state model: the Stage 6.0 card keys / Stage 5.8 setup states mapped for display only (the backend state machines are untouched)
  const AGENT = { WATCHING: ["WATCHING", "Waiting for setup conditions"], READY: ["READY", "Eligible for entry review"], ENTERING: ["ENTERING", "Order submitted. Waiting for broker reconciliation."],
                  IN_TRADE: ["IN TRADE", "Existing trade continues. Exit conditions monitored."], EXITING: ["EXITING", "Exit required."], CLOSED: ["CLOSED", "Trade completed."],
                  ATTENTION: ["NEEDS ATTENTION", "Manual review required"], STOPPED: ["NEEDS ATTENTION", "New automatic entries stopped by risk controls"],
                  KILLED: ["NEEDS ATTENTION", "New entries stopped by risk controls"], NONE: ["WATCHING", "Waiting for setup conditions"],
                  ENTRY_FAILED: ["ENTRY FAILED", "No position opened. No automatic replacement order."],
                  // Task AO M1 (AO-3): an ENTERING card whose entry intent has no broker answer yet never reads "Order submitted" (aoEnteringKey)
                  ENTERING_RECORDED: ["ENTERING", "Entry intent recorded, not sent to the broker."], ENTERING_ATTEMPTED: ["ENTERING", "Send attempt recorded. No broker answer yet."],
                  ENTERING_OPEN: ["ENTERING", "Entry intent recorded. No broker answer yet."],
                  // Task AO M1 fix (QA-M01-03): an EXITING card's words come from its open EXIT intent (aoExitModel); "submitted" only once the broker answered
                  EXITING_NONE: ["EXITING", "Exit required. No exit order working."], EXITING_RECORDED: ["EXITING", "Exit intent recorded, not sent to the broker."],
                  EXITING_ATTEMPTED: ["EXITING", "Exit attempt recorded. No broker answer yet."], EXITING_UNKNOWN: ["EXITING", "Exit attempt recorded. Broker answer unknown."],
                  EXITING_SENT: ["EXITING", "Exit order submitted. Waiting for the fill."], EXITING_PARTIAL: ["EXITING", "Exit order partly filled. Waiting for the rest."],
                  EXITING_UNREPORTED: ["EXITING", "Exit required. Exit order state not reported."] };
  const SETUP_TO_AGENT = { WATCH: "WATCHING", READY: "READY", INVALIDATED: "WATCHING", NONE: "WATCHING" };
  const SAFETY_TEXT = { TRADING_ALLOWED: "Trading allowed", NO_NEW_ENTRIES: "New automatic entries paused", HALTED: "New automatic entries stopped", UNKNOWN: "Risk status unknown" };   // the fallback: the words come from the server's state_label (risk controls panel design 3.1)
  const SAFETY_CLS = { TRADING_ALLOWED: "ok", NO_NEW_ENTRIES: "warn", HALTED: "bad", UNKNOWN: "bad" };
  const KILL_LABEL = "New entries stopped";                                      // HALTED by the kill: the server's own label since the order gate (panel design section 4)
  const ACCOUNT_TEXT = { FRESH: "Account data fresh", STALE: "Account data stale", STARTING: "Account data checking", UNAVAILABLE: "Account data unavailable", DISABLED: "Account refresh disabled" };
  const CASH_TEXT = { FRESH: "fresh", STALE: "stale", UNAVAILABLE: "unavailable", AMBIGUOUS: "unclear" };
  const SYSTEM_CLS = { HEALTHY: "ok", DEGRADED: "warn", STOPPED: "bad", UNCERTAIN: "warn", UNKNOWN: "" };
  // the control vocabulary (display) and the explanations shown before an action is delegated to the legacy button
  const AUTO_ON_TEXT = "Automatic paper entries enabled.";
  const AUTO_OFF_TEXT = "Monitoring only. No new automatic entries.";
  const AUTO_OFF_NOTE = "Positions the bot manages keep their exit rules unless they need attention.";
  const AUTO_OFF_POSITION = "New automatic entries are disabled. Existing position monitoring continues.";
  const STOP_ACTIVE_HEAD = "EMERGENCY STOP ACTIVE";
  const STOP_ACTIVE_TEXT = "New entries blocked.";
  const STOP_ACTIVE_NOTE = "Bot exit rules keep running while a position is monitored. A position marked Needs attention gets no automatic exit.";
  const STOP_POSITION = "No new entries. Bot exit rules keep running for this position unless it needs attention.";
  const PAUSED_NOTE = "Bot exit rules keep running while a position is monitored. A position marked Needs attention gets no automatic exit.";
  // risk controls panel (RISK_CONTROLS_PANEL_DESIGN.md 3.4, section 4, section 5): a page that could not read the gate never claims a state; the
  // server's own UNKNOWN says what it blocks; the status bar keeps an Emergency Stop and says when part of the page did not load. The strings are
  // the "After the order-gate PR" column: the Emergency Stop order gate refuses manual paper BUYs and checks a SELL; a Pause, the daily-loss
  // halt and unavailable daily-loss data do not block manual paper orders (C-1), and the kill case never says so
  const STOP_ROW_TEXT = "Blocks new automatic entries and manual paper BUYs once saved. Nothing at Alpaca is cancelled.";
  const UNKNOWN_EXPLAIN = "Automatic entries are blocked. Manual paper orders are refused if the Emergency Stop state cannot be read. While Emergency Stop is active, BUYs are refused and a SELL is checked.";
  const MANUAL_NOT_BLOCKED = { pause: "A Pause does not block manual paper orders.", daily: "The daily-loss halt does not block manual paper orders.",
                               unavailable: "Unavailable daily-loss data does not block manual paper orders." };
  const UNCERTAIN_TEXT = "Could not confirm the current state.";
  const CHECKING_TEXT = "Checking risk controls…";                                // section 5 row 1: the first read is still on its way; no message
  const AUTO_UNCERTAIN_NOTE = "Auto is armed; the risk status could not be confirmed.";
  const BANNER_TEXT = "Emergency Stop unavailable on this page. Page scripts did not load. Use the fallback command.";
  const PARTIAL_TEXT = "Part of this page did not load. Emergency Stop still works from this bar.";
  const ACTION_NAMES = { stop: "Emergency Stop", pause: "Pause", resume: "Resume", clear: "Clear Emergency Stop" };
  // J-04 (design 2.1 Part D): the Stop's slow and failed outcomes name what the saved-state reads found, and NOT confirmed carries the fallback
  const STOP_SLOW_MS = 10000;
  const STOP_NOT_SAVED_TEXT = "Emergency Stop not saved yet. Checking the saved state every 2 s.";
  const STOP_CHECKING_SAVED_TEXT = "Checking whether the Emergency Stop was saved…";
  const STOP_NOT_CONFIRMED_TEXT = "Emergency Stop NOT confirmed. Press it again. If it stays NOT confirmed, run the fallback command (status bar, or README › Emergency Stop fallback).";
  const STOP_NOT_CONFIRMED_BAR_TEXT = "Emergency Stop NOT confirmed. Press it again. If it stays NOT confirmed, run the fallback command:";
  const PANELS_PAUSED_TEXT = "Other dashboard panels are paused while the Emergency Stop is sent.";
  const f2Post = (port) => `curl.exe -sS --max-time 60 -X POST http://127.0.0.1:${port}/api/execution-safety/emergency-stop -H "X-Stock-Agent-Intent: dashboard" -H "Content-Type: application/json" -d "{}"`;
  const f2Read = (port) => `(curl.exe -sS --max-time 15 http://127.0.0.1:${port}/api/execution-safety/latch -H "X-Stock-Agent-Intent: dashboard" | ConvertFrom-Json).kill_active`;
  const clockOf = (ms) => { const d = ms == null ? null : new Date(ms); return d && !isNaN(d.getTime()) ? `${d.toISOString().slice(11, 16)} UTC` : "—"; };
  const AUTO_PENDING_TEXT = "Checking Paper Auto status…";
  const AUTO_UNKNOWN_TEXT = "Paper Auto status unavailable";
  const AUTO_ARMED_NOTE = "Auto is armed, but safety currently blocks new entries.";
  const AUTO_TIMEOUT_MS = 20000;                                               // a pending Paper Auto action without a status answer becomes "unavailable"
  const CONFIRM = {
    "auto-on": { title: "Enable Paper Auto?", text: "You are enabling automatic Alpaca PAPER trading. New eligible entries may be submitted automatically when all strategy and risk conditions pass. Live trading remains disabled.",
                 ok: "Confirm: enable Paper Auto", cls: "go" },
    stop: { title: "Emergency Stop?", text: "Once saved, this blocks new automatic entries and manual paper BUYs. An order already being sent can still reach Alpaca. Orders already at Alpaca are not cancelled. Bot exit rules keep running while a position is monitored. A manual SELL of an existing long may be possible within the usual limits, including 20 confirmed orders a day, but is refused for a position the bot manages. The stop stays active until cleared manually.",
            ok: "Confirm Emergency Stop", cls: "stop" },
    clear: { title: "Clear Emergency Stop?", text: "This removes the emergency-stop latch. Trading resumes only if all safety checks pass.", ok: "Confirm: clear Emergency Stop", cls: "danger" },
  };
  // MORE (Stage 6.1.2): three groups only - Research / System / Settings - each a collapsed fold (progressive disclosure). Nothing is deleted: the Strategy
  // Lab registry is the research entry, the legacy rule builder / backtests and the research tabs sit under Research, the legacy tools under System ›
  // Diagnostics, Robinhood only there. The Strategy Lab's own workspaces are listed inside the registry panel (read from its sub-navigation at run time).
  const MORE = [
    { id: "research", title: "Research", text: "Strategy Lab, backtests, research history.",
      items: [{ action: "lab", label: "Strategy Lab" }, { tab: "strategy", label: "Backtests (rule builder, legacy lab)" }, { tab: "history", label: "Research History" }, { tab: "setups", label: "Research Setups" }] },
    { id: "system", title: "System", text: "Broker connection, data sources, validation, diagnostics, logs.",
      items: [{ action: "health", label: "Broker Connection" }, { action: "data", label: "Data Sources" }, { href: "forward_validation.html", label: "Forward Validation" },
              { action: "diagnostics", label: "Diagnostics", tools: [{ tab: "overview", label: "Market dashboard" }, { tab: "agent", label: "AI Agent" }, { tab: "watchlist", label: "Watchlist editor" },
                                                                   { tab: "daily", label: "Daily Review (research)" }, { tab: "review", label: "Trader Review" }, { tab: "portfolio", label: "Portfolio (Robinhood, read only)" }] },
              { action: "logs", label: "Logs" }] },
    { id: "settings", title: "Settings", text: "Risk, automation, notifications. Read only here; configured server-side.",
      items: [{ action: "risk", label: "Risk" }, { action: "automation", label: "Automation" }, { action: "notifications", label: "Notifications" }, { action: "settings", label: "Advanced configuration" }] },
  ];
  // legacy deep links (the old tab names and the old bookmarks) mapped to the product sections; the four product hashes map to themselves. A hash that is not
  // listed (e.g. #daily-brief, consumed by brief_delivery.js) is left to its legacy consumer.
  const LEGACY_LINKS = {
    trade: { section: "trade" }, positions: { section: "positions" }, activity: { section: "activity" }, more: { section: "more" },
    portfolio: { section: "positions" }, paper: { section: "activity", filter: "trades" }, "paper-trades": { section: "activity", filter: "trades" },
    trader: { section: "trade" }, "trader-view": { section: "trade" }, watchlist: { section: "trade" }, overview: { section: "trade" }, dashboard: { section: "trade" },
    alerts: { section: "activity" }, daily: { section: "activity" }, "daily-review": { section: "activity" }, review: { section: "activity" },
    strategy: { section: "more", more: "lab" }, "strategy-lab": { section: "more", more: "lab" }, setups: { section: "more", more: "lab" }, history: { section: "more", more: "research" },
    agent: { section: "more", more: "diagnostics" }, settings: { section: "more", more: "settings" }, "forward-validation": { section: "more", more: "system" }, validation: { section: "more", more: "system" },
  };
  const FILTERS = [["all", "All"], ["trades", "Trades"], ["safety", "Safety"], ["system", "System"], ["research", "Research"]];
  const GROUP_OF = { setup: "research", proposal: "trades", order: "trades", fill: "trades", position: "trades", exit: "trades", attention: "safety", safety: "safety", reconciliation: "system", validation: "system" };
  // the presentation-only priority order of the TRADE focus strip (no backend decision changes): a system problem outranks a stock
  const PRIORITY = ["ATTENTION", "EXIT", "POSITION_ATTENTION", "DEGRADED", "IN_TRADE", "REVIEWABLE", "READY", "WATCHING", "MARKET"];
  const READY_NOTE = "READY means the setup is eligible. Execution eligibility is decided separately by the safety gate and the entry controls.";
  const NO_SCORE = "No opportunity score: one strategy, no cross-strategy ranking yet.";
  const NO_SUPPORT = "No other strategy evaluated.";
  const state = { section: null, legacyTab: null, timer: null, fetchTimer: null, posDetails: null, posData: null, actData: null, limits: null, booted: false, error: null,
                  whyOpen: false, riskOpen: false, posOpen: false, sysOpen: false, diagOpen: false, pendingSince: null, chartForced: null, chartKind: null, confirm: null, confirmTimer: null,
                  autoPending: null, autoError: null, autoWatch: null, botObserver: null,
                  // Stage 6.1.2: the strategy registry and the frozen controls (read once), the per-symbol terminal state behind Why? (on demand, 10 s cache), the WHY technical fold,
                  // the ACTIVITY filter, the MORE fold state, the open MORE panel and the Strategy Lab detail
                  registry: null, registryBusy: false, registryFailedAt: null, frozen: null, frozenBusy: false, frozenFailedAt: null, terminal: {}, terminalBusy: false, techOpen: false, filter: "all", moreOpen: {}, moreAction: null,
                  labDetail: null, labError: null,
                  // Stage 6.8: the account's positions (POSITIONS) and the Bot Activity read (TRADE): the payload, this page's connection, the open folds
                  acctPos: null, acctPosError: null, botAct: null, botConn: null, botBusy: false, botReadAt: null, botOpen: {},
                  // Stage 6.9: the unified portfolio (Alpaca PAPER + Robinhood READ ONLY)
                  unified: null, unifiedError: null, unifiedBusy: false, unifiedReadAt: null,
                  // Stage 6.10C: TRADE › Decision Flow (the latest cycle, 15 s self-throttle) and ACTIVITY › Decision history (the day, a reconstructed cycle, the
                  // explain form and its answer): payloads, read state, open folds and rows, the last rendered HTML, the harness fixtures
                  df: null, dfConn: null, dfBusy: false, dfReadAt: null, dfOpen: {}, dfRows: {}, dfHtml: null, dfForced: null,
                  dh: null, dhError: null, dhBusy: false, dhDate: null, dhOpen: {}, dhRows: {}, dhCycle: null, dhHtml: null, dhForced: null,
                  dxForm: null, dxAnswer: null, dxSeq: 0, dxHtml: null };

  // ---------------------------------------------------------------- pure models ------------------------------------------------------
  function agentModel(card, setupState, safetyState, exec, uncertain, kill) {
    const failed = !!(card && card.key === "ATTENTION" && card.state === "FAILED" && card.shares == null);   // a rejected / cancelled / unsent entry today, no position
    const key = failed ? "ENTRY_FAILED" : card && card.key && card.key !== "NONE" ? card.key : (SETUP_TO_AGENT[setupState] || "WATCHING");
    const [label, text] = AGENT[key === "ENTERING" ? aoEnteringKey(card) : key === "EXITING" ? `EXITING_${aoExitModel(card).stage}` : key] || AGENT.WATCHING;   // Task AO M1 (AO-3): the intent's own stage picks the words
    const stopped = !uncertain && (safetyState === "HALTED" || safetyState === "UNKNOWN");                // an uncertain page never claims a stop (design 3.4)
    const killOn = stopped && safetyState === "HALTED" && !!kill;                                       // the kill also refuses manual paper BUYs (order gate)
    const attention = !!(exec && exec.attention);
    let out = { key, label, text, cls: label.toLowerCase().replace(/ /g, "-") };
    if (key === "EXITING") out.aoExit = aoExitModel(card);                             // Task AO M1 fix (QA-M01-03): the exit side's stage, for setupLines
    if (attention && key !== "ATTENTION" && key !== "ENTRY_FAILED") out = { key: "ATTENTION", label: "NEEDS ATTENTION", text: (exec.attention_reasons && exec.attention_reasons[0]) || "Manual review required", cls: "needs-attention" };
    else if (stopped && !["IN_TRADE", "EXITING", "ENTERING", "ATTENTION", "ENTRY_FAILED"].includes(key)) out = { key: "STOPPED", label: "NEEDS ATTENTION", text: safetyState === "UNKNOWN" ? SAFETY_TEXT.UNKNOWN : killOn ? AGENT.KILLED[1] : AGENT.STOPPED[1], cls: "needs-attention", kill: killOn };
    if (card && card.line && ["EXITING", "CLOSED", "ATTENTION"].includes(key) && out.key === key) out.text = card.line;
    return out;
  }

  // the setup line under the Agent state: plain words from the stored setup state; a count only from the engine's own blocker list (never invented)
  function setupLines(agent, dom) {
    const s = (dom && dom.setupState) || null;
    const blockers = (dom && dom.blockers) || [];
    switch (agent.key) {
      case "READY": return { line: "Setup conditions met", sub: "" };
      case "ENTERING": return { line: "", sub: "" };                                      // the state line already says what the entry intent is (sent, a recorded attempt, recorded only)
      case "IN_TRADE": return { line: "", sub: "" };                                      // "Existing trade continues …" is the state line
      case "EXITING": return aoExitLines(agent.aoExit);                                    // Task AO M1 fix (QA-M01-03): what the exit order is, from the exit intent
      case "CLOSED": return { line: "Watching for the next setup", sub: "" };
      case "ENTRY_FAILED": return { line: "Watching for the next setup", sub: "" };
      case "ATTENTION": case "STOPPED": return { line: "Setup · on hold", sub: "" };
      default:
        if (s === "WATCH") return { line: "Setup · Watching", sub: blockers.length ? `${blockers.length} condition${blockers.length === 1 ? "" : "s"} outstanding` : "Waiting for conditions" };
        if (s === "INVALIDATED") return { line: "Setup · Invalidated", sub: "Waiting for a new setup" };
        if (s === "NONE") return { line: "Setup · No active setup", sub: "" };                  // the state line already says it is waiting
        return { line: "Setup", sub: "Waiting for conditions" };
    }
  }

  // what an existing position needs to hear when automation is off or the emergency stop is active (display only; the backend keeps monitoring it)
  function positionNote(card, exec, safety) {
    const live = !!(card && ["IN_TRADE", "EXITING"].includes(card.key));
    if (!live) return "";
    const k = (safety && safety.kill_switch) || {};
    if (k.active) return STOP_POSITION;
    if (exec && exec.mode && exec.mode !== "PAPER_AUTO") return AUTO_OFF_POSITION;
    return "";
  }

  // Paper Auto for the header segment AND the control row: ON only when the authoritative status says PAPER_AUTO, OFF when it says MONITOR_ONLY, a
  // pending state while a confirmed action is being re-read, unavailable when no status is loaded; a failed action keeps OFF and shows the backend text
  function autoFailureText(err) {
    const s = String(err || "").trim();
    if (!s) return "";
    let m = /^Enable Paper Auto failed \((.*)\)\.?$/s.exec(s);
    if (m) return `Could not enable Paper Auto. ${m[1]}`;
    m = /^Stop New Trades failed \((.*)\)\.?$/s.exec(s);
    if (m) return `Could not disable Paper Auto. ${m[1]}`;
    m = /^Paper bot status unavailable \((.*)\)\.?$/s.exec(s);
    if (m) return `${AUTO_UNKNOWN_TEXT} (${m[1]})`;
    return s;
  }
  function autoModel(exec, safety, pending, error) {
    const mode = exec && exec.mode;
    const st = (safety && safety.state) || (exec && exec.safety_state) || null;
    const failure = autoFailureText(error);
    if (pending) return { key: "PENDING", label: "…", header: "AUTO …", cls: "", text: AUTO_PENDING_TEXT, action: null, actionLabel: "", failure: "" };
    if (!mode) return { key: "UNKNOWN", label: "—", header: "AUTO —", cls: "", text: failure || AUTO_UNKNOWN_TEXT, action: null, actionLabel: "", failure: "" };
    if (mode === "PAPER_AUTO") return { key: "ON", label: "ON", header: "AUTO ON", cls: "ok", text: `${AUTO_ON_TEXT}${checkingSafety(safety) ? "" : safety && safety.uncertain ? ` ${AUTO_UNCERTAIN_NOTE}` : st && st !== "TRADING_ALLOWED" ? ` ${AUTO_ARMED_NOTE}` : ""}`, action: "auto-off", actionLabel: "Disable Auto", failure };
    return { key: "OFF", label: "OFF", header: "AUTO OFF", cls: "", text: `${AUTO_OFF_TEXT} ${AUTO_OFF_NOTE}`, action: "auto-on", actionLabel: "Enable Paper Auto", failure };
  }

  // SYSTEM HEALTHY / DEGRADED / STOPPED: a display summary of the existing dependencies, in precedence order; every item stays listed in the detail
  function systemModel(exec, safety) {
    const st = (safety && safety.state) || (exec && exec.safety_state) || null;
    const unc = !!(safety && safety.uncertain);                                   // risk controls panel (design 3.4): the page could not read the gate
    const acct = (exec && exec.account_data) || {};
    const cash = acct.cash_flow || null;
    const items = [];
    if (unc) items.push({ key: "gate", level: "warn", text: `Safety gate: ${uncText(safety)}`, reason: safety.lastKnown ? `last known: ${safety.lastKnown.label}` : "" });
    else if (st) items.push({ key: "gate", level: SAFETY_CLS[st] || "bad", text: `Safety gate: ${safetyLabel(safety, st)}`, reason: (safety && safety.reason_text) || "" });
    for (const r of (exec && exec.attention_reasons) || []) items.push({ key: "attention", level: "bad", text: `Needs attention: ${words(r)}` });
    if (acct.status) items.push({ key: "account", level: acct.status === "FRESH" ? "ok" : "warn", text: ACCOUNT_TEXT[acct.status] || `Account data ${words(acct.status)}` });
    if (cash && cash.status) items.push({ key: "cash", level: cash.status === "FRESH" ? "ok" : "warn", text: `Cash-flow data ${CASH_TEXT[cash.status] || words(cash.status)}` });
    if (exec && exec.reconciliation_healthy != null) items.push({ key: "recon", level: exec.reconciliation_healthy ? "ok" : "bad", text: exec.reconciliation_healthy ? "Reconciliation healthy" : "Reconciliation needs a look" });
    const execStop = !!(exec && exec.attention), gateStop = !unc && (st === "HALTED" || st === "UNKNOWN");
    const loaded = !!exec && !!st && (!checkingSafety(safety) || execStop);         // the first read still on its way: "SYSTEM —", never a guess (an executor stop still shows)
    const level = !loaded ? "UNKNOWN" : execStop || gateStop ? "STOPPED" : unc ? "UNCERTAIN" : items.some((i) => i.level !== "ok") ? "DEGRADED" : "HEALTHY";
    const primary = items.find((i) => i.level === "bad") || items.find((i) => i.level === "warn") || null;
    // section 4: "SYSTEM STOPPED" overclaimed; the bar names what is stopped, and an unknown or uncertain gate says so
    const killOn = gateStop && st === "HALTED" && killOf(safety);                  // after the order-gate PR the kill also refuses manual paper BUYs
    const text = !loaded ? "SYSTEM —" : level === "STOPPED" ? (gateStop && st === "UNKNOWN" && !execStop ? "RISK STATUS UNKNOWN" : killOn ? "NEW ENTRIES STOPPED" : "NEW AUTOMATIC ENTRIES STOPPED")
      : level === "UNCERTAIN" ? (aoRiskNotLoaded(safety) ? "RISK STATUS NOT LOADED YET" : "RISK STATUS UNCERTAIN") : `SYSTEM ${level}`;   // Task AO M2a (AO-5): a panel that never mounted made no read
    return { level, loaded, text, cls: SYSTEM_CLS[level], items, primary: primary ? (primary.reason || primary.text) : "" };
  }

  function statusModel(exec, safety, opts) {
    const o = opts || {};
    const env = (exec && exec.environment) || {};
    const market = (exec && exec.scheduler && exec.scheduler.market) || {};
    const mode = exec && exec.mode;
    const sys = systemModel(exec, safety);
    const paper = { key: "paper", text: env.simulated ? "SIMULATED PAPER" : "PAPER", cls: "ok" };
    const mk = market.regular_session == null ? { key: "market", text: "MARKET —", cls: "" } : { key: "market", text: market.regular_session ? "MARKET OPEN" : "MARKET CLOSED", cls: market.regular_session ? "ok" : "" };
    const system = { key: "system", text: sys.text, cls: sys.cls, level: sys.level };
    const am = autoModel(exec, safety, o.autoPending, o.autoError);
    const auto = { key: "auto", text: am.header, cls: am.cls, state: am.key };
    return [paper, mk, system, auto];
  }

  function riskModel(exec, safety) {
    const unc = !!(safety && safety.uncertain);                                   // risk controls panel (design 3.4): an uncertain page never claims a state
    const st = (safety && safety.state) || (exec && exec.safety_state) || "UNKNOWN";
    const acct = (exec && exec.account_data) || {};
    const cash = acct.cash_flow || null;
    const k = (!unc && safety && safety.kill_switch) || {};
    const lk = unc ? safety.lastKnown || null : null;
    const label = !unc ? safetyLabel(safety, st) : lk ? `Status uncertain · last known ${lk.label} at ${clockOf(lk.at)}` : safety.loading ? "Checking risk controls…" : SAFETY_TEXT.UNKNOWN;
    const lines = [];
    const head = k.active ? (st === "UNKNOWN" ? `${SAFETY_TEXT.UNKNOWN} · Emergency Stop active` : STOP_ACTIVE_HEAD) : label;
    lines.push({ ok: !unc && st === "TRADING_ALLOWED", level: unc ? "warn" : SAFETY_CLS[st] || "bad", text: label });
    if (!unc && safety && safety.reason_text && st !== "TRADING_ALLOWED") lines.push({ ok: false, level: SAFETY_CLS[st] || "warn", text: safety.reason_text, sub: true });
    if (acct.status) lines.push({ ok: acct.status === "FRESH", level: acct.status === "FRESH" ? "ok" : "warn", text: ACCOUNT_TEXT[acct.status] || `Account data ${words(acct.status)}` });
    if (cash && cash.status) lines.push({ ok: cash.status === "FRESH", level: cash.status === "FRESH" ? "ok" : "warn", text: `Cash-flow data ${CASH_TEXT[cash.status] || words(cash.status)}` });
    if (exec && exec.reconciliation_healthy != null) lines.push({ ok: !!exec.reconciliation_healthy, level: exec.reconciliation_healthy ? "ok" : "bad", text: exec.reconciliation_healthy ? "Reconciliation healthy" : "Reconciliation needs a look" });
    for (const r of (exec && exec.attention_reasons) || []) lines.push({ ok: false, level: "bad", text: r });
    const level = lines.some((l) => l.level === "bad") ? "bad" : lines.some((l) => l.level === "warn") ? "warn" : "ok";
    // one primary reason: the gate's own sentence, else the first dependency that is not healthy; stopped states say so plainly
    const dep = lines.slice(1).find((l) => l.level === "bad") || lines.slice(1).find((l) => l.level === "warn") || null;
    const paused = !unc && st === "NO_NEW_ENTRIES" && !!((safety && safety.no_new_entries) || {}).active;
    const primary = unc ? (!lk && safety.error ? safety.error : safety.loading && !lk ? "" : UNCERTAIN_TEXT) : k.active ? `${STOP_ACTIVE_TEXT} ${STOP_ACTIVE_NOTE}` : paused ? PAUSED_NOTE
      : st === "TRADING_ALLOWED" ? (dep ? dep.text : "") : (safety && safety.reason_text) || (st === "HALTED" || st === "UNKNOWN" ? "Critical issue requires attention" : (dep ? dep.text : ""));
    return { state: st, headline: head, level, lines, stopped: !unc && st === "HALTED", killActive: !!k.active, paused, primary, uncertain: unc,
             explain: unc ? "" : st === "UNKNOWN" ? UNKNOWN_EXPLAIN : manualNotBlocked(safety), critical: (!unc && (st === "HALTED" || st === "UNKNOWN")) || !!(exec && exec.attention) };
  }

  // the Automation / Trading Controls rows: statuses from the payloads, exactly one relevant action per row, mirroring the legacy buttons' availability
  function controlsModel(exec, safety, avail, opts) {
    const a = avail || {};
    const o = opts || {};
    const mode = exec && exec.mode;
    const on = mode === "PAPER_AUTO";
    const st = (safety && safety.state) || (exec && exec.safety_state) || null;
    const k = (safety && safety.kill_switch) || {};
    const p = (safety && safety.no_new_entries) || {};
    const d = (safety && safety.daily_loss) || {};
    const am = autoModel(exec, safety, o.autoPending, o.autoError);
    const auto = { label: am.label, key: am.key, text: am.text, action: am.action, actionLabel: am.actionLabel, enabled: a.auto !== false && !o.autoPending, failure: am.failure };
    const unc = !!(safety && safety.uncertain);                                   // risk controls panel (design 3.4, section 5)
    let tLabel = "UNKNOWN", tText = unc ? uncText(safety) : "Risk status unknown";
    if (!unc && st === "TRADING_ALLOWED") { tLabel = "ALLOWED"; tText = "New entries allowed when every check passes."; }
    else if (!unc && st === "NO_NEW_ENTRIES") { tLabel = p.active ? "PAUSED" : "BLOCKED"; tText = p.active ? PAUSED_NOTE : ((safety && safety.reason_text) || "New automatic entries blocked by a safety check."); }
    else if (!unc && st === "HALTED") { tLabel = "STOPPED"; tText = k.active ? "New automatic entries blocked by the Emergency Stop." : d.status === "TRIGGERED" ? "Daily loss limit reached: new automatic entries stopped until the next trading day." : ((safety && safety.reason_text) || "New automatic entries blocked by a safety check."); }
    // Pause only tightens, so it stays offered when the state is unknown or uncertain; Resume and Clear relax, so they need a fresh read
    const tradingAction = !unc && p.active ? "resume" : !k.active || st === "UNKNOWN" ? "pause" : null;   // section 5: Pause stays offered in a server UNKNOWN, kill or not
    const trading = { label: tLabel, text: tText, action: tradingAction, actionLabel: tradingAction === "resume" ? "Resume New Trades" : "Pause New Trades",
                      enabled: tradingAction === "resume" ? a.resume !== false : a.pause !== false };
    const killed = !unc && k.active === true;
    const stop = { label: killed ? "ACTIVE" : unc || !st || st === "UNKNOWN" ? "UNKNOWN" : "INACTIVE", text: killed ? `${STOP_ACTIVE_TEXT} ${STOP_ACTIVE_NOTE}` : STOP_ROW_TEXT,
                   action: killed ? "clear" : "stop", actionLabel: killed ? "Clear Emergency Stop" : "Emergency Stop", enabled: killed ? a.clear !== false : true };   // Emergency Stop is never disabled
    return { auto, trading, stop, killActive: !!k.active, paused: !!p.active, pending: !!o.autoPending };
  }

  function positionModel(card, position, limits) {
    const maxHold = num(limits && limits.max_hold_sessions) || MAX_HOLD_DEFAULT;
    const open = !!(card && ["IN_TRADE", "EXITING", "ATTENTION"].includes(card.key) && card.shares != null) || !!(position && position.quantity > 0);
    if (!open) return { open: false, text: "No position", entering: !!(card && card.key === "ENTERING"), symbol: (card && card.symbol) || (position && position.symbol) || null };
    const p = position || {};
    const d = (card && card.details) || {};
    const held = num(p.sessions_held != null ? p.sessions_held : d.sessions_held);
    const status = card ? (AGENT[card.key] ? AGENT[card.key][0] : card.label) : words(p.state);
    // Wave 2 PR C (C-74, C-84b): the open P/L is the server's decoration (the card's, else the position's); an unpriced entry (null, "0.00", <= 0) or UNKNOWN is
    // "unknown" - never last price x quantity; UNVERIFIED is "P/L unverified"; a row without pnl_status is "P/L unknown"; VERIFIED shows pnl_display
    const r = card && card.pnl_status ? card : p.pnl_status ? p : card || p, e = (card && card.entry) || p.average_entry_price;
    const unpriced = e == null || e === "" || !isFinite(Number(e)) || Number(e) <= 0;
    const pnl = unpriced || r.pnl_status === "UNKNOWN" ? "unknown" : r.pnl_status === "VERIFIED" && r.pnl_display != null && r.pnl_display !== ""
      ? `${money(r.pnl_display)}${r === card && card.pnl_pct ? ` (${Number(card.pnl_pct) >= 0 ? "+" : ""}${card.pnl_pct}%)` : ""}` : r.pnl_status === "UNVERIFIED" ? "P/L unverified" : "P/L unknown";
    return { open: true, symbol: (card && card.symbol) || p.symbol, shares: card && card.shares != null ? card.shares : p.quantity, entry: (card && card.entry) || p.average_entry_price || "—",
             current: (card && card.current) || p.last_price || "—", pnl,
             holding: held == null ? "—" : `Day ${held} / ${maxHold}`, status: status === "IN TRADE" ? "Monitoring" : status, reason: (card && card.reason) || p.exit_reason || p.attention_reason || "",
             state: p.state || d.position_state || (card && card.state) || "", invalidation: p.invalidation_price || d.invalidation_price || null };
  }

  function marketModel(dom) {
    // dom = { stretch, confidence, demand, evidence, evidenceText, setupState, setupLabel, setupReason, proposalState } read from the legacy panels (display only)
    const s = num(dom.stretch), c = num(dom.confidence), d = num(dom.demand);
    const ev = dom.evidence || null;
    return { ppe: s == null ? "—" : `${s > 0 ? "+" : ""}${Math.round(s)}`, confidence: c == null ? "—" : String(Math.round(c)), demand: d == null ? "—" : String(Math.round(d)),
             evidence: ev === "LOADED" ? (dom.evidenceText && dom.evidenceText !== "—" ? dom.evidenceText : "Stored") : "None stored", setup: SETUP_TO_AGENT[dom.setupState] ? (dom.setupState === "READY" ? "READY" : dom.setupState === "WATCH" ? "WATCHING" : "No active setup") : "—",
             setupLabel: dom.setupLabel || (dom.setupState === "READY" ? "READY FOR REVIEW" : dom.setupState === "WATCH" ? "WATCH" : dom.setupState === "INVALIDATED" ? "INVALIDATED" : "NONE"),
             setupReason: dom.setupReason || "", blockers: dom.blockers || [],
             proposal: dom.proposalState === "REVIEWABLE" ? "Risk checks passed" : dom.proposalState === "BLOCKED" ? "Blocked by a risk check" : dom.proposalState ? cap(words(dom.proposalState)) : "" };
  }

  // the chart area: OK (normal height) or a compact, intentional empty state; LOADING keeps the normal layout (no flicker on a ticker switch)
  function chartModel(tv, regularSession, source, now) {
    if (!tv || !tv.active) return { kind: "NONE" };
    const sym = tv.active;
    if (tv.candles > 0) return { kind: "OK", symbol: sym };
    const pending = !!(tv.pending && tv.pending.candles);
    if (pending && !(now && state.pendingSince && now - state.pendingSince > PENDING_GRACE_MS)) return { kind: "LOADING", level: "info", title: "Waiting for market data", text: `Loading candles for ${sym}.`, symbol: sym };
    const connected = tv.connState === "connected";
    if (!connected) return { kind: "DISCONNECTED", level: "warn", title: "Market data unavailable", text: "The data stream is reconnecting. The chart will return automatically when data reconnects.", symbol: sym };
    if (regularSession === false) return { kind: "CLOSED", level: "info", title: "Market closed", text: "Next session data will appear automatically. Monitoring and historical data remain available where supported.", symbol: sym };
    return { kind: "NO_DATA", level: "warn", title: "Market data unavailable", text: `The market data feed returned no candles for ${sym}${source ? ` (${source})` : ""}. The chart will return automatically when data reconnects.`, symbol: sym };
  }
  function chartEmptyHtml(m) {
    if (!m || m.kind === "OK" || m.kind === "NONE" || m.kind === "LOADING") return "";
    return `<div class="pui-chart-empty ${esc(m.level)}" data-pui-chart="${esc(m.kind)}" role="status"><h3>${esc(m.title)}</h3><p>${esc(m.text)}</p></div>`;
  }

  // the diagnostics line: the legacy status chips (data source, position source, evidence, PPE, session) collapse into one summary + an expander
  const DIAG_TEXT = [[/^simulated data$/i, "Simulated market data"], [/^market (.+)$/i, (m) => `Market data ${m[1]}`], [/^positions (.+)$/i, (m) => `Position source ${m[1]}`],
                     [/^evidence (.+)$/i, (m) => `Evidence ${m[1]}`], [/^ppe (.+)$/i, (m) => `PPE ${m[1] === "not available" ? "unavailable" : m[1]}`], [/^session (.+)$/i, (m) => `Market session ${m[1]}`]];
  function diagText(text) {
    for (const [re, out] of DIAG_TEXT) { const m = re.exec(text); if (m) return typeof out === "function" ? out(m) : out; }
    return cap(text);
  }
  function diagModel(chips) {
    const items = (chips || []).map((c) => { const text = diagText(String(c.text || "").trim()); const sim = /^simulated/i.test(text); return { text, level: c.bad ? "bad" : (c.warn && !sim ? "warn" : "info"), simulated: sim }; });
    const bad = items.filter((i) => i.level === "bad"), warn = items.filter((i) => i.level === "warn");
    const summary = bad.length ? `⚠ ${bad[0].text}` : warn.length ? "⚠ Some data unavailable" : items.some((i) => i.simulated) ? "Simulated market data" : items.length ? "Data sources OK" : "";
    return { summary, level: bad.length ? "bad" : warn.length ? "warn" : "info", items, count: items.length };
  }
  function diagHtml(m, open) {
    if (!m || !m.count) return "";
    return `<details class="pui-fold pui-diag ${esc(m.level)}" data-pui-diag="${esc(m.level)}"${open ? " open" : ""}><summary data-pui="diag"><span class="pui-diag-summary">${esc(m.summary)}</span><span class="pui-sub"> · ${m.count} source${m.count === 1 ? "" : "s"}</span></summary>` +
      `<ul>${m.items.map((i) => `<li class="${esc(i.level)}">${esc(i.text)}</li>`).join("")}</ul></details>`;
  }

  function positionCards(exec, positions, events, strategyName) {
    const cards = ((exec && exec.cards) || []).filter((c) => ["IN_TRADE", "EXITING", "ENTERING", "ATTENTION"].includes(c.key));
    const byId = {};
    for (const p of positions || []) byId[p.position_id] = p;
    return cards.map((c) => { const position = c.position_id ? byId[c.position_id] || null : null;
                              return { card: c, position, model: positionModel(c, position, state.limits), agent: agentModel(c, null, null, null), life: positionLifecycle(position, c, [], state.limits, strategyName, events, state.frozen) }; });
  }

  // the ACTIVITY timeline: persisted rows of the earlier stages only; nothing is inferred and nothing is invented
  function timeline(src) {
    const items = [];
    const push = (at, text, cls, kind, symbol) => { if (at) items.push({ at: String(at), text, cls: cls || "", kind, symbol: symbol || "" }); };
    for (const t of (src.transitions || [])) push(t.evaluated_at, `${t.symbol} → ${t.to_state === "READY" ? "READY" : t.to_state === "WATCH" ? "WATCHING" : t.to_state === "INVALIDATED" ? "invalidated" : "no setup"}${t.to_state === "INVALIDATED" && t.reason_code ? ` · ${words(t.reason_code)}` : ""}`, t.to_state === "INVALIDATED" ? "warn" : "", "setup", t.symbol);
    for (const p of (src.proposals || [])) {
      push(p.created_at, `${p.symbol} · Proposal created${p.final_qty ? ` · ${p.final_qty} shares` : ""}`, "", "proposal", p.symbol);
      if (p.status === "REVIEWABLE") push(p.created_at, `${p.symbol} · Risk checks passed`, "", "proposal", p.symbol);
      else if (p.status === "BLOCKED") push(p.created_at, `${p.symbol} · Blocked: ${words((p.blockers && p.blockers[0] && (p.blockers[0].code || p.blockers[0].control_id)) || "risk check")}`, "warn", "proposal", p.symbol);
    }
    for (const i of (src.intents || [])) {
      const side = i.side === "sell" ? "SELL" : "BUY";
      const aoStage = aoSendStage(i);                                                   // Task AO M1 (AO-3): submitted_at is recorded before the wire, so alone it is not "submitted"
      if (i.submitted_at && aoStage !== "NOT_SENT") push(i.submitted_at, `${i.symbol} · ${side} ${aoStage === "SENT" ? "submitted" : "send attempt recorded"} · ${i.qty} shares`, "", "order", i.symbol);
      if (i.state === "FILLED" && i.resolved_at) push(i.resolved_at, `${i.symbol} · ${side} filled${i.filled_avg_price ? ` @ ${i.filled_avg_price}` : ""}`, "", "fill", i.symbol);
      else if (["REJECTED", "CANCELED", "NOT_SENT", "FAILED"].includes(i.state) && (i.resolved_at || i.updated_at)) push(i.resolved_at || i.updated_at, `${i.symbol} · ${side} ${words(i.state)}${i.failure_code ? ` · ${words(i.failure_code)}` : ""}`, i.state === "FAILED" ? "bad" : "warn", "order", i.symbol);
      else if (i.state === "RECONCILIATION_REQUIRED") push(i.updated_at, `${i.symbol} · ${side} order needs reconciliation`, "bad", "order", i.symbol);
    }
    const sym = {};
    for (const p of (src.positions || [])) sym[p.position_id] = p.symbol;
    // Wave 2 PR C (C-73, T-P20): a CLOSED event's P/L is the decorated event's (GET /api/execution/positions events) - pnl_display when VERIFIED, else
    // "P/L unverified" / "P/L unknown" (an undecorated event too); detail.realized_pnl stays raw evidence and is never rendered as a number
    const closedPnl = (e) => (e.pnl_status === "VERIFIED" && e.pnl_display != null && e.pnl_display !== "" ? `P/L ${money(e.pnl_display)}` : e.pnl_status === "UNVERIFIED" ? "P/L unverified" : "P/L unknown");
    for (const e of (src.position_events || [])) {
      const s = sym[e.position_id] || "";
      if (e.kind === "OPENED") push(e.at, `${s} · Position opened${e.reason ? ` · ${e.reason}` : ""}`, "", "position", s);
      else if (e.kind === "EXIT_REQUIRED") push(e.at, `${s} · Exit required · ${words(e.reason)}`, "", "exit", s);
      else if (e.kind === "CLOSED") push(e.at, `${s} · Trade closed · ${closedPnl(e)}`, "", "exit", s);
      else if (e.kind === "ATTENTION") push(e.at, `${s} · Needs attention · ${words(e.reason)}`, "bad", "attention", s);
      else if (e.kind === "ATTENTION_CLEARED") push(e.at, `${s} · Attention cleared`, "", "attention", s);
      else if (e.kind === "MANUAL_RECOVERY") push(e.at, `${s} · Position record corrected by ${(e.detail && e.detail.actor) || "the operator"}: ${(e.detail && e.detail.reason) || "no reason recorded"}`, "bad", "attention", s);   // bot-position recovery (decision R-3): the event's detail; activityHtml escapes it
    }
    const SAFETY_EVENT = { PAUSE_ON: ["New automatic entries paused", "warn"], PAUSE_OFF: ["New trades resumed", ""], KILL_ON: ["Emergency Stop on", "bad"], KILL_OFF: ["Emergency stop cleared", ""],
                           DAILY_HALT_TRIGGERED: ["Daily loss limit reached · New automatic entries stopped", "bad"], DAILY_RESET: ["New trading day · daily halt reset", ""], BASELINE_CREATED: ["Daily risk baseline set", ""],
                           EVALUATOR_ERROR: ["Risk evaluator error", "bad"], STARTUP: ["Risk controls started", ""] };
    for (const e of (src.safety_events || [])) { const m = SAFETY_EVENT[e.kind]; if (m) push(e.at, m[0], m[1], "safety"); }
    for (const f of (src.findings || [])) if (f.blocking) push(f.at, `${f.symbol ? f.symbol + " · " : ""}Reconciliation: ${words(f.kind)}`, "bad", "reconciliation", f.symbol);
    const FV = { SESSION_OPENED: "Validation session started", SESSION_CLOSED: "Validation session closed", SESSION_NOT_RUN: "Validation session not run", RESTART_DETECTED: "Bot restart detected",
                 ATTENTION_RAISED: "Validation attention", EARLY_STOP: "Validation early stop · Paper Auto turned off", SUMMARY_REBUILT: "Validation summary rebuilt", OBSERVER_ERROR: "Validation observer error" };
    for (const e of (src.fv_events || [])) if (FV[e.kind]) push(e.at, `${FV[e.kind]}${e.code ? ` · ${words(e.code)}` : ""}`, e.kind === "EARLY_STOP" || e.kind === "ATTENTION_RAISED" ? "bad" : "", "validation");
    items.sort((a, b) => (a.at < b.at ? 1 : a.at > b.at ? -1 : 0));
    return items;
  }

  function todaySummary(src, exec, today, fv) {
    const d = (x) => day(x) === today;
    const intents = (src.intents || []).filter((i) => i.intent_type === "ENTRY" && i.submitted_at && d(i.submitted_at));
    const closed = (src.positions || []).filter((p) => p.state === "CLOSED" && d(p.closed_at));
    // Wave 2 PR C (C-70, C-89, T-P01): the day total is the server's verified-only summary of today (GET /api/forward-validation `today_summary`), labelled by its
    // pnl_status - never a browser sum, and a null is never 0; no summary for this date (or another date's) is "not available" when trades closed today
    const ts = (fv && fv.today_summary) || null, u = ts && isFinite(Number(ts.unverified)) ? Number(ts.unverified || 0) : 0;
    const amt = ts && ts.realized_pnl != null && ts.realized_pnl !== "" && num(ts.realized_pnl) != null ? money(ts.realized_pnl) : null;
    const pnl = !ts || (ts.trading_date && day(ts.trading_date) !== today) ? (closed.length ? "not available" : "—") : ts.pnl_status === "NO_TRADES" ? "—"
      : ts.pnl_status === "OK" && amt != null ? amt : ts.pnl_status === "UNVERIFIED_PRESENT" ? (amt != null ? `${amt} · partial (${u} unverified)` : `not available (${u} unverified)`) : "not available";
    const issues = ((exec && exec.attention_reasons) || []).length + (src.findings || []).filter((f) => f.blocking && d(f.at)).length +
      (src.safety_events || []).filter((e) => ["KILL_ON", "DAILY_HALT_TRIGGERED", "EVALUATOR_ERROR"].includes(e.kind) && d(e.at)).length;
    return { trades: intents.length, open: (exec && exec.open_positions) || 0, closed: closed.length, pnl, issues };
  }

  function moreGroups(labViews) {
    // the Strategy Lab's workspaces are listed inside the registry panel (not in MORE); the argument stays for the callers and the tests
    void labViews;
    return MORE.map((g) => ({ id: g.id, title: g.title, text: g.text, items: g.items.map((it) => ({ ...it, tools: it.tools ? it.tools.map((t) => ({ ...t })) : undefined })) }));
  }
  function moreTabs() { return MORE.flatMap((g) => g.items.flatMap((it) => [it.tab, ...(it.tools || []).map((t) => t.tab)].filter(Boolean))).concat(["scanner", "dataquality"]); }

  // ---------------------------------------------------------------- Stage 6.1.2: pure models -------------------------------------------
  // legacy deep links: #portfolio -> POSITIONS, #paper -> ACTIVITY · Trades, #trader -> TRADE, #strategy -> MORE › Strategy Lab; null = not ours (left to the legacy consumer)
  function routeFor(hash) {
    const key = String(hash || "").replace(/^#\/?/, "").toLowerCase().split(/[?&/]/)[0];
    const r = key ? LEGACY_LINKS[key] : null;
    return r ? { section: r.section, filter: r.filter || null, more: r.more || null, hash: key } : null;
  }
  function minutesToClose(et) { const m = /^(\d{2}):(\d{2})$/.exec(String(et || "")); return m ? 16 * 60 - (Number(m[1]) * 60 + Number(m[2])) : null; }

  // the strategy display on TRADE: real strategy state only. The registry says which strategies are implemented and active (one today); placeholders are never
  // "evaluated", never "supporting" and never carry a score. No opportunity score exists (one strategy, no cross-strategy ranking), so none is shown.
  function strategyModel(card, dom, registry, proposalState) {
    const rows = (registry && registry.strategies) || [];
    const live = rows.filter((s) => s.implemented && s.active);
    const key = card && card.key && card.key !== "NONE" ? card.key : (SETUP_TO_AGENT[dom && dom.setupState] || "WATCHING");
    const setup = dom && dom.setupState;
    const best = live[0] || null;
    return { loaded: !!registry, best: best ? best.display_name : null, bestId: best ? best.strategy_id : null, bestStatus: best ? best.status_label || best.status : null,
             bestState: setup === "READY" ? "Setup conditions met" : setup === "WATCH" ? "Setup on watch" : setup === "INVALIDATED" ? "Setup invalidated" : "No active setup",
             evaluated: live.length, placeholders: rows.filter((s) => !s.implemented).length, supporting: [], supportingText: NO_SUPPORT, score: null, scoreText: NO_SCORE,
             ready: key === "READY", label: key === "READY" ? "Best strategy" : "Best setup", proposalLink: ["REVIEWABLE", "BLOCKED"].includes(proposalState || "") };
  }

  // ONE consistent execution-eligibility surface ("Cannot enter · <one sentence>"): the first deterministic reason in precedence - safety gate, reconciliation, account
  // data, position cap, session, the proposal's own blocker - else "automatic entry off" (Monitor only) or allowed. Never a prediction: READY is setup eligibility.
  function blockerModel(exec, safety, dom, terminal, limits, gate) {
    const st = (safety && safety.state) || (exec && exec.safety_state) || null;
    const k = (safety && safety.kill_switch) || {};
    const acct = (exec && exec.account_data) || {};
    const market = (exec && exec.scheduler && exec.scheduler.market) || {};
    const prop = (terminal && terminal.proposal) || null;
    const blocked = (reason, code) => ({ level: "blocked", title: "Cannot enter", reason, code });
    if (safety && safety.uncertain) return { level: "unknown", title: "Execution status unknown", reason: checkingSafety(safety) ? CHECKING_TEXT : "Could not confirm the risk status.", code: "SAFETY_UNCERTAIN" };   // design 3.4
    if (!st) return { level: "unknown", title: "Execution status unknown", reason: "Risk status unknown.", code: "SAFETY_UNKNOWN" };
    if (st === "HALTED" || st === "UNKNOWN") return blocked(k.active ? "Trading safety is stopped (emergency stop)." : safety && safety.reason_text ? `Trading safety is stopped: ${safety.reason_text}` : "Trading safety is stopped.", k.active ? "KILL_SWITCH_ACTIVE" : "SAFETY_HALTED");
    if (st === "NO_NEW_ENTRIES") return blocked(safety && safety.reason_text ? `Trading safety is paused: ${safety.reason_text}` : "Trading safety is paused.", "NO_NEW_ENTRIES");
    if (exec && exec.reconciliation_healthy === false) return blocked("Reconciliation required.", "RECONCILIATION_REQUIRED");
    if (acct.status && acct.status !== "FRESH") return blocked("Account equity unavailable.", `ACCOUNT_${acct.status}`);
    const maxOpen = num(limits && limits.max_open_positions) || num(exec && exec.max_open_positions);
    if (maxOpen != null && (num(exec && exec.open_positions) || 0) + (num(exec && exec.pending_entries) || 0) >= maxOpen) return blocked("Maximum open positions reached.", "MAX_OPEN_POSITIONS");
    if (market.regular_session === false) return blocked("Market closed: no entry outside the regular session.", "MARKET_CLOSED");
    const mtc = minutesToClose(market.et_time);
    if (market.regular_session && mtc != null && mtc <= (num(limits && limits.near_close_minutes) || 15)) return blocked("Near-close entry cutoff reached.", "NEAR_CLOSE");
    if (prop && prop.effective_status === "BLOCKED" && (prop.blockers || []).length) return blocked(prop.blockers[0].text || cap(words(prop.blockers[0].code)), prop.blockers[0].code);
    const el = prop && prop.execution_eligibility;
    if (el && el.allowed === false && prop.effective_status === "REVIEWABLE" && el.reason_text) return blocked(el.reason_text, (el.reason_codes || [])[0] || el.state || "NOT_ELIGIBLE");
    // Stage 6.9.1: the UNIFIED_EXTERNAL_EXPOSURE entry gate (the GET /api/unified-portfolio pre-check) blocks here only when the executor enforces it
    if (gate && gate.enforced && gate.result === "BLOCK") return blocked(`Unified exposure: ${gate.text}`, gate.reason_code || "UNIFIED_EXTERNAL_EXPOSURE");
    if (exec && exec.mode !== "PAPER_AUTO") return { level: "off", title: "Automatic entry off", reason: "Monitor only: no order is sent. Paper Auto would allow automatic paper entries.", code: "MONITOR_ONLY" };
    return { level: "ok", title: "Entry allowed when every check passes", reason: "The safety gate allows new entries; the entry controls run at order time.", code: "ALLOWED" };
  }

  // the presentation-only priority of the TRADE focus strip: a system problem first, then exits, positions needing attention, a degraded system, a reviewable proposal, READY,
  // WATCHING, the market summary. Nothing here decides anything; it orders what the backend already says.
  function priorityModel(ctx) {
    const exec = ctx.exec, safety = ctx.safety, card = ctx.card, dom = ctx.dom || {};
    const sys = systemModel(exec, safety);
    const cards = (exec && exec.cards) || [];
    const items = [];
    const push = (kind, title, text, action) => items.push({ kind, rank: PRIORITY.indexOf(kind) + 1, title, text, action: action || null });
    if (sys.level === "STOPPED") push("ATTENTION", "NEEDS ATTENTION", sys.primary || "Critical issue requires attention", { go: "trade", label: "Risk details" });
    else if (sys.level === "UNCERTAIN") push("DEGRADED", "RISK STATUS UNCERTAIN", UNCERTAIN_TEXT, { go: "trade", label: "Risk details" });   // never a claimed stop (design 3.4)
    else if (exec && exec.reconciliation_healthy === false) push("ATTENTION", "NEEDS ATTENTION", "Reconciliation needs a look", { go: "positions", label: "Open POSITIONS" });
    for (const c of cards.filter((x) => x.key === "EXITING")) push("EXIT", `${c.symbol} · EXIT REQUIRED`, c.line || "Exit in progress", { go: "positions", label: "Open POSITIONS" });
    for (const c of cards.filter((x) => x.key === "ATTENTION" && x.shares != null)) push("POSITION_ATTENTION", `${c.symbol} · NEEDS ATTENTION`, c.line || "Manual review required", { go: "positions", label: "Open POSITIONS" });
    if (sys.level === "DEGRADED") push("DEGRADED", "SYSTEM DEGRADED", sys.primary || "Some data unavailable; new entries wait until it recovers.", { pui: "system", label: "System details" });
    for (const c of cards.filter((x) => x.key === "IN_TRADE")) push("IN_TRADE", `${c.symbol} · IN TRADE`, c.line || "Existing trade continues. Exit conditions monitored.", { go: "positions", label: "Open POSITIONS" });
    const sym = ctx.symbol || "—";
    if (dom.proposalState === "REVIEWABLE" && (!card || !["IN_TRADE", "EXITING", "ENTERING", "ATTENTION", "CLOSED"].includes(card.key))) push("REVIEWABLE", `${sym} · REVIEWABLE`, "A review proposal passed the risk checks. Execution eligibility is separate.", { fold: "why", label: "Why?" });
    else if ((card && card.key === "READY") || (dom.setupState === "READY" && (!card || card.key === "NONE"))) push("READY", `${sym} · READY`, READY_NOTE, { fold: "why", label: "Why?" });
    else if ((card && card.key === "WATCHING") || (["WATCH", "NONE", "INVALIDATED", null, undefined].includes(dom.setupState) && (!card || card.key === "NONE"))) push("WATCHING", `${sym} · WATCHING`, "Waiting for setup conditions.", { fold: "why", label: "Why?" });
    const market = (exec && exec.scheduler && exec.scheduler.market) || {};
    push("MARKET", market.regular_session == null ? "Market —" : market.regular_session ? "Market open" : "Market closed", market.regular_session ? "Regular session · monitoring." : "Monitoring continues; new entries wait for the regular session.", null);
    items.sort((a, b) => a.rank - b.rank);
    return { items, focus: items[0], systemLevel: sys.level };
  }

  // Paper Auto and the safety gate are independent: the valid combinations are shown as one label (AUTO ON · TRADING PAUSED …); the real controls stay the three rows
  function sessionModel(exec, safety, opts) {
    const am = autoModel(exec, safety, (opts || {}).autoPending, (opts || {}).autoError);
    const cm = controlsModel(exec, safety, {}, opts);
    const trading = cm.trading.label;
    const text = safety && safety.uncertain ? (checkingSafety(safety) ? CHECKING_TEXT : am.key === "ON" ? AUTO_UNCERTAIN_NOTE : "Monitoring only: no automatic entry. The risk status could not be confirmed.")
      : am.key === "ON" && trading === "ALLOWED" ? "Automatic paper entries may be submitted when every check passes."
      : am.key === "ON" ? "Auto is armed, but safety currently blocks new entries. Existing positions stay monitored."
      : trading === "ALLOWED" ? "Monitoring only: no automatic entry. The gate would allow entries." : "Monitoring only; the gate also blocks new entries.";
    return { auto: am.header, trading: `TRADING ${trading}`, headline: `${am.header} · TRADING ${trading}`, text, autoKey: am.key, tradingKey: trading,
             future: "A single START TRADING SESSION control is planned; today Paper Auto, Pause New Trades and Emergency Stop are the real controls." };
  }

  // why a position is still held: every exit rule that has NOT fired, in the engine's precedence, from the persisted position, its card and the live panel values
  function holdingLines(card, pos, dom, limits, fz) {
    const p = pos || {}, d = (card && card.details) || {}, f = fz || {};
    const out = [];
    const inv = p.invalidation_price || d.invalidation_price, last = p.last_price || (card && card.current);
    if (inv) out.push(`Invalidation ${inv} vs current ${last || "—"}${num(last) != null && num(inv) != null ? (num(last) <= num(inv) ? " - reached (HARD_INVALIDATION due)" : " - not reached") : ""}`);
    const streak = num(p.demand_low_streak) || 0, need = num(f.demand_exit_evals) || 2, lvl = f.demand_exit != null ? f.demand_exit : 35;
    out.push(`Demand below ${lvl}: ${streak} / ${need} consecutive evaluations${streak >= need ? " - DEMAND_FAILURE due" : ""}`);
    const held = num(p.sessions_held != null ? p.sessions_held : d.sessions_held), max = num(limits && limits.max_hold_sessions) || MAX_HOLD_DEFAULT;
    if (held != null) out.push(`Holding Day ${held} / ${max}${held >= max ? " - TIME_EXIT due" : ""}`);
    const s = num(dom && dom.stretch), se = f.stretch_exit != null ? f.stretch_exit : -20;
    if (s != null) out.push(`PPE stretch ${s > 0 ? "+" : ""}${Math.round(s)} vs exit level ${se}${s > se ? " - DISLOCATION_NORMALIZED due" : ""}`);
    if (p.weakening_reason) out.push(`Weakening (informational): ${words(p.weakening_reason)}`);
    if (p.exit_reason || (card && card.key === "EXITING")) out.push(`Exit reason: ${(card && card.reason) || words(p.exit_reason) || "exit in progress"}`);
    else out.push("Held: no exit rule has fired.");
    return out;
  }

  // the reusable WHY panel: deterministic backend evidence only (card, stored setup, proposal, gate, account, limits), structured Signal · Strategy · Supporting evidence ·
  // Against / risks · Portfolio · Safety · Decision, with the raw values under Technical details. Nothing is inferred and no model is consulted.
  function whyModel(ctx) {
    const exec = ctx.exec, safety = ctx.safety, card = ctx.card, dom = ctx.dom || {}, t = ctx.terminal || {}, limits = ctx.limits, pos = ctx.position || null, fz = ctx.frozen || {};
    const a = agentModel(card, dom.setupState, safety && safety.state, exec, !!(safety && safety.uncertain), killOf(safety));
    const m = marketModel(dom);
    const sm = strategyModel(card, dom, ctx.registry, dom.proposalState);
    const setup = t.setup || {}, prop = t.proposal || {};
    const bl = blockerModel(exec, safety, dom, t, limits, gateFor(ctx.unified, ctx.symbol));
    const vs = (v, op, k, label) => (fz[k] == null ? `${label} ${v}` : `${label} ${v} (needs ${op} ${fz[k]})`);
    const blockers = setup.blockers && setup.blockers.length ? setup.blockers.map(words) : (dom.blockers || []);
    const aoStage = a.key === "ENTERING" ? aoCardStage(card) : null;                   // Task AO M1 (AO-3): what the entry intent is (sent, a recorded attempt, recorded only)
    const question = { WATCHING: "Why is this stock WATCHING?", READY: "Why is it READY?", ENTERING: aoStage === "SENT" ? "Why is the order pending?" : "Why is the entry intent open?",
                       IN_TRADE: "Why is the position still held?", EXITING: "Why is the position exiting?",
                       CLOSED: "Why did the position exit?", ATTENTION: "Why does it need attention?", STOPPED: a.kill ? "Why are new entries stopped?" : "Why are new automatic entries stopped?",
                       ENTRY_FAILED: "Why did the entry fail?" }[a.key] || "Why?";
    const signal = [`Setup ${m.setupLabel}${setup.since ? ` since ${hm(setup.since)}` : ""}${setup.reason_text ? ` · ${setup.reason_text}` : dom.setupReason ? ` · ${dom.setupReason}` : ""}`];
    if (blockers.length && (a.key === "WATCHING" || a.key === "STOPPED")) signal.push(`Not ready: ${blockers.join(" · ")}`);
    const strategy = [sm.best ? `${sm.best} (${sm.bestId}${sm.bestStatus ? ` · ${sm.bestStatus}` : ""})` : "Strategy registry not loaded", `${sm.evaluated} strateg${sm.evaluated === 1 ? "y" : "ies"} evaluated · ${sm.supportingText}`, sm.scoreText];
    const support = [vs(m.ppe, "<=", "watch_enter_stretch", "PPE stretch"), vs(m.confidence, ">=", "ready_confidence", "Confidence"), vs(m.demand, ">=", "ready_demand", "Demand"), `Evidence ${m.evidence}`];
    const against = [...(prop.warnings || []).map((w) => w.text || cap(words(w.code))), ...(prop.blockers || []).map((b) => `Blocker: ${b.text || cap(words(b.code))}`)];
    if (!against.length) against.push("No warning or blocker recorded.");
    const portfolio = [`Open positions ${exec && exec.open_positions != null ? exec.open_positions : "—"} / ${num(limits && limits.max_open_positions) || (exec && exec.max_open_positions) || "—"}`,
                       exec && exec.pending_entries ? `${exec.pending_entries} pending entr${exec.pending_entries === 1 ? "y" : "ies"}` : "No pending entry"];
    const r = riskModel(exec, safety);
    const exe = `Execution: ${bl.title}${bl.level === "ok" ? "" : ` - ${bl.reason}`} (this page's pre-check)`;   // Task AO M1 (D4): the executor's own result is on the card
    const decision = [];
    if (a.key === "READY") decision.push(READY_NOTE, exe);
    else if (a.key === "WATCHING") decision.push(`The engine holds WATCHING: ${setup.reason_text || dom.setupReason || "setup conditions are not met"}`, exe);
    else if (a.key === "IN_TRADE" || a.key === "EXITING") decision.push(...holdingLines(card, pos, dom, limits, fz));
    else if (a.key === "CLOSED") decision.push(card && card.reason ? `Exit reason: ${card.reason}` : "Trade completed.");
    else if (a.key === "ENTRY_FAILED") decision.push(card && card.line ? card.line : "The entry did not fill.", "No automatic replacement order.");
    else if (a.key === "ENTERING") decision.push(aoStage === "SENT" ? "Order submitted. Waiting for broker reconciliation." : aoStage === "ATTEMPTED" ? "Send attempt recorded. No broker answer yet."
      : aoStage === "UNKNOWN" ? "Entry intent recorded. No broker answer yet." : "Entry intent recorded, not sent to the broker.");   // Task AO M1: the agent text, word for word
    else decision.push(a.text, exe);
    const el = prop.execution_eligibility;
    const technical = [["PPE stretch", m.ppe], ["Confidence", m.confidence], ["Demand", m.demand], ["Evidence", m.evidence], ["Stored setup state", m.setupLabel], ["Proposal status", m.proposal || "—"],
                       ["Setup id", setup.setup_id || "—"], ["Last evaluated", setup.last_evaluated_at || "—"], ["Proposal id", prop.proposal_id || "—"], ["Reference price", prop.reference_price || "—"],
                       ["Invalidation price", prop.invalidation_price || (pos && pos.invalidation_price) || "—"], ["Risk budget", prop.risk_budget || (pos && pos.risk_budget) || "—"], ["Final quantity", prop.final_qty != null ? prop.final_qty : "—"],
                       ["Execution eligibility", el ? (el.allowed ? "allowed" : `not allowed · ${(el.reason_codes || []).map(words).join(", ") || words(el.state)}`) : "—"], ["Blocker code", bl.code]];
    return { question, key: a.key, sections: [["Signal", signal], ["Strategy", strategy], ["Supporting evidence", support], ["Against / risks", against], ["Portfolio", portfolio], ["Safety", [r.headline, r.primary].filter(Boolean)], ["Decision", decision]],
             technical, blocker: bl, setupReason: setup.reason_text || dom.setupReason || "", blockers };
  }

  // POSITIONS: the lifecycle of one paper position - ENTERING · IN TRADE · EXIT REQUIRED · EXITING · CLOSED · NEEDS ATTENTION - from the persisted position, its card and its intents
  function positionLifecycle(position, card, intents, limits, strategyName, events, frozen) {
    const p = position || {}, c = card || {}, d = c.details || {};
    const exitIntent = (intents || []).find((i) => i.intent_type === "EXIT" && ["PENDING", "SUBMITTED", "PARTIALLY_FILLED", "RECONCILIATION_REQUIRED"].includes(i.state)) || null;
    const st = p.state || d.position_state || "";
    let stage = "IN TRADE";
    if (!position && c.key === "ENTERING") stage = "ENTERING";
    else if (st === "CLOSED" || (!position && c.key === "CLOSED")) stage = "CLOSED";
    else if (st === "ATTENTION" || (!position && c.key === "ATTENTION")) stage = "NEEDS ATTENTION";
    else if (st === "EXIT_SUBMITTED" || exitIntent) stage = "EXITING";
    else if (st === "EXIT_REQUIRED" || c.key === "EXITING") stage = "EXIT REQUIRED";
    const maxHold = num(limits && limits.max_hold_sessions) || MAX_HOLD_DEFAULT;
    const held = num(p.sessions_held != null ? p.sessions_held : d.sessions_held);
    const opened = (events || []).find((e) => e.kind === "OPENED" && (!p.position_id || e.position_id === p.position_id)) || null;
    // Wave 2 PR C (C-72, C-74, C-84b): the P/L is the server's decoration of the position (closed) or of the card (open) - VERIFIED: pnl_display; UNVERIFIED:
    // "P/L unverified"; no pnl_status or UNKNOWN: "P/L unknown"; an open row with an unpriced entry: "unknown". The raw realized_pnl / pnl is never rendered
    const r = stage === "CLOSED" ? (position ? p : c) : c.pnl_status ? c : p.pnl_status ? p : c, e = p.average_entry_price || c.entry;
    const shown = r.pnl_status === "VERIFIED" && r.pnl_display != null && r.pnl_display !== "";
    const pnl = stage === "ENTERING" ? "—" : stage !== "CLOSED" && (e == null || e === "" || !isFinite(Number(e)) || Number(e) <= 0 || r.pnl_status === "UNKNOWN") ? "unknown"
      : shown ? `${money(r.pnl_display)}${stage !== "CLOSED" && r === c && c.pnl_pct ? ` (${Number(c.pnl_pct) >= 0 ? "+" : ""}${c.pnl_pct}%)` : ""}` : r.pnl_status === "UNVERIFIED" ? "P/L unverified" : "P/L unknown";
    return { stage, symbol: p.symbol || c.symbol || "—", shares: p.quantity != null ? p.quantity : c.shares != null ? c.shares : "—", entry: p.average_entry_price || c.entry || "—",
             current: stage === "CLOSED" ? p.average_exit_price || c.current || "—" : p.last_price || c.current || "—", pnl, strategy: strategyName || "—",
             entryReason: `READY setup with a reviewable proposal${opened && opened.reason ? ` · ${opened.reason}` : ""}`, holding: held == null ? "—" : `Day ${held} / ${maxHold}`,
             openedAt: p.opened_at || c.since || null, invalidation: p.invalidation_price || d.invalidation_price || null, riskBudget: p.risk_budget || null, exitCycle: num(p.exit_cycle != null ? p.exit_cycle : d.exit_cycle) || 0,
             exitReason: p.exit_reason ? c.reason || cap(words(p.exit_reason)) : c.key === "EXITING" ? c.reason || "" : "", brokerStatus: exitIntent ? `${cap(words(exitIntent.state))}${exitIntent.broker_status ? ` · broker ${words(exitIntent.broker_status)}` : ""}` : "",
             attention: p.attention_reason ? cap(words(p.attention_reason)) : c.key === "ATTENTION" ? c.line || "" : "", closedAt: p.closed_at || null,
             whyHolding: stage === "IN TRADE" || stage === "EXIT REQUIRED" ? holdingLines(card, p, null, limits, frozen || {}) : [] };   // the frozen thresholds when loaded; the stretch rule needs the live panel (TRADE › Why?)
  }

  // ACTIVITY: one timeline (persisted rows only), de-duplicated, grouped for the filters; the Daily Review counts only what the persisted rows support (no market classification, no estimate)
  function dedupe(items) { const seen = new Set(); return items.filter((it) => { const k = `${it.at}|${it.text}`; if (seen.has(k)) return false; seen.add(k); return true; }); }
  function activityItems(src) { return dedupe(timeline(src)).map((it) => ({ ...it, group: GROUP_OF[it.kind] || "system" })); }
  function filterItems(items, filter) { return !filter || filter === "all" ? items : items.filter((it) => it.group === filter); }
  function dailyReview(src, exec, safety, fv, today) {
    const d = (x) => day(x) === today;
    const sys = systemModel(exec, safety);
    const market = (exec && exec.scheduler && exec.scheduler.market) || {};
    const tr = (src.transitions || []).filter((t) => d(t.evaluated_at));
    // Task AO M1 fix (QA-M01-06): "Entries" and "Exits" count fills (FILLED, or a recorded fill quantity), dated by the fill; an attempt, a send without a
    // broker answer, a rejection or a cancel with nothing filled is never counted (submitted_at is recorded before the wire, execution/service.py _submit)
    const aoFilled = (i) => i.state === "FILLED" || (num(i.filled_qty) || 0) > 0;
    const entries = (src.intents || []).filter((i) => i.intent_type === "ENTRY" && aoFilled(i) && d(i.resolved_at || i.updated_at || i.submitted_at));
    const exits = (src.intents || []).filter((i) => i.intent_type === "EXIT" && aoFilled(i) && d(i.resolved_at || i.updated_at || i.submitted_at));
    const closed = (src.positions || []).filter((p) => p.state === "CLOSED" && d(p.closed_at));
    const blocked = (src.proposals || []).filter((p) => p.status === "BLOCKED" && d(p.created_at));
    const safetyBlocks = (src.safety_events || []).filter((e) => ["KILL_ON", "PAUSE_ON", "DAILY_HALT_TRIGGERED"].includes(e.kind) && d(e.at));
    const pnl = todaySummary(src, exec, today, fv).pnl;                              // Wave 2 PR C (C-71): the server's verified-only day total (todaySummary), never a browser sum
    const attention = ((exec && exec.attention_reasons) || []).length + (src.findings || []).filter((f) => f.blocking && d(f.at)).length + ((fv && fv.attention) || []).length;
    return { today, system: sys.loaded ? sys.level : "—", systemCls: sys.cls, market: market.regular_session == null ? "—" : market.regular_session ? "OPEN" : "CLOSED", setupChanges: tr.length,
             symbols: new Set(tr.map((t) => t.symbol)).size, ready: tr.filter((t) => t.to_state === "READY").length, entries: entries.length, exits: exits.length, closed: closed.length,
             blocked: blocked.length, safetyBlocks: safetyBlocks.length, pnl, attention };
  }

  // ---------------------------------------------------------------- rendering ------------------------------------------------------
  const lvl = (l) => (l === "ok" ? "pui-ok" : l === "warn" ? "pui-warn" : l === "bad" ? "pui-bad" : "pui-dim");
  // ---------------------------------------------------------------- risk controls panel (RISK_CONTROLS_PANEL_DESIGN.md 3.4) ---------
  // the label of a server view: its own state_label, else the fallback table
  function safetyLabel(sv, st) { const s = st || (sv && sv.state); return (sv && sv.state === s && sv.state_label) || SAFETY_TEXT[s] || cap(words(s)) || SAFETY_TEXT.UNKNOWN; }
  // ONE effective view for every model (M1): the server's view when the page read it recently; otherwise UNKNOWN with a default kill switch and pause,
  // the last known values kept apart as "last known". No Risk Controls status at all is uncertain too.
  // section 5 row 1: no read has finished yet (no last state, no error): "Checking risk controls…" and no message, never "could not confirm"
  function checkingSafety(sv) { return !!(sv && sv.uncertain && sv.loading && !sv.lastKnown && !sv.error); }
  // Task AO M2a (AO-5): never read is not "could not confirm"; the Risk Controls panel reads it once mounted on TRADE (Final Review m2a3 L-4)
  function uncText(sv) { return aoRiskNotLoaded(sv) ? "Risk status not read on this page; it is read when TRADE opens." : checkingSafety(sv) ? CHECKING_TEXT : UNCERTAIN_TEXT; }
  function killOf(sv) { return !!(sv && !sv.uncertain && sv.kill_switch && sv.kill_switch.active === true); }   // the server's kill flag, never a guess
  // C-1: the sentence saying what does not block manual paper orders; only from a settled server view that carries both flags, never on the kill
  function manualNotBlocked(sv) {
    if (!sv || sv.uncertain || !sv.kill_switch || !sv.no_new_entries) return "";
    if (sv.state === "HALTED") return sv.kill_switch.active === true ? "" : MANUAL_NOT_BLOCKED.daily;
    if (sv.state === "NO_NEW_ENTRIES") return sv.no_new_entries.active === true ? MANUAL_NOT_BLOCKED.pause : MANUAL_NOT_BLOCKED.unavailable;
    return "";
  }
  function effectiveSafety(sv, rc) {
    // J-04 (design 2.1, review H-1): the latch overlay. A counted latch read showed the Emergency Stop saved and no later server view replaced it:
    // the kill switch is shown as a fresh read (HALTED, its label, Clear offered) over the last server view's other fields; never the reverse.
    // Like any read it ages (65 s), and a server view that itself shows the kill, UNKNOWN included, is shown as the server sent it: the panel
    // decides (latchShown, PR #59 review MED-1) and this falls through to the server's own view or to "last known"
    if (rc && rc.latchShown === true && rc.latchKill && rc.latchKill.active === true && !rc.uncertain) {
      const v = sv || {};
      const k = v.kill_switch && typeof v.kill_switch === "object" ? v.kill_switch : {};
      return Object.assign({ daily_loss: {}, no_new_entries: { active: false } }, v,
                           { state: "HALTED", state_label: KILL_LABEL, allowed_new_entry: false, halted: true, reason_text: "Emergency stop active",
                             kill_switch: Object.assign({}, k, { active: true, activated_at: rc.latchKill.activated_at || k.activated_at || null }), uncertain: false, lastKnown: null, latch: true });
    }
    const uncertain = !sv || !rc || !!rc.uncertain;
    if (!uncertain) return Object.assign({}, sv, { uncertain: false, lastKnown: null });
    return { state: "UNKNOWN", state_label: SAFETY_TEXT.UNKNOWN, uncertain: true, loading: !!(rc && rc.loading), error: (rc && rc.error) || null, allowed_new_entry: false, reason_text: "",
             kill_switch: { active: false }, no_new_entries: { active: false }, daily_loss: {},
             lastKnown: sv && sv.state ? { state: sv.state, label: safetyLabel(sv), kill: !!(sv.kill_switch && sv.kill_switch.active === true),
                                           pause: !!(sv.no_new_entries && sv.no_new_entries.active === true), at: rc ? rc.lastGoodAt : null } : null };
  }
  // C-4: the read-only open-order count (the same words as trader_render.js openOrdersLine)
  function openOrdersLine(oo) {
    if (!oo) return "";
    const s = String(oo.status || "UNAVAILABLE").toUpperCase();
    if (oo.count == null || s === "DISABLED" || s === "UNAVAILABLE") return "Open orders at Alpaca: unavailable. Check Alpaca's website.";
    const n = Number(oo.count) >= 500 ? "at least 500" : String(oo.count);
    return `Open orders at Alpaca: ${n}, as of ${oo.at ? `${String(oo.at).slice(11, 16)} UTC` : "—"}${s === "STALE" || s === "STARTING" ? " (stale)" : ""}. This app does not cancel orders. Use Alpaca's website to cancel.`;
  }
  // the Risk card's pending and outcome lines (the same words as trader_render.js safetyMessages), the not-sent line and the open-order line
  function riskOutcomeLines(rc, notSent, killActive) {
    const r = rc || {};
    const oc = r.outcomes || {};
    const out = [];
    if (r.announce) out.push({ key: "announce", cls: "bad", text: String(r.announce) });
    const t = r.now != null ? Number(r.now) : Date.now();
    for (const k of ["stop", "pause", "resume", "clear"]) {
      const x = oc[k];
      if (!x) continue;
      if (x.result === "PENDING") {
        const slow = k === "stop" && x.at != null && t - Number(x.at) > STOP_SLOW_MS;   // J-04: the same words as trader_render.js safetyMessages
        out.push({ key: k, cls: "warn", text: !slow ? `Sending ${ACTION_NAMES[k]}…` : r.latchLast && r.latchLast.active === false ? STOP_NOT_SAVED_TEXT : STOP_CHECKING_SAVED_TEXT });
      }
      else if (x.result === "NOT_CONFIRMED") out.push({ key: k, cls: "bad", text: k === "stop" ? STOP_NOT_CONFIRMED_TEXT : `${ACTION_NAMES[k]} NOT confirmed. Press it again.` });
      else if (k === "stop" && x.note === "posted-unread") out.push({ key: k, cls: "warn", text: "The server confirmed Emergency Stop, but the state could not be re-read." });
      else if (k === "stop" && x.note === "error-but-active") out.push({ key: k, cls: "warn", text: "The request reported an error, but the server shows Emergency Stop active." });
    }
    // the shell's click reached no legacy button; "Emergency Stop was not sent" only when no Stop is in flight and none is active
    if (notSent && ACTION_NAMES[notSent] && !(notSent === "stop" && ((r.pending && r.pending.stop) || killActive))) out.push({ key: "not-sent", cls: "bad", text: `${ACTION_NAMES[notSent]} was not sent.` });
    if (killActive && r.openOrders) out.push({ key: "orders", cls: "", text: openOrdersLine(r.openOrders) });
    return out;
  }
  // MORE › Automation "Trading": one word and one sentence per case (section 4, review SD-LOW-4 and P-LOW-1); never a manual-order sentence on the kill
  function automationTrading(sv) {
    if (!sv || sv.uncertain) return `UNKNOWN · ${uncText(sv)}${sv && sv.lastKnown ? ` Last known: ${sv.lastKnown.label}.` : ""}`;
    const k = sv.kill_switch || {}, p = sv.no_new_entries || {};
    if (sv.state === "TRADING_ALLOWED") return "ALLOWED";
    const c1 = manualNotBlocked(sv) ? ` ${manualNotBlocked(sv)}` : "";
    if (sv.state === "NO_NEW_ENTRIES") return p.active === true ? `PAUSED · New automatic entries paused.${c1}` : `BLOCKED · New automatic entries blocked: daily-loss data unavailable.${c1}`;
    if (sv.state === "HALTED") return k.active === true ? `STOPPED · ${STOP_ROW_TEXT}` : `STOPPED · New automatic entries stopped.${c1}`;
    return `UNKNOWN · Risk status unknown. ${UNKNOWN_EXPLAIN}`;
  }
  // the status bar's own messages: the banner wins over everything; otherwise the Emergency Stop outcome and the "part of this page" line
  function barModel(f) {
    const o = f || {};
    const banner = !!(o.scriptsMissing || o.noLegacyStop || o.confirmHidden);
    const rc = o.rc || null;
    const sx = rc && rc.outcomes ? rc.outcomes.stop : null;
    let outcome = "", cls = "";
    const unc = !!(rc && rc.uncertain) || o.killShown === false;                  // uncertain, or a fresh view that does not show the kill (a server UNKNOWN's default)
    const t = o.now != null ? Number(o.now) : (rc && rc.now != null ? Number(rc.now) : Date.now());
    let fallback = false;
    if (!banner && sx) {
      if (sx.result === "PENDING") {                                                // J-04: after 10 s, what the saved-state reads found so far
        const slow = sx.at != null && t - Number(sx.at) > STOP_SLOW_MS;
        outcome = !slow ? "Sending Emergency Stop…" : rc.latchLast && rc.latchLast.active === false ? STOP_NOT_SAVED_TEXT : STOP_CHECKING_SAVED_TEXT; cls = "warn";
      }
      else if (sx.result === "NOT_CONFIRMED") { outcome = STOP_NOT_CONFIRMED_BAR_TEXT; cls = "bad"; fallback = true; }   // J-04: the F2 commands follow, with this page's port
      else if (sx.note === "posted-unread") { outcome = "The server confirmed Emergency Stop, but the state could not be re-read."; cls = "warn"; }
      else if (unc) { outcome = "Last known: Emergency Stop active. Could not confirm the current state."; cls = "warn"; }   // only a fresh read is shown as the present
      else if (sx.note === "error-but-active") { outcome = "The request reported an error, but the server shows Emergency Stop active."; cls = "bad"; }
      else { outcome = "Emergency Stop active"; cls = "bad"; }
    }
    if (!banner && !outcome && rc && rc.announce) { outcome = String(rc.announce); cls = "bad"; }
    // J-04: while this tab preempts its background reads for the Stop, the bar says so (an aborted health read may show "Backend unreachable" meanwhile)
    const paused = !banner && !!(rc && rc.preempting);
    return { banner, outcome, cls, fallback, paused, partial: !banner && !!o.tabsDead, confirm: !banner && !!o.confirm, port: String(o.port || "8000"),
             ao: o.ao || null };                                                     // Task AO M2a (AO-5): the bar's in-memory inputs, carried to statusHtml as built
  }
  const commandsHtml = (port) => `<code>${esc(f2Post(port))}</code><code>${esc(f2Read(port))}</code>`;   // the F2 commands (README › Emergency Stop fallback), this page's port: displayed text, never fetched
  function fallbackHtml(text, port) {
    // J-04: the NOT confirmed line with the same two commands as the banner
    return `<div class="pui-banner" data-pui-bar-fallback role="alert"><b>${esc(text)}</b>${commandsHtml(port)}` +
      `<span>Success is True from the second command; False means not saved (run the first again); a blank means no answer, no state row or unreadable: see README.md, "Emergency Stop fallback" (F3).</span></div>`;
  }
  function bannerHtml(port) {
    return `<div class="pui-banner" data-pui-banner role="alert"><b>${esc(BANNER_TEXT)}</b>${commandsHtml(port)}` +
      `<span>Success is True from the second command. More in README.md, "Emergency Stop fallback".</span></div>`;
  }

  function statusHtml(exec, safety, opts) {
    const o = opts || {};
    const segs = statusModel(exec, safety, o);
    const sys = systemModel(exec, safety);
    const bar = o.bar || barModel({});
    const aoBar = aoBarModel(bar, exec, safety, sys);                            // Task AO M2a (AO-5): never throws (a neutral model on any error), so the Stop below always renders
    const seg = (s) => s.key === "system"
      ? `<button type="button" class="pui-seg ${esc(s.cls)}" data-pui-seg="system" data-pui="system" aria-expanded="${o.sysOpen ? "true" : "false"}" title="System status: click for the details">${esc(s.text)} <span class="pui-caret">${o.sysOpen ? "▾" : "▸"}</span></button>`
      : `<span class="pui-seg ${esc(s.cls)}" data-pui-seg="${esc(s.key)}">${esc(s.text)}</span>`;
    const auto = `<span class="pui-auto" data-pui-auto="${esc(segs[3].state)}" title="Paper Auto: the controls are on the Risk card"><span class="pui-seg ${esc(segs[3].cls)}" data-pui-seg="auto">${esc(segs[3].text)}</span></span>`;
    // B-2: Emergency Stop in the bar, in every section, outside every tab; its confirmation lives in the bar too (design 3.4, review HIGH-1)
    const stop = bar.banner ? "" : `<button type="button" class="pui-seg bad pui-bar-stop" data-pui="stop-bar" title="Emergency Stop: saved on the server, then confirmed by a read">Emergency Stop</button>`;
    const msg = bar.banner ? bannerHtml(bar.port) : (bar.outcome && bar.fallback ? fallbackHtml(bar.outcome, bar.port) : bar.outcome ? `<span class="pui-bar-msg ${lvl(bar.cls)}" data-pui-bar-outcome>${esc(bar.outcome)}</span>` : "") +
      (bar.paused ? `<span class="pui-bar-msg pui-warn" data-pui-bar-paused>${esc(PANELS_PAUSED_TEXT)}</span>` : "") +   // J-04
      (bar.partial ? `<span class="pui-bar-msg pui-warn" data-pui-bar-partial>${esc(PARTIAL_TEXT)}</span>` : "");
    const details = o.sysOpen ? `<div class="pui-system-details" data-pui-system-details>` + (sys.items.length ? sys.items.map((i) => `<div class="${lvl(i.level)}">${i.level === "ok" ? "✓" : "⚠"} ${esc(i.text)}${i.reason ? ` <span class="pui-sub">· ${esc(i.reason)}</span>` : ""}</div>`).join("")
      : `<div class="pui-dim">System status not loaded yet.</div>`) + `</div>` : "";
    return segs.slice(0, 3).map(seg).join("") +
      (aoBar.feed ? `<span class="pui-seg ao-feed ${esc(aoBar.feed.cls)}" data-ao-bar="feed" title="${esc(aoBar.feed.title)}">${esc(aoBar.feed.text)}</span>` : "") +   // Task AO M2a (AO-5)
      (aoBar.engine ? `<span class="pui-seg ao-engine${aoBar.engine.cls ? ` ${esc(aoBar.engine.cls)}` : ""}" data-ao-bar="engine" title="${esc(aoBar.engine.title)}">${esc(aoBar.engine.text)}</span>` : "") +   // always there once AO's inputs are: one reserved width
      auto + stop + `<span class="pui-tagline" data-pui-tagline>${esc(TAGLINE)}</span>` + (!bar.banner && msg ? `<span class="ao-bar-break" aria-hidden="true"></span>` : "") + msg + (bar.confirm ? confirmHtml("stop", "stop-bar") : "") +   // Task AO M2a (AO-1): a message starts a line of its own, never the Stop's
      // Task AO M2a (AO-5): AO's own message lines (a fresh view's stop, since and by; the Paper Bot read) come after the bar's open Stop confirmation, so their
      // arrival or departure never moves "Confirm Emergency Stop" under the pointer (Final Review m2a3 L-5); none under the banner. Their own break only when
      // they are the first message and no confirmation is open (an empty flex line above the confirmation would add the bar's row gap; it is a full line itself)
      (!bar.banner && !msg && !bar.confirm && (aoBar.stop || aoBar.pb) ? `<span class="ao-bar-break" aria-hidden="true"></span>` : "") +
      (!bar.banner && aoBar.stop ? `<span class="pui-bar-msg pui-bad" data-ao-bar="stop-active">${esc(aoBar.stop)}</span>` : "") +
      (!bar.banner && aoBar.pb ? `<span class="pui-bar-msg pui-warn" data-ao-bar="paper-bot">${esc(aoBar.pb)}</span>` : "") + details;
  }

  function confirmHtml(kind, id) {
    const c = CONFIRM[kind];
    if (!c) return "";
    const key = id || kind;                                                        // the status bar's own confirmation is "stop-bar" (design 3.4)
    // Task AO M2b (AO-8, AC8.3): the dialog is named by its title and described by its text (ids from the key; one dialog per key at a time)
    return `<div class="pui-confirm ${esc(c.cls)}" data-pui-confirm="${esc(key)}" role="alertdialog" aria-live="assertive" aria-labelledby="ao-c-${esc(key)}-t" aria-describedby="ao-c-${esc(key)}-d">` +
      `<b id="ao-c-${esc(key)}-t">${esc(c.title)}</b><p id="ao-c-${esc(key)}-d">${esc(c.text)}</p>` +
      `<div class="pui-row"><button type="button" class="pui-btn ${esc(c.cls)}" data-pui="${esc(key)}-confirm">${esc(c.ok)}</button><button type="button" class="pui-btn" data-pui="${id ? `${esc(id)}-cancel` : "cancel"}">Cancel</button></div></div>`;
  }

  function controlsHtml(exec, safety, avail, confirm, opts) {
    const m = controlsModel(exec, safety, avail, opts);
    const aoWhy = aoControlWhy(safety, opts), aoPbLine = aoPbRowLine(opts);         // Task AO M2a (AO-5): why a control is disabled; a failed Paper Bot read
    const row = (key, title, r) => `<div class="pui-ctl-row" data-pui-row="${key}" data-pui-status="${esc(r.label)}"><span class="pui-ctl-name">${esc(title)}</span><b class="pui-ctl-status ${key === "stop" ? (r.label === "ACTIVE" || r.label === "UNKNOWN" ? "pui-bad" : "pui-dim") : r.label === "ON" || r.label === "ALLOWED" ? "pui-ok" : r.label === "PAUSED" || r.label === "BLOCKED" ? "pui-warn" : r.label === "STOPPED" || r.label === "UNKNOWN" ? "pui-bad" : "pui-dim"}">${esc(r.label)}</b>` +
      `<span class="pui-ctl-action">${r.action ? `<button type="button" class="pui-btn ${r.action === "auto-on" ? "go" : r.action === "stop" ? "stop" : r.action === "clear" || r.action === "auto-off" ? "danger" : ""}" data-pui="${esc(r.action)}"${r.enabled ? "" : " disabled"}${r.action && !r.enabled ? ` aria-describedby="ao-why-${esc(key)}" title="${esc(aoWhy[key])}"` : ""}>${esc(r.actionLabel)}</button>` : ""}${r.action && !r.enabled ? `<span class="pui-sub ao-ctl-why" id="ao-why-${esc(key)}" data-ao-why="${esc(key)}">${esc(aoWhy[key])}</span>` : ""}</span>` +
      `<span class="pui-ctl-text">${esc(r.text)}${key === "auto" && aoPbLine ? ` ${esc(aoPbLine)}` : ""}</span></div>` + (r.failure ? `<div class="pui-ctl-fail pui-bad" data-pui-auto-error>${esc(r.failure)}</div>` : "") +
      (confirm && ((confirm === "auto-on" && key === "auto") || ((confirm === "stop" || confirm === "clear") && key === "stop")) ? confirmHtml(confirm) : "");
    const sm = sessionModel(exec, safety, opts);                                          // Paper Auto and the gate are independent: the valid combination, named
    return `<div class="pui-ctl" data-pui-controls data-pui-auto-state="${esc(m.auto.key)}"><h5>Automation / Trading Controls</h5>` + row("auto", "Paper Auto", m.auto) + row("trading", "Trading", m.trading) + row("stop", "Emergency Stop", m.stop) +
      `<div class="pui-session" data-pui-session="${esc(sm.headline)}"><span class="pui-session-k">Trading session</span><b>${esc(sm.headline)}</b><span class="pui-sub">${esc(sm.text)}</span></div></div>`;
  }

  function cardsHtml(ctx) {
    const a = agentModel(ctx.card, ctx.dom.setupState, ctx.safety && ctx.safety.state, ctx.exec, !!(ctx.safety && ctx.safety.uncertain), killOf(ctx.safety));
    const m = marketModel(ctx.dom);
    const r = riskModel(ctx.exec, ctx.safety);
    const p = positionModel(ctx.card, ctx.position, ctx.limits);
    const sl = setupLines(a, ctx.dom);
    const note = positionNote(ctx.card, ctx.exec, ctx.safety);
    const sym = ctx.symbol || "—";
    const sm = strategyModel(ctx.card, ctx.dom, ctx.registry, ctx.dom.proposalState);
    const bl = blockerModel(ctx.exec, ctx.safety, ctx.dom, ctx.terminal, ctx.limits, gateFor(ctx.unified, ctx.symbol));   // + Stage 6.9.1 entry gate
    const aoStage = aoCardStage(ctx.card);                                              // Task AO M1 (AO-3): the ENTERING card's send stage (Position card)
    // Task AO M1 (D4): the executor's own latest result for this ticker (the Bot Activity payload this page polls); ctx.aoAct / ctx.aoConn only in tests
    const aoExe = sm.ready ? aoExecutorResult(ctx.aoAct !== undefined ? ctx.aoAct : state.botAct, ctx.aoConn !== undefined ? ctx.aoConn : state.botConn, ctx.symbol) : null;
    const fold = (key, open, label, body) => `<details class="pui-fold pui-why" data-pui-fold="${key}"${open ? " open" : ""}><summary data-pui="fold:${key}">${esc(label)}</summary><div class="pui-why-body">${body}</div></details>`;
    const why = fold("why", !!ctx.whyOpen, "Why?", whyHtml(whyModel(ctx), !!ctx.techOpen));
    // the strategy display (real state only): best setup / best strategy from the registry, no invented supporting strategies, no opportunity score; READY adds the execution line
    const strat = `<div class="pui-strategy" data-pui-strategy="${esc(sm.bestId || "")}"><div class="pui-line"><span class="pui-dim">${esc(sm.label)}</span> · ${esc(sm.loaded ? sm.best || "No strategy result available" : "—")}</div>` +
      (sm.ready ? `<div class="pui-sub">${esc(sm.supportingText)} ${esc(sm.scoreText)}</div>` : "") + `</div>`;
    const exe = sm.ready ? `<div class="pui-line ao-exec-latest" data-pui-exec-latest="${esc(aoExe.key)}" title="${esc(aoExe.title)}"><span class="pui-dim">${esc(aoExe.head)}</span> <b>${esc(aoExe.label)}</b>` +
      `${aoExe.text ? ` · ${esc(aoExe.text)}` : ""}${aoExe.when ? ` <span class="pui-sub">· ${esc(aoExe.when)}</span>` : ""}</div>` +   // Task AO M1 (D4): the executor's own latest result, authoritative
      `<div class="pui-exec ${bl.level === "blocked" ? "pui-warn" : bl.level === "ok" ? "pui-ok" : "pui-dim"}" data-pui-exec="${esc(bl.level)}" data-pui-blocker="${esc(bl.code)}"><b>${esc(bl.title)}</b>${bl.level === "ok" ? "" : ` · ${esc(bl.reason)}`}` +
      ` <span class="pui-sub" data-pui-precheck>· this page's pre-check</span></div>` : "";
    const actions = sm.ready ? `<div class="pui-row pui-actions"><button type="button" class="pui-btn" data-pui="fold:why">Why?</button>${sm.proposalLink ? `<button type="button" class="pui-btn" data-pui="proposal">View Proposal</button>` : ""}</div>` : "";
    const agent = `<div class="pui-card agent primary" data-pui-card="agent" data-pui-primary data-agent="${esc(a.label)}"><h4>Agent · ${esc(sym)}</h4><div class="pui-big">${esc(a.label)}</div><div class="pui-sub">${esc(a.text)}</div>` +
      `${note ? `<div class="pui-line pui-note-line" data-pui-position-note>${esc(note)}</div>` : ""}${sl.line ? `<div class="pui-line">${esc(sl.line)}</div>` : ""}${sl.sub ? `<div class="pui-sub">${esc(sl.sub)}</div>` : ""}${strat}${exe}${actions}${why}</div>`;
    const posDetails = p.open ? fold("pos", !!ctx.posOpen, "Details", `<div class="pui-kv"><span>Position state</span><b>${esc(p.state || "—")}</b><span>Invalidation level</span><b>${esc(p.invalidation || "—")}</b><span>Status</span><b>${esc(p.status)}</b></div>` +
      `<div class="pui-sub">Broker orders, fills and reconciliation live under POSITIONS.</div>`) : "";
    const pos = p.open ? `<div class="pui-card position" data-pui-card="position" data-open="1"><h4>Position</h4><div class="pui-big">${esc(p.symbol)} · ${esc(p.shares)} share${Number(p.shares) === 1 ? "" : "s"}</div>` +
      `<div class="pui-kv"><span>Entry</span><b>${esc(p.entry)}</b><span>Current</span><b>${esc(p.current)}</b><span>P/L</span><b>${esc(p.pnl)}</b></div><div class="pui-line">${esc(p.holding)} · ${esc(p.status)}</div>` +
      (p.reason ? `<div class="pui-sub">${esc(p.reason)}</div>` : "") + (exposureLines(ctx.unified, p.symbol) || "") + posDetails + `</div>`   // Stage 6.9: other accounts named, never merged
      : (exposureCardHtml(p.entering ? null : ctx.unified, ctx.symbol) || accountCardHtml(p.entering ? null : ctx.account, ctx.symbol) ||   // Stage 6.9 / 6.8: holdings the bot does not manage are named, never hidden
         `<div class="pui-card position" data-pui-card="position" data-open="0"><h4>Position</h4><div class="pui-big">${esc(p.entering ? "Entering" : "No position")}</div><div class="pui-sub">${esc(p.entering ? (aoStage === "SENT" ? "Order submitted. Waiting for broker fill." : aoStage === "ATTEMPTED" ? "Send attempt recorded. No status reported yet." : aoStage === "UNKNOWN" ? "Entry intent recorded. No status reported yet." : "Entry intent recorded. Not sent.") : a.key === "ENTRY_FAILED" ? "The entry did not fill. No automatic replacement order." : "")}</div></div>`);
    const riskDetails = fold("risk", !!ctx.riskOpen, "Details", r.lines.slice(1).map((l) => `<div class="${lvl(l.level)}">${l.ok ? "✓" : "⚠"} ${esc(l.text)}</div>`).join("") || `<div class="pui-dim">No further detail.</div>`);
    const aoRisk = aoRiskMeta(ctx.safety, ctx.rc);                                      // Task AO M2a (AO-5): never throws; empty while uncertain, last known under the latch
    const risk = `<div class="pui-card risk" data-pui-card="risk" data-risk="${esc(r.level)}" data-kill="${r.killActive ? "1" : "0"}"><h4>Risk</h4><div class="pui-big">${esc(r.headline)}</div>` +
      (r.primary ? `<div class="pui-sub ${r.critical ? "pui-bad" : ""}" data-pui-risk-reason>${esc(r.primary)}</div>` : "") +
      (r.explain ? `<div class="pui-sub" data-pui-risk-explain>${esc(r.explain)}</div>` : "") +
      riskOutcomeLines(ctx.rc, ctx.notSent, r.killActive).map((x) => `<div class="pui-outcome ${lvl(x.cls)}" data-pui-outcome="${esc(x.key)}">${esc(x.text)}</div>`).join("") +
      controlsHtml(ctx.exec, ctx.safety, ctx.avail, ctx.confirm, { autoPending: ctx.autoPending, autoError: ctx.autoError }) +
      // Task AO M2a (AO-5): the daily-loss progress and the stop and pause metadata of a fresh view, below the three control rows (they keep their place)
      (aoRisk.daily || aoRisk.kill || aoRisk.pause ? `<div class="pui-sub ao-risk-meta" data-ao-risk>${aoRisk.daily ? `<div data-ao-risk-line="daily">${esc(aoRisk.daily)}${aoRisk.meter ? ` <meter class="ao-meter" min="0" max="${esc(aoRisk.meter.max)}" value="${esc(aoRisk.meter.value)}" aria-label="Daily loss toward the limit"></meter>` : ""}</div>` : ""}` +
        `${aoRisk.kill ? `<div data-ao-risk-line="kill">${esc(aoRisk.kill)}</div>` : ""}${aoRisk.pause ? `<div data-ao-risk-line="pause">${esc(aoRisk.pause)}</div>` : ""}</div>` : "") +
      riskDetails + `</div>`;
    return focusHtml(priorityModel(ctx)) + agent + pos + risk;
  }

  // the focus strip above the cards: the first item of the priority model (a system problem outranks a stock); never a card, never a decision
  function focusHtml(pr) {
    const f = pr && pr.focus;
    if (!f) return "";
    const act = !f.action ? "" : f.action.go ? `<button type="button" class="pui-link" data-pui="go:${esc(f.action.go)}">${esc(f.action.label)} ▸</button>`
      : f.action.fold ? `<button type="button" class="pui-link" data-pui="fold:${esc(f.action.fold)}">${esc(f.action.label)}</button>` : f.action.pui ? `<button type="button" class="pui-link" data-pui="${esc(f.action.pui)}">${esc(f.action.label)} ▸</button>` : "";
    return `<div class="pui-focus ${esc(f.kind.toLowerCase())}" data-pui-focus="${esc(f.kind)}" data-pui-focus-rank="${f.rank}"><span class="pui-focus-k">Focus</span><b>${esc(f.title)}</b><span class="pui-focus-text">${esc(f.text)}</span>${act}</div>`;
  }

  // the WHY panel body: the question, the seven sections in plain words, the raw values under a Technical details fold (level 3)
  function whyHtml(w, techOpen) {
    return `<div class="pui-why-q">${esc(w.question)}</div>` + w.sections.map(([t, lines]) => `<div class="pui-why-sec" data-pui-why="${esc(t.toLowerCase().replace(/[^a-z]+/g, "-"))}"><span class="pui-why-t">${esc(t)}</span>${lines.map((l) => `<div>${esc(l)}</div>`).join("")}</div>`).join("") +
      `<div class="pui-why-sec" data-pui-why="stored"><span class="pui-why-t">Stored state</span><div>Stored setup state ${esc(w.technical[4][1])} · Proposal status ${esc(w.technical[5][1])}</div></div>` +
      `<details class="pui-fold pui-tech" data-pui-fold="tech"${techOpen ? " open" : ""}><summary data-pui="fold:tech">Technical details</summary><div class="pui-kv">${w.technical.map(([k, v]) => `<span>${esc(k)}</span><b>${esc(v)}</b>`).join("")}</div>` +
      (w.setupReason ? `<div class="pui-sub">${esc(w.setupReason)}</div>` : "") + (w.blockers.length ? `<div class="pui-sub">Not ready: ${esc(w.blockers.join(" · "))}</div>` : "") + `</details>`;
  }

  // POSITIONS: one lifecycle card per open or pending paper position (ENTERING · IN TRADE · EXIT REQUIRED · EXITING · NEEDS ATTENTION) with strategy, entry reason, risk / invalidation,
  // holding duration, "Why still holding?" and the exit / broker order status; the exit logic itself is untouched (display of the persisted position only)
  function positionsHtml(rows) {
    if (!rows.length) return `<div class="pui-empty" data-pui-empty>No open paper position. The Agent opens one only when a setup is READY and every risk check passes.</div>`;
    return `<div class="pui-grid">` + rows.map(({ card, model, agent, life }) => {
      const L = life || positionLifecycle(null, card, [], null, null, []);
      return `<div class="pui-pos" data-pui-pos="${esc(card.symbol)}" data-position-id="${esc(card.position_id || "")}" data-pui-stage="${esc(L.stage)}">` +
        `<div class="pui-sym"><span>${esc(card.symbol)}</span><span class="pui-state">${esc(L.stage)}</span></div>` +
        (model.open ? `<div class="pui-kv"><span>Quantity</span><b>${esc(model.shares)}</b><span>Entry</span><b>${esc(model.entry)}</b><span>Current</span><b>${esc(model.current)}</b><span>P/L</span><b>${esc(model.pnl)}</b><span>Holding</span><b>${esc(model.holding)}</b></div>`
                    : `<div class="pui-sub">${esc(card.key === "ENTERING" && aoCardStage(card) !== "SENT" ? `${agent.text}${card.shares != null ? ` · ${card.shares} share${Number(card.shares) === 1 ? "" : "s"}` : ""}` : card.line || agent.text)}</div>`) +   // Task AO M1: an unsent intent's row uses the shell's words
        `<div class="pui-kv pui-life"><span>Strategy</span><b>${esc(L.strategy)}</b><span>Entry reason</span><b>${esc(L.entryReason)}</b>` +
        (L.invalidation ? `<span>Risk / invalidation</span><b>${esc(L.invalidation)}${L.riskBudget ? ` · budget ${esc(L.riskBudget)}` : ""}</b>` : "") + (L.openedAt ? `<span>Holding since</span><b>${esc(day(L.openedAt))} ${esc(hm(L.openedAt))}</b>` : "") + `</div>` +
        (L.stage === "EXIT REQUIRED" || L.stage === "EXITING" ? `<div class="pui-line pui-warn" data-pui-exit>${esc(L.stage)}${L.exitReason ? ` · ${esc(L.exitReason)}` : ""}${L.brokerStatus ? ` · order ${esc(L.brokerStatus)}` : ""}</div>` : "") +
        (L.stage === "NEEDS ATTENTION" && L.attention ? `<div class="pui-line pui-bad">${esc(L.attention)}</div>` : "") +
        (L.whyHolding.length ? `<details class="pui-fold" data-pui-fold="holding"><summary>Why still holding?</summary><div class="pui-why-body">${L.whyHolding.map((l) => `<div>${esc(l)}</div>`).join("")}</div></details>` : "") +
        `<div class="pui-sub">${esc(card.reason || "")}</div>` +
        // Task AO M2b (AO-8): a native button, so the card opens from the keyboard too; its click bubbles to the card's own listener (the same read a mouse click makes)
        `<button type="button" class="pui-link ao-pos-open" aria-label="Details for ${esc(card.symbol)}">Details ▸</button></div>`;
    }).join("") + `</div>`;
  }

  // the closed paper trades: realized paper P/L and the exit reason per position (persisted rows; nothing recomputed)
  function closedHtml(positions, strategyName, limits) {
    const closed = (positions || []).filter((p) => p.state === "CLOSED").sort((a, b) => ((a.closed_at || "") < (b.closed_at || "") ? 1 : -1)).slice(0, 20);
    if (!closed.length) return `<div class="pui-sub" data-pui-closed-empty>No closed paper trade yet.</div>`;
    return `<div class="pui-grid" data-pui-closed>` + closed.map((p) => { const L = positionLifecycle(p, { key: "CLOSED", symbol: p.symbol }, [], limits, strategyName, []);
      return `<div class="pui-pos pui-closed" data-pui-closed-pos="${esc(p.symbol)}" data-pui-stage="CLOSED"><div class="pui-sym"><span>${esc(p.symbol)}</span><span class="pui-state">CLOSED</span></div>` +
        `<div class="pui-kv"><span>Realized paper P/L</span><b>${esc(L.pnl)}</b><span>Exit reason</span><b>${esc(L.exitReason || "—")}</b><span>Entry → exit</span><b>${esc(L.entry)} → ${esc(L.current)}</b><span>Shares</span><b>${esc(p.entry_qty != null ? p.entry_qty : "—")}</b>` +
        `<span>Held</span><b>${esc(L.holding)}</b><span>Closed</span><b>${esc(day(p.closed_at))} ${esc(hm(p.closed_at))}</b></div></div>`; }).join("") + `</div>`;
  }

  function positionDetailsHtml(d) {
    const kv = (rows) => `<div class="pui-kv">${rows.map(([k, v]) => `<span>${esc(k)}</span><b>${esc(v == null || v === "" ? "—" : v)}</b>`).join("")}</div>`;
    const ev = (d.events || []).slice(-8).map((e) => `<li>${esc(hm(e.at))} · ${esc(words(e.kind))}${e.to_state ? ` → ${esc(words(e.to_state))}` : ""}${e.reason ? ` · ${esc(words(e.reason))}` : ""}</li>`).join("");
    const intents = (d.intents || []).map((i) => `<li>${esc(i.intent_type)} ${esc(i.side)} ${esc(i.qty)} · ${esc(words(i.state))}${esc(aoSendNote(i))}${i.filled_qty ? ` · filled ${esc(i.filled_qty)} @ ${esc(i.filled_avg_price || "—")}` : ""}${i.broker_order_id ? ` · broker ${esc(String(i.broker_order_id).slice(0, 8))}` : ""}</li>`).join("");
    return `<div class="pui-pos-details" data-pui-pos-details="${esc(d.symbol)}"><b>${esc(d.symbol)}</b> · ${esc(d.agent)}` +
      kv([["Setup state", d.setup], ["Demand", d.demand], ["Evidence", d.evidence], ["Exit monitoring", d.exit], ["Risk", d.risk], ["Position state", d.state], ["Invalidation level", d.invalidation]]) +
      `<div class="pui-sub">Broker orders and fills</div><ul>${intents || "<li>none</li>"}</ul><div class="pui-sub">Recent events</div><ul>${ev || "<li>none</li>"}</ul></div>`;
  }

  function activityHtml(src, exec, fv, today, opts) {
    const o = opts || {};
    const dr = dailyReview(src, exec, o.safety, fv, today);
    const items = filterItems(activityItems(src), o.filter).slice(0, 120);
    let last = "";
    const rows = items.map((it) => { const d = day(it.at); const head = d !== last ? `<li class="pui-day">${esc(d === today ? "Today" : d)}</li>` : ""; last = d; return head + `<li class="${esc(it.cls)}" data-pui-kind="${esc(it.kind)}" data-pui-group="${esc(it.group)}"><time>${esc(hm(it.at))}</time><span>${esc(it.text)}</span></li>`; }).join("");
    // the Daily Review: only counts the persisted rows support (no market classification, no estimate); the market state is the scheduler's regular-session flag
    const review = `<div class="pui-today" data-pui-today>` + [["System", dr.system], ["Market", dr.market], ["Setup changes", dr.setupChanges], ["READY setups", dr.ready], ["Entries", dr.entries], ["Exits", dr.exits],
      ["Blocked", dr.blocked], ["Safety blocks", dr.safetyBlocks], ["Paper P/L", dr.pnl], ["Attention", dr.attention]]
      .map(([k, v]) => `<div class="pui-card"><h4>${esc(k)}</h4><div class="pui-big ${k === "Attention" && v ? "pui-bad" : k === "System" ? lvl(dr.systemCls) : ""}">${esc(v)}</div></div>`).join("") + `</div>`;
    const filters = `<div class="pui-filters" data-pui-filters>${FILTERS.map(([id, label]) => `<button type="button" class="pui-chip${(o.filter || "all") === id ? " active" : ""}" data-pui-filter="${id}">${esc(label)}</button>`).join("")}</div>`;
    const FVlib = G.ForwardValidation || null;
    const fvm = fv && FVlib ? FVlib.summaryModel(fv) : null;
    const fvh = fvm && fvm.loaded ? FVlib.headline(fvm) : null;                      // Wave 2 PR C (C-37, N-11): the run line and the all-time line together, the promotion view beside them
    const val = `<div class="pui-validation" data-pui-validation><h3>Validation</h3>` + (fvm && fvm.loaded ?
      `<div class="pui-kv"><span>Sessions</span><b>${esc(fvm.sessionsLabel)}</b><span>Healthy</span><b>${esc(fvm.healthy)}</b><span>Duplicates</span><b>${esc(fvm.duplicates)}</b><span>Recon issues</span><b>${esc(fvm.reconIssues)}</b></div>` +
      `<div class="pui-line" style="margin-top:6px">Strategy <b>${esc(fvm.edgeLabel)}</b>${fvm.insufficient ? ` <span class="pui-sub">${esc(fvm.insufficientText)}</span>` : ""}</div>` +
      `<div class="pui-sub" data-pui-fv-run>${esc(fvh.run)}</div><div class="pui-sub" data-pui-fv-alltime>${esc(fvh.allTime)}</div>` + (fvh.promotion ? `<div class="pui-sub" data-pui-fv-promotion>${esc(fvh.promotion)}</div>` : "") +
      (fvm.needsAttention ? `<div class="pui-bad">⚠ ${esc(fvm.critical ? "NEEDS ATTENTION" : "Needs a look")}: ${fvm.attention.map((a) => esc(words(a.code))).join(", ")}</div>` : "")
      : `<div class="pui-empty">Validation status unavailable.</div>`) + `<div><a href="forward_validation.html" target="_blank" rel="noopener" data-pui-fv-link>View validation details</a></div></div>`;
    return `<h2>Activity</h2><h3>Today${dr.today ? ` · ${esc(dr.today)}` : ""}</h3>` + review + filters +
      `<ul class="pui-timeline" data-pui-timeline>${rows || '<li class="pui-day">No activity yet.</li>'}</ul>` + val +
      `<details class="pui-fold" data-pui-alerts-fold><summary>Rule alerts and setup alerts (legacy lists)</summary></details>`;
  }

  // MORE: three collapsed groups (progressive disclosure); a group opens on click, an item opens its panel below or its legacy workspace; the Diagnostics tools are a nested fold
  function moreHtml(groups, open) {
    const o = open || {};
    const item = (it) => it.href ? `<a href="${esc(it.href)}" target="_blank" rel="noopener" data-pui-more="${esc(it.href)}">${esc(it.label)}</a>`
      : it.tools ? `<details class="pui-more-sub" data-pui-sub="${esc(it.action || "tools")}"${o[it.action] ? " open" : ""}><summary data-pui-sub-toggle="${esc(it.action || "tools")}">${esc(it.label)}</summary>${it.tools.map((t) => `<button type="button" data-pui-more="tab:${esc(t.tab)}">${esc(t.label)}</button>`).join("")}</details>`
      : `<button type="button" data-pui-more="${esc(it.action ? "action:" + it.action : "tab:" + it.tab + (it.lab && it.lab !== true ? ":" + it.lab : ""))}">${esc(it.label)}</button>`;
    return `<h2>More</h2><p class="pui-sub">Research, system and settings. Nothing here is removed; it is simply not part of the daily TRADE workflow.</p><div class="pui-more">` +
      groups.map((g) => `<details class="pui-more-group" data-pui-group="${esc(g.title)}"${o[g.id] ? " open" : ""}><summary data-pui-group-toggle="${esc(g.id)}"><h3>${esc(g.title)}</h3><span class="pui-sub">${esc(g.text)}</span></summary>` +
        g.items.map(item).join("") + (g.id === "research" ? `<button type="button" data-pui-more="tab:scanner">Market Scanner</button><button type="button" data-pui-more="tab:dataquality">Data Quality</button>` : "") + (g.id === "settings" ? `<span class="pui-sub">Server-side configuration (config.py / .env). Secrets are never shown.</span>` : "") + `</details>`).join("") + `</div>` +
      `<div id="pui-more-body"></div>`;
  }

  // the Strategy Lab registry (MORE › Research › Strategy Lab): every registered strategy with its real lifecycle status; placeholders are marked as such and never active
  function registryHtml(reg, views, error) {
    const rows = (reg && reg.strategies) || [];
    const badge = (s) => `<span class="pui-badge ${s.implemented ? (s.active ? "ok" : "") : "dim"}" data-pui-status="${esc(s.status)}">${esc(s.status_label || cap(words(s.status)))}</span>` +
      (s.implemented ? "" : ` <span class="pui-badge dim" data-pui-placeholder>placeholder · not active</span>`);
    const qc = reg && reg.quantconnect;
    return `<div class="pui-lab" data-pui-lab-panel><h3>Strategy Lab</h3><p class="pui-sub">${esc((reg && reg.disclaimer) || "")}</p>` +
      `<div class="pui-pipeline" data-pui-pipeline>${((reg && reg.pipeline) || []).map(esc).join(" → ")}</div>` +
      `<div class="pui-sources">${((reg && reg.sources) || []).map((s) => `<span class="pui-badge" data-pui-source="${esc(s.source)}" title="${esc(s.note || "")}">${esc(s.source)} · ${s.count}</span>`).join("")}` +
      (qc && !qc.integrated ? `<span class="pui-sub">QuantConnect: source supported, ${qc.registered} registered, not integrated (adapter architecture only).</span>` : "") + `</div>` +
      `<table class="pui-registry" data-pui-registry><thead><tr><th>Strategy</th><th>Source</th><th>Lifecycle</th><th>Validation</th><th>Horizon</th><th>Direction</th><th>Version</th><th>Updated</th></tr></thead><tbody>` +
      rows.map((s) => `<tr data-pui-strategy-row="${esc(s.strategy_id)}" data-pui-implemented="${s.implemented ? "1" : "0"}" data-pui-active="${s.active ? "1" : "0"}"><td><button type="button" class="pui-link" data-pui-lab="${esc(s.strategy_id)}">${esc(s.display_name)}</button><div class="pui-sub">${esc(s.strategy_id)}</div></td>` +
        `<td>${esc(s.source)}</td><td>${badge(s)}</td><td>${svBadge(s)}</td><td>${esc(words(s.time_horizon))}</td><td>${esc(words(s.direction_capability))}</td><td>${esc(s.version)}</td><td>${esc(s.updated_at)}</td></tr>`).join("") + `</tbody></table>` +
      (error ? `<div class="pui-bad">${esc(error)}</div>` : "") +
      `<details class="pui-fold" data-pui-lab-tools><summary>Legacy research workspaces (${views.length})</summary><div class="pui-more-group pui-tools">${views.map((v) => `<button type="button" data-pui-more="tab:strategy:${esc(v.view)}">${esc(v.label)}</button>`).join("") || `<span class="pui-sub">Open MORE › Research › Backtests once to load them.</span>`}</div></details></div>`;
  }

  // Stage 6.2: the historical validation of a strategy (GET /api/strategy-registry/{id} carries it). No run -> "Not yet evaluated" and why; a run -> its verdict, the
  // TRAIN / OOS metrics of the RULES arm after friction, the arm comparison on the one candidate set, causality, the mechanical audit. Display only: a verdict never
  // changes the lifecycle, and nothing here starts a run (runs are made with the research CLI).
  const SV_CLS = { PASS: "ok", FAIL: "bad", INVALID: "bad", MIXED: "", INSUFFICIENT_DATA: "dim" };
  function svBadge(s) {
    const st = (s && s.validation_status) || "NOT_RUN";
    return `<span class="pui-badge ${st === "NOT_RUN" ? "dim" : SV_CLS[st] || ""}" data-pui-sv-status="${esc(st)}">${esc(st === "NOT_RUN" ? "Not yet evaluated" : (s.validation_label || words(st)))}</span>` +
      (s && s.evaluation_mode === "CROSS_SECTIONAL_PORTFOLIO" && s.selection_edge_status ? ` ${svEdgeBadge(s.selection_edge_status, s.selection_edge_label)}` : "") +
      (s && s.universe_integrity_status === "UNTRUSTED" ? ` <span class="pui-badge bad" data-pui-sv-universe-badge="UNTRUSTED">Universe untrusted</span>` : "") +
      (s && s.validation_synthetic ? ` <span class="pui-badge dim" data-pui-sv-synthetic>synthetic test data</span>` : "");
  }
  // Stage 6.4.1 (validation_v3): a cross-sectional strategy is judged on its SELECTION EDGE over a declared SELECTION CONTROL, one observation per
  // rebalance period. The page keeps three things apart: the absolute performance (per leg: description, not selection evidence), the control
  // comparison (the strategy vs the control that omits the selection; SPY only as the MARKET BENCHMARK) and the selection-edge status.
  const SV_EDGE_CLS = { ESTABLISHED: "ok", WEAK: "", NOT_ESTABLISHED: "bad", INSUFFICIENT_DATA: "dim", INVALID: "bad", NOT_APPLICABLE: "dim" };
  function svEdgeBadge(st, label) {
    return `<span class="pui-badge ${SV_EDGE_CLS[st] != null ? SV_EDGE_CLS[st] : "dim"}" data-pui-sv-edge="${esc(st)}">Selection edge: ${esc(label || words(st))}</span>`;
  }
  const svPp = (x) => (x == null ? "—" : `${x >= 0 ? "+" : ""}${(x * 100).toFixed(1)} pp`);
  const svPct2 = (x) => (x == null ? "—" : `${x >= 0 ? "+" : ""}${(x * 100).toFixed(2)}%`);
  function svControl(cs) {
    const sg = cs.segments || {}, segs = ["TRAIN", "OOS", "ALL"], ctl = cs.control || {}, mb = cs.market_benchmark || {};
    const row = (label, f, attr) => `<tr data-pui-sv-cs-row="${esc(attr)}"><td>${label}</td>${segs.map((k) => `<td>${esc(f(sg[k] || {}))}</td>`).join("")}</tr>`;
    const par = cs.parity || {}, excl = Object.entries(cs.excluded_periods || {});
    return `<div class="pui-sv-scroll"><table class="pui-sv-table" data-pui-sv-control><thead><tr><th>Per rebalance period</th><th>TRAIN</th><th>OOS</th><th>All</th></tr></thead><tbody>` +
      row("Rebalance periods", (x) => svNum(x.period_count, 0), "periods") +
      row("Strategy", (x) => svPct(x.strategy_total_return), "strategy") +
      row(`<span class="pui-badge" data-pui-sv-role="SELECTION_CONTROL">SELECTION CONTROL</span> ${esc(ctl.label || ctl.control_id || "")}`, (x) => svPct(x.control_total_return), "control") +
      row("Excess over the control", (x) => svPp(x.cumulative_excess_return), "excess") +
      row("Mean excess per period", (x) => svPct2(x.mean_excess_period_return), "mean_excess") +
      row("Excess t-statistic (per period)", (x) => svNum(x.excess_t_stat), "t") +
      row("Excess win rate (periods)", (x) => svPct(x.excess_win_rate), "win") +
      row("Active volatility (annualized)", (x) => svPct(x.active_volatility), "active_vol") +
      row("Worst relative period", (x) => (x.worst_relative_period ? `${x.worst_relative_period.rebalance} ${svPct2(x.worst_relative_period.excess)}` : "—"), "worst") +
      row("Max relative drawdown", (x) => svPct(x.max_relative_drawdown), "rel_dd") +
      row("Turnover (strategy / control)", (x) => (x.strategy_turnover == null ? "—" : `${svPct(x.strategy_turnover)} / ${svPct(x.control_turnover)}`), "turnover") +
      row(`<span class="pui-badge dim" data-pui-sv-role="MARKET_BENCHMARK">MARKET BENCHMARK</span> ${esc(mb.symbol || "")}`, (x) => svPct(x.benchmark_total_return), "benchmark") +
      `</tbody></table></div><div class="pui-sub" data-pui-sv-cs-note>${esc(cs.unit || "")}. The selection control holds the same eligible universe with the same timing, ` +
      `friction and capital basis, without the selection. ${esc(mb.symbol || "The market benchmark")} is a market benchmark only: beating it is not evidence of selection.</div>` +
      `<div class="pui-sub" data-pui-sv-parity="${esc(par.status || "—")}">${esc(par.note || "")}` +
      `${excl.length ? ` · excluded on both sides: ${esc(excl.map(([k, n]) => `${n} ${words(k)}`).join(", "))}` : ""}</div>`;
  }
  // Stage 6.5.1: the universe a cross-sectional strategy ranked, and what its integrity does to the selection edge (UNTRUSTED: cannot establish
  // alpha). The section says plainly that a fair same-universe control does not remove survivorship bias.
  const SV_UI_CLS = { TRUSTED: "ok", LIMITED: "", UNTRUSTED: "bad", NOT_APPLICABLE: "dim" };
  function svUniverse(u) {
    if (!u) return `<div class="pui-sub" data-pui-sv-universe="NOT_ASSESSED">Universe integrity: not assessed (a record from before Stage 6.5.1).</div>`;
    const yn = (x) => (x === true ? "Yes" : x === false ? "No" : "Unknown");
    const bias = { PRESENT: "Present", ABSENT: "Absent", UNKNOWN: "Unknown" }[u.survivorship_bias] || "Unknown";
    const capped = u.raw_edge_status && u.final_edge_status && u.raw_edge_status !== u.final_edge_status;
    return `<div class="pui-kv" data-pui-sv-universe="${esc(u.status || "MISSING")}"><span>Universe method</span><b>${esc(cap(words(u.method || "not declared")))}</b>` +
      `<span>Point-in-time membership</span><b>${esc(u.point_in_time ? "Yes" : "No")}</b><span>Survivorship bias (declared)</span><b data-pui-sv-bias="${esc(u.survivorship_bias || "")}">${esc(bias)}</b>` +
      `<span>Delisted securities included</span><b>${esc(yn(u.includes_delisted))}</b>` +
      `<span>Integrity status</span><b><span class="pui-badge ${SV_UI_CLS[u.status] != null ? SV_UI_CLS[u.status] : "bad"}" data-pui-sv-universe-status="${esc(u.status || "MISSING")}">${esc(u.status || "Not declared")}</span></b>` +
      `<span>Effect on the selection-edge verdict</span><b>${esc(u.consequence || "")}</b>` +
      `<span>Selection edge</span><b data-pui-sv-edge-raw-final>raw ${esc(cap(words(u.raw_edge_status || "—")))} → final ${esc(cap(words(u.final_edge_status || "—")))}${capped ? " (UNIVERSE_INTEGRITY_CAP)" : ""}</b></div>` +
      `<div class="pui-sub">A fair control built from the same universe isolates the ranking within that universe; it does not remove survivorship bias and ` +
      `cannot show that the universe itself was historically unbiased.${u.declaration && u.declaration.universe_source ? ` Source: ${esc(u.declaration.universe_source)}.` : ""}</div>` +
      (u.source === "not_assessed" ? `<div class="pui-sub" data-pui-sv-universe-source="not_assessed">No universe-integrity assessment covers this record yet: ` +
        `its universe is treated as unknown, so the selection edge is capped (python -m strategy_validation assess-universe --run ...).</div>` : "") +
      (u.assessment ? `<div class="pui-sub" data-pui-sv-universe-assessment="${esc(u.assessment.assessment_id)}">${esc(u.assessment.policy_version)} assessment (${esc(u.assessment.created_at)}) of a ` +
        `stored run: the run is unchanged.</div>` : "");
  }
  // Stage 6.6: a cross-sectional strategy's research diagnostics in brief (turnover, friction, concentration, the selected losers' next week, the
  // market's up / down periods) - descriptive, never a gate and never selection-edge evidence; a field the diagnostics lack is not shown
  function svResearch(s) {
    if (!s || !(s.construction || s.friction || s.concentration || s.exposure)) return "";
    const c = s.construction || {}, f = s.friction || {}, cc = s.concentration || {}, ec = cc.excess_contribution || {}, k = s.falling_knife || {};
    const mk = s.market_weeks || s.market_months || {}, up = (mk.ALL || {}).benchmark_up, dn = (mk.ALL || {}).benchmark_down;
    const share = (x) => (!x ? "—" : x.share_of_gross_excess_consumed != null ? svPct(x.share_of_gross_excess_consumed) : "no positive gross excess");
    const grp = ((cc.sic_major_group || {}).most_frequent_top_groups || [])[0];
    // Stage 6.7 (Breakout): exposure, the cash-free selection effect, follow-through, failed breakouts, the cash part, the Momentum overlap
    const ex = (s.exposure || {}).ALL, bk = ex && ex.weeks_by_positions, ic = (s.invested_capital || {}).OOS, ft = s.follow_through || {}, fb = s.failed_breakouts || {};
    const ms = (s.market_sensitivity || {}).ALL, ov = s.momentum_overlap || {};
    const kv0 = [
      ex && ["Invested fraction (mean / median / min / max)", `${svPct(ex.mean_invested_fraction)} / ${svPct(ex.median_invested_fraction)} / ${svPct(ex.min_invested_fraction)} / ${svPct(ex.max_invested_fraction)} · ${svNum(ex.mean_positions, 1)} positions on average`],
      bk && ["Weeks by number of positions", ["0", "1-5", "6-10", "11-19", "20"].filter((k) => k in bk).map((k) => `${k}: ${bk[k]}`).join(" · ")],   // declared order (JS sorts integer keys first)
      ms && ms.strategy_beta_to_spy != null && ["Beta to SPY (strategy / control)", `${svNum(ms.strategy_beta_to_spy)} / ${svNum(ms.control_beta_to_spy)}`],
      ic && ic.selection_part_mean != null && ["Weekly excess split (OOS): selection part / cash part", `${svPct2(ic.selection_part_mean)} (t ${svNum(ic.selection_part_t)}) / ${svPct2(ic.cash_part_mean)}`],
      ic && ic.weeks_with_a_position != null && ["Excess on invested capital (OOS)", ic.weeks_with_a_position ? `${svPct2(ic.mean_excess_on_invested_capital)} a week, t ${svNum(ic.t_stat)} over ${ic.weeks_with_a_position} weeks with a position (unweighted)` : "no week with a position"],
      ft.legs && ["Follow-through (next week)", `${svPct(ft.continued_higher)} continued higher · ${svPct(ft.flat)} flat · ${svPct(ft.failed)} failed`],
      fb.legs && ["Failed breakouts", `${svPct(fb.share_ending_below_entry_price)} ended below the entry price · ${svPct(fb.share_ending_below_breakout_reference)} below the breakout reference`],
      ec.cash != null && ["Cash part of the summed excess", `${svPct2(ec.cash)} (names ${svPct2(ec.names)})`],
      ov.weeks && ["Overlap with the Momentum portfolio", `${svPct(ov.share_of_breakout_holdings_in_momentum_portfolio)} of holdings${ov.share_expected_by_chance != null ? ` (${svPct(ov.share_expected_by_chance)} by chance)` : ""} · weekly excess correlation ${svNum(ov.weekly_excess_correlation)}`],
    ];
    const kv = [...kv0,
      c.average_one_way_turnover != null && ["One-way turnover", `${svPct(c.average_one_way_turnover)} per period · ${svNum(c.annualized_one_way_turnover, 1)}× a year`],
      f.ALL && ["Gross excess consumed by friction", `TRAIN ${share(f.TRAIN)} · OOS ${share(f.OOS)} · All ${share(f.ALL)}`],
      f.ALL && f.ALL.strategy_friction_per_year != null && ["Strategy friction", `${svPct(f.ALL.strategy_friction_per_year)} a year`],
      ec.top_five_share_of_summed_excess != null && ["Top five names' share of the summed excess", svPct(ec.top_five_share_of_summed_excess)],
      (ec.top || []).length && ["Largest contributors", ec.top.map((x) => `${x[0]} ${svPct2(x[1])}`).join(" · ")],
      (cc.most_held_names || []).length && ["Most held", cc.most_held_names.slice(0, 5).map((x) => `${x[0]} ${svPct(x[1])}`).join(" · ")],
      grp && ["Most frequent top sector", `${grp[0]} (${grp[1]} rebalances)`],
      k.legs && ["Selected losers, next week", `${svPct(k.share_rebounding)} rebounded · ${svPct(k.share_falling_further)} fell further · ${svPct(k.share_beating_control)} beat the control`],
      up && dn && ["Mean excess when SPY rose / fell", `${svPct2(up.mean_excess)} (${svNum(up.periods, 0)}) / ${svPct2(dn.mean_excess)} (${svNum(dn.periods, 0)})`],
    ].filter(Boolean);
    if (!kv.length) return "";
    return `<h4 data-pui-sv-section="research">${ex ? "Exposure, follow-through, turnover and concentration" : "Turnover, friction and concentration"}</h4><div class="pui-kv" data-pui-sv-research>` +
      kv.map(([a, b]) => `<span>${esc(a)}</span><b>${esc(b)}</b>`).join("") + `</div>` +
      `<div class="pui-sub">Research diagnostics: descriptive, never a gate and not selection-edge evidence (the selection edge above is).</div>`;
  }
  function svEdge(edge, cs, ev) {
    const oo = ((cs || {}).segments || {}).OOS || {}, conc = oo.concentration || {}, pol = edge.policy || {};
    return `<div class="pui-sv-edge" data-pui-sv-edge-block="${esc(edge.status)}">${svEdgeBadge(edge.status, edge.label)}</div>` +
      (edge.reasons || []).map((x) => `<div data-pui-sv-edge-reason="${esc(x.code)}">${esc(x.text)}</div>`).join("") +
      `<div class="pui-sub">Primary statistic: OOS mean excess per period ${esc(svPct2(oo.mean_excess_period_return))}, t = ${esc(svNum(oo.excess_t_stat))} over ` +
      `${esc(svNum(oo.period_count, 0))} periods${conc.applicable ? ` · ${esc(conc.text)}` : ""}. Established needs at least ${esc(pol.min_oos_periods)} OOS periods, ` +
      `t >= ${esc(pol.t_established)}, no concentration and no strong TRAIN contradiction - never t alone.</div>` +
      (ev ? `<div class="pui-sub" data-pui-sv-evaluation="${esc(ev.evaluation_id)}">Methodology ${esc(ev.methodology_version)} evaluation of run ${esc(ev.run_id)} ` +
        `(${esc(ev.created_at)}), recorded under ${esc(ev.evaluated_run_validation_version)}: that record is unchanged; its own verdict is the absolute performance verdict.</div>` : "");
  }
  const svNum = (x, d) => (x == null || x === "" ? "—" : typeof x === "number" ? x.toFixed(d == null ? 2 : d) : String(x));
  const svPct = (x) => (x == null ? "—" : `${(x * 100).toFixed(1)}%`);
  const SV_ROWS = [["Trades", "trade_count", 0], ["Win rate", "win_rate", "pct"], ["Gross P&L", "gross_pnl"], ["Slippage", "slippage_cost"], ["Fees", "fees"], ["Net P&L", "net_pnl"],
                   ["Mean R (net)", "mean_R", 3], ["Mean R (gross)", "average_R_gross", 3], ["Mean R t-stat", "mean_R_t_stat"], ["Expectancy ($ / trade)", "expectancy_usd"],
                   ["Profit factor", "profit_factor"], ["Max drawdown", "max_drawdown"], ["Max drawdown %", "max_drawdown_pct"], ["Sharpe (per trade)", "sharpe_per_trade"],
                   ["Average holding (bars)", "average_holding_bars", 1], ["Ambiguous bars (stop first)", "ambiguous_bars_count", 0], ["Configured risk", "configured_risk_total"],
                   ["Achieved risk", "achieved_risk_total"], ["Skipped in simulation", "simulation_skipped_count", 0],
                   ["Purged at the TRAIN / OOS boundary", "boundary_purged_count", 0]];
  // Stage 6.4: the portfolio research view of a cross-sectional strategy (never a gate): strategy vs SPY vs the equal-weight universe control, and
  // the excess over the control tested per rebalance period (the independent unit); absent for strategies without it - nothing is invented
  function svPortfolio(s) {
    const p = s && s.portfolio;
    if (!p) return "";
    const segs = ["TRAIN", "OOS", "ALL"], pct = (x) => (x == null ? "—" : `${(x * 100).toFixed(1)}%`);
    const row = (label, f) => `<tr><td>${esc(label)}</td>${segs.map((k) => `<td>${esc(f(p[k] || {}))}</td>`).join("")}</tr>`;
    return `<h4>Portfolio (research diagnostics)</h4><div class="pui-sv-scroll"><table class="pui-sv-table" data-pui-sv-portfolio><thead><tr><th>Equal-weight portfolio</th><th>TRAIN</th><th>OOS</th><th>All</th></tr></thead><tbody>` +
      row("Strategy total return", (x) => pct((x.strategy || {}).total_return)) + row("Market benchmark (SPY) total return", (x) => pct((x.benchmark || {}).total_return)) +
      row("Selection control (equal-weight universe) total return", (x) => pct((x.universe_equal_weight || {}).total_return)) +
      row("Excess vs the market benchmark (SPY)", (x) => pct(x.excess_total_return)) +
      row("Excess vs the selection control", (x) => pct(x.excess_vs_universe)) +
      row("Excess vs universe: t per rebalance period", (x) => svNum((x.excess_vs_universe_per_period || {}).t_stat)) +
      row("Sharpe (strategy / SPY)", (x) => `${svNum((x.strategy || {}).sharpe)} / ${svNum((x.benchmark || {}).sharpe)}`) +
      row("Max drawdown (strategy / SPY)", (x) => `${pct((x.strategy || {}).max_drawdown)} / ${pct((x.benchmark || {}).max_drawdown)}`) +
      `</tbody></table></div><div class="pui-sub">${esc(s.note || "")}. The universe control shares the universe's survivorship bias; the excess over it is what the selection added.</div>`;
  }
  function validationHtml(v) {
    v = v || {};
    const st = v.validation_status || "NOT_RUN", r = v.run;
    const head = `<h4>Validation ${svBadge(v)}</h4>`;
    if (!r) {
      const pol = v.policy || {};
      return `<div class="pui-sv" data-pui-sv data-pui-sv-state="${esc(st)}">${head}<div>Not yet evaluated.</div>` + (v.not_run_reason ? `<div class="pui-sub" data-pui-sv-reason>${esc(v.not_run_reason)}</div>` : "") +
        (pol.min_trades ? `<div class="pui-sub">A verdict needs at least ${esc(pol.min_trades)} trades, ${esc(pol.min_oos_trades)} out-of-sample trades and ${esc(pol.min_oos_sessions)} out-of-sample sessions; below that it reads INSUFFICIENT DATA.</div>` : "") +
        `<div class="pui-sub">${esc(v.disclaimer || "")}</div></div>`;
    }
    const vd = v.overall_verdict || r.verdict || {}, arms = r.arms || {}, rules = arms.RULES || {}, au = r.audit || {}, ca = r.causality || {}, ig = r.integrity || {}, fr = r.friction_model || {}, dg = r.diagnostics || {};
    const cs = v.evaluation_mode === "CROSS_SECTIONAL_PORTFOLIO" && v.cross_sectional ? v.cross_sectional : null, absV = v.absolute_verdict || r.verdict || {};
    const cell = (m, row) => { const x = m ? m[row[1]] : null; return row[2] === "pct" ? svPct(x) : svNum(x, row[2]); };
    const rowLabel = (row) => (cs && row[1] === "mean_R_t_stat" ? "Mean R t-stat (per leg · NOT SELECTION-EDGE EVIDENCE)" : row[0]);
    const metrics = `<div class="pui-sv-scroll"><table class="pui-sv-table" data-pui-sv-metrics><thead><tr><th>RULES arm</th><th>TRAIN</th><th>OOS</th><th>All</th></tr></thead><tbody>` +
      SV_ROWS.map((row) => `<tr><td>${esc(rowLabel(row))}</td><td>${cell(rules.TRAIN, row)}</td><td>${cell(rules.OOS, row)}</td><td>${cell(rules.ALL, row)}</td></tr>`).join("") + `</tbody></table></div>`;
    const armRow = (name) => {
      const a = arms[name] || { status: "NOT_RUN", label: "Not run" }, o = a.OOS || {}, all = a.ALL || {}, evald = a.status === "EVALUATED";
      return `<tr data-pui-sv-arm="${esc(name)}" data-pui-sv-arm-status="${esc(a.status)}"><td>${esc(name)}</td><td>${esc(a.candidate_count != null ? a.candidate_count : "—")}</td>` +
        `<td>${evald ? esc(svNum(all.accepted_count, 0)) : "—"}</td><td>${evald ? esc(svNum(all.stand_aside_count, 0)) : "—"}</td><td>${evald ? esc(svNum(o.trade_count, 0)) : "—"}</td>` +
        `<td>${evald ? esc(svNum(o.net_pnl)) : "—"}</td><td>${evald ? esc(svNum(o.mean_R, 3)) : "—"}</td><td>${esc(a.status === "NOT_EVALUATED" ? "Not evaluated" : a.label || words(a.status))}</td></tr>` +
        (a.note ? `<tr class="pui-sv-note"><td></td><td colspan="7" class="pui-sub">${esc(a.note)}</td></tr>` : "");
    };
    const armTable = `<div class="pui-sv-scroll"><table class="pui-sv-table" data-pui-sv-arms><thead><tr><th>Arm</th><th>Candidates</th><th>Accepted</th><th>Stand aside</th><th>OOS trades</th><th>OOS net P&L</th><th>OOS mean R</th><th>Verdict</th></tr></thead><tbody>` +
      ["RULES", "GATED", "MODEL"].map(armRow).join("") + `</tbody></table></div>` +
      `<div class="pui-sub" data-pui-sv-same="${ig.same_candidate_set ? "1" : "0"}">${ig.same_candidate_set ? `One candidate set for every arm (${esc(r.candidate_count)} candidates, set ${esc(String(ig.candidate_set_hash || r.candidate_set_hash || "").slice(0, 12))}).`
        : `VALIDATION INVALID: the arms did not receive the same candidate set. ${esc((ig.problems || []).join(" · "))}`}</div>`;
    const crit = (ca.automated_checks || []).filter((c) => c.result === "CRITICAL"), warn = (ca.automated_checks || []).filter((c) => c.result === "WARN");
    const ttl = dg.train_vs_oos || {}, sens = dg.sensitivity || {};
    // Stage 6.3.1: validation integrity is a separate question from the performance verdict; a Stage 6.2 run never recorded it (shown as such)
    const ig2 = r.integrity_gate || {}, acc = r.accounting || {}, bnd = r.boundary || {};   // r.integrity stays the candidate-set integrity
    const integrityText = ig2.recorded ? `${ig2.status || "—"} · persistence ${ig2.eligibility || "—"} · accounting ${acc.status || "—"} · ${bnd.train_boundary_purged_count != null ? bnd.train_boundary_purged_count : "—"} purged at the TRAIN / OOS boundary`
      : "not recorded (a Stage 6.2 run, before the integrity gate)";
    return `<div class="pui-sv" data-pui-sv data-pui-sv-state="${esc(st)}" data-pui-sv-run="${esc(r.run_id)}">${head}` +
      `<div class="pui-sv-verdict" data-pui-sv-verdict="${esc(vd.verdict || st)}"><b>${esc(vd.label || st)}</b> · ${esc(vd.decision || "")}</div>` +
      (vd.reasons || []).map((x) => `<div data-pui-sv-reason="${esc(x.code)}">${esc(x.text)}</div>`).join("") +
      (cs ? `<div class="pui-row" data-pui-sv-split><span>Absolute performance: <b data-pui-sv-absolute="${esc(absV.verdict || "")}">${esc(absV.label || absV.verdict || "—")}</b></span>` +
        `${svEdgeBadge((v.selection_edge || {}).status, (v.selection_edge || {}).label)}</div>` : "") +
      (vd.verdict === "FAIL" || vd.verdict === "INVALID" ? `<div class="pui-sv-fail">This strategy should not progress to paper trading.</div>` : "") +
      (vd.note && !/should not progress/.test(vd.note) ? `<div class="pui-sub">${esc(vd.note)}</div>` : "") +
      ((vd.warnings || []).length ? `<div class="pui-sub" data-pui-sv-warnings>Warnings: ${esc(vd.warnings.map((w) => w.text || w.code || w).join(" · "))}</div>` : "") +
      `<div class="pui-sub">Lifecycle: unchanged by validation. A lifecycle change is an explicit human decision.</div>` +
      ((v.research_flags || []).length ? `<div class="pui-row" data-pui-sv-flags>${v.research_flags.map((f) => `<span class="pui-badge bad" data-pui-sv-flag="${esc(f)}">${esc(f)}</span>`).join("")}</div>` : "") +
      `<div class="pui-kv"><span>Dataset</span><b>${esc(r.dataset_kind === "SYNTHETIC" ? "Synthetic test data" : "Historical")} · ${esc(r.dataset_start)} – ${esc(r.dataset_end)}</b>` +
      `<span>TRAIN</span><b>${esc(r.train_start)} – ${esc(r.train_end)}</b><span>Out of sample</span><b>${r.oos_start ? `${esc(r.oos_start)} – ${esc(r.oos_end)} (${esc(r.oos_sessions)} sessions)` : "none"}</b>` +
      `<span>Strategy version</span><b>${esc(r.strategy_version)}</b><span>Candidates</span><b>${esc(r.candidate_count)}${r.candidates_skipped ? ` (${esc(r.candidates_skipped)} skipped: missing data)` : ""}</b>` +
      `<span>Friction</span><b>${esc(fr.slippage_bps_per_side)} bps slippage per side · ${esc(fr.commission_per_order)} per order · ${esc(fr.fee_per_share)} per share</b>` +
      `<span>Mechanical audit</span><b data-pui-sv-audit="${esc(au.status)}">${esc(au.note || au.status || "—")}</b>` +
      `<span>Integrity</span><b data-pui-sv-integrity="${esc(ig2.recorded ? ig2.status : "NOT_RECORDED")}">${esc(integrityText)}</b>` +
      `<span>Train vs OOS</span><b>${esc(ttl.text || "—")}</b><span>Parameter sensitivity</span><b>${esc(sens.label || "—")}${sens.note ? ` · ${esc(sens.note)}` : ""}</b>` +
      `<span>Run</span><b>${esc(r.run_id)} · ${esc(r.created_at)}</b></div>` +
      (cs ? `<h4 data-pui-sv-section="absolute">Absolute performance</h4><div class="pui-sub">${esc(absV.label || "—")} on the legs (the validation_v2 policy). A trade-level ` +
        `description: the legs of one rebalance are correlated, so neither these figures nor beating the market benchmark is evidence of selection.</div>` + metrics +
        `<h4 data-pui-sv-section="control">Control comparison</h4>` + svControl(cs) + `<h4 data-pui-sv-section="edge">Selection edge</h4>` +
        svEdge(v.selection_edge || {}, cs, v.methodology_evaluation) + `<h4 data-pui-sv-section="universe">Universe integrity</h4>` + svUniverse(v.universe_integrity) + svResearch(dg.strategy)
        : metrics + svPortfolio(dg.strategy)) + `<h4>Arm comparison</h4>` + armTable +
      `<div class="pui-sub" data-pui-sv-causality>Causality: ${esc((ca.automated_checks || []).length)} automated checks, ${esc(crit.length)} critical, ${esc(warn.length)} warnings. ${esc(ca.manual_review_note || "MANUAL_CAUSALITY_REVIEW_REQUIRED")}${ca.manual_review_status ? ` Manual review: ${esc(ca.manual_review_status)}${ca.manual_review_reference ? ` (${esc(ca.manual_review_reference)})` : ""}.` : ""}</div>` +
      `<details class="pui-fold pui-tech"><summary>Technical details</summary><pre class="pui-sub">${esc(JSON.stringify({ execution_assumptions: r.execution_assumptions, causality: ca.automated_checks, diagnostics: dg, skips: r.skips, first_audit_violations: au.first_violations, dataset_id: r.dataset_id, validation_version: r.validation_version, git_commit_sha: r.git_commit_sha }, null, 1))}</pre></details>` +
      `<div class="pui-sub">${esc(v.disclaimer || "")}</div></div>`;
  }

  // one strategy's detail: the thirteen sections as documented / live / "Not yet evaluated" / unavailable; raw facts and sources behind Technical details
  function strategyDetailHtml(det, views) {
    void views;
    const e = det.entry || {}, lc = det.lifecycle || {};
    const label = (st) => (st === "NOT_EVALUATED" ? "Not yet evaluated" : st === "UNAVAILABLE" ? "Unavailable" : st === "LIVE" ? "Live" : "Documented");
    const sec = (s, open) => `<details class="pui-fold pui-sec" data-pui-section="${esc(s.key)}" data-pui-section-state="${esc(s.state)}"${open ? " open" : ""}><summary>${esc(s.title)} <span class="pui-badge ${s.state === "LIVE" ? "ok" : s.state === "DOCUMENTED" ? "" : "dim"}">${esc(label(s.state))}</span></summary><div class="pui-why-body">` +
      (s.items || []).map((i) => `<div>${esc(i)}</div>`).join("") + (s.note ? `<div class="pui-sub">${esc(s.note)}</div>` : "") +
      (Object.keys(s.facts || {}).length ? `<details class="pui-fold pui-tech"><summary>Technical details</summary><pre class="pui-sub">${esc(JSON.stringify(s.facts, null, 1))}</pre></details>` : "") +
      ((s.sources || []).length ? `<div class="pui-sub">Sources: ${esc(s.sources.join(" · "))}</div>` : "") + `</div></details>`;
    return `<div class="pui-lab" data-pui-lab-panel data-pui-lab-detail="${esc(e.strategy_id)}"><button type="button" class="pui-link" data-pui-lab="back">◂ Strategy registry</button>` +
      `<h3>${esc(e.display_name)} <span class="pui-badge ${e.active ? "ok" : "dim"}">${esc(e.status_label || e.status)}</span>${e.implemented ? "" : ` <span class="pui-badge dim" data-pui-placeholder>placeholder · not active</span>`}</h3>` +
      `<div class="pui-kv"><span>Strategy id</span><b>${esc(e.strategy_id)}</b><span>Source</span><b>${esc(e.source_label || e.source)}</b><span>Asset class</span><b>${esc(words(e.asset_class))}</b><span>Direction</span><b>${esc(words(e.direction_capability))}</b>` +
      `<span>Horizon</span><b>${esc(words(e.time_horizon))}</b><span>Version</span><b>${esc(e.version)}</b><span>Created</span><b>${esc(e.created_at)}</b><span>Updated</span><b>${esc(e.updated_at)}</b>` +
      `<span>Lifecycle</span><b>${esc(lc.label || e.status)}${lc.declared && lc.declared !== lc.status ? ` (declared ${esc(words(lc.declared))})` : ""}</b></div>` +
      ((lc.basis || []).length ? `<div class="pui-sub">${esc(lc.basis.join(" · "))}</div>` : "") + (lc.decision ? `<div class="pui-sub">${esc(lc.decision)}</div>` : "") +
      validationHtml(det.validation) + (det.sections || []).map((s, i) => sec(s, i === 0)).join("") +
      `<div class="pui-row">${det.links && det.links.validation ? `<a class="pui-btn" href="${esc(det.links.validation)}" target="_blank" rel="noopener">Paper validation</a>` : ""}<button type="button" class="pui-btn" data-pui-go="trade">Open TRADE</button></div>` +
      `<div class="pui-sub">${esc(det.disclaimer || "")}</div></div>`;
  }

  // ---------------------------------------------------------------- Stage 6.8: account positions + Bot Activity (pure; real backend records only) -------
  const hms = (iso) => (iso ? String(iso).slice(11, 19) : "—");
  const MGMT_CLS = { BOT: "ok", BOT_ENTRY: "info", NEEDS_REVIEW: "bad", EXTERNAL: "warn" };
  // POSITIONS: the Alpaca PAPER account's positions as the read-only account refresh fetched them (GET /api/account-refresh/positions), each marked
  // bot-managed or external; "Not loaded" (no snapshot yet) is never shown as "no position"
  function accountPositionsHtml(v, error) {
    const head = `<h3>${esc((v && v.account_label) || "Alpaca PAPER account")} <span class="pui-sub">all positions · read-only account refresh</span></h3>`;
    if (!v) return `<section class="pui-acct" data-pui-acct="UNAVAILABLE">${head}<div class="pui-bad">Account positions unavailable${error ? ` (${esc(error)})` : ""}.</div></section>`;
    const fr = v.freshness || {};
    const fresh = `<div class="pui-sub" data-pui-acct-fresh="${esc(fr.status || v.state)}">Source: ${esc(v.source_label || "account refresh")}${v.host ? ` (${esc(v.host)})` : ""}` +
      `${fr.label ? ` · ${esc(fr.label)}` : ""}${v.refreshed_at ? ` · read at ${esc(day(v.refreshed_at))} ${esc(hms(v.refreshed_at))} UTC` : ""}</div>`;
    if (v.state !== "LOADED") return `<section class="pui-acct" data-pui-acct="${esc(v.state)}">${head}${fresh}<div class="pui-empty" data-pui-acct-empty="${esc(v.state)}">` +
      `<b>${v.state === "NOT_LOADED" ? "Not loaded yet" : "Not available"}.</b> ${esc(v.message || "")}</div></section>`;
    const stale = fr.status && fr.status !== "FRESH" ? `<div class="pui-line pui-warn" data-pui-acct-stale>${esc(v.message)}</div>` : "";
    if (!(v.positions || []).length) return `<section class="pui-acct" data-pui-acct="LOADED" data-pui-acct-count="0">${head}${fresh}${stale}<div class="pui-empty">No positions in the ${esc(v.account_label || "Alpaca PAPER account")}.</div></section>`;
    const rows = v.positions.map((p) => `<tr data-pui-acct-row="${esc(p.symbol)}" data-management="${esc(p.management)}"><td><b>${esc(p.symbol)}</b></td><td>${esc(p.qty)}</td>` +
      `<td>${esc(p.avg_entry_price || "—")}</td><td>${esc(p.current_price || "—")}</td><td>${esc(p.market_value || "—")}</td><td>${esc(money(p.unrealized_pl))}</td>` +
      `<td><span class="pui-badge ${MGMT_CLS[p.management] || "dim"}" title="${esc(p.management_text)}">${esc(p.management_label)}</span></td></tr>`).join("");
    const c = v.counts || {};
    return `<section class="pui-acct" data-pui-acct="LOADED" data-pui-acct-count="${esc(v.positions.length)}">${head}${fresh}${stale}` +
      `<table class="pui-table pui-acct-table"><thead><tr><th>Symbol</th><th>Qty</th><th>Avg entry</th><th>Current</th><th>Market value</th><th>Unrealized P/L</th><th>Managed by</th></tr></thead><tbody>${rows}</tbody></table>` +
      `<div class="pui-sub">${esc(c.bot || 0)} bot-managed${c.bot_entry ? ` · ${esc(c.bot_entry)} bot entry in progress` : ""} · ${esc(c.external || 0)} external (the bot never trades or exits these; they count toward the open-positions limit and block a bot entry in the same symbol)` +
      `${c.needs_review ? ` · ${esc(c.needs_review)} need a look` : ""}.</div></section>`;
  }


  // ---------------------------------------------------------------- Stage 6.9: Robinhood READ ONLY + unified exposure (pure; GET /api/unified-portfolio) ----------
  // PAPER (Alpaca) and REAL (Robinhood) are never mixed up: every block names its account type, Robinhood rows are USER MANAGED (the bot never
  // trades, exits or resizes them), and a source without data is "unknown", never zero holdings.
  const RH_STATE = { NOT_CONFIGURED: "Not configured", AUTH_REQUIRED: "Login required", NOT_LOADED: "Not loaded yet", LOADED: "Loaded", STALE: "Stale", ERROR: "Read failed" };
  const UNI_STATE = { COMPLETE: ["Complete", "ok"], STALE_SOURCE: ["A source is stale", "warn"], PARTIAL: ["Partial", "warn"], UNAVAILABLE: ["Unavailable", "bad"] };
  const OWN_CLS = { BOT_MANAGED: "ok", EXTERNAL: "warn", USER_MANAGED: "info", NEEDS_REVIEW: "bad" };
  const OWN_TXT = { BOT_MANAGED: "bot", EXTERNAL: "external", USER_MANAGED: "user managed", NEEDS_REVIEW: "needs review" };
  const usd = (x) => { const n = num(x); return n == null ? "—" : `$${n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`; };
  // a per-share price for display: 2 to 4 decimals (the gateway's 6-decimal average cost, 1700.410000, reads 1700.41); quantities are never reformatted
  const px = (x) => { const n = num(x); return n == null ? "—" : n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 4, useGrouping: false }); };
  function realSource(u) { return u ? (u.sources || []).find((s) => s.account_type !== "PAPER") || null : null; }
  // Stage 6.9.1: the UNIFIED_EXTERNAL_EXPOSURE pre-check of one READY ticker (what the gate decides now; null when the payload has none)
  function gateFor(u, sym) { const g = u && u.entry_gate; return g && sym && g.symbols ? g.symbols[sym] || null : null; }
  function gateLine(g) {
    const cls = g.result === "BLOCK" ? (g.enforced ? "pui-bad" : "pui-warn") : g.result === "WARN" ? "pui-warn" : "";
    return `<div class="pui-line ${cls}" data-pui-x="gate" data-pui-gate-result="${esc(g.result)}" data-pui-gate-code="${esc(g.reason_code || "")}" data-enforced="${g.enforced ? "1" : "0"}">` +
      `Entry gate · Unified exposure: <b>${esc(g.label || g.result)}</b>${g.reason_code ? ` · ${esc(g.reason_code)}` : ""} · ${esc(g.text)}</div>`;
  }
  const isReal = (s) => !!s && s.account_type === "REAL";
  function robinhoodHtml(u, error) {
    const s = realSource(u);
    const head = s && s.account_type === "SYNTHETIC" ? `<div class="pui-group-label" data-pui-group="REAL">SYNTHETIC — ROBINHOOD FIXTURE · not a real account · read only</div>`
      : `<div class="pui-group-label" data-pui-group="REAL">REAL — ROBINHOOD · user managed · read only</div>`;
    if (!s) return head + `<section class="pui-acct pui-real" data-pui-rh="UNAVAILABLE"><div class="pui-bad">Robinhood holdings unavailable${error ? ` (${esc(error)})` : ""}: unknown, not zero.</div></section>`;
    const rows = (u.rows || []).filter((r) => r.account_type !== "PAPER");
    const meta = `<div class="pui-sub" data-pui-rh-state="${esc(s.state)}">${esc(s.label)} · ${esc(RH_STATE[s.state] || s.state)}${s.refreshed_at ? ` · read at ${esc(day(s.refreshed_at))} ${esc(hms(s.refreshed_at))} UTC` : ""}</div>`;
    const body = s.state !== "LOADED" && s.state !== "STALE"
      ? `<div class="pui-empty" data-pui-rh-empty="${esc(s.state)}"><b>${esc(RH_STATE[s.state] || s.state)}.</b> ${esc(s.message || "")}</div>`
      : (s.state === "STALE" ? `<div class="pui-line pui-warn" data-pui-rh-stale>${esc(s.message || "Stale")}</div>` : "") +
        (rows.length ? `<table class="pui-table pui-acct-table"><thead><tr><th>Symbol</th><th>Qty</th><th>Avg cost</th><th>Current</th><th>Market value</th><th>Unrealized P/L</th><th>Ownership</th></tr></thead><tbody>` +
          rows.map((r) => `<tr data-pui-rh-row="${esc(r.symbol)}"><td><b>${esc(r.symbol)}</b></td><td>${esc(r.quantity)}</td><td>${esc(px(r.average_entry_price))}</td><td>${esc(px(r.current_price))}</td>` +
            `<td>${esc(r.market_value || "—")}</td><td>${esc(money(r.unrealized_pl))}</td><td><span class="pui-badge info" title="${esc(r.notes || "")}">${esc(r.ownership_label)}</span></td></tr>`).join("") + `</tbody></table>`
          : `<div class="pui-empty">No holdings in the Robinhood account.</div>`);
    return head + `<section class="pui-acct pui-real" data-pui-rh="${esc(s.state)}"><h3>${esc(s.label)}</h3>${meta}${body}` +
      `<div class="pui-sub">${isReal(s) ? "Real money, read only" : "Synthetic data, not a real account"}: the bot never trades, exits or resizes these holdings. Robinhood is not an execution broker.</div></section>`;
  }
  function unifiedHtml(u, error) {
    if (!u) return `<section class="pui-acct pui-unified" data-pui-unified="UNAVAILABLE"><h3>Unified exposure</h3><div class="pui-bad">Unavailable${error ? ` (${esc(error)})` : ""}.</div></section>`;
    const st = UNI_STATE[u.state] || [u.state, "dim"], ex = u.exposure || {}, eq = u.equity || {};
    const disc = (u.disclosure || []).length ? `<ul class="pui-sub" data-pui-unified-disclosure>${u.disclosure.map((d) => `<li>${esc(d)}</li>`).join("")}</ul>` : "";
    const by = (o) => Object.entries(o || {}).map(([k, v]) => `${esc(OWN_TXT[k] || k)} ${esc(usd(v))}`).join(" · ") || "—";
    const sym = (ex.by_symbol || []).map((s) => `<tr data-pui-uni-row="${esc(s.symbol)}"${s.duplicate ? ' data-duplicate="1"' : ""}><td><b>${esc(s.symbol)}</b></td><td>${esc(s.gross_quantity || s.quantity)}</td><td>${esc(usd(s.gross_market_value || s.market_value))}${s.fully_valued ? "" : " (part unvalued)"}</td>` +
      `<td>${s.weight_pct == null ? "—" : `${esc(s.weight_pct)}%`}</td><td>${s.accounts.map((a) => `${esc(a.account_type)} ${esc(a.quantity)} (${esc(OWN_TXT[a.ownership] || a.ownership)})`).join(" + ")}</td></tr>`).join("");
    const warn = (u.warnings || []).length ? `<ul class="pui-bot-list" data-pui-unified-warnings>${u.warnings.map((w) => `<li class="${esc(w.level)}" data-code="${esc(w.code)}">${esc(w.text)}</li>`).join("")}</ul>` : `<div class="pui-sub">No exposure warning.</div>`;
    const real = eq.real_external, rs = realSource(u);
    const gate = u.entry_gate || null, gs = (gate && gate.settings) || {}, gsym = gate ? Object.values(gate.symbols || {}) : [];   // Stage 6.9.1: the entry gate and its READY pre-checks
    const gateHtml = !gate ? "" : `<div class="pui-line ${gate.enabled ? "" : "pui-dim"}" data-pui-gate="${gate.enabled ? "ON" : "OFF"}"><b>Entry gate · ${esc(gate.control_id)}</b> · ` +
      `${gate.enabled ? "ON · enforced: a new Alpaca PAPER entry is blocked when it says BLOCK" : "OFF · advisory only, nothing is blocked"} · symbol limit ${esc(gs.max_symbol_exposure_pct)}% (blocks above) · ` +
      `duplicate rule ${gs.block_duplicate_symbol ? "on" : "off"} · unknown data: ${esc(words(gs.stale_source_policy || ""))} · ${esc(gate.version)}</div>` +
      (gsym.length ? `<ul class="pui-bot-list" data-pui-gate-list>${gsym.map((x) => `<li class="${x.result === "BLOCK" ? "warn" : "info"}" data-pui-gate-sym="${esc(x.symbol)}" data-result="${esc(x.result)}">` +
        `<b>${esc(x.symbol)}</b> · ${esc(x.label || x.result)}${x.reason_code ? ` · ${esc(x.reason_code)}` : ""} · ${esc(x.text)}</li>`).join("")}</ul>` : `<div class="pui-sub">No READY ticker to pre-check.</div>`);
    return `<section class="pui-acct pui-unified" data-pui-unified="${esc(u.state)}"><h3>Unified exposure <span class="pui-badge ${st[1]}">${esc(st[0])}</span></h3>${disc}` +
      `<div class="pui-kv pui-bot-kv"><span>Known invested value (PAPER + ${isReal(rs) || !rs ? "REAL" : "SYNTHETIC"}, gross)</span><b data-pui-uni-total>${esc(usd(ex.total_market_value))}${ex.basis === "KNOWN_SOURCES_ONLY" ? " (known sources only)" : ""}</b>` +
      `<span>By account type</span><b data-pui-uni-types>${by(ex.by_account_type)}</b><span>By ownership</span><b>${by(ex.by_ownership)}</b>` +
      `<span>Largest</span><b>${ex.largest ? `${esc(ex.largest.symbol)} ${esc(ex.largest.weight_pct)}%` : "—"}</b><span>Top 5</span><b>${ex.top5_pct == null ? "—" : `${esc(ex.top5_pct)}%`}</b>` +
      `<span>Equity · PAPER</span><b>${esc(usd(eq.paper && eq.paper.equity))}</b><span>Equity · ${isReal(rs) || !rs ? "REAL" : "SYNTHETIC"}</span><b>${real ? esc(usd(real.equity)) : "unknown (Robinhood not loaded)"}</b></div>` +
      `<div class="pui-sub">${esc(eq.note || "")}</div>` +
      (sym ? `<table class="pui-table pui-acct-table"><thead><tr><th>Symbol</th><th>Shares (all accounts, gross)</th><th>Value (gross)</th><th>Weight</th><th>Per account</th></tr></thead><tbody>${sym}</tbody></table>` : `<div class="pui-empty">No known position in any account.</div>`) +
      `<div class="pui-sub">Warnings (informational):</div>${warn}${gateHtml}<div class="pui-sub">${esc(u.current_entry_policy || "")}</div></section>`;
  }
  // TRADE › Position card: the bot's position, the Alpaca account and Robinhood stay three different things; unified exposure adds them up
  function exposureLines(u, sym) {
    if (!u || !sym) return null;
    const rows = (u.rows || []).filter((r) => r.symbol === sym);
    const rh = realSource(u), ps = (u.sources || []).find((s) => s.account_type === "PAPER") || null;
    const rhRows = rows.filter((r) => r.account_type !== "PAPER"), paper = rows.filter((r) => r.account_type === "PAPER" && r.ownership !== "BOT_MANAGED");
    const g = gateFor(u, sym);                                                                       // Stage 6.9.1
    if (!rhRows.length && !paper.length && !g) return null;
    const known = (s) => !!s && (s.state === "LOADED" || s.state === "STALE");
    const line = (t, cls, attr) => `<div class="pui-line ${cls || ""}" ${attr || ""}>${t}</div>`;
    const tot = (u.exposure && (u.exposure.by_symbol || []).find((s) => s.symbol === sym)) || null;
    const partial = u.exposure && (u.exposure.missing_sources || []).length ? " (known sources only)" : "";
    const rhName = rh && rh.account_type === "SYNTHETIC" ? "Robinhood · SYNTHETIC fixture" : "Robinhood · REAL";
    return line(`Alpaca PAPER account: ${paper.length ? paper.map((r) => `${esc(r.quantity)} ${esc(sym)} · ${esc(r.ownership_label)}${r.ownership === "EXTERNAL" ? ` · blocks a bot entry in ${esc(sym)}` : ""}`).join("; ")
                                         : known(ps) ? "no non-bot holding" : `unknown (${esc(RH_STATE[(ps || {}).state] || "not loaded")})`}`, "", 'data-pui-x="paper"') +
      line(`${rhName}: ${rhRows.length ? rhRows.map((r) => `${esc(r.quantity)} shares · ${esc(r.ownership_label)}`).join("; ") : rh && !known(rh) ? `unknown (${esc(RH_STATE[rh.state] || rh.state)})` : "none"}`, rhRows.length ? "pui-warn" : "", 'data-pui-x="real"') +
      (tot ? line(`Unified exposure${partial}: ${esc(tot.gross_quantity || tot.quantity)} shares · ${esc(usd(tot.gross_market_value || tot.market_value))}`, "", 'data-pui-x="unified"') : "") +
      (g ? gateLine(g) : "");
  }
  function exposureCardHtml(u, sym) {
    const lines = exposureLines(u, sym);
    return lines ? `<div class="pui-card position" data-pui-card="position" data-open="0" data-pui-exposure="${esc(sym)}"><h4>Position</h4><div class="pui-big">No bot position</div>${lines}</div>` : null;
  }
  // TRADE › Position card when the bot holds nothing in the symbol: the account's own holding (external, unmanaged) or "not loaded" - null keeps the plain card
  function accountCardHtml(v, sym) {
    if (!v || !sym) return null;
    const card = (attr, line, sub) => `<div class="pui-card position" data-pui-card="position" data-open="0" ${attr}><h4>Position</h4><div class="pui-big">No bot position</div>${line}<div class="pui-sub">${esc(sub)}</div></div>`;
    if (v.state === "NOT_LOADED") return card('data-pui-account="NOT_LOADED"', "", "Account positions not loaded yet: whether the account holds this symbol is unknown.");
    const row = v.state === "LOADED" ? (v.positions || []).find((r) => r.symbol === sym) : null;
    if (!row || row.managed) return null;
    return card(`data-pui-account="LOADED" data-pui-external="${esc(row.symbol)}"`, `<div class="pui-line pui-warn">Account holds ${esc(row.qty)} ${esc(row.symbol)} · ${esc(row.management_label)}</div>`,
                `${(v.freshness && v.freshness.label) || ""} The bot never trades or exits it; it blocks a bot entry in ${row.symbol}.`.trim());
  }

  // TRADE › Bot Activity: is the WORKER working (its own heartbeat), not just the page connected (the last successful read of this page)
  const STEP_ORDER = ["ORDERS", "RECONCILE", "POSITIONS", "SAFETY", "ENTRIES"];
  const WORKER_CLS = { RUNNING: "ok", IDLE: "ok", STANDBY: "info", STARTING: "info", STALE: "bad", ERROR: "bad", STOPPED: "bad", DISABLED: "dim" };
  const TICKER_CLS = { ENTRY_INTENT: "ok", BLOCKED: "warn", SKIPPED: "info", WAITING: "dim", READY_MONITOR_ONLY: "info", READY_PENDING: "info" };
  const EVALUATED = ["ENTRY_INTENT", "BLOCKED", "SKIPPED"];
  const MODE_TXT = { MONITOR_ONLY: "Monitor only", PAPER_AUTO: "Paper Auto" };
  const FS_CLS = { HEALTHY: "ok", DEGRADED: "warn", INVALID: "bad", MARKET_CLOSED: "dim" };   // Stage 6.10A: the day's evidence health (operational only)
  function botActivityModel(a, conn) {
    const c = conn || {};
    const dashboard = c.okAt ? { state: c.error ? "STALE" : "CONNECTED", cls: c.error ? "warn" : "ok", text: c.error ? `Last read failed (${c.error}); showing the read from ${hms(c.okAtIso)}.` : `Connected · read at ${hms(c.okAtIso)}` }
      : { state: c.error ? "DISCONNECTED" : "CONNECTING", cls: c.error ? "bad" : "dim", text: c.error ? `Server not reachable (${c.error}).` : "Connecting…" };
    if (!a) return { dashboard, loaded: false };
    const w = a.worker || {};
    const p = a.progress;
    const progress = p && p.step ? `Step ${STEP_ORDER.indexOf(p.step) + 1} of ${STEP_ORDER.length}: ${p.step_label}${p.symbol ? ` · ${p.symbol} (${p.index} of ${p.total})` : ""} · cycle started ${hms(p.started_at)}`
      : w.in_cycle ? "A cycle is in progress (step not reported yet)." : "No cycle in progress.";
    const lc = a.last_cycle;
    const last = lc ? `${hms(lc.at)}${lc.finished_at ? ` → ${hms(lc.finished_at)}` : ""}${lc.duration_ms != null ? ` (${lc.duration_ms} ms)` : ""} · ${String(lc.trigger || "").toLowerCase()} · ${lc.text}` +
      (lc.source === "DATABASE" ? " (recorded before this server started)" : "") : "No cycle recorded yet.";
    // the CURRENT mode vs the mode the last cycle ran in: Paper Auto switched on after the last cycle is awaiting its first cycle (never shown as run)
    const md = a.mode || {}, lcMode = md.last_cycle_mode || (lc && lc.mode) || null, since = md.changed_at || null;
    const awaiting = md.awaiting_first_cycle != null ? !!md.awaiting_first_cycle : md.mode === "PAPER_AUTO" && lcMode !== "PAPER_AUTO" && !!since && (!lc || String(since) > String(lc.at || ""));
    const ran = lc && lcMode ? ` The last cycle (${hms(lc.at)}) ran in ${MODE_TXT[lcMode] || lcMode}.` : "";
    const modeNote = md.note || (awaiting ? `Paper Auto since ${hms(since)}: awaiting its first cycle (${w.running && w.next_at ? `next scheduled run ${hms(w.next_at)}` : "the worker is not running, so no cycle is scheduled"}).${ran}`
      : lcMode && lcMode !== md.mode ? `${md.label || MODE_TXT[md.mode] || "—"} since ${hms(since)}.${ran}` : "");
    // every ticker row names its origin: the LATEST cycle's evaluation, an EARLIER cycle's (not re-evaluated since), or the SETUP state - with its time
    const latestAt = lc ? lc.at : null;
    const tickers = (a.tickers || []).map((t) => {
      const scope = t.scope || (EVALUATED.includes(t.status) ? (t.at && t.at === latestAt ? "LATEST_CYCLE" : "EARLIER_CYCLE") : "SETUP");
      const evAt = t.evaluated_at || t.at, chAt = t.checked_at || t.at;
      const when = scope === "LATEST_CYCLE" ? `evaluated ${hms(evAt)} · latest cycle` : scope === "EARLIER_CYCLE" ? `evaluated ${hms(evAt)} · earlier cycle, not re-evaluated since`
        : `setup checked ${hms(chAt)}`;
      return { symbol: t.symbol, status: t.status, label: t.label, cls: TICKER_CLS[t.status] || "dim", text: t.text, at: t.at, scope, when,
               reasons: (t.reasons || []).map((r) => `${r.label || r.control}: ${r.code ? `${r.code} · ` : ""}${r.text}`) };   // Stage 6.9.1: the gate's reason code
    });
    const work = a.latest_cycle_evaluations || tickers.filter((t) => t.scope === "LATEST_CYCLE").map((t) => ({ symbol: t.symbol, result: t.status }));
    const latestWork = !lc ? "No cycle recorded yet." : work.length ? `Latest cycle (${hms(lc.at)}) evaluated: ${work.map((x) => `${x.symbol} ${String(x.result).replace(/_/g, " ").toLowerCase()}`).join(", ")}.`
      : `Latest cycle (${hms(lc.at)}) evaluated no ticker for entry${lcMode && lcMode !== "PAPER_AUTO" ? " (Monitor only)" : ""}.`;
    const r = a.risk || {}, g = r.gate || {};
    const orders = (a.orders || []).map((o) => ({ symbol: o.symbol, title: `${o.symbol} · ${o.type.toLowerCase()} ${o.side} ${o.qty} · ${o.state.replace(/_/g, " ").toLowerCase()}`,
      steps: (o.steps || []).map((s) => ({ at: s.at, kind: s.kind, label: s.label })) }));
    (a.orders || []).forEach((aoRaw, aoIdx) => aoBotOrder(orders[aoIdx], aoRaw));        // Task AO M1 (AO-3): each order's send stage; an unsent attempt never reads "Sent to the broker"
    const pos = a.positions || {}, acct = pos.account || {};
    const external = acct.state === "LOADED" ? (acct.positions || []).filter((x) => !x.managed) : [];
    // Stage 6.10A: the auto-run POLICY (when Paper Auto may be armed) - shown apart from the current mode and from the mode the last cycle ran in
    const ar = a.auto_run || {}, pf = ar.preflight || null, fs = a.forward_session || null, fh = (fs && fs.health) || {}, fpa = (fs && fs.paper_auto) || {}, fc = (fs && fs.cycles) || {};
    const num = (v) => (v == null ? "—" : String(v)), share = (v) => (v == null ? "—" : `${Math.round(v * 100)} %`);
    const autoRun = { key: ar.policy || "", label: ar.label || "—", text: ar.text || "The auto-run policy was not reported by the server.",
      preflight: pf ? `${pf.status}${pf.at ? ` at ${day(pf.at) !== day(a.generated_at) ? `${day(pf.at)} ` : ""}${hms(pf.at)}` : ""}${(pf.blocking || []).length ? ` · blocking: ${pf.blocking.join(", ")}` : ""}` : "not run in this server process yet" };   // an earlier day's check carries its date
    const forward = !fs ? null : { status: fh.status || null, cls: FS_CLS[fh.status] || "dim",
      label: fh.status ? `${fh.status.replace(/_/g, " ").toLowerCase()}${fh.final ? "" : " so far"}` : "not recorded yet",
      cohort: fs.cohort ? `${fs.cohort.label} · ${fs.cohort.cohort_id}` : "—",
      paperAuto: (fpa.spans || []).length ? fpa.spans.map((s) => `${hms(s.from)} → ${hms(s.to)}`).join(", ") : "not armed in today's session",
      disarm: fpa.last_disarmed_at ? `${hms(fpa.last_disarmed_at)} by ${fpa.last_disarmed_by}${fpa.last_disarm_code ? ` (${fpa.last_disarm_code})` : ""}` : "—",
      cycles: `${num(fc.recorded)} recorded · ${num(fc.errors)} errors · worker up ${share(fc.worker_coverage)}`, candidates: num(fs.candidates), ready: num(fs.ready),
      blocked: num(fs.blocked), orders: `${num(fs.orders)} (${num(fs.fills)} filled)`, positions: `${num(fs.entered)} entered · ${num(fs.exited)} exited · ${num(fs.open_positions)} open`,
      incidents: fs.incidents || [], text: fh.text || "" };
    return { dashboard, loaded: true, mode: md.label || MODE_TXT[md.mode] || "—", modeKey: md.mode || null, modeSince: since ? `${day(since)} ${hms(since)}` : "—", autoRun, forward,
      lastCycleMode: lcMode ? (MODE_TXT[lcMode] || lcMode) : "—", awaiting, modeNote, latestWork, generatedAt: a.generated_at,
      worker: { state: w.state, label: w.label, cls: WORKER_CLS[w.state] || "dim", text: w.text,
        heartbeat: w.heartbeat_at ? `${hms(w.heartbeat_at)} (${w.heartbeat_age_s != null ? `${Math.round(w.heartbeat_age_s)} s ago` : "—"}${w.expected_every_s ? `, expected every ~${Math.round(w.expected_every_s)} s` : ""})` : "none yet",
        lastStart: hms(w.last_started_at), lastFinish: hms(w.last_finished_at), next: hms(w.next_at), runs: w.runs == null ? "—" : String(w.runs) },
      progress, last, tickers,
      gate: { label: g.label || "—", cls: g.allowed_new_entry ? "ok" : "warn", text: g.reason_text || (g.allowed_new_entry ? "New entries allowed." : "New entries paused."),
        checks: (g.checks || []).map((x) => ({ label: x.control, result: x.result, text: x.text })) },
      controls: (r.controls || []).map((x) => ({ label: x.label, result: x.result, text: x.text, at: x.at })),
      orders, bot: (pos.bot || []).map((b) => ({ symbol: b.symbol, state: b.state, text: b.decision_text, at: b.decision_at })),
      external: external.map((x) => ({ symbol: x.symbol, qty: x.qty, label: x.management_label })), accountState: acct.state || "UNAVAILABLE", accountMessage: acct.message || "",
      history: (a.history || []).map((h) => ({ at: h.at, kind: h.kind, level: h.level, text: h.text, count: h.count || 1, firstAt: h.first_at || null })) };
  }
  function botActivityHtml(m, open) {
    const o = open || {};
    const aoOrd = aoOrdersTitle(m.orders);                                              // Task AO M1 (AO-3): an intent that never reached the broker is not counted as an order
    const fold = (id, title, body) => `<details class="pui-fold" data-pui-bot-fold="${id}"${o[id] ? " open" : ""}><summary data-pui-bot-summary="${id}">${id === "orders" && aoOrd.uncounted ? esc(aoOrd.title) : title}</summary><div class="pui-bot-body">${body}</div></details>`;
    const chip = (k, cls, label, text, attr) => `<div class="pui-bot-chip ${cls}" ${attr}><span class="pui-bot-k">${esc(k)}</span><b>${esc(label)}</b><span class="pui-sub">${esc(text)}</span></div>`;
    const dash = chip("Dashboard", m.dashboard.cls, m.dashboard.state === "CONNECTED" ? "Connected" : m.dashboard.state === "STALE" ? "Read failed" : m.dashboard.state === "DISCONNECTED" ? "Disconnected" : "Connecting", m.dashboard.text, `data-pui-dash="${esc(m.dashboard.state)}"`);
    if (!m.loaded) return `<section class="pui-bot" data-pui-bot="NOT_LOADED"><h3>Bot Activity</h3><div class="pui-bot-chips">${dash}${chip("Bot worker", "dim", "Unknown", "The bot's activity has not been read yet.", 'data-pui-worker="UNKNOWN"')}</div></section>`;
    const w = m.worker;
    const rowsOf = (items, fn, empty) => (items.length ? `<ul class="pui-bot-list">${items.map(fn).join("")}</ul>` : `<div class="pui-sub">${esc(empty)}</div>`);
    const tick = `<div class="pui-line" data-pui-latest-work>${esc(m.latestWork)}</div>` +
      rowsOf(m.tickers, (t) => `<li data-pui-ticker="${esc(t.symbol)}" data-status="${esc(t.status)}" data-scope="${esc(t.scope)}"><b>${esc(t.symbol)}</b> <span class="pui-badge ${t.cls}">${esc(t.label)}</span> ${esc(t.text)}` +
      ` <span class="pui-sub" data-pui-when>· ${esc(t.when)}</span>${t.reasons.length ? `<ul>${t.reasons.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}</li>`, "No ticker has an open setup or an entry evaluation yet.");
    const risk = `<div class="pui-line"><span class="pui-badge ${m.gate.cls}">${esc(m.gate.label)}</span> ${esc(m.gate.text)}</div>` +
      rowsOf(m.gate.checks, (x) => `<li>${esc(x.label)} · <b>${esc(x.result)}</b> · ${esc(x.text)}</li>`, "") +
      `<div class="pui-sub">Executor checks (last result of each):</div>` + rowsOf(m.controls, (x) => `<li data-pui-control="${esc(x.label)}">${esc(x.label)} · <b>${esc(x.result)}</b> · ${esc(x.text || "")} <span class="pui-sub">· ${esc(hms(x.at))}</span></li>`, "No executor check has run yet.");
    const orders = rowsOf(m.orders, (x) => `<li data-pui-order="${esc(x.symbol)}"><b>${esc(x.title)}</b><ol class="pui-bot-steps">${x.steps.map((s) => `<li data-kind="${esc(s.kind)}">${esc(hms(s.at))} · ${esc(s.label)}${s.kind === "BROKER" ? " <span class=\"pui-sub\">(broker)</span>" : ""}</li>`).join("")}</ol></li>`,
      "No bot order yet. Orders appear here only with the broker's own reported statuses.");
    const pos = rowsOf(m.bot, (b) => `<li data-pui-bot-pos="${esc(b.symbol)}"><b>${esc(b.symbol)}</b> · ${esc(String(b.state).replace(/_/g, " ").toLowerCase())} · ${esc(b.text)}</li>`, "No bot-managed position.") +
      (m.accountState === "LOADED" ? rowsOf(m.external, (x) => `<li data-pui-external="${esc(x.symbol)}"><b>${esc(x.symbol)}</b> · ${esc(x.qty)} · <span class="pui-badge warn">${esc(x.label)}</span></li>`, "No external position in the account.")
        : `<div class="pui-sub" data-pui-external-state="${esc(m.accountState)}">Account positions: ${esc(m.accountState === "NOT_LOADED" ? "not loaded yet" : "not available")}. ${esc(m.accountMessage)}</div>`);
    const hist = rowsOf(m.history, (h) => `<li data-kind="${esc(h.kind)}" class="${esc(h.level)}">${esc(day(h.at))} ${esc(hms(h.at))} · ${esc(h.text)}${h.count > 1 ? ` <span class="pui-sub">×${esc(h.count)} since ${esc(hms(h.firstAt))}</span>` : ""}</li>`, "No activity recorded yet.");
    const f = m.forward, ar = m.autoRun || { label: "—", key: "", text: "", preflight: "—" };   // Stage 6.10A: today's forward session (collapsed by default)
    const fwd = !f ? `<div class="pui-sub">No forward-session data from the server.</div>` :
      `<div class="pui-kv pui-bot-kv" data-pui-forward="${esc(f.status || "NONE")}"><span>Cohort</span><b data-pui-cohort>${esc(f.cohort)}</b>` +
      `<span>Session health</span><b><span class="pui-badge ${f.cls}">${esc(f.label)}</span></b><span>Startup check</span><b data-pui-preflight>${esc(ar.preflight)}</b>` +
      `<span>Paper Auto (UTC)</span><b>${esc(f.paperAuto)}</b><span>Last disarm</span><b>${esc(f.disarm)}</b><span>Cycles</span><b>${esc(f.cycles)}</b>` +
      `<span>Candidates seen</span><b>${esc(f.candidates)}</b><span>READY</span><b>${esc(f.ready)}</b><span>Blocked</span><b>${esc(f.blocked)}</b>` +
      `<span>Order intents</span><b>${esc(f.orders)}</b><span>Positions</span><b>${esc(f.positions)}</b></div>` +
      (f.incidents.length ? rowsOf(f.incidents, (x) => `<li class="warn" data-pui-incident>${esc(x)}</li>`, "") : `<div class="pui-line" data-pui-incidents="none">Incidents: none.</div>`) +
      `<div class="pui-sub">${esc(f.text ? `${f.text} ` : "")}${esc(ar.text)} Operational health of the day's evidence only: not a strategy result.</div>`;
    return `<section class="pui-bot" data-pui-bot="${esc(w.state)}"><h3>Bot Activity</h3>` +
      `<div class="pui-bot-chips">${dash}${chip("Bot worker", w.cls, w.label, w.text, `data-pui-worker="${esc(w.state)}"`)}</div>` +
      `<div class="pui-kv pui-bot-kv"><span>Current mode</span><b data-pui-mode="${esc(m.modeKey || "")}">${esc(m.mode)} · since ${esc(m.modeSince)}</b>` +
      `<span>Last cycle ran in</span><b data-pui-last-cycle-mode>${esc(m.lastCycleMode)}</b>` +
      `<span>Auto-run policy</span><b data-pui-autorun="${esc(ar.key)}" title="${esc(ar.text)}">${esc(ar.label)}</b>` +
      `<span>Heartbeat</span><b data-pui-heartbeat>${esc(w.heartbeat)}</b><span>Last cycle</span><b>${esc(w.lastStart)} → ${esc(w.lastFinish)}</b>` +
      `<span>Next run</span><b>${esc(w.next)}</b><span>Cycles this run</span><b>${esc(w.runs)}</b></div>` +
      (m.modeNote ? `<div class="pui-line ${m.awaiting ? "pui-warn" : ""}" data-pui-mode-note data-awaiting="${m.awaiting ? "1" : "0"}">${esc(m.modeNote)}</div>` : "") +
      `<div class="pui-line" data-pui-progress>Now: ${esc(m.progress)}</div><div class="pui-line" data-pui-last-cycle>Last cycle: ${esc(m.last)}</div>` +
      fold("forward", `Forward session · ${esc(f ? f.label : "—")}`, fwd) + fold("tickers", `Tickers (${m.tickers.length})`, tick) + fold("risk", `Risk checks · ${esc(m.gate.label)}`, risk) + fold("orders", `Orders (${m.orders.length})`, orders) +
      fold("positions", `Positions (${m.bot.length} bot · ${m.external.length} external, unmanaged)`, pos) + fold("history", `Activity history (${m.history.length})`, hist) +
      `<div class="pui-sub">Times are UTC. Real backend records only: nothing is estimated, no fill is inferred from a submission, no AI narration.</div></section>`;
  }

  // ---------------------------------------------------------------- Stage 6.10C: Decision Flow + Decision history (pure; read-only GET payloads) --------
  // Why each ticker did or did not trade in one setup-evaluation cycle, from the backend's read-only projection of persisted rows (0 broker calls): the cycle,
  // the six READY checks per ticker (value vs threshold, recomputed by the backend from the stored inputs), the distance from READY as unmet checks and numeric
  // gaps (never a composite), the entry controls when they ran, the final decision. A missing value reads "Not available"; nothing is estimated, scored or
  // ranked beyond the backend's declared display order. Times are New York (ET) with UTC.
  const NA = "Not available";
  const DF_DECISIONS = ["READY", "SKIPPED", "BLOCKED", "WATCHING", "WAIT"];
  const DF_CLS = { READY: "ok", SKIPPED: "info", BLOCKED: "bad", WATCHING: "warn", WAIT: "dim" };
  const DF_MEANS = { READY: "Setup READY and Paper Auto ON: awaiting the executor, or an order intent was created.",
                     SKIPPED: "Setup READY but not sent: Paper Auto OFF, or the per-cycle entry limit was already used.",
                     BLOCKED: "Setup READY and an entry control blocked it, or a duplicate entry.",
                     WATCHING: "Setup state WATCH: a downside dislocation was detected, confirmation incomplete.",
                     WAIT: "No active setup, an invalidated setup awaiting reset, or a paused / failed evaluation." };
  const DF_WATCH_NOTE = "Decision Flow WATCHING means setup state WATCH only. The Agent card shows WATCHING for every setup that is not READY.";
  // the decision detail codes of decision_flow/__init__.py, for a payload that sent a code without its label
  const DF_DETAIL = { ORDER_INTENT: "Order intent created", AWAITING_EXECUTOR: "Awaiting the executor", PAPER_AUTO_OFF: "Paper Auto OFF: monitor only, nothing sent",
                      ENTRIES_PER_CYCLE: "Per-cycle entry limit already used", ENTRY_CONTROLS: "Entry control", DUPLICATE_ENTRY: "Duplicate entry", SETUP_WATCH: "Confirmation incomplete",
                      NO_SETUP: "No active setup", INVALIDATED: "Invalidated, awaiting reset", PAUSED: "Evaluation paused", EVALUATION_ERROR: "Evaluation failed" };
  const DF_NO_SCORE = "Not available: the setup engine computes no composite score.";
  const DF_RANKING = "A display order of persisted values, not a score: setup state (READY, WATCH, INVALIDATED, NONE), then the fewest unmet checks, the smallest stretch gap, " +
                     "the smallest demand gap, then the symbol.";
  const DF_RISK_NOT_RUN = "Not evaluated: the entry controls run only for a READY setup during Paper Auto.";
  const DF_GAPS = "A gap is the distance to its threshold where the value exists (stretch - (-40), 60 - demand, 40 - confidence); zero or below meets it. No composite distance is computed.";
  const DH_MAX_ROWS = 120;                                                     // the cycles table shows at most this many rows (the newest first)
  const DX_ZONES = ["ET", "PT", "UTC"];
  const dfArr = (x) => (Array.isArray(x) ? x : []);
  const dfObj = (x) => (x && typeof x === "object" && !Array.isArray(x) ? x : {});
  const dfStr = (x) => (x == null || typeof x === "object" ? "" : String(x));
  const dfAny = (v) => (v == null || v === "" ? NA : typeof v !== "object" ? String(v) : dfStr(v.text || v.label || v.state || v.status || v.mode || v.result) || NA);
  // a stored instant: an offset-less stamp is UTC (the stores' convention), never the browser's own zone
  const DF_TS = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}(?::\d{2})?)/;
  let dfNyFmt = null;
  function dfDate(iso) {
    const s = dfStr(iso).trim();
    if (!DF_TS.test(s)) return null;
    const d = new Date(/(Z|[+-]\d{2}:?\d{2})$/i.test(s) ? s : `${s.replace(" ", "T")}Z`);
    return isNaN(d.getTime()) ? null : d;
  }
  // New York wall time: the backend's own *_et text when it sent one, else the UTC instant converted (pure: a fixed zone, no clock is read)
  function dfNy(et, iso) {
    const m = DF_TS.exec(dfStr(et));
    if (m) return { day: m[1], time: m[2] };
    const d = dfDate(iso);
    if (!d) return null;
    try {
      dfNyFmt = dfNyFmt || new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });
      const p = {};
      for (const x of dfNyFmt.formatToParts(d)) p[x.type] = x.value;
      return { day: `${p.year}-${p.month}-${p.day}`, time: `${p.hour}:${p.minute}:${p.second}` };
    } catch (e) { return null; }
  }
  function dfUtc(iso) { const d = dfDate(iso); return d ? d.toISOString().slice(11, 19) : null; }
  // "15:59:03 ET · 19:59:03 UTC" (withDay: the New York date first); "Not available" when no time exists
  function etUtc(et, iso, withDay) {
    const n = dfNy(et, iso), u = dfUtc(iso);
    if (!n) return u ? `${u} UTC` : dfStr(et) || NA;
    return `${withDay ? `${n.day} ` : ""}${n.time} ET${u ? ` · ${u} UTC` : ""}`;
  }
  const etClock = (et, iso) => { const n = dfNy(et, iso); return n ? `${n.time} ET` : NA; };
  // a New York time with its date whenever that date is not the reference moment's (a "since" from an earlier day never reads as a later time)
  const etSince = (et, iso, ref) => { const n = dfNy(et, iso), r = ref || null; return !n ? NA : r && r.day === n.day ? `${n.time} ET` : `${n.day} ${n.time} ET`; };
  const dfNum = (x) => { const n = num(x); return n == null ? null : Number.isInteger(n) ? String(n) : String(Math.round(n * 10) / 10); };
  // a gap to a threshold (DESIGN_610C §4): positive = still that far from it; zero or below = the value meets it. Below 1 it keeps two decimals (a coverage gap
  // of 0.04 never reads 0); a check's own result, when given, decides "(met)"
  const dfGapNum = (n) => (Math.abs(n) < 1 && !Number.isInteger(n) ? String(Math.round(n * 100) / 100) : dfNum(n));
  const dfGap = (x, passed) => { const n = num(x); if (n == null) return null; const met = passed === true || (passed == null && n <= 0); return met ? `${dfGapNum(n)} (met)` : dfGapNum(n); };
  const dfTexts = (x) => (typeof x === "string" ? [x] : dfArr(x).map(dfStr)).filter(Boolean);
  function dfRisk(v) {
    if (v == null || typeof v !== "object") return dfAny(v);
    const st = dfStr(v.state), why = dfTexts(v.reason_text);
    return [st ? SAFETY_TEXT[st] || cap(words(st)) : "", v.allowed_new_entry === false && st === "TRADING_ALLOWED" ? "new entries not allowed" : "",
            (why.length ? why : dfTexts(v.reason_codes)).join(", ")].filter(Boolean).join(" · ") || dfAny(v);
  }
  function dfPaperAuto(v, ref) {
    if (v == null || typeof v !== "object") return dfAny(v);
    const on = v.on === true || (v.on == null && v.mode === "PAPER_AUTO"), off = v.on === false || (v.on == null && v.mode === "MONITOR_ONLY");
    return [on ? "ON" : off ? "OFF" : "", dfStr(v.label) || MODE_TXT[v.mode] || "", v.since ? `since ${etSince(v.since_et, v.since, ref)}` : ""].filter(Boolean).join(" · ") || dfAny(v);
  }
  function dfExecutor(v) {
    if (v == null || typeof v !== "object") return dfAny(v);
    const runs = num(v.runs), res = Object.entries(dfObj(v.results)).filter(([, n]) => num(n)).map(([k, n]) => `${k} ${n}`), errs = dfTexts(v.error_types);
    const span = v.first_at ? `${etClock(v.first_at_et, v.first_at)}${v.last_at && v.last_at !== v.first_at ? ` → ${etClock(v.last_at_et, v.last_at)}` : ""}` : "";
    return [runs == null ? "" : `${runs} run${runs === 1 ? "" : "s"}${res.length ? ` (${res.join(" · ")})` : ""}`, errs.length ? `errors: ${errs.join(", ")}` : "", span,
            dfStr(v.text || v.result)].filter(Boolean).join(" · ") || dfAny(v);
  }
  const dfMarket = (v) => (v == null || typeof v !== "object" ? dfAny(v) : dfStr(v.label) || cap(words(v.session)) || dfAny(v));

  // one ticker of one cycle (DESIGN_610C §6.1): the stored setup, the six READY checks as the backend recomputed them (passed / failed / not evaluated), the
  // unmet checks and gaps, the entry controls (only when they ran), the decision of the one vocabulary (READY · SKIPPED · BLOCKED · WATCHING · WAIT)
  function decisionRowModel(t) {
    const r = dfObj(t), s = dfObj(r.setup), dist = dfObj(r.distance), risk = dfObj(r.risk), pr = dfObj(r.price);
    const decision = dfStr(r.decision) || NA;
    const checks = dfArr(r.checks).map((c0) => {
      const c = dfObj(c0), res = c.passed === true ? "passed" : c.passed === false ? "failed" : "not evaluated";
      return { id: dfStr(c.id), label: dfStr(c.label) || cap(words(c.id)) || NA, value: dfStr(c.value_text) || (c.value == null || c.value === "" || typeof c.value === "object" ? NA : String(c.value)),
               threshold: dfStr(c.threshold_text) || "—", result: res, cls: res === "passed" ? "ok" : res === "failed" ? "bad" : "dim", gap: dfGap(c.gap, c.passed), detail: dfStr(c.detail),
               rootCause: dfStr(c.root_cause) };
    });
    const failed = r.failed ? dfArr(r.failed).map(dfStr).filter(Boolean) : checks.filter((c) => c.result === "failed").map((c) => c.label);
    const evaluated = checks.filter((c) => c.result !== "not evaluated").length;
    const unmet = num(dist.unmet) != null ? num(dist.unmet) : evaluated ? checks.filter((c) => c.result === "failed").length : null;
    const total = num(dist.checks) || checks.length || 6, roots = num(dist.unmet_root_causes);
    const controls = dfArr(risk.controls).map((x0) => {
      const x = dfObj(x0), id = dfStr(x.id || x.control_id), res = dfStr(x.result) || NA;
      return { id, label: dfStr(x.label) || cap(words(id)) || NA, result: res, reason: dfStr(x.reason || x.text), cls: res === "PASS" ? "ok" : res === "BLOCK" ? "bad" : res === "WARN" ? "warn" : "dim" };
    });
    // the backend's label is "DECISION · detail": the badge already shows the decision, so only the detail follows it
    const code = r.decision_detail, label = dfStr(r.decision_label), own = label.startsWith(`${decision} · `) ? label.slice(decision.length + 3) : label !== decision ? label : "";
    const detail = own ? cap(own) : Array.isArray(code) ? code.map(dfStr).filter(Boolean).join(", ") : dfStr(code) ? DF_DETAIL[code] || cap(words(code)) : "";
    const ctl = Object.fromEntries(controls.filter((x) => x.id).map((x) => [x.id, x.label]));
    const state = dfStr(s.state), prior = dfStr(s.prior_state);
    return { symbol: dfStr(r.symbol) || "—", when: etUtc(r.evaluated_at_et, r.evaluated_at, false), whenFull: etUtc(r.evaluated_at_et, r.evaluated_at, true), origin: dfStr(r.origin), trigger: dfStr(r.trigger),
             price: pr.value == null || pr.value === "" ? NA : px(pr.value), priceAsOf: pr.value != null && pr.value !== "" && pr.as_of ? dfUtc(pr.as_of) : null,
             priceText: dfStr(pr.text) || (pr.value == null || pr.value === "" ? NA : px(pr.value)),
             setup: { label: dfStr(s.state_label) || cap(words(state)) || NA, state, prior, change: prior && state && prior !== state ? `${prior} → ${state}` : "", evaluation: dfStr(s.evaluation),
                      reason: dfStr(s.reason_text) || cap(words(s.reason_code)), code: s.reason_reworded === true ? "" : dfStr(s.reason_code), name: dfStr(s.name) || cap(words(s.type)) || NA,
                      type: dfStr(s.type), note: dfStr(s.note), id: dfStr(s.setup_id) },
             score: dfStr(dfObj(r.score).text) || DF_NO_SCORE, checks, failed, unmet, total, roots,
             unmetText: unmet == null ? "Not evaluated" : unmet === 0 ? `All ${total} checks met` : `${unmet} of ${total} checks unmet`,
             gaps: [["Stretch", dfGap(dist.stretch_gap)], ["Demand", dfGap(dist.demand_gap)], ["Confidence", dfGap(dist.confidence_gap)]], distanceText: dfStr(dist.text),
             risk: { evaluated: risk.evaluated === true, text: dfStr(risk.text) || (risk.evaluated === true ? "" : DF_RISK_NOT_RUN), controls,
                     blockedBy: dfArr(risk.blocked_by).map(dfStr).filter(Boolean).map((id) => ctl[id] || id) },
             decision, cls: DF_CLS[decision] || "dim", detail, reason: dfStr(r.no_trade_reason), consistent: r.consistent !== false, consistencyNote: dfStr(r.consistency_note) };
  }

  // one evaluation cycle (DESIGN_610C §6.2) as its ten items: when, market, tickers scanned, candidate setups, the decision counts, the risk gate (startup check,
  // reconciliation), Paper Auto, the executor runs, the orders, the outcome (with the cycle's Closest to READY)
  function cycleModel(c0) {
    // no cycle at all (none recorded, or none at or before a requested time): the backend says NO_CYCLE with no stamp; the caller shows its empty state
    if (!c0 || typeof c0 !== "object" || Array.isArray(c0) || dfObj(c0.outcome).code === "NO_CYCLE" || c0.at === null) return null;
    const c = c0, m = dfObj(c.market), rk = dfObj(c.risk), pf = dfObj(rk.preflight), rc = dfObj(rk.reconciliation), pa = dfObj(c.paper_auto), ex = dfObj(c.executor);
    const oc = dfObj(c.outcome), cnt = dfObj(c.counts), cl = c.closest && typeof c.closest === "object" ? c.closest : null;
    const n = (x) => (x == null || x === "" || typeof x === "object" ? NA : String(x));
    const counts = DF_DECISIONS.map((d) => { const k = num(cnt[d]); return { decision: d, n: k, cls: k ? DF_CLS[d] : "dim" }; });
    const oi = num(c.order_intents), os = num(c.orders_submitted);
    const failing = dfArr(pf.failing).map(dfStr).filter(Boolean), attList = dfTexts(rc.attention), att = Array.isArray(rc.attention) ? attList.length : num(rc.attention);
    const riskSub = [pf.status ? `startup check ${dfStr(pf.status)}${failing.length ? ` (failing: ${failing.join(", ")})` : ""}` : "",
                     rc.healthy === true ? "reconciliation healthy" : rc.healthy === false ? "reconciliation needs a look" : "",
                     att ? `${att} attention item${att === 1 ? "" : "s"}${attList.length ? `: ${attList.join("; ")}` : ""}` : "",
                     rk.evaluated_at ? `gate read ${etClock(rk.evaluated_at_et, rk.evaluated_at)}` : ""].filter(Boolean).join(" · ");
    const ref = dfNy(c.at_et, c.at);
    const outcome = dfStr(oc.text) || cap(words(oc.code)) || NA;
    const items = [
      { key: "cycle", label: "Cycle", text: etUtc(c.at_et, c.at, true), cls: c.stale ? "warn" : "",
        sub: [dfStr(c.cycle_id), c.stale ? "stale: no newer cycle recorded" : "", c.next_at ? `next cycle ${etClock(c.next_at_et, c.next_at)}` : ""].filter(Boolean).join(" · ") },
      { key: "market", label: "Market", text: dfMarket(c.market), sub: dfStr(m.calendar) },
      { key: "scanned", label: "Tickers scanned", text: n(c.tickers_scanned) },
      { key: "candidates", label: "Candidate setups", text: n(c.candidate_setups) },
      { key: "decisions", label: "Decisions", counts },
      { key: "risk", label: "Risk gate", text: dfRisk(c.risk), sub: riskSub, cls: rk.allowed_new_entry === true ? "ok" : rk.allowed_new_entry === false ? "warn" : "" },
      { key: "paper_auto", label: "Paper Auto", text: dfPaperAuto(c.paper_auto, ref),
        sub: pa.policy_label ? `Auto-run policy (current setting): ${dfStr(pa.policy_label)}` : pa.policy ? `Auto-run policy (current setting): ${words(pa.policy)}` : "" },
      { key: "executor", label: "Executor", text: dfExecutor(c.executor), sub: dfStr(ex.idle_note) },
      { key: "orders", label: "Orders", text: oi == null && os == null ? NA : `${oi == null ? NA : oi} order intent${oi === 1 ? "" : "s"} · ${os == null ? NA : os} submitted` },
      { key: "outcome", label: "Outcome", text: outcome, cls: oc.code === "ORDER_INTENT" ? "ok" : "",
        sub: cl ? `Closest to READY: ${dfStr(cl.text) || [dfStr(cl.symbol), num(cl.unmet) != null ? `${num(cl.unmet)} unmet` : "", dfStr(cl.decision)].filter(Boolean).join(" · ")}` : "" },
    ];
    // Task AO M1 (AO-3): orders_submitted is the backend's count of this cycle's intents with attempt_count >= 1 (decision_flow/view.py _summary); the attempt is
    // recorded before the wire (execution/store.py record_entry_attempt), so an attempt that then ended NOT_SENT (class O3) is in it: the count stays the
    // backend's, the words say what it counts
    const aoOrders = items.find((aoX) => aoX.key === "orders");
    if (aoOrders && (oi != null || os != null)) aoOrders.text = `${oi == null ? NA : oi} order intent${oi === 1 ? "" : "s"} · ${os == null ? "send attempts not reported" : `${os} send attempt${os === 1 ? "" : "s"} recorded`}`;
    return { id: dfStr(c.cycle_id), at: dfStr(c.at), when: etUtc(c.at_et, c.at, false), whenFull: etUtc(c.at_et, c.at, true), stale: !!c.stale, outcome: { code: dfStr(oc.code), text: outcome },
             counts, items };
  }

  // Closest to READY: the backend's declared display order of persisted values (never a score), kept exactly as given
  function closestModel(list) {
    return dfArr(list).map((c0, i) => {
      const c = dfObj(c0), d = dfStr(c.decision);
      return { rank: c.rank == null || typeof c.rank === "object" ? String(i + 1) : String(c.rank), symbol: dfStr(c.symbol) || "—", decision: d || NA, cls: DF_CLS[d] || "dim",
               state: dfStr(c.state_label) || dfStr(c.state) || NA,
               unmet: num(c.unmet), roots: num(c.unmet_root_causes), stretchGap: dfGap(c.stretch_gap), demandGap: dfGap(c.demand_gap), text: dfStr(c.text) };
    });
  }
  // the legend: one line per decision in the backend's wording (decision_flow legend(): {decisions: [{code, text}], watching_note, ranking_rule}; this page's
  // own lines only where a payload sent none) and, always, what WATCHING means here
  function dfLegend(lg) {
    const o = {}, l = dfObj(lg), list = Array.isArray(lg) ? lg : dfArr(l.decisions);
    for (const x of list) { const e = dfObj(x), k = dfStr(e.code || e.decision || e.id || e.key); if (k) o[k] = dfStr(e.text || e.meaning || e.label); }
    if (!list.length) for (const [k, v] of Object.entries(l)) if (DF_DECISIONS.includes(k)) o[k] = dfStr(v);
    return { items: DF_DECISIONS.map((d) => ({ decision: d, cls: DF_CLS[d], text: o[d] || DF_MEANS[d] })), note: dfStr(l.watching_note) || DF_WATCH_NOTE, extra: typeof lg === "string" ? lg : "" };
  }
  const dfRanking = (p) => dfStr(dfObj(dfObj(p).legend).ranking_rule) || dfStr(dfObj(p).ranking_rule) || DF_RANKING;
  // the inactive dynamic universe (dynamic_universe status()): its mode, the live coverage it leaves unchanged, the core list, its note (no closing period: the
  // footer adds one)
  function dfUniverse(u) {
    if (u == null || typeof u !== "object") return dfStr(u);
    if (u.text || u.label) return dfStr(u.text || u.label).replace(/\.+$/, "");
    const cnt = (x, k) => (u[k] != null ? num(u[k]) : Array.isArray(x) ? x.length : num(dfObj(x).count));
    const act = cnt(u.active, "active_count"), core = cnt(u.core, "core_count"), live = dfObj(u.live);
    return [u.mode ? `dynamic universe ${dfStr(u.mode)}` : "", num(live.count) != null ? `live coverage ${num(live.count)} symbols${live.source ? ` (${dfStr(live.source)})` : ""}` : "",
            act != null && dfObj(u.active).equals_live !== true ? `${act} active symbols` : "", core != null ? `core list ${core}` : "", dfStr(u.note).replace(/\.+$/, "")].filter(Boolean).join(" · ");
  }

  // TRADE › Decision Flow (GET /api/decision-flow): the latest cycle, its tickers, Closest to READY, the legend. conn = this page's last read: a failed read keeps
  // the previous payload on screen and says so
  function decisionFlowModel(p, conn) {
    const k = dfObj(conn);
    if (!p || typeof p !== "object") return { loaded: false, state: k.error ? "UNAVAILABLE" : "LOADING", outcome: k.error ? `Unavailable (${k.error}).` : "Loading…", when: "" };
    const cyc = cycleModel(p.cycle), oc = dfObj(dfObj(p.cycle).outcome);
    return { loaded: true, state: dfStr(oc.code) || (cyc ? "CYCLE" : "NO_CYCLE"), outcome: cyc ? cyc.outcome.text : dfStr(oc.text) || "No evaluation cycle recorded yet.",
             when: !cyc ? "" : cyc.stale ? `${cyc.whenFull} (stale)` : cyc.when,
             cycle: cyc, rows: dfArr(p.tickers).map(decisionRowModel), closest: closestModel(p.closest), ranking: dfRanking(p), legend: dfLegend(p.legend),
             universe: dfUniverse(p.universe), note: dfStr(p.disclaimer || p.note), brokerCalls: num(p.broker_calls),
             stale: k.error ? `Last read failed (${k.error}); showing the read from ${hms(k.okAtIso)} UTC.` : "" };
  }

  // ACTIVITY › Decision history (GET /api/decision-flow/history): one New York trading date - the day block (DESIGN_610C §6.3) and its cycles, newest first
  function decisionHistoryModel(h, error) {
    if (!h || typeof h !== "object") return { loaded: false, state: error ? "UNAVAILABLE" : "LOADING", text: error ? `Decision history unavailable (${error}).` : "Loading the decision history…" };
    const d = dfObj(h.day), n = (x) => (x == null || x === "" || typeof x === "object" ? "—" : String(x));
    const sk = dfObj(d.skipped_paper_auto_off), bl = dfObj(d.blocked), pa = dfObj(d.paper_auto), ex = dfObj(d.executor), cl = d.closest && typeof d.closest === "object" ? d.closest : null;
    const strip = [["cycles", "Cycles", d.cycles], ["evaluations", "Evaluations", d.evaluations], ["tickers", "Tickers", Array.isArray(d.tickers) ? d.tickers.length : d.tickers],
                   ["ready", "READY transitions", d.ready_transitions], ["watch", "WATCH transitions", d.watch_transitions], ["skipped_off", "Skipped · Paper Auto OFF", sk.count],
                   ["skipped_limit", "Skipped · entry limit", d.skipped_entry_limit], ["blocked", "Blocked", bl.count], ["intents", "Order intents", d.order_intents], ["orders", "Orders", d.orders],
                   ["fills", "Fills", d.fills]].map(([key, label, v]) => ({ key, label, value: n(v) }));
    // Task AO M1 (AO-3): the day's "orders" is the backend's count of intents with attempt_count >= 1 (decision_flow/view.py, the day block); it includes
    // attempts that ended NOT_SENT, so the label names what it counts
    const aoAttempts = strip.find((aoX) => aoX.key === "orders");
    if (aoAttempts) aoAttempts.label = "Send attempts";
    const ctl = dfObj(bl.labels), byCtl = Object.entries(dfObj(bl.by_control)).map(([k, v]) => `${dfStr(ctl[k]) || k} ${n(v)}`);
    const risk = Object.entries(dfObj(d.risk_states)).map(([k, v]) => `${SAFETY_TEXT[k] || cap(words(k))} ${n(v)}`);
    const spans = dfArr(pa.spans).map((s0) => { const s = dfObj(s0); return `${etClock(s.from_et, s.from)} → ${s.to && s.open !== true ? etClock(s.to_et, s.to) : "open"}`; });
    const details = [["Off-cycle evaluations", n(d.off_cycle_evaluations)], ["READY evaluations", n(d.ready_evaluations)], ["Skipped (Paper Auto OFF) basis", dfStr(sk.basis) || "—"],
                     ["Blocked by control", byCtl.join(" · ") || "—"], ["Paper Auto armed", pa.minutes == null ? NA : `${n(pa.minutes)} min${spans.length ? ` · ${spans.join(", ")}` : ""}`],
                     ["Executor runs", ex.runs == null ? NA : `${n(ex.runs)}${ex.with_candidates != null ? ` · ${n(ex.with_candidates)} with candidates` : ""}`],
                     ["Risk gate (rows by state)", risk.join(" · ") || NA],
                     ["Closest to READY", !cl ? NA : dfStr(cl.text) || [dfStr(cl.symbol), num(cl.unmet) != null ? `${num(cl.unmet)} unmet` : "", num(cl.stretch) != null ? `stretch ${dfNum(cl.stretch)}` : "",
                                                                         cl.at ? etClock(cl.at_et, cl.at) : ""].filter(Boolean).join(" · ") || NA]];
    const cycles = dfArr(h.cycles);
    return { loaded: true, state: "LOADED", date: dfStr(h.date || d.date) || NA, latestDate: dfStr(h.latest_date || d.latest_date), hasMore: !!h.has_more, tz: dfStr(d.timezone) || "America/New_York",
             strip, details, cycles: cycles.slice(0, DH_MAX_ROWS).map(historyCycleModel), total: cycles.length, error: error ? `Last read failed (${error}); showing the earlier read.` : "" };
  }
  function historyCycleModel(c0) {
    const c = dfObj(c0), m = cycleModel(c) || { id: "", stale: false, counts: [], items: [], outcome: { code: "", text: NA } }, rk = dfObj(c.risk), ex = dfObj(c.executor), runs = num(ex.runs);
    return { at: dfStr(c.at), et: etClock(c.at_et, c.at), utc: dfUtc(c.at), id: m.id, stale: m.stale, market: dfMarket(c.market), scanned: c.tickers_scanned == null ? NA : dfStr(c.tickers_scanned) || NA,
             counts: m.counts.filter((x) => x.n), paperAuto: c.paper_auto == null ? NA : dfPaperAuto(c.paper_auto, dfNy(c.at_et, c.at)), risk: rk.state ? SAFETY_TEXT[rk.state] || cap(words(rk.state)) : dfAny(c.risk),
             executor: runs == null ? dfAny(c.executor) : `${runs} run${runs === 1 ? "" : "s"}`, outcome: m.outcome.text, code: m.outcome.code };
  }

  // the "why (not) at T" answer (GET /api/decision-flow/explain): what was asked (its UTC instant), the backend's answer, the ticker's evaluation then, and that
  // moment's context (market session, Paper Auto, mode, risk gate, executor)
  function explainModel(x0) {
    const x = dfObj(x0), a = dfObj(x.asked), c = dfObj(x.context), u = dfUtc(a.utc), tz = dfStr(a.tz), ny = dfNy(a.et, a.utc);
    const answer = Array.isArray(x.answer) ? x.answer.map(dfStr).filter(Boolean) : [dfStr(x.answer)].filter(Boolean);
    // the asked moment in the two zones it was not asked in: New York unless asked in ET, UTC unless asked in UTC
    const alt = [tz !== "ET" && ny ? `${ny.time} ET` : "", tz !== "UTC" && u ? `${u} UTC` : ""].filter(Boolean).join(" · ");
    const nb = dfObj(x.nearest_before), mins = num(dfObj(x.query).max_age_s) != null ? Math.round(num(dfObj(x.query).max_age_s) / 60) : null;
    const none = x.found === false ? `No evaluation in the ${mins != null ? `${mins} minutes` : "window"} up to that time` +
                 `${nb.evaluated_at ? `; the last one before it was at ${etUtc(nb.evaluated_at_et, nb.evaluated_at, true)}` : ""}.` : `Evaluation: ${NA}.`;
    return { symbol: dfStr(x.symbol || a.symbol) || "—", asked: [a.date, a.time, a.tz].map(dfStr).filter(Boolean).join(" ") || NA, askedUtc: alt, answer: answer.length ? answer : [NA],
             row: x.evaluation && typeof x.evaluation === "object" ? decisionRowModel(x.evaluation) : null, none,
             context: [["Market session", dfMarket(c.session)], ["Paper Auto", dfPaperAuto(c.paper_auto, ny)], ["Mode", typeof c.mode === "string" ? MODE_TXT[c.mode] || c.mode : dfAny(c.mode)],
                       ["Risk gate", dfRisk(c.risk)], ["Executor", dfExecutor(c.executor)]] };
  }
  // the explain form's own check before any read: a ticker (letters, '.', '-': the API's symbol rule), a date, a 24-hour time, one of the three zones ("" = fine)
  function explainProblem(v) {
    const f = dfObj(v);
    if (!/^[A-Z][A-Z.-]{0,9}$/.test(dfStr(f.symbol))) return "Enter a ticker, for example MU.";
    if (!/^\d{4}-\d{2}-\d{2}$/.test(dfStr(f.date))) return "Enter the date as YYYY-MM-DD.";
    if (!/^([01]?\d|2[0-3]):[0-5]\d$/.test(dfStr(f.time))) return "Enter the time as HH:MM (24-hour).";
    if (!DX_ZONES.includes(f.tz)) return "Choose ET, PT or UTC.";
    return "";
  }

  const dfBadge = (label, cls, attr) => `<span class="pui-badge ${esc(cls)}"${attr || ""}>${esc(label)}</span>`;
  const dfSub = (s, attr) => (s ? `<div class="pui-sub"${attr || ""}>${esc(s)}</div>` : "");
  function cycleItemsHtml(m, empty) {
    if (!m) return `<div class="pui-empty" data-pui-df-cycle="NONE">${esc(empty || "No evaluation cycle recorded yet.")}</div>`;
    return `<div class="pui-kv pui-df-kv" data-pui-df-cycle="${esc(m.id)}">` + m.items.map((it) => `<span>${esc(it.label)}</span><b data-pui-df-item="${esc(it.key)}"${it.cls ? ` class="${lvl(it.cls)}"` : ""}>` +
      (it.counts ? it.counts.map((x) => dfBadge(`${x.decision} ${x.n == null ? "—" : x.n}`, x.cls, ` data-pui-df-count="${esc(x.decision)}"`)).join(" ") : esc(it.text)) +
      (it.sub ? `<span class="pui-sub">${esc(it.sub)}</span>` : "") + `</b>`).join("") + `</div>`;
  }
  // the per-ticker table: six compact columns; a row opens its READY checks, distance and risk checks below it (state-driven, kept across refreshes)
  function tickerTableHtml(rows, open, ns) {
    const o = open || {}, k = ns === "dh" ? "dh" : "df";
    if (!rows.length) return `<div class="pui-sub" data-pui-${k}-tickers="0">No ticker evaluation in this cycle.</div>`;
    return `<div class="pui-df-scroll"><table class="pui-table pui-df-table" data-pui-${k}-tickers="${rows.length}"><thead><tr><th>Ticker</th><th class="pui-df-price">Price</th><th>Setup</th>` +
      `<th>Decision</th><th>Unmet checks</th><th>No-trade reason</th></tr></thead><tbody>` + rows.map((r) => {
        const on = !!o[r.symbol];
        return `<tr data-pui-${k}-ticker="${esc(r.symbol)}" data-decision="${esc(r.decision)}"${on ? ' class="pui-df-open"' : ""}>` +
          `<td><button type="button" class="pui-df-toggle" data-pui-${k}-row="${esc(r.symbol)}" aria-expanded="${on ? "true" : "false"}" title="READY checks, distance and risk checks">` +
          `<span class="pui-caret">${on ? "▾" : "▸"}</span> <b>${esc(r.symbol)}</b></button></td>` +
          `<td class="pui-df-price">${esc(r.price)}${r.priceAsOf ? dfSub(`cached ${r.priceAsOf} UTC`) : ""}</td><td>${esc(r.setup.label)}${dfSub(r.setup.change)}</td>` +
          `<td>${dfBadge(r.decision, r.cls, ` data-pui-df-decision="${esc(r.decision)}"`)}${dfSub(r.detail)}${dfSub(r.risk.blockedBy.join(" · "), " data-pui-df-blocked")}</td>` +
          `<td>${esc(r.unmetText)}${dfSub(r.failed.join(" · "))}${r.consistent ? "" : `<div class="pui-df-note warn" data-pui-df-inconsistent>${esc(r.consistencyNote || "Differs from the stored blockers (those stand).")}</div>`}</td>` +
          `<td>${esc(r.reason || "—")}</td></tr>` + (on ? `<tr class="pui-df-detail" data-pui-${k}-detail="${esc(r.symbol)}"><td colspan="6">${rowDetailHtml(r)}</td></tr>` : "");
      }).join("") + `</tbody></table></div>`;
  }
  // a row's detail: the six READY checks (value vs threshold), the distance (unmet checks, distinct root causes, gaps), the entry controls when they ran, the setup
  function rowDetailHtml(r) {
    const checks = r.checks.length ? `<table class="pui-table pui-df-checks" data-pui-df-checks="${r.checks.length}"><thead><tr><th>Check</th><th>Value</th><th>Threshold</th><th>Result</th><th>Gap</th><th>Detail</th></tr></thead><tbody>` +
      r.checks.map((c) => `<tr data-pui-df-check="${esc(c.id)}" data-result="${esc(c.result)}"><td>${esc(c.label)}</td><td>${esc(c.value)}</td><td>${esc(c.threshold)}</td><td>${dfBadge(c.result, c.cls)}</td>` +
        `<td>${esc(c.gap == null ? "—" : c.gap)}</td><td>${esc(c.detail)}${c.rootCause ? dfSub(`root cause ${c.rootCause}`) : ""}</td></tr>`).join("") + `</tbody></table>`
      : `<div class="pui-sub">No check evaluated (a paused or failed evaluation).</div>`;
    const dist = `<div class="pui-df-block" data-pui-df-distance><h5>Distance from READY</h5><div>${esc(r.unmetText)}${r.roots != null ? ` · ${esc(r.roots)} distinct root cause${r.roots === 1 ? "" : "s"}` : ""}</div>` +
      `<div>${esc(r.gaps.map(([g, v]) => `${g} gap ${v == null ? NA : v}`).join(" · "))}</div>${dfSub(r.distanceText)}${dfSub(DF_GAPS)}</div>`;
    const risk = `<div class="pui-df-block" data-pui-df-risk="${r.risk.evaluated ? "EVALUATED" : "NOT_EVALUATED"}"><h5>Risk checks (entry controls)</h5>${r.risk.text ? `<div>${esc(r.risk.text)}</div>` : ""}` +
      (r.risk.controls.length ? `<ul class="pui-bot-list">${r.risk.controls.map((x) => `<li data-pui-df-control="${esc(x.id)}">${dfBadge(x.result, x.cls)} ${esc(x.label)}` +
        `${x.id && x.id !== x.label ? ` <span class="pui-sub">${esc(x.id)}</span>` : ""}${x.reason ? ` · ${esc(x.reason)}` : ""}</li>`).join("")}</ul>` : "") +
      (r.risk.blockedBy.length ? `<div class="pui-df-note bad">Blocked by ${esc(r.risk.blockedBy.join(", "))}</div>` : "") + `</div>`;
    const kv = [["Setup", `${r.setup.name}${r.setup.type && r.setup.type !== r.setup.name ? ` (${r.setup.type})` : ""}`], ["Stored state", [r.setup.label, r.setup.change, r.setup.evaluation].filter(Boolean).join(" · ")],
                ["Reason", r.setup.reason ? `${r.setup.reason}${r.setup.code ? ` (${r.setup.code})` : ""}` : "—"], ["Evaluated", r.whenFull], ["Origin", [r.origin, r.trigger].filter(Boolean).join(" · ") || "—"],
                ["Price", r.priceText], ["Score", r.score], ["Setup id", r.setup.id || "—"]];
    const setup = `<div class="pui-df-block"><h5>Setup</h5><div class="pui-kv pui-df-kv2">${kv.map(([a, b]) => `<span>${esc(a)}</span><b>${esc(b)}</b>`).join("")}</div>${dfSub(r.setup.note)}</div>`;
    return `<div class="pui-df-detail-body"><div class="pui-df-block pui-df-wide"><h5>READY checks (value vs threshold)</h5>${checks}</div>${dist}${risk}${setup}` +
      (r.consistent ? "" : `<div class="pui-df-note warn pui-df-wide">${esc(r.consistencyNote || "The checks recomputed from the stored inputs differ from the stored blockers; the stored blockers stay authoritative.")}</div>`) + `</div>`;
  }
  function closestHtml(list, rule) {
    const head = `<h4>Closest to READY</h4>`;
    if (!list.length) return head + `<div class="pui-sub" data-pui-df-closest="0">No ticker to order.</div>`;
    return head + `<div class="pui-df-scroll"><table class="pui-table pui-df-table" data-pui-df-closest="${list.length}"><thead><tr><th>#</th><th>Ticker</th><th>Decision</th><th>Setup state</th><th>Unmet checks</th>` +
      `<th>Stretch gap</th><th>Demand gap</th><th>Note</th></tr></thead><tbody>` + list.map((c) => `<tr data-pui-df-rank="${esc(c.rank)}" data-symbol="${esc(c.symbol)}"><td>${esc(c.rank)}</td><td><b>${esc(c.symbol)}</b></td>` +
        `<td>${dfBadge(c.decision, c.cls)}</td><td>${esc(c.state)}</td><td>${esc(c.unmet == null ? NA : c.unmet)}${c.roots != null && c.roots !== c.unmet ? dfSub(`${c.roots} root cause${c.roots === 1 ? "" : "s"}`) : ""}</td>` +
        `<td>${esc(c.stretchGap == null ? "—" : c.stretchGap)}</td><td>${esc(c.demandGap == null ? "—" : c.demandGap)}</td><td>${esc(c.text)}</td></tr>`).join("") + `</tbody></table></div>` + dfSub(rule, " data-pui-df-ranking");
  }
  function dfLegendHtml(lg) {
    return `<div class="pui-df-legend" data-pui-df-legend>${lg.items.map((x) => `<span data-pui-df-means="${esc(x.decision)}">${dfBadge(x.decision, x.cls)} ${esc(x.text)}</span>`).join("")}</div>` +
      `<div class="pui-df-note" data-pui-df-watch-note>${esc(lg.note)}</div>${dfSub(lg.extra)}`;
  }
  // the TRADE section: a fold, closed by default, whose summary reads the cycle outcome; inside the ten cycle items, the tickers, the legend, Closest to READY
  function decisionFlowHtml(m, open, rows) {
    const o = open || {};
    const body = !m.loaded ? `<div class="pui-empty">${esc(m.outcome)}</div>`
      : (m.stale ? `<div class="pui-df-note warn" data-pui-df-stale>${esc(m.stale)}</div>` : "") + cycleItemsHtml(m.cycle) + `<h4>Tickers (${m.rows.length})</h4>` + tickerTableHtml(m.rows, rows, "df") +
        dfLegendHtml(m.legend) + closestHtml(m.closest, m.ranking) +
        `<div class="pui-sub" data-pui-df-foot>${m.universe ? `Universe: ${esc(m.universe)}. ` : ""}${m.note ? `${esc(m.note)} ` : ""}Times are New York (ET) with UTC. Persisted rows only` +
        `${m.brokerCalls != null ? ` (${esc(m.brokerCalls)} broker calls)` : ""}: nothing is estimated.</div>`;
    return `<div class="pui-df" data-pui-df="${esc(m.state)}"><details class="pui-fold" data-pui-df-fold="flow"${o.flow ? " open" : ""}><summary data-pui-df-summary="flow"><b>Decision Flow</b> · ` +
      `<span data-pui-df-outcome="${esc(m.state)}">${esc(m.outcome)}</span>${m.when ? `<span class="pui-sub"> · cycle ${esc(m.when)}</span>` : ""}</summary><div class="pui-df-body">${body}</div></details></div>`;
  }
  // one cycle reconstructed on request (GET /api/decision-flow/cycle): the same items, tickers and Closest to READY as the latest cycle on TRADE
  function cycleDetailHtml(sel, rows) {
    if (!sel || typeof sel !== "object") return "";
    const d = dfObj(sel.data), cm = cycleModel(d.cycle), list = dfArr(d.tickers).map(decisionRowModel);
    const head = `<div class="pui-dh-cycle-head"><b>Reconstructed cycle</b> <span class="pui-sub">${cm ? "" : `${esc(etUtc(null, sel.at, true))} · `}from the persisted rows</span>` +
      `<button type="button" class="pui-link" data-pui-dh-close>Close</button></div>`;
    const body = sel.busy ? `<div class="pui-sub">Reading the cycle…</div>` : sel.error ? `<div class="pui-bad">Cycle unavailable (${esc(sel.error)}).</div>`
      : !cm ? cycleItemsHtml(null, "No evaluation cycle at or before this time.")
      : cycleItemsHtml(cm) + `<h4>Tickers (${list.length})</h4>` + tickerTableHtml(list, rows, "dh") + closestHtml(closestModel(d.closest), dfRanking(d));
    return `<div class="pui-dh-cycle" data-pui-dh-detail="${esc(sel.at)}">${head}${body}</div>`;
  }
  // the ACTIVITY day block: the counts, the day's details, the cycles (newest first; a time reconstructs its cycle) and the reconstructed cycle under them
  function decisionHistoryHtml(m, open, sel, rows) {
    const o = open || {};
    if (!m.loaded) return `<div class="pui-empty" data-pui-dh="${esc(m.state)}">${esc(m.text)}</div>`;
    const strip = `<div class="pui-dh-counts" data-pui-dh-counts>${m.strip.map((x) => `<div class="pui-card" data-pui-dh-count="${esc(x.key)}"><h4>${esc(x.label)}</h4><div class="pui-big">${esc(x.value)}</div></div>`).join("")}</div>`;
    const day = `<div class="pui-kv pui-df-kv" data-pui-dh-day>${m.details.map(([k, v]) => `<span>${esc(k)}</span><b>${esc(v)}</b>`).join("")}</div>`;
    const latest = m.latestDate && m.latestDate !== m.date;
    const table = !m.cycles.length ? `<div class="pui-sub" data-pui-dh-cycles="0">No evaluation cycle on ${esc(m.date)}.${latest ? ` Latest day with data: <button type="button" class="pui-link" data-pui-dh-goto="${esc(m.latestDate)}">${esc(m.latestDate)}</button>` : ""}</div>`
      : `<div class="pui-df-scroll"><table class="pui-table pui-df-table" data-pui-dh-cycles="${m.cycles.length}"><thead><tr><th>Time</th><th>Market</th><th>Scanned</th><th>Decisions</th><th>Paper Auto</th><th>Risk gate</th>` +
        `<th>Executor</th><th>Outcome</th></tr></thead><tbody>` + m.cycles.map((c) => {
          const on = !!(sel && sel.at && sel.at === c.at);
          return `<tr data-pui-dh-cycle-row="${esc(c.at)}"${on ? ' class="pui-df-open"' : ""}><td><button type="button" class="pui-df-toggle" data-pui-dh-cycle="${esc(c.at)}" aria-pressed="${on ? "true" : "false"}" ` +
            `title="Reconstruct this cycle"><b>${esc(c.et)}</b></button>${c.utc ? dfSub(`${c.utc} UTC`) : ""}</td><td>${esc(c.market)}</td><td>${esc(c.scanned)}</td>` +
            `<td>${c.counts.length ? c.counts.map((x) => dfBadge(`${x.decision} ${x.n}`, x.cls)).join(" ") : "—"}</td><td>${esc(c.paperAuto)}</td><td>${esc(c.risk)}</td><td>${esc(c.executor)}</td>` +
            `<td>${esc(c.outcome)}${c.stale ? dfSub("stale") : ""}</td></tr>`;
        }).join("") + `</tbody></table></div>` + (m.hasMore || m.total > m.cycles.length ? dfSub(`The newest ${m.cycles.length} cycles are shown; the day has more.`) : "");
    return `<div data-pui-dh="LOADED" data-pui-dh-shown="${esc(m.date)}"><div class="pui-line">Trading date <b>${esc(m.date)}</b> <span class="pui-sub">(${esc(m.tz)})${latest ? ` · latest day with data ${esc(m.latestDate)}` : ""}</span></div>` +
      (m.error ? `<div class="pui-df-note warn">${esc(m.error)}</div>` : "") + strip + day +
      `<details class="pui-fold" data-pui-dh-fold="cycles"${o.cycles ? " open" : ""}><summary data-pui-dh-summary="cycles">Recent cycles (${m.cycles.length}${m.hasMore ? "+" : ""}, newest first): ` +
      `click a time to reconstruct its cycle</summary>${table}${cycleDetailHtml(sel, rows)}</details></div>`;
  }
  function explainHtml(st) {
    if (!st || typeof st !== "object") return `<div class="pui-sub" data-pui-dx="EMPTY">Why a ticker did or did not trade at a past moment, rebuilt from that moment's persisted rows.</div>`;
    if (st.busy) return `<div class="pui-sub" data-pui-dx="BUSY">Reading the persisted rows…</div>`;
    if (st.error) return `<div class="pui-bad" data-pui-dx="ERROR">${esc(st.error)}</div>`;
    const m = explainModel(st.data), r = m.row;
    return `<div class="pui-dx" data-pui-dx="ANSWER" data-symbol="${esc(m.symbol)}"><div class="pui-line"><b>${esc(m.symbol)}</b> at ${esc(m.asked)}${m.askedUtc ? ` <span class="pui-sub">(${esc(m.askedUtc)})</span>` : ""}</div>` +
      `<div class="pui-dx-answer" data-pui-dx-answer>${m.answer.map((a) => `<div>${esc(a)}</div>`).join("")}</div>` +
      (r ? `<div class="pui-dx-eval" data-pui-dx-eval="${esc(r.decision)}"><div class="pui-line">${dfBadge(r.decision, r.cls)}${r.detail ? ` ${esc(r.detail)} ·` : ""} evaluated ${esc(r.whenFull)} · ${esc(r.unmetText)}` +
        `${r.reason ? ` · ${esc(r.reason)}` : ""}</div>${rowDetailHtml(r)}</div>` : `<div class="pui-sub" data-pui-dx-eval="NONE">${esc(m.none)}</div>`) +
      `<h4>Context at that moment</h4><div class="pui-kv pui-df-kv" data-pui-dx-context>${m.context.map(([k, v]) => `<span>${esc(k)}</span><b>${esc(v)}</b>`).join("")}</div></div>`;
  }
  // ACTIVITY › Decision history, built once: the two forms are never rebuilt (what was typed survives the 30 s refresh); the day block with its cycles, and the
  // explain answer, render into their own containers
  function decisionHistoryShellHtml(f) {
    const v = dfObj(f), tz = DX_ZONES.includes(v.tz) ? v.tz : "ET";
    const input = (name, label, max, ph, value, more) => `<label>${label} <input name="${name}" maxlength="${max}" placeholder="${ph}" spellcheck="false" value="${esc(value || "")}"${more || ""}></label>`;
    return `<div class="pui-dh"><div class="pui-dh-head"><h3>Decision history</h3><form class="pui-dx-form" data-pui-dh-day autocomplete="off">` +
      input("date", "Trading date", 10, "YYYY-MM-DD", "", ' required pattern="[0-9]{4}-[0-9]{2}-[0-9]{2}"') +
      `<button type="submit" class="pui-btn">Show day</button><button type="button" class="pui-btn" data-pui-dh-latest>Latest</button></form></div><div data-pui-dh-part="history"></div>` +
      `<details class="pui-fold" data-pui-dh-fold="explain"><summary data-pui-dh-summary="explain">Explain a ticker at a time</summary><form class="pui-dx-form" data-pui-dx-form autocomplete="off">` +
      input("symbol", "Ticker", 10, "MU", v.symbol) + input("date", "Date", 10, "YYYY-MM-DD", v.date) + input("time", "Time", 5, "HH:MM", v.time) +
      `<label>Zone <select name="tz">${DX_ZONES.map((z) => `<option value="${z}"${z === tz ? " selected" : ""}>${z}</option>`).join("")}</select></label><button type="submit" class="pui-btn">Explain</button></form>` +
      `<div data-pui-dh-part="answer"></div></details><div class="pui-sub">Times are New York (ET) with UTC. Persisted rows only, read-only: no broker call, nothing estimated.</div></div>`;
  }

  // ---------------------------------------------------------------- page wiring (browser only) ---------------------------------------
  const $ = (id) => document.getElementById(id);
  const q = (sel) => document.querySelector(sel);
  function legacyTab(name) { return q(`.tab-btn[data-tab="${name}"]`); }
  function activeLegacyTab() { const b = q(".tab-btn.active"); return b ? b.dataset.tab : null; }
  function exec() { return (window.PaperBot && window.PaperBot.state && window.PaperBot.state.data) || null; }
  function safety() { return (window.RiskControls && window.RiskControls.state && window.RiskControls.state.data) || null; }
  // risk controls panel (design 3.4): the Risk Controls status is the single source; no status at all reads as uncertain
  function rcStatus() { const rc = window.RiskControls; try { return rc && typeof rc.status === "function" ? rc.status() : null; } catch (e) { return null; } }
  function effView() { return effectiveSafety(safety(), rcStatus()); }
  function scriptsMissing() { return !window.TraderView || !window.RiskControls; }
  function pagePort() { return location.port || (location.protocol === "https:" ? "443" : "80"); }
  function visibleEl(el) { if (!el || !el.getClientRects || !el.getClientRects().length) return false; const cs = getComputedStyle(el); return cs.visibility !== "hidden" && cs.display !== "none"; }
  // presses are not lost (M8, review M-2): no re-render from pointerdown until pointerup, pointercancel, lostpointercapture or 1 s
  function holding() { return !!state.pressAt && Date.now() - state.pressAt < 1000; }
  function setHtml(el, html) { if (el.puiHtml !== html) { el.innerHTML = html; el.puiHtml = html; } }   // compared with what was generated, never with innerHTML
  function tvState() { const tv = window.TraderView; return (tv && tv.state) || null; }
  function activeSymbol() { const s = tvState(); return (s && s.active) || null; }
  function cardFor(sym) { const e = exec(); return sym && e && e.cards ? e.cards.find((c) => c.symbol === sym) || null : null; }
  function readDom() {
    const txt = (sel) => { const e = q(sel); return e ? e.textContent.trim() : null; };
    const ds = (sel) => { const e = q(sel); return e ? e.dataset.state || null : null; };
    const evRow = q("#tv-evidence table.tv-kv tr td:last-child");                       // the Strength row of the loaded evidence table
    const blockEl = [...document.querySelectorAll("#tv-setup .tv-dim")].find((e) => e.textContent.trim().startsWith("Not READY:"));
    return { stretch: txt('#tv-ppe [data-ppe="stretch"] .tv-ppe-val'), confidence: txt('#tv-ppe [data-ppe="confidence"] .tv-ppe-val'), demand: txt('#tv-demand [data-demand="score"] .tv-dem-val'),
             evidence: ds("#tv-evidence"), evidenceText: evRow ? evRow.textContent.trim() : null, setupState: ds("#tv-setup"), setupLabel: txt("#tv-setup [data-setup-state]"),
             setupReason: txt("#tv-setup .tv-set-reason div"), blockers: blockEl ? blockEl.textContent.replace("Not READY:", "").split("·").map((s) => s.trim()).filter(Boolean) : [],
             proposalState: ds("#tv-proposal") };
  }
  // the legacy buttons this shell delegates to (Risk Controls panel: pause / resume / stop / clear; Paper Bot panel: enable / disable)
  const LEGACY = { "auto-on": '#tv-bot [data-bot="enable"]', "auto-off": '#tv-bot [data-bot="disable"]', pause: '#tv-safety [data-safety="pause"]', resume: '#tv-safety [data-safety="resume"]',
                   stop: '#tv-safety [data-safety="stop"]', clear: '#tv-safety [data-safety="clear"]' };
  function legacyAvailable(kind) { const b = q(LEGACY[kind]); return !!b && !b.disabled; }
  function avail() { return { auto: legacyAvailable("auto-on") || legacyAvailable("auto-off"), pause: legacyAvailable("pause"), resume: legacyAvailable("resume"), stop: legacyAvailable("stop"), clear: legacyAvailable("clear") }; }
  function clickLegacy(kind, times) {
    // a two-click legacy button (Paper Auto enable, Clear Emergency Stop) is clicked twice in a row: the first click arms it, the second posts; an already-armed button needs one
    for (let i = 0; i < (times || 1); i++) { const b = q(LEGACY[kind]); if (!b || b.disabled) return i > 0; b.click(); }
    return true;
  }
  function readChips() { return [...document.querySelectorAll("#tv-status-line .tv-chip")].map((e) => ({ text: e.textContent.trim(), warn: e.classList.contains("warn"), bad: e.classList.contains("bad") })); }
  const collapsed = () => { try { return localStorage.getItem("pui.details") !== "open"; } catch (e) { return true; } };
  function setCollapsed(v) { try { localStorage.setItem("pui.details", v ? "closed" : "open"); } catch (e) { /* per-browser convenience only */ } document.body.classList.toggle("pui-collapsed", v); const b = $("pui-details-btn"); if (b) { b.textContent = v ? "View details ▸" : "Hide details ▾"; b.setAttribute("aria-expanded", v ? "false" : "true"); } placeBotActivity(); }

  function renderStatus() {
    const el = $("pui-status");
    if (!el || holding()) return;
    if (state.barConfirm && !state.barNoLegacy && Date.now() - state.barPressAt >= 2000 && !q(LEGACY.stop)) state.barNoLegacy = true;   // 2 s after a press: no legacy Stop
    const ev = effView();
    const bar = barModel({ scriptsMissing: scriptsMissing(), noLegacyStop: state.barNoLegacy, confirmHidden: state.barConfirmHidden, confirm: state.barConfirm, tabsDead: state.tabsDead, ao: aoBarInputs(),
                           rc: rcStatus(), port: pagePort(), killShown: !!(ev.kill_switch && ev.kill_switch.active === true) });
    const aoFocus = aoFocusSave(el);                                             // Task AO M2b (AO-8, FR-6): the focused control's key, kept across the rebuild
    setHtml(el, statusHtml(exec(), ev, { sysOpen: state.sysOpen, autoPending: state.autoPending, autoError: state.autoError, bar }));
    if (bar.confirm && !state.barConfirmChecked) {                                  // once, right after the confirmation renders: visibility, not only presence
      state.barConfirmChecked = true;
      if (!visibleEl(el.querySelector('[data-pui-confirm="stop-bar"]'))) { state.barConfirmHidden = true; renderStatus(); }
    }
    aoFocusAfter("status", el, aoFocus);                                         // Task AO M2b: Cancel when the confirmation opens, focus back after a rebuild
    aoModalClearance(el);                                                        // Task AO M2b (FR-7): the legacy detail modal starts below the bar
  }
  function renderCards() {
    const host = $("pui-cards");
    if (!host) return;
    const sym = activeSymbol();
    const card = cardFor(sym);
    let position = null;
    if (card && card.position_id && state.posData) position = (state.posData.positions || []).find((p) => p.position_id === card.position_id) || null;
    loadRegistry(); loadFrozen();
    aoRenderProposalLink();                                                      // Task AO M1 (D3): the Trade Review card's entry-intent line; no read
    if (state.whyOpen) loadTerminal(sym);                                        // the proposal's own blocker and the stored setup detail: on demand (Why? open), 10 s cache
    if (holding()) return;
    const aoFocus = aoFocusSave(host);                                           // Task AO M2b (AO-8, FR-6): the focused control's key, kept across the rebuild
    setHtml(host, cardsHtml({ exec: exec(), safety: effView(), rc: rcStatus(), notSent: state.notSent, card, position, dom: readDom(), symbol: sym, limits: state.limits, avail: avail(), confirm: state.confirm,
                                 whyOpen: state.whyOpen, riskOpen: state.riskOpen, posOpen: state.posOpen, autoPending: state.autoPending, autoError: state.autoError,
                                 registry: state.registry, terminal: (state.terminal[sym] || {}).data || null, frozen: state.frozen, techOpen: state.techOpen,
                                 account: (state.botAct && state.botAct.positions && state.botAct.positions.account) || state.acctPos || null,   // Stage 6.8
                                 unified: state.unified }));                                                                                   // Stage 6.9
    aoFocusAfter("cards", host, aoFocus);                                        // Task AO M2b: Cancel when a confirmation opens, focus back after a rebuild
  }
  // Stage 6.1.2 read-only loaders: the registry and the frozen controls once per page, the terminal state of the active ticker only while Why? is open
  // a failed read is read again at most once a minute (never a 2 s poll)
  const REREAD_MS = 60000;
  function loadRegistry() {
    if (state.registry || state.registryBusy || (state.registryFailedAt && Date.now() - state.registryFailedAt < REREAD_MS)) return;
    state.registryBusy = true;
    getJson("/api/strategy-registry").then((r) => { state.registry = r; state.registryFailedAt = null; }).catch(() => { state.registry = null; state.registryFailedAt = Date.now(); }).finally(() => { state.registryBusy = false; });
  }
  function loadFrozen() {
    if (state.frozen || state.frozenBusy || (state.frozenFailedAt && Date.now() - state.frozenFailedAt < REREAD_MS)) return;
    state.frozenBusy = true;
    getJson("/api/forward-validation/frozen-controls").then((r) => { state.frozen = (r && r.controls) || null; state.frozenFailedAt = state.frozen ? null : Date.now(); }).catch(() => { state.frozen = null; state.frozenFailedAt = Date.now(); }).finally(() => { state.frozenBusy = false; });
  }
  function loadTerminal(sym) {
    const t = state.terminal[sym];
    if (!sym || state.terminalBusy || (t && Date.now() - t.at < 10000)) return;
    state.terminalBusy = true;
    getJson(`/api/terminal/state/${encodeURIComponent(sym)}?candles=0`).then((d) => { state.terminal[sym] = { at: Date.now(), data: d }; renderCards(); }).catch(() => { state.terminal[sym] = { at: Date.now(), data: null }; }).finally(() => { state.terminalBusy = false; });
  }
  function strategyName() { const s = ((state.registry && state.registry.strategies) || []).find((x) => x.implemented && x.active); return s ? s.display_name : null; }
  function viewProposal() { setCollapsed(false); const el = q("#tv-proposal"); if (el && el.scrollIntoView) el.scrollIntoView({ block: "nearest" }); }   // the Stage 5.9 review panel; nothing is submitted
  function renderChart(forced) {
    if (forced !== undefined) state.chartForced = forced;                     // harness / tests: force one empty state (null restores the live one)
    const wrap = q("#tv-body .tv-chart-wrap");
    if (!wrap) return null;
    const tv = tvState();
    const now = Date.now();
    if (tv && tv.pending && tv.pending.candles && !(tv.candles > 0)) { if (!state.pendingSince) state.pendingSince = now; } else state.pendingSince = null;
    const market = (exec() && exec().scheduler && exec().scheduler.market) || {};
    const m = state.chartForced || chartModel(tv, market.regular_session, (q("#tv-mode") || {}).textContent, now);
    let el = $("pui-chart-empty");
    const html = chartEmptyHtml(m);
    if (!el) { el = document.createElement("div"); el.id = "pui-chart-empty"; wrap.appendChild(el); }
    if (el.innerHTML !== html) el.innerHTML = html;
    document.body.classList.toggle("pui-chart-empty", !!html);
    state.chartKind = m.kind;
    return m;
  }
  function renderDiag() {
    const center = q("#tv-body .tv-center");
    if (!center) return;
    let el = $("pui-diag");
    if (!el) { el = document.createElement("div"); el.id = "pui-diag"; const line = $("tv-status-line"); if (line) line.insertAdjacentElement("afterend", el); else center.appendChild(el); }
    const html = diagHtml(diagModel(readChips()), state.diagOpen);
    if (el.innerHTML !== html) el.innerHTML = html;
    renderEngine();                                                                                      // Stage 6.10D: the engine fold sits under the diagnostics line
  }
  function ensureTradeCards() {
    const grid = q("#tv-body .tv-grid");
    if (!grid || $("pui-cards")) return !!$("pui-cards");
    const cards = document.createElement("div");
    cards.id = "pui-cards";
    cards.className = "pui-cards";
    grid.insertAdjacentElement("beforebegin", cards);
    cards.addEventListener("click", onAction);
    setCollapsed(collapsed());
    return true;
  }
  function openConfirm(kind) {
    state.confirm = kind;
    clearTimeout(state.confirmTimer);
    state.confirmTimer = setTimeout(() => { if (state.confirm === kind) { state.confirm = null; renderCards(); } }, CONFIRM_MS);
    renderCards();
  }
  function closeConfirm() { state.confirm = null; clearTimeout(state.confirmTimer); state.confirmTimer = null; }
  function legacyBotError() { const e = q("#tv-bot [data-bot-error]"); return (e && e.textContent.trim()) || (window.PaperBot && window.PaperBot.state && window.PaperBot.state.error) || ""; }
  function observeBot() {
    // the legacy panel renders its failure text only until its own refresh succeeds (tens of ms): a MutationObserver catches it the moment it appears
    const bot = $("tv-bot");
    if (!bot || state.botObserver) return;
    state.botObserver = new MutationObserver(() => { const err = legacyBotError(); if (err && state.autoPending) state.autoPending.error = err; });
    state.botObserver.observe(bot, { childList: true, subtree: true });
  }
  function runAutoAction(kind, clicks) {
    // kind: "enable" | "disable". The legacy button does the POST; the shell only waits for it and then re-reads the authoritative status (never assumes success)
    observeBot();
    const pb = window.PaperBot;
    if (!pb || !clickLegacy(kind === "enable" ? "auto-on" : "auto-off", clicks)) return;
    state.autoError = null;
    state.autoPending = { kind, since: Date.now(), error: "" };
    clearInterval(state.autoWatch);
    renderStatus(); renderCards();
    state.autoWatch = setInterval(async () => {
      const p = state.autoPending;
      if (!p) { clearInterval(state.autoWatch); return; }
      const err = legacyBotError();
      if (err) p.error = err;
      if (pb.state.busy && Date.now() - p.since < AUTO_TIMEOUT_MS) return;             // the legacy POST is still in flight
      const sp = G.StopPriority;                                                       // J-04 (review M-4): while this tab preempts its reads for an Emergency Stop, wait; the status read would be aborted
      if (sp && typeof sp.preempting === "function" && sp.preempting() && Date.now() - p.since < AUTO_TIMEOUT_MS + 30000) return;
      clearInterval(state.autoWatch); state.autoWatch = null;
      let data = null;
      try { data = await pb.refresh(); } catch (e) { data = null; }                    // the one authoritative read: GET /api/execution/status
      if (state.autoPending !== p) return;
      state.autoPending = null;
      const mode = !pb.state.error && data && data.mode;                               // J-04: a failed read returns the old data; that is no evidence about the mode
      if (!mode) state.autoError = pb.state.error || `Paper bot status unavailable (no status after ${kind})`;
      else if (kind === "enable" && mode !== "PAPER_AUTO") state.autoError = p.error || "Enable Paper Auto failed (the mode did not change)";
      else if (kind === "disable" && mode !== "MONITOR_ONLY") state.autoError = p.error || "Stop New Trades failed (the mode did not change)";
      else state.autoError = null;
      renderStatus(); renderCards();
    }, 150);
  }
  function refreshSoon() { setTimeout(() => { renderStatus(); renderCards(); }, 50); setTimeout(() => { renderStatus(); renderCards(); }, 400); setTimeout(() => { renderStatus(); renderCards(); }, 1500); }
  function onAction(e) {
    const b = e.target.closest("[data-pui]");
    if (!b || b.disabled) return;
    const k = b.dataset.pui;
    if (k.startsWith("fold:")) { e.preventDefault(); const key = k.slice(5); if (key === "why") state.whyOpen = !state.whyOpen; if (key === "risk") state.riskOpen = !state.riskOpen; if (key === "pos") state.posOpen = !state.posOpen; if (key === "tech") state.techOpen = !state.techOpen; renderCards(); return; }
    if (k.startsWith("go:")) { go(k.slice(3)); return; }                                                     // the focus strip: open POSITIONS / TRADE
    if (k === "proposal") { viewProposal(); return; }                                                        // READY: the review proposal (Trade Review panel), never an order
    if (k === "diag") { e.preventDefault(); state.diagOpen = !state.diagOpen; renderDiag(); return; }
    if (k === "system") { state.sysOpen = !state.sysOpen; renderStatus(); return; }
    // explanations first: Enable Paper Auto, Emergency Stop and Clear Emergency Stop open a confirmation panel; nothing is clicked or posted yet
    if (k === "auto-on" || k === "stop" || k === "clear") { if (k === "auto-on") state.autoError = null; openConfirm(k); return; }
    if (k === "cancel") { closeConfirm(); renderCards(); return; }
    // the confirmed actions delegate to the existing Risk Controls / Paper Bot buttons: identical POSTs, identical persisted semantics
    if (k === "auto-on-confirm") { closeConfirm(); const armed = /^confirm/i.test(((q(LEGACY["auto-on"]) || {}).textContent || "").trim()); runAutoAction("enable", armed ? 1 : 2); return; }
    // design 3.4: the click's own result is read; nothing claims an action that was never sent
    if (k === "stop-confirm") { closeConfirm(); state.notSent = clickLegacy("stop", 1) ? null : "stop"; refreshSoon(); return; }
    if (k === "clear-confirm") { closeConfirm(); const armed = /^confirm/i.test(((q(LEGACY.clear) || {}).textContent || "").trim()); state.notSent = clickLegacy("clear", armed ? 1 : 2) ? null : "clear"; refreshSoon(); return; }
    if (k === "auto-off") { closeConfirm(); runAutoAction("disable", 1); return; }
    if (k === "pause" || k === "resume") { closeConfirm(); state.notSent = clickLegacy(k, 1) ? null : k; refreshSoon(); return; }
    // the status bar's Emergency Stop (B-2): open the Trader View (its listener boots the panel), confirm in the bar, then click the legacy Stop
    if (k === "stop-bar") { openBarConfirm(); return; }
    if (k === "stop-bar-cancel") { closeBarConfirm(); renderStatus(); return; }
    if (k === "stop-bar-confirm") { closeBarConfirm(); const sent = clickLegacy("stop", 1); state.notSent = sent ? null : "stop"; if (!sent) state.barNoLegacy = true; refreshSoon(); renderStatus(); }
  }

  async function getJson(path) { const r = await fetch(path); const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.message || `HTTP ${r.status}`); return j; }
  async function loadPositions() {
    try { state.posData = await getJson("/api/execution/positions?limit=100"); if (window.PaperBot) await window.PaperBot.refresh(); state.error = null; }   // open and closed: the lifecycle view
    catch (e) { state.error = `Positions unavailable (${e.message}).`; }
    try { state.acctPos = await getJson("/api/account-refresh/positions"); state.acctPosError = null; }   // Stage 6.8: the account's positions (0 broker calls)
    catch (e) { state.acctPos = null; state.acctPosError = e.message; }
    loadRegistry(); loadFrozen();
    renderPositions();
    loadUnified(true).then(() => renderPositions());                                                    // Stage 6.9: Robinhood READ ONLY + unified exposure, never delaying PAPER
  }
  function renderPositions() {
    const host = $("pui-positions");
    if (!host) return;
    const positions = (state.posData && state.posData.positions) || [];
    const rows = positionCards(exec(), positions, state.posData && state.posData.events, strategyName());
    const closed = positions.filter((p) => p.state === "CLOSED").length;
    const aoFocus = aoFocusSave(host);                                           // Task AO M2b (AO-8): the focused control's key, kept across the 30 s rebuild
    host.innerHTML = `<h2>Positions</h2>` + (state.error ? `<div class="pui-bad">${esc(state.error)}</div>` : "") + positionsHtml(rows) + `<div class="pui-group-label" data-pui-group="PAPER">PAPER — ALPACA</div>` + accountPositionsHtml(state.acctPos, state.acctPosError) +
      robinhoodHtml(state.unified, state.unifiedError) + unifiedHtml(state.unified, state.unifiedError) + `<div id="pui-pos-detail"></div>` +
      `<details class="pui-fold" data-pui-closed-fold><summary>Closed paper trades (${closed})</summary>${closedHtml(positions, strategyName(), state.limits)}</details>`;
    aoRestoreFolds(host);                                                        // Task AO M2a (AO-1): a fold the user opened stays open across the 30 s rebuild
    aoFocusAfter("positions", host, aoFocus);                                    // Task AO M2b: focus back on the same control if the rebuild dropped it
    if (state.posDetails) renderPositionDetails(state.posDetails);
  }
  async function openPosition(symbol, positionId) {
    const e = exec();
    const card = cardFor(symbol);
    const p = state.posData ? (state.posData.positions || []).find((x) => x.position_id === positionId) : null;
    let setup = null, demand = null, evidence = null, intents = [];
    try { const st = await getJson(`/api/terminal/state/${encodeURIComponent(symbol)}?candles=0`); setup = st.setup && st.setup.state_label; demand = st.demand && st.demand.score != null ? String(st.demand.score) : "—"; evidence = st.evidence && st.evidence.status === "LOADED" ? (st.evidence.strength || "stored") : "none stored"; } catch (err) { /* summary stays partial */ }
    try { intents = (await getJson(`/api/execution/intents?symbol=${encodeURIComponent(symbol)}&limit=20`)).intents || []; } catch (err) { /* summary stays partial */ }
    const sv = effView();
    state.posDetails = { symbol, agent: agentModel(card, null, null, null).label, setup: setup || "—", demand, evidence, exit: p ? (p.exit_reason ? `${words(p.exit_reason)} · cycle ${p.exit_cycle}` : `monitored · ${words(p.state)}`) : "—",
                         risk: sv.uncertain ? "Status uncertain" : safetyLabel(sv), state: p ? p.state : (card && card.state) || "—", invalidation: p ? p.invalidation_price : (card && card.details && card.details.invalidation_price) || null,
                         events: (card && card.details && card.details.events) || (state.posData && (state.posData.events || []).filter((ev) => ev.position_id === positionId)) || [], intents };
    renderPositionDetails(state.posDetails);
    if (e) renderPositions();
  }
  function renderPositionDetails(d) { const host = $("pui-pos-detail"); if (host) host.innerHTML = positionDetailsHtml(d); }

  async function loadActivity() {
    loadDecisionHistory();                                                       // Stage 6.10C: ACTIVITY › Decision history (its own section and read; not awaited here)
    const get = (p) => getJson(p).catch(() => ({}));
    const [tr, pr, ex, po, se, fi, fv, fve] = await Promise.all([get("/api/setups/events?limit=100"), get("/api/proposals/history?limit=50"), get("/api/execution/intents?limit=100"),
                                                                get("/api/execution/positions?limit=100"), get("/api/execution-safety/events?limit=50"), get("/api/execution/findings?limit=50"),
                                                                get("/api/forward-validation"), get("/api/forward-validation/events?limit=50")]);
    state.actData = { src: { transitions: tr.transitions || [], proposals: pr.proposals || [], intents: ex.intents || [], positions: po.positions || [], position_events: po.events || [],
                             safety_events: se.events || [], findings: fi.findings || [], fv_events: fve.events || [] }, fv: fv && fv.sessions ? fv : null };
    renderActivity();
  }
  function renderActivity() {
    const host = $("pui-activity");
    if (!host || !state.actData) return;
    const today = (exec() && exec().scheduler && exec().scheduler.market && exec().scheduler.market.session_date) || new Date().toISOString().slice(0, 10);
    const legacy = $("pui-legacy-alerts");                                       // held before the rebuild: on a re-render it sits in the old fold, which the rebuild detaches
    const aoFocus = aoFocusSave(host);                                           // Task AO M2b (AO-8): the focused control's key, kept across the rebuild
    host.innerHTML = activityHtml(state.actData.src, exec(), state.actData.fv, today, { safety: effView(), filter: state.filter });
    const fold = host.querySelector("[data-pui-alerts-fold]");
    if (fold && legacy) fold.appendChild(legacy);
    aoRestoreFolds(host);                                                        // Task AO M2a (AO-1): a fold the user opened stays open across the 30 s rebuild
    aoFocusAfter("activity", host, aoFocus);                                     // Task AO M2b: focus back on the same control if the rebuild dropped it
  }

  function labViews() { return [...document.querySelectorAll("#sl-subnav [data-sfv]")].map((b) => ({ view: b.dataset.sfv, label: b.textContent.trim() })).filter((v) => v.view && v.label); }
  function renderMore() {
    const host = $("pui-more");
    if (!host) return;
    const body = $("pui-more-body");
    const keep = body ? body.innerHTML : "";
    host.innerHTML = moreHtml(moreGroups(labViews()), state.moreOpen);
    if (keep) $("pui-more-body").innerHTML = keep;
  }
  function onMoreClick(e) {
    const lab = e.target.closest("[data-pui-lab]");
    if (lab) { renderLab(lab.dataset.puiLab === "back" ? null : lab.dataset.puiLab); return; }
    const g = e.target.closest("[data-pui-go]");
    if (g) { go(g.dataset.puiGo); return; }
    const b = e.target.closest("[data-pui-more]");
    if (!b || b.tagName === "A") return;
    const [kind, name, lab2] = b.dataset.puiMore.split(":");
    if (kind === "tab") { openLegacy(name); if (lab2) setTimeout(() => { const v = q(`#sl-subnav [data-sfv="${lab2}"]`); if (v) v.click(); }, 300); return; }
    if (kind === "action") openMoreAction(name);
  }
  // a MORE target from a legacy deep link: open the group (and the Strategy Lab / Diagnostics panel) the old tab maps to
  function openMore(target) {
    const groupOf = { lab: "research", research: "research", system: "system", diagnostics: "system", settings: "settings" };
    if (groupOf[target]) state.moreOpen[groupOf[target]] = true;
    if (target === "diagnostics") state.moreOpen.diagnostics = true;
    renderMore();
    if (target === "lab") renderLab(null);
  }
  const kv = (rows) => `<div class="pui-kv">${rows.map(([k, v]) => `<span>${esc(k)}</span><b>${esc(v == null || v === "" ? "—" : v)}</b>`).join("")}</div>`;
  function openMoreAction(name) {
    const body = $("pui-more-body");
    if (!body) return;
    state.moreAction = name;
    const fail = (what, err) => { body.innerHTML = `<div class="pui-bad">${esc(what)} unavailable (${esc(err.message)}).</div>`; };
    if (name === "settings") { const p = q("#tab-settings .unavailable-panel"); if (p) p.classList.toggle("pui-shown"); return; }
    if (name === "lab") { renderLab(null); return; }
    if (name === "health") {                                                                        // Broker Connection: the read-only account refresh + the executor's environment proof
      getJson("/api/account-refresh").then((a) => { const x = exec() || {}; const env = x.environment || {};
        body.innerHTML = `<h3>Broker Connection</h3><p class="pui-sub">Alpaca PAPER account, read only here. Robinhood holdings are read only (MORE › System › Diagnostics › Portfolio).</p>` +
          kv([["Account refresh", a.label || a.status], ["Last success", a.last_success_at], ["Consecutive failures", a.consecutive_failures], ["Refresh loop", a.loop && a.loop.running ? "running" : "off"],
              ["Paper environment", env.label || (env.paper ? "PAPER" : "—")], ["Simulated broker", env.simulated ? "yes" : env.paper ? "no" : "—"], ["Account", env.account_number_masked], ["Execution mode", x.mode],
              ["Reconciliation", x.reconciliation_healthy == null ? "—" : x.reconciliation_healthy ? "healthy" : "needs a look"], ["Last executor cycle", x.last_cycle_at]]) + `<div data-pui-health></div>`; }).catch((err) => fail("Broker connection", err));
      return;
    }
    if (name === "data") {                                                                          // Data Sources: the Trader View feed and the diagnostics chips, read from the page
      const d = diagModel(readChips());
      body.innerHTML = `<h3>Data Sources</h3>` + kv([["Market data", (q("#tv-mode") || {}).textContent || "—"], ["Stream", (q("#tv-conn") || {}).textContent || "—"], ["Summary", d.summary || "—"]]) +
        (d.items.length ? `<ul class="pui-sub">${d.items.map((i) => `<li class="${esc(i.level)}">${esc(i.text)}</li>`).join("")}</ul>` : `<div class="pui-sub">Open TRADE once to read the data-source chips.</div>`);
      return;
    }
    if (name === "logs") {                                                                          // Logs: the persisted executor cycle records (10 newest) and the scheduler's last error
      getJson("/api/execution").then((o) => { const runs = o.runs || []; const s = o.scheduler || {};
        body.innerHTML = `<h3>Logs</h3><p class="pui-sub">The persisted executor cycle records (newest ${runs.length}); file logs are written by the Windows runner under logs/ (README › Running without VS Code).</p>` +
          kv([["Scheduler", s.running ? "running" : "off"], ["Last error", s.last_error], ["Last result", s.last_result && s.last_result.result]]) +
          (runs.length ? `<ul class="pui-sub pui-runs" data-pui-runs>${runs.map((r) => `<li>${esc(hm(r.started_at))} · ${esc(r.trigger || "")} · ${esc(r.mode || "")} · ${esc(r.result || "")}${r.error ? ` · ${esc(r.error)}` : ""}</li>`).join("")}</ul>` : `<div class="pui-sub" data-pui-runs>No executor cycle recorded yet.</div>`); }).catch((err) => fail("Logs", err));
      return;
    }
    if (name === "risk") {                                                                          // Risk: the frozen risk constants (read only) and the gate's current state
      getJson("/api/forward-validation/frozen-controls").then((f) => { const c = f.controls || {}; const sv = effView(); const lim = state.limits || {};
        body.innerHTML = `<h3>Risk</h3><p class="pui-sub">Frozen Stage 6.1 controls (hash ${esc(String(f.hash || "").slice(0, 12))}…). Configured server-side (config.py / .env); the controls live on TRADE › Risk card.</p>` +
          kv([["Risk per entry", c.risk_fraction != null ? `${c.risk_fraction} of equity` : null], ["Max position", c.max_position_pct != null ? `${c.max_position_pct} % of equity` : null], ["Max daily loss", c.max_daily_loss_pct != null ? `${c.max_daily_loss_pct} %` : null],
              ["Max open positions", c.max_open_positions != null ? c.max_open_positions : lim.max_open_positions], ["Max hold", c.max_hold_sessions != null ? `${c.max_hold_sessions} sessions` : null], ["Near-close cutoff", c.near_close_minutes != null ? `${c.near_close_minutes} min` : null],
              ["Order", c.order_type && c.time_in_force ? `${c.order_type} / ${c.time_in_force} · ${c.side}` : null], ["Leverage / shorts", c.leverage ? `${c.leverage} / ${c.shorts}` : null],
              ["Gate now", sv.uncertain ? uncText(sv) : `${safetyLabel(sv)}${sv.reason_text ? ` · ${sv.reason_text}` : ""}`]]) + `<div data-pui-health></div>`; }).catch((err) => fail("Risk settings", err));
      return;
    }
    if (name === "automation") {                                                                    // Automation: Paper Auto and the background loops, read only; the controls stay on TRADE
      getJson("/api/account-refresh").then((a) => { const x = exec() || {}; const s = x.scheduler || {}; const sv = effView();
        body.innerHTML = `<h3>Automation</h3><p class="pui-sub">Paper Auto, Pause New Trades and Emergency Stop are on TRADE › Risk card. Paper Auto ON is not trading allowed: the gate decides separately.</p>` +
          kv([["Paper Auto", x.mode === "PAPER_AUTO" ? "ON" : x.mode === "MONITOR_ONLY" ? "OFF" : "—"], ["Trading", automationTrading(sv)],
              ["Executor loop", s.enabled === false ? "disabled" : s.running ? `running · ${s.interval_s || "—"} s` : "off"], ["Account refresh loop", a.loop && a.loop.running ? "running" : "off"], ["Last cycle", x.last_cycle_at], ["Mode changed", x.mode_changed_at ? `${hm(x.mode_changed_at)} by ${x.mode_changed_by || "—"}` : null]]) + `<div data-pui-health></div>`; }).catch((err) => fail("Automation", err));
      return;
    }
    if (name === "notifications") {                                                                 // Notifications: in-app setup alerts (ACTIVITY) and the Daily Brief delivery workspace
      const brief = labViews().find((v) => v.view === "brief");
      body.innerHTML = `<h3>Notifications</h3>` + kv([["Setup alerts", "in-app toasts + the ACTIVITY timeline (persisted)"], ["Daily Brief delivery", brief ? "Strategy Lab › Daily Brief" : "open MORE › Research › Backtests once to load the workspace"]]) +
        (brief ? `<div class="pui-more-group pui-tools"><button type="button" data-pui-more="tab:strategy:brief">Open Daily Brief delivery</button></div>` : "");
    }
  }
  // the Strategy Lab panel: GET /api/strategy-registry (list) and GET /api/strategy-registry/{id} (detail); every number is the backend's, nothing is posted
  async function renderLab(detailId) {
    const body = $("pui-more-body");
    if (!body) return;
    state.moreAction = "lab";
    body.innerHTML = `<div class="pui-lab" data-pui-lab-panel><h3>Strategy Lab</h3><div class="pui-sub">Loading the strategy registry…</div></div>`;
    try { if (!state.registry) state.registry = await getJson("/api/strategy-registry"); state.labError = null; } catch (e) { state.labError = `Strategy registry unavailable (${e.message}).`; }
    if (detailId && state.registry) { try { state.labDetail = await getJson(`/api/strategy-registry/${encodeURIComponent(detailId)}`); } catch (e) { state.labDetail = null; state.labError = `Strategy detail unavailable (${e.message}).`; } }
    else state.labDetail = null;
    if (state.moreAction !== "lab") return;
    body.innerHTML = state.labDetail ? strategyDetailHtml(state.labDetail, labViews()) : registryHtml(state.registry, labViews(), state.labError);
  }

  function openLegacy(tab) { const b = legacyTab(tab); if (b) b.click(); }
  function openBarConfirm() {
    openLegacy("trader");                                                      // trader_view.js's own click listener runs boot(), which mounts the Risk Controls panel
    state.tabsDead = activeLegacyTab() !== "trader";                            // app.js switches tabs synchronously: a tab that did not switch means app.js is gone
    state.barConfirm = true; state.barPressAt = Date.now(); state.barNoLegacy = false; state.barConfirmHidden = false; state.barConfirmChecked = false;
    clearTimeout(state.barTimer); state.barTimer = setTimeout(() => { if (state.barConfirm) { state.barConfirm = false; renderStatus(); } }, CONFIRM_MS);
    setTimeout(renderStatus, 2050);                                             // 2 s after a press, a missing legacy Stop shows the banner
    renderStatus();
  }
  function closeBarConfirm() { state.barConfirm = false; clearTimeout(state.barTimer); state.barTimer = null; }
  function go(section, aoHow) {
    const nav = NAV.find((n) => n.id === section) || NAV[0];
    const aoPrev = state.section;                                                // Task AO M2a (AO-1): null before the first navigation
    state.section = nav.id;
    aoPushHash(nav.id, aoHow, aoPrev);                                           // Task AO M2a (AO-1): a user's move adds a history entry first (the title below lands on it)
    openLegacy(nav.host);
    state.tabsDead = activeLegacyTab() !== nav.host;                             // review N-M1: a flag set here and at the bar's press, never a per-tick comparison
    syncNav();
    // the bookmarkable hash follows the section the user opens (a foreign hash such as #daily-brief is left alone at load time: mount() never calls go() for it)
    try { if (G.history && G.history.replaceState) G.history.replaceState(null, "", `#${nav.id}`); } catch (e) { /* display only */ }
    if (nav.id === "positions") loadPositions();
    if (nav.id === "activity") loadActivity();
    if (nav.id === "more") renderMore();
    if (nav.id === "trade" && ensureTradeCards()) { renderCards(); renderChart(); renderDiag(); }
  }
  function openRoute(route) {
    if (!route) return false;
    if (route.filter) state.filter = route.filter;
    go(route.section, "replace");                                                // Task AO M2a (AO-1): deep links, typed hashes and Back / Forward rewrite the entry
    if (route.more) openMore(route.more);
    return true;
  }
  function syncNav() {
    const tab = activeLegacyTab();
    const section = HOST_OF[tab] || (tab ? "more" : state.section);
    state.legacyTab = tab;
    document.querySelectorAll("#pui-nav [data-pui-nav]").forEach((b) => b.classList.toggle("active", b.dataset.puiNav === section));
    const crumb = $("pui-crumb");
    if (crumb) {
      const legacyName = tab && !HOST_OF[tab] ? (legacyTab(tab) || {}).textContent : "";
      crumb.innerHTML = legacyName ? `${esc(legacyName.trim())} · <button type="button" data-pui-back>Back to MORE</button>` : "";
    }
    document.body.dataset.puiSection = section;
    aoSyncNav(section);                                                          // Task AO M2a (AO-1): the document title follows the section shown
  }

  function tick() {
    try { renderStatus(); } catch (e) { state.statusError = String((e && e.message) || e); }   // the status bar first (design 3.4); its failure never stops the cards below
    observeBot();
    aoTick();                                                                    // Task AO M2a: never throws; memory reads (Paper Bot read times, the title's ticker), then P1's chart step, which can reach the chart's one history read (aoChartTick)
    if (activeLegacyTab() === "trader") { if (ensureTradeCards()) { renderCards(); renderChart(); renderDiag(); } if (ensureBotActivity()) loadBotActivity(); loadUnified(); if (ensureDecision()) loadDecision(); }   // + Stage 6.10C
  }
  // Stage 6.9: GET /api/unified-portfolio (Robinhood is read at most once per ROBINHOOD_PORTFOLIO_TTL_SECONDS on the server) - every 30 s on TRADE, on demand on POSITIONS
  async function loadUnified(force) {
    if (state.unifiedBusy || (!force && state.unifiedReadAt && Date.now() - state.unifiedReadAt < 30000)) return;
    state.unifiedBusy = true; state.unifiedReadAt = Date.now();
    try { state.unified = await getJson("/api/unified-portfolio"); state.unifiedError = null; }
    catch (e) { state.unified = null; state.unifiedError = e.message; }                                // a failed read never keeps an old "Loaded" on screen
    finally { state.unifiedBusy = false; }
  }
  // Stage 6.8 TRADE › Bot Activity: GET /api/execution/activity every 10 s (every 2 s while the worker reports a cycle in progress); never a broker call
  function ensureBotActivity() {
    if ($("pui-bot-activity")) return true;
    const cards = $("pui-cards");
    if (!cards) return false;
    const el = document.createElement("section"); el.id = "pui-bot-activity"; el.className = "pui-section pui-bot-host";
    el.addEventListener("toggle", (e) => { const d = e.target; if (d && d.dataset && d.dataset.puiBotFold) state.botOpen[d.dataset.puiBotFold] = d.open; }, true);
    cards.insertAdjacentElement("afterend", el);
    placeBotActivity();
    renderBotActivity();
    return true;
  }
  // where the panel lives: the default layout already scrolls (tall cards), so it sits below the TRADE cards; View details is the Stage 5.5 layout
  // that fits the window (.tv-grid = 100vh - 240px), so it moves INTO the detail column, before the sticky Actions panel: it scrolls inside the
  // column and never adds page height, moves Risk Controls / PPE / Actions, or pushes the search out of view. Nothing in it is hidden.
  function placeBotActivity() {
    const el = $("pui-bot-activity");
    if (!el) return;
    const right = q("#tv-body .tv-right"), cards = $("pui-cards"), inColumn = !collapsed() && !!right;
    if (inColumn) {
      const last = right.querySelector(":scope > .tv-panel-last");
      if (el.parentElement !== right || el.nextElementSibling !== last) right.insertBefore(el, last);
    } else if (cards && el.previousElementSibling !== cards) cards.insertAdjacentElement("afterend", el);
    el.classList.toggle("pui-bot-in-column", inColumn);
    placeDecision();                                                             // Stage 6.10C: Decision Flow follows it in the default layout
  }
  function loadBotActivity(force) {
    const a = state.botAct, every = a && a.worker && a.worker.state === "RUNNING" ? 2000 : 10000;
    if (state.botBusy || (!force && state.botReadAt && Date.now() - state.botReadAt < every)) return;
    state.botBusy = true; state.botReadAt = Date.now();
    getJson("/api/execution/activity").then((d) => { state.botAct = d; state.botConn = { okAt: Date.now(), okAtIso: new Date().toISOString(), error: null }; })
      .catch((e) => { state.botConn = Object.assign({}, state.botConn, { error: e.message || "error" }); })
      .finally(() => { state.botBusy = false; renderBotActivity(); });
  }
  function renderBotActivity() {
    const el = $("pui-bot-activity");
    if (!el) return;
    const html = botActivityHtml(botActivityModel(state.botAct, state.botConn), state.botOpen);
    if (el.innerHTML !== html) el.innerHTML = html;
  }

  // Stage 6.10C TRADE › Decision Flow: GET /api/decision-flow every 15 s while TRADE is shown (self-throttled from tick(); a read-only projection, 0 broker
  // calls). It sits right after Bot Activity in the default layout and is hidden in View details (product_ui.css), so the Stage 5.5 layout gains no height.
  const DF_EVERY_MS = 15000;
  function ensureDecision() {
    if ($("pui-decision")) return true;
    if (!$("pui-bot-activity") || !$("pui-cards")) return false;
    const el = document.createElement("section"); el.id = "pui-decision"; el.className = "pui-section pui-df-host";
    el.addEventListener("toggle", (e) => { const d = e.target; if (d && d.dataset && d.dataset.puiDfFold) state.dfOpen[d.dataset.puiDfFold] = d.open; }, true);
    el.addEventListener("click", (e) => { const b = e.target.closest("[data-pui-df-row]"); if (b) { const k = b.dataset.puiDfRow; state.dfRows[k] = !state.dfRows[k]; renderDecision(); } });
    placeDecision(el);
    renderDecision();
    return true;
  }
  // after Bot Activity while both share the TRADE column; in View details (Bot Activity in the detail column) after the cards, where the CSS hides it: the
  // pinned order '#pui-cards + #pui-bot-activity' and the column's '#pui-bot-activity + .tv-panel-last' are never broken
  function placeDecision(node) {
    const el = node || $("pui-decision"), bot = $("pui-bot-activity"), cards = $("pui-cards");
    if (!el || !cards) return;
    const after = bot && bot.parentElement === cards.parentElement ? bot : cards;
    if (!el.parentElement || el.previousElementSibling !== after) after.insertAdjacentElement("afterend", el);
  }
  function loadDecision(force) {
    if (state.dfBusy || (!force && state.dfReadAt && Date.now() - state.dfReadAt < DF_EVERY_MS)) return;
    state.dfBusy = true; state.dfReadAt = Date.now();
    getJson("/api/decision-flow").then((d) => { state.df = d; state.dfConn = { okAtIso: new Date().toISOString(), error: null }; })
      .catch((e) => { state.dfConn = Object.assign({}, state.dfConn, { error: (e && e.message) || "error" }); })
      .finally(() => { state.dfBusy = false; renderDecision(); });
  }
  function renderDecision() {
    const el = $("pui-decision");
    if (!el) return;
    let html;
    try { html = decisionFlowHtml(decisionFlowModel(state.dfForced || state.df, state.dfForced ? null : state.dfConn), state.dfOpen, state.dfRows); }
    catch (e) { html = `<div class="pui-df" data-pui-df="DISPLAY_FAILED"><b>Decision Flow</b> · <span class="pui-bad">could not be displayed (${esc(e && e.message)}).</span></div>`; }
    if (state.dfHtml !== html || !el.firstChild) { el.innerHTML = html; state.dfHtml = html; }
  }
  // Stage 6.10C ACTIVITY › Decision history: a sibling after the Activity panel (its 30 s rebuild never touches it), read when ACTIVITY opens and with the
  // 30 s Activity refresh (loadActivity); a cycle is reconstructed on a click, the explain answer read on the form's submit. GET only, every read caught.
  function ensureDecisionHistory() {
    if ($("pui-dhist")) return true;
    const act = $("pui-activity");
    if (!act) return false;
    const el = document.createElement("section"); el.id = "pui-dhist"; el.className = "pui-section pui-dh-host";
    el.innerHTML = decisionHistoryShellHtml(state.dxForm);
    el.addEventListener("toggle", (e) => { const d = e.target; if (d && d.dataset && d.dataset.puiDhFold) state.dhOpen[d.dataset.puiDhFold] = d.open; }, true);
    el.addEventListener("click", onDecisionHistoryClick);
    el.addEventListener("submit", onDecisionHistorySubmit);
    act.insertAdjacentElement("afterend", el);
    renderDecisionHistory(); renderExplain();
    return true;
  }
  function loadDecisionHistory() {
    if (!ensureDecisionHistory() || state.dhBusy) return;
    state.dhBusy = true;
    const date = state.dhDate;
    getJson("/api/decision-flow/history" + (date ? "?date=" + encodeURIComponent(date) : "")).then((d) => { state.dh = d; state.dhError = null; })
      .catch((e) => { state.dhError = (e && e.message) || "error"; })
      .finally(() => { state.dhBusy = false; renderDecisionHistory(); if (state.dhDate !== date) loadDecisionHistory(); });   // a day asked for meanwhile is read next
  }
  function loadDecisionCycle(at) {
    if (!at) return;
    state.dhCycle = { at, busy: true }; state.dhRows = {};
    renderDecisionHistory();
    getJson("/api/decision-flow/cycle" + "?at=" + encodeURIComponent(at)).then((d) => { if (state.dhCycle && state.dhCycle.at === at) state.dhCycle = { at, data: d }; })
      .catch((e) => { if (state.dhCycle && state.dhCycle.at === at) state.dhCycle = { at, error: (e && e.message) || "error" }; })
      .finally(() => renderDecisionHistory());
  }
  function explainAt(form) {
    const val = (k) => String(((form.elements || {})[k] || {}).value || "").trim();
    const v = { symbol: val("symbol").toUpperCase(), date: val("date"), time: val("time").replace(/^(\d):/, "0$1:"), tz: val("tz") || "ET" };   // the API takes HH:MM: 9:30 is sent as 09:30
    state.dxForm = v;
    const problem = explainProblem(v), seq = ++state.dxSeq;
    if (problem) { state.dxAnswer = { error: problem }; renderExplain(); return; }
    state.dxAnswer = { busy: true };
    renderExplain();
    const query = "?symbol=" + encodeURIComponent(v.symbol) + "&date=" + encodeURIComponent(v.date) + "&time=" + encodeURIComponent(v.time) + "&tz=" + encodeURIComponent(v.tz);
    getJson("/api/decision-flow/explain" + query).then((d) => { if (seq === state.dxSeq) state.dxAnswer = { data: d }; })
      .catch((e) => { if (seq === state.dxSeq) state.dxAnswer = { error: `No answer (${(e && e.message) || "error"}).` }; })
      .finally(() => renderExplain());
  }
  function onDecisionHistoryClick(e) {
    const row = e.target.closest("[data-pui-dh-row]");
    if (row) { const k = row.dataset.puiDhRow; state.dhRows[k] = !state.dhRows[k]; renderDecisionHistory(); return; }
    const cyc = e.target.closest("[data-pui-dh-cycle]");
    if (cyc) { loadDecisionCycle(cyc.dataset.puiDhCycle); return; }
    if (e.target.closest("[data-pui-dh-close]")) { state.dhCycle = null; state.dhRows = {}; renderDecisionHistory(); return; }
    const day = e.target.closest("[data-pui-dh-goto]"), latest = e.target.closest("[data-pui-dh-latest]");
    if (day || latest) { state.dhDate = day ? day.dataset.puiDhGoto : null; state.dhCycle = null; loadDecisionHistory(); }
  }
  function onDecisionHistorySubmit(e) {
    const f = e.target;
    e.preventDefault();                                                          // a form here never navigates: every read is a GET through getJson
    if (!f || !f.dataset) return;
    if (f.dataset.puiDxForm !== undefined) { explainAt(f); return; }
    if (f.dataset.puiDhDay !== undefined) {
      const v = String((f.elements.date || {}).value || "").trim();
      if (!/^\d{4}-\d{2}-\d{2}$/.test(v)) return;                               // the input's own pattern says why
      state.dhDate = v; state.dhCycle = null;
      loadDecisionHistory();
    }
  }
  function renderDecisionHistory() {
    const part = document.querySelector('#pui-dhist [data-pui-dh-part="history"]');
    if (!part) return;
    let html;
    try { html = decisionHistoryHtml(decisionHistoryModel(state.dhForced || state.dh, state.dhForced ? null : state.dhError), state.dhOpen, state.dhCycle, state.dhRows); }
    catch (e) { html = `<div class="pui-bad" data-pui-dh="DISPLAY_FAILED">Decision history could not be displayed (${esc(e && e.message)}).</div>`; }
    if (state.dhHtml !== html || !part.firstChild) { part.innerHTML = html; state.dhHtml = html; }
  }
  function renderExplain() {
    const part = document.querySelector('#pui-dhist [data-pui-dh-part="answer"]');
    if (!part) return;
    let html;
    try { html = explainHtml(state.dxAnswer); } catch (e) { html = `<div class="pui-bad" data-pui-dx="DISPLAY_FAILED">The answer could not be displayed (${esc(e && e.message)}).</div>`; }
    if (state.dxHtml !== html || !part.firstChild) { part.innerHTML = html; state.dxHtml = html; }
  }
  // harness / tests: render fixed payloads in place of the live reads (the harness clock is outside the session, so the live cycle may be empty); null restores
  // the live reads, undefined leaves a panel as it is; extra = { cycle, explain } fills the reconstructed cycle and the explain answer. Nothing is fetched or written.
  function renderDecisionFixture(latest, history, extra) {
    const x = extra || {};
    if (latest !== undefined) state.dfForced = latest || null;
    if (history !== undefined) state.dhForced = history || null;
    if (x.cycle !== undefined) state.dhCycle = x.cycle ? { at: dfStr(dfObj(x.cycle.cycle).at) || "fixture", data: x.cycle } : null;
    if (x.explain !== undefined) state.dxAnswer = x.explain ? { data: x.explain } : null;
    if (typeof document === "undefined") return { flow: false, history: false };
    ensureDecision(); ensureDecisionHistory();
    renderDecision(); renderDecisionHistory(); renderExplain();
    return { flow: !!$("pui-decision"), history: !!$("pui-dhist") };
  }

  function mount() {
    if (typeof document === "undefined" || state.booted) return;
    if (!q("nav.tabs") || !$("tab-trader")) return;
    state.booted = true;
    document.body.classList.add("pui");
    const tabs = q("nav.tabs");
    // risk controls panel (design 3.6, review M-3): the status bar and its tick come first, so Emergency Stop stays reachable from the bar even if
    // the rest of mount() throws; the static notice is removed as the last step, and only if nothing threw
    const status = document.createElement("div"); status.id = "pui-status"; status.className = "pui-status"; status.setAttribute("role", "status");
    status.addEventListener("click", onAction);
    tabs.insertAdjacentElement("beforebegin", status);
    const release = () => { state.pressAt = 0; };
    document.addEventListener("pointerdown", (e) => { if (e.target && e.target.closest && e.target.closest("#pui-status, #pui-cards")) state.pressAt = Date.now(); }, true);
    for (const ev of ["pointerup", "pointercancel", "lostpointercapture"]) document.addEventListener(ev, release, true);
    state.timer = setInterval(tick, 2000);
    let failed = null;
    try { renderStatus(); } catch (e) { failed = e; state.mountError = String((e && e.message) || e); }   // the tick retries every 2 s; a throw here keeps the static notice (3.6)
    try {
    const nav = document.createElement("nav"); nav.id = "pui-nav"; nav.className = "pui-nav"; nav.setAttribute("aria-label", "Primary");
    nav.innerHTML = NAV.map((n) => `<button type="button" data-pui-nav="${n.id}">${n.label}</button>`).join("") + `<span class="pui-crumb" id="pui-crumb"></span>` +
      `<span class="pui-tools"><button type="button" id="pui-details-btn" class="pui-link" aria-expanded="false">View details ▸</button></span>`;
    tabs.insertAdjacentElement("afterend", nav);
    nav.addEventListener("click", (e) => { const b = e.target.closest("[data-pui-nav]"); if (b) { go(b.dataset.puiNav); return; } if (e.target.closest("[data-pui-back]")) go("more");
                                           if (e.target.closest("#pui-details-btn")) setCollapsed(!collapsed()); });
    setCollapsed(collapsed());
    // POSITIONS / ACTIVITY / MORE live inside legacy panels that only held placeholders or the alert lists, so the legacy tab logic keeps showing one panel at a time
    const pos = document.createElement("section"); pos.id = "pui-positions"; pos.className = "pui-section"; $("tab-paper").appendChild(pos);
    pos.addEventListener("click", (e) => { if (e.target.closest("summary, details.pui-fold")) return; const c = e.target.closest("[data-pui-pos]"); if (c) openPosition(c.dataset.puiPos, c.dataset.positionId || null); });
    const act = document.createElement("section"); act.id = "pui-activity"; act.className = "pui-section";
    act.addEventListener("click", (e) => { const f = e.target.closest("[data-pui-filter]"); if (f) { state.filter = f.dataset.puiFilter; renderActivity(); } });
    const alertsHost = $("tab-alerts");
    const legacyAlerts = document.createElement("div"); legacyAlerts.id = "pui-legacy-alerts";
    while (alertsHost.firstChild) legacyAlerts.appendChild(alertsHost.firstChild);          // the rule alerts and setup alerts stay mounted, inside a fold
    alertsHost.appendChild(act); alertsHost.appendChild(legacyAlerts);
    const more = document.createElement("section"); more.id = "pui-more"; more.className = "pui-section"; $("tab-settings").insertAdjacentElement("afterbegin", more);
    more.addEventListener("click", onMoreClick);
    more.addEventListener("toggle", (e) => { const t = e.target; if (t && t.dataset) { const g = t.querySelector(":scope > summary[data-pui-group-toggle], :scope > summary[data-pui-sub-toggle]"); const id = g ? (g.dataset.puiGroupToggle || g.dataset.puiSubToggle) : null; if (id) state.moreOpen[id] = t.open; } }, true);
    const pf = $("tab-portfolio");
    if (pf && !$("pui-pf-note")) { const n = document.createElement("div"); n.id = "pui-pf-note"; n.className = "pui-note";
      n.textContent = "Robinhood holdings are read only (local gateway): nothing in this app places, changes or cancels a Robinhood order. Paper orders go to the Alpaca PAPER account only."; pf.insertAdjacentElement("afterbegin", n); }
    document.querySelectorAll(".tab-btn").forEach((b) => b.addEventListener("click", () => setTimeout(syncNav, 0)));
    document.addEventListener("click", (e) => { const d = $("pui-diag"); if (d && d.contains(e.target)) onAction(e); });
    getJson("/api/execution").then((o) => { state.limits = o.limits || null; }).catch(() => { state.limits = null; });
    // a deep link (e.g. the Daily Brief notification's /#daily-brief, consumed by brief_delivery.js) or a module that already switched the tab wins over
    // the TRADE default; the nav then simply follows the active legacy tab (MORE + crumb)
    const already = activeLegacyTab();
    // Stage 6.1.2: a legacy deep link (#portfolio, #paper, #trader, #strategy …) or a product hash opens its section; any other hash / an already-switched tab keeps the 6.1.1 rule
    const route = routeFor(location.hash);
    if (route) openRoute(route);
    else if (location.hash || (already && already !== "overview")) { state.section = HOST_OF[already] || "more"; syncNav(); } else go(DEFAULT);
    window.addEventListener("hashchange", () => { const r = routeFor(location.hash); if (r && r.section !== state.section) openRoute(r); });
    window.addEventListener("popstate", () => { const aoR = routeFor(location.hash); if (aoR && aoR.section !== aoShownSection()) openRoute(aoR); });   // Task AO M2a (AO-1): Back / Forward
    aoMount();                                                                   // Task AO M2a (AO-1): other modules' tab switches, the title, folds; listeners only, never throws
    aoMountKeys();                                                               // Task AO M2b (AO-8): Escape, Alt+1..4, the keyboard press hold, the opener; listeners, then M2c's help button and closed panel
    tick();
    state.fetchTimer = setInterval(() => { if (state.section === "positions" && activeLegacyTab() === "paper") loadPositions(); if (state.section === "activity" && activeLegacyTab() === "alerts") loadActivity(); }, 30000);
    } catch (e) { failed = e; state.mountError = String((e && e.message) || e); if (G.console) G.console.error("product shell: mount failed; the status bar keeps running", e); }
    if (!failed && !state.statusError) { const n = $("pui-boot-notice"); if (n) n.remove(); }   // only if nothing threw (3.6), the status bar's first tick included
  }
  if (typeof document !== "undefined") {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount); else mount();
  }
  // >>> Engine health visibility, Stage 6.10D (DESIGN_610D_ENGINE_HEALTH.md): one fold under the diagnostics line with what an operator otherwise reads
  // from raw GETs - the deployed commit (GET /api/ops/engine, read once per page), the Stage 6.10A start-up outcome, the preflight with its non-PASS
  // checks, the supervisor's lease / last error, the worker heartbeat and its staleness, auto-run problems, and the Stage 6.9 Robinhood gateway state
  // (read-only, user managed). Display only: every row is a value the backend already reports (GET /api/execution/activity, polled by the Stage 6.8
  // block; GET /api/unified-portfolio/robinhood, read when the fold is open); nothing is decided or inferred here and no POST exists.
  const ENGINE_KEYS = ["deployed", "tree", "startup", "preflight", "supervisor", "worker", "problems", "robinhood"];
  const ENGINE_NOT_LOADED = "Engine status not loaded";
  function engineClock(iso) {
    const d = iso ? new Date(iso) : null;
    if (!d || isNaN(d.getTime())) return "—";
    return `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")} UTC`;
  }
  function engineAge(iso, nowMs) {
    const d = iso ? new Date(iso) : null;
    if (!d || isNaN(d.getTime())) return "—";
    const s = Math.max(0, Math.round(((nowMs || Date.now()) - d.getTime()) / 1000));
    return s < 90 ? `${s} s ago` : s < 5400 ? `${Math.round(s / 60)} min ago` : `${Math.round(s / 3600)} h ago`;
  }
  function engineModel(act, engine, rh, nowMs) {
    const now = nowMs || Date.now();
    const items = [];
    if (engine === undefined || engine === null) items.push({ key: "deployed", level: "unknown", text: "Deployed commit not loaded" });
    else {
      const dep = engine.deployed || {}, sha = dep.sha ? String(dep.sha).slice(0, 7) : null, ref = dep.ref ? String(dep.ref).replace(/^refs\/heads\//, "") : "";
      const started = engine.process && engine.process.started_at ? ` · started ${engineClock(engine.process.started_at)}` : "";
      items.push({ key: "deployed", level: sha ? "ok" : "warn", text: sha ? `Deployed ${sha}${ref ? ` (${ref})` : ""}${started}` : `Deployed commit unknown (${words(dep.source || "no git data")})${started}` });
      const tn = engine.tree_now && engine.tree_now.sha ? String(engine.tree_now.sha) : null;
      if (sha && tn && tn.slice(0, 7) !== sha) items.push({ key: "tree", level: "warn", text: `Checked-out tree ${tn.slice(0, 7)} differs from the running code ${sha} · restart to deploy it` });
    }
    if (!act) items.push({ key: "startup", level: "unknown", text: ENGINE_NOT_LOADED });
    else {
      const ar = act.auto_run || {}, su = ar.startup, pf = ar.preflight, sv = ar.supervisor, w = act.worker;
      if (su) items.push({ key: "startup", level: su.pending || su.demoted ? "warn" : "ok",
                           text: su.pending ? "Start-up: components still starting"
                               : su.demoted ? `Start-up: Paper Auto demoted to Monitor only${su.code ? ` (${words(su.code)})` : ""}${su.at ? ` at ${engineClock(su.at)}` : ""}`
                               : `Start-up: Monitor only${su.at ? ` at ${engineClock(su.at)}` : ""}${ar.policy ? ` · policy ${words(ar.policy)}` : ""}` });
      if (pf) {
        const non = (pf.checks || []).filter((c) => c && c.status !== "PASS"), blocking = pf.blocking || [];
        const level = pf.status === "READY" ? (non.some((c) => c.status !== "INFO") ? "warn" : "ok") : pf.status ? "warn" : "unknown";
        items.push({ key: "preflight", level, text: `Preflight ${pf.status || "—"}${pf.at ? ` (${engineAge(pf.at, now)})` : ""}${blocking.length ? ` · blocking: ${blocking.map(words).join(", ")}` : ""}${non.length ? ` · ${non.map((c) => `${words(c.id)}: ${c.text || words(c.status)}`).join(" · ")}` : ""}` });
      }
      if (sv) items.push({ key: "supervisor", level: sv.last_error ? "bad" : sv.running ? "ok" : "warn",
                           text: sv.last_error ? `Supervisor error: ${sv.last_error}`
                               : `Supervisor ${sv.running ? "running" : "not running"}${sv.last_result && sv.last_result.lease ? ` · lease ${words(sv.last_result.lease)}` : ""}${sv.last_run_at ? ` · last run ${engineAge(sv.last_run_at, now)}` : ""}` });
      if (w) {
        const stale = w.heartbeat_age_s != null && w.stale_after_s != null && Number(w.heartbeat_age_s) > Number(w.stale_after_s);
        items.push({ key: "worker", level: !w.running || stale ? "bad" : "ok",
                     text: `Worker ${w.running ? (w.label || words(w.state) || "running") : "not running"}${w.heartbeat_age_s != null ? ` · heartbeat ${Math.round(Number(w.heartbeat_age_s))} s ago${stale ? " (STALE)" : ""}` : ""}${w.next_at ? ` · next run ${engineClock(w.next_at)}` : ""}` });
      }
      if (Array.isArray(ar.problems) && ar.problems.length) items.push({ key: "problems", level: "bad", text: `Auto-run problems: ${ar.problems.map((p) => (typeof p === "string" ? words(p) : (p && (p.text || p.code)) || "problem")).join("; ")}` });
    }
    if (rh) items.push({ key: "robinhood", level: rh.state === "ERROR" ? "warn" : rh.state ? "ok" : "unknown",
                         text: `Robinhood${rh.write_capable === false ? " read-only" : ""}${rh.account_type ? ` · ${words(rh.account_type)} account` : ""} · ${rh.state === "ERROR" ? `${words(rh.reason || "error")}${rh.message ? `: ${rh.message}` : ""}` : (rh.state ? words(rh.state) : "—")}` });
    const bad = items.filter((i) => i.level === "bad"), warn = items.filter((i) => i.level === "warn"), known = items.filter((i) => i.level !== "unknown");
    const level = bad.length ? "bad" : warn.length ? "warn" : known.length ? "ok" : "unknown";
    const summary = bad.length ? `⚠ ${bad[0].text}` : warn.length ? `⚠ ${warn[0].text}` : known.length ? known[0].text : ENGINE_NOT_LOADED;
    return { level, summary, items, count: items.length };
  }
  function engineHtml(m, open) {
    if (!m || !m.count) return "";
    return `<details class="pui-fold pui-diag pui-engine ${esc(m.level)}" data-pui-engine="${esc(m.level)}"${open ? " open" : ""}><summary data-pui="engine"><span class="pui-diag-summary">ENGINE · ${esc(m.summary)}</span></summary>` +
      `<ul>${m.items.map((i) => `<li class="${esc(i.level)}" data-pui-engine-item="${esc(i.key)}">${esc(i.text)}</li>`).join("")}</ul></details>`;
  }
  function loadEngine() {
    if (state.engine !== undefined || state.engineLoading) return;
    state.engineLoading = true;
    getJson("/api/ops/engine").then((d) => { state.engine = d; }).catch(() => { state.engine = null; }).then(() => { state.engineLoading = false; renderEngine(); });
  }
  function loadRobinhood() {
    if (state.rhLoading || (state.rhAt && Date.now() - state.rhAt < 60000)) return;
    state.rhLoading = true;
    getJson("/api/unified-portfolio/robinhood").then((d) => { state.rh = d; }).catch(() => {}).then(() => { state.rhLoading = false; state.rhAt = Date.now(); renderEngine(); });
  }
  function renderEngine() {
    const center = q("#tv-body .tv-center");
    if (!center) return;
    let el = $("pui-engine");
    if (!el) {
      el = document.createElement("div"); el.id = "pui-engine";
      const after = $("pui-diag") || $("tv-status-line");
      if (after) after.insertAdjacentElement("afterend", el); else center.prepend(el);
      el.addEventListener("toggle", (e) => { const d = e.target; if (d && d.dataset && d.dataset.puiEngine !== undefined) { state.engineOpen = d.open; if (d.open) loadRobinhood(); } }, true);
    }
    loadEngine();
    if (state.engineOpen) loadRobinhood();
    const html = engineHtml(engineModel(state.botAct, state.engine, state.rh), !!state.engineOpen);
    if (el.innerHTML !== html) el.innerHTML = html;
  }
  // <<< Engine health visibility, Stage 6.10D

  // Task AO M1 (AO-3, AO-6), execution-state accuracy (DESIGN_AO_TRADING_TERMINAL_UI.md). Display only: every value comes from a payload this page already
  // holds; nothing is read, sent, stored or decided here. Every name starts with "ao": the XSS-01 walk (tests/frontend/xss01_app_js.test.cjs N15) follows
  // names across the module, so these helpers stay off its list, and each value they return reaches the page through esc() or textContent. Function
  // declarations only (hoisted), so nothing here is read before the module has finished loading.
  //
  // How far one intent got, from its stored fields (an intents row, a card's details.intent). execution/service.py _submit records the attempt
  // (attempt_count 1 and submitted_at) before the wire, and an attempt whose request never left the machine (outcome class O3) ends NOT_SENT.
  // RECORDED: no attempt. ATTEMPTED: an attempt, no broker answer yet. SENT: the broker answered (SUBMITTED, PARTIALLY_FILLED, FILLED, CANCELED,
  // REJECTED). NOT_SENT: the backend's own verdict. UNKNOWN: reconciliation required, FAILED or no state.
  function aoSendStage(aoI) {
    const aoState = String((aoI && aoI.state) || "");
    if (aoState === "NOT_SENT") return "NOT_SENT";
    if (["SUBMITTED", "PARTIALLY_FILLED", "FILLED", "CANCELED", "REJECTED"].includes(aoState)) return "SENT";
    if (aoState !== "PENDING") return "UNKNOWN";
    const aoN = num(aoI.attempt_count);
    return (aoN != null ? aoN > 0 : !!aoI.submitted_at) ? "ATTEMPTED" : "RECORDED";
  }
  // an ENTERING card (the Paper Bot status cards): its open intent (details.intent) decides; without one, execution/engine.py internal_state does
  // (ENTRY_SUBMITTED and ENTRY_PARTIAL: the broker answered; ENTRY_PENDING: no broker answer yet)
  function aoCardStage(aoCard) {
    const aoI = aoCard && aoCard.details && aoCard.details.intent;
    if (aoI && aoI.state) return aoSendStage(aoI);
    return aoCard && (aoCard.state === "ENTRY_SUBMITTED" || aoCard.state === "ENTRY_PARTIAL") ? "SENT" : "UNKNOWN";
  }
  // the AGENT entry of an ENTERING card: the "Order submitted" words only once the broker answered
  function aoEnteringKey(aoCard) {
    const aoStage = aoCardStage(aoCard);
    return aoStage === "SENT" ? "ENTERING" : aoStage === "ATTEMPTED" ? "ENTERING_ATTEMPTED" : aoStage === "UNKNOWN" ? "ENTERING_OPEN" : "ENTERING_RECORDED";
  }
  // a POSITIONS detail row of an intent no broker has answered: what it is, after its state word
  function aoSendNote(aoI) {
    const aoStage = aoSendStage(aoI);
    return aoStage === "RECORDED" ? " · recorded, not sent" : aoStage === "ATTEMPTED" ? " · send attempt recorded, no broker answer yet" : "";
  }
  // Bot Activity orders: each row's send stage from its state and the backend's own "Sent to the broker" step (execution/activity.py orders() writes it
  // whenever submitted_at is set, and submitted_at is recorded before the wire). For a NOT_SENT or still PENDING intent that step reads as a recorded
  // attempt, never as sent. botActivityModel annotates its own model rows with this
  function aoBotOrder(aoO, aoRaw) {
    if (!aoO || !aoRaw) return;
    const aoSteps = Array.isArray(aoO.steps) ? aoO.steps : [];
    const aoSentStep = aoSteps.find((aoS) => aoS && aoS.kind === "LOCAL" && aoS.label === "Sent to the broker") || null;
    aoO.aoStage = aoSendStage({ state: aoRaw.state, submitted_at: !!aoSentStep });
    // QA-M01-08: RECONCILIATION_REQUIRED (and FAILED) rows have no known broker answer either; only a broker-answered row keeps "Sent to the broker"
    const aoLabel = aoO.aoStage === "NOT_SENT" ? "Send attempt recorded · not sent" : aoO.aoStage === "ATTEMPTED" ? "Send attempt recorded · no broker answer yet"
      : aoO.aoStage === "UNKNOWN" ? "Send attempt recorded · broker answer unknown" : "";
    if (aoLabel && aoSentStep) aoO.steps = aoSteps.map((aoS) => (aoS === aoSentStep ? Object.assign({}, aoS, { label: aoLabel }) : aoS));
  }
  // the Bot Activity Orders fold: only rows the broker answered are counted as orders; intents not sent and attempts without a known broker answer are
  // named apart (QA-M01-08); with none, the title stays as it was
  function aoOrdersTitle(aoList) {
    const aoAll = Array.isArray(aoList) ? aoList : [];
    const aoNot = aoAll.filter((aoO) => aoO && (aoO.aoStage === "NOT_SENT" || aoO.aoStage === "RECORDED")).length;
    const aoOpen = aoAll.filter((aoO) => aoO && (aoO.aoStage === "ATTEMPTED" || aoO.aoStage === "UNKNOWN")).length;
    const aoParts = [aoNot ? `${aoNot} intent${aoNot === 1 ? "" : "s"} not sent` : "", aoOpen ? `${aoOpen} without a broker answer` : ""].filter(Boolean);
    return { uncounted: aoNot + aoOpen, title: `Orders (${aoAll.length - aoNot - aoOpen})${aoParts.length ? ` · ${aoParts.join(" · ")}` : ""}` };
  }
  // the TRADE Agent card: the executor's own latest result for one ticker, from the Bot Activity payload this page already polls (tickers: the newest
  // persisted entry evaluation, ENTRY_INTENT, BLOCKED or SKIPPED with the controls' own words, or the setup state when the executor did not evaluate it).
  // It stands above the page's own pre-check (blockerModel), which re-derives some of the executor's rules. QA-M01-07: a setup-state row is headed
  // "Setup state:" and shows its sentence on the card; an ENTRY_INTENT row reads "Entry intent" with the intent's state words (the backend says "Entry order")
  // M2b (Final Review m2a5 L-3): an old read is last known by ENGINE's rule (a failed read, or one over 30 s old), not only on error; aoNow defaults to the clock
  function aoExecutorResult(aoAct, aoConn, aoSym, aoNow) {
    const aoHead = "Executor's own result:";
    if (!aoAct || typeof aoAct !== "object") return { key: "NOT_LOADED", head: aoHead, label: "Not loaded", text: "Bot Activity has not been read on this page yet.", title: "", when: "" };
    const aoOkAt = aoConn ? num(aoConn.okAt) : null, aoT = num(aoNow) != null ? Number(aoNow) : Date.now();
    const aoStale = aoConn && aoConn.error ? "last Bot Activity read failed; this is the earlier read"
      : aoOkAt != null && aoT - aoOkAt > 30000 ? "last known: the Bot Activity read is over 30 s old" : "";
    const aoRow = (Array.isArray(aoAct.tickers) ? aoAct.tickers : []).find((aoT) => aoT && aoT.symbol === aoSym) || null;
    if (!aoRow) return { key: "NONE", head: aoHead, label: "No result", text: `No executor row for ${aoSym || "this ticker"} in the Bot Activity read.`, title: "", when: aoStale };
    const aoScope = aoRow.scope || (["ENTRY_INTENT", "BLOCKED", "SKIPPED"].includes(aoRow.status) ? "CYCLE" : "SETUP");
    const aoWhen = aoScope === "SETUP" ? `setup checked ${hms(aoRow.checked_at || aoRow.at)} UTC`
      : `evaluated ${hms(aoRow.evaluated_at || aoRow.at)} UTC${aoScope === "LATEST_CYCLE" ? " · latest cycle" : aoScope === "EARLIER_CYCLE" ? " · earlier cycle, not re-evaluated since" : ""}`;
    const aoIntent = aoRow.status === "ENTRY_INTENT", aoText = String(aoRow.text || "");
    return { key: String(aoRow.status || "UNKNOWN"), head: aoScope === "SETUP" ? "Setup state:" : aoHead, label: aoIntent ? "Entry intent" : String(aoRow.label || words(aoRow.status) || "—"),
             text: aoIntent ? aoText.replace(/^Entry order: /, "") : aoText, title: aoText, when: [aoWhen, aoStale].filter(Boolean).join(" · ") };
  }
  // QA-M01-03: the exit side of an EXITING card. The position's open EXIT intent (details.open_intent) decides, through aoSendStage; with none, no exit
  // order is working (execution/service.py hands an exit that ended NOT_SENT, REJECTED or CANCELED back to EXIT_REQUIRED) and the newest EXIT_NOT_DONE
  // event names how the last attempt ended; a position marked EXIT_SUBMITTED with no open intent has an unknown order state; a card without the
  // detail is not reported. Stages: NONE, RECORDED, ATTEMPTED, UNKNOWN, SENT, PARTIAL, UNREPORTED
  function aoExitModel(aoCard) {
    const aoD = aoCard && aoCard.details && typeof aoCard.details === "object" ? aoCard.details : null;
    if (!aoD || !("open_intent" in aoD)) return { stage: "UNREPORTED", state: "", last: "" };
    const aoI = aoD.open_intent && aoD.open_intent.intent_type === "EXIT" ? aoD.open_intent : null;
    const aoEnded = ["NOT_SENT", "REJECTED", "CANCELED", "FAILED"], aoState = aoI ? String(aoI.state || "") : "";
    if (aoI && !aoEnded.includes(aoState)) {
      const aoStage = aoSendStage(aoI);
      return { stage: aoStage === "SENT" ? (aoState === "PARTIALLY_FILLED" ? "PARTIAL" : "SENT") : aoStage, state: aoState, last: "" };
    }
    const aoNewest = (Array.isArray(aoD.events) ? aoD.events : []).filter((aoE) => aoE && aoE.kind === "EXIT_NOT_DONE")
      .reduce((aoA, aoE) => (!aoA || String(aoE.at || "") >= String(aoA.at || "") ? aoE : aoA), null);
    const aoLast = aoI ? aoState : aoNewest ? String(aoNewest.reason || "").replace(/^exit intent /i, "").toUpperCase() : "";
    return { stage: !aoI && aoD.position_state === "EXIT_SUBMITTED" ? "UNKNOWN" : "NONE", state: aoState, last: aoEnded.includes(aoLast) ? aoLast : "" };
  }
  // the EXITING card's setup lines (line, sub) for an exit model
  function aoExitLines(aoM) {
    const aoLast = { NOT_SENT: "the last exit attempt was not sent", REJECTED: "the broker rejected the last exit order", CANCELED: "the last exit order was canceled",
                     FAILED: "the last exit attempt failed" }[aoM && aoM.last] || "";
    switch (aoM && aoM.stage) {
      case "SENT": return { line: "Exit in progress", sub: "Exit order submitted · waiting for the fill" };
      case "PARTIAL": return { line: "Exit in progress", sub: "Exit order partly filled · waiting for the rest" };
      case "RECORDED": return { line: "Exit required", sub: "Exit intent recorded · not sent to the broker yet" };
      case "ATTEMPTED": return { line: "Exit attempt recorded", sub: "No broker answer yet" };
      case "UNKNOWN": return { line: "Exit attempt recorded", sub: aoM.state === "RECONCILIATION_REQUIRED" ? "Broker answer unknown · reconciliation required" : "Broker answer unknown" };
      case "NONE": return { line: "Exit required", sub: `No exit order working${aoLast ? ` · ${aoLast}` : ""}` };
      default: return { line: "Exit required", sub: "Exit order state not reported" };
    }
  }
  // the Trade Review card: an ENTRY intent this page already holds with the card's proposal_id (a card's open or last intent from the Paper Bot status,
  // ACTIVITY's intents, the POSITIONS detail's intents); the newest stored update wins. An EXIT intent carries the same proposal_id and never counts.
  // The proposal itself stays NOT SUBMITTED: Paper Auto recorded an intent from it
  function aoProposalLink(aoPid, aoSources) {
    if (!aoPid) return null;
    let aoBest = null;
    for (const aoList of aoSources || []) {
      for (const aoI of Array.isArray(aoList) ? aoList : []) {
        if (!aoI || aoI.intent_type !== "ENTRY" || aoI.proposal_id !== aoPid) continue;
        if (!aoBest || String(aoI.updated_at || "") > String(aoBest.updated_at || "")) aoBest = aoI;
      }
    }
    if (!aoBest) return null;
    const aoStage = aoSendStage(aoBest);
    const aoWhat = aoStage === "RECORDED" ? "recorded, not sent" : aoStage === "ATTEMPTED" ? "send attempt recorded, no broker answer yet" : aoStage === "NOT_SENT" ? "not sent"
      : words(aoBest.state) || "state not reported";
    return { stage: aoStage, state: String(aoBest.state || ""), text: `Paper Auto recorded an entry intent from this proposal (${aoWhat}${aoBest.updated_at ? `, updated ${hm(aoBest.updated_at)} UTC` : ""}).` };
  }
  // the line on the page: under the card's status line, kept in place across the Trader View's re-renders of #tv-proposal (a MutationObserver on its
  // children and the 2 s TRADE tick); textContent only, no markup, no read
  function aoRenderProposalLink() {
    if (typeof document === "undefined") return;
    const aoBox = q("#tv-proposal");
    if (!aoBox) return;
    if (!state.aoPropObserver && typeof MutationObserver === "function") {
      state.aoPropObserver = new MutationObserver(() => aoRenderProposalLink());
      state.aoPropObserver.observe(aoBox, { childList: true });
    }
    const aoActions = aoBox.querySelector(".tv-prop-actions"), aoStatus = aoBox.querySelector(".tv-prop-status"), aoE = exec();
    const aoCards = ((aoE && aoE.cards) || []).flatMap((aoC) => [aoC && aoC.details && aoC.details.intent, aoC && aoC.details && aoC.details.open_intent]);
    const aoLink = aoActions && aoStatus ? aoProposalLink(aoActions.dataset.proposalId, [aoCards, state.actData && state.actData.src && state.actData.src.intents,
                                                                                     state.posDetails && state.posDetails.intents]) : null;
    let aoEl = aoBox.querySelector("[data-pui-prop-link]");
    if (!aoLink) { if (aoEl) aoEl.remove(); return; }
    if (!aoEl) { aoEl = document.createElement("div"); aoEl.className = "ao-prop-link"; aoEl.dataset.puiPropLink = ""; }
    if (aoEl.previousElementSibling !== aoStatus) aoStatus.insertAdjacentElement("afterend", aoEl);
    if (aoEl.dataset.puiPropLink !== aoLink.state) aoEl.dataset.puiPropLink = aoLink.state;
    if (aoEl.textContent !== aoLink.text) aoEl.textContent = aoLink.text;
  }
  // Task AO M1: end of the execution-state accuracy helpers

  // Task AO M2a (AO-1 layout, AO-5 risk and health visibility; DESIGN_AO_TRADING_TERMINAL_UI.md). Display only: every value comes from state this page
  // already holds (Trader View, Risk Controls, Paper Bot, the Bot Activity payload). Nothing here sends a request, opens or switches a subscription, starts a
  // timer that reads a server, sets state.section (go() alone sets it, so every loader and the 30 s refresh keep their conditions) or activates a control.
  // Function declarations only (hoisted: mount() can run while the module loads), "ao" names only (the XSS-01 walk follows names), every value reaches the
  // page through esc() or textContent, and the status-bar part is wrapped so it can never throw into renderStatus / statusHtml.
  //
  // the page's own AO state: one object, created on first use, outside the module's `state` literal
  function aoStore() {
    if (!aoStore.v) aoStore.v = { folds: {}, pbErrAt: null, titleBase: null, mounted: false, opener: {}, open: {} };   // M2b: a confirmation's opener, open flags
    return aoStore.v;
  }

  // ---- AO-1 section history, title, folds ----
  // a user's move between sections pushes a history entry; the first navigation, a deep link, a typed hash and Back / Forward add none: go()'s own
  // replaceState line rewrites the current entry, as before (so #paper still becomes #activity in place); the same hash never adds an entry
  function aoHashStep(aoId, aoHow, aoPrev, aoHashNow) {
    if (aoHow === "replace" || aoPrev == null) return "replace";
    return aoHashNow === `#${aoId}` ? "replace" : "push";
  }
  function aoPushHash(aoId, aoHow, aoPrev) {
    try {
      const aoH = G.history;
      if (!aoH || typeof aoH.pushState !== "function" || typeof location === "undefined") return;
      if (aoHashStep(aoId, aoHow, aoPrev, location.hash) === "push") aoH.pushState(null, "", `#${aoId}`);
    } catch (aoE) { /* display only */ }
  }
  // the section the page shows: the active legacy tab's section (syncNav's rule); state.section keeps its own meaning. Back / Forward compare with it
  // (mount()'s popstate line, the one AO line that navigates: the hashchange rule, so a Back after a cross-navigation still routes)
  function aoShownSection() { const aoTab = activeLegacyTab(); return HOST_OF[aoTab] || (aoTab ? "more" : state.section); }
  // a legacy tab switched by another module (the status bar's Emergency Stop opening TRADE, Trader View's Research action, a setup alert): only what is shown
  // follows, the address bar (a new entry) and the title; the active nav item already follows through syncNav. A tab that did not switch (no app.js) moved nothing
  function aoCrossNavStep(aoClicked, aoActive, aoShown, aoHashNow) {
    if (!aoClicked || aoClicked !== aoActive || !aoShown) return null;
    return aoHashNow === `#${aoShown}` ? null : `#${aoShown}`;
  }
  function aoCrossNav(aoTab) {
    try {
      const aoShown = aoShownSection();
      if (aoCrossNavStep(aoTab, activeLegacyTab(), aoShown, location.hash)) aoPushHash(aoShown, "push", aoShown);
      aoTitleSync(aoShown);
    } catch (aoE) { /* display only */ }
  }
  function aoOnTabClick(aoE) {
    const aoTab = aoE && aoE.currentTarget && aoE.currentTarget.dataset ? aoE.currentTarget.dataset.tab : null;
    setTimeout(() => aoCrossNav(aoTab), 0);                                    // after app.js switched the tab and syncNav ran (registered first)
  }
  // the document title: the section shown, the ticker on TRADE, the legacy workspace under MORE, then the page's own title
  function aoTitle(aoSection, aoSym, aoLegacy, aoBase) {
    const aoNav = NAV.find((aoN) => aoN.id === aoSection);
    const aoParts = [aoNav ? aoNav.label : null, aoSection === "trade" ? aoSym : null, aoSection === "more" ? aoLegacy : null, aoBase || "Stock Agent Dashboard"];
    return aoParts.filter((aoP) => aoP != null && String(aoP).trim() !== "").map((aoP) => String(aoP).trim()).join(" · ");
  }
  function aoTitleSync(aoSection) {
    try {
      if (typeof document === "undefined") return;
      const aoS = aoStore();
      if (aoS.titleBase == null) aoS.titleBase = document.title || "Stock Agent Dashboard";
      const aoSec = aoSection || aoShownSection(), aoTab = activeLegacyTab();
      const aoLegacy = aoSec === "more" && aoTab && !HOST_OF[aoTab] ? ((legacyTab(aoTab) || {}).textContent || "") : "";
      const aoNext = aoTitle(aoSec, aoSec === "trade" ? activeSymbol() : null, aoLegacy, aoS.titleBase);
      if (document.title !== aoNext) document.title = aoNext;
    } catch (aoE) { /* display only */ }
  }
  function aoSyncNav(aoSection) { aoTitleSync(aoSection); aoNavAria(aoSection); }
  // the folds the 30 s POSITIONS and ACTIVITY rebuilds replace (closed paper trades, each position's Why still holding?, the legacy alert lists): one opened by
  // the user is open again after each rebuild; the state lives in this page only
  function aoFoldKey(aoD) {
    if (!aoD || !aoD.dataset) return null;
    if (aoD.dataset.puiClosedFold !== undefined) return "closed";
    if (aoD.dataset.puiAlertsFold !== undefined) return "alerts";
    if (aoD.dataset.puiFold === "holding") {
      const aoCard = typeof aoD.closest === "function" ? aoD.closest("[data-pui-pos]") : null;
      return aoCard && aoCard.dataset ? `holding:${aoCard.dataset.positionId || aoCard.dataset.puiPos || ""}` : null;
    }
    return null;
  }
  function aoOnFoldToggle(aoE) {
    try { const aoK = aoFoldKey(aoE && aoE.target); if (aoK) aoStore().folds[aoK] = !!aoE.target.open; } catch (aoErr) { /* display only */ }
  }
  function aoRestoreFolds(aoHost) {
    try {
      if (!aoHost || typeof aoHost.querySelectorAll !== "function") return;
      const aoFolds = aoStore().folds;
      for (const aoD of aoHost.querySelectorAll("details")) { const aoK = aoFoldKey(aoD); if (aoK && aoFolds[aoK] === true && !aoD.open) aoD.open = true; }
    } catch (aoE) { /* display only */ }
  }
  // the wiring: other modules' tab switches, the fold toggles, the first title; listeners only (no timer, no read, nothing that navigates)
  function aoMount() {
    try {
      const aoS = aoStore();
      if (aoS.mounted || typeof document === "undefined") return;
      aoS.mounted = true;
      document.querySelectorAll(".tab-btn").forEach((aoB) => aoB.addEventListener("click", aoOnTabClick));
      for (const aoId of ["pui-positions", "pui-activity"]) { const aoEl = $(aoId); if (aoEl) aoEl.addEventListener("toggle", aoOnFoldToggle, true); }
      aoTitleSync();
    } catch (aoE) { /* display only: the shell works without these */ }
  }
  // the 2 s tick's AO part: in-memory reads (the Paper Bot read times, the title's ticker), then the chart step (Task AO P1), whose paint callback can start
  // the chart's one history read (one GET per symbol switch, only while the symbol has no cached history, no read in flight and no failure)
  function aoTick() {
    try { aoTrackPaperBot(Date.now()); aoTitleSync(); } catch (aoE) { /* display only */ }
    aoPfTick();                                                                  // Task AO P2: the portfolio overview on POSITIONS, rebuilt only when its in-memory inputs changed; never throws, reads nothing
    aoChartTick();                                                               // Task AO P1: the chart header, legend and states; once per symbol switch, its history read
  }

  // ---- AO-5 risk and health visibility ----
  // the status bar's inputs: in-memory reads only, no request (Trader View's own state, the Bot Activity payload and its read, the Paper Bot read times)
  function aoBarInputs() {
    try {
      aoTrackPaperBot(Date.now());                                               // Final Review m2a3 L-3: the failure's time is noted before the first render shows it
      const aoTv = tvState(), aoPb = G.PaperBot && G.PaperBot.state ? G.PaperBot.state : null, aoS = aoStore(), aoRc = rcStatus();
      const aoLast = aoTv && aoTv.lastCandle ? Number(aoTv.lastCandle.time) : NaN;
      // Final Review m2a4 L-4: when this page first saw TRADE open with no ticker chosen (AO's own store, noted on each render; no timer)
      if (aoTv && aoTv.visible && !aoTv.active) { if (aoS.feedStartAt == null) aoS.feedStartAt = Date.now(); } else aoS.feedStartAt = null;
      return { tv: aoTv ? { active: aoTv.active || null, visible: !!aoTv.visible, connState: aoTv.connState || null, lastTime: isFinite(aoLast) ? aoLast : null, subscribed: aoTv.subscribed || null,
                            candles: typeof aoTv.candles === "number" ? aoTv.candles : null, pendingCandles: !!(aoTv.pending && aoTv.pending.candles), pendingSince: state.pendingSince,
                            quote: aoQuoteLabel(), startingSince: aoS.feedStartAt } : null,
               act: state.botAct || null, conn: state.botConn || null,
               // polled: paper_bot.js's 10 s timer runs only once TRADE has mounted its panel (paper_bot.js mount); before that POSITIONS reads it (loadPositions)
               pb: aoPb ? { data: !!aoPb.data, error: aoPbReadFailed(aoPb.error) ? aoPb.error : null, errAt: aoS.pbErrAt, polled: aoPb.timer != null, seenAt: aoS.pbSeenAt == null ? null : aoS.pbSeenAt } : null,
               // the full risk read's own freshness inputs, as risk_controls.js status() exposes them (Final Review m2a4 FR4-M1; see aoRiskFullFresh)
               rc: aoRc ? { lastGoodAt: aoRc.lastGoodAt, error: aoRc.error, now: aoRc.now, latchKill: aoRc.latchKill, uncertain: aoRc.uncertain } : null,
               preempting: !!(aoRc && aoRc.preempting), now: Date.now() };
    } catch (aoE) { return null; }
  }
  // the quote state Trader View shows for its active ticker (trader_render.js quoteView: "" when OK, LOADING, INVALID SYMBOL, NO DATA after the server's
  // UNKNOWN_SYMBOL, FEED UNAVAILABLE after MARKET_UNAVAILABLE or a feed error), read from its own status element; null without the element
  function aoQuoteLabel() {
    const aoQ = typeof document === "undefined" ? null : $("tv-qstate");
    return aoQ ? String(aoQ.textContent || "").trim() : null;
  }
  // only a failed status READ (paper_bot.js refresh) makes the Paper Bot data last known; a failed Enable / Stop New Trades action is not a read failure
  function aoPbReadFailed(aoErr) { return typeof aoErr === "string" && aoErr.indexOf("Paper bot status unavailable") === 0; }
  // the Paper Bot panel keeps its last data when a read fails (paper_bot.js refresh) and stamps no time: this page notes when the current failure was first seen.
  // Only new data clears it: an empty error (a read or an action that succeeded), or a data object other than the one the failure kept (paper_bot.js
  // replaces state.data on every successful read and on an action's status reply, and keeps the same object when a read or an action fails). So a failed
  // action after a failed read keeps the data last known and the note's time (Final Review m2a3 L-3), a read that succeeded followed by a failed action in
  // one render gap clears it (QA m2a4 I-3: the data is that read's), and a failed action alone never sets it (FR-4)
  function aoTrackPaperBot(aoNow) {
    const aoPb = G.PaperBot && G.PaperBot.state ? G.PaperBot.state : null, aoS = aoStore();
    if (!aoPb) return;
    // M2b (Final Review m2a5 L-2): when this page first saw the current data object, AO's own observation (shown as "seen at", never "read at")
    if (aoPb.data && aoPb.data !== aoS.pbSeenData) { aoS.pbSeenData = aoPb.data; aoS.pbSeenAt = aoNow; }
    if (aoPbReadFailed(aoPb.error)) {
      if (aoS.pbErrAt == null || aoPb.data !== aoS.pbErrData) { aoS.pbErrAt = aoNow; aoS.pbErrData = aoPb.data; }   // a new failure over newer data: its own time
      return;
    }
    if (!aoPb.error || aoPb.data !== aoS.pbErrData) { aoS.pbErrAt = null; aoS.pbErrData = null; }
  }
  function aoUtc(aoSec) { const aoD = new Date(Number(aoSec) > 1e12 ? Number(aoSec) : Number(aoSec) * 1000); return isNaN(aoD.getTime()) ? "" : `${aoD.toISOString().slice(11, 16)} UTC`; }
  // the market-feed cue in every section, from Trader View's own state. Outside TRADE the page unsubscribes (trader_view.js deactivate), so no new data
  // arrives there. It never claims data is flowing: Trader View's "subscribed" means the subscribe message was SENT, not accepted, so a connected,
  // subscribed stream reads FEED CONNECTED (neutral, main's own word). It says more only from what Trader View already shows: the server's UNKNOWN_SYMBOL
  // (NO DATA) or MARKET_UNAVAILABLE (FEED UNAVAILABLE) for the active ticker, or no candles once the chart's own loading grace (PENDING_GRACE_MS) has passed.
  // No age is computed: Trader View holds no server time (AO-2's freshness strip owns the data age; design section 6). Callers without a field are not judged
  function aoFeedModel(aoTv, aoNow) {
    if (!aoTv || typeof aoTv !== "object") return { text: "FEED —", cls: "", title: "Market data stream: Trader View is not loaded on this page." };
    const aoSym = aoTv.active ? String(aoTv.active) : "";
    const aoLast = aoTv.lastTime != null && aoUtc(aoTv.lastTime) ? ` Last bar shown: ${aoUtc(aoTv.lastTime)}${aoSym ? ` (${aoSym})` : ""}.` : "";
    if (!aoSym && aoTv.visible) {                                                // Final Review m2a3 L-2; m2a4 L-4: amber once the chart's own loading grace has passed
      const aoFrom = num(aoTv.startingSince), aoAt = num(aoNow) != null ? Number(aoNow) : Date.now();
      if (aoFrom != null && aoAt - aoFrom > PENDING_GRACE_MS) return { text: "FEED STARTING", cls: "warn", title: "Market data stream: TRADE is open, but Trader View has not chosen its ticker for more than 8 s, so nothing is subscribed." };
      return { text: "FEED STARTING", cls: "", title: "Market data stream: TRADE is open, but Trader View has not chosen its ticker yet, so nothing is subscribed." };
    }
    if (!aoSym) return { text: "FEED NOT STARTED", cls: "", title: "Market data stream: not started on this page; it starts when TRADE opens." };
    // outside TRADE nothing keeps reconnecting: trader_view.js's backoff timer connects only while TRADE is shown, so a state left at "connecting" or
    // "reconnecting" there is a stream that is not connected (Final Review m2a2 L-1)
    if (!aoTv.visible && (aoTv.connState === "connecting" || aoTv.connState === "reconnecting")) {
      return { text: "FEED DISCONNECTED", cls: "warn", title: `The market data stream is not connected; outside TRADE this page does not keep reconnecting, it reconnects when TRADE opens. The values shown are the last received.${aoLast}` };
    }
    if (aoTv.connState === "connecting") return { text: "FEED CONNECTING", cls: "", title: `The market data stream is connecting.${aoLast}` };
    if (aoTv.connState === "reconnecting") return { text: "FEED RECONNECTING", cls: "warn", title: `The market data stream is reconnecting; the values shown are the last received.${aoLast}` };
    if (aoTv.connState !== "connected") return { text: "FEED DISCONNECTED", cls: "warn", title: `The market data stream is disconnected; the values shown are the last received.${aoLast}` };
    if (!aoTv.visible) return { text: "FEED IDLE", cls: "", title: `Outside TRADE this page does not subscribe, so no new market data arrives here.${aoLast}` };
    // connected on TRADE but the active ticker not subscribed (trader_view.js activate() after a drop outside TRADE reconnects without re-subscribing)
    if (aoTv.subscribed !== undefined && aoTv.subscribed !== aoSym) return { text: "FEED NOT SUBSCRIBED", cls: "warn", title: `The market data stream is connected, but ${aoSym} is not subscribed on this page; the values shown are the last received.${aoLast}` };
    const aoQ = aoTv.quote == null ? "" : String(aoTv.quote);
    if (aoQ === "FEED UNAVAILABLE") return { text: "FEED UNAVAILABLE", cls: "warn", title: `Trader View shows market data for ${aoSym} as unavailable (the server's answer or a failed load); the values shown are the last received.${aoLast}` };
    if (aoQ === "NO DATA" || aoQ === "INVALID SYMBOL") return { text: "FEED NO DATA", cls: "warn", title: `Trader View shows no market data for ${aoSym}.${aoLast}` };
    const aoT = num(aoNow) != null ? Number(aoNow) : Date.now(), aoSince = num(aoTv.pendingSince);
    if (aoTv.candles === 0 && (aoTv.pendingCandles === false || (aoTv.pendingCandles === true && aoSince != null && aoT - aoSince > PENDING_GRACE_MS))) {
      return { text: "FEED NO DATA", cls: "warn", title: `No candles for ${aoSym} have arrived on this page.${aoLast}` };
    }
    return { text: "FEED CONNECTED", cls: "", title: `The market data stream is connected and ${aoSym} was requested. This cue does not measure how fresh the data is.${aoLast}` };
  }
  // the ENGINE cue: always one segment of one reserved width (product_ui.css), so the first Bot Activity read never moves the bar. "ENGINE —" until this page
  // has read Bot Activity; then the worker's state in the backend's own labels (execution/activity.py WORKER, lower case: a fixed set of words, so every text
  // fits the width) or, when the payload reports a condition (the worker's state, a supervisor error, a preflight that is not READY, a start-up that set
  // Monitor only), the first one and how many more, with the read time. Amber for a reported condition, a state the page does not know, and an old read
  // (a failed read, or one over 30 s old: Bot Activity is read on TRADE only), which reads "last known" in the text itself. The backend's sentences are in
  // the title. It names no trading state and says nothing about exits
  function aoEngineCue(aoAct, aoConn, aoNow) {
    if (!aoAct || typeof aoAct !== "object") {
      // a read that failed before any payload arrived is said, in amber (Final Review m2a2 L-2); never read at all: the neutral placeholder
      if (aoConn && aoConn.error) return { text: "ENGINE · read failed", cls: "warn", title: `The Bot Activity read failed on this page (${String(aoConn.error)}), so the engine state is unknown. ${aoEngineCadence()}` };
      return { text: "ENGINE —", cls: "", title: `The bot engine has not been read on this page yet. ${aoEngineCadence()}` };
    }
    const aoAr = aoAct.auto_run && typeof aoAct.auto_run === "object" ? aoAct.auto_run : {}, aoW = aoAct.worker && typeof aoAct.worker === "object" ? aoAct.worker : {};
    const aoLabel = { RUNNING: "working", IDLE: "idle", STARTING: "starting", STANDBY: "standby", STALE: "stale", ERROR: "error", STOPPED: "not running", DISABLED: "off" };
    const aoState = Object.prototype.hasOwnProperty.call(aoLabel, String(aoW.state)) ? aoLabel[aoW.state] : "";   // only the eight known states have words
    const aoParts = [], aoTitles = [];
    if (["STOPPED", "STALE", "STANDBY", "DISABLED", "ERROR"].includes(aoW.state)) aoParts.push(aoState);
    aoTitles.push(aoW.text ? String(aoW.text) : aoState ? `Worker state: ${aoState}.` : "The Bot Activity read names no worker state this page knows.");
    if (aoAr.supervisor && aoAr.supervisor.last_error) { aoParts.push("supervisor error"); aoTitles.push(`Supervisor error: ${String(aoAr.supervisor.last_error)}`); }
    if (aoAr.preflight && aoAr.preflight.status && aoAr.preflight.status !== "READY") {
      aoParts.push(aoAr.preflight.status === "DEGRADED" ? "preflight degraded" : aoAr.preflight.status === "BLOCKED" ? "preflight blocked" : "preflight unknown");   // QA m2a2 LOW-1: a status the page does not know, in a word that keeps every text within the reserved width
      const aoBlocking = Array.isArray(aoAr.preflight.blocking) ? aoAr.preflight.blocking.map((aoX) => words(aoX)).join(", ") : "";
      aoTitles.push(`Preflight ${words(aoAr.preflight.status)}${aoBlocking ? `: ${aoBlocking}` : ""}.`);
    }
    if (aoAr.startup && aoAr.startup.demoted) { aoParts.push("start-up Monitor only"); aoTitles.push(`Start-up set Monitor only${aoAr.startup.code ? ` (${words(aoAr.startup.code)})` : ""}.`); }
    const aoOkAt = aoConn && aoConn.okAt != null && isFinite(Number(aoConn.okAt)) ? Number(aoConn.okAt) : null;
    const aoOld = !!(aoConn && aoConn.error) || (aoOkAt != null && aoNow - aoOkAt > 30000);
    const aoWhat = aoParts.length ? `${aoParts[0]}${aoParts.length > 1 ? ` +${aoParts.length - 1}` : ""}` : aoState || "unknown";   // a state the page does not know is never called healthy
    return { text: `ENGINE · ${aoOld ? "last known " : ""}${aoWhat} · ${aoOkAt != null ? clockOf(aoOkAt) : "—"}`, cls: aoParts.length || !aoState || aoOld ? "warn" : "",
             title: `${aoTitles.join(" ")}${aoOkAt != null ? " The time shown is when this page last read Bot Activity." : ""}${aoOld ? ` This is the last known state: the Bot Activity read is not current. ${aoEngineCadence()}` : ""}` };
  }
  // loadBotActivity's own cadence (Final Review m2a3 L-7, QA m2a3 I-2): every 2 s while the worker is RUNNING, else every 10 s, on TRADE only. A function
  // declaration, as the block's rule asks (Final Review m2a4 L-2: a const here would not exist yet if mount() ran first)
  function aoEngineCadence() { return "TRADE reads it every 10 s, or every 2 s while a cycle runs."; }
  // a stored time as "HH:MM UTC", with its date in front when it is not today (UTC): a stop or a pause can last days. Never throws
  function aoSinceText(aoIso, aoNow) {
    try {
      const aoD = aoIso ? new Date(aoIso) : null;
      if (!aoD || isNaN(aoD.getTime())) return engineClock(aoIso);
      const aoToday = new Date(num(aoNow) != null ? Number(aoNow) : Date.now()).toISOString().slice(0, 10), aoDay = aoD.toISOString().slice(0, 10);
      return `${aoDay === aoToday ? "" : `${aoDay} `}${engineClock(aoIso)}`;
    } catch (aoE) { return engineClock(aoIso); }
  }
  // Final Review m2a4 FR4-M1 (the invariant, design section 6 item 27): a field is shown as current only while its OWN source read is fresh. Whether the full
  // risk read (the Risk Controls panel's own read of the safety view) is itself fresh, from what risk_controls.js status() exposes: its stale() is "no data, the last read failed
  // (readOk false; status().error is set exactly then), no good read yet, or the last good read older than STALE_MS". status() exposes lastGoodAt, error
  // and now but neither stale() nor STALE_MS, so the 65 s is mirrored here (ao_m2_safety pins it against risk_controls.js). A fresh latch read makes the
  // page "not uncertain" but validates the kill switch only, never the full view's other fields. No status at all: not fresh
  function aoRiskFullFresh(aoRc, aoNow) {
    if (!aoRc || typeof aoRc !== "object") return false;
    const aoAt = num(aoRc.lastGoodAt), aoT = num(aoRc.now) != null ? Number(aoRc.now) : num(aoNow);
    return aoAt != null && aoT != null && !aoRc.error && aoT - aoAt <= 65000;    // risk_controls.js STALE_MS
  }
  // "Emergency Stop active (since, by)": only while a view shows the kill (killOf: never under "uncertain"). Its parts come from their own sources: with a
  // fresh full read, the server view's activated_at, activated_by and reason; when the kill rests on the latch read alone (the full read stale: the J-04
  // overlay, or a stale view that itself shows the kill, FR4-M1), only the latch read's own activated_at, and no actor or reason. aoRc: RiskControls.status()
  function aoKillParts(aoSv, aoNow, aoRc) {
    if (!killOf(aoSv)) return null;
    const aoK = aoSv.kill_switch || {};
    const aoView = aoSv.latch !== true && aoRiskFullFresh(aoRc, aoNow);             // the kill is the fresh full view's own (else the latch read's)
    const aoLatch = aoRc && aoRc.latchKill && aoRc.latchKill.active === true ? aoRc.latchKill : null;
    const aoAt = aoView ? aoK.activated_at : aoLatch ? aoLatch.activated_at : null;
    const aoSince = aoAt ? `since ${aoSinceText(aoAt, aoNow)}` : "";
    const aoBy = aoView && aoK.activated_by ? `set by ${String(aoK.activated_by)}` : "";
    const aoDetail = [aoSince, aoBy].filter(Boolean).join(" · ");
    return { line: `Emergency Stop active${aoDetail ? ` ${aoDetail}` : ""}`, detail: aoDetail, reason: aoView && aoK.reason ? String(aoK.reason) : "" };
  }
  // a failed Paper Bot status read keeps the old data: everything the bar derives from it is last known, until a read succeeds (errAt stays set across a
  // failed action, Final Review m2a3 L-3). A failed action alone (Enable, Stop New Trades) is not a read failure (FR-4). While this tab holds its reads for
  // an Emergency Stop (J-04 aborts them on purpose and the bar already says so) the line waits. A read's age alone marks nothing: once TRADE has mounted
  // the Paper Bot panel, paper_bot.js reads every 10 s in every section (a throttled background tab would make an age line come and go). Before that
  // only POSITIONS reads it (loadPositions): the bar says so (Final Review m2a3 L-1, polled === false), with no cadence (m2a4 L-3: a failed positions read
  // skips the Paper Bot panel's own refresh and sets no error)
  function aoPbModel(aoPb, aoPreempting) {
    if (!aoPb || typeof aoPb !== "object" || !aoPb.data) return { lastKnown: false, text: "" };
    if (aoPbReadFailed(aoPb.error) || aoPb.errAt != null) return { lastKnown: true, text: aoPreempting ? "" : `Paper Bot status: last known · read failed at ${aoPb.errAt != null ? clockOf(aoPb.errAt) : "—"}` };
    if (aoPb.polled === false) {                                                // with when this page first saw the data (Final Review m2a5 L-2): AO's own observation
      const aoSeen = num(aoPb.seenAt) != null ? ` · this read seen at ${clockOf(Number(aoPb.seenAt))}` : "";
      return { lastKnown: false, text: `Paper Bot status: read on POSITIONS only, until TRADE opens${aoSeen}` };
    }
    return { lastKnown: false, text: "" };
  }
  function aoBarNone() { return { feed: null, engine: null, stop: "", pb: "", pbLastKnown: false, sysLastKnown: false }; }
  // the bar's AO model: pure, and never throws (any error gives the neutral model, so statusHtml always renders the Emergency Stop); every field is a string
  // or null, built here
  function aoBarModel(aoBar, aoExec, aoSafety, aoSys) {
    try {
      const aoIn = aoBar && aoBar.ao && typeof aoBar.ao === "object" ? aoBar.ao : null;
      const aoNow = aoIn && num(aoIn.now) != null ? Number(aoIn.now) : Date.now();
      const aoKill = aoKillParts(aoSafety, aoNow, aoIn ? aoIn.rc : null);          // no inputs: no status to prove the view fresh, so no view parts
      // the bar's own Stop outcome line (J-04) speaks while a press is decided: AO's "Emergency Stop active" only with no outcome line (a stop set
      // elsewhere), or its since and by right after the confirmed outcome; never beside "Sending…", NOT confirmed, a noted result or another tab's notice
      const aoOutcome = aoBar && aoBar.outcome ? String(aoBar.outcome) : "";
      const aoStop = !aoKill ? "" : !aoOutcome ? aoKill.line : aoOutcome === "Emergency Stop active" ? aoKill.detail : "";
      if (!aoIn) return Object.assign(aoBarNone(), { stop: String(aoStop) });
      const aoPb = aoPbModel(aoIn.pb, aoIn.preempting === true);
      const aoFeed = aoFeedModel(aoIn.tv, aoNow), aoEng = aoEngineCue(aoIn.act, aoIn.conn, aoNow);
      // a failed Paper Bot read is said on the message line (below the Stop's line, so it never moves the Stop), naming every segment that rests on that
      // read (Final Review m2a2 M-1): PAPER (environment), MARKET (scheduler) and AUTO (mode) always; SYSTEM unless its text comes from the fresh gate
      // alone. In systemModel only a fresh HALTED gate makes SYSTEM's text independent of the executor's fields; with an UNKNOWN or uncertain gate the
      // executor's own stop in the last read still decides between "RISK STATUS …" and "NEW AUTOMATIC ENTRIES STOPPED", so SYSTEM is named. Even then
      // SYSTEM's details below the safety gate line (attention, account, cash flow, reconciliation) rest on the read, so the note says so, whether the
      // details are open or not (QA m2a3 M1)
      // (fresh means the full read's own freshness, FR4-M1: under the latch alone the safety gate line is the stale view's, so SYSTEM is named whole)
      const aoSysFresh = !!(aoSafety && !aoSafety.uncertain && aoSafety.state === "HALTED") && aoRiskFullFresh(aoIn.rc, aoNow);
      const aoSysLk = aoPb.lastKnown === true && !aoSysFresh;
      const aoPbLine = !aoPb.text ? "" : aoPb.lastKnown !== true ? aoPb.text
        : `${aoPb.text} · ${aoSysLk ? "PAPER, MARKET, SYSTEM and AUTO show the last read" : "PAPER, MARKET, AUTO and the SYSTEM details other than the safety gate show the last read"}`;
      return { feed: { text: String(aoFeed.text), cls: String(aoFeed.cls), title: String(aoFeed.title) }, engine: { text: String(aoEng.text), cls: String(aoEng.cls), title: String(aoEng.title) },
               stop: String(aoStop), pb: String(aoPbLine), pbLastKnown: aoPb.lastKnown === true, sysLastKnown: aoSysLk };
    } catch (aoE) { return aoBarNone(); }
  }
  // a page whose Risk Controls panel never mounted (TRADE never opened: the panel mounts with Trader View) has made no risk read at all: it is "not loaded
  // yet", not "could not confirm". Without the module (Node, a failed script) nothing changes. On the status bar's path (systemModel): never throws
  function aoRiskNotLoaded(aoSv) {
    try {
      if (!aoSv || !aoSv.uncertain || aoSv.loading || aoSv.error || aoSv.lastKnown) return false;
      const aoRc = G.RiskControls;
      return !!(aoRc && aoRc.state && typeof aoRc.status === "function" && !aoRc.state.el);
    } catch (aoE) { return false; }
  }
  // a Stop press on this page still being decided (risk_controls.js outcomes.stop: PENDING, NOT confirmed, or a result whose outcome line words it
  // itself): that line speaks, and AO adds no second "Emergency Stop active"
  function aoStopUndecided(aoRc) {
    const aoX = aoRc && aoRc.outcomes ? aoRc.outcomes.stop : null;
    return !!aoX && !(aoX.result === "CONFIRMED" && !aoX.note);
  }
  // the Risk card's daily-loss progress and the stop and pause metadata, as current from a fresh full server view only (otherwise last known, with no time);
  // a missing number is never shown as 0. aoRc: RiskControls.status()
  function aoRiskMeta(aoSv, aoRc, aoNow) {
    const aoOut = { daily: "", meter: null, kill: "", pause: "" };
    try {
      if (!aoSv) return aoOut;
      if (aoSv.uncertain) { if (!checkingSafety(aoSv) && !aoRiskNotLoaded(aoSv)) aoOut.daily = "Daily loss: unknown while the risk status is uncertain."; return aoOut; }
      const aoD = aoSv.daily_loss && typeof aoSv.daily_loss === "object" ? aoSv.daily_loss : {};
      const aoPct = num(aoD.daily_loss_pct), aoThr = num(aoD.threshold_pct), aoTrig = num(aoD.triggered_loss_pct);
      if (aoD.status === "TRIGGERED") {
        // the loss that reached the limit (the latched trigger), then today's loss: a latched halt whose loss has come back never reads "reached: 0.00%"
        aoOut.daily = `Daily loss limit reached${aoTrig != null ? ` at ${aoTrig.toFixed(2)}%` : ""}${aoThr != null ? ` (limit ${aoThr.toFixed(2)}%)` : ""}` +
          `${aoD.triggered_at ? ` since ${aoSinceText(aoD.triggered_at, aoNow)}` : ""}${aoPct != null ? ` · now ${aoPct.toFixed(2)}%` : ""}`;
        if (aoThr != null && aoThr > 0) aoOut.meter = { value: aoThr.toFixed(2), max: aoThr.toFixed(2) };
      } else if (aoD.status === "OK" && aoPct != null && aoThr != null && aoThr > 0) {
        aoOut.daily = `Daily loss ${aoPct.toFixed(2)}% of the ${aoThr.toFixed(2)}% limit`;
        aoOut.meter = { value: Math.min(Math.max(aoPct, 0), aoThr).toFixed(2), max: aoThr.toFixed(2) };
      } else if (aoD.status) aoOut.daily = `Daily loss unavailable${aoD.code ? ` (${words(aoD.code)})` : ""}`;
      const aoKill = aoKillParts(aoSv, aoNow, aoRc), aoP = aoSv.no_new_entries && typeof aoSv.no_new_entries === "object" ? aoSv.no_new_entries : {};
      if (aoKill && !aoStopUndecided(aoRc)) aoOut.kill = `${aoKill.line}${aoKill.reason ? ` · ${aoKill.reason}` : ""}`;
      if (aoP.active === true) aoOut.pause = `New automatic entries paused${aoP.activated_at ? ` since ${aoSinceText(aoP.activated_at, aoNow)}` : ""}${aoP.activated_by ? ` · by ${String(aoP.activated_by)}` : ""}`;
      // the daily loss and the pause are the full view's own fields: current only while the full read itself is fresh (aoRiskFullFresh). Otherwise the page is
      // "not uncertain" only through a fresh latch read (the J-04 overlay, or a stale view that itself shows the kill: Final Review m2a3 FR3-M1, m2a4 FR4-M1),
      // which validates the kill switch alone: both lines read last known with no time (a Stop or Clear POST body may have replaced the view without moving
      // lastGoodAt, m2a4 L-1, so no time is provably theirs) and the meter is dropped; the kill line keeps the latch's own parts (aoKillParts)
      if (!aoRiskFullFresh(aoRc, aoNow)) {
        aoOut.meter = null;
        if (aoOut.daily) aoOut.daily += " · last known, not confirmed by a current full risk read";   // QA m2a5 INFO-2: names the source
        if (aoOut.pause) aoOut.pause += " · last known, not confirmed by a current full risk read";
      }
    } catch (aoE) { return { daily: "", meter: null, kill: "", pause: "" }; }
    return aoOut;
  }
  // what the Risk card's disabled controls depend on, read from this page's memory (the panels' own state; nothing located is pressed). In Node: null
  function aoLegacyNow() {
    if (typeof document === "undefined") return null;
    try {
      const aoRc = rcStatus(), aoPb = G.PaperBot && G.PaperBot.state ? G.PaperBot.state : null;
      return { pending: (aoRc && aoRc.pending) || {}, pbBusy: !!(aoPb && aoPb.busy), riskPanel: !!(G.RiskControls && G.RiskControls.state && G.RiskControls.state.el), botPanel: !!$("tv-bot") };
    } catch (aoE) { return null; }
  }
  // why a Risk card control is disabled: a Paper Auto change still being read back, a request still being sent by the Risk Controls or Paper Bot panel, the
  // first risk read on its way, a panel not loaded yet, or a risk status the server cannot read (Clear needs one). opts.aoLegacy replaces the live read in tests
  function aoControlWhy(aoSafety, aoOpts) {
    try {
      const aoO = aoOpts || {};
      const aoL = aoO.aoLegacy !== undefined ? aoO.aoLegacy : aoLegacyNow();
      const aoPend = (aoL && aoL.pending) || {};
      // a pending request is named as this row's own or another row's (Final Review m2a3 L-7): Pause / Resume are the trading row, Clear the stop row
      const aoRow = (aoOwn, aoOther) => aoPend.stop ? "Available again once the Emergency Stop request has finished."
        : aoOwn ? "The request from this control is still being sent."
        : aoOther ? "Another risk control request is still being sent."
        : checkingSafety(aoSafety) ? "Checking risk controls…"
        : aoL && aoL.riskPanel === false ? "The Risk Controls panel has not loaded yet." : "";
      const aoNone = "The Risk Controls panel does not offer this action right now.";
      const aoUnknown = !!(aoSafety && !aoSafety.uncertain && aoSafety.state === "UNKNOWN");
      const aoResumeRow = !!(aoSafety && !aoSafety.uncertain && aoSafety.no_new_entries && aoSafety.no_new_entries.active === true);   // controlsModel offers Resume here
      // the UNKNOWN state is a field of the full view: quoted in the present only while the full risk read itself is fresh (item 27, Appendix A.3; Final Review
      // m2a5 L-1); certain through the latch alone, it is the last full read's. opts.aoRc replaces RiskControls.status() in tests
      const aoRc = aoO.aoRc !== undefined ? aoO.aoRc : typeof document === "undefined" ? null : rcStatus();
      const aoSays = aoRiskFullFresh(aoRc, Date.now()) ? "it reports the status as unknown." : "the last full risk read reported the status as unknown.";
      const aoRisk = aoRow(aoPend.pause || aoPend.resume, aoPend.clear)
        || (aoUnknown && aoResumeRow ? `Resume needs a risk status the server can read; ${aoSays}` : aoNone);
      const aoClear = aoRow(aoPend.clear, aoPend.pause || aoPend.resume) || (aoUnknown ? `Clear needs a risk status the server can read; ${aoSays}` : aoNone);
      const aoAuto = aoO.autoPending ? "Waiting for the Paper Auto status after the last change."
        : aoL && aoL.pbBusy ? "A Paper Auto request is still being sent."
        : aoL && aoL.botPanel === false ? "The Paper Bot panel has not loaded yet."
        : "The Paper Bot panel does not offer this action right now.";
      return { auto: aoAuto, trading: aoRisk, stop: aoClear };
    } catch (aoE) { return { auto: "", trading: "", stop: "" }; }
  }
  // the Paper Auto row's last-known line; opts.aoBar replaces the live inputs in tests
  function aoPbRowLine(aoOpts) {
    try {
      const aoIn = aoOpts && aoOpts.aoBar !== undefined ? aoOpts.aoBar : aoBarInputs();
      if (!aoIn || typeof aoIn !== "object") return "";
      const aoPb = aoPbModel(aoIn.pb, aoIn.preempting === true);
      return aoPb.lastKnown ? String(aoPb.text || "Paper Bot status: last known.") : "";
    } catch (aoE) { return ""; }
  }
  // Task AO M2a: end of the layout and visibility helpers

  // Task AO M2b (AO-8 keyboard and accessibility): the active section's aria-current, Escape on the shell's own confirmations, Alt+1..4 for the sections,
  // keyboard focus kept across the bar's, the Risk card's, POSITIONS' and ACTIVITY's rebuilds, and the keyboard counterpart of main's pointer press
  // protection. Navigation and focus only: nothing here presses, confirms or dispatches anything, reads a server or starts a timer; Escape only closes, with
  // the Cancel paths' own calls; focus never moves onto a Confirm button by itself. Function declarations only (the block can run before mount)
  //
  // the active section's aria-current: from syncNav through aoSyncNav, so a tab another module switched follows too
  function aoNavCurrent(aoSection) { return NAV.map((aoN) => [aoN.id, aoN.id === aoSection]); }
  function aoNavAria(aoSection) {
    try {
      if (typeof document === "undefined") return;
      const aoCur = new Map(aoNavCurrent(aoSection));
      for (const aoB of document.querySelectorAll("#pui-nav [data-pui-nav]")) {
        if (aoCur.get(aoB.dataset.puiNav) === true) aoB.setAttribute("aria-current", "page"); else aoB.removeAttribute("aria-current");
      }
    } catch (aoE) { /* display only */ }
  }
  // what a key does, read from AO's one key table (aoKeyTable, the rows the keyboard help lists: M2c AC8b.2). The first shell row whose key matches
  // (aoKeyMatch) decides; if any of its ignored codes applies (aoKeyIgnored; an unknown context counts as applying) the key does nothing. { kind:
  // "escape", which: "bar" | "card" | "help" | "expand" }: Escape with the shell's bar or Risk card confirmation open, else with the keyboard help open (M2c
  // D-M2c-3), else with the chart's Expand view on in the default layout (Task AO P1). { kind: "nav", index }: Alt+1..4 (e.code Digit1-4, layout
  // independent; Alt alone, so AltGr = Ctrl+Alt is ignored). { kind: "help" }: "?" opens the keyboard help (M2c). { kind: "tf", move }: an arrow, Home or
  // End on the chart's own timeframe selector (Task AO P1, D-15). Anything else: null. Pure: these four kinds are all it can ever return (no key reaches a
  // trading or safety action, design principle 5); the table's Trader View row is that module's own handler and is never returned here
  function aoKeyAction(aoE, aoCtx) {
    if (!aoE || typeof aoE !== "object") return null;
    const aoC = aoCtx && typeof aoCtx === "object" ? aoCtx : {};
    for (const aoRow of aoKeyTable()) {
      if (aoRow.owner !== "shell") continue;
      const aoHit = aoKeyMatch(aoRow.id, aoE);
      if (aoHit === null) continue;
      if (aoRow.ignored.some((aoCode) => aoKeyIgnored(aoCode, aoE, aoC))) return null;
      if (aoRow.id === "nav") return { kind: "nav", index: aoHit };
      if (aoRow.id === "help") return { kind: "help" };
      if (aoRow.id === "tf") return aoC.selector === true ? { kind: "tf", move: aoHit } : null;   // Task AO P1: only on the chart's own timeframe selector
      if (aoRow.id === "escape") {
        if (aoC.barConfirm === true) return { kind: "escape", which: "bar" };
        if (aoC.cardConfirm === true) return { kind: "escape", which: "card" };
        if (aoC.help === true) return { kind: "escape", which: "help" };
        if (aoC.expanded === true) return { kind: "escape", which: "expand" };   // Task AO P1: last, after the confirmations and the help
      }
      return null;
    }
    return null;
  }
  // the context aoKeyAction needs, read from memory: the key's target, the shell's own confirmations, the legacy panels' armed second clicks
  // (risk_controls.js state.confirmClear, paper_bot.js state.confirmEnable: reads only), a held press (state.pressAt, m2bf), whether the keyboard help is
  // open (M2c), and whether app.js's stock detail window is open (m2c1 L-4: #detail-modal without its "hidden" class, the class app.js toggles; a read)
  function aoKeyContext(aoT) {
    const aoTag = aoT && aoT.tagName ? String(aoT.tagName).toUpperCase() : "";
    const aoRcS = G.RiskControls && G.RiskControls.state ? G.RiskControls.state : null, aoPbS = G.PaperBot && G.PaperBot.state ? G.PaperBot.state : null;
    const aoDm = typeof document !== "undefined" && typeof document.getElementById === "function" ? $("detail-modal") : null;
    const aoSel = !!(aoT && typeof aoT.closest === "function" && aoT.closest(".ao-tf"));   // Task AO P1: the key is on the chart's timeframe selector
    return { editable: aoTag === "INPUT" || aoTag === "TEXTAREA" || aoTag === "SELECT" || !!(aoT && aoT.isContentEditable), barConfirm: !!state.barConfirm,
             cardConfirm: !!state.confirm, legacyArmed: !!(aoRcS && aoRcS.confirmClear) || !!(aoPbS && aoPbS.confirmEnable), held: !!state.pressAt, help: aoHelpIsOpen(),
             modal: !!(aoDm && aoDm.classList && typeof aoDm.classList.contains === "function" && !aoDm.classList.contains("hidden")),
             selector: aoSel, expanded: aoChartExpanded() && aoChartDefaultLayout() };   // Task AO P1 (F4): Expand counts only in the default layout
  }
  function aoOnKeyDown(aoE) {
    try {
      const aoT = aoE && aoE.target;
      // the keyboard counterpart of main's pointer protection (mount: a pointerdown in the bar or the Risk card sets state.pressAt, holding() then defers
      // re-renders for at most 1 s): a Space press on a button there holds until its keyup or a focusout, so the button is not replaced between keydown and
      // the click Space fires on keyup. Enter is not held: its click fires during keydown itself, and a hold would only defer that click's own render
      const aoShellButton = !!(aoT && String(aoT.tagName).toUpperCase() === "BUTTON" && typeof aoT.closest === "function" && aoT.closest("#pui-status, #pui-cards"));
      // m2bf FR-L-2: a repeated Enter (the key held down) on a bar or Risk card button does nothing; the first Enter keeps its native click, so holding Enter
      // on the Stop opens its confirmation once and never toggles it (each repeat would otherwise click the Cancel the focus moved to, then the opener)
      if (aoE && aoE.key === "Enter" && aoE.repeat === true && aoShellButton) { aoE.preventDefault(); return; }
      // M2c D-M2c-14 (m2c1, Final Review m2c L-2): once the help has closed since a held Enter's first keydown (by that Enter on Close or Keyboard help, or
      // by a mouse click during the hold), that Enter's repeats are stopped, so they never reach the element focus returned to; a first keydown starts afresh
      if (aoE && aoE.key === "Enter" && aoE.repeat !== true) aoStore().helpClosedDuringKey = false;
      if (aoE && aoE.key === "Enter" && aoE.repeat === true && aoHelpHeldEnter()) { aoE.preventDefault(); return; }
      if (aoE && aoE.code === "Space" && !aoE.repeat && aoShellButton) {
        const aoAt = Date.now(), aoS = aoStore();
        state.pressAt = aoAt; aoS.keyHold = true; aoS.keyHoldAt = aoAt;           // m2bf FR-L-3(c): the hold's own timestamp, so its release clears only this hold
      }
      const aoA = aoKeyAction(aoE, aoKeyContext(aoT));
      if (!aoA) return;
      // m2bf FR-L-1 (AC-1a): while a press is held in the bar or the Risk card (state.pressAt: main's pointerdown until its pointerup, or the Space hold above
      // until its keyup), Escape does nothing. The dialog stays and the held press decides: closing then would change a state the screen does not show (the
      // re-render waits for the hold) and imply a cancel that the press, released on Confirm, would still override. No preventDefault, no close, no render
      if (aoA.kind === "escape" && state.pressAt) return;
      aoE.preventDefault();
      if (aoA.kind === "escape") {
        if (aoA.which === "help") { aoHelpClose("escape"); return; }              // M2c: the help closes; focus back only from inside it (D-M2c-5)
        if (aoA.which === "expand") { aoChartExpand(false); return; }           // Task AO P1: ends the chart's Expand view (nothing else was open)
        if (aoA.which === "bar") { closeBarConfirm(); renderStatus(); } else { closeConfirm(); renderCards(); }   // the Cancel paths' own calls (onAction): only ever closes
        return;
      }
      if (aoA.kind === "help") { aoHelpOpen(aoT); return; }                       // M2c: "?" opens the keyboard help only; the key's target is its opener
      if (aoA.kind === "tf") { aoTfKey(aoA.move); return; }                       // Task AO P1: the selector's arrow keys choose a timeframe (the chart only)
      const aoNav = NAV[aoA.index];
      go(aoNav.id);                                                                // a user's move, exactly as its nav button: that section's loads, a history entry
      const aoB = aoFindNav(aoNav.id);
      if (aoB) aoB.focus({ preventScroll: true });
    } catch (aoErr) { /* navigation only */ }
  }
  // main's release (mount: pointerup, pointercancel, lostpointercapture set state.pressAt to 0), for a hold this keyboard code set only: state.pressAt is
  // cleared only while it still holds the keyboard hold's own timestamp, so a pointer's hold that started meanwhile is left to main's own listeners
  // (m2bf FR-L-3(c), QA m2b LOW-3)
  function aoOnKeyRelease(aoE) {
    try {
      const aoS = aoStore();
      if (!aoS.keyHold) return;
      if (aoE && aoE.type === "keyup" && aoE.code !== "Space") return;
      aoS.keyHold = false;
      if (state.pressAt === aoS.keyHoldAt) state.pressAt = 0;
      aoS.keyHoldAt = null;
    } catch (aoErr) { /* holding() ages a hold out after 1 s anyway */ }
  }
  // the control that opened a confirmation, remembered from its press (pointer or key) so focus can go back to it when the confirmation closes
  function aoOnPress(aoE) {
    try {
      const aoB = aoE && aoE.target && typeof aoE.target.closest === "function" ? aoE.target.closest("[data-pui]") : null;
      if (!aoB || !aoB.dataset || typeof aoB.closest !== "function") return;
      const aoHost = aoB.closest("#pui-status") ? "status" : aoB.closest("#pui-cards") ? "cards" : null;
      const aoK = String(aoB.dataset.pui || "");
      if (aoHost && aoK && !/(-confirm|cancel)$/.test(aoK)) aoStore().opener[aoHost] = aoK;
    } catch (aoErr) { /* focus only */ }
  }
  // a focusable control's key across a rebuild: its data-pui action, an ACTIVITY filter, a POSITIONS card's Details button, a fold's summary
  function aoFocusKey(aoEl) {
    if (!aoEl || !aoEl.dataset) return null;
    if (aoEl.dataset.pui) return `pui:${aoEl.dataset.pui}`;
    if (aoEl.dataset.puiFilter) return `filter:${aoEl.dataset.puiFilter}`;
    if (aoEl.classList && aoEl.classList.contains("ao-pos-open") && typeof aoEl.closest === "function") {
      const aoCard = aoEl.closest("[data-pui-pos]");
      return aoCard && aoCard.dataset ? `pos:${aoCard.dataset.positionId || aoCard.dataset.puiPos || ""}` : null;
    }
    if (String(aoEl.tagName).toUpperCase() === "SUMMARY" && typeof aoEl.closest === "function") { const aoK = aoFoldKey(aoEl.closest("details")); return aoK ? `fold:${aoK}` : null; }
    return null;
  }
  function aoFindKey(aoHost, aoKey) {
    if (!aoHost || !aoKey || typeof aoHost.querySelectorAll !== "function") return null;
    for (const aoEl of aoHost.querySelectorAll("button, summary")) if (aoFocusKey(aoEl) === aoKey) return aoEl;
    return null;
  }
  function aoFindNav(aoId) {
    if (typeof document === "undefined") return null;
    for (const aoB of document.querySelectorAll("#pui-nav [data-pui-nav]")) if (aoB.dataset.puiNav === aoId) return aoB;
    return null;
  }
  // a confirmation's Cancel button, found by structure (its data-pui ends in "cancel"); never its Confirm
  function aoEscapeTargetIn(aoDlg) {
    if (!aoDlg || typeof aoDlg.querySelectorAll !== "function") return null;
    for (const aoB of aoDlg.querySelectorAll("button")) if (aoB.dataset && /cancel$/.test(String(aoB.dataset.pui || ""))) return aoB;
    return null;
  }
  function aoFocusLost() {
    if (typeof document === "undefined") return false;
    const aoA = document.activeElement;
    return !aoA || aoA === document.body || aoA.isConnected === false;
  }
  // before a host's rebuild: the key of the focused control inside it, "inside:" for a focused element there with no key, or null when focus is not inside
  // the host (m2bf FR-L-3(a): only focus that was inside the host is ever given back)
  function aoFocusSave(aoHost) {
    try {
      if (typeof document === "undefined" || !aoHost || typeof aoHost.contains !== "function") return null;
      const aoA = document.activeElement;
      return aoA && aoA !== aoHost && aoHost.contains(aoA) ? aoFocusKey(aoA) || "inside:" : null;
    } catch (aoE) { return null; }
  }
  // after a host's rebuild. A confirmation that just opened, or whose kind changed (the Risk card's Stop confirmation, then Enable Paper Auto: m2bf
  // FR-L-3(b)): focus to its Cancel, never its Confirm. Otherwise only when the rebuild dropped focus that was inside the host before it (m2bf FR-L-3(a): a
  // confirmation timing out while focus is on the page body never moves focus): a confirmation that just closed gives it back to the control that opened it;
  // any other rebuild gives it back to the same control, and a Confirm button's lost focus goes to its Cancel instead. Focus anywhere else is never taken
  function aoFocusAfter(aoWhich, aoHost, aoSaved) {
    try {
      if (!aoHost || typeof document === "undefined") return;
      const aoS = aoStore();
      const aoKind = aoWhich === "status" ? (state.barConfirm ? "stop-bar" : null) : aoWhich === "cards" ? (state.confirm ? String(state.confirm) : null) : undefined;
      const aoOpen = aoKind === undefined ? null : !!aoKind;
      const aoPrev = aoOpen === null ? null : aoS.open[aoWhich] || null;
      const aoWas = aoOpen === null ? null : !!aoPrev;
      if (aoOpen !== null) aoS.open[aoWhich] = aoKind || false;
      const aoDlg = aoOpen ? aoHost.querySelector("[data-pui-confirm]") : null;
      if (aoOpen && (!aoWas || aoPrev !== aoKind)) { const aoC = aoEscapeTargetIn(aoDlg); if (aoC) aoC.focus({ preventScroll: true }); return; }
      if (!aoSaved || !aoFocusLost()) return;
      const aoKey = aoOpen === false && aoWas ? (aoS.opener[aoWhich] ? `pui:${aoS.opener[aoWhich]}` : null) : aoSaved;
      if (!aoKey) return;
      if (/-confirm$/.test(aoKey)) { const aoC = aoEscapeTargetIn(aoDlg); if (aoC) aoC.focus({ preventScroll: true }); return; }
      const aoT = aoFindKey(aoHost, aoKey);
      if (aoT) aoT.focus({ preventScroll: true });
    } catch (aoE) { /* focus only */ }
  }
  // FR-7 (D-M2b-2): the sticky bar stays above the legacy detail modal (#detail-modal, style.css .modal: fixed, no z-index), so the Emergency Stop stays
  // reachable while it is open; the modal's box starts below the lowest point the bar can reach on screen (the page header's bottom in the page, where the
  // sticky bar sits at the page's top, plus the bar's height; at most the viewport), so its close button is never under the bar. A CSS variable on the
  // modal element only, set from each bar render; product_ui.css uses it above 480 px of height, where the bar is sticky
  function aoModalClearance(aoBar) {
    try {
      if (typeof document === "undefined" || !aoBar) return;
      const aoM = $("detail-modal"), aoHead = q("header.topbar");
      if (!aoM || !aoM.style || typeof aoM.style.setProperty !== "function") return;
      const aoTop = aoHead ? aoHead.getBoundingClientRect().bottom + (Number(G.scrollY) || 0) : 0;
      const aoVh = Number(G.innerHeight) || 0;
      const aoLow = Math.max(0, Math.round(aoTop + (Number(aoBar.offsetHeight) || 0)));
      const aoPx = `${aoVh > 0 ? Math.min(aoLow, aoVh) : aoLow}px`;
      if (aoM.style.getPropertyValue("--ao-bar-bottom") !== aoPx) aoM.style.setProperty("--ao-bar-bottom", aoPx);
    } catch (aoE) { /* display only */ }
  }
  // the wiring, called once from mount(): listeners only (no timer, no read); M2c: then the keyboard help's button and static panel (aoMountHelp)
  function aoMountKeys() {
    try {
      const aoS = aoStore();
      if (aoS.keysMounted || typeof document === "undefined") return;
      aoS.keysMounted = true;
      document.addEventListener("keydown", aoOnKeyDown, true);
      document.addEventListener("keyup", aoOnKeyRelease, true);
      document.addEventListener("focusout", aoOnKeyRelease, true);
      document.addEventListener("click", aoOnPress, true);
      aoMountHelp();                                                             // Task AO M2c (AO-8b): the Keyboard help button and its panel; never throws
    } catch (aoE) { /* the shell works without these */ }
  }
  // Task AO M2b: end of the keyboard and focus helpers

  // Task AO M2c (AO-8b keyboard help): the "Keyboard help" button in the section bar (every section), the "?" key, and one static panel that lists the
  // keys from the same table aoKeyAction reads (AC8b.2), with plain focus guidance and the fixed safety statement. Display and focus only: nothing here
  // presses, confirms or dispatches anything, reads a server, stores anything or starts a timer, and the panel is built with createElement and textContent
  // only (no markup string). It sits inline directly after the section bar (no position, no z-index), so the sticky status bar and its Emergency Stop
  // always paint above it. Function declarations only (the block can run before mount)
  //
  // the one key table. owner "shell": aoKeyAction acts on the row; owner "trader_view.js": that module's own handler (trader_view.js:104-110, pinned by a
  // Node test), listed only. ignored: the codes aoKeyIgnored reads and aoKeyIgnoredText words, in the order the help shows them
  function aoKeyTable() {
    return [
      { id: "escape", owner: "shell", keys: "Escape", does: "Closes the open confirmation without acting (the status bar's first, then the Risk card's); with none open, closes this help; with neither, ends the chart's Expand view (default layout only).", ignored: ["held", "mods"], note: "" },
      { id: "nav", owner: "shell", keys: "Alt+1, Alt+2, Alt+3, Alt+4", does: "Opens TRADE, POSITIONS, ACTIVITY or MORE.", ignored: ["editable", "confirm", "legacy", "repeat", "navmods"], note: "" },
      { id: "help", owner: "shell", keys: "?", does: "Opens this keyboard help.", ignored: ["editable", "confirm", "legacy", "modal", "repeat", "mods", "held", "open"], note: "" },
      { id: "tf", owner: "shell", keys: "Left, Right, Up, Down, Home, End", does: "On the chart's timeframe selector: chooses the previous, next, first or last timeframe (1H, 1D, 1W, 6M, 1Y). It changes the chart only.",
        ignored: ["confirm", "repeat", "mods"], note: "" },
      { id: "search", owner: "trader_view.js", keys: "/", does: "Trader View's own key: puts the cursor in the ticker search while TRADE shows the Trader View. It only moves focus.", ignored: ["textfield", "mods"],
        note: "It also works in a dropdown and while a confirmation is open." },
    ];
  }
  // which table row a key event is (its value: the section index for Alt+N, 0 otherwise), or null. Layout independent where it can be: e.code for Alt+N,
  // the produced character for "?" and "/"
  function aoKeyMatch(aoId, aoE) {
    if (!aoE || typeof aoE !== "object") return null;
    if (aoId === "escape") return aoE.key === "Escape" ? 0 : null;
    if (aoId === "nav") { const aoM = /^Digit([1-4])$/.exec(String(aoE.code || "")); return aoM && aoE.altKey === true ? Number(aoM[1]) - 1 : null; }
    if (aoId === "help") return aoE.key === "?" ? 0 : null;
    if (aoId === "search") return aoE.key === "/" ? 0 : null;
    if (aoId === "tf") { const aoMv = { ArrowLeft: "prev", ArrowUp: "prev", ArrowRight: "next", ArrowDown: "next", Home: "first", End: "last" }; return Object.prototype.hasOwnProperty.call(aoMv, aoE.key) ? aoMv[aoE.key] : null; }
    return null;
  }
  // whether one ignored code applies to a key event in its context. An unknown context field counts as applying, and so does an unknown code: nothing
  function aoKeyIgnored(aoCode, aoE, aoC) {
    const aoX = aoC && typeof aoC === "object" ? aoC : {};
    if (aoCode === "editable") return aoX.editable !== false || !!(aoE && aoE.isComposing);
    if (aoCode === "confirm") return aoX.barConfirm !== false || aoX.cardConfirm !== false;
    if (aoCode === "legacy") return aoX.legacyArmed !== false;
    if (aoCode === "modal") return aoX.modal !== false;
    if (aoCode === "repeat") return !!(aoE && aoE.repeat);
    if (aoCode === "mods") return !!(aoE && (aoE.altKey || aoE.ctrlKey || aoE.metaKey));
    if (aoCode === "navmods") return !!(aoE && (aoE.ctrlKey || aoE.metaKey || aoE.shiftKey));
    if (aoCode === "held") return aoX.held !== false;
    if (aoCode === "open") return aoX.help !== false;
    return true;
  }
  // the words the help shows for each ignored code. "editable" is aoKeyContext's rule (any INPUT, TEXTAREA, SELECT or contenteditable); "textfield" is
  // Trader View's own rule (trader_view.js:107: any INPUT, TEXTAREA or contenteditable, not a dropdown); m2c1 L-4: any input, a checkbox included
  function aoKeyIgnoredText(aoCode) {
    const aoW = { editable: "in a form field (any input, such as a text box or a checkbox, a dropdown or a text area) or an editable field",
                  textfield: "in a form field other than a dropdown (any input, such as a text box or a checkbox, or a text area) or an editable field",
                  confirm: "while a Trading Terminal confirmation is open (the status bar's or the Risk card's)",
                  legacy: "while the Risk Controls panel's Clear or the Paper Bot panel's Enable is armed for its second press",
                  modal: "while the stock detail window is open",
                  repeat: "when the key repeats (held down)", mods: "with Ctrl, Alt or Meta", navmods: "with Ctrl, Shift or Meta",
                  held: "while a mouse button or Space is held down on the status bar or a TRADE card", open: "while this help is already open" };
    return Object.prototype.hasOwnProperty.call(aoW, aoCode) ? aoW[aoCode] : null;
  }
  // the fixed safety statement (D-M2c-9, the owner's final text): one place, used by the panel and asserted word for word by a Node test
  function aoHelpSafety() { return "No keyboard shortcut runs a trading or safety action. Emergency Stop, Clear, Pause, Resume, Paper Auto and the watchlist are only ever changed from this page by pressing their own buttons, and no shortcut places, changes or cancels an order. The Trading Terminal's Emergency Stop and Clear always ask for confirmation first; the Risk Controls panel under View details stops on its first press."; }
  // plain focus guidance, true to M2b and m2bf as built (each sentence pinned by a Node test against the code it describes)
  function aoHelpFocus() {
    return ["Tab and Shift+Tab move between controls; the Trading Terminal's controls show a focus ring.",
            "Focus stays on the same control when the status bar, the TRADE cards, POSITIONS or ACTIVITY refresh, if that control is still there; a focused Confirm's focus goes to its Cancel instead.",
            "When a Trading Terminal confirmation opens (the status bar's or the Risk card's), focus goes to its Cancel button, never to Confirm.",
            "Escape closes that confirmation without acting. When focus was in the confirmation's own area (the status bar for the bar's, the TRADE cards for the Risk card's), it goes back to the button that opened the confirmation; otherwise it stays where it is. Escape does nothing while a mouse button or Space is held down on the status bar or a TRADE card.",
            "No shortcut activates a Confirm button: Escape never confirms, and focus never moves onto a Confirm by itself.",
            "On POSITIONS, each position card opens with Enter or Space on its Details button.",
            "This help closes with Escape, its Close button or the Keyboard help button. Close and the Keyboard help button return focus to where you opened it from, or to the Keyboard help button if that control is gone or cannot take focus; so does Escape while focus is in this help."];
  }
  // what the panel shows, from the table: one row per table row, in its order, with where the key is ignored
  function aoHelpModel(aoTable) {
    const aoRows = Array.isArray(aoTable) ? aoTable : [];
    return { title: "Keyboard help", keysTitle: "Shortcuts", focusTitle: "Moving around with the keyboard", safetyTitle: "Safety",
             rows: aoRows.map((aoR) => {
               const aoWhere = (Array.isArray(aoR.ignored) ? aoR.ignored : []).map(aoKeyIgnoredText).filter(Boolean);
               return { id: String(aoR.id), keys: String(aoR.keys), does: String(aoR.does), ignored: aoWhere.length ? `Ignored ${aoWhere.join("; ")}.` : "", note: String(aoR.note || "") };
             }),
             focus: aoHelpFocus(), safety: aoHelpSafety() };
  }
  // the panel's nodes, built with createElement and textContent only (every text is set as text, never parsed as markup); closed (hidden) until opened
  function aoHelpBuild(aoDoc, aoModel) {
    const aoMk = (aoTag, aoCls, aoText) => { const aoN = aoDoc.createElement(aoTag); if (aoCls) aoN.className = aoCls; if (aoText !== undefined && aoText !== null) aoN.textContent = String(aoText); return aoN; };
    const aoP = aoMk("section", "ao-help");
    aoP.id = "ao-help"; aoP.hidden = true; aoP.tabIndex = -1;
    aoP.setAttribute("role", "dialog"); aoP.setAttribute("aria-modal", "false"); aoP.setAttribute("aria-labelledby", "ao-help-t");
    const aoH = aoMk("h2", "ao-help-title", aoModel.title); aoH.id = "ao-help-t";
    const aoClose = aoMk("button", "pui-link ao-help-close", "Close"); aoClose.type = "button"; aoClose.id = "ao-help-close"; aoClose.setAttribute("aria-label", "Close keyboard help");
    aoP.appendChild(aoH); aoP.appendChild(aoClose);
    aoP.appendChild(aoMk("h3", "ao-help-sub", aoModel.keysTitle));
    const aoList = aoMk("dl", "ao-help-keys");
    for (const aoR of aoModel.rows) {
      const aoDt = aoMk("dt", "ao-help-key", aoR.keys); aoDt.dataset.aoKey = aoR.id;
      aoList.appendChild(aoDt);
      aoList.appendChild(aoMk("dd", "ao-help-does", aoR.does));
      if (aoR.ignored) aoList.appendChild(aoMk("dd", "ao-help-ignored", aoR.ignored));
      if (aoR.note) aoList.appendChild(aoMk("dd", "ao-help-ignored", aoR.note));
    }
    aoP.appendChild(aoList);
    aoP.appendChild(aoMk("h3", "ao-help-sub", aoModel.focusTitle));
    const aoUl = aoMk("ul", "ao-help-focus");
    for (const aoLine of aoModel.focus) aoUl.appendChild(aoMk("li", "", aoLine));
    aoP.appendChild(aoUl);
    aoP.appendChild(aoMk("h3", "ao-help-sub", aoModel.safetyTitle));
    aoP.appendChild(aoMk("p", "ao-help-safety", aoModel.safety));
    return { panel: aoP, close: aoClose };
  }
  function aoHelpIsOpen() { const aoH = aoStore().help; return !!(aoH && aoH.open === true); }
  // opens the help (only ever opens: "?" and the button while closed): focus into the panel, its opener remembered. Never a Confirm as the opener
  function aoHelpOpen(aoFrom) {
    try {
      if (typeof document === "undefined" || aoHelpIsOpen()) return false;
      const aoP = $("ao-help"), aoBtn = $("ao-help-btn");
      if (!aoP || !aoBtn) return false;
      const aoOk = !!aoFrom && aoFrom !== document.body && typeof aoFrom.focus === "function" && !(aoFrom.dataset && /-confirm$/.test(String(aoFrom.dataset.pui || "")));
      aoStore().help = { open: true, opener: aoOk ? aoFrom : aoBtn };
      aoP.hidden = false;
      aoBtn.setAttribute("aria-expanded", "true");
      aoP.focus();
      return true;
    } catch (aoE) { return false; }
  }
  // closes the help. Escape (D-M2c-5): focus goes back to the opener only if it was inside the panel or lost (the page body or nothing); otherwise it
  // stays. Close and the Keyboard help button: always back to the opener. An opener no longer in the page, or one that does not take focus (in a section
  // that is now hidden, m2c1 L-3): the Keyboard help button
  function aoHelpClose(aoHow) {
    try {
      if (typeof document === "undefined" || !aoHelpIsOpen()) return false;
      const aoP = $("ao-help"), aoBtn = $("ao-help-btn");
      const aoA = document.activeElement;
      const aoInside = !aoA || aoA === document.body || !!(aoP && aoP.contains(aoA));
      const aoOpener = aoStore().help.opener;
      aoStore().help = { open: false, opener: null };
      aoStore().helpClosedDuringKey = true;                                        // D-M2c-14: a held Enter's later repeats are stopped
      if (aoP) aoP.hidden = true;
      if (aoBtn) aoBtn.setAttribute("aria-expanded", "false");
      if (aoHow === "escape" && !aoInside) return true;
      const aoTo = aoOpener && aoOpener.isConnected !== false && typeof aoOpener.focus === "function" ? aoOpener : aoBtn;
      if (aoTo) aoTo.focus();
      if (aoBtn && aoTo !== aoBtn && document.activeElement !== aoTo) aoBtn.focus();   // m2c1 L-3: an opener that cannot take focus (a hidden section's)
      return true;
    } catch (aoE) { return false; }
  }
  // D-M2c-14 (m2c1, the reviewer's rule): whether the help has closed since the current Enter's first keydown (aoHelpClose sets the flag, a first Enter
  // keydown clears it). Only those repeats are stopped; a held Enter during which the help did not close (a legacy panel's, a field's, the same button's) is
  // left exactly as it was. A repeat always follows its own first keydown, so the flag is never stale for it
  function aoHelpHeldEnter() { return aoStore().helpClosedDuringKey === true; }
  // the Keyboard help button toggles the help; the panel's Close button closes it
  function aoOnHelpClick(aoE) {
    try {
      const aoT = aoE && aoE.currentTarget;
      if (!aoT) return;
      if (aoT.id === "ao-help-btn") { if (aoHelpIsOpen()) aoHelpClose("button"); else aoHelpOpen(aoT); return; }
      aoHelpClose("close");
    } catch (aoErr) { /* focus only */ }
  }
  // the wiring, called once from aoMountKeys: the button at the end of the section bar (every section) and the closed panel directly after the bar
  function aoMountHelp() {
    try {
      const aoS = aoStore();
      if (aoS.helpMounted || typeof document === "undefined") return;
      const aoNav = $("pui-nav");
      if (!aoNav) return;
      aoS.helpMounted = true;
      aoS.help = { open: false, opener: null };
      const aoTool = document.createElement("span"); aoTool.className = "ao-help-tool";
      const aoBtn = document.createElement("button"); aoBtn.type = "button"; aoBtn.id = "ao-help-btn"; aoBtn.className = "pui-link ao-help-btn"; aoBtn.textContent = "Keyboard help";
      aoBtn.setAttribute("aria-expanded", "false"); aoBtn.setAttribute("aria-controls", "ao-help"); aoBtn.setAttribute("aria-keyshortcuts", "?");
      aoTool.appendChild(aoBtn);
      const aoBuilt = aoHelpBuild(document, aoHelpModel(aoKeyTable()));
      aoNav.appendChild(aoTool);                                                   // the one node AO adds to main's section bar
      aoNav.insertAdjacentElement("afterend", aoBuilt.panel);                      // the closed panel, directly after the section bar
      aoBtn.addEventListener("click", aoOnHelpClick);
      aoBuilt.close.addEventListener("click", aoOnHelpClick);
    } catch (aoE) { /* the shell works without the help */ }
  }
  // Task AO M2c: end of the keyboard help

  // Task AO P1 (Chart and Trade Layout; CHART_UX_DESIGN_NOTE_2026-11-22 with decisions D-1 to D-16): the chart's timeframes 1H, 1D, 1W, 6M and 1Y with honest
  // windows, coverage and states, the chart header and its timeframe selector, the OHLCV legend, the Expand view and the folded watchlist. Display only: the
  // bars come from the page's own 1-minute candles (Trader View's stream) and one GET of the terminal candles route (limit=2000) per symbol switch, cached
  // (a side-effect-free market read, design section 3); nothing subscribes, posts or decides anything, and no control changes. 6M and 1Y have no daily
  // source, so they draw nothing and say so. trader_view.js draws only what aoChartView returns (its aoAttach hook), so no 1-minute bar is ever drawn
  // under a 1W, 6M or 1Y label. The timeframe is the one value stored (this browser only, D-14; aoTfRead / aoTfWrite). Every text reaches the page through
  // textContent (no markup string), no timer: the 2 s tick (aoTick) and the chart's own paints drive it. "ao" names only; function declarations and one
  // constant. P1 fix round (m3p1b): the clock decides "current minute" and "in progress"; a history read unanswered after AO_HISTORY_WAIT_MS is shown as
  // not arrived (checked by the 2 s tick's render, no timer) and Load again supersedes it with exactly one new read; Expand only in the default layout
  //
  const AO_HISTORY_WAIT_MS = 15000;                                            // a history read still unanswered after this is shown as not arrived (Load again)
  function aoTfList() { return ["1H", "1D", "1W", "6M", "1Y"]; }
  function aoMonth(aoI) { return ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][aoI] || "?"; }
  // the page's chart state; overlays is the private overlay registry (D-5): { id, appliesTo(tf), render(bars, tf) }, empty in P1 (AO-2's markers later);
  // gen is each symbol's read generation (raised when Load again supersedes a read), superseded the page's count of superseded reads not yet answered
  function aoChartStore() {
    const aoS = aoStore();
    if (!aoS.chart) aoS.chart = { tf: "1D", tfRead: false, attached: false, cache: {}, loading: {}, error: {}, gen: {}, superseded: 0, sym: null, xTime: null, forced: null, expanded: false, wlOpen: false, win: null, stream: null, nodes: null, overlays: [] };
    return aoS.chart;
  }
  // Trader View's own state (its exported getter: a read)
  function aoTvState() { return G.TraderView && G.TraderView.state ? G.TraderView.state : null; }
  // the timeframe model: the allow-list, 1D for anything else (D-14); 6M and 1Y are kept as chosen and have no bars
  function aoTimeframeModel(aoStored) {
    const aoOk = typeof aoStored === "string" && aoTfList().includes(aoStored);
    const aoTf = aoOk ? aoStored : "1D";
    return { tf: aoTf, valid: aoOk, available: aoTf === "1H" || aoTf === "1D" || aoTf === "1W", interval: aoTf === "1W" ? "15-min bars" : aoTf === "1H" || aoTf === "1D" ? "1-min bars" : null };
  }
  // a bar time (epoch seconds) in New York time; UTC (labelled so) only where the browser has no time zone data
  function aoEtFmt() {
    if (aoEtFmt.v === undefined) {
      try { aoEtFmt.v = new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", weekday: "short", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }); }
      catch (aoE) { aoEtFmt.v = null; }
    }
    return aoEtFmt.v;
  }
  function aoEt(aoSec) {
    if (aoSec == null || !isFinite(Number(aoSec))) return null;
    const aoKey = Number(aoSec), aoMemo = aoEt.m || (aoEt.m = new Map());
    if (aoMemo.has(aoKey)) return aoMemo.get(aoKey);
    const aoD = new Date(aoKey * 1000);
    if (isNaN(aoD.getTime())) return null;
    let aoOut = null;
    const aoF = aoEtFmt();
    if (aoF) {
      try {
        const aoP = {};
        for (const aoX of aoF.formatToParts(aoD)) aoP[aoX.type] = aoX.value;
        const aoH = Number(aoP.hour) % 24, aoM = Number(aoP.minute), aoMo = Number(aoP.month);
        aoOut = { tz: "ET", wd: aoP.weekday, date: `${aoP.year}-${aoP.month}-${aoP.day}`, day: `${Number(aoP.day)} ${aoMonth(aoMo - 1)}`, hm: `${String(aoH).padStart(2, "0")}:${String(aoM).padStart(2, "0")}`,
                  min: aoH * 60 + aoM, y: String(aoP.year), mon: aoMonth(aoMo - 1) };
      } catch (aoE) { aoOut = null; }
    }
    if (!aoOut) {
      const aoIso = aoD.toISOString();
      aoOut = { tz: "UTC", wd: ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][aoD.getUTCDay()], date: aoIso.slice(0, 10), day: `${aoD.getUTCDate()} ${aoMonth(aoD.getUTCMonth())}`, hm: aoIso.slice(11, 16),
                min: aoD.getUTCHours() * 60 + aoD.getUTCMinutes(), y: String(aoD.getUTCFullYear()), mon: aoMonth(aoD.getUTCMonth()) };
    }
    if (aoMemo.size > 20000) aoMemo.clear();
    aoMemo.set(aoKey, aoOut);
    return aoOut;
  }
  // the US regular session by the clock (Monday to Friday, 09:30 <= t < 16:00 New York time; no holiday calendar, as market_real.py's session hint)
  function aoRth(aoP) { return !!aoP && aoP.tz === "ET" && ["Mon", "Tue", "Wed", "Thu", "Fri"].includes(aoP.wd) && aoP.min >= 570 && aoP.min < 960; }
  // the page's minutes: the history read and Trader View's stream, one bar per minute (the stream's own wins), oldest first; malformed rows dropped
  function aoMergeMinutes(aoHist, aoStream) {
    const aoBy = new Map();
    for (const aoList of [aoHist, aoStream]) {
      for (const aoC of Array.isArray(aoList) ? aoList : []) {
        if (!aoC || !isFinite(Number(aoC.time)) || ![aoC.open, aoC.high, aoC.low, aoC.close].every((aoV) => aoV != null && isFinite(Number(aoV)))) continue;
        aoBy.set(Number(aoC.time), aoC);
      }
    }
    return [...aoBy.keys()].sort((aoA, aoB) => aoA - aoB).map((aoT) => aoBy.get(aoT));
  }
  // 15-minute buckets aligned to 15-minute New York boundaries (whole-hour offsets, so time - time % 900): O the first open, H the highest, L the lowest,
  // C the last close, V the sum; a missing minute stays missing (minutes counts the bars in the bucket). The clock decides "in progress": only the last
  // bucket, and only while the clock (aoNowMs) is inside its 15-minute window; a bucket the clock has left, or no clock given, is never in progress
  function aoAggregate15m(aoMinutes, aoNowMs) {
    const aoOut = [];
    let aoK = null;
    for (const aoC of Array.isArray(aoMinutes) ? aoMinutes : []) {
      const aoT = Number(aoC.time), aoStart = aoT - (((aoT % 900) + 900) % 900);
      if (!aoK || aoK.time !== aoStart) {
        aoK = { time: aoStart, open: Number(aoC.open), high: Number(aoC.high), low: Number(aoC.low), close: Number(aoC.close), volume: Number(aoC.volume) || 0, minutes: 1, lastMinute: aoT, bucket: 900, progress: false };
        aoOut.push(aoK);
      } else {
        aoK.high = Math.max(aoK.high, Number(aoC.high)); aoK.low = Math.min(aoK.low, Number(aoC.low)); aoK.close = Number(aoC.close);
        aoK.volume += Number(aoC.volume) || 0; aoK.minutes += 1; aoK.lastMinute = aoT;
      }
    }
    const aoNow = aoNowMs != null && isFinite(Number(aoNowMs)) ? Number(aoNowMs) / 1000 : null;
    if (aoK) aoK.progress = aoNow !== null && aoNow >= aoK.time && aoNow < aoK.time + 900;
    return aoOut;
  }
  // the window each timeframe shows (D-3, D-4). Real data: 1H the 60 one-minute slots ending at the current minute; 1D the regular session of the newest New
  // York date that has one; 1W the regular sessions of the newest five such dates, in 15-minute buckets. The simulator has no exchange sessions (its minutes
  // run around the clock): 1H the same clock window, 1D its newest 390 minutes, 1W all its minutes. 6M and 1Y: nothing
  function aoSelectWindow(aoBars, aoTf, aoMode, aoNowMs) {
    const aoAll = Array.isArray(aoBars) ? aoBars : [], aoReal = aoMode === "real", aoNow = Number(aoNowMs) / 1000;
    const aoOut = { tf: aoTf, real: aoReal, minutes: [], bars: [], days: [], ext: false, partial: false };
    if (aoTf !== "1H" && aoTf !== "1D" && aoTf !== "1W") return aoOut;
    if (aoTf === "1H") {
      const aoEnd = Math.floor(aoNow / 60) * 60, aoStart = aoEnd - 59 * 60;
      aoOut.minutes = aoAll.filter((aoC) => Number(aoC.time) >= aoStart && Number(aoC.time) <= aoEnd);
      aoOut.ext = aoReal && aoOut.minutes.some((aoC) => !aoRth(aoEt(aoC.time)));
    } else if (!aoReal) {
      aoOut.minutes = aoTf === "1D" ? aoAll.slice(-390) : aoAll.slice();
    } else {
      const aoIn = aoAll.filter((aoC) => aoRth(aoEt(aoC.time)));
      const aoDays = [...new Set(aoIn.map((aoC) => aoEt(aoC.time).date))].sort();
      aoOut.days = aoTf === "1D" ? aoDays.slice(-1) : aoDays.slice(-5);
      aoOut.minutes = aoIn.filter((aoC) => aoOut.days.includes(aoEt(aoC.time).date));
    }
    aoOut.bars = aoTf === "1W" ? aoAggregate15m(aoOut.minutes, aoNowMs) : aoOut.minutes.slice();
    aoOut.partial = aoTf === "1W" && aoOut.minutes.length > 0 && (!aoReal || aoOut.days.length < 5);
    return aoOut;
  }
  // the coverage line under the legend: what the window holds, never more
  function aoCoverageText(aoWin, aoNowMs) {
    if (!aoWin || !Array.isArray(aoWin.minutes) || !aoWin.minutes.length) return "";
    const aoM = aoWin.minutes, aoF = aoEt(aoM[0].time), aoL = aoEt(Number(aoM[aoM.length - 1].time) + 60);
    if (!aoF || !aoL) return "";
    if (aoWin.tf === "1H") return `Last hour · ${aoM.length} of 60 minutes have bars${aoWin.ext ? " · includes extended hours" : ""}`;
    if (aoWin.tf === "1D") {
      if (!aoWin.real) return `SIMULATED · latest ${aoM.length} minutes (no exchange sessions)`;
      const aoToday = aoEt(Number(aoNowMs) / 1000);
      return `${aoToday && aoToday.date === aoF.date ? "Today" : "Last session"} · ${aoF.wd} ${aoF.day} · regular session 09:30–16:00 ${aoF.tz}`;
    }
    if (aoWin.tf === "1W") {
      if (!aoWin.real) return `1W · SIMULATED · ${aoF.day} ${aoF.hm} → ${aoL.day} ${aoL.hm} ${aoF.tz} · ${Math.floor(aoM.length / 60)} h ${aoM.length % 60} min of simulated minutes (no trading sessions)`;
      // the true cause (F5): the page's own read of the latest 2000 one-minute bars (extended hours included), and a first session cut after its open
      return `1W · showing ${aoF.day} ${aoF.hm} → ${aoL.day} ${aoL.hm} ${aoF.tz} · ${aoWin.days.length} of 5 trading days have bars${aoF.min > 570 ? ` · first day from ${aoF.hm}` : ""} (the chart reads the latest 2000 one-minute bars, extended hours included; the feed keeps about 5 calendar days)`;
    }
    return "";
  }
  // the chart's state, in this order: UNAVAILABLE (6M, 1Y), LEGACY (main's own empty state speaks: chartModel CLOSED, NO_DATA or DISCONNECTED), ERROR (the
  // history read failed and nothing is cached), ERROR (the read is unanswered after AO_HISTORY_WAIT_MS by the clock: Load again, or at the cap of superseded
  // reads no button and the reason), LOADING, EMPTY (the window holds no bar), OK. AO's states never toggle body.pui-chart-empty
  function aoChartStateModel(aoX) {
    const aoI = aoX && typeof aoX === "object" ? aoX : {};
    const aoTf = aoTimeframeModel(aoI.tf).tf, aoSym = aoI.sym ? String(aoI.sym) : "this ticker";
    if (aoTf === "6M" || aoTf === "1Y") {
      return { kind: "UNAVAILABLE", title: `${aoTf} history is not available in this build.`,
               text: `The app has only ~5 days of 1-minute bars and no daily-bar source yet, so no ${aoTf === "6M" ? "6-month" : "1-year"} chart is shown, and none is substituted.`, act: "show1d", actText: "Show 1D" };
    }
    if (["CLOSED", "NO_DATA", "DISCONNECTED"].includes(aoI.legacyKind)) return { kind: "LEGACY", title: "", text: "", act: null, actText: "" };
    if (!aoI.cached && aoI.error) {
      return { kind: "ERROR", title: "Chart history did not load.", text: `Couldn't load chart history (${String(aoI.error)}). Nothing shown is from another timeframe.`, act: "reload", actText: "Load again" };
    }
    if (!aoI.cached && !!aoI.loadingSince && Number(aoI.now) - Number(aoI.loadingSince) >= AO_HISTORY_WAIT_MS) {
      if (aoI.capped !== false) {                                                // at the cap (or not known): no button, and why
        return { kind: "ERROR", title: "Chart history did not arrive within 15 s.",
                 text: "Nothing shown is from another timeframe. Load again is not offered while an earlier chart history read on this page has not answered.", act: null, actText: "" };
      }
      return { kind: "ERROR", title: "Chart history did not arrive within 15 s.", text: "Nothing shown is from another timeframe.", act: "reload", actText: "Load again" };
    }
    if (!aoI.cached || aoI.legacyKind === "LOADING") {
      const aoLong = !!aoI.loadingSince && Number(aoI.now) - Number(aoI.loadingSince) > PENDING_GRACE_MS;
      return { kind: "LOADING", title: `Loading ${aoTf} · ${aoSym}…`, text: aoLong ? "Chart history is taking longer than 8 s to load." : "", act: null, actText: "" };
    }
    if (!(Number(aoI.count) > 0)) {
      if (aoTf === "1H") return { kind: "EMPTY", title: "No bars in the last hour.", text: aoI.sessionOpen === false ? "Market closed: try 1D (last session)." : `No 1-minute bars for ${aoSym} in the last 60 minutes.`, act: "show1d", actText: "Show 1D" };
      return { kind: "EMPTY", title: `No ${aoI.real ? "regular-session " : ""}bars for ${aoSym} in the minute history.`, text: "", act: aoTf === "1D" ? null : "show1d", actText: aoTf === "1D" ? "" : "Show 1D" };
    }
    return { kind: "OK", title: "", text: "", act: null, actText: "" };
  }
  // freshness (D-12): STALE when Trader View's stream is not connected, or when the newest bar ended more than 5 minutes ago by this browser's clock while that
  // bar is from today's regular session and the session is open by the clock (the simulator: at any time). Otherwise the last bar's time and age
  function aoStaleModel(aoX) {
    const aoI = aoX && typeof aoX === "object" ? aoX : {};
    const aoP = aoI.last != null ? aoEt(aoI.last) : null, aoNow = Number(aoI.now) / 1000;
    const aoBar = aoP ? `last bar ${aoP.hm} ${aoP.tz}` : "no bar yet";
    if (aoI.conn !== "connected") return { stale: true, text: `STALE · stream disconnected · ${aoBar}` };
    if (!aoP) return { stale: false, text: aoBar };
    const aoAge = Math.max(0, aoNow - (Number(aoI.last) + 60)), aoMin = Math.floor(aoAge / 60), aoToday = aoEt(aoNow);
    const aoOpen = aoRth(aoToday), aoLive = aoI.real ? aoOpen && !!aoToday && aoToday.date === aoP.date : true;
    if (aoLive && aoAge > 300) return { stale: true, text: `STALE · ${aoBar} · ${aoMin} min ago` };
    if (!aoLive) return { stale: false, text: `${aoBar} ${aoP.wd} · ${aoOpen ? "no bar from today's session yet" : "market closed"} (clock-based)` };
    return { stale: false, text: `${aoBar} · ${aoMin < 1 ? "under 1 min" : `${aoMin} min`} ago` };
  }
  // the OHLCV legend for one bar: a minute (time in New York) or a 15-minute bucket (its window, its minutes, in progress). The clock (aoNowMs, the
  // render's) decides both live labels: "current minute" only for the newest bar, not final, whose minute is the clock's current minute; "in progress" only
  // for the bucket aoAggregate15m marked so, while the clock is still inside its window (a paint long ago never keeps it); no clock given: neither label
  function aoLegendText(aoK, aoNewest, aoNowMs) {
    if (!aoK) return "";
    const aoNowS = aoNowMs != null && isFinite(Number(aoNowMs)) ? Number(aoNowMs) / 1000 : null, aoNowMin = aoNowS === null ? null : Math.floor(aoNowS / 60);
    const aoLive = aoK.progress === true && aoNowS !== null && aoNowS >= Number(aoK.time) && aoNowS < Number(aoK.time) + 900;
    const aoNum = (aoV) => (aoV == null || !isFinite(Number(aoV)) ? "—" : Number(aoV).toFixed(2));
    const aoVol = isFinite(Number(aoK.volume)) ? Math.round(Number(aoK.volume)).toLocaleString("en-US") : "—";
    const aoP = aoEt(aoK.time);
    let aoWhen = aoP ? `${aoP.wd} ${aoP.day} ${aoP.hm} ${aoP.tz}` : "—";
    if (aoK.bucket === 900 && aoP) {
      const aoE = aoEt(Number(aoK.time) + 840);
      aoWhen = `${aoP.wd} ${aoP.day} ${aoP.hm}–${aoE ? aoE.hm : "?"} ${aoP.tz} · 15-min bucket · ${aoK.minutes} of 15 minutes have bars${aoLive ? " · in progress" : ""}`;
    } else if (aoNewest && aoK.final === false && aoNowMin !== null && Math.floor(Number(aoK.time) / 60) === aoNowMin) aoWhen += " · current minute";
    return `O ${aoNum(aoK.open)} H ${aoNum(aoK.high)} L ${aoNum(aoK.low)} C ${aoNum(aoK.close)} V ${aoVol} · ${aoWhen}`;
  }
  // the axis and crosshair labels in New York time (D-7): kind 0-4 are Lightweight Charts' tick mark types (year, month, day, time, time with seconds)
  function aoTimeFormat(aoSec, aoKind) {
    const aoP = aoEt(aoSec);
    if (!aoP) return "";
    if (aoKind === 0) return aoP.y;
    if (aoKind === 1) return aoP.mon;
    if (aoKind === 2) return aoP.day;
    if (aoKind === 3 || aoKind === 4) return aoP.hm;
    return `${aoP.wd} ${aoP.day} ${aoP.hm} ${aoP.tz}`;
  }
  // the stored timeframe (D-14): the two storage lines, each inside try / catch; anything invalid or unreadable is 1D, and nothing is written on a read
  function aoTfRead() {
    try { return aoTimeframeModel(G.localStorage.getItem("pui.chart.timeframe")).tf; } catch (aoE) { return "1D"; }
  }
  function aoTfWrite(aoTf) {
    try { G.localStorage.setItem("pui.chart.timeframe", aoTimeframeModel(aoTf).tf); } catch (aoE) { /* this page view keeps the choice */ }
  }
  // a symbol switch: one history read per switch, a read under 60 s old reused (design section 3); the hovered bar, the folded watchlist and any earlier failure reset
  function aoChartSymbol(aoSym) {
    const aoC = aoChartStore();
    if (aoSym === aoC.sym) return;
    aoC.sym = aoSym; aoC.xTime = null; aoC.wlOpen = false;
    if (aoSym) aoC.error[aoSym] = null;
    const aoOld = aoSym ? aoC.cache[aoSym] : null;
    if (aoOld && Date.now() - aoOld.at >= 60000) delete aoC.cache[aoSym];
  }
  // the view trader_view.js draws: the timeframe's bars from the cached history and the stream's minutes; nothing at all for 6M, 1Y, or while no history
  // for this symbol has arrived (LOADING, ERROR)
  function aoChartView(aoList, aoSym) {
    const aoC = aoChartStore(), aoTv = aoTvState();
    aoChartSymbol(aoSym || null);
    aoC.stream = Array.isArray(aoList) ? aoList : [];
    const aoHist = aoSym && aoC.cache[aoSym] ? aoC.cache[aoSym].bars : null;
    if (!aoTimeframeModel(aoC.tf).available || !aoHist) { aoC.win = { tf: aoC.tf, sym: aoSym || null, real: !!(aoTv && aoTv.mode === "real"), minutes: [], bars: [], days: [], ext: false, partial: false }; return []; }
    const aoWin = aoSelectWindow(aoMergeMinutes(aoHist, aoC.stream), aoC.tf, aoTv && aoTv.mode, Date.now());
    aoWin.sym = aoSym;
    aoC.win = aoWin;
    return aoWin.bars;
  }
  // after each paint: the history read when this symbol has none yet (one per switch), the overlay registry, the header, legend and states
  function aoChartAfter(aoBars, aoSym) {
    const aoC = aoChartStore();
    if (aoSym && aoTimeframeModel(aoC.tf).available && !aoC.cache[aoSym] && !aoC.loading[aoSym] && !aoC.error[aoSym]) aoChartLoad(aoSym);
    for (const aoO of aoC.overlays) { try { if (aoO.appliesTo(aoC.tf)) aoO.render(aoBars, aoC.tf); } catch (aoE) { /* display only */ } }
    aoChartRender();
  }
  // the one read: a GET of the terminal candles route with limit=2000 (market data only, no write, no evaluation); at most 8 symbols kept. The read keeps
  // the symbol's generation it started under: once Load again has superseded it (aoChartLoadAgain raised the generation), its answer, success or failure,
  // is ignored entirely (no cache, no error, no flag, no repaint); only the page's count of superseded unanswered reads goes down
  function aoChartLoad(aoSym) {
    const aoC = aoChartStore(), aoGen = aoC.gen[aoSym] || 0;
    const aoLate = () => (aoC.gen[aoSym] || 0) !== aoGen;
    aoC.loading[aoSym] = Date.now();
    getJson(`/api/terminal/candles/${encodeURIComponent(aoSym)}?limit=2000`)
      .then((aoD) => {
        if (aoLate()) return;
        aoC.cache[aoSym] = { at: Date.now(), bars: Array.isArray(aoD && aoD.candles) ? aoD.candles : [] };
        const aoKeep = Object.keys(aoC.cache).sort((aoA, aoB) => aoC.cache[aoB].at - aoC.cache[aoA].at).slice(8);
        for (const aoOld of aoKeep) delete aoC.cache[aoOld];
      })
      .catch((aoErr) => { if (!aoLate()) aoC.error[aoSym] = String((aoErr && aoErr.message) || "request failed"); })
      .then(() => {
        if (aoLate()) { aoC.superseded = Math.max(0, (Number(aoC.superseded) || 0) - 1); return; }   // a superseded read has answered: nothing else changes
        aoC.loading[aoSym] = 0; const aoTv = aoTvState(); if (aoTv && aoTv.active === aoSym) aoChartRepaint(); else aoChartRender();
      });
  }
  // the page's superseded history reads that have not answered: with one, Load again is not offered and refused, so a Load again chain never has more than
  // 2 unanswered reads (that one and the current one; each holds one of the browser's connections); the cap lifts once it answers
  function aoChartCapped() { return (Number(aoChartStore().superseded) || 0) >= 1; }
  // Load again (one manual read per press), re-checked here and never trusted from the button. A failed read: its failure is cleared and the chart redrawn,
  // so the guarded read in aoChartAfter runs once (as before). A read still unanswered after AO_HISTORY_WAIT_MS by the clock (aoNowMs): it is superseded
  // (the symbol's generation raised, so its late answer is ignored; the in-flight flag cleared) and the redraw starts exactly one new read through the same
  // guard. Anything else (a read inside the deadline, history cached, 6M or 1Y, the cap reached) sends nothing
  function aoChartLoadAgain(aoSym, aoNowMs) {
    const aoC = aoChartStore();
    if (!aoSym || !aoTimeframeModel(aoC.tf).available || aoC.cache[aoSym]) { aoChartRender(); return false; }
    if (aoC.error[aoSym]) { aoC.error[aoSym] = null; aoChartRepaint(); return true; }
    const aoAt = Number(aoC.loading[aoSym]) || 0;
    if (!aoAt || !(Number(aoNowMs) - aoAt >= AO_HISTORY_WAIT_MS) || aoChartCapped()) { aoChartRender(); return false; }
    aoC.gen[aoSym] = (aoC.gen[aoSym] || 0) + 1;
    aoC.superseded = (Number(aoC.superseded) || 0) + 1;
    aoC.loading[aoSym] = 0;
    aoChartRepaint();
    return true;
  }
  // Trader View redraws the active ticker's minutes through the view (trader_view.js aoRepaint), then the header follows
  function aoChartRepaint() {
    try { if (G.TraderView && typeof G.TraderView.aoRepaint === "function") G.TraderView.aoRepaint(); } catch (aoE) { /* display only */ }
    aoChartRender();
  }
  function aoChartExpanded() { return aoChartStore().expanded === true; }
  // the default layout (body.pui-collapsed, the class main's setCollapsed sets): a read of the page; no document, no default layout
  function aoChartDefaultLayout() { return typeof document !== "undefined" && !!document.body && document.body.classList.contains("pui-collapsed"); }
  // Expand (D-6): the chart takes the full width at the same height, the watchlist is hidden and the Risk, Agent and Position cards follow below the chart
  // in that order (F1); only in the default layout (F4: View details hides the button and refuses it; an Expand already on stays on there, so going back
  // shows what the user left); never turned on while a status bar or Risk card confirmation is open; not stored
  function aoChartExpand(aoOn) {
    const aoC = aoChartStore();
    if (aoOn && (state.barConfirm || state.confirm)) return false;                 // Escape reaches here only with no confirmation open (aoKeyAction's order)
    if (aoOn && !aoChartDefaultLayout()) return false;                             // F4: View details keeps the Stage 5.5 layout
    aoC.expanded = !!aoOn;
    aoChartRender();
    return true;
  }
  // a user's choice of timeframe: stored, then the chart redrawn through the view (a read follows only when this symbol has no history yet)
  function aoTfSelect(aoTf) {
    const aoM = aoTimeframeModel(aoTf);
    if (!aoM.valid) return false;
    const aoC = aoChartStore();
    aoC.tf = aoM.tf; aoC.xTime = null;
    aoTfWrite(aoM.tf);
    aoChartRepaint();
    return true;
  }
  // the selector's arrow keys (aoKeyAction kind "tf", D-15): the previous, next, first or last timeframe, chosen and focused (a radio group)
  function aoTfKey(aoMove) {
    const aoC = aoChartStore(), aoL = aoTfList(), aoI = aoL.indexOf(aoC.tf);
    const aoNext = aoMove === "first" ? 0 : aoMove === "last" ? aoL.length - 1 : (aoI + (aoMove === "prev" ? -1 : 1) + aoL.length) % aoL.length;
    aoTfSelect(aoL[aoNext]);
    const aoB = aoC.nodes && aoC.nodes.radios ? aoC.nodes.radios[aoL[aoNext]] : null;
    if (aoB && typeof aoB.focus === "function") aoB.focus({ preventScroll: true });
    return aoL[aoNext];
  }
  function aoChartCrosshair(aoT) { aoChartStore().xTime = aoT == null ? null : Number(aoT); aoChartRender(); }
  // the header, legend and state overlay: AO's own nodes, built with createElement and textContent only
  function aoChartBuild(aoDoc) {
    const aoMk = (aoTag, aoCls, aoText) => { const aoN = aoDoc.createElement(aoTag); if (aoCls) aoN.className = aoCls; if (aoText != null) aoN.textContent = String(aoText); return aoN; };
    const aoHead = aoMk("div", "ao-chart-head");
    const aoName = aoMk("span", "ao-chart-title", "—"), aoSrc = aoMk("span", "ao-chart-src", ""), aoFresh = aoMk("span", "ao-chart-fresh", ""), aoPw = aoMk("span", "ao-chart-pw ao-off", "PARTIAL WEEK");
    const aoGroup = aoMk("div", "ao-tf");
    aoGroup.setAttribute("role", "radiogroup"); aoGroup.setAttribute("aria-label", "Chart timeframe");
    const aoRadios = {};
    for (const aoTf of aoTfList()) {
      const aoB = aoMk("button", "ao-tf-btn", aoTf);
      aoB.type = "button"; aoB.tabIndex = -1; aoB.dataset.aoTf = aoTf;
      aoB.setAttribute("role", "radio"); aoB.setAttribute("aria-checked", "false");
      aoGroup.appendChild(aoB);
      aoRadios[aoTf] = aoB;
    }
    const aoWl = aoMk("button", "ao-chart-tool ao-chart-wl", "Watchlist ▾");
    aoWl.type = "button"; aoWl.dataset.aoAct = "wl"; aoWl.setAttribute("aria-expanded", "false");
    const aoExp = aoMk("button", "ao-chart-tool ao-chart-exp", "⤢ Expand");
    aoExp.type = "button"; aoExp.dataset.aoAct = "expand"; aoExp.setAttribute("aria-pressed", "false");
    for (const aoN of [aoName, aoSrc, aoFresh, aoPw, aoGroup, aoWl, aoExp]) aoHead.appendChild(aoN);
    const aoLeg = aoMk("div", "ao-chart-legend ao-off"), aoOhlc = aoMk("div", "ao-leg-ohlc", ""), aoCov = aoMk("div", "ao-leg-cov", "");
    aoLeg.appendChild(aoOhlc); aoLeg.appendChild(aoCov);
    const aoSt = aoMk("div", "ao-chart-state ao-off");
    aoSt.setAttribute("role", "status"); aoSt.dataset.aoChartState = "OK";
    const aoStH = aoMk("h3", "ao-chart-state-t", ""), aoStP = aoMk("p", "ao-chart-state-p", ""), aoAct = aoMk("button", "ao-chart-tool ao-chart-act ao-off", "");
    aoAct.type = "button";
    aoSt.appendChild(aoStH); aoSt.appendChild(aoStP); aoSt.appendChild(aoAct);
    return { head: aoHead, name: aoName, src: aoSrc, fresh: aoFresh, pw: aoPw, group: aoGroup, radios: aoRadios, wl: aoWl, exp: aoExp, legend: aoLeg, ohlc: aoOhlc, cov: aoCov,
             state: aoSt, stH: aoStH, stP: aoStP, act: aoAct };
  }
  function aoSetText(aoEl, aoS) { if (aoEl && aoEl.textContent !== aoS) aoEl.textContent = aoS; }
  function aoSetAttr(aoEl, aoK, aoV) { if (aoEl && aoEl.getAttribute(aoK) !== aoV) aoEl.setAttribute(aoK, aoV); }
  // places AO's nodes once Trader View's chart exists (TRADE shown): the header before the chart frame (.tv-chart-wrap), the legend and the state overlay inside
  // it, then the view attached. Returns whether the chart is ready
  function aoChartEnsure() {
    if (typeof document === "undefined" || activeLegacyTab() !== "trader" || !G.TraderView || typeof G.TraderView.aoAttach !== "function") return false;
    const aoC = aoChartStore();
    const aoWrap = q("#tv-body .tv-chart-wrap");
    if (!aoWrap) return false;
    if (!aoC.tfRead) { aoC.tf = aoTfRead(); aoC.tfRead = true; }
    if (!aoC.nodes || !aoC.nodes.head.isConnected) {
      aoC.nodes = aoChartBuild(document);
      aoWrap.insertAdjacentElement("beforebegin", aoC.nodes.head);
      aoWrap.appendChild(aoC.nodes.legend);
      aoWrap.appendChild(aoC.nodes.state);
      aoC.nodes.head.addEventListener("click", aoOnChartClick);
      aoC.nodes.state.addEventListener("click", aoOnChartClick);
      aoC.attached = false;
    }
    if (!aoC.attached) {
      const aoAtt = G.TraderView.aoAttach({ view: aoChartView, after: aoChartAfter, crosshair: aoChartCrosshair, timeFormat: aoTimeFormat });
      aoC.attached = !!aoAtt;
    }
    return true;
  }
  function aoChartTick() {
    try { if (aoChartEnsure()) aoChartRender(); } catch (aoE) { /* display only: the chart keeps working without AO's header */ }
  }
  // the header's and the overlay's buttons: a timeframe, Show 1D, Load again (aoChartLoadAgain: at most one manual read, re-checked by the clock), Expand, Watchlist
  function aoOnChartClick(aoE) {
    try {
      const aoB = aoE && aoE.target && typeof aoE.target.closest === "function" ? aoE.target.closest("[data-ao-tf], [data-ao-act]") : null;
      if (!aoB || !aoB.dataset) return;
      if (aoB.dataset.aoTf) { aoTfSelect(aoB.dataset.aoTf); return; }
      const aoC = aoChartStore(), aoAct = aoB.dataset.aoAct, aoTv = aoTvState();
      if (aoAct === "show1d") aoTfSelect("1D");
      else if (aoAct === "reload") aoChartLoadAgain(aoTv && aoTv.active, Date.now());
      else if (aoAct === "expand") { if (!(state.barConfirm || state.confirm)) aoChartExpand(!aoC.expanded); }
      else if (aoAct === "wl") { aoC.wlOpen = !aoC.wlOpen; aoChartRender(); }
    } catch (aoErr) { /* display only */ }
  }
  // what the header, legend and overlay show, from memory only
  function aoChartModel(aoC, aoTv, aoNow) {
    const aoSym = (aoTv && aoTv.active) || aoC.sym || "", aoReal = !!(aoTv && aoTv.mode === "real"), aoMod = aoTimeframeModel(aoC.tf);
    const aoWin = aoC.win && aoC.win.sym === (aoSym || null) && aoC.win.tf === aoC.tf ? aoC.win : null;
    const aoCount = aoC.forced === "EMPTY" ? 0 : aoWin ? aoWin.bars.length : 0;
    const aoSt = aoChartStateModel({ tf: aoC.tf, sym: aoSym, real: aoReal, legacyKind: state.chartKind, cached: !!(aoSym && aoC.cache[aoSym]), loadingSince: aoC.loading[aoSym] || 0,
                                     error: aoC.error[aoSym] || null, count: aoCount, now: aoNow, sessionOpen: aoReal ? aoRth(aoEt(aoNow / 1000)) : null, capped: aoChartCapped() });
    const aoLastC = aoTv && aoTv.lastCandle ? aoTv.lastCandle.time : null;
    let aoFresh = aoStaleModel({ conn: aoTv ? aoTv.connState : null, last: aoLastC, now: aoNow, real: aoReal });
    if (aoC.forced === "STALE" && !aoFresh.stale) aoFresh = { stale: true, text: `STALE · ${aoFresh.text}` };
    const aoTz = (aoEt(aoNow / 1000) || { tz: "ET" }).tz;
    const aoBars = aoWin ? aoWin.bars : [];
    const aoHover = aoC.xTime != null ? aoBars.find((aoK) => Number(aoK.time) === aoC.xTime) : null;
    const aoShown = aoHover || (aoBars.length ? aoBars[aoBars.length - 1] : null);
    const aoSrc = G.TraderRender && typeof G.TraderRender.sourceView === "function" && aoTv ? G.TraderRender.sourceView(aoTv.mode, "") : null;
    return { sym: aoSym, tf: aoC.tf, state: aoSt, fresh: aoFresh, count: aoCount,
             title: `${aoSym || "—"} · ${aoC.tf} · ${aoMod.interval || "daily bars not available"} · ${aoTz}`, source: aoSrc && aoSrc.label ? String(aoSrc.label) : "",
             legend: aoSt.kind === "OK" ? aoLegendText(aoShown, aoShown === aoBars[aoBars.length - 1], aoNow) : "", coverage: aoSt.kind === "OK" ? aoCoverageText(aoWin, aoNow) : "",
             partial: aoSt.kind === "OK" && !!(aoWin && aoWin.partial), confirm: !!(state.barConfirm || state.confirm), expanded: aoC.expanded === true, wlOpen: aoC.wlOpen === true };
  }
  function aoChartRender() {
    try {
      const aoC = aoChartStore(), aoN = aoC.nodes;
      if (!aoN || typeof document === "undefined") return null;
      const aoM = aoChartModel(aoC, aoTvState(), Date.now());
      aoSetText(aoN.name, aoM.title);
      aoSetText(aoN.src, aoM.source);
      aoN.src.classList.toggle("ao-off", !aoM.source);
      aoSetText(aoN.fresh, aoM.fresh.text);
      aoSetAttr(aoN.fresh, "title", aoM.fresh.text);
      aoN.fresh.classList.toggle("ao-stale", aoM.fresh.stale);
      aoN.pw.classList.toggle("ao-off", !aoM.partial);
      for (const aoTf of aoTfList()) {
        const aoB = aoN.radios[aoTf], aoOn = aoTf === aoM.tf;
        aoSetAttr(aoB, "aria-checked", aoOn ? "true" : "false");
        aoB.classList.toggle("ao-on", aoOn);
        if (aoB.tabIndex !== (aoOn ? 0 : -1)) aoB.tabIndex = aoOn ? 0 : -1;
      }
      aoSetAttr(aoN.exp, "aria-pressed", aoM.expanded ? "true" : "false");
      if (aoN.exp.disabled !== aoM.confirm) aoN.exp.disabled = aoM.confirm;          // D-6: no Expand change while a confirmation is open
      aoSetAttr(aoN.wl, "aria-expanded", aoM.wlOpen ? "true" : "false");
      aoSetText(aoN.ohlc, aoM.legend);
      aoSetText(aoN.cov, aoM.coverage);
      aoN.legend.classList.toggle("ao-off", !aoM.legend);
      const aoOver = aoM.state.kind !== "OK" && aoM.state.kind !== "LEGACY";
      aoN.state.classList.toggle("ao-off", !aoOver);
      if (aoN.state.dataset.aoChartState !== aoM.state.kind) aoN.state.dataset.aoChartState = aoM.state.kind;
      aoSetText(aoN.stH, aoOver ? aoM.state.title : "");
      aoSetText(aoN.stP, aoOver ? aoM.state.text : "");
      aoSetText(aoN.act, aoOver && aoM.state.act ? aoM.state.actText : "");
      if ((aoN.act.dataset.aoAct || "") !== (aoOver && aoM.state.act ? aoM.state.act : "")) aoN.act.dataset.aoAct = aoOver && aoM.state.act ? aoM.state.act : "";
      aoN.act.classList.toggle("ao-off", !(aoOver && aoM.state.act));
      if (document.body.classList.contains("ao-expanded") !== aoM.expanded) document.body.classList.toggle("ao-expanded", aoM.expanded);
      if (document.body.classList.contains("ao-wl-open") !== aoM.wlOpen) document.body.classList.toggle("ao-wl-open", aoM.wlOpen);
      return aoM;
    } catch (aoE) { return null; }
  }
  // harness and tests: a display-only fixture for the EMPTY overlay and the STALE badge (null: the live state), and what the chart's window holds
  function aoChartForce(aoKind) { const aoC = aoChartStore(); aoC.forced = aoKind === "EMPTY" || aoKind === "STALE" ? aoKind : null; aoChartRender(); return aoC.forced; }
  function aoChartDebug() {
    const aoC = aoChartStore(), aoTv = aoTvState() || {}, aoSym = aoTv.active || null;
    const aoRow = (aoK) => [Number(aoK.time), Number(aoK.open), Number(aoK.high), Number(aoK.low), Number(aoK.close), Number(aoK.volume) || 0];
    const aoMin = aoSym && aoC.cache[aoSym] ? aoMergeMinutes(aoC.cache[aoSym].bars, aoC.stream) : [];
    const aoWin = aoC.win || {};
    return { tf: aoC.tf, sym: aoSym, mode: aoTv.mode || "", now: Date.now(), cached: !!(aoSym && aoC.cache[aoSym]), minutes: aoMin.map(aoRow), bars: (aoWin.bars || []).map(aoRow),
             days: aoWin.days || [], partial: !!aoWin.partial, coverage: aoCoverageText(aoC.win, Date.now()), expanded: aoC.expanded === true };
  }
  // Task AO P1: end of the chart timeframes

  // Task AO P2 (portfolio overview; TASK_AO_P2_SCOPE_AND_DESIGN_2026-11-22 sections 1 to 7, owner decisions OD-P2-1 to OD-P2-6 and OD-P2-8, option a each):
  // one AO section, #ao-pf "Portfolio overview", directly before main's #pui-positions on POSITIONS. Display only: it is built from what this page already
  // holds (the executor's positions, the Paper Bot status, the account's positions and the unified payload that main's own POSITIONS cycle reads), with
  // createElement and textContent only (no markup string). No request, no timer, no listener, no write to the shell's state, no P/L total and no sum of any
  // kind: every value shown is the server's own string, and a missing value reads "not reported", never 0.00. The four ownership groups are never merged,
  // PAPER and REAL equity are two separate cells, a SYNTHETIC source is never called REAL, and a source without data reads "unknown, not zero". aoTick calls
  // aoPfTick every 2 s; it acts only on POSITIONS and rebuilds only when one of its inputs is a different object or value than at the last build (OD-P2-6 a)
  const AO_PF_TEXT = { head: "Portfolio overview", note: "Read only. Every value is the server's. Nothing here places, changes or cancels an order. Times UTC.",
                       foot: "No P/L totals. Bot P/L shows a number only when verified; otherwise 'P/L unverified' or 'P/L unknown'. Broker- and gateway-reported values are shown per row with their source and time, and are never added together.",
                       r3: "No recovery acknowledgement exists for these positions yet; this version does not record one.",
                       manual: "Paper orders placed by hand in this app are not told apart by the server, so they appear in this group.",
                       unknown: "unknown, not zero", none: "not reported", failed: "Portfolio overview could not be displayed" };
  // the four ownership groups, always in this order and never merged (OD-P2-1 a); an ownership value outside them gets its own group
  const AO_PF_GROUPS = [["BOT_MANAGED", "Bot-managed"], ["EXTERNAL", "Not opened by the bot"], ["NEEDS_REVIEW", "Needs a look"], ["USER_MANAGED", "User managed"]];
  const AO_PF_PAPER_KIND = { BOT: "BOT_MANAGED", BOT_ENTRY: "BOT_MANAGED", EXTERNAL: "EXTERNAL", NEEDS_REVIEW: "NEEDS_REVIEW" };   // the account's management value -> its group
  const AO_PF_COLS = { bot: ["Symbol", "Qty", "Side", "Avg entry", "Current", "Market value", "Bot-record P/L", "Broker-reported unrealized P/L", "Status"],
                       paper: ["Symbol", "Qty", "Side", "Avg entry", "Current", "Market value", "Broker-reported unrealized P/L", "Status"],
                       real: ["Symbol", "Qty", "Avg cost", "Current", "Market value", "Gateway-reported unrealized P/L", "Sector"] };
  // AO's own store for this section: the section node, the last inputs, the folds' open state, when this page first saw the executor's current positions read
  function aoPfStore() {
    const aoS = aoStore();
    if (!aoS.pf) aoS.pf = { forced: null, last: null, el: null, open: {}, folds: {}, posSeen: null, posSeenAt: null, builds: 0 };
    return aoS.pf;
  }
  // a table lookup by the server's value, own keys only (a value such as "constructor" is not a key of the table)
  function aoPfPick(aoMap, aoK) { return aoK != null && Object.prototype.hasOwnProperty.call(aoMap, aoK) ? aoMap[aoK] : undefined; }
  // the server's value as text: null or empty is "not reported", never 0.00; nothing is reformatted or computed
  function aoPfVal(aoX) { return aoX == null || aoX === "" ? AO_PF_TEXT.none : String(aoX); }
  function aoPfAt(aoIso) { return aoIso ? `${day(aoIso)} ${hms(aoIso)} UTC` : "time not reported"; }
  function aoPfHm(aoMs) { const aoD = new Date(Number(aoMs)); return aoMs == null || isNaN(aoD.getTime()) ? "time not known" : `${aoD.toISOString().slice(11, 16)} UTC`; }
  // the user-managed source's account type in words: REAL, or SYNTHETIC (never called REAL), or unknown
  function aoPfKindWord(aoRs) {
    if (!aoRs) return "account type unknown";
    if (aoRs.account_type === "REAL") return "REAL";
    if (aoRs.account_type === "SYNTHETIC") return "SYNTHETIC (not a real account)";
    return `${aoPfVal(aoRs.account_type)} (account type not recognised)`;
  }
  // a payload this page does not hold: read failed, reading, or not read yet; each is unknown, not zero
  function aoPfNoData(aoErr, aoBusy, aoSince) {
    if (aoErr && aoBusy) return { kind: "LOADING", tone: "warn", text: `Reading again… (started ${aoPfHm(aoSince)}); the last read failed (${String(aoErr)}): ${AO_PF_TEXT.unknown}.` };
    if (aoErr) return { kind: "ERROR", tone: "err", text: `Read failed (${String(aoErr)}): ${AO_PF_TEXT.unknown}.` };
    if (aoBusy) return { kind: "LOADING", tone: "", text: `Reading… (started ${aoPfHm(aoSince)}): ${AO_PF_TEXT.unknown}.` };
    return { kind: "LOADING", tone: "", text: `Not read yet on this page: ${AO_PF_TEXT.unknown}.` };
  }
  // B. the sources strip: the Alpaca PAPER account, the user-managed account, the bot records, the unified view; each names its state and time
  function aoPfPaperSource(aoV, aoErr) {
    const aoTitle = aoV && aoV.account_label ? String(aoV.account_label) : "Alpaca PAPER account";
    if (!aoV) { const aoN = aoPfNoData(aoErr, false, null); return { key: "paper", title: aoTitle, state: aoN.kind, tone: aoN.tone, lines: [aoN.text] }; }
    const aoFr = aoV.freshness || {};
    const aoLines = [`${aoPfVal(aoV.state)}${aoFr.label ? ` · ${aoFr.label}` : ""}`, aoV.refreshed_at ? `read at ${aoPfAt(aoV.refreshed_at)}` : "no read time reported"];
    if (aoV.message) aoLines.push(String(aoV.message));
    if (aoV.state !== "LOADED") { aoLines.push(`Positions ${AO_PF_TEXT.unknown}.`); return { key: "paper", title: aoTitle, state: "UNAVAILABLE", tone: "err", lines: aoLines }; }
    const aoStale = !!aoFr.status && aoFr.status !== "FRESH";
    return { key: "paper", title: aoTitle, state: aoStale ? "STALE" : "OK", tone: aoStale ? "warn" : "", lines: aoLines };
  }
  function aoPfRealSource(aoU, aoErr, aoBusy, aoSince) {
    const aoRs = realSource(aoU);
    if (!aoU) { const aoN = aoPfNoData(aoErr, aoBusy, aoSince); return { key: "real", title: "User-managed account (read only)", state: aoN.kind, tone: aoN.tone, lines: [aoN.text, "Read only · not an execution broker"] }; }
    if (!aoRs) return { key: "real", title: "User-managed account (read only)", state: "UNAVAILABLE", tone: "err", lines: [`No user-managed source in the payload: ${AO_PF_TEXT.unknown}.`] };
    const aoKnown = aoRs.state === "LOADED" || aoRs.state === "STALE";
    const aoLines = [`${aoPfKindWord(aoRs)} · ${aoPfPick(RH_STATE, aoRs.state) || aoPfVal(aoRs.state)}`, aoRs.refreshed_at ? `read at ${aoPfAt(aoRs.refreshed_at)}` : "no read time reported"];
    if (aoRs.message) aoLines.push(String(aoRs.message));
    aoLines.push("Read only · not an execution broker");
    if (!aoKnown) aoLines.push(`Holdings ${AO_PF_TEXT.unknown}.`);
    const aoTone = aoRs.state === "STALE" ? "warn" : aoRs.state === "ERROR" || aoRs.state === "AUTH_REQUIRED" ? "err" : "";
    return { key: "real", title: aoRs.label ? String(aoRs.label) : "User-managed account (read only)", state: aoKnown ? (aoRs.state === "STALE" ? "STALE" : "OK") : "UNAVAILABLE", tone: aoTone, lines: aoLines };
  }
  function aoPfBotSource(aoPos, aoErr, aoSeenAt, aoExec) {
    const aoTitle = "Bot records (executor)", aoPb = aoExec ? "Paper Bot status: in this page's memory" : "Paper Bot status: not read yet on this page";
    if (!aoPos) { const aoN = aoPfNoData(aoErr, false, null); return { key: "bot", title: aoTitle, state: aoN.kind, tone: aoN.tone, lines: [aoN.text, aoPb] }; }
    const aoAll = Array.isArray(aoPos.positions) ? aoPos.positions.filter(Boolean) : [];
    const aoCount = `${aoAll.filter((aoP) => aoP.state !== "CLOSED").length} open · ${aoAll.filter((aoP) => aoP.state === "CLOSED").length} closed`;
    if (aoErr) return { key: "bot", title: aoTitle, state: "STALE", tone: "warn", lines: [`Last read failed: ${String(aoErr)} Showing an earlier read, first shown at ${aoPfHm(aoSeenAt)}.`, aoCount, aoPb] };
    return { key: "bot", title: aoTitle, state: "OK", tone: "", lines: [`Read OK · first shown at ${aoPfHm(aoSeenAt)}`, aoCount, aoPb] };
  }
  function aoPfUnifiedSource(aoU, aoErr, aoBusy, aoSince) {
    if (!aoU) { const aoN = aoPfNoData(aoErr, aoBusy, aoSince); return { key: "unified", title: "Unified exposure", state: aoN.kind, tone: aoN.tone, lines: [aoN.text] }; }
    const aoSt = aoPfPick(UNI_STATE, aoU.state) || [aoPfVal(aoU.state), "bad"];
    const aoLines = [`${aoSt[0]} · requested at ${aoPfHm(aoSince)} by this page`].concat((Array.isArray(aoU.disclosure) ? aoU.disclosure : []).map((aoD) => String(aoD)));
    return { key: "unified", title: "Unified exposure", state: aoPfVal(aoU.state), tone: aoSt[1] === "warn" ? "warn" : aoSt[1] === "ok" ? "" : "err", lines: aoLines };
  }
  // C. the money summary: the server's own values, PAPER and REAL equity in two cells, never one total
  function aoPfMoney(aoU, aoErr, aoBusy, aoSince) {
    if (!aoU) return { status: aoPfNoData(aoErr, aoBusy, aoSince), cells: [], note: "" };
    const aoEx = aoU.exposure || {}, aoEq = aoU.equity || {}, aoRs = realSource(aoU);
    const aoPaper = (Array.isArray(aoU.sources) ? aoU.sources : []).find((aoS) => aoS && aoS.account_type === "PAPER") || null;
    const aoKnown = Array.isArray(aoEx.known_sources) ? aoEx.known_sources : [];
    const aoPe = aoEq.paper || {}, aoRe = aoEq.real_external || null, aoWord = aoPfKindWord(aoRs);
    const aoMeasure = aoRs && aoRs.account_type === "REAL" ? aoPfVal(aoEx.measure) : "GROSS (absolute position values of the known accounts)";
    const aoCells = [
      { key: "equity-paper", k: "Equity · PAPER", v: `${aoPfVal(aoPe.equity)}${aoPe.as_of ? ` · as of ${aoPfAt(aoPe.as_of)}` : ""}` },
      { key: "equity-real", k: `Equity · ${aoWord}`, v: aoRe ? `${aoPfVal(aoRe.equity)}${aoRe.as_of ? ` · as of ${aoPfAt(aoRe.as_of)}` : ""}`
        : `unknown (${aoRs ? `${aoPfVal(aoRs.label)}: ${aoPfPick(RH_STATE, aoRs.state) || aoPfVal(aoRs.state)}` : "not in the payload"})` },
      { key: "invested", k: "Known invested value", v: `${aoPfVal(aoEx.total_market_value)} · ${aoMeasure}${aoEx.basis === "KNOWN_SOURCES_ONLY" ? " (known sources only)" : ""}` }];
    const aoBy = aoEx.by_ownership || {};
    for (const [aoK, aoT] of AO_PF_GROUPS) {
      const aoFrom = aoK === "USER_MANAGED" ? aoRs : aoPaper, aoHas = aoPfPick(aoBy, aoK);
      aoCells.push({ key: `own-${aoK}`, k: `By ownership · ${aoT}`, v: aoHas != null ? String(aoHas) : aoFrom && aoKnown.includes(aoFrom.source) ? "none" : AO_PF_TEXT.unknown });
    }
    for (const aoK of Object.keys(aoBy)) if (!AO_PF_GROUPS.some((aoG) => aoG[0] === aoK)) aoCells.push({ key: `own-${aoK}`, k: `By ownership · unrecognised (${aoK})`, v: aoPfVal(aoBy[aoK]) });
    const aoTypes = aoEx.by_account_type || {}, aoTk = Object.keys(aoTypes);
    if (!aoTk.length) aoCells.push({ key: "type", k: "By account type", v: aoEx.basis === "KNOWN_SOURCES_ONLY" ? `none in the known sources; the others are ${AO_PF_TEXT.unknown}` : "none" });
    for (const aoK of aoTk) aoCells.push({ key: `type-${aoK}`, k: `By account type · ${aoK}`, v: aoPfVal(aoTypes[aoK]) });
    aoCells.push({ key: "largest", k: "Largest", v: aoEx.largest ? `${aoPfVal(aoEx.largest.symbol)} · ${aoEx.largest.weight_pct == null || aoEx.largest.weight_pct === "" ? AO_PF_TEXT.none : `${aoEx.largest.weight_pct}%`}` : "none" });
    aoCells.push({ key: "top5", k: "Top 5", v: aoEx.top5_pct == null || aoEx.top5_pct === "" ? AO_PF_TEXT.none : `${aoEx.top5_pct}%` });
    aoCells.push({ key: "unvalued", k: "Unvalued rows", v: `${Array.isArray(aoEx.unvalued) ? aoEx.unvalued.length : 0} (no usable price; left out of the values)` });
    return { status: null, cells: aoCells, note: aoEq.note ? String(aoEq.note) : "" };
  }
  // the executor's own records by symbol: the Paper Bot cards and the open positions of the positions read (memory only)
  function aoPfBotRecords(aoExec, aoPosData) {
    const aoOut = new Map();
    for (const aoC of (aoExec && Array.isArray(aoExec.cards) ? aoExec.cards : [])) if (aoC && aoC.symbol) aoOut.set(String(aoC.symbol).toUpperCase(), { card: aoC, pos: null });
    for (const aoP of (aoPosData && Array.isArray(aoPosData.positions) ? aoPosData.positions : [])) {
      if (!aoP || !aoP.symbol || aoP.state === "CLOSED") continue;
      const aoK = String(aoP.symbol).toUpperCase(), aoR = aoOut.get(aoK) || { card: null, pos: null };
      if (!aoR.pos) aoR.pos = aoP;
      aoOut.set(aoK, aoR);
    }
    return aoOut;
  }
  // a bot row's own P/L label, by the executor's pnl_status (positionModel: VERIFIED shows pnl_display, else P/L unverified, P/L unknown, or unknown when unpriced)
  function aoPfBotPnl(aoRec, aoLimits) {
    if (!aoRec) return "no open bot record";
    const aoPm = positionModel(aoRec.card, aoRec.pos, aoLimits);
    return aoPm.open ? String(aoPm.pnl) : "no open bot record";
  }
  // D. the ownership groups, each its own table, never merged: the account's positions by their management, the executor's records that have no account row,
  // and the user-managed account's rows from the unified payload
  function aoPfGroups(aoI) {
    const aoV = aoI.acctPos, aoU = aoI.unified, aoRs = realSource(aoU), aoRecs = aoPfBotRecords(aoI.exec, aoI.posData);
    const aoName = aoV && aoV.account_label ? String(aoV.account_label) : "Alpaca PAPER account";
    const aoLoaded = !!aoV && aoV.state === "LOADED" && Array.isArray(aoV.positions), aoFr = (aoV && aoV.freshness) || {};
    const aoPaperStatus = !aoV ? aoPfNoData(aoI.acctPosError, false, null)
      : !aoLoaded ? { kind: "UNAVAILABLE", tone: "err", text: `${aoPfVal(aoV.message || aoV.state)} Positions ${AO_PF_TEXT.unknown}.` }
      : aoFr.status && aoFr.status !== "FRESH" ? { kind: "STALE", tone: "warn", text: `Stale: ${aoPfVal(aoV.message)}` } : null;
    const aoKnownReal = !!aoRs && (aoRs.state === "LOADED" || aoRs.state === "STALE");
    const aoRealStatus = !aoU ? aoPfNoData(aoI.unifiedError, aoI.unifiedBusy, aoI.unifiedReadAt)
      : !aoRs ? { kind: "UNAVAILABLE", tone: "err", text: `No user-managed source in the payload: ${AO_PF_TEXT.unknown}.` }
      : !aoKnownReal ? { kind: "UNAVAILABLE", tone: aoRs.state === "ERROR" || aoRs.state === "AUTH_REQUIRED" ? "err" : "", text: `${aoPfPick(RH_STATE, aoRs.state) || aoPfVal(aoRs.state)}. ${aoRs.message ? `${aoRs.message} ` : ""}Holdings ${AO_PF_TEXT.unknown}.` }
      : aoRs.state === "STALE" ? { kind: "STALE", tone: "warn", text: `Stale: ${aoPfVal(aoRs.message)} · values from ${aoPfAt(aoRs.refreshed_at)}` } : null;
    const aoWord = aoPfKindWord(aoRs), aoAt = aoV && aoV.refreshed_at ? `${hms(aoV.refreshed_at)} UTC` : "time not reported";
    const aoFoot = `${aoRs && aoRs.account_type === "REAL" ? "Real money, read only" : aoRs && aoRs.account_type === "SYNTHETIC" ? "Synthetic data, not a real account" : "Read only"}: the bot never trades, exits or resizes these holdings. This account is not an execution broker.`;
    const aoOut = [], aoBy = {};
    const aoGroup = (aoKey, aoTitle, aoKind, aoStatus, aoEmpty) => { if (!aoBy[aoKey]) { aoBy[aoKey] = { key: aoKey, title: aoTitle, kind: aoKind, cols: AO_PF_COLS[aoKind], rows: [], notes: [], status: aoStatus, empty: aoEmpty }; aoOut.push(aoBy[aoKey]); } return aoBy[aoKey]; };
    for (const [aoK, aoT] of AO_PF_GROUPS) {
      if (aoK === "USER_MANAGED") aoGroup(aoK, `${aoT} · ${aoWord} · read only`, "real", aoRealStatus, `None in ${aoRs ? aoPfVal(aoRs.label) : "this account"}.`);
      else aoGroup(aoK, `${aoT} · ${aoName}`, aoK === "BOT_MANAGED" ? "bot" : "paper", aoPaperStatus, `None in the ${aoName}.`);
    }
    const aoBotRows = new Set(), aoAcctSyms = new Set();
    for (const aoP of (aoLoaded ? aoV.positions : [])) {
      if (!aoP) continue;
      const aoSym = String(aoP.symbol == null ? "" : aoP.symbol), aoUp = aoSym.toUpperCase();
      const aoK = aoPfPick(AO_PF_PAPER_KIND, aoP.management) || `PAPER:${aoPfVal(aoP.management)}`;
      const aoG = aoBy[aoK] || aoGroup(aoK, `Unrecognised ownership (${aoPfVal(aoP.management)}) · ${aoName}`, "paper", aoPaperStatus, "");
      const aoCells = [aoPfVal(aoP.symbol), aoPfVal(aoP.qty), aoPfVal(aoP.side), aoPfVal(aoP.avg_entry_price), aoPfVal(aoP.current_price), aoPfVal(aoP.market_value)];
      const aoBroker = `${aoPfVal(aoP.unrealized_pl)} (${aoName}, ${aoAt})`;
      aoAcctSyms.add(aoUp);
      if (aoK === "BOT_MANAGED") { aoBotRows.add(aoUp); aoG.rows.push({ symbol: aoSym, account: "PAPER", cells: aoCells.concat([aoPfBotPnl(aoRecs.get(aoUp), aoI.limits), aoBroker, aoPfVal(aoP.management_label)]) }); }
      else aoG.rows.push({ symbol: aoSym, account: "PAPER", cells: aoCells.concat([aoBroker, aoPfVal(aoP.management_label)]) });
      if (aoP.management_text && !aoG.notes.includes(String(aoP.management_text))) aoG.notes.push(String(aoP.management_text));
    }
    for (const [aoUp, aoR] of aoRecs) {                                          // the executor's open records with no bot row in the account snapshot
      const aoPm = positionModel(aoR.card, aoR.pos, aoI.limits);
      if (!aoPm.open || aoBotRows.has(aoUp)) continue;
      const aoMiss = aoAcctSyms.has(aoUp) ? "the account snapshot lists this symbol in another group" : aoLoaded ? "not in the account snapshot" : "account quantity unknown (account not loaded)";
      aoBy.BOT_MANAGED.rows.push({ symbol: aoUp, account: "PAPER", record: true, cells: [aoUp, aoMiss, AO_PF_TEXT.none, aoPfVal(aoPm.entry === "—" ? null : aoPm.entry), aoPfVal(aoPm.current === "—" ? null : aoPm.current),
                                                                                AO_PF_TEXT.none, String(aoPm.pnl), AO_PF_TEXT.none, `Bot record only · ${aoPfVal(aoPm.status)} · ${aoPfVal(aoPm.shares)} shares (bot record)`] });
    }
    const aoClosed = (aoI.posData && Array.isArray(aoI.posData.positions) ? aoI.posData.positions : []).filter((aoP) => aoP && aoP.state === "CLOSED");
    aoBy.BOT_MANAGED.notes.push(!aoI.posData ? `Closed paper trades (bot records): ${aoPfNoData(aoI.posError, false, null).text}`
      : `Closed paper trades (bot records): ${aoClosed.filter((aoP) => aoP.pnl_status === "VERIFIED").length} verified · ${aoClosed.filter((aoP) => aoP.pnl_status === "UNVERIFIED").length} unverified · ${aoClosed.filter((aoP) => aoP.pnl_status !== "VERIFIED" && aoP.pnl_status !== "UNVERIFIED").length} unknown P/L. No total is shown.`);
    aoBy.EXTERNAL.notes.push(AO_PF_TEXT.manual, AO_PF_TEXT.r3);
    for (const aoR of (aoU && Array.isArray(aoU.rows) ? aoU.rows : [])) {
      if (!aoR || aoR.account_type === "PAPER") continue;
      const aoG = aoR.ownership === "USER_MANAGED" ? aoBy.USER_MANAGED : aoGroup(`OTHER:${aoPfVal(aoR.ownership)}`, `Unrecognised ownership (${aoPfVal(aoR.ownership)}) · ${aoWord} · read only`, "real", aoRealStatus, "");
      const aoSrc = `${aoPfVal(aoR.account_label || (aoRs && aoRs.label))}, ${aoR.refreshed_at ? `${hms(aoR.refreshed_at)} UTC` : "time not reported"}`;
      aoG.rows.push({ symbol: String(aoR.symbol == null ? "" : aoR.symbol), account: aoPfVal(aoR.account_type),
                      cells: [aoPfVal(aoR.symbol), aoPfVal(aoR.quantity), aoPfVal(aoR.average_entry_price), aoPfVal(aoR.current_price), aoPfVal(aoR.market_value), `${aoPfVal(aoR.unrealized_pl)} (${aoSrc})`, aoPfVal(aoR.sector)] });
    }
    for (const aoG of aoOut) if (aoG.kind === "real") aoG.notes.push(aoFoot);
    return aoOut;
  }
  // E. exposure: the server's by-symbol table (its own weight_pct), the sectors and the unclassified value, and its warnings verbatim
  function aoPfExposure(aoU, aoErr, aoBusy, aoSince) {
    if (!aoU) return { status: aoPfNoData(aoErr, aoBusy, aoSince), symbols: [], sectors: [], unclassified: "", warnings: [] };
    const aoEx = aoU.exposure || {}, aoPct = (aoX) => (aoX == null || aoX === "" ? AO_PF_TEXT.none : `${aoX}%`);
    const aoSymbols = (Array.isArray(aoEx.by_symbol) ? aoEx.by_symbol : []).filter(Boolean).map((aoS) => ({ symbol: String(aoS.symbol == null ? "" : aoS.symbol), duplicate: !!aoS.duplicate,
      cells: [aoPfVal(aoS.symbol), aoPfVal(aoS.gross_quantity), `${aoPfVal(aoS.gross_market_value)}${aoS.fully_valued === false ? " (part unvalued)" : ""}`, aoPct(aoS.weight_pct),
              `${(Array.isArray(aoS.accounts) ? aoS.accounts : []).filter(Boolean).map((aoA) => `${aoPfVal(aoA.account_type)} ${aoPfVal(aoA.quantity)} (${aoPfPick(OWN_TXT, aoA.ownership) || aoPfVal(aoA.ownership)})`).join("; ")}${aoS.duplicate ? " · held in more than one account" : ""}`] }));
    const aoSectors = (Array.isArray(aoEx.by_sector) ? aoEx.by_sector : []).filter(Boolean).map((aoS) => ({ symbol: String(aoS.sector == null ? "" : aoS.sector), cells: [aoPfVal(aoS.sector), aoPfVal(aoS.market_value), aoPct(aoS.weight_pct)] }));
    const aoWarn = (Array.isArray(aoU.warnings) ? aoU.warnings : []).filter(Boolean).map((aoW) => ({ level: aoPfVal(aoW.level), code: aoPfVal(aoW.code), text: aoPfVal(aoW.text) }));
    return { status: null, symbols: aoSymbols, sectors: aoSectors, unclassified: aoPfVal(aoEx.unclassified_market_value), warnings: aoWarn };
  }
  // the whole section's model from its inputs (pure: memory in, plain objects out)
  function aoPfModel(aoIn) {
    const aoI = Object.assign({ posData: null, posError: null, acctPos: null, acctPosError: null, unified: null, unifiedError: null, unifiedBusy: false, unifiedReadAt: null,
                                exec: null, limits: null, posSeenAt: null }, aoIn || {});
    return { head: AO_PF_TEXT.head, note: AO_PF_TEXT.note,
             sources: [aoPfPaperSource(aoI.acctPos, aoI.acctPosError), aoPfRealSource(aoI.unified, aoI.unifiedError, aoI.unifiedBusy, aoI.unifiedReadAt),
                       aoPfBotSource(aoI.posData, aoI.posError, aoI.posSeenAt, aoI.exec), aoPfUnifiedSource(aoI.unified, aoI.unifiedError, aoI.unifiedBusy, aoI.unifiedReadAt)],
             money: aoPfMoney(aoI.unified, aoI.unifiedError, aoI.unifiedBusy, aoI.unifiedReadAt), groups: aoPfGroups(aoI),
             exposure: aoPfExposure(aoI.unified, aoI.unifiedError, aoI.unifiedBusy, aoI.unifiedReadAt), foot: AO_PF_TEXT.foot };
  }
  // the builder: createElement and textContent only; server strings reach the page as text, and as dataset values on AO's own nodes for the tests
  function aoPfMk(aoDoc, aoTag, aoCls, aoText) { const aoN = aoDoc.createElement(aoTag); if (aoCls) aoN.className = aoCls; if (aoText != null) aoN.textContent = String(aoText); return aoN; }
  function aoPfState(aoDoc, aoSt) {
    const aoN = aoPfMk(aoDoc, "div", `ao-pf-line ${aoSt.tone === "err" ? "pui-bad" : aoSt.tone === "warn" ? "pui-warn" : "pui-sub"}`, aoSt.text);
    aoN.dataset.aoPfState = aoSt.kind;
    return aoN;
  }
  function aoPfTable(aoDoc, aoCols, aoRows) {
    const aoT = aoPfMk(aoDoc, "table", "pui-table pui-acct-table ao-pf-table"), aoHead = aoPfMk(aoDoc, "thead"), aoHr = aoPfMk(aoDoc, "tr"), aoBody = aoPfMk(aoDoc, "tbody");
    for (const aoC of aoCols) aoHr.appendChild(aoPfMk(aoDoc, "th", "", aoC));
    aoHead.appendChild(aoHr);
    aoT.appendChild(aoHead);
    for (const aoR of aoRows) {
      const aoTr = aoPfMk(aoDoc, "tr");
      aoTr.dataset.aoPfRow = aoR.symbol;
      if (aoR.account) aoTr.dataset.aoPfAcct = aoR.account;
      if (aoR.duplicate) aoTr.dataset.aoPfDup = "1";
      if (aoR.record) aoTr.dataset.aoPfRecord = "1";
      for (const aoCell of aoR.cells) aoTr.appendChild(aoPfMk(aoDoc, "td", "", aoCell));
      aoBody.appendChild(aoTr);
    }
    aoT.appendChild(aoBody);
    return aoT;
  }
  function aoPfFold(aoDoc, aoKey, aoTitle, aoOpen, aoFolds) {
    const aoD = aoPfMk(aoDoc, "details", "ao-pf-fold");
    aoD.dataset.aoPfFold = aoKey;
    if (aoOpen && aoOpen[aoKey] === true) aoD.open = true;                       // the user's open fold stays open across a rebuild
    aoD.appendChild(aoPfMk(aoDoc, "summary", "ao-pf-sum", aoTitle));
    if (aoFolds) aoFolds[aoKey] = aoD;
    return aoD;
  }
  function aoPfBuild(aoDoc, aoM, aoHost, aoOpen, aoFolds) {
    aoHost.appendChild(aoPfMk(aoDoc, "h2", "ao-pf-head", aoM.head));
    aoHost.appendChild(aoPfMk(aoDoc, "div", "pui-sub ao-pf-note", aoM.note));
    const aoSrcs = aoPfMk(aoDoc, "div", "ao-pf-srcs");                           // B. the sources strip
    for (const aoS of aoM.sources) {
      const aoCard = aoPfMk(aoDoc, "div", `ao-pf-src${aoS.tone ? ` ao-pf-tone-${aoS.tone}` : ""}`);
      aoCard.dataset.aoPfSrc = aoS.key;
      aoCard.dataset.aoPfState = aoS.state;
      aoCard.appendChild(aoPfMk(aoDoc, "b", "ao-pf-src-t", aoS.title));
      for (const aoL of aoS.lines) aoCard.appendChild(aoPfMk(aoDoc, "div", "ao-pf-line", aoL));
      aoSrcs.appendChild(aoCard);
    }
    aoHost.appendChild(aoSrcs);
    aoHost.appendChild(aoPfMk(aoDoc, "h3", "ao-pf-h", "Money summary"));       // C. the money summary
    if (aoM.money.status) aoHost.appendChild(aoPfState(aoDoc, aoM.money.status));
    else {
      const aoKv = aoPfMk(aoDoc, "div", "pui-kv ao-pf-kv");
      for (const aoCell of aoM.money.cells) {
        aoKv.appendChild(aoPfMk(aoDoc, "span", "ao-pf-k", aoCell.k));
        const aoB = aoPfMk(aoDoc, "b", "ao-pf-v", aoCell.v);
        aoB.dataset.aoPfKv = aoCell.key;
        aoKv.appendChild(aoB);
      }
      aoHost.appendChild(aoKv);
    }
    if (aoM.money.note) aoHost.appendChild(aoPfMk(aoDoc, "div", "pui-sub ao-pf-line", aoM.money.note));
    for (const aoG of aoM.groups) {                                              // D. the ownership groups, one table each
      const aoBox = aoPfMk(aoDoc, "div", "ao-pf-group");
      aoBox.dataset.aoPfGroup = aoG.key;
      aoBox.appendChild(aoPfMk(aoDoc, "h3", "ao-pf-h", aoG.title));
      if (aoG.status) aoBox.appendChild(aoPfState(aoDoc, aoG.status));
      if (aoG.rows.length) aoBox.appendChild(aoPfTable(aoDoc, aoG.cols, aoG.rows));
      else if (!aoG.status || aoG.status.kind === "STALE") aoBox.appendChild(aoPfMk(aoDoc, "div", "pui-empty ao-pf-empty", aoG.empty));
      for (const aoL of aoG.notes) aoBox.appendChild(aoPfMk(aoDoc, "div", "pui-sub ao-pf-line", aoL));
      aoHost.appendChild(aoBox);
    }
    const aoE = aoM.exposure;                                                    // E. exposure, in folds whose open state survives a rebuild
    aoHost.appendChild(aoPfMk(aoDoc, "h3", "ao-pf-h", "Exposure"));
    if (aoE.status) aoHost.appendChild(aoPfState(aoDoc, aoE.status));
    else {
      const aoF1 = aoPfFold(aoDoc, "symbol", `By symbol (${aoE.symbols.length})`, aoOpen, aoFolds);
      aoF1.appendChild(aoE.symbols.length ? aoPfTable(aoDoc, ["Symbol", "Shares (all accounts, gross)", "Value (gross)", "Weight", "Per account"], aoE.symbols)
        : aoPfMk(aoDoc, "div", "pui-empty ao-pf-empty", "No known position in any account."));
      aoHost.appendChild(aoF1);
      const aoF2 = aoPfFold(aoDoc, "sector", `By sector (${aoE.sectors.length})`, aoOpen, aoFolds);
      if (aoE.sectors.length) aoF2.appendChild(aoPfTable(aoDoc, ["Sector", "Value (gross)", "Weight"], aoE.sectors));
      aoF2.appendChild(aoPfMk(aoDoc, "div", "pui-sub ao-pf-line", `Unclassified value: ${aoE.unclassified}`));
      aoHost.appendChild(aoF2);
      const aoF3 = aoPfFold(aoDoc, "warnings", `Warnings from the server (${aoE.warnings.length})`, aoOpen, aoFolds);
      if (aoE.warnings.length) {
        const aoList = aoPfMk(aoDoc, "ul", "ao-pf-warns");
        for (const aoW of aoE.warnings) { const aoLi = aoPfMk(aoDoc, "li", aoW.level === "warn" ? "pui-warn" : "pui-sub", aoW.text); aoLi.dataset.aoPfCode = aoW.code; aoList.appendChild(aoLi); }
        aoF3.appendChild(aoList);
      } else aoF3.appendChild(aoPfMk(aoDoc, "div", "pui-sub ao-pf-line", "No exposure warning."));
      aoHost.appendChild(aoF3);
    }
    aoHost.appendChild(aoPfMk(aoDoc, "div", "pui-sub ao-pf-foot", aoM.foot));    // F. the P/L footnote
    return aoHost;
  }
  // the inputs: the fixture while one is in place (aoPfForce), else what the page holds; read only
  function aoPfInputs() {
    const aoF = aoPfStore().forced;
    if (aoF) return aoF;
    return { posData: state.posData, posError: state.error, acctPos: state.acctPos, acctPosError: state.acctPosError, unified: state.unified, unifiedError: state.unifiedError,
             unifiedBusy: !!state.unifiedBusy, unifiedReadAt: state.unifiedReadAt || null, exec: exec(), limits: state.limits };
  }
  function aoPfKey(aoIn, aoForced) {
    return [aoForced, aoIn.posData, aoIn.posError, aoIn.acctPos, aoIn.acctPosError, aoIn.unified, aoIn.unifiedError, aoIn.unifiedBusy, aoIn.unifiedReadAt, aoIn.exec, aoIn.limits];
  }
  function aoPfSame(aoA, aoB) { return !!aoA && !!aoB && aoA.length === aoB.length && aoA.every((aoX, aoK) => aoX === aoB[aoK]); }
  // AO's own section, created once directly before main's POSITIONS host (a sibling: main's 30 s rebuild of that host never touches it)
  function aoPfEnsure() {
    const aoPf = aoPfStore();
    if (aoPf.el && aoPf.el.isConnected !== false) return aoPf.el;
    const aoPos = $("pui-positions");
    if (!aoPos) return null;
    const aoSec = document.createElement("section");
    aoSec.id = "ao-pf";
    aoSec.className = "pui-section ao-pf";
    aoPos.insertAdjacentElement("beforebegin", aoSec);
    aoPf.el = aoSec;
    return aoSec;
  }
  function aoPfRender(aoIn) {
    const aoSec = aoPfEnsure();
    if (!aoSec) return null;
    const aoPf = aoPfStore();
    for (const aoK of Object.keys(aoPf.folds)) aoPf.open[aoK] = aoPf.folds[aoK].open === true;   // read the folds before clearing (no listener)
    const aoM = aoPfModel(Object.assign({ posSeenAt: aoPf.posSeenAt }, aoIn));
    aoPf.folds = {};
    aoSec.textContent = "";
    aoPfBuild(document, aoM, aoSec, aoPf.open, aoPf.folds);
    aoPf.builds += 1;
    return aoM;
  }
  function aoPfFailed(aoErr) {
    try {
      const aoSec = aoPfEnsure();
      if (!aoSec) return;
      aoSec.textContent = "";
      const aoN = document.createElement("div");
      aoN.className = "pui-bad ao-pf-failed";
      aoN.dataset.aoPf = "DISPLAY_FAILED";
      aoN.textContent = `${AO_PF_TEXT.failed} (${String((aoErr && aoErr.message) || aoErr)}).`;
      aoSec.appendChild(aoN);
    } catch (aoE) { /* display only: main's POSITIONS and the status bar are unaffected */ }
  }
  // aoTick's P2 step: only on POSITIONS; a rebuild only when an input changed; never throws, reads nothing, writes only AO's own store and section
  function aoPfTick(aoNow) {
    try {
      if (state.section !== "positions" || typeof document === "undefined") return false;
      const aoPf = aoPfStore(), aoIn = aoPfInputs();
      if (aoIn.posData && aoIn.posData !== aoPf.posSeen) { aoPf.posSeen = aoIn.posData; aoPf.posSeenAt = aoNow == null ? Date.now() : aoNow; }
      const aoKey = aoPfKey(aoIn, aoPf.forced);
      if (aoPf.el && aoPf.el.isConnected !== false && aoPfSame(aoKey, aoPf.last)) return false;
      aoPf.last = aoKey;
      return !!aoPfRender(aoIn);
    } catch (aoE) { aoPfFailed(aoE); return false; }
  }
  // harness and tests (OD-P2-8 a): an in-memory fixture in place of the page's payloads (null: back to the page's own), rendered at once on POSITIONS; no request
  function aoPfForce(aoP) {
    const aoPf = aoPfStore();
    aoPf.forced = aoP && typeof aoP === "object" ? Object.assign({ posData: null, posError: null, acctPos: null, acctPosError: null, unified: null, unifiedError: null, unifiedBusy: false,
                                                                    unifiedReadAt: null, exec: null, limits: null }, aoP) : null;
    aoPf.last = null;
    aoPfTick();
    return !!aoPf.forced;
  }
  // Task AO P2: end of the portfolio overview

  return { NAV, MORE, TAGLINE, DEFAULT, AGENT, SETUP_TO_AGENT, SAFETY_TEXT, CONFIRM, LEGACY,
           // risk controls panel (design 3.4)
           STOP_ROW_TEXT, UNKNOWN_EXPLAIN, MANUAL_NOT_BLOCKED, manualNotBlocked, killOf, KILL_LABEL, UNCERTAIN_TEXT, CHECKING_TEXT, BANNER_TEXT, PARTIAL_TEXT, ACTION_NAMES, f2Post, f2Read, safetyLabel, effectiveSafety, checkingSafety, setHtml, openOrdersLine, riskOutcomeLines,
           automationTrading, barModel, bannerHtml,
           // J-04 (design 2.1 Part D)
           STOP_SLOW_MS, STOP_NOT_SAVED_TEXT, STOP_CHECKING_SAVED_TEXT, STOP_NOT_CONFIRMED_TEXT, STOP_NOT_CONFIRMED_BAR_TEXT, PANELS_PAUSED_TEXT, fallbackHtml,
           agentModel, setupLines, positionNote, autoModel, autoFailureText, systemModel, statusModel, riskModel, controlsModel, positionModel, marketModel,
           chartModel, chartEmptyHtml, diagModel, diagHtml, positionCards, timeline, todaySummary, moreGroups, statusHtml, confirmHtml, controlsHtml, cardsHtml, positionsHtml, positionDetailsHtml,
           activityHtml, moreHtml, go, mount, tick, renderCards, renderStatus, renderChart, renderDiag, renderPositions, renderActivity, renderMore, state,
           expandDetails: () => setCollapsed(false), collapseDetails: () => setCollapsed(true), isCollapsed: collapsed,
           // Stage 6.1.2
           LEGACY_LINKS, FILTERS, PRIORITY, READY_NOTE, NO_SCORE, NO_SUPPORT, routeFor, minutesToClose, moreTabs, strategyModel, blockerModel, priorityModel, sessionModel, whyModel, holdingLines, positionLifecycle,
           dedupe, activityItems, filterItems, dailyReview, focusHtml, whyHtml, closedHtml, registryHtml, strategyDetailHtml, openRoute, openMore, renderLab,
           // Stage 6.2
           svBadge, validationHtml,
           // Stage 6.8
           accountPositionsHtml, accountCardHtml, botActivityModel, botActivityHtml, renderBotActivity, loadBotActivity,
           // Stage 6.9
           robinhoodHtml, unifiedHtml, exposureLines, exposureCardHtml, loadUnified,
           // Stage 6.9.1
           gateFor, gateLine,
           // Stage 6.10C
           NA, DF_DECISIONS, DF_CLS, DF_MEANS, DF_WATCH_NOTE, DF_NO_SCORE, DF_RANKING, etUtc, decisionRowModel, cycleModel, closestModel, decisionFlowModel, decisionHistoryModel, explainModel,
           explainProblem, cycleItemsHtml, tickerTableHtml, rowDetailHtml, closestHtml, decisionFlowHtml, cycleDetailHtml, decisionHistoryHtml, explainHtml, decisionHistoryShellHtml,
           renderDecision, renderDecisionHistory, renderExplain, loadDecision, loadDecisionHistory, renderDecisionFixture,
           // Stage 6.10D
           ENGINE_KEYS, ENGINE_NOT_LOADED, engineClock, engineAge, engineModel, engineHtml, renderEngine, loadEngine, loadRobinhood,
           // Task AO M2a
           aoStore, aoHashStep, aoCrossNavStep, aoTitle, aoFoldKey, aoBarInputs, aoFeedModel, aoEngineCue, aoKillParts, aoPbModel, aoBarModel, aoRiskNotLoaded, aoRiskMeta,
           aoControlWhy, aoPbRowLine, aoStopUndecided, aoSinceText, aoPbReadFailed, aoQuoteLabel, aoTrackPaperBot, aoRiskFullFresh, aoEngineCadence,
           // Task AO M2b
           aoNavCurrent, aoKeyAction, aoKeyContext, aoOnKeyDown, aoOnKeyRelease, aoOnPress, aoFocusKey, aoFindKey, aoEscapeTargetIn, aoFocusSave, aoFocusAfter,
           // Task AO M2c
           aoKeyTable, aoKeyMatch, aoKeyIgnored, aoKeyIgnoredText, aoHelpSafety, aoHelpFocus, aoHelpModel, aoHelpBuild, aoHelpIsOpen, aoHelpOpen, aoHelpClose, aoHelpHeldEnter, aoOnHelpClick, aoMountHelp,
           // Task AO P1
           aoTfList, aoChartStore, aoTimeframeModel, aoEt, aoRth, aoMergeMinutes, aoAggregate15m, aoSelectWindow, aoCoverageText, aoChartStateModel, aoStaleModel, aoLegendText, aoTimeFormat,
           aoChartView, aoChartModel, aoChartBuild, aoChartExpand, aoChartExpanded, aoTfSelect, aoTfKey, aoTfRead, aoTfWrite, aoChartForce, aoChartDebug,
           aoChartAfter, aoChartLoadAgain, aoChartCapped, aoChartDefaultLayout, aoOnChartClick,
           // Task AO P2
           AO_PF_TEXT, aoPfStore, aoPfVal, aoPfModel, aoPfBuild, aoPfInputs, aoPfTick, aoPfForce,
           // Task AO M1
           aoSendStage, aoCardStage, aoEnteringKey, aoSendNote, aoBotOrder, aoOrdersTitle, aoExecutorResult, aoProposalLink, aoRenderProposalLink,
           aoExitModel, aoExitLines };
});
