// Task AO M2b, AO-8 (DESIGN_AO_TRADING_TERMINAL_UI.md): keyboard and accessibility in the product shell, display and navigation only. Escape closes the
// shell's own confirmations and never confirms; Alt+1..4 opens the sections, never in a text field or while any confirmation is open; a confirmation that
// opens takes focus on its Cancel, never its Confirm, and gives it back to its opener when it closes; focus survives the bar's and the panels' rebuilds; a
// Space press on a bar or Risk card button holds the re-render like main's pointer press; the dialogs are named; the section buttons carry aria-current;
// the POSITIONS cards open from the keyboard; the CSS adds a focus ring, reduced motion, phone touch targets, the hidden legacy pill and the modal's
// clearance below the bar. No key reaches a trading or safety action (design principle 5).
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const PUI = require("../../frontend/product_ui.js");

const FRONT = path.join(__dirname, "..", "..", "frontend");
const JS = fs.readFileSync(path.join(FRONT, "product_ui.js"), "utf8").replace(/\r\n/g, "\n");
const CSS = fs.readFileSync(path.join(FRONT, "product_ui.css"), "utf8").replace(/\r\n/g, "\n");
const M2B = JS.slice(JS.indexOf("// Task AO M2b (AO-8 keyboard and accessibility)"), JS.indexOf("// Task AO M2b: end of the keyboard and focus helpers"));
const fnOf = (name) => { const i = JS.indexOf(`function ${name}(`); return JS.slice(i, JS.indexOf("\n  }\n", i) + 4); };
const text = (html) => String(html).replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
const CTX = { editable: false, barConfirm: false, cardConfirm: false, legacyArmed: false, held: false, help: false, modal: false, selector: false, expanded: false };   // M2c: held (m2bf) and help join the context; m2c1: the detail modal; P1: the chart's timeframe selector and Expand view
const P1_CSS = CSS.indexOf("/* Task AO P1 (Chart and Trade Layout"), P1_END = P1_CSS < 0 ? undefined : P1_CSS;   // P1's rules follow M2c's (ao_chart_tf checks them)

// a minimal element: dataset, tagName, focus() recorded, closest() and querySelectorAll() over a fixed tree
function el(tag, data, extra) {
  const e = Object.assign({ tagName: tag.toUpperCase(), dataset: data || {}, isConnected: true, focused: 0, kids: [], up: null, classList: { contains: (c) => (extra && extra.cls || []).includes(c) } }, extra || {});
  e.focus = () => { e.focused += 1; if (globalThis.document) globalThis.document.activeElement = e; };
  if (!(extra && extra.closest)) e.closest = (sel) => { for (let x = e; x; x = x.up) if (x.match && x.match(sel)) return x; return null; };
  e.querySelectorAll = (sel) => { const out = []; const walk = (x) => { for (const k of x.kids) { if (k.match ? k.match(sel) : sel.split(",").map((s) => s.trim()).includes(k.tagName.toLowerCase())) out.push(k); walk(k); } }; walk(e); return out; };
  e.querySelector = (sel) => e.querySelectorAll(sel)[0] || null;
  e.contains = (x) => { for (let y = x; y; y = y.up) if (y === e) return true; return false; };
  e.add = (...ks) => { for (const k of ks) { k.up = e; e.kids.push(k); } return e; };
  return e;
}
function withDocument(fn) {
  const prev = globalThis.document;
  const body = { tagName: "BODY", isConnected: true };
  globalThis.document = { body, activeElement: body };
  try { return fn(globalThis.document); } finally { if (prev === undefined) delete globalThis.document; else globalThis.document = prev; }
}
function resetShell() { PUI.state.barConfirm = false; PUI.state.confirm = null; PUI.state.pressAt = 0; const s = PUI.aoStore(); s.open = {}; s.opener = {}; s.keyHold = false; s.help = { open: false, opener: null }; s.helpClosedDuringKey = false; }

test("AO-8 keys: Escape closes the open confirmation (bar first, then the Risk card's) and nothing else; Alt+1..4 opens the four sections only with Alt alone, never in a text field, on a repeat, or while any confirmation is open; every other key does nothing (exhaustive)", () => {
  const k = (over, ctx) => PUI.aoKeyAction(Object.assign({ key: "", code: "", altKey: false, ctrlKey: false, metaKey: false, shiftKey: false, repeat: false }, over), ctx === undefined ? CTX : ctx);
  assert.deepEqual(k({ key: "Escape", code: "Escape" }, { ...CTX, barConfirm: true }), { kind: "escape", which: "bar" });
  assert.deepEqual(k({ key: "Escape", code: "Escape" }, { ...CTX, cardConfirm: true }), { kind: "escape", which: "card" });
  assert.deepEqual(k({ key: "Escape", code: "Escape" }, { ...CTX, barConfirm: true, cardConfirm: true }), { kind: "escape", which: "bar" });   // the Stop's own first
  assert.equal(k({ key: "Escape", code: "Escape" }), null);                                                  // nothing open: nothing
  assert.equal(k({ key: "Escape", code: "Escape" }, { ...CTX, legacyArmed: true }), null);                    // a legacy panel's second click: its own (D-M2-1)
  for (let i = 1; i <= 4; i += 1) assert.deepEqual(k({ key: String(i), code: `Digit${i}`, altKey: true }), { kind: "nav", index: i - 1 });
  assert.deepEqual(k({ key: "¡", code: "Digit1", altKey: true }), { kind: "nav", index: 0 });                  // layout independent: e.code
  for (const ctx of [{ ...CTX, editable: true }, { ...CTX, barConfirm: true }, { ...CTX, cardConfirm: true }, { ...CTX, legacyArmed: true }, {}, null]) {
    assert.equal(k({ key: "2", code: "Digit2", altKey: true }, ctx), null, JSON.stringify(ctx));
  }
  for (const mod of [{ ctrlKey: true }, { metaKey: true }, { shiftKey: true }, { repeat: true }, { altKey: false }]) assert.equal(k({ key: "2", code: "Digit2", altKey: true, ...mod }), null, JSON.stringify(mod));
  // exhaustive: no key, modifier or context combination returns anything but null, a nav to one of the four sections, or an Escape that closes
  const keys = ["Escape", "Enter", " ", "Tab", "s", "S", "p", "c", "r", "x", "1", "2", "5", "0", "Delete", "Backspace", "F2", "ArrowDown", "Home"];
  const codes = ["Escape", "Enter", "Space", "Tab", "KeyS", "KeyP", "KeyC", "KeyR", "KeyX", "Digit1", "Digit2", "Digit3", "Digit4", "Digit5", "Digit0", "Numpad1", "F2"];
  const kinds = new Set();
  for (const key of keys) for (const code of codes) for (const m of [0, 1, 2, 3, 4, 5, 6, 7, 8, 15, 31]) for (const ctx of [CTX, { ...CTX, barConfirm: true }, { ...CTX, cardConfirm: true }, { ...CTX, editable: true }]) {
    const r = k({ key, code, altKey: !!(m & 1), ctrlKey: !!(m & 2), metaKey: !!(m & 4), shiftKey: !!(m & 8), repeat: !!(m & 16) }, ctx);
    if (r === null) continue;
    kinds.add(JSON.stringify(r));
    assert.ok((r.kind === "nav" && [0, 1, 2, 3].includes(r.index)) || (r.kind === "escape" && ["bar", "card"].includes(r.which)), JSON.stringify(r));
  }
  assert.deepEqual([...kinds].sort(), ['{"kind":"escape","which":"bar"}', '{"kind":"escape","which":"card"}', '{"kind":"nav","index":0}', '{"kind":"nav","index":1}', '{"kind":"nav","index":2}', '{"kind":"nav","index":3}'].sort());
  assert.equal(PUI.aoKeyAction(null), null);
});

test("AO-8 key context: text fields, the shell's own confirmations and the legacy panels' armed second clicks, read from memory with the real field names (risk_controls.js state.confirmClear, paper_bot.js state.confirmEnable)", () => {
  resetShell();
  for (const tag of ["input", "textarea", "select"]) assert.equal(PUI.aoKeyContext(el(tag)).editable, true, tag);
  assert.equal(PUI.aoKeyContext(el("div", {}, { isContentEditable: true })).editable, true);
  assert.deepEqual(PUI.aoKeyContext(el("button")), CTX);
  PUI.state.barConfirm = true; PUI.state.confirm = "stop";
  assert.deepEqual(PUI.aoKeyContext(el("button")), { ...CTX, barConfirm: true, cardConfirm: true });
  resetShell();
  const prev = [globalThis.RiskControls, globalThis.PaperBot];
  try {
    globalThis.RiskControls = { state: { confirmClear: true } };
    assert.equal(PUI.aoKeyContext(el("button")).legacyArmed, true);
    globalThis.RiskControls = { state: { confirmClear: false } }; globalThis.PaperBot = { state: { confirmEnable: true } };
    assert.equal(PUI.aoKeyContext(el("button")).legacyArmed, true);
    globalThis.PaperBot = { state: { confirmEnable: false } };
    assert.equal(PUI.aoKeyContext(el("button")).legacyArmed, false);
  } finally {
    if (prev[0] === undefined) delete globalThis.RiskControls; else globalThis.RiskControls = prev[0];
    if (prev[1] === undefined) delete globalThis.PaperBot; else globalThis.PaperBot = prev[1];
  }
  const rcSrc = fs.readFileSync(path.join(FRONT, "risk_controls.js"), "utf8"), pbSrc = fs.readFileSync(path.join(FRONT, "paper_bot.js"), "utf8");
  assert.ok(/confirmClear: false/.test(rcSrc) && /confirmEnable: false/.test(pbSrc));                           // the fields exist where they are read
});

test("AO-8 Escape through the real handler: it closes the bar's or the Risk card's confirmation with the Cancel paths' own calls, prevents the key's default, and changes nothing else (no outcome, nothing sent)", () => {
  resetShell();
  const ev = (over) => Object.assign({ key: "Escape", code: "Escape", target: el("body"), prevented: 0, preventDefault() { this.prevented += 1; } }, over);
  PUI.state.barConfirm = true; PUI.state.notSent = null;
  const e1 = ev();
  PUI.aoOnKeyDown(e1);                                                                            // renderStatus has no page in Node: the handler's catch holds it
  assert.ok(PUI.state.barConfirm === false && e1.prevented === 1 && PUI.state.notSent === null);
  PUI.state.confirm = "stop";
  const e2 = ev();
  PUI.aoOnKeyDown(e2);
  assert.ok(PUI.state.confirm === null && e2.prevented === 1 && PUI.state.notSent === null);
  const e3 = ev();
  PUI.aoOnKeyDown(e3);                                                                            // nothing open
  assert.equal(e3.prevented, 0);
  const handler = fnOf("aoOnKeyDown");
  assert.ok(handler.includes('if (aoA.which === "bar") { closeBarConfirm(); renderStatus(); } else { closeConfirm(); renderCards(); }'), handler);
  assert.ok(JS.includes('if (k === "stop-bar-cancel") { closeBarConfirm(); renderStatus(); return; }') && JS.includes('if (k === "cancel") { closeConfirm(); renderCards(); return; }'));   // the same calls as Cancel
  resetShell();
});

test("AO-8 the keyboard press hold mirrors main's pointer protection: a Space keydown on a bar or Risk card button sets state.pressAt, its keyup or a focusout releases it; Enter is not held; a pointer's hold is left to main", () => {
  resetShell();
  const inBar = el("button", { pui: "stop-bar" }, { closest: (sel) => (sel === "#pui-status, #pui-cards" ? {} : null) });
  const outside = el("button", { pui: "x" }, { closest: () => null });
  PUI.aoOnKeyDown({ key: " ", code: "Space", target: inBar, preventDefault() {} });
  assert.ok(PUI.state.pressAt > 0 && PUI.aoStore().keyHold === true);
  PUI.aoOnKeyRelease({ type: "keyup", code: "KeyA" });                                            // another key's keyup: still held
  assert.ok(PUI.state.pressAt > 0);
  PUI.aoOnKeyRelease({ type: "keyup", code: "Space" });
  assert.ok(PUI.state.pressAt === 0 && PUI.aoStore().keyHold === false);
  PUI.aoOnKeyDown({ key: " ", code: "Space", target: inBar, preventDefault() {} });
  PUI.aoOnKeyRelease({ type: "focusout" });                                                       // a lost keyup can never freeze the bar
  assert.equal(PUI.state.pressAt, 0);
  for (const e of [{ key: "Enter", code: "Enter", target: inBar }, { key: " ", code: "Space", target: outside }, { key: " ", code: "Space", target: inBar, repeat: true }]) {
    PUI.aoOnKeyDown({ ...e, preventDefault() {} });
    assert.equal(PUI.state.pressAt, 0, JSON.stringify({ key: e.key, repeat: !!e.repeat }));
  }
  PUI.state.pressAt = 12345;                                                                      // a pointer's hold (main's pointerdown)
  PUI.aoOnKeyRelease({ type: "focusout" });
  assert.equal(PUI.state.pressAt, 12345);                                                         // main's own release clears it, never this one
  resetShell();
  const src = JS.slice(JS.indexOf("  function mount() {"), JS.indexOf("  if (typeof document !== \"undefined\") {"));
  assert.ok(src.includes('document.addEventListener("pointerdown", (e) => { if (e.target && e.target.closest && e.target.closest("#pui-status, #pui-cards")) state.pressAt = Date.now(); }, true);'));   // the rule mirrored
  assert.ok(/function holding\(\) \{ return !!state\.pressAt && Date\.now\(\) - state\.pressAt < 1000; \}/.test(JS));   // and it ages out after 1 s anyway
});

test("AO-8 focus: a confirmation that opens takes focus on its Cancel, never its Confirm; when it closes, focus goes back to its opener; a rebuild that dropped focus gives it back to the same control, and a Confirm's lost focus to its Cancel; focus elsewhere is never taken", () => {
  withDocument((doc) => {
    resetShell();
    const mk = () => {
      const confirm = el("button", { pui: "stop-bar-confirm" }), cancel = el("button", { pui: "stop-bar-cancel" });
      const dlg = el("div", { puiConfirm: "stop-bar" }, { match: (s) => s === "[data-pui-confirm]" }).add(confirm, cancel);
      const stop = el("button", { pui: "stop-bar" }), sys = el("button", { pui: "system" });
      const host = el("div", {}, { match: () => false }).add(sys, stop, dlg);
      return { host, dlg, confirm, cancel, stop, sys };
    };
    // opened (the user's press on the Stop, remembered as the opener)
    let d = mk();
    PUI.aoOnPress({ target: Object.assign(d.stop, { closest: (s) => (s === "[data-pui]" ? d.stop : s === "#pui-status" ? d.host : null) }) });
    assert.equal(PUI.aoStore().opener.status, "stop-bar");
    PUI.aoOnPress({ target: Object.assign(d.confirm, { closest: (s) => (s === "[data-pui]" ? d.confirm : s === "#pui-status" ? d.host : null) }) });
    assert.equal(PUI.aoStore().opener.status, "stop-bar");                                     // a Confirm or Cancel press is never an opener
    PUI.state.barConfirm = true;
    doc.activeElement = d.stop;
    PUI.aoFocusAfter("status", d.host, "pui:stop-bar");
    assert.ok(d.cancel.focused === 1 && d.confirm.focused === 0);
    // a rebuild while open, focus lost from Confirm: to Cancel, never back onto Confirm
    d = mk();
    doc.activeElement = doc.body;
    PUI.aoFocusAfter("status", d.host, "pui:stop-bar-confirm");
    assert.ok(d.cancel.focused === 1 && d.confirm.focused === 0);
    // closed: back to the opener
    d = mk();
    PUI.state.barConfirm = false;
    doc.activeElement = doc.body;
    PUI.aoFocusAfter("status", d.host, "pui:stop-bar-cancel");
    assert.ok(d.stop.focused === 1 && d.cancel.focused === 0 && d.confirm.focused === 0);
    // a plain rebuild: the same control; focus somewhere live is never taken
    d = mk();
    doc.activeElement = doc.body;
    PUI.aoFocusAfter("status", d.host, "pui:system");
    assert.equal(d.sys.focused, 1);
    d = mk();
    const elsewhere = el("input");
    doc.activeElement = elsewhere;
    PUI.aoFocusAfter("status", d.host, "pui:system");
    assert.ok(d.sys.focused === 0 && doc.activeElement === elsewhere);
    // opening while focus is in a text field still focuses Cancel (the user's own press opened it), and a key that no longer exists focuses nothing
    PUI.state.barConfirm = true; PUI.aoStore().open = {};
    d = mk();
    PUI.aoFocusAfter("status", d.host, null);
    assert.equal(d.cancel.focused, 1);
    PUI.state.barConfirm = false; PUI.aoStore().open = {};
    d = mk();
    doc.activeElement = doc.body;
    PUI.aoFocusAfter("positions", d.host, "pui:gone");
    assert.ok([d.stop, d.sys, d.cancel, d.confirm].every((b) => b.focused === 0));
    resetShell();
  });
  assert.equal(PUI.aoEscapeTargetIn(null), null);
  const only = el("div").add(el("button", { pui: "stop-confirm" }));
  assert.equal(PUI.aoEscapeTargetIn(only), null);                                                       // never falls back to a Confirm
});

test("m2bf FR-L-1: while a press is held in the bar or the Risk card (a pointer's from main's pointerdown, or the keyboard's Space hold), Escape does nothing (AC-1a); once a Confirm click has run, its own dialog is already closed, so Escape changes nothing and shows no message (AC-1b); with no press held it closes as in M2b (AC-1c)", () => {
  resetShell();
  const esc = () => ({ key: "Escape", code: "Escape", target: el("body"), prevented: 0, preventDefault() { this.prevented += 1; } });
  // the Step 0 ordering, modelled: mousedown on Confirm (main's pointerdown sets state.pressAt), Escape keydown, then the release
  for (const [which, set, read] of [["bar", () => { PUI.state.barConfirm = true; }, () => PUI.state.barConfirm], ["card", () => { PUI.state.confirm = "clear"; }, () => PUI.state.confirm]]) {
    set();
    PUI.state.pressAt = Date.now();                                                               // the pointer's hold (main: pointerdown in #pui-status / #pui-cards)
    const e = esc();
    PUI.aoOnKeyDown(e);
    assert.ok(e.prevented === 0 && !!read(), `${which}: the dialog stays, the key is not consumed`);
    PUI.state.pressAt = 0;                                                                        // main's pointerup
    const e2 = esc();
    PUI.aoOnKeyDown(e2);                                                                          // AC-1c: no press held: closes, as in M2b
    assert.ok(e2.prevented === 1 && !read(), `${which}: closed once the press is released`);
  }
  // the keyboard form: Space held on the bar's Confirm, Escape, then the Space keyup
  PUI.state.barConfirm = true;
  const confirmBtn = el("button", { pui: "stop-bar-confirm" }, { closest: (sel) => (sel === "#pui-status, #pui-cards" ? {} : null) });
  PUI.aoOnKeyDown({ key: " ", code: "Space", target: confirmBtn, preventDefault() {} });
  const e3 = esc();
  PUI.aoOnKeyDown(e3);
  assert.ok(e3.prevented === 0 && PUI.state.barConfirm === true && PUI.state.pressAt > 0);
  PUI.aoOnKeyRelease({ type: "keyup", code: "Space" });
  assert.equal(PUI.state.pressAt, 0);
  // AC-1b: a Confirm click has run (onAction "stop-bar-confirm" calls closeBarConfirm first): its own dialog is already closed, so Escape changes nothing
  PUI.state.barConfirm = false; PUI.state.notSent = null;
  const e4 = esc();
  PUI.aoOnKeyDown(e4);
  assert.ok(e4.prevented === 0 && PUI.state.barConfirm === false && PUI.state.notSent === null);
  assert.ok(JS.includes('if (k === "stop-bar-confirm") { closeBarConfirm();') && JS.includes('if (k === "stop-confirm") { closeConfirm();') && JS.includes('if (k === "clear-confirm") { closeConfirm();')
            && JS.includes('if (k === "auto-on-confirm") { closeConfirm();'));                     // every Confirm path closes its dialog before it acts
  assert.doesNotMatch(M2B.replace(/^\s*\/\/.*$/gm, ""), /cancell?ed/i);                            // AO never says "cancelled"
  const handler = fnOf("aoOnKeyDown");
  assert.ok(handler.indexOf('if (aoA.kind === "escape" && state.pressAt) return;') > 0 && handler.indexOf('if (aoA.kind === "escape" && state.pressAt) return;') < handler.indexOf("aoE.preventDefault();\n      if (aoA.kind === \"escape\")"));
  resetShell();
});

test("m2bf FR-L-2: a repeated Enter (held) on a bar or Risk card button is ignored (preventDefault, nothing else); the first Enter keeps its native click; a repeat elsewhere is untouched", () => {
  resetShell();
  const shellBtn = (pui) => el("button", { pui }, { closest: (sel) => (sel === "#pui-status, #pui-cards" ? {} : null) });
  const outside = el("button", { pui: "x" }, { closest: () => null });
  const ev = (over) => Object.assign({ key: "Enter", code: "Enter", repeat: false, prevented: 0, preventDefault() { this.prevented += 1; } }, over);
  for (const pui of ["stop-bar", "stop-bar-cancel", "stop-bar-confirm", "cancel", "auto-on"]) {
    const r = ev({ repeat: true, target: shellBtn(pui) });
    PUI.aoOnKeyDown(r);
    assert.equal(r.prevented, 1, pui);
  }
  const first = ev({ target: shellBtn("stop-bar") });
  PUI.aoOnKeyDown(first);
  assert.equal(first.prevented, 0);                                                              // native: its click opens the confirmation once
  const away = ev({ repeat: true, target: outside });
  PUI.aoOnKeyDown(away);
  assert.equal(away.prevented, 0);
  assert.equal(PUI.state.pressAt, 0);                                                             // Enter never holds
  PUI.state.barConfirm = true;                                                                    // a repeat with the confirmation open: ignored, the dialog stays
  const r2 = ev({ repeat: true, target: shellBtn("stop-bar-cancel") });
  PUI.aoOnKeyDown(r2);
  assert.ok(r2.prevented === 1 && PUI.state.barConfirm === true);
  resetShell();
});

test("m2bf FR-L-3: focus goes back to an opener only when it was inside the host before the rebuild (AC-3a); a confirmation whose kind changes takes focus on its new Cancel (AC-3b); a keyboard release never ends a pointer's hold (AC-3c, QA m2b LOW-3)", () => {
  withDocument((doc) => {
    resetShell();
    const mk = (kind) => {
      const confirm = el("button", { pui: `${kind}-confirm` }), cancel = el("button", { pui: "cancel" });
      const dlg = el("div", { puiConfirm: kind }, { match: (s) => s === "[data-pui-confirm]" }).add(confirm, cancel);
      const opener = el("button", { pui: kind });
      return { host: el("div", {}, { match: () => false }).add(opener, dlg), confirm, cancel, opener };
    };
    // AC-3a: the card's confirmation times out while focus is on the page body: focus is not moved
    PUI.state.confirm = "stop";
    let d = mk("stop");
    PUI.aoFocusAfter("cards", d.host, null);                                                     // opened: Cancel
    assert.equal(d.cancel.focused, 1);
    doc.activeElement = doc.body;                                                                // the user moved away (focus on the body)
    PUI.state.confirm = null;
    d = mk("stop");
    PUI.aoFocusAfter("cards", d.host, PUI.aoFocusSave(d.host));                                  // the timeout's rebuild: nothing was focused inside
    assert.ok(d.opener.focused === 0 && d.cancel.focused === 0 && d.confirm.focused === 0);
    // AC-3a, positive: Escape or Cancel with focus inside the dialog: back to the opener
    PUI.state.confirm = "stop"; PUI.aoStore().open = {}; PUI.aoStore().opener.cards = "stop";
    d = mk("stop");
    PUI.aoFocusAfter("cards", d.host, null);
    PUI.state.confirm = null;
    doc.activeElement = doc.body;
    PUI.aoFocusAfter("cards", d.host, "pui:cancel");
    assert.equal(d.opener.focused, 1);
    // AC-3b: the card's Stop confirmation, then Enable Paper Auto: the new dialog's Cancel, never its Confirm
    PUI.state.confirm = "stop"; PUI.aoStore().open = {};
    d = mk("stop");
    PUI.aoFocusAfter("cards", d.host, null);
    PUI.state.confirm = "auto-on";
    const d2 = mk("auto-on");
    doc.activeElement = d.opener;                                                                // focus live on the Enable button the user pressed
    PUI.aoFocusAfter("cards", d2.host, "pui:auto-on");
    assert.ok(d2.cancel.focused === 1 && d2.confirm.focused === 0);
    resetShell();
  });
  // AC-3c: Space keydown (the keyboard's hold), then a pointerdown (main sets its own state.pressAt), then the Space keyup: the pointer's hold stays
  resetShell();
  const btn = el("button", { pui: "system" }, { closest: (sel) => (sel === "#pui-status, #pui-cards" ? {} : null) });
  PUI.aoOnKeyDown({ key: " ", code: "Space", target: btn, preventDefault() {} });
  const keyAt = PUI.state.pressAt;
  PUI.state.pressAt = keyAt + 5;                                                                  // main's pointerdown, a moment later
  PUI.aoOnKeyRelease({ type: "keyup", code: "Space" });
  assert.equal(PUI.state.pressAt, keyAt + 5);
  PUI.aoOnKeyDown({ key: " ", code: "Space", target: btn, preventDefault() {} });
  PUI.state.pressAt += 7;
  PUI.aoOnKeyRelease({ type: "focusout" });
  assert.ok(PUI.state.pressAt > 0 && PUI.aoStore().keyHold === false);                            // focusout likewise
  resetShell();
});

test("AO-8 focus keys: a data-pui action, an ACTIVITY filter, a POSITIONS card's Details button, a fold's summary; nothing else", () => {
  assert.equal(PUI.aoFocusKey(el("button", { pui: "stop-bar" })), "pui:stop-bar");
  assert.equal(PUI.aoFocusKey(el("button", { puiFilter: "orders" })), "filter:orders");
  const card = el("div", { puiPos: "SNDK", positionId: "p1" }, { match: (s) => s === "[data-pui-pos]" });
  const det = el("button", {}, { cls: ["ao-pos-open"] }); card.add(det);
  assert.equal(PUI.aoFocusKey(det), "pos:p1");
  const fold = el("details", { puiClosedFold: "" }, { match: (s) => s === "details" }); const sum = el("summary"); fold.add(sum);
  assert.equal(PUI.aoFocusKey(sum), "fold:closed");
  assert.equal(PUI.aoFocusKey(el("div")), null);
  assert.equal(PUI.aoFocusKey(null), null);
});

test("AO-8 M2b wiring: the block presses, dispatches, reads and times nothing; its only calls into the shell are Escape's close-and-render pairs and Alt+N's go(); its state writes are the keyboard hold's state.pressAt only; it is mounted once from mount()", () => {
  assert.ok(M2B.length > 4000, M2B.length);
  const code = M2B.replace(/^\s*\/\/.*$/gm, "");
  for (const bad of [/\.click\b/, /\[\s*["']click["']\s*\]/, /dispatchEvent/, /requestSubmit/, /\.submit\s*\(/, /\b(onAction|clickLegacy|runAutoAction|openBarConfirm|openConfirm|openLegacy|setCollapsed)\s*\(/,
                     /\bfetch\s*\(/, /\bgetJson\s*\(/, /\/api\//, /setInterval\s*\(/, /setTimeout\s*\(/, /requestAnimationFrame/, /WebSocket|EventSource|XMLHttpRequest|sendBeacon/, /localStorage|sessionStorage/,
                     /\b(RiskControls|PaperBot|TraderView)\.(refresh|mount|switchTo|activate|dropSocket|applyProposal|enable\w*|disable\w*|stop\w*|clear\w*|pause\w*|resume\w*)\s*\(/,
                     /stopPropagation|stopImmediatePropagation|\.innerHTML|\.textContent\s*=|\.remove\(\)/,
                     /\bload(Positions|Activity|BotActivity|Decision|DecisionHistory|Unified|Registry|Frozen|Terminal|Engine|Robinhood)\s*\(/]) {
    assert.doesNotMatch(code, bad, String(bad));
  }
  assert.deepEqual(code.match(/\bstate\.\w+\s*=(?!=)/g), ["state.pressAt =", "state.pressAt ="]);   // set on a Space keydown, cleared on its release
  assert.deepEqual(code.match(/\b(go|renderStatus|renderCards|closeBarConfirm|closeConfirm)\(/g), ["closeBarConfirm(", "renderStatus(", "closeConfirm(", "renderCards(", "go("]);
  assert.equal((code.match(/addEventListener\(/g) || []).length, 4);
  assert.ok(fnOf("aoMountKeys").includes('document.addEventListener("keydown", aoOnKeyDown, true);') && fnOf("aoMountKeys").includes('document.addEventListener("focusout", aoOnKeyRelease, true);'));
  const mount = JS.slice(JS.indexOf("  function mount() {"), JS.indexOf("  if (typeof document !== \"undefined\") {"));
  assert.ok(mount.includes("    aoMount();") && mount.indexOf("aoMountKeys();") > mount.indexOf("aoMount();") && mount.indexOf("aoMountKeys();") < mount.lastIndexOf("} catch (e) { failed = e;"));
  // the focus hooks sit around the existing writes; setHtml( stays at three (risk_controls_view pin)
  assert.equal((JS.match(/\bsetHtml\(/g) || []).length, 3);
  for (const f of ["renderStatus", "renderCards", "renderPositions", "renderActivity"]) assert.ok(fnOf(f).includes("aoFocusSave(") && fnOf(f).includes("aoFocusAfter("), f);
  assert.ok(fnOf("aoSyncNav").includes("aoNavAria(aoSection);"));
});

test("AO-8 aria: the active section's button carries aria-current=\"page\", the others none; every confirmation dialog is named by its title and described by its text, with unique ids, and keeps its pinned markup", () => {
  assert.deepEqual(PUI.aoNavCurrent("positions"), [["trade", false], ["positions", true], ["activity", false], ["more", false]]);
  assert.deepEqual(PUI.aoNavCurrent("nope").filter(([, c]) => c), []);
  const ids = new Set();
  for (const [kind, id] of [["auto-on"], ["stop"], ["clear"], ["stop", "stop-bar"]]) {
    const h = PUI.confirmHtml(kind, id), key = id || kind;
    assert.ok(h.includes('role="alertdialog"') && h.includes(`data-pui-confirm="${key}"`), h);
    const lab = /aria-labelledby="([^"]+)"/.exec(h)[1], des = /aria-describedby="([^"]+)"/.exec(h)[1];
    assert.ok(h.includes(`<b id="${lab}">`) && h.includes(`<p id="${des}">`) && lab !== des, h);
    assert.ok(!ids.has(lab) && !ids.has(des)); ids.add(lab); ids.add(des);
    assert.equal((h.match(/data-pui-confirm=/g) || []).length, 1);
    assert.match(h, new RegExp(`<button type="button" class="pui-btn [a-z]+" data-pui="${key}-confirm">`));
  }
  assert.equal(PUI.confirmHtml("nope"), "");
  assert.equal(text(PUI.confirmHtml("stop", "stop-bar")).startsWith("Emergency Stop? Once saved"), true);
});

test("AO-8 POSITIONS cards open from the keyboard: one native Details button per card, named for its ticker (escaped), inside the card so its click is the card's own; the closed cards have none", () => {
  const rows = PUI.positionCards({ mode: "MONITOR_ONLY", cards: [{ key: "IN_TRADE", symbol: "SNDK", position_id: "p1", shares: 3, entry: "61.20", current: "62.10", line: "x", details: { sessions_held: 1 } },
                                                               { key: "ENTERING", symbol: `<img src=x onerror="a()">`, shares: 1, line: "y" }] },
                                 [{ position_id: "p1", symbol: "SNDK", quantity: 3, sessions_held: 1, state: "HEALTHY", invalidation_price: "59.90", last_price: "62.10" }], [], "Downside Dislocation Recovery");
  const h = PUI.positionsHtml(rows);
  assert.equal((h.match(/<button type="button" class="pui-link ao-pos-open" aria-label="Details for [^"]*">Details ▸<\/button><\/div>/g) || []).length, 2);
  assert.ok(h.includes('aria-label="Details for SNDK"') && !/<img|onerror="/.test(h), h.slice(0, 600));
  assert.ok(!PUI.closedHtml([{ symbol: "AAA", state: "CLOSED", closed_at: "2026-11-13T15:00:00Z" }], null, null).includes("ao-pos-open"));
  const listener = JS.slice(JS.indexOf('pos.addEventListener("click"'), JS.indexOf("const act = document.createElement"));
  assert.ok(listener.includes('const c = e.target.closest("[data-pui-pos]"); if (c) openPosition(c.dataset.puiPos, c.dataset.positionId || null);'));   // main's card listener, unchanged
});

test("AO-8 CSS: the focus ring on six shell hosts (outline only), reduced motion on exactly the pulse, shimmer and flash and the two transitions (never universal: the no-script notice's reveal is an animation), 44 px section buttons below 600 px, the one hidden legacy pill, and the legacy modal's clearance below the bar where it is sticky", () => {
  const m2b = CSS.slice(CSS.indexOf("/* Task AO M2b (AO-8)"), P1_END);
  assert.ok(m2b.length > 0);
  const rules = m2b.replace(/\/\*[\s\S]*?\*\//g, "");
  assert.ok(rules.includes("body.pui #pui-status :focus-visible, body.pui #pui-nav :focus-visible, body.pui #pui-cards :focus-visible, body.pui #pui-positions :focus-visible, body.pui #pui-activity :focus-visible, body.pui #pui-more :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }"));
  assert.match(rules, /@media \(prefers-reduced-motion: reduce\) \{\n  \.tv-conn\.warn \.tv-dot, \.tv-skel-bar, \.cc-flash \{ animation: none; \}\n  \.tv-price, \.bt-bar span \{ transition: none; \}\n\}/);
  assert.match(rules, /@media \(max-width: 599px\) \{\n  #pui-nav \[data-pui-nav\] \{ min-height: 44px; \}\n\}/);
  // m2bf FR-L-6 (AC-6): only the pill's ok state ("Live · …") is hidden; its error states (app.js: "Backend unreachable", "Alpaca API key not configured",
  // class "status-pill error") stay shown
  assert.ok(rules.includes("body.pui #status-pill.ok { display: none; }") && !rules.includes("body.pui #status-pill {"));
  const app = fs.readFileSync(path.join(FRONT, "app.js"), "utf8");
  assert.ok(app.includes('pill.className = "status-pill ok";') && app.includes('pill.textContent = "Backend unreachable";') && (app.match(/pill\.className = "status-pill error";/g) || []).length === 2);
  assert.equal((rules.match(/display\s*:\s*none/g) || []).length, 1);                                   // the one declared hide (D-M2b-6)
  assert.match(rules, /@media \(min-height: 481px\) \{\n  body\.pui #detail-modal \{ padding-top: var\(--ao-bar-bottom, 0px\); \}\n  body\.pui #detail-modal \.modal-content \{ max-height: min\(80vh, calc\(100vh - var\(--ao-bar-bottom, 0px\) - 24px\)\); \}\n\}/);
  // FR-7: the modal's one z-index, unconditional, 29: above page content, below the bar (30) and the toast (50); no other z-index in the block
  assert.ok(rules.includes("\nbody.pui #detail-modal { z-index: 29; }\n"));
  assert.deepEqual(rules.match(/z-index\s*:\s*-?\d+/g), ["z-index: 29"]);
  assert.ok(CSS.includes(".pui-status { position: sticky; top: 0; z-index: 30; }") && 29 < 30);
  assert.doesNotMatch(rules, /(^|\})\s*\*\s*\{|pui-boot-notice|!important|tv-safety|tv-bot|#tv-actions|visibility|opacity|pointer-events/);
  // every animation and transition in the frontend's stylesheets is one the block names
  const named = ["tv-pulse", "tv-shimmer", "cc-flash", "pui-boot-show"];
  for (const f of fs.readdirSync(FRONT).filter((n) => n.endsWith(".css"))) {
    for (const m of fs.readFileSync(path.join(FRONT, f), "utf8").matchAll(/@keyframes ([\w-]+)/g)) assert.ok(named.includes(m[1]), `${f}: ${m[1]}`);
  }
});

test("FR-7: the bar stays above the legacy detail modal (the Emergency Stop stays reachable) and the modal starts below the lowest point the bar reaches, so its close button is never under the bar; the clearance is set from each bar render on the modal element only", () => {
  const style = fs.readFileSync(path.join(FRONT, "style.css"), "utf8").replace(/\r\n/g, "\n");
  assert.ok(/\.modal \{\n  position: fixed;\n  inset: 0;[\s\S]*?align-items: center;/.test(style) && !/\.modal \{[^}]*z-index/.test(style));   // the modal: fixed, centred, no z-index
  assert.ok(/\.modal-content \{[\s\S]*?max-height: 80vh;\n  overflow-y: auto;\n  position: relative;/.test(style) && /\.modal-close \{\n  position: absolute;\n  top: 10px;/.test(style));
  assert.ok(CSS.includes(".pui-status { position: sticky; top: 0; z-index: 30; }"));                    // the bar paints above it
  const fn = fnOf("aoModalClearance");
  assert.ok(fn.includes('aoM.style.setProperty("--ao-bar-bottom", aoPx)') && fn.includes('$("detail-modal")') && fn.includes('q("header.topbar")'), fn);
  assert.ok(fnOf("renderStatus").includes("aoModalClearance(el);"));
  // the arithmetic: at 390x844 the bar (209 px) under the header (85 px) reaches 294 px; the modal's content (at most 844 - 294 - 24 px) starts below it,
  // its close button 10 px inside the content's top; at 1280x720 with a 100 px bar under a 50 px header: 150 px
  for (const [vh, head, bar] of [[844, 85, 209], [720, 50, 100]]) {
    const low = Math.min(head + bar, vh), maxH = Math.min(0.8 * vh, vh - low - 24), top = low + (vh - low - maxH) / 2;
    assert.ok(top >= low && top + 10 > low && maxH > 100, JSON.stringify({ vh, low, maxH, top }));
  }
});

// ---- Task AO M2c (AO-8b): Keyboard Shortcuts & Accessibility Help ---------------------------------------------------------------------------------------
const M2C = JS.slice(JS.indexOf("// Task AO M2c (AO-8b keyboard help)"), JS.indexOf("// Task AO M2c: end of the keyboard help"));
const M2C_CSS = CSS.slice(CSS.indexOf("/* Task AO M2c (AO-8b)"), P1_END);
// the owner's safety statement, D-M2c-9 FINAL (wording a); the one constant is aoHelpSafety()
const SAFETY_M2C = "No keyboard shortcut runs a trading or safety action. Emergency Stop, Clear, Pause, Resume, Paper Auto and the watchlist are only ever changed from this page by pressing their own buttons, and no shortcut places, changes or cancels an order. The Trading Terminal's Emergency Stop and Clear always ask for confirmation first; the Risk Controls panel under View details stops on its first press.";
// which variant (a context field or an event field set to true) each ignored code covers: the help's words and aoKeyIgnored must agree on exactly these
const COVERS = { editable: ["editable", "isComposing"], confirm: ["barConfirm", "cardConfirm"], legacy: ["legacyArmed"], modal: ["modal"], repeat: ["repeat"], mods: ["altKey", "ctrlKey", "metaKey"],
                 navmods: ["ctrlKey", "metaKey", "shiftKey"], held: ["held"], open: ["help"] };
const EVENT_FIELDS = ["isComposing", "repeat", "altKey", "ctrlKey", "metaKey", "shiftKey"];
const ev0 = (over) => Object.assign({ key: "", code: "", altKey: false, ctrlKey: false, metaKey: false, shiftKey: false, repeat: false, isComposing: false }, over);

// a fake page for the help's nodes: createElement, getElementById over the nodes made, focus recorded, parents kept for contains()
function helpDom() {
  const all = [];
  const doc = { activeElement: null };
  const node = (tag) => {
    const n = { tagName: String(tag).toUpperCase(), children: [], attrs: {}, dataset: {}, listeners: {}, hidden: false, isConnected: true, focused: 0, textContent: "", className: "", id: "", parent: null, after: null,
      setAttribute(k, v) { this.attrs[k] = String(v); }, getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; },
      appendChild(c) { c.parent = this; this.children.push(c); return c; },
      insertAdjacentElement(where, c) { this.after = [where, c]; c.parent = this.parent; return c; },
      addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); },
      contains(x) { for (let y = x; y; y = y.parent) if (y === this) return true; return false; },
      focus() { this.focused += 1; doc.activeElement = this; } };
    all.push(n);
    return n;
  };
  doc.body = node("body");
  doc.activeElement = doc.body;
  doc.createElement = node;
  doc.getElementById = (id) => all.find((n) => n.id === id && n.isConnected) || null;
  const nav = node("nav"); nav.id = "pui-nav"; nav.parent = doc.body;
  return { doc, node, nav, all };
}
function withHelp(fn) {
  const prev = globalThis.document;
  const d = helpDom();
  globalThis.document = d.doc;
  resetShell();
  PUI.aoStore().helpMounted = false;
  try { PUI.aoMountHelp(); return fn(d); } finally {
    resetShell(); PUI.aoStore().helpMounted = false;
    if (prev === undefined) delete globalThis.document; else globalThis.document = prev;
  }
}
const flat = (n) => [n.textContent, ...n.children.map(flat)].filter(Boolean).join(" ");

test("M2c AC8b.2: one key table drives aoKeyAction and the help; every key, modifier and context combination equals an independent oracle; the only results are escape (bar, card, help), nav 0-3 and help; the Trader View row is never returned (exhaustive)", () => {
  assert.deepEqual(PUI.aoKeyTable().map((r) => [r.id, r.owner]), [["escape", "shell"], ["nav", "shell"], ["help", "shell"], ["tf", "shell"], ["search", "trader_view.js"]]);   // P1: the selector's arrows (ao_chart_tf has their grid)
  const known = (x, f) => x[f] === false;
  const oracle = (e, c) => {                                                                     // written from the design, not from the code
    const x = c && typeof c === "object" ? c : {};
    const mods = e.altKey || e.ctrlKey || e.metaKey, typing = !known(x, "editable") || e.isComposing, anyConfirm = !known(x, "barConfirm") || !known(x, "cardConfirm") || !known(x, "legacyArmed");
    if (e.key === "Escape") {
      if (mods || !known(x, "held")) return null;
      return x.barConfirm === true ? { kind: "escape", which: "bar" } : x.cardConfirm === true ? { kind: "escape", which: "card" } : x.help === true ? { kind: "escape", which: "help" } : null;
    }
    const d = /^Digit([1-4])$/.exec(e.code);
    if (d && e.altKey === true) return typing || anyConfirm || e.repeat || e.ctrlKey || e.metaKey || e.shiftKey ? null : { kind: "nav", index: Number(d[1]) - 1 };
    if (e.key === "?") return typing || anyConfirm || !known(x, "modal") || e.repeat || mods || !known(x, "held") || !known(x, "help") ? null : { kind: "help" };
    return null;                                                                                 // "/" included: Trader View's own key, never AO's
  };
  const keys = ["Escape", "?", "/", "Enter", " ", "Tab", "s", "1", "2", "5", "Delete", "F2"];
  const codes = ["Escape", "Slash", "Digit1", "Digit2", "Digit4", "Digit5", "Numpad1", "KeyS", "Enter", "Space"];
  const ctxs = [{}, null];
  for (let b = 0; b < 128; b += 1) ctxs.push({ editable: !!(b & 1), barConfirm: !!(b & 2), cardConfirm: !!(b & 4), legacyArmed: !!(b & 8), held: !!(b & 16), help: !!(b & 32), modal: !!(b & 64) });
  const kinds = new Set();
  let n = 0;
  for (const key of keys) for (const code of codes) for (let m = 0; m < 64; m += 1) for (const ctx of ctxs) {
    const e = ev0({ key, code, altKey: !!(m & 1), ctrlKey: !!(m & 2), metaKey: !!(m & 4), shiftKey: !!(m & 8), repeat: !!(m & 16), isComposing: !!(m & 32) });
    const got = PUI.aoKeyAction(e, ctx), want = oracle(e, ctx);
    n += 1;
    if (JSON.stringify(got) !== JSON.stringify(want)) assert.fail(`${JSON.stringify({ key, code, m, ctx })}: ${JSON.stringify(got)} != ${JSON.stringify(want)}`);
    if (got) kinds.add(JSON.stringify(got));
  }
  assert.ok(n > 500000, String(n));
  assert.deepEqual([...kinds].sort(), ['{"kind":"escape","which":"bar"}', '{"kind":"escape","which":"card"}', '{"kind":"escape","which":"help"}', '{"kind":"help"}',
                                       '{"kind":"nav","index":0}', '{"kind":"nav","index":1}', '{"kind":"nav","index":3}'].sort());   // Digit3 is not in this grid; M2b's test covers it
  assert.equal(PUI.aoKeyAction(null), null);
  assert.equal(PUI.aoKeyIgnored("nope", ev0({}), { ...CTX }), true);                               // an unknown code: nothing
});

test("M2c AC8b.2: the help's 'ignored' words equal the behaviour, both ways: for each shell row, a listed code turns every variant it covers into nothing, and every variant no listed code covers leaves the key working", () => {
  const BASE = { escape: [ev0({ key: "Escape", code: "Escape" }), { ...CTX, help: true }], nav: [ev0({ key: "2", code: "Digit2", altKey: true }), { ...CTX }], help: [ev0({ key: "?", code: "Slash", shiftKey: true }), { ...CTX }],
                 tf: [ev0({ key: "ArrowRight", code: "ArrowRight" }), { ...CTX, selector: true }] };   // P1 (D-15)
  const variants = [...new Set(Object.values(COVERS).flat())];
  for (const row of PUI.aoKeyTable().filter((r) => r.owner === "shell")) {
    const [e, c] = BASE[row.id];
    const base = PUI.aoKeyAction(e, c);
    assert.ok(base && (row.id === "escape" ? base.kind === "escape" : base.kind === row.id), row.id);
    for (const v of variants) {
      const e2 = EVENT_FIELDS.includes(v) ? { ...e, [v]: true } : e, c2 = EVENT_FIELDS.includes(v) ? c : { ...c, [v]: true };
      const r = PUI.aoKeyAction(e2, c2);
      const blocked = row.ignored.some((code) => COVERS[code].includes(v));
      if (blocked) assert.equal(r, null, `${row.id} + ${v}: listed, so ignored`);
      else assert.ok(r && r.kind === base.kind, `${row.id} + ${v}: not listed, so it still works: ${JSON.stringify(r)}`);
    }
  }
  for (const row of PUI.aoKeyTable().filter((r) => r.owner === "shell")) for (const code of row.ignored) assert.ok(PUI.aoKeyIgnoredText(code) && COVERS[code], `${row.id}: ${code}`);   // every listed code has words and a meaning
  // the Trader View row's codes are that module's own rule (its handler is pinned byte for byte in the next test): INPUT / TEXTAREA / contenteditable, and Ctrl, Alt or Meta
  assert.deepEqual(PUI.aoKeyTable().filter((r) => r.owner !== "shell").map((r) => [r.id, r.ignored]), [["search", ["textfield", "mods"]]]);
  assert.ok(PUI.aoKeyIgnoredText("textfield") && PUI.aoKeyIgnoredText("mods"));
  assert.equal(PUI.aoKeyIgnoredText("nope"), null);
  assert.equal(PUI.aoKeyIgnoredText("toString"), null);
});

test("M2c AC8b.2: the panel's list is the table, row for row, with its exact words; the Trader View row matches trader_view.js:104-110, pinned byte for byte; no other page-wide key handler exists, and the field Enter handlers are not shortcuts (D-M2c-8, D-M2c-11)", () => {
  const model = PUI.aoHelpModel(PUI.aoKeyTable());
  assert.deepEqual(model.rows.map((r) => r.id), PUI.aoKeyTable().map((r) => r.id));
  assert.deepEqual(model.rows, [
    { id: "escape", keys: "Escape", does: "Closes the open confirmation without acting (the status bar's first, then the Risk card's); with none open, closes this help; with neither, ends the chart's Expand view (default layout only).",
      ignored: "Ignored while a mouse button or Space is held down on the status bar or a TRADE card; with Ctrl, Alt or Meta.", note: "" },
    { id: "nav", keys: "Alt+1, Alt+2, Alt+3, Alt+4", does: "Opens TRADE, POSITIONS, ACTIVITY or MORE.",
      ignored: "Ignored in a form field (any input, such as a text box or a checkbox, a dropdown or a text area) or an editable field; while a Trading Terminal confirmation is open (the status bar's or the Risk card's); while the Risk Controls panel's Clear or the Paper Bot panel's Enable is armed for its second press; when the key repeats (held down); with Ctrl, Shift or Meta.", note: "" },
    { id: "help", keys: "?", does: "Opens this keyboard help.",
      ignored: "Ignored in a form field (any input, such as a text box or a checkbox, a dropdown or a text area) or an editable field; while a Trading Terminal confirmation is open (the status bar's or the Risk card's); while the Risk Controls panel's Clear or the Paper Bot panel's Enable is armed for its second press; while the stock detail window is open; when the key repeats (held down); with Ctrl, Alt or Meta; while a mouse button or Space is held down on the status bar or a TRADE card; while this help is already open.", note: "" },
    { id: "tf", keys: "Left, Right, Up, Down, Home, End", does: "On the chart's timeframe selector: chooses the previous, next, first or last timeframe (1H, 1D, 1W, 6M, 1Y). It changes the chart only.",
      ignored: "Ignored while a Trading Terminal confirmation is open (the status bar's or the Risk card's); when the key repeats (held down); with Ctrl, Alt or Meta.", note: "" },
    { id: "search", keys: "/", does: "Trader View's own key: puts the cursor in the ticker search while TRADE shows the Trader View. It only moves focus.",
      ignored: "Ignored in a form field other than a dropdown (any input, such as a text box or a checkbox, or a text area) or an editable field; with Ctrl, Alt or Meta.", note: "It also works in a dropdown and while a confirmation is open." }]);
  // m2c1 L-4: the words match the code: aoKeyContext's editable is any INPUT, TEXTAREA, SELECT or contenteditable (type not read: a checkbox counts), and the
  // stock detail window is #detail-modal without app.js's "hidden" class (app.js:594, :596, :600 toggle that class only)
  assert.ok(fnOf("aoKeyContext").includes('editable: aoTag === "INPUT" || aoTag === "TEXTAREA" || aoTag === "SELECT" || !!(aoT && aoT.isContentEditable)') && !fnOf("aoKeyContext").includes(".type"));
  assert.ok(fnOf("aoKeyContext").includes('!aoDm.classList.contains("hidden")'));
  const app = fs.readFileSync(path.join(FRONT, "app.js"), "utf8").replace(/\r\n/g, "\n");
  assert.ok(app.includes('document.getElementById("detail-close").addEventListener("click", () => modal.classList.add("hidden"));') && app.includes('  modal.classList.remove("hidden");'));
  assert.ok(fs.readFileSync(path.join(FRONT, "index.html"), "utf8").includes('<div id="detail-modal" class="modal hidden">'));
  // the Trader View row's truth: its handler, byte for byte (st.visible: TRADE's Trader View shown; INPUT / TEXTAREA / contenteditable only, so a select
  // and an open confirmation do not stop it; Ctrl, Meta and Alt do; it only focuses the input)
  const tv = fs.readFileSync(path.join(FRONT, "trader_view.js"), "utf8").replace(/\r\n/g, "\n").split("\n").slice(103, 110).join("\n");
  assert.equal(tv, [`    document.addEventListener("keydown", (e) => {${" ".repeat(31)}// "/" focuses the ticker search while the tab is shown`,
                    '      if (!st.visible || e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey) return;',
                    "      const t = e.target;",
                    '      if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.isContentEditable)) return;',
                    "      e.preventDefault();",
                    '      $("tv-input").focus();',
                    "    });"].join("\n"));
  // every key listener in the frontend: AO's (capture, on the document), Trader View's "/", and three field-scoped Enter handlers that submit their own field
  const found = [];
  for (const f of fs.readdirSync(FRONT).filter((x) => x.endsWith(".js"))) {
    const src = fs.readFileSync(path.join(FRONT, f), "utf8").replace(/\r\n/g, "\n");
    for (const m of src.matchAll(/^.*addEventListener\("key(down|up|press)".*$/gm)) found.push(`${f}: ${m[0].trim()}`);
    assert.doesNotMatch(src, /\bonkey(down|up|press)\b|accesskey/i, f);
  }
  assert.deepEqual(found.sort(), [
    'app.js: document.getElementById("chat-input").addEventListener("keydown", (e) => {',
    'product_ui.js: document.addEventListener("keydown", aoOnKeyDown, true);',
    'product_ui.js: document.addEventListener("keyup", aoOnKeyRelease, true);',
    'strategy_fit.js: inp.addEventListener("keydown", (e) => { if (e.key === "Enter") manual(inp); });',
    'strategy_scanner.js: q("custom").addEventListener("keydown", (e) => { if (e.key === "Enter") runScan(); });',
    `trader_view.js: document.addEventListener("keydown", (e) => {${" ".repeat(31)}// "/" focuses the ticker search while the tab is shown`].sort());
  assert.ok(fs.readFileSync(path.join(FRONT, "app.js"), "utf8").replace(/\r\n/g, "\n").includes('document.getElementById("chat-input").addEventListener("keydown", (e) => {\n  if (e.key === "Enter") sendChatMessage();\n'));
});

test("M2c AC8b.3: the safety statement is one constant, word for word (D-M2c-9, the owner's final wording a), shown once in the panel; the fixed text's false wording is nowhere; the focus guidance is the plain M2b / m2bf rules", () => {
  assert.equal(PUI.aoHelpSafety(), SAFETY_M2C);
  assert.equal((JS.match(/No keyboard shortcut runs a trading or safety action\./g) || []).length, 1);   // one place
  assert.ok(!JS.includes("orders and the watchlist are only ever changed by pressing their own buttons") && !JS.includes("Emergency Stop and Clear always ask for confirmation first."));
  assert.deepEqual(PUI.aoHelpFocus(), [
    "Tab and Shift+Tab move between controls; the Trading Terminal's controls show a focus ring.",
    "Focus stays on the same control when the status bar, the TRADE cards, POSITIONS or ACTIVITY refresh, if that control is still there; a focused Confirm's focus goes to its Cancel instead.",
    "When a Trading Terminal confirmation opens (the status bar's or the Risk card's), focus goes to its Cancel button, never to Confirm.",
    "Escape closes that confirmation without acting. When focus was in the confirmation's own area (the status bar for the bar's, the TRADE cards for the Risk card's), it goes back to the button that opened the confirmation; otherwise it stays where it is. Escape does nothing while a mouse button or Space is held down on the status bar or a TRADE card.",
    "No shortcut activates a Confirm button: Escape never confirms, and focus never moves onto a Confirm by itself.",
    "On POSITIONS, each position card opens with Enter or Space on its Details button.",
    "This help closes with Escape, its Close button or the Keyboard help button. Close and the Keyboard help button return focus to where you opened it from, or to the Keyboard help button if that control is gone or cannot take focus; so does Escape while focus is in this help."]);
  // m2c1 (QA m2c LOW-2, Final Review m2c L-3): the rules these sentences state, in the code. A rebuild gives focus back only by the control's key (a gone
  // control: nothing), a Confirm's key to its Cancel; a closing confirmation's opener only when the saved focus was inside that host (#pui-status for the
  // bar, #pui-cards for the Risk card) and the rebuild dropped it; the help's Close falls back to the Keyboard help button
  const after = fnOf("aoFocusAfter");
  assert.ok(after.includes("if (!aoSaved || !aoFocusLost()) return;") && after.includes("if (/-confirm$/.test(aoKey)) { const aoC = aoEscapeTargetIn(aoDlg); if (aoC) aoC.focus({ preventScroll: true }); return; }")
            && after.includes("const aoT = aoFindKey(aoHost, aoKey);") && after.includes("if (aoT) aoT.focus({ preventScroll: true });"));
  assert.ok(fnOf("aoFocusSave").includes("return aoA && aoA !== aoHost && aoHost.contains(aoA) ? aoFocusKey(aoA) || \"inside:\" : null;"));
  assert.ok(fnOf("renderStatus").includes('aoFocusAfter("status", el, aoFocus);') && fnOf("renderCards").includes('aoFocusAfter("cards", host, aoFocus);'));
  assert.ok(JS.includes('status.id = "pui-status"') && fnOf("renderCards").includes('$("pui-cards")'));
  const close = fnOf("aoHelpClose");
  assert.ok(close.includes('const aoTo = aoOpener && aoOpener.isConnected !== false && typeof aoOpener.focus === "function" ? aoOpener : aoBtn;')
            && close.includes("if (aoBtn && aoTo !== aoBtn && document.activeElement !== aoTo) aoBtn.focus();"));
  // each sentence's fact in the code: the four rebuilds that keep focus, the hold's two hosts (main's pointerdown and the Space hold), the Details button
  assert.equal((JS.match(/\baoFocusSave\(/g) || []).length - 1, 4);
  for (const f of ["renderStatus", "renderCards", "renderPositions", "renderActivity"]) assert.ok(fnOf(f).includes("aoFocusSave("), f);
  assert.ok(JS.includes('e.target.closest("#pui-status, #pui-cards")) state.pressAt = Date.now();') && fnOf("aoOnKeyDown").includes('aoT.closest("#pui-status, #pui-cards")'));
  assert.ok(fnOf("positionsHtml").includes("ao-pos-open") || JS.includes('class="pui-link ao-pos-open"'));
  for (const s of [...PUI.aoHelpFocus(), SAFETY_M2C, ...PUI.aoKeyTable().map((r) => r.does)]) assert.doesNotMatch(s, /cancell?ed|finds nothing to close|never pressed|Enter (is )?held|holding Enter/i, s);
});

test("M2c AC8b.1: the button and the panel: one button at the end of the section bar (every section), the closed panel directly after it; a role=dialog named by its title, non-modal, built from text nodes only; both listeners are clicks on AO's own nodes", () => {
  withHelp(({ nav, doc }) => {
    assert.equal(nav.children.length, 1);
    const tool = nav.children[0], btn = tool.children[0], panel = nav.after && nav.after[1];
    assert.ok(tool.className === "ao-help-tool" && btn.tagName === "BUTTON" && btn.id === "ao-help-btn" && btn.type === "button" && btn.textContent === "Keyboard help");
    assert.deepEqual(btn.attrs, { "aria-expanded": "false", "aria-controls": "ao-help", "aria-keyshortcuts": "?" });
    assert.ok(nav.after[0] === "afterend" && panel.tagName === "SECTION" && panel.id === "ao-help" && panel.hidden === true && panel.tabIndex === -1 && panel.className === "ao-help");
    assert.deepEqual(panel.attrs, { role: "dialog", "aria-modal": "false", "aria-labelledby": "ao-help-t" });
    const title = panel.children[0], close = panel.children[1];
    assert.ok(title.tagName === "H2" && title.id === "ao-help-t" && title.textContent === "Keyboard help");
    assert.ok(close.tagName === "BUTTON" && close.type === "button" && close.id === "ao-help-close" && close.textContent === "Close" && close.attrs["aria-label"] === "Close keyboard help");
    const dts = []; const walk = (n) => { if (n.tagName === "DT") dts.push([n.dataset.aoKey, n.textContent]); n.children.forEach(walk); }; walk(panel);
    assert.deepEqual(dts, PUI.aoKeyTable().map((r) => [r.id, r.keys]));                       // the rendered list is the table
    const all = flat(panel);
    assert.equal(all.split(SAFETY_M2C).length - 1, 1);
    for (const line of PUI.aoHelpFocus()) assert.ok(all.includes(line), line);
    assert.deepEqual(Object.keys(btn.listeners), ["click"]); assert.deepEqual(Object.keys(close.listeners), ["click"]);
    assert.equal(btn.listeners.click.length + close.listeners.click.length, 2);
    PUI.aoMountHelp();                                                                           // mounted once
    assert.equal(nav.children.length, 1);
    assert.equal(doc.activeElement, doc.body);                                                  // mounting moves no focus
  });
  // the build uses text only: a hostile row is shown as text, never parsed
  const d = helpDom();
  const built = PUI.aoHelpBuild(d.doc, PUI.aoHelpModel([{ id: "x", owner: "shell", keys: "<img src=x onerror=a()>", does: "<b>x</b>", ignored: [] }]));
  assert.ok(flat(built.panel).includes("<img src=x onerror=a()>") && !d.all.some((n) => n.tagName === "IMG" || n.tagName === "B"));
});

test("M2c AC8b.1: '?' and the button open the help (focus into it, its opener remembered, never a Confirm); Escape closes it (focus back only from inside it or when lost, D-M2c-5); Close and the button always return focus; a gone opener, or one that cannot take focus (m2c1), gives the help button; '?' is ignored in fields, with any confirmation, armed legacy button, the stock detail window (m2c1), held press, repeat, modifier or the help already open", () => {
  withHelp(({ nav, node, doc }) => {
    const btn = doc.getElementById("ao-help-btn"), panel = doc.getElementById("ao-help"), close = doc.getElementById("ao-help-close");
    const key = (over, target) => { const e = Object.assign(ev0({ key: "?", code: "Slash", shiftKey: true }), { target, prevented: 0, preventDefault() { this.prevented += 1; } }, over); PUI.aoOnKeyDown(e); return e; };
    const esc = (target) => key({ key: "Escape", code: "Escape", shiftKey: false }, target);
    const trade = node("button"); trade.dataset.puiNav = "trade"; trade.parent = nav;
    // "?" from a section button: open, focus in the panel, back to the button on Escape
    doc.activeElement = trade;
    let e = key({}, trade);
    assert.ok(e.prevented === 1 && panel.hidden === false && btn.attrs["aria-expanded"] === "true" && doc.activeElement === panel && PUI.aoHelpIsOpen());
    assert.equal(PUI.aoStore().help.opener, trade);
    e = key({}, panel);                                                                        // "?" again: opens only, never toggles
    assert.ok(e.prevented === 0 && panel.hidden === false);
    e = esc(panel);
    assert.ok(e.prevented === 1 && panel.hidden === true && btn.attrs["aria-expanded"] === "false" && doc.activeElement === trade && !PUI.aoHelpIsOpen());
    // ignored: text fields, any confirmation, an armed legacy button, a held press, a repeat, a modifier, IME composition
    const input = node("input"), sel = node("select"), area = node("textarea"), editable = node("div"); editable.isContentEditable = true;
    for (const t of [input, sel, area, editable]) assert.ok(key({}, t).prevented === 0 && panel.hidden === true, t.tagName);
    for (const over of [{ repeat: true }, { ctrlKey: true }, { altKey: true }, { metaKey: true }, { isComposing: true }]) assert.ok(key(over, trade).prevented === 0 && panel.hidden === true, JSON.stringify(over));
    PUI.state.barConfirm = true; assert.ok(key({}, trade).prevented === 0 && panel.hidden === true); PUI.state.barConfirm = false;
    PUI.state.confirm = "auto-on"; assert.ok(key({}, trade).prevented === 0 && panel.hidden === true); PUI.state.confirm = null;
    PUI.state.pressAt = Date.now(); assert.ok(key({}, trade).prevented === 0 && panel.hidden === true); PUI.state.pressAt = 0;
    const prev = globalThis.RiskControls;
    try { globalThis.RiskControls = { state: { confirmClear: true } }; assert.ok(key({}, trade).prevented === 0 && panel.hidden === true); }
    finally { if (prev === undefined) delete globalThis.RiskControls; else globalThis.RiskControls = prev; }
    // the button toggles; Close and the button always return focus to the opener
    PUI.aoOnHelpClick({ currentTarget: btn });
    assert.ok(panel.hidden === false && PUI.aoStore().help.opener === btn && doc.activeElement === panel);
    const elsewhere = node("button"); doc.activeElement = elsewhere;
    PUI.aoOnHelpClick({ currentTarget: close });
    assert.ok(panel.hidden === true && doc.activeElement === btn);                               // Close: always to the opener
    doc.activeElement = trade; key({}, trade);
    doc.activeElement = elsewhere;
    PUI.aoOnHelpClick({ currentTarget: btn });                                                  // the button while open: closes, back to the opener
    assert.ok(panel.hidden === true && doc.activeElement === trade);
    // Escape with focus outside the panel: the help closes, focus stays (D-M2c-5); focus lost (the body): back to the opener
    doc.activeElement = trade; key({}, trade);
    doc.activeElement = elsewhere; const f0 = trade.focused;
    esc(elsewhere);
    assert.ok(panel.hidden === true && doc.activeElement === elsewhere && trade.focused === f0);
    doc.activeElement = trade; key({}, trade);
    doc.activeElement = doc.body;
    esc(doc.body);
    assert.equal(doc.activeElement, trade);
    // an opener no longer in the page: the help button; a Confirm is never the opener
    doc.activeElement = trade; key({}, trade);
    trade.isConnected = false;
    doc.activeElement = panel; esc(panel);
    assert.equal(doc.activeElement, btn);
    trade.isConnected = true;
    const confirm = node("button"); confirm.dataset.pui = "stop-bar-confirm";
    assert.ok(PUI.aoHelpOpen(confirm) && PUI.aoStore().help.opener === btn);
    assert.equal(PUI.aoHelpOpen(trade), false);                                                 // already open: nothing
    doc.activeElement = panel; esc(panel);
    assert.ok(doc.activeElement === btn && confirm.focused === 0);
    // m2c1 L-3: an opener still in the page that does not take focus (in a section now hidden, e.g. "?" in TRADE, then Alt+2): Close gives the help button
    const hiddenOpener = node("button"); hiddenOpener.focus = () => { hiddenOpener.focused += 1; };   // focus() does nothing, as in a hidden section
    PUI.aoHelpOpen(hiddenOpener);
    PUI.aoOnHelpClick({ currentTarget: close });
    assert.ok(panel.hidden === true && hiddenOpener.focused === 1 && doc.activeElement === btn);
    // m2c1 L-4: "?" while the stock detail window is open (#detail-modal without its "hidden" class): nothing; once it is hidden again, "?" opens the help
    const dm = node("div"); dm.id = "detail-modal"; let dmHidden = false; dm.classList = { contains: (c) => c === "hidden" && dmHidden };
    doc.activeElement = trade;
    assert.ok(key({}, trade).prevented === 0 && panel.hidden === true && PUI.aoKeyContext(trade).modal === true);
    dmHidden = true;
    assert.ok(PUI.aoKeyContext(trade).modal === false && key({}, trade).prevented === 1 && panel.hidden === false);
  });
});

test("M2c D-M2c-3/4/6: Escape closes the status bar's confirmation first, then the Risk card's, then the help (which stays open while a confirmation opens and closes); a held press blocks all three (the m2bf guard line kept as the second layer); Alt+N works with the help open and leaves it open", () => {
  withHelp(({ node, doc }) => {
    const panel = doc.getElementById("ao-help"), stop = node("button"); stop.dataset.pui = "stop-bar";
    const esc = (target) => { const e = Object.assign(ev0({ key: "Escape", code: "Escape" }), { target, prevented: 0, preventDefault() { this.prevented += 1; } }); PUI.aoOnKeyDown(e); return e; };
    PUI.aoHelpOpen(stop);
    PUI.state.barConfirm = true; PUI.state.confirm = "stop";
    PUI.state.pressAt = Date.now();
    assert.ok(esc(stop).prevented === 0 && PUI.state.barConfirm === true && PUI.state.confirm === "stop" && panel.hidden === false);   // held: nothing at all
    PUI.state.pressAt = 0;
    esc(stop); assert.ok(PUI.state.barConfirm === false && PUI.state.confirm === "stop" && panel.hidden === false);
    esc(stop); assert.ok(PUI.state.confirm === null && panel.hidden === false);
    doc.activeElement = stop;
    esc(stop); assert.ok(panel.hidden === true && doc.activeElement === stop);                   // focus on the Stop (outside): it stays
    assert.equal(esc(stop).prevented, 0);                                                        // nothing open: nothing
    // Alt+N with the help open: allowed, and the help stays
    PUI.aoHelpOpen(stop);
    assert.deepEqual(PUI.aoKeyAction(ev0({ key: "2", code: "Digit2", altKey: true }), PUI.aoKeyContext(stop)), { kind: "nav", index: 1 });
    assert.equal(panel.hidden, false);
  });
  const handler = fnOf("aoOnKeyDown");
  assert.ok(handler.includes('if (aoA.kind === "escape" && state.pressAt) return;'));            // m2bf's line, unchanged, before any close
  assert.ok(handler.indexOf('if (aoA.which === "help") { aoHelpClose("escape"); return; }') > handler.indexOf('if (aoA.kind === "escape" && state.pressAt) return;'));
  assert.ok(handler.includes('if (aoA.which === "bar") { closeBarConfirm(); renderStatus(); } else { closeConfirm(); renderCards(); }'));
});

test("M2c D-M2c-14 (m2c1, Final Review m2c L-2): once the help has closed during a held Enter (by that Enter on Close or Keyboard help, or by a mouse click mid-hold), its repeats are stopped, so the opener focus returned to (here a fake legacy one-press button) is never clicked and the help button acts once; a first keydown clears it; every repeat during which the help did not close is unchanged", () => {
  withHelp(({ node, doc }) => {
    const btn = doc.getElementById("ao-help-btn"), close = doc.getElementById("ao-help-close"), panel = doc.getElementById("ao-help");
    const legacy = node("button"); legacy.dataset.safety = "stop"; legacy.clicks = 0;               // a legacy one-press button (never really pressed: a fake)
    // the browser modelled: a keydown not prevented on a button clicks it (Enter activates on keydown, repeats included); a click on AO's buttons runs their listener
    const press = (target, repeat) => {
      const e = Object.assign(ev0({ key: "Enter", code: "Enter", repeat: !!repeat }), { target, prevented: 0, preventDefault() { this.prevented += 1; } });
      PUI.aoOnKeyDown(e);
      if (!e.prevented) { if (target === btn || target === close) PUI.aoOnHelpClick({ currentTarget: target }); else if (target.tagName === "BUTTON") target.clicks = (target.clicks || 0) + 1; }
      return e;
    };
    const hold = (first, n) => { const out = [press(first, false)]; for (let i = 0; i < n; i += 1) out.push(press(doc.activeElement, true)); return out; };
    const marks = (evs) => evs.map((e) => e.prevented);
    // (a) Close: opened by "?" from the legacy button, Enter held on Close: it closes once, every repeat is stopped, the opener is never clicked
    PUI.aoHelpOpen(legacy); doc.activeElement = close;
    assert.deepEqual(marks(hold(close, 5)), [0, 1, 1, 1, 1, 1]);
    assert.ok(panel.hidden === true && doc.activeElement === legacy && legacy.clicks === 0);
    // (b) the Keyboard help button, same opener
    PUI.aoHelpOpen(legacy); doc.activeElement = btn;
    assert.deepEqual(marks(hold(btn, 5)), [0, 1, 1, 1, 1, 1]);
    assert.ok(panel.hidden === true && doc.activeElement === legacy && legacy.clicks === 0);
    // (b2) the help opened by its own button (it is its own opener), Enter held on it: it now acts once (the m2c edge is gone): closed, focus on the button
    PUI.aoOnHelpClick({ currentTarget: btn }); doc.activeElement = btn;
    assert.deepEqual(marks(hold(btn, 3)), [0, 1, 1, 1]);
    assert.ok(panel.hidden === true && doc.activeElement === btn);
    // (m) a mouse click on Close during a held Enter that began on the panel itself (no button there): the repeats after the close are stopped, so the
    // legacy opener focus returned to is never clicked
    PUI.aoHelpOpen(legacy);                                                                     // focus in the panel
    const m0 = press(panel, false);
    PUI.aoOnHelpClick({ currentTarget: close });                                                // the mouse, mid-hold
    const mr = [1, 2, 3].map(() => press(doc.activeElement, true));
    assert.ok(m0.prevented === 0 && doc.activeElement === legacy && mr.every((e) => e.prevented === 1) && legacy.clicks === 0 && panel.hidden === true);
    // (f) the flag is cleared by the next first keydown: a new held Enter on the legacy button is its own again
    assert.equal(PUI.aoHelpHeldEnter(), true);
    assert.deepEqual(marks(hold(legacy, 2)), [0, 0, 0]);
    assert.ok(legacy.clicks === 3 && PUI.aoHelpHeldEnter() === false);
    // (u) unchanged when the help did not close during the hold: a legacy button's own, a field's, another button's, and a hold that opens the help
    legacy.clicks = 0; doc.activeElement = legacy;
    assert.deepEqual(marks(hold(legacy, 3)), [0, 0, 0, 0]);
    assert.equal(legacy.clicks, 4);                                                              // exactly as before M2c (D-M2c-12 untouched)
    const input = node("input"); doc.activeElement = input;
    assert.deepEqual(marks(hold(input, 3)), [0, 0, 0, 0]);
    const other = node("button"); other.clicks = 0; doc.activeElement = other;
    assert.deepEqual(marks(hold(other, 2)), [0, 0, 0]);
    assert.equal(other.clicks, 3);
    doc.activeElement = btn;
    assert.deepEqual(marks(hold(btn, 2)), [0, 0, 0]);                                           // opens the help; the repeats land on the panel, nothing to click
    assert.ok(panel.hidden === false && doc.activeElement === panel);
  });
  // the bar's and the Risk card's FR-L-2 guard is unchanged and comes first; the flag: cleared on a first Enter keydown, set by aoHelpClose, read by aoHelpHeldEnter
  const handler = fnOf("aoOnKeyDown");
  const fr = 'if (aoE && aoE.key === "Enter" && aoE.repeat === true && aoShellButton) { aoE.preventDefault(); return; }';
  assert.ok(handler.includes(fr) && handler.indexOf(fr) < handler.indexOf("aoHelpHeldEnter()"));
  assert.ok(handler.includes('if (aoE && aoE.key === "Enter" && aoE.repeat !== true) aoStore().helpClosedDuringKey = false;')
            && handler.includes('if (aoE && aoE.key === "Enter" && aoE.repeat === true && aoHelpHeldEnter()) { aoE.preventDefault(); return; }'));
  assert.ok(fnOf("aoHelpClose").includes("aoStore().helpClosedDuringKey = true;") && fnOf("aoHelpHeldEnter").includes("return aoStore().helpClosedDuringKey === true;"));
  assert.ok(!JS.includes("enterOrigin"));
});

test("M2c wiring: the help block presses, confirms, dispatches, reads, stores and times nothing, writes no shell state and no markup; its only shell-facing calls are AO's own; two listeners (the button's and Close's clicks); mounted once from aoMountKeys", () => {
  assert.ok(M2C.length > 4000, M2C.length);
  const code = M2C.replace(/^\s*\/\/.*$/gm, "");
  for (const bad of [/\.click\b/, /dispatchEvent/, /requestSubmit/, /\.submit\s*\(/, /\b(onAction|clickLegacy|runAutoAction|openBarConfirm|openConfirm|closeBarConfirm|closeConfirm|openLegacy|setCollapsed|go|renderStatus|renderCards)\s*\(/,
                     /\bfetch\s*\(/, /\bgetJson\s*\(/, /\/api\//, /setInterval\s*\(/, /setTimeout\s*\(/, /requestAnimationFrame/, /WebSocket|EventSource|XMLHttpRequest|sendBeacon/, /localStorage|sessionStorage|indexedDB|document\.cookie/,
                     /\b(RiskControls|PaperBot|TraderView)\b/, /stopPropagation|stopImmediatePropagation|preventDefault/, /innerHTML|outerHTML|insertAdjacentHTML|document\.write|DOMParser|createContextualFragment/,
                     /\.on[a-z]+\s*=/, /\bstate\.\w+\s*=(?!=)/, /<[a-zA-Z\/]/, /\bload(Positions|Activity|BotActivity|Decision|DecisionHistory|Unified|Registry|Frozen|Terminal|Engine|Robinhood)\s*\(/]) {
    assert.doesNotMatch(code, bad, String(bad));
  }
  assert.equal((code.match(/addEventListener\(/g) || []).length, 2);
  assert.ok(code.includes('aoBtn.addEventListener("click", aoOnHelpClick);') && code.includes('aoBuilt.close.addEventListener("click", aoOnHelpClick);'));
  assert.deepEqual(code.match(/\b(aoNav|aoTool|aoP|aoList|aoUl)\.(appendChild|insertAdjacentElement)\(/g).filter((x) => x.startsWith("aoNav")), ["aoNav.appendChild(", "aoNav.insertAdjacentElement("]);   // main's nav: one node in, one after
  assert.equal((code.match(/\.focus\(/g) || []).length, 3);                                     // into the panel, back to the opener or the help button, and the help button when the opener cannot take focus (m2c1)
  assert.equal((M2C.match(/\baoNav\b/g) || []).length, 4);                                     // m2c1 L-7: the declaration, the null check and the two insertions; nothing else touches main's nav
  assert.ok(fnOf("aoMountKeys").includes("aoMountHelp();") && (JS.match(/\baoMountHelp\(\);/g) || []).length === 1);
  assert.equal(JS.indexOf("// Task AO M2c (AO-8b keyboard help)") > JS.indexOf("// Task AO M2b: end of the keyboard and focus helpers"), true);
});

test("M2c CSS (AC8b.4): the help adds no position, z-index, animation, transition, display, visibility or opacity, so the sticky bar (z-index 30) and its Emergency Stop stay above it and reduced motion holds; the focus ring on the panel and its Close button; a 44 px help button below 600 px", () => {
  assert.ok(M2C_CSS.length > 0);
  const rules = M2C_CSS.replace(/\/\*[\s\S]*?\*\//g, "");
  assert.doesNotMatch(rules, /position\s*:|z-index|animation|transition|display\s*:|visibility|opacity|pointer-events|transform|float\s*:|!important|-\d/);
  assert.ok(rules.includes("body.pui .ao-help:focus-visible, body.pui .ao-help :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }"));
  assert.match(rules, /@media \(max-width: 599px\) \{\n  \.ao-help-tool \.ao-help-btn \{ min-height: 44px; \}\n  \.ao-help \{ margin: 8px 12px; \}\n\}/);
  assert.ok(rules.includes("overflow-wrap: anywhere;"));
  assert.ok(CSS.includes(".pui-status { position: sticky; top: 0; z-index: 30; }"));
  assert.doesNotMatch(CSS.slice(0, CSS.indexOf("/* Task AO M2c (AO-8b)")), /ao-help/);                  // appended only
});
