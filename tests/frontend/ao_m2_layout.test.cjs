// Task AO M2a, AO-1 (DESIGN_AO_TRADING_TERMINAL_UI.md): the trading terminal layout of the product shell, display only. Section history (a user's move pushes
// an entry; the first navigation, deep links, typed hashes and Back / Forward rewrite the current one), a tab switched by another module moves only what is
// shown (the hash and the title; state.section keeps its meaning, so no loader or 30 s refresh starts), the per-section title, the folds the 30 s rebuilds keep
// open, the sticky status bar and the wide-screen rules. The wiring is checked from the source: nothing added activates a control, reads a server or times a read.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const PUI = require("../../frontend/product_ui.js");

const FRONT = path.join(__dirname, "..", "..", "frontend");
const JS = fs.readFileSync(path.join(FRONT, "product_ui.js"), "utf8").replace(/\r\n/g, "\n");
const CSS = fs.readFileSync(path.join(FRONT, "product_ui.css"), "utf8").replace(/\r\n/g, "\n");
const P1_CSS = CSS.indexOf("/* Task AO P1 (Chart and Trade Layout"), P1_END = P1_CSS < 0 ? undefined : P1_CSS;   // P1's rules follow (ao_chart_tf checks them)
const BLOCK = JS.slice(JS.indexOf("// Task AO M2a (AO-1 layout"), JS.indexOf("// Task AO M2a: end of the layout and visibility helpers"));
const fnOf = (name) => { const i = JS.indexOf(`function ${name}(`); return JS.slice(i, JS.indexOf("\n  }\n", i) + 4); };

test("AO-1 history steps: a user's move between sections pushes; the first navigation, a deep link, a typed hash and Back / Forward rewrite; the same hash never adds an entry", () => {
  assert.equal(PUI.aoHashStep("positions", undefined, "trade", "#trade"), "push");               // a nav press, the focus strip, MORE, the crumb
  assert.equal(PUI.aoHashStep("positions", undefined, "trade", "#daily-brief"), "push");         // leaving a foreign hash is a move too
  assert.equal(PUI.aoHashStep("trade", undefined, null, ""), "replace");                         // the first navigation (mount)
  assert.equal(PUI.aoHashStep("activity", "replace", "positions", "#paper"), "replace");         // openRoute: #paper becomes #activity in place
  assert.equal(PUI.aoHashStep("trade", undefined, "trade", "#trade"), "replace");                // the section already shown
});

test("AO-1 cross-navigation: a tab another module switched pushes the section's hash only when the tab really switched and the address bar names something else", () => {
  assert.equal(PUI.aoCrossNavStep("trader", "trader", "trade", "#positions"), "#trade");         // the bar's Emergency Stop opening TRADE from POSITIONS
  assert.equal(PUI.aoCrossNavStep("strategy", "strategy", "more", "#trade"), "#more");           // Trader View's Research action
  assert.equal(PUI.aoCrossNavStep("trader", "trader", "trade", "#trade"), null);                 // go()'s own click: go() already set the hash
  assert.equal(PUI.aoCrossNavStep("trader", "overview", "more", "#trade"), null);                // app.js missing: the tab did not switch, nothing moved
  assert.equal(PUI.aoCrossNavStep(null, "trader", "trade", "#x"), null);
  const cross = fnOf("aoCrossNav");
  assert.ok(cross.includes("aoPushHash(aoShown, \"push\", aoShown)") && cross.includes("aoTitleSync(aoShown)") && !/state\.section/.test(cross), cross);   // decision 4: only what is shown
  const push = fnOf("aoPushHash");
  assert.ok(push.includes("aoH.pushState(null, \"\", `#${aoId}`)") && !push.includes("replaceState"), push);                  // AO adds entries only; go() keeps its own replace
});

test("AO-1 the document title names the section shown, the ticker on TRADE and the legacy workspace under MORE, then the page's own title", () => {
  assert.equal(PUI.aoTitle("trade", "NVDA", "", "Stock Agent Dashboard"), "TRADE · NVDA · Stock Agent Dashboard");
  assert.equal(PUI.aoTitle("trade", null, "", "Stock Agent Dashboard"), "TRADE · Stock Agent Dashboard");
  assert.equal(PUI.aoTitle("positions", "NVDA", "", "Stock Agent Dashboard"), "POSITIONS · Stock Agent Dashboard");     // the ticker only on TRADE
  assert.equal(PUI.aoTitle("activity", null, "Strategy Lab", null), "ACTIVITY · Stock Agent Dashboard");
  assert.equal(PUI.aoTitle("more", null, " Strategy Lab ", "Stock Agent Dashboard"), "MORE · Strategy Lab · Stock Agent Dashboard");
  assert.equal(PUI.aoTitle("nope", "X", "", "Stock Agent Dashboard"), "Stock Agent Dashboard");
});

test("AO-1 fold keys: the closed-trades fold, each position's Why still holding? (by position, else symbol) and the legacy alert lists; the TRADE folds keep their own state", () => {
  const det = (attrs, card) => ({ dataset: attrs, closest: (sel) => (sel === "[data-pui-pos]" ? card || null : null), open: false });
  assert.equal(PUI.aoFoldKey(det({ puiClosedFold: "" })), "closed");
  assert.equal(PUI.aoFoldKey(det({ puiAlertsFold: "" })), "alerts");
  assert.equal(PUI.aoFoldKey(det({ puiFold: "holding" }, { dataset: { puiPos: "SNDK", positionId: "p1" } })), "holding:p1");
  assert.equal(PUI.aoFoldKey(det({ puiFold: "holding" }, { dataset: { puiPos: "SNDK", positionId: "" } })), "holding:SNDK");
  assert.equal(PUI.aoFoldKey(det({ puiFold: "holding" })), null);
  for (const own of ["why", "risk", "pos", "tech"]) assert.equal(PUI.aoFoldKey(det({ puiFold: own })), null, own);
  assert.equal(PUI.aoFoldKey(null), null);
  // the markup the keys read: the POSITIONS cards and their fold, the closed fold, the alerts fold
  const rows = PUI.positionCards({ mode: "MONITOR_ONLY", cards: [{ key: "IN_TRADE", symbol: "SNDK", position_id: "p1", shares: 3, entry: "61.20", current: "62.10", line: "x", details: { sessions_held: 1 } }] },
                                 [{ position_id: "p1", symbol: "SNDK", quantity: 3, sessions_held: 1, state: "HEALTHY", invalidation_price: "59.90", last_price: "62.10" }], [], "Downside Dislocation Recovery");
  const ph = PUI.positionsHtml(rows);
  assert.ok(ph.includes('data-pui-pos="SNDK" data-position-id="p1"') && /data-pui-fold="holding"><summary>Why still holding\?/.test(ph), ph.slice(0, 400));
  assert.ok(JS.includes("<details class=\"pui-fold\" data-pui-closed-fold><summary>Closed paper trades (") && JS.includes("<details class=\"pui-fold\" data-pui-alerts-fold><summary>"));
  // one restore after each rebuild (renderPositions, renderActivity), right after the innerHTML write; the toggles are recorded by capture listeners
  assert.ok(/closedHtml\(positions, strategyName\(\), state\.limits\)\}<\/details>`;\n    aoRestoreFolds\(host\);/.test(JS));
  assert.ok(/if \(fold && legacy\) fold\.appendChild\(legacy\);\n    aoRestoreFolds\(host\);/.test(JS));
  assert.ok(BLOCK.includes('for (const aoId of ["pui-positions", "pui-activity"]) { const aoEl = $(aoId); if (aoEl) aoEl.addEventListener("toggle", aoOnFoldToggle, true); }'));
  assert.ok(!/localStorage|sessionStorage|indexedDB/.test(BLOCK));                                   // the fold state lives in this page only
});

test("AO-1 / AO-5 wiring: the M2a code activates no control, reads no server, starts no periodic timer and never sets state.section; go() and openRoute() carry the history mode; the pinned navigation lines stay", () => {
  assert.ok(BLOCK.length > 8000, BLOCK.length);
  const code = BLOCK.replace(/^\s*\/\/.*$/gm, "");
  for (const bad of [/\.click\b/, /\[\s*["']click["']\s*\]/, /dispatchEvent/, /requestSubmit/, /\.submit\s*\(/, /\.on[a-z]+\s*\(/, /\b(onAction|clickLegacy|runAutoAction|openBarConfirm)\s*\(/,
                     /\bfetch\s*\(/, /\bgetJson\s*\(/, /\/api\//, /setInterval\s*\(/, /WebSocket|EventSource|XMLHttpRequest|sendBeacon/, /localStorage|sessionStorage/,
                     /\b(RiskControls|PaperBot|TraderView)\.(refresh|mount|switchTo|activate|dropSocket|applyProposal|enable\w*|disable\w*|stop\w*|clear\w*|pause\w*|resume\w*)\s*\(/,
                     /state\.section\s*=(?!=)/, /\bload(Positions|Activity|BotActivity|Decision|DecisionHistory|Unified|Registry|Frozen|Terminal|Engine|Robinhood)\s*\(/]) {
    assert.doesNotMatch(code, bad, String(bad));
  }
  assert.deepEqual(code.match(/setTimeout\s*\(/g), ["setTimeout("]);                               // one 0 ms defer of the cross-navigation display update
  assert.ok(code.includes("setTimeout(() => aoCrossNav(aoTab), 0);"));
  assert.equal((JS.match(/state\.section\s*=(?!=)/g) || []).length, 2);                            // go() and mount()'s already-switched tab, as before AO
  assert.ok(JS.includes('state.fetchTimer = setInterval(() => { if (state.section === "positions" && activeLegacyTab() === "paper") loadPositions(); if (state.section === "activity" && activeLegacyTab() === "alerts") loadActivity(); }, 30000);'));
  const go = fnOf("go");
  assert.ok(go.startsWith("function go(section, aoHow) {") && go.includes("const aoPrev = state.section;") && !go.includes("pushState"), go);
  // the push comes first (before syncNav sets the title, so the title lands on the new entry), then go()'s original lines, kept byte for byte, write the
  // hash into the current entry
  assert.ok(go.includes("    state.section = nav.id;\n    aoPushHash(nav.id, aoHow, aoPrev);") && go.indexOf("aoPushHash(") < go.indexOf("syncNav();"), go);
  assert.ok(go.includes("    syncNav();\n    // the bookmarkable hash follows the section the user opens (a foreign hash such as #daily-brief is left alone at load time: mount() never calls go() for it)\n" +
                        "    try { if (G.history && G.history.replaceState) G.history.replaceState(null, \"\", `#${nav.id}`); } catch (e) { /* display only */ }\n"), go);
  assert.ok(fnOf("openRoute").includes('go(route.section, "replace");'));
  assert.ok(JS.includes('addEventListener("hashchange"') && JS.includes("replaceState") && JS.includes("routeFor(location.hash)") && JS.includes('already !== "overview"'));   // product_flow 2, test_product_flow_612 W01
  // Back / Forward: one popstate listener, mount()'s line right after the hashchange rule it mirrors, compared with the section shown (a Back after a
  // cross-navigation still routes); it is the one AO line that navigates
  const pop = '    window.addEventListener("popstate", () => { const aoR = routeFor(location.hash); if (aoR && aoR.section !== aoShownSection()) openRoute(aoR); });';
  assert.equal((JS.match(/addEventListener\("popstate"/g) || []).length, 1);
  assert.ok(JS.includes('if (r && r.section !== state.section) openRoute(r); });\n' + pop), "the popstate line follows the hashchange line");
  const mount = JS.slice(JS.indexOf("  function mount() {"), JS.indexOf("  if (typeof document !== \"undefined\") {"));
  assert.ok(mount.indexOf("aoMount();") > mount.indexOf("try {\n    const nav") && mount.indexOf("aoMount();") < mount.lastIndexOf("} catch (e) { failed = e;"), "aoMount runs inside mount()'s try");
  const tick = JS.slice(JS.indexOf("function tick()"), JS.indexOf("async function loadUnified"));
  assert.ok(tick.includes("aoTick();") && tick.indexOf("aoTick();") > tick.indexOf("try { renderStatus(); }"));
  assert.ok(fnOf("syncNav").includes("aoSyncNav(section);"));
  assert.ok(/ao: aoBarInputs\(\),\n\s+rc: rcStatus\(\), port: pagePort\(\), killShown: !!\(ev\.kill_switch && ev\.kill_switch\.active === true\) \}\);/.test(JS));   // the pinned second line unchanged
  assert.ok(/function aoBarModel\(aoBar, aoExec, aoSafety, aoSys\) \{\n    try \{/.test(JS) && /\} catch \(aoE\) \{ return aoBarNone\(\); \}/.test(JS));   // the bar's AO part never throws
  assert.equal((JS.match(/\bsetHtml\(/g) || []).length, 3);                                        // risk_controls_view M8 pin: no new setHtml
});

test("AO-1 / AO-5 reads by call graph: no M2a function reaches getJson( or fetch(; the only M2a lines naming a function that does are mount()'s popstate line and openRoute()'s edited go() call", () => {
  // the module's top-level statements (2-space indent) with comments removed; a statement reaches a read when it calls getJson( or fetch( or names a
  // statement that does (a call or a bare reference), transitively. The export object is not a statement of its own
  const strip = (s) => s.replace(/(^|[^:"'`\\])\/\/.*$/, "$1");
  const rx = (n) => new RegExp(`(^|[^\\w$."'\`])${n.replace(/\$/g, "\\$")}(?![\\w$"'\`])`);   // a quoted name ("go", a CSS class) is text, not a reference
  const chunks = new Map();
  let cur = null;
  for (const line of JS.split("\n")) {
    const m = /^  (?:async function|function|const|let) ([A-Za-z_$][\w$]*)/.exec(line);
    if (m) cur = m[1];
    else if (/^  return \{/.test(line)) cur = "(exports)";
    if (cur) chunks.set(cur, (chunks.get(cur) || "") + strip(line) + "\n");
  }
  const named = (code, set) => [...set].filter((n) => rx(n).test(code));
  const reach = new Set([...chunks].filter(([n, code]) => n !== "(exports)" && /(^|[^\w$.])(getJson|fetch)\s*\(/.test(code)).map(([n]) => n));
  for (let grew = true; grew;) {
    grew = false;
    for (const [n, code] of chunks) {
      if (reach.has(n) || n === "(exports)") continue;
      if (named(code.replace(new RegExp(`function ${n.replace(/\$/g, "\\$")}\\(`), "("), reach).length) { reach.add(n); grew = true; }
    }
  }
  for (const n of ["getJson", "loadPositions", "loadActivity", "renderCards", "go", "openRoute", "tick", "refreshSoon", "mount"]) assert.ok(reach.has(n), n);   // the Coordinator's examples
  const m2a = [...BLOCK.matchAll(/^  function (ao\w+)\(/gm)].map((x) => x[1]);
  assert.ok(m2a.length >= 25 && m2a.includes("aoTick") && m2a.includes("aoRestoreFolds") && m2a.includes("aoBarModel"), m2a.join(","));
  // the fold restore, the feed / engine / stop models, the bar: no read. P1: aoTick reaches exactly one, through its one added line, aoChartTick() (the chart's
  // history read, GET /api/terminal/candles, once per symbol switch; declared); without that line it reaches none
  assert.deepEqual(m2a.filter((n) => reach.has(n)), ["aoTick"]);
  assert.ok(/aoChartTick\(\);/.test(chunks.get("aoTick")) && !named(chunks.get("aoTick").replace(/function aoTick\(/, "(").replace(/aoChartTick\(\);/, ""), reach).length, chunks.get("aoTick"));
  // the M2a lines outside the block: those naming an M2a helper or one of its locals, or carrying the M2a marker
  const own = [...m2a, "aoHow", "aoPrev", "aoBar", "aoWhy", "aoPbLine", "aoRisk", "aoR"];
  const lines = JS.split("\n").filter((l) => !BLOCK.includes(l) && (l.includes("Task AO M2a") || own.some((n) => rx(n).test(strip(l)))));
  assert.ok(lines.length >= 15, lines.length);
  const hits = lines.map((l) => [l.trim().split("   //")[0].trim(), named(strip(l).replace(/function [\w$]+\(/g, "("), reach)]).filter(([, r]) => r.length);
  assert.deepEqual(hits, [['go(route.section, "replace");', ["go"]],                                                         // the edited original line: one go call, as before
                          ['aoTick();', ["aoTick"]],                                                                          // P1: main's tick line, unchanged; aoTick reaches through aoChartTick
                          ['window.addEventListener("popstate", () => { const aoR = routeFor(location.hash); if (aoR && aoR.section !== aoShownSection()) openRoute(aoR); });', ["openRoute"]]]);
});

test("AO-1 CSS: the sticky status bar (F07A's positive control) and the wide-screen rules for the ACTIVITY panel and POSITIONS cards only, appended after M1's rules; nothing hides, no universal selector, no !important", () => {
  const i = CSS.indexOf("/* Task AO M2a (AO-1, AO-5)"), j = CSS.indexOf("/* Task AO M2b (AO-8)");
  assert.ok(i > CSS.indexOf("#tv-proposal .ao-prop-link") && i > 0 && j > i);
  const ao = CSS.slice(i, j), rules = ao.replace(/\/\*[\s\S]*?\*\//g, "");                           // M2a's rules (M2b's follow, ao_m2_keys)
  assert.ok(rules.includes(".pui-status { position: sticky; top: 0; z-index: 30; }"));
  const wide = rules.slice(rules.indexOf("@media (min-width: 1920px)"));
  const sels = [...wide.matchAll(/([^{}]+)\{[^{}]*\}/g)].map((m) => m[1].trim()).filter((s) => !s.startsWith("@media"));
  assert.deepEqual(sels, ["#pui-activity > .pui-timeline", "#pui-activity > .pui-validation", "#pui-positions .pui-grid"]);
  assert.doesNotMatch(rules, /!important|(^|\})\s*\*\s*\{|display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0|pointer-events\s*:\s*none|overflow\s*:\s*hidden|@import|url\(/);
  assert.doesNotMatch(CSS, /tv-safety|tv-bot|#tv-actions/);                                          // test_product_ui_611 W03: the detail panels keep their own look
  assert.doesNotMatch(rules, /pui-boot-notice/);                                                     // the no-script notice keeps its reveal
});

test("AO-1 the status bar keeps its layout while it reads and across sections: every item before the Emergency Stop has one reserved width for all its states (the four segments, FEED, ENGINE), so a read landing or a section switch moves neither the Stop nor the section buttons (AO-L15 measures it)", () => {
  const appended = CSS.slice(CSS.indexOf("/* Task AO M2a (AO-1, AO-5)"), P1_END).replace(/\/\*[\s\S]*?\*\//g, "");   // up to P1's rules (ao_chart_tf)
  // a reserved width in em, written "min-width: 16em" or, where it could exceed a 320 px screen, "min-width: min(26em, 100%)" (never wider than the bar)
  const width = (sel) => { const m = appended.match(new RegExp(`(^|\\n)${sel.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")} \\{[^}]*min-width: (min\\()?([0-9.]+)em(, 100%\\))?;`)); return m && !m[2] === !m[4] ? Number(m[3]) : null; };
  for (const sel of ['.pui-status [data-pui-seg="paper"]', '.pui-status [data-pui-seg="market"]', '.pui-status [data-pui-seg="system"]', '.pui-status [data-pui-seg="auto"]', ".ao-feed", ".ao-engine"]) {
    assert.ok(width(sel) > 0, sel);
  }
  // each reserved width holds the longest text of its item at the widths AO-L15's run measured at 12 px (upper-case bold 7.6 px a character, the mixed-case
  // ENGINE cue 6.0 px), with a margin: 0.66 em and 0.53 em a character, 3 em of pill (dot, gap, padding, border), 1.1 em more for the SYSTEM caret
  const fits = (sel, texts, perChar, extra = 0) => texts.every((t) => t.length * perChar + 3 + extra <= width(sel));
  assert.ok(fits(".ao-feed", ["FEED STARTING", "FEED NOT SUBSCRIBED", "FEED DISCONNECTED", "FEED RECONNECTING", "FEED UNAVAILABLE", "FEED NOT STARTED", "FEED CONNECTING", "FEED CONNECTED", "FEED NO DATA", "FEED IDLE", "FEED —"], 0.66));
  assert.ok(fits('.pui-status [data-pui-seg="system"]', ["NEW AUTOMATIC ENTRIES STOPPED", "RISK STATUS NOT LOADED YET", "RISK STATUS UNCERTAIN", "RISK STATUS UNKNOWN", "NEW ENTRIES STOPPED", "SYSTEM DEGRADED", "SYSTEM HEALTHY", "SYSTEM —"], 0.66, 1.1));
  assert.ok(fits('.pui-status [data-pui-seg="paper"]', ["SIMULATED PAPER", "PAPER"], 0.66) && fits('.pui-status [data-pui-seg="market"]', ["MARKET CLOSED", "MARKET OPEN", "MARKET —"], 0.66));
  assert.ok(fits('.pui-status [data-pui-seg="auto"]', ["AUTO OFF", "AUTO ON", "AUTO —", "AUTO …"], 0.66));
  // the longest ENGINE texts (ao_m2_safety: every text <= 44 characters, a fixed set of words)
  // an old read says "last known" in its text (FR-2): the longest texts are 53 characters (ao_m2_safety checks every combination, QA m2a2 LOW-1)
  assert.ok(fits(".ao-engine", ["ENGINE · last known preflight degraded +1 · 14:59 UTC", "ENGINE · last known start-up Monitor only · 14:59 UTC", "ENGINE · last known supervisor error +2 · 14:59 UTC",
                                "ENGINE · preflight degraded +1 · 14:59 UTC", "ENGINE · not running +3 · 14:59 UTC"], 0.53));
  assert.ok(width(".ao-engine") >= 31.5, width(".ao-engine"));
  // FR-5: on a short viewport the bar is not sticky (a bar taller than the screen would keep the Stop or its confirmation out of reach)
  assert.match(appended, /\n@media \(max-height: 480px\) \{\n  \.pui-status \{ position: static; \}\n\}/);
  // Final Review m2a2 L-3: a bar taller than the viewport scrolls inside itself (never overflow hidden), so the Stop's confirmation can be brought into view
  // m2a3 L-6: only where the bar is sticky (above 480 px of height), with a stable scrollbar gutter
  assert.match(appended, /\n@media \(min-height: 481px\) \{\n  \.pui-status \{ max-height: 100vh; max-height: 100dvh; overflow-y: auto; scrollbar-gutter: stable; \}\n\}/);   // m2a4 L-5: the dynamic viewport where supported
  assert.doesNotMatch(appended.replace(/@media \(min-height: 481px\) \{\n[^}]*\}\n\}/, ""), /max-height: 100vh/);   // the cap nowhere else
  assert.doesNotMatch(appended, /overflow(-[xy])?\s*:\s*(hidden|clip)/);
  assert.doesNotMatch(appended, /\.ao-engine \{[^}]*white-space: normal/);                         // one line: the segment never grows a second line
});

test("AO CSS guard (QA-M01-02): every rule AO appends (M1, M2a and M2b) has an ao- class or a data-ao-* attribute as its subject, or is one of the declared exceptions (M2a: the sticky bar, its short-viewport undo and its scroll-inside cap, the four segment widths, the three wide-screen rules; M2b: the focus ring on six shell hosts, the reduced-motion selectors, the phone section buttons, the hidden legacy pill, the modal's clearance; M2c: the keyboard help panel's focus ring); none uses a hiding, disabling or repositioning property, except the one declared display: none on the legacy #status-pill (D-M2b-6)", () => {
  const appended = CSS.slice(CSS.indexOf("/* Task AO M1 (AO-3)"), P1_END).replace(/\/\*[\s\S]*?\*\//g, "");   // P1's rules have their own guard (ao_chart_tf)
  const DECLARED = [".pui-status", ".pui-status", ".pui-status", '.pui-status [data-pui-seg="paper"]', '.pui-status [data-pui-seg="market"]', '.pui-status [data-pui-seg="system"]', '.pui-status [data-pui-seg="auto"]',
                    "#pui-activity > .pui-timeline", "#pui-activity > .pui-validation", "#pui-positions .pui-grid",
                    // M2b (AO-8)
                    "body.pui #pui-status :focus-visible", "body.pui #pui-nav :focus-visible", "body.pui #pui-cards :focus-visible", "body.pui #pui-positions :focus-visible",
                    "body.pui #pui-activity :focus-visible", "body.pui #pui-more :focus-visible", ".tv-conn.warn .tv-dot", ".tv-skel-bar", ".cc-flash", ".tv-price", ".bt-bar span",
                    "#pui-nav [data-pui-nav]", "body.pui #status-pill.ok","body.pui #detail-modal", "body.pui #detail-modal .modal-content", "body.pui #detail-modal",   // the second: z-index 29 (FR-7)
                    // M2c (AO-8b): the keyboard help panel's focus ring (the panel itself, focused when it opens, and its Close button)
                    "body.pui .ao-help:focus-visible", "body.pui .ao-help :focus-visible"];
  const rules = [...appended.matchAll(/([^{}@]+)\{([^{}]*)\}/g)].map((m) => [m[1].trim(), m[2].trim()]);
  assert.ok(rules.length >= 12, rules.length);
  const declared = [];
  for (const [sel, body] of rules) {
    for (const s of sel.split(",").map((x) => x.trim())) {
      const subject = s.split(/\s*[\s>+~]\s*/).pop();
      const own = /^\.ao-[a-z0-9-]+$/.test(subject) || /^\[data-ao-[a-z0-9-]+(=[^\]]*)?\]$/.test(subject);
      assert.ok(own || DECLARED.includes(s), s);
      if (!own) declared.push(s);
      assert.doesNotMatch(s, /::?(before|after)\b|^\*|\s\*/, s);
    }
    if (sel.trim() === "body.pui #status-pill.ok") { assert.equal(body, "display: none;"); continue; }   // D-M2b-6, m2bf FR-L-6: the one declared hide, the legacy pill's ok state only
    assert.doesNotMatch(body, /display\s*:\s*none|visibility\s*:\s*(hidden|collapse)|opacity\s*:\s*0?\.[0-2]|pointer-events\s*:\s*none|:\s*-\d|translate|clip|(^|;\s*)(width|height)\s*:\s*(0|1px)\b|overflow\s*:\s*hidden|z-index\s*:\s*-|font-size\s*:\s*0|text-indent\s*:\s*-|color\s*:\s*transparent/, body);
  }
  assert.deepEqual(declared.sort(), [...DECLARED].sort());                                        // each declared exception is used once, nothing else
});
