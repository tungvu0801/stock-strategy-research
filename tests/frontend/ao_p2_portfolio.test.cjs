// Task AO P2 (portfolio overview; TASK_AO_P2_SCOPE_AND_DESIGN_2026-11-22 section 7, owner decisions OD-P2-1 to OD-P2-8): the pure model aoPfModel, the
// DOM builder aoPfBuild against a minimal fake document, the aoTick trigger aoPfTick (POSITIONS only, identity compare, a failure shown and contained) and
// the fixture hook aoPfForce, plus the source and CSS checks: no request, timer, listener, markup string, shell-state write or sum; the four ownership groups
// never merge; PAPER and REAL equity never share a cell; SYNTHETIC is never called REAL; a null is "not reported", never 0.00; unknown is never zero.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const PUI = require("../../frontend/product_ui.js");

const FRONT = path.join(__dirname, "..", "..", "frontend");
const JS = fs.readFileSync(path.join(FRONT, "product_ui.js"), "utf8").replace(/\r\n/g, "\n");
const CSS = fs.readFileSync(path.join(FRONT, "product_ui.css"), "utf8").replace(/\r\n/g, "\n");
const P2 = JS.slice(JS.indexOf("  // Task AO P2 (portfolio overview"), JS.indexOf("  // Task AO P2: end of the portfolio overview"));
const P2_CSS = CSS.slice(CSS.indexOf("/* Task AO P2 (portfolio overview"));
const AT = "2026-11-27T14:02:11Z";
const BANNED = /\brecommend|\bprobabilit|buy now|you should|\bprofitable\b|\bguarantee|\bapproved\b|\bexecuted?\b|\bwin rate\b|\bprice target\b|\bexpected return\b|\bready to buy\b|retry|\bregime\b/i;
const TAGS = new Set(["B", "DETAILS", "DIV", "H2", "H3", "LI", "SECTION", "SPAN", "SUMMARY", "TABLE", "TBODY", "TD", "TH", "THEAD", "TR", "UL"]);

// ---- payloads in the server's shapes (execution/account_positions.py view, unified_portfolio/state.py build, forward_validation/pnl_view.py decorate) ----
const acctRow = (symbol, management, over = {}) => ({ symbol, qty: "1", side: "long", avg_entry_price: "10.00", current_price: "11.00", market_value: "11.00", unrealized_pl: "1.00",
                                                     management, management_label: `${management} label`, management_text: `${management} text`, ...over });
const acct = (rows, over = {}) => ({ state: "LOADED", account_label: "Alpaca PAPER account", source_label: "Alpaca PAPER account · read-only account refresh", refreshed_at: AT,
                                     freshness: { status: "FRESH", label: "Account data fresh" }, message: `${rows.length} position(s) in the Alpaca PAPER account.`, positions: rows, ...over });
const realSrc = (over = {}) => ({ source: "ROBINHOOD", account_type: "REAL", label: "Robinhood · REAL · user managed", state: "LOADED", message: null, refreshed_at: AT, ...over });
const realRow = (symbol, over = {}) => ({ source: "ROBINHOOD", account_type: "REAL", account_label: "Robinhood", symbol, quantity: "2", average_entry_price: "100.000000", current_price: "101.00",
                                         market_value: "202.00", unrealized_pl: "2.00", ownership: "USER_MANAGED", refreshed_at: AT, sector: "Tech", ...over });
const exposure = (over = {}) => ({ basis: "ALL_SOURCES", known_sources: ["ALPACA_PAPER", "ROBINHOOD"], missing_sources: [], stale_sources: [], total_market_value: "1234.56",
  measure: "GROSS (sum of absolute position values; PAPER + REAL)",
  by_symbol: [{ symbol: "AAPL", gross_quantity: "3", gross_market_value: "313.00", fully_valued: true, weight_pct: "25.35", duplicate: true,
                accounts: [{ account_type: "PAPER", ownership: "EXTERNAL", quantity: "1" }, { account_type: "REAL", ownership: "USER_MANAGED", quantity: "2" }] },
              { symbol: "BBB", gross_quantity: "4", gross_market_value: "40.00", fully_valued: false, weight_pct: null, duplicate: false, accounts: [{ account_type: "PAPER", ownership: "BOT_MANAGED", quantity: "4" }] }],
  by_ownership: { BOT_MANAGED: "11.00", EXTERNAL: "11.00", USER_MANAGED: "404.00" }, by_account_type: { PAPER: "22.00", REAL: "404.00" },
  by_sector: [{ sector: "Tech", market_value: "404.00", weight_pct: "32.72" }], unclassified_market_value: "22.00", largest: { symbol: "AAPL", weight_pct: "25.35" }, top5_pct: "100.00",
  unvalued: [{ source: "ALPACA_PAPER", symbol: "BBB" }], ...over });
const unified = (over = {}) => ({ state: "COMPLETE", sources: [{ source: "ALPACA_PAPER", account_type: "PAPER", label: "Alpaca PAPER", state: "LOADED", refreshed_at: AT }, realSrc()],
  rows: [realRow("MSFT"), realRow("AAPL")], exposure: exposure(),
  equity: { paper: { equity: "100000.00", as_of: AT }, real_external: { equity: "5000.00", as_of: AT }, note: "Paper and real money are separate accounts and are never added together." },
  warnings: [{ code: "DUPLICATE_SYMBOL", level: "info", text: "AAPL is held in 2 accounts" }, { code: "CONCENTRATION", level: "warn", text: "AAPL is 25.35% of the known invested value." }],
  disclosure: [], ...over });
const synthetic = () => unified({
  sources: [{ source: "ALPACA_PAPER", account_type: "PAPER", label: "Alpaca PAPER", state: "LOADED", refreshed_at: AT },
            realSrc({ source: "ROBINHOOD_FIXTURE", account_type: "SYNTHETIC", label: "Robinhood · SYNTHETIC FIXTURE (not a real account)" })],
  rows: [realRow("MSFT", { source: "ROBINHOOD_FIXTURE", account_type: "SYNTHETIC", account_label: "Robinhood · SYNTHETIC FIXTURE (not a real account)" })],
  exposure: exposure({ known_sources: ["ALPACA_PAPER", "ROBINHOOD_FIXTURE"], by_account_type: { PAPER: "22.00", SYNTHETIC: "404.00" },
                       by_symbol: [{ symbol: "AAPL", gross_quantity: "3", gross_market_value: "313.00", fully_valued: true, weight_pct: "25.35", duplicate: true,
                                     accounts: [{ account_type: "PAPER", ownership: "EXTERNAL", quantity: "1" }, { account_type: "SYNTHETIC", ownership: "USER_MANAGED", quantity: "2" }] }] }) });

// ---- a minimal fake document: createElement, getElementById over the nodes made, textContent that clears the children, insertAdjacentElement in place ----
function fakeDoc() {
  const made = [];
  const node = (tag) => {
    const n = { tagName: String(tag).toUpperCase(), children: [], dataset: {}, className: "", id: "", open: false, parent: null, isConnected: true, _text: "", attrs: {},
      appendChild(c) { c.parent = this; this.children.push(c); return c; },
      insertAdjacentElement(where, c) { const p = this.parent, i = p.children.indexOf(this); p.children.splice(where === "beforebegin" ? i : i + 1, 0, c); c.parent = p; return c; },
      setAttribute(k, v) { this.attrs[k] = String(v); }, getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; } };
    Object.defineProperty(n, "textContent", { get() { return n._text + n.children.map((c) => c.textContent).join(""); }, set(v) { n.children = []; n._text = String(v); } });
    made.push(n);
    return n;
  };
  const doc = { createElement: node, getElementById: (id) => made.find((n) => n.id === id && n.isConnected) || null, querySelector: () => null };
  const tab = node("div"); tab.id = "tab-paper";
  const pos = node("section"); pos.id = "pui-positions"; tab.appendChild(pos);
  return { doc, made, tab, pos };
}
const all = (n) => [n, ...n.children.flatMap(all)];
const texts = (n) => [n._text, ...n.children.flatMap(texts)].filter((x) => x !== "");
function build(input) {
  const d = fakeDoc(), host = d.doc.createElement("section"), folds = {};
  const from = d.made.length;
  PUI.aoPfBuild(d.doc, PUI.aoPfModel(input), host, {}, folds);
  return { host, made: d.made.slice(from), folds, text: texts(host) };
}
const groupOf = (host, key) => all(host).find((n) => n.dataset.aoPfGroup === key);
const kvOf = (host) => Object.fromEntries(all(host).filter((n) => n.dataset.aoPfKv).map((n) => [n.dataset.aoPfKv, n.textContent]));

// the page's state and globals for the trigger tests, put back afterwards
function withPage(fn) {
  const prev = { document: globalThis.document, window: globalThis.window, fetch: globalThis.fetch, setTimeout: globalThis.setTimeout, setInterval: globalThis.setInterval };
  const keys = ["section", "posData", "error", "acctPos", "acctPosError", "unified", "unifiedError", "unifiedBusy", "unifiedReadAt", "limits"];
  const keep = Object.fromEntries(keys.map((k) => [k, PUI.state[k]]));
  const store = PUI.aoStore(), prevPf = store.pf;
  const d = fakeDoc(), sent = [];
  globalThis.document = d.doc;
  globalThis.window = { PaperBot: { state: { data: null } } };
  globalThis.fetch = (...a) => { sent.push(["fetch", a]); return Promise.reject(new Error("no request expected")); };
  globalThis.setTimeout = (...a) => { sent.push(["setTimeout", a]); return 0; };
  globalThis.setInterval = (...a) => { sent.push(["setInterval", a]); return 0; };
  delete store.pf;
  try {
    for (const k of keys) PUI.state[k] = k === "unifiedBusy" ? false : null;
    return fn(d, sent);
  } finally {
    Object.assign(PUI.state, keep);
    if (prevPf === undefined) delete store.pf; else store.pf = prevPf;
    for (const [k, v] of Object.entries(prev)) { if (v === undefined) delete globalThis[k]; else globalThis[k] = v; }
  }
}

test("P2 texts: the heading, the note, the R3 line, the manual-order line and the footnote are the design's (sections 3 and 6, OD-P2-1 a, OD-P2-5 a)", () => {
  assert.equal(PUI.AO_PF_TEXT.head, "Portfolio overview");
  assert.equal(PUI.AO_PF_TEXT.note, "Read only. Every value is the server's. Nothing here places, changes or cancels an order. Times UTC.");
  assert.equal(PUI.AO_PF_TEXT.r3, "No recovery acknowledgement exists for these positions yet; this version does not record one.");
  assert.equal(PUI.AO_PF_TEXT.foot, "No P/L totals. Bot P/L shows a number only when verified; otherwise 'P/L unverified' or 'P/L unknown'. Broker- and gateway-reported values are shown per row with their source and time, and are never added together.");
  assert.ok(PUI.AO_PF_TEXT.manual.startsWith("Paper orders placed by hand in this app are not told apart by the server"));
  for (const v of Object.values(PUI.AO_PF_TEXT)) assert.doesNotMatch(v, BANNED, v);
  // main's stale-wording list (product_ui.test.cjs "18 wording", flows.py PUI_STALE) is case-sensitive: the R3 line's "not available" is lower case
  assert.ok(!JS.includes("Not available in this version"));
});

test("P2 grouping (OD-P2-1 a): BOT and BOT_ENTRY are Bot-managed; EXTERNAL, NEEDS_REVIEW and USER_MANAGED each their own group; any other value its own group; a symbol in two accounts is two rows in two groups; no row is in two groups", () => {
  const m = PUI.aoPfModel({ acctPos: acct([acctRow("AAA", "BOT"), acctRow("BBB", "BOT_ENTRY"), acctRow("AAPL", "EXTERNAL"), acctRow("NRV", "NEEDS_REVIEW"), acctRow("ODD", "MYSTERY"),
                                           acctRow("CTR", "constructor")]), unified: unified() });
  assert.deepEqual(m.groups.map((g) => g.key), ["BOT_MANAGED", "EXTERNAL", "NEEDS_REVIEW", "USER_MANAGED", "PAPER:MYSTERY", "PAPER:constructor"]);
  assert.deepEqual(Object.fromEntries(m.groups.map((g) => [g.key, g.rows.map((r) => r.symbol)])),
                   { BOT_MANAGED: ["AAA", "BBB"], EXTERNAL: ["AAPL"], NEEDS_REVIEW: ["NRV"], USER_MANAGED: ["MSFT", "AAPL"], "PAPER:MYSTERY": ["ODD"], "PAPER:constructor": ["CTR"] });
  assert.deepEqual(m.groups.slice(0, 4).map((g) => g.title), ["Bot-managed · Alpaca PAPER account", "Not opened by the bot · Alpaca PAPER account", "Needs a look · Alpaca PAPER account",
                                                             "User managed · REAL · read only"]);
  assert.equal(m.groups[4].title, "Unrecognised ownership (MYSTERY) · Alpaca PAPER account");
  // AAPL in both accounts: one PAPER row (External) and one REAL row (User managed), never one merged row
  const aapl = m.groups.flatMap((g) => g.rows.filter((r) => r.symbol === "AAPL").map((r) => [g.key, r.account]));
  assert.deepEqual(aapl, [["EXTERNAL", "PAPER"], ["USER_MANAGED", "REAL"]]);
  // BOT_ENTRY keeps the server's own label (entry in progress); the External group carries the server's text, the manual-order line and the R3 line
  assert.equal(m.groups[0].rows[1].cells[8], "BOT_ENTRY label");
  assert.deepEqual(m.groups[1].notes, ["EXTERNAL text", PUI.AO_PF_TEXT.manual, PUI.AO_PF_TEXT.r3]);
  // a user-managed account row with another ownership gets its own group: it never joins User managed or a PAPER group
  const m2 = PUI.aoPfModel({ unified: unified({ rows: [realRow("X", { ownership: "BOT_MANAGED" })] }) });
  assert.deepEqual(m2.groups.map((g) => [g.key, g.rows.length]), [["BOT_MANAGED", 0], ["EXTERNAL", 0], ["NEEDS_REVIEW", 0], ["USER_MANAGED", 0], ["OTHER:BOT_MANAGED", 1]]);
  // always the four groups, even with nothing read, each saying so
  const m0 = PUI.aoPfModel({});
  assert.deepEqual(m0.groups.map((g) => [g.key, g.rows.length, g.status.kind]), [["BOT_MANAGED", 0, "LOADING"], ["EXTERNAL", 0, "LOADING"], ["NEEDS_REVIEW", 0, "LOADING"], ["USER_MANAGED", 0, "LOADING"]]);
  // the built DOM: one box per group, one table each, each row in exactly one table
  const b = build({ acctPos: acct([acctRow("AAA", "BOT"), acctRow("AAPL", "EXTERNAL")]), unified: unified() });
  const boxes = all(b.host).filter((n) => n.dataset.aoPfGroup);
  assert.deepEqual(boxes.map((n) => [n.dataset.aoPfGroup, all(n).filter((x) => x.tagName === "TABLE").length]), [["BOT_MANAGED", 1], ["EXTERNAL", 1], ["NEEDS_REVIEW", 0], ["USER_MANAGED", 1]]);
  assert.deepEqual(boxes.map((n) => all(n).filter((x) => x.tagName === "TR" && x.dataset.aoPfRow).map((x) => `${x.dataset.aoPfAcct}:${x.dataset.aoPfRow}`)),
                   [["PAPER:AAA"], ["PAPER:AAPL"], [], ["REAL:MSFT", "REAL:AAPL"]]);
  assert.equal(groupOf(b.host, "NEEDS_REVIEW").textContent.includes("None in the Alpaca PAPER account."), true);
});

test("P2 P/L (OD-P2-3 a, OD-P2-4 a): bot rows by pnl_status (VERIFIED shows pnl_display, UNVERIFIED, UNKNOWN, missing, unpriced); a broker or gateway null is 'not reported' with its source and time, never 0.00; executor records without an account row are listed; closed trades only as status counts; no total anywhere", () => {
  const pos = { positions: [
    { symbol: "VER", state: "OPEN", quantity: 1, average_entry_price: "10.00", pnl_status: "VERIFIED", pnl_display: "1.23" },
    { symbol: "UNV", state: "OPEN", quantity: 1, average_entry_price: "10.00", pnl_status: "UNVERIFIED", pnl_display: "9.99" },
    { symbol: "UNK", state: "OPEN", quantity: 1, average_entry_price: "10.00", pnl_status: "UNKNOWN", pnl_display: "9.99" },
    { symbol: "MIS", state: "OPEN", quantity: 1, average_entry_price: "10.00" },
    { symbol: "UNP", state: "OPEN", quantity: 1, average_entry_price: "0.00", pnl_status: "VERIFIED", pnl_display: "5.00" },
    { symbol: "ZZZ", state: "OPEN", quantity: 2, average_entry_price: "5.00", pnl_status: "VERIFIED", pnl_display: "0.40" },
    { symbol: "C1", state: "CLOSED", pnl_status: "VERIFIED", pnl_display: "4.00" }, { symbol: "C2", state: "CLOSED", pnl_status: "UNVERIFIED" }, { symbol: "C3", state: "CLOSED" }] };
  const rows = ["VER", "UNV", "UNK", "MIS", "UNP"].map((s, i) => acctRow(s, "BOT", { unrealized_pl: [null, "", "1.11", "2.22", "4.44"][i] }));
  const m = PUI.aoPfModel({ posData: pos, acctPos: acct(rows), unified: unified({ rows: [realRow("MSFT", { unrealized_pl: null })] }) });
  const bot = m.groups[0];
  assert.deepEqual(bot.rows.map((r) => [r.symbol, r.cells[6], r.cells[7]]), [
    ["VER", "+1.23", "not reported (Alpaca PAPER account, 14:02:11 UTC)"], ["UNV", "P/L unverified", "not reported (Alpaca PAPER account, 14:02:11 UTC)"],
    ["UNK", "unknown", "1.11 (Alpaca PAPER account, 14:02:11 UTC)"], ["MIS", "P/L unknown", "2.22 (Alpaca PAPER account, 14:02:11 UTC)"], ["UNP", "unknown", "4.44 (Alpaca PAPER account, 14:02:11 UTC)"],
    ["ZZZ", "+0.40", "not reported"]]);
  assert.deepEqual([bot.rows[5].record, bot.rows[5].cells[1], bot.rows[5].cells[8]], [true, "not in the account snapshot", "Bot record only · open · 2 shares (bot record)"]);
  assert.ok(bot.notes.includes("Closed paper trades (bot records): 1 verified · 1 unverified · 1 unknown P/L. No total is shown."), bot.notes.join(" | "));
  assert.equal(m.groups[3].rows[0].cells[5], "not reported (Robinhood, 14:02:11 UTC)");
  // the account not loaded: the executor's open records are still listed, with the account's quantity unknown
  const m2 = PUI.aoPfModel({ posData: pos, acctPos: null, acctPosError: "HTTP 500" });
  assert.deepEqual(m2.groups[0].rows.map((r) => [r.symbol, r.cells[1]]).slice(0, 2), [["VER", "account quantity unknown (account not loaded)"], ["UNV", "account quantity unknown (account not loaded)"]]);
  // a VERIFIED number only for a verified row; a null never reads 0.00 (no cell, line or value anywhere equals or starts with 0.00 but the server's own 0.40)
  const b = build({ posData: pos, acctPos: acct(rows), unified: unified() });
  const cells = all(b.host).filter((n) => n.tagName === "TD").map((n) => n.textContent);
  assert.equal(cells.filter((t) => t === "+9.99").length, 0);
  assert.equal(b.text.filter((t) => /^[-+]?0\.00\b/.test(t)).length, 0, b.text.filter((t) => /^[-+]?0\.00\b/.test(t)).join(" | "));
  // no total: no text anywhere holds a sum of two or more of the row values (broker 1.11, 2.22, 4.44; verified bot P/L 1.23 and 0.40), in any sign or format
  const vals = [1.11, 2.22, 4.44, 1.23, 0.40];
  const sums = new Set();
  for (let mask = 1; mask < 1 << vals.length; mask++) {
    const pick = vals.filter((_, i) => mask & (1 << i));
    if (pick.length >= 2) sums.add(pick.reduce((a, x) => a + x, 0).toFixed(2));
  }
  const hasSum = (list) => list.some((t) => [...sums].some((s) => new RegExp(`(^|[^\\d.])[-+]?\\$?${s.replace(".", "\\.")}(?!\\d)`).test(t)));
  assert.equal(hasSum(b.text), false, [...sums].join(","));
  // the detector itself catches an injected total (the mutation: a "Total P/L" cell of 1.11 + 2.22 + 4.44)
  assert.equal(hasSum([...b.text, "Total P/L +7.77"]), true);
  assert.equal(all(b.host).some((n) => /total/i.test(n.dataset.aoPfKv || "")), false);
});

test("P2 sources (B): every Alpaca, user-managed and unified state names its state and time; STALE and STARTING are amber; an unavailable or failed source reads unknown, not zero; loading says since when", () => {
  const card = (m, k) => m.sources.find((s) => s.key === k);
  const paper = [
    [acct([]), null, "OK", "", "LOADED · Account data fresh"],
    [acct([], { freshness: { status: "STALE", label: "Account data stale" } }), null, "STALE", "warn", "LOADED · Account data stale"],
    [acct([], { freshness: { status: "STARTING", label: "Account data checking" } }), null, "STALE", "warn", "LOADED · Account data checking"],
    [{ state: "NOT_LOADED", account_label: "Alpaca PAPER account", message: "Not loaded yet. The read-only account refresh runs automatically.", freshness: { status: "STARTING" } }, null, "UNAVAILABLE", "err", "Positions unknown, not zero."],
    [{ state: "DISABLED", account_label: "Alpaca PAPER account", message: "No Alpaca PAPER broker is configured, so no account positions are loaded." }, null, "UNAVAILABLE", "err", "Positions unknown, not zero."],
    [null, "HTTP 500", "ERROR", "err", "Read failed (HTTP 500): unknown, not zero."],
    [null, null, "LOADING", "", "Not read yet on this page: unknown, not zero."]];
  for (const [v, err, state, tone, must] of paper) {
    const c = card(PUI.aoPfModel({ acctPos: v, acctPosError: err }), "paper");
    assert.deepEqual([c.state, c.tone], [state, tone], JSON.stringify(v));
    assert.ok(c.lines.includes(must), c.lines.join(" | "));
    if (v && v.state === "LOADED") assert.ok(c.lines.includes(`read at 2026-11-27 14:02:11 UTC`));
  }
  const rh = { NOT_CONFIGURED: ["UNAVAILABLE", "", "Not configured"], AUTH_REQUIRED: ["UNAVAILABLE", "err", "Login required"], NOT_LOADED: ["UNAVAILABLE", "", "Not loaded yet"],
               LOADED: ["OK", "", "Loaded"], STALE: ["STALE", "warn", "Stale"], ERROR: ["UNAVAILABLE", "err", "Read failed"], constructor: ["UNAVAILABLE", "", "constructor"] };
  for (const [st, [state, tone, word]] of Object.entries(rh)) {
    const c = card(PUI.aoPfModel({ unified: unified({ sources: [unified().sources[0], realSrc({ state: st, message: `msg ${st}` })] }) }), "real");
    assert.deepEqual([c.state, c.tone, c.title], [state, tone, "Robinhood · REAL · user managed"], st);
    assert.equal(c.lines[0], `REAL · ${word}`);
    assert.ok(c.lines.includes("read at 2026-11-27 14:02:11 UTC") && c.lines.includes(`msg ${st}`) && c.lines.includes("Read only · not an execution broker"));
    assert.equal(c.lines.includes("Holdings unknown, not zero."), !["LOADED", "STALE"].includes(st), st);
  }
  const rl = card(PUI.aoPfModel({ unifiedBusy: true, unifiedReadAt: Date.parse(AT) }), "real");
  assert.deepEqual([rl.state, rl.lines[0]], ["LOADING", "Reading… (started 14:02 UTC): unknown, not zero."]);
  assert.equal(card(PUI.aoPfModel({ unifiedBusy: true, unifiedError: "HTTP 502", unifiedReadAt: Date.parse(AT) }), "unified").lines[0],
               "Reading again… (started 14:02 UTC); the last read failed (HTTP 502): unknown, not zero.");
  assert.equal(card(PUI.aoPfModel({ unifiedError: "HTTP 502" }), "real").lines[0], "Read failed (HTTP 502): unknown, not zero.");
  for (const [st, tone, word] of [["COMPLETE", "", "Complete"], ["STALE_SOURCE", "warn", "A source is stale"], ["PARTIAL", "warn", "Partial"], ["UNAVAILABLE", "err", "Unavailable"], ["WEIRD", "err", "WEIRD"]]) {
    const c = card(PUI.aoPfModel({ unified: unified({ state: st, disclosure: ["Robinhood · REAL · user managed: not configured - not included (unknown, not zero)."] }), unifiedReadAt: Date.parse(AT) }), "unified");
    assert.deepEqual([c.state, c.tone, c.lines[0]], [st, tone, `${word} · requested at 14:02 UTC by this page`]);
    assert.equal(c.lines[1], "Robinhood · REAL · user managed: not configured - not included (unknown, not zero).");
  }
  const pos = { positions: [{ symbol: "A", state: "OPEN", quantity: 1 }, { symbol: "B", state: "CLOSED" }] };
  const ok = card(PUI.aoPfModel({ posData: pos, posSeenAt: Date.parse(AT) }), "bot");
  assert.deepEqual([ok.state, ok.lines[0], ok.lines[1]], ["OK", "Read OK · first shown at 14:02 UTC", "1 open · 1 closed"]);
  const kept = card(PUI.aoPfModel({ posData: pos, posError: "Positions unavailable (HTTP 503).", posSeenAt: Date.parse(AT) }), "bot");
  assert.deepEqual([kept.state, kept.tone, kept.lines[0]], ["STALE", "warn", "Last read failed: Positions unavailable (HTTP 503). Showing an earlier read, first shown at 14:02 UTC."]);
  assert.deepEqual(card(PUI.aoPfModel({ posError: "Positions unavailable (HTTP 500)." }), "bot").state, "ERROR");
  // the cards in the DOM carry their key, state and tone class
  const b = build({ acctPos: acct([], { freshness: { status: "STALE", label: "Account data stale" } }), unified: unified({ state: "PARTIAL" }) });
  assert.deepEqual(all(b.host).filter((n) => n.dataset.aoPfSrc).map((n) => [n.dataset.aoPfSrc, n.dataset.aoPfState, n.className]),
                   [["paper", "STALE", "ao-pf-src ao-pf-tone-warn"], ["real", "OK", "ao-pf-src"], ["bot", "LOADING", "ao-pf-src"], ["unified", "PARTIAL", "ao-pf-src ao-pf-tone-warn"]]);
});

test("P2 money (C): PAPER and REAL equity in two cells, never one value; REAL unknown names the source's state; ownership cells none versus unknown, not zero; a SYNTHETIC source is never called REAL anywhere", () => {
  const kv = kvOf(build({ unified: unified() }).host);
  assert.equal(kv["equity-paper"], "100000.00 · as of 2026-11-27 14:02:11 UTC");
  assert.equal(kv["equity-real"], "5000.00 · as of 2026-11-27 14:02:11 UTC");
  assert.equal(kv.invested, "1234.56 · GROSS (sum of absolute position values; PAPER + REAL)");
  for (const v of Object.values(kv)) assert.ok(!(v.includes("100000.00") && v.includes("5000.00")) && !v.includes("105000.00"), v);
  const b = build({ unified: unified() });
  assert.deepEqual(all(b.host).filter((n) => n.className === "ao-pf-k").map((n) => n.textContent).slice(0, 2), ["Equity · PAPER", "Equity · REAL"]);
  const none = kvOf(build({ unified: unified({ equity: { paper: { equity: null }, real_external: null, note: "" }, sources: [unified().sources[0], realSrc({ state: "NOT_CONFIGURED" })] }) }).host);
  assert.equal(none["equity-paper"], "not reported");
  assert.equal(none["equity-real"], "unknown (Robinhood · REAL · user managed: Not configured)");
  const own = kvOf(build({ unified: unified({ exposure: exposure({ known_sources: ["ALPACA_PAPER"], basis: "KNOWN_SOURCES_ONLY", by_ownership: { BOT_MANAGED: "11.00", ODDITY: "1.00" }, by_account_type: {} }) }) }).host);
  assert.deepEqual([own["own-BOT_MANAGED"], own["own-EXTERNAL"], own["own-NEEDS_REVIEW"], own["own-USER_MANAGED"], own["own-ODDITY"]], ["11.00", "none", "none", "unknown, not zero", "1.00"]);
  assert.equal(own.type, "none in the known sources; the others are unknown, not zero");
  assert.ok(own.invested.endsWith(" (known sources only)"));
  assert.deepEqual([kv["type-PAPER"], kv["type-REAL"], kv.largest, kv.top5, kv.unvalued], ["22.00", "404.00", "AAPL · 25.35%", "100.00%", "1 (no usable price; left out of the values)"]);
  // SYNTHETIC: never the word REAL in any text the section shows (the server's generic measure is not shown for it); the positive control shows REAL
  const syn = build({ acctPos: acct([acctRow("AAPL", "EXTERNAL")]), unified: synthetic() });
  assert.equal(syn.text.filter((t) => /\bREAL\b/.test(t)).length, 0, syn.text.filter((t) => /\bREAL\b/.test(t)).join(" | "));
  assert.ok(syn.text.includes("Equity · SYNTHETIC (not a real account)") && syn.text.includes("User managed · SYNTHETIC (not a real account) · read only"));
  assert.ok(syn.text.some((t) => t.startsWith("Synthetic data, not a real account: the bot never trades, exits or resizes these holdings.")));
  assert.ok(build({ unified: unified() }).text.some((t) => /\bREAL\b/.test(t)));
  // no payload: the money summary says why, with no cell
  const empty = build({ unifiedError: "HTTP 502" });
  assert.deepEqual(Object.keys(kvOf(empty.host)), []);
  assert.ok(empty.text.includes("Read failed (HTTP 502): unknown, not zero."));
});

test("P2 exposure (E): the server's strings exactly (a mutated weight_pct shows as mutated), part unvalued, the per-account breakdown with ownership and the duplicate marker, sectors, unclassified and the warnings verbatim, in folds", () => {
  const u = unified();
  u.exposure.by_symbol[0].weight_pct = "99.99";                                                  // not what the values would give: shown as sent
  u.exposure.total_market_value = "7.00";
  const b = build({ unified: u });
  const rows = all(b.host).filter((n) => n.tagName === "TR" && n.dataset.aoPfRow && n.parent && n.parent.parent && n.parent.parent.parent && n.parent.parent.parent.dataset.aoPfFold === "symbol");
  assert.deepEqual(rows.map((r) => r.children.map((c) => c.textContent)), [
    ["AAPL", "3", "313.00", "99.99%", "PAPER 1 (external); REAL 2 (user managed) · held in more than one account"],
    ["BBB", "4", "40.00 (part unvalued)", "not reported", "PAPER 4 (bot)"]]);
  assert.deepEqual(rows.map((r) => r.dataset.aoPfDup || ""), ["1", ""]);
  assert.equal(kvOf(b.host).invested, "7.00 · GROSS (sum of absolute position values; PAPER + REAL)");
  assert.deepEqual(Object.keys(b.folds), ["symbol", "sector", "warnings"]);
  assert.ok(b.text.includes("By sector (1)") && b.text.includes("Unclassified value: 22.00") && b.text.includes("32.72%"));
  assert.deepEqual(all(b.host).filter((n) => n.dataset.aoPfCode).map((n) => [n.dataset.aoPfCode, n.className, n.textContent]),
                   [["DUPLICATE_SYMBOL", "pui-sub", "AAPL is held in 2 accounts"], ["CONCENTRATION", "pui-warn", "AAPL is 25.35% of the known invested value."]]);
  const quiet = build({ unified: unified({ warnings: [], exposure: exposure({ by_symbol: [], by_sector: [] }) }) });
  assert.ok(quiet.text.includes("No known position in any account.") && quiet.text.includes("No exposure warning."));
});

test("P2 hostile payloads: markup and prototype names in a symbol, a label, a message, a warning, a sector, a state and an ownership become text only; no element is made from them", () => {
  const H = ['<img src=x onerror="globalThis.__aoPfHit=1">', "</td><script>globalThis.__aoPfHit=2</script>", '"><b>x</b>', "${7*7}", "constructor", "__proto__"];
  const acctP = acct(H.map((h, i) => acctRow(`${h}${i}`, i % 2 ? h : "EXTERNAL", { management_label: h, management_text: h, qty: h })), { account_label: H[0], message: H[1] });
  const u = unified({ state: H[2], disclosure: [H[3]], sources: [unified().sources[0], realSrc({ label: H[1], state: H[4], message: H[0] })],
                      rows: [realRow(H[0], { sector: H[1], ownership: H[5] }), realRow(H[2], { sector: H[3] })],
                      exposure: exposure({ by_symbol: [{ symbol: H[1], gross_quantity: H[0], gross_market_value: H[2], weight_pct: H[3], accounts: [{ account_type: H[0], ownership: H[4], quantity: H[5] }] }],
                                           by_sector: [{ sector: H[0], market_value: H[1], weight_pct: H[2] }], by_ownership: { [H[0]]: H[1] }, by_account_type: { [H[2]]: H[3] } }),
                      warnings: [{ code: H[0], level: H[1], text: H[2] }], equity: { paper: { equity: H[0] }, real_external: { equity: H[1] }, note: H[2] } });
  const b = build({ acctPos: acctP, unified: u, posData: { positions: [{ symbol: H[1], state: H[0], quantity: 1, average_entry_price: "1.00", pnl_status: H[2] }] } });
  assert.deepEqual([...new Set(b.made.map((n) => n.tagName))].filter((t) => !TAGS.has(t)), []);
  assert.equal(b.made.some((n) => Object.keys(n.attrs).length), false);                         // no attribute at all: class, text and dataset only
  for (const h of H) assert.ok(b.text.some((t) => t.includes(h)), h);
  assert.equal(globalThis.__aoPfHit, undefined);
  assert.ok(b.text.includes(`${H[0]} · ${H[1]}`) || b.text.some((t) => t.includes(H[0])));
  // the model's group keys for prototype names are their own keys (a table lookup by "__proto__" finds nothing)
  assert.ok(PUI.aoPfModel({ acctPos: acctP }).groups.some((g) => g.key === "PAPER:__proto__"));
});

test("P2 trigger (OD-P2-6 a): nothing outside POSITIONS; on POSITIONS one build, placed directly before #pui-positions; no rebuild on identical inputs; a changed input or value rebuilds; folds kept; a failure is shown and contained; no request or timer; aoPfForce swaps in a fixture and back", () => {
  withPage((d, sent) => {
    PUI.state.section = "trade";
    const before = d.made.length;
    assert.equal(PUI.aoPfTick(Date.parse(AT)), false);
    assert.equal(d.made.length, before);
    PUI.state.section = "positions";
    PUI.state.acctPos = acct([acctRow("AAA", "BOT")]);
    PUI.state.unified = unified();
    assert.equal(PUI.aoPfTick(Date.parse(AT)), true);
    const sec = d.tab.children[0];
    assert.deepEqual([d.tab.children.length, sec.id, sec.className, d.tab.children[1].id], [2, "ao-pf", "pui-section ao-pf", "pui-positions"]);
    assert.equal(PUI.aoPfStore().builds, 1);
    const first = sec.children[0];
    assert.equal(first.textContent, "Portfolio overview");
    for (let i = 0; i < 3; i++) assert.equal(PUI.aoPfTick(Date.parse(AT)), false);              // identical inputs: no rebuild
    assert.equal(PUI.aoPfStore().builds, 1);
    assert.equal(sec.children[0], first);
    PUI.aoPfStore().folds.symbol.open = true;                                                     // the user opened a fold
    PUI.state.unified = unified({ state: "PARTIAL" });                                            // a new payload object
    assert.equal(PUI.aoPfTick(Date.parse(AT)), true);
    assert.equal(PUI.aoPfStore().builds, 2);
    assert.notEqual(sec.children[0], first);
    assert.equal(PUI.aoPfStore().folds.symbol.open, true);
    PUI.state.unifiedBusy = true;                                                                 // a value change (the loader's busy flag)
    assert.equal(PUI.aoPfTick(Date.parse(AT)), true);
    assert.equal(PUI.aoPfStore().builds, 3);
    assert.equal(d.tab.children.length, 2);                                                       // still one section
    // a failure while building: shown, contained, not rebuilt every tick
    PUI.state.unified = { state: "COMPLETE", sources: [], get exposure() { throw new Error("boom"); } };
    assert.equal(PUI.aoPfTick(Date.parse(AT)), false);
    const failed = all(sec).find((n) => n.dataset.aoPf === "DISPLAY_FAILED");
    assert.ok(failed && failed.textContent === "Portfolio overview could not be displayed (boom)." && failed.className === "pui-bad ao-pf-failed");
    assert.equal(PUI.aoPfTick(Date.parse(AT)), false);
    assert.equal(PUI.aoPfStore().builds, 3);
    // the fixture hook: a fixture in place, rendered at once; null brings the page's own payloads back
    assert.equal(PUI.aoPfForce({ acctPos: acct([acctRow("FIX", "EXTERNAL")]), unified: unified() }), true);
    assert.equal(PUI.aoPfStore().builds, 4);
    assert.ok(texts(sec).includes("FIX"));
    PUI.state.unified = unified();
    assert.equal(PUI.aoPfForce(null), false);
    assert.equal(PUI.aoPfStore().builds, 5);
    assert.ok(!texts(sec).includes("FIX") && texts(sec).includes("AAA"));
    // the live inputs: the page's own state and the Paper Bot status in memory, never a copy
    globalThis.window.PaperBot.state.data = { cards: [] };
    const inp = PUI.aoPfInputs();
    assert.equal(inp.unified, PUI.state.unified);
    assert.equal(inp.exec, globalThis.window.PaperBot.state.data);
    assert.deepEqual(sent, []);                                                                   // no fetch, no timer
  });
});

test("P2 source rules: the aoPf block reads only memory and writes only AO's own store and nodes: no request, reader, timer, listener, markup string, shell-state write, sum or banned word; one declared alias of #pui-positions; aoTick's one added line", () => {
  assert.ok(P2.length > 10000, String(P2.length));
  const code = P2.replace(/^\s*\/\/.*$/gm, "");
  for (const bad of [/\bfetch\s*\(/, /\bgetJson\b/, /\/api\//, /\bload[A-Z]\w*\s*\(/, /setTimeout|setInterval|requestAnimationFrame|queueMicrotask|MutationObserver/, /addEventListener|\.on[a-z]+\s*=/,
                     /innerHTML|outerHTML|insertAdjacentHTML|setHtml|document\.write/, /<[a-zA-Z\/]/, /\.reduce\(|parseFloat|Math\./, /\b(RiskControls|PaperBot|TraderView)\b/, /localStorage|sessionStorage/,
                     /\.click\b|dispatchEvent/, /(?<![\w$.])state\.(?!ao)[\w$.]+\s*(?:\*\*|<<|>>>?|\|\||&&|\?\?|[-+*/%|&^])?=(?![=>])/, /(?<![\w$.])state\s*\[/, /\.remove\(|\.hidden\s*=|\.style\b|removeAttribute/,
                     /\.(text|label|title|sub|line|value|steps|html)\s*=(?!=)/]) {
    assert.doesNotMatch(code, bad, String(bad));
  }
  assert.doesNotMatch(P2, BANNED);
  assert.doesNotMatch(P2, /robinhood/i);                                                         // the panel freeze's script ban (test_panel_freeze SCRIPT_BAN_PANEL) holds on AO lines
  assert.deepEqual(code.match(/\bNumber\(/g), ["Number("]);                                       // only aoPfHm's clock value
  assert.deepEqual(code.match(/^.*\+=.*$/gm).map((l) => l.trim()), ["aoPf.builds += 1;"]);         // the one counter: a build count, no value is added up
  assert.deepEqual(code.match(/^.*\$\(.*$/gm).map((l) => l.trim()), ['const aoPos = $("pui-positions");']);
  assert.deepEqual(code.match(/^.*insertAdjacentElement.*$/gm).map((l) => l.trim()), ['aoPos.insertAdjacentElement("beforebegin", aoSec);']);
  // DOM writes only on AO's own variables (ao names): text, class, id, dataset, appendChild
  assert.deepEqual((code.match(/(?<![\w$.])(?!ao)[A-Za-z_$][\w$]*(?:\.[\w$]+)*\.(textContent|className|id|dataset\.[\w$]+)\s*=(?!=)/g) || []), []);
  assert.deepEqual((code.match(/(?<![\w$.])(?!ao)[A-Za-z_$][\w$]*(?:\.[\w$]+)*\.(appendChild|insertAdjacentElement|append|prepend)\s*\(/g) || []), []);
  // aoTick: the one added line, calling the P2 step; aoPfTick is called nowhere else but aoPfForce
  const tick = JS.slice(JS.indexOf("  function aoTick() {"), JS.indexOf("  // ---- AO-5 risk and health visibility ----"));
  assert.equal((tick.match(/^\s*aoPfTick\(\);/gm) || []).length, 1);
  assert.deepEqual(JS.replace(/^\s*\/\/.*$/gm, "").split("\n").filter((l) => /\baoPfTick\(/.test(l) && !/function aoPfTick\(/.test(l)).map((l) => l.trim().split("   //")[0].trim()),
                   ["aoPfTick();", "aoPfTick();"]);
  // the export list names the P2 functions for the tests; nothing else of P2 is outside its block
  assert.ok(JS.includes("           AO_PF_TEXT, aoPfStore, aoPfVal, aoPfModel, aoPfBuild, aoPfInputs, aoPfTick, aoPfForce,"));
  // the guard catches a sum injected into the block (the mutation)
  const mutated = code.replace("  function aoPfVal(", "  const aoTot = (aoRows) => aoRows.reduce((aoA, aoR) => aoA + Number(aoR.unrealized_pl), 0);\n  function aoPfVal(");
  assert.match(mutated, /\.reduce\(/);
  assert.equal(mutated.match(/\bNumber\(/g).length, 2);
});

test("P2 CSS: appended last, every subject an .ao-pf class under body.pui; no position, z-index, negative margin, transform, hide or !important; the cards wrap and go one per row below 600 px", () => {
  assert.ok(CSS.indexOf("/* Task AO P2 (portfolio overview") > CSS.indexOf("/* Task AO P1 (Chart and Trade Layout"));
  const body = P2_CSS.replace(/\/\*[\s\S]*?\*\//g, "");
  const rules = [];
  for (const m of body.matchAll(/(@media[^{]+)\{((?:[^{}]*\{[^{}]*\})*[^{}]*)\}|([^{}@]+)\{([^{}]*)\}/g)) {
    if (m[1]) for (const r of m[2].matchAll(/([^{}]+)\{([^{}]*)\}/g)) rules.push([m[1].trim(), r[1].trim(), r[2].trim()]);
    else rules.push(["", m[3].trim(), m[4].trim()]);
  }
  assert.ok(rules.length >= 15, String(rules.length));
  for (const [media, sel, decl] of rules) {
    assert.ok(media === "" || media === "@media (max-width: 599px)", media);
    for (const s of sel.split(",").map((x) => x.trim())) assert.match(s, /^body\.pui \.ao-pf( \.ao-pf-[a-z0-9-]+(\.ao-pf-[a-z0-9-]+|:[a-z-]+)*)?$/, s);
    assert.doesNotMatch(decl, /position\s*:|z-index|margin[a-z-]*\s*:\s*-|transform|translate|display\s*:\s*none|visibility|opacity|!important|calc\(|(?<![\w-])order\s*:|pointer-events/, `${sel} { ${decl} }`);
  }
  assert.ok(body.includes("body.pui .ao-pf .ao-pf-srcs { display: flex; flex-wrap: wrap;") && body.includes("flex: 1 1 14em;") && /@media \(max-width: 599px\) \{\s*body\.pui \.ao-pf \.ao-pf-src \{ flex-basis: 100%; \}/.test(body));
  assert.ok(body.includes("body.pui .ao-pf { overflow-wrap: anywhere; }"));
});
