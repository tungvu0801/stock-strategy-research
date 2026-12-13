"""
Task AO, the trading terminal UI upgrade (DESIGN_AO_TRADING_TERMINAL_UI.md, AGENT_WORKFLOW.md): the freeze pins, as every stage since 6.8.
  F01A  the change set since BASE_AO (main after the bot-position recovery merged, PR #62) is exactly NEW_AO + EDITED_AO; nothing is deleted; every
        edited production file is declared in SEMANTIC_AO and is one of the frontend files the design allows (AO code lives in product_ui.js and
        product_ui.css: index.html is byte-pinned by EX-06's X17 and stays untouched); new production files are AO harness flows only; no backend,
        API, database, safety, execution, strategy, watchlist or harness-core file changes; the security, stop, gate, local-gate and legacy dashboard
        scripts and CI's workflow are byte-identical; no test data file is edited; the CI manifest gains exactly the AO test files in core
  F02A  display only, on every line AO adds: no POST, socket, beacon, storage, new window, src/href assignment, HTML injection sink, eval, absolute
        URL, broker or model host, submit/cancel call, recovery command or banned advice wording; no delegated write (no .click(), dispatchEvent,
        clickLegacy, runAutoAction, onAction, safety or bot control selector, Emergency Stop / Pause / Paper Auto confirm selector, refresh / mount /
        state-changing call on the risk, bot or alert modules, Trader View subscription trigger) unless the exact line is declared in
        ALLOWED_LINES_AO with its reason; every /api route an AO line names is a literal side-effect-free read (design section 3), built without
        concatenation and with no path after a template; the product shell keeps its single fetch site, its POSTs, runAutoAction calls, clicks,
        onAction, clickLegacy and LEGACY map; the Trader View keeps its single socket send; AO's CSS is appended to product_ui.css and never hides,
        disables or shrinks the Emergency Stop, the status bar, the boot notice or the safety and bot panels. After QA m2a and Final Review m2a: no
        new reference to a function that reaches a read (call graph, member and bracket forms included) and no new timer unless declared; main's
        timer, interval, throttle and loader-call lines stay byte for byte unless REPLACED_LINES_AO declares the replacement; no write into another
        module's state, alias of a module or borrowed click; an appended CSS rule is declared with its @media condition and adds no overlay or layer
        above the bar. After QA m2a2 and Final Review m2a2: main's kept lines count only as live code; a module is only tested for or its state or
        status() read; no navigation that fires popstate or hashchange; nothing hidden, disabled or removed from script; the Stop buttons' templates
        and confirmHtml are main's byte for byte; the HTML sink counts equal main's; each declared line occurs exactly once; no offset, negative
        margin, transform or outsized box in appended CSS; in the harness flows every press other than a section button or a fold summary, every CDP
        input event, beacon or POST and every delegated selector is a declared FLOW_LINES_AO line, and flows.py differs from main by exactly the AO
        import and the FLOWS entry. Known limit (QA m2a2 LOW-8, INFO-5): the field-write check reads one line at a time (a write split across lines,
        a keyed write or Object.assign of a display field is not seen); esc() in the templates and XSS-01's N15/N16 walk are the controls there.
        After QA m2a3 and Final Review m2a3: every function in an edited frontend file keeps main's raw text (strings and comments included) unless
        EDITED_FUNCTIONS_AO declares it with what changed; on AO's added lines no write to the shell's own state, no DOM write, class change or node
        move on an element that is not AO's own, no listener or propagation stop, no alias of a module or of the shell's exports, no other
        scheduler and no reload, each unless the exact line is declared; in the flows every press is a section button or a fold summary with one
        literal selector, and no Stop or confirmation selector, fetch or getJson appears in a flow line unless declared. After QA m2a4 and Final
        Review m2a4: the pinned function spans start at the keyword (parameters and defaults included); every top-level const / let statement is
        main's byte for byte unless EDITED_CONSTS_AO declares it; no main function name is rebound; a module is not passed as an argument or a value;
        an ao variable holding an element AO does not own is declared; no on* handler property, no location assignment; the bar Stop's template,
        confirmHtml and the Risk card's control button line (RISK_BUTTON_LINE_AO, AO's exact text) are pinned; the flows also get the reader rule.
        Known limit (QA m2a2 INFO-5): obfuscation (string building, Reflect, eval-free indirection) is outside a static guard; review, the CSP and the
        harness are the controls there. M2b (AO-8) adds:
        - calls to main's state-changing helpers (closeBarConfirm, go ...) must be declared;
        - property writes into main's top-level tables are banned;
        - the shell's state through its export, and a module passed as a call argument, are banned;
        - rebinding by var or destructuring is banned;
        - an ao variable holding an element AO does not own (the whole selector, closest, parentElement, target) must be declared;
        - confirmHtml is pinned to main except AO's accessible names (confirm_html_main).
        Every rule reports all its hits at once. AO's mirror of risk_controls.js STALE_MS (aoRiskFullFresh) needs no extra pin (Final Review m2a5 L-6):
        risk_controls.js is in UNTOUCHED_AO, byte-identical to main, so neither its stale() nor its failed-read branch can change
  F03A  XSS-01's raw-interpolation list is unchanged (AO escapes every interpolation)
  F04A  every changed older test definition is declared and every bookkeeping edit is undone exactly; pre_ao gives main's text for SEMANTIC_AO files
  F05A  the ledger changes only its docstring sentence and paragraph, its declarations, its two helpers, the re-hashed entries of the registered files
        AO edits and the registrations NEW_LEDGER_AO declares (each unchanged from BASE_68 to BASE_AO)
  F06A  design 7a: the recovery's, the gate's, J-04's and the panel's freeze tests equal their BASE_AO text plus exactly the AO re-anchor edits (they
        read the AO stage's files at BASE_AO, AO_MOVED computed from EDITED_AO); BASE_AO is an ancestor of HEAD with the recovery's reviewed tree;
        XSS-01's, J-04's, the gate's and EX-06's live security pins are not edited
"""
import ast
import difflib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

import freeze_ledger as FL
from test_panel_freeze import SCRIPT_BAN_PANEL

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ("scratchpad/", "runtime/", "data/market_intel", "logs/", "browser_tests/artifacts/")
REVIEWED_BASE_TREE = "22b31a37b969decdbcf6cc333b319007b25a105c"                           # AO r2: LF1 r2 READY b6917dea, the AO r2 base with its reviewed tree
PROD_ALLOWED_AO = {"frontend/product_ui.js", "frontend/product_ui.css", "frontend/trader_view.js", "frontend/trader_render.js", "browser_tests/flows.py"}
NEW_PROD_PATTERN = re.compile(r"^browser_tests/ao_[a-z0-9_]+\.py$")
DOCS_AO = {"AGENT_WORKFLOW.md", "CONTRIBUTING.md", "DESIGN_AO_TRADING_TERMINAL_UI.md", "FEATURE_MAP.md", "VERIFICATION_LEDGER.md"}
NEW_TEST_PATTERN = re.compile(r"^(tests/test_ao_[a-z0-9_]+\.py|tests/frontend/ao_[a-z0-9_]+\.test\.cjs)$")
FORBIDDEN_PREFIX_AO = ("api/", "database/", "safety/", "paper/", "execution/", "account_refresh/", "cash_flow/", "autorun/", "setups/", "proposals/",
                       "trader_view/", "scanner/", "dynamic_universe/", "decision_flow/", "forward_validation/", "forward_capture/", "evidence/",
                       "evidence_refresh/", "insights/", "market_intel/", "market_scan/", "agents/", "unified_portfolio/", "strategy/", "strategy_registry/",
                       "strategy_validation/", "rotation", "backtest/", "fit/", "ppe/", "demand/", "notifications/", "services/", "research_data/",
                       "research_flow/", "swing_eval/", "swing_pullback/", "data/", "scripts/", "tools/", "robinhood_sync.py", "main.py", "config.py",
                       "watchlist.txt", "requirements")
UNTOUCHED_AO = ("frontend/app.js", "frontend/market.js", "frontend/command_center.js", "frontend/evidence_research.js", "frontend/backtest_lab.js",
                "frontend/strategy_fit.css", "frontend/stock_result.js", "frontend/style.css", "frontend/alpaca_orders.js", "frontend/alpaca_paper.js",
                "frontend/paper_portfolio.js", "frontend/strategy_fit.js", "frontend/risk_controls.js", "frontend/stop_priority.js", "frontend/paper_bot.js",
                "frontend/forward_validation.js", "frontend/forward_validation.html", "frontend/trader_core.js", "frontend/trader_view.css",
                "frontend/setup_alerts.js", "frontend/trade_review.js", "frontend/index.html", "browser_tests/cdp.py", "browser_tests/run.py",
                "browser_tests/app_server.py", "browser_tests/checks.py", "browser_tests/world.py", "browser_tests/risk_controls_panel_flows.py",
                ".github/workflows/tests.yml", "tests/conftest.py", "tests/test_xss01_freeze.py", "tests/test_xss01_csp.py",
                "tests/frontend/xss01_app_js.test.cjs", "tests/frontend/xss01_raw_interpolations.json", "tests/test_stop_latch_read.py",
                "tests/frontend/stop_priority.test.cjs", "tests/test_stop_order_gate.py", "tests/frontend/stop_gate_copy.test.cjs",
                "tests/test_ex06_local_gate.py", "tests/frontend/ex06_local_intent.test.cjs", "watchlist.txt", "config.py", "api/server.py", "api/local_gate.py")
ALLOWED_READS_AO = ("/api/setups", "/api/setups/events", "/api/setups/evaluations", "/api/proposals/history", "/api/execution/history",
                    "/api/execution/intents", "/api/execution/positions", "/api/execution-safety/events", "/api/account-refresh",
                    "/api/account-refresh/positions", "/api/decision-flow", "/api/decision-flow/history", "/api/decision-flow/cycle",
                    "/api/decision-flow/explain", "/api/decision-flow/universe", "/api/evidence-refresh", "/api/terminal/symbols")
TEMPLATE_READS_AO = ("/api/terminal/candles/",)                                            # the one read whose path ends in a templated symbol
ALLOWED_LINES_AO = {                                                                       # an exact added line that needs a delegated action or a read path -> why it is safe
    'go(route.section, "replace");                                                // Task AO M2a (AO-1): deep links, typed hashes and Back / Forward rewrite the entry':
        "openRoute's own go() call from main with a history mode added: it runs exactly the loads of that section's nav button (the same reads), and "
        "rewrites the history entry instead of pushing one",
    'window.addEventListener("popstate", () => { const aoR = routeFor(location.hash); if (aoR && aoR.section !== aoShownSection()) openRoute(aoR); });   // Task AO M2a (AO-1): Back / Forward':
        "Back and Forward are the user's own navigation: the hash's section opens through openRoute exactly as main's hashchange line does, so it reads "
        "only what that section's nav button reads",
    'const aoLegacy = aoSec === "more" && aoTab && !HOST_OF[aoTab] ? ((legacyTab(aoTab) || {}).textContent || "") : "";':
        "legacyTab() only looks the tab button up (a querySelector); this line reads its label for the page title and never clicks, focuses or changes it",
    'const aoBox = q("#tv-proposal");':
        "M1's Trade Review linkage line (QA m2a4 LOW-3: an ao variable holding a non-AO element is declared): Trader View's proposal box, only read and used "
        "as the parent of AO's own [data-pui-prop-link] line; AO writes nothing on it",
    'const aoActions = aoBox.querySelector(".tv-prop-actions"), aoStatus = aoBox.querySelector(".tv-prop-status"), aoE = exec();':
        "M1: reads the proposal's actions element (its dataset.proposalId) and status line; AO's own line is inserted after the status line "
        "(insertAdjacentElement on aoStatus with AO's element); nothing of either element is changed",
    "if (!aoLink) { if (aoEl) aoEl.remove(); return; }":
        "M1's Trade Review linkage line: removes only AO's own [data-pui-prop-link] element (created on the next line by this function) when no entry "
        "intent links the proposal any more; it never touches a control, the review buttons or the status line",
    'document.querySelectorAll(".tab-btn").forEach((aoB) => aoB.addEventListener("click", aoOnTabClick));':
        "listens for another module's tab switch (Final Review G-3: every listener declared): aoOnTabClick only defers aoCrossNav, which pushes the hash "
        "and sets the title and nav item; it never stops propagation or prevents the default, so app.js and syncNav run as on main",
    'for (const aoId of ["pui-positions", "pui-activity"]) { const aoEl = $(aoId); if (aoEl) aoEl.addEventListener("toggle", aoOnFoldToggle, true); }':
        "listens for fold toggles in POSITIONS and ACTIVITY: aoOnFoldToggle records only whether the fold is open in AO's own store (aoStore().folds); it "
        "never stops propagation and reads nothing",
    'if (!state.aoPropObserver && typeof MutationObserver === "function") {':
        "M1's Trade Review linkage line, created once: the next line's observer keeps AO's own line in place when Trader View re-renders #tv-proposal",
    "state.aoPropObserver = new MutationObserver(() => aoRenderProposalLink());":
        "M1: observes only the direct children of #tv-proposal (childList, no subtree) and re-places AO's own [data-pui-prop-link] line, idempotently "
        "(it is re-inserted only when it is not already after the status line); not a timer, it reads nothing and presses nothing",
    "const aoRc = G.RiskControls;":
        "aoRiskNotLoaded's alias of the Risk Controls module: the next line only reads aoRc.state, aoRc.state.el and typeof aoRc.status (whether the "
        "panel ever mounted, so no risk read ran); nothing is called through it",
    "setTimeout(() => aoCrossNav(aoTab), 0);                                    // after app.js switched the tab and syncNav ran (registered first)":
        "a one-shot deferral after the user's own tab click (QA-m2a-07): aoCrossNav only pushes the hash and sets the title and active nav item; it reads "
        "nothing, sets no state.section and repeats nothing",
    'return { pending: (aoRc && aoRc.pending) || {}, pbBusy: !!(aoPb && aoPb.busy), riskPanel: !!(G.RiskControls && G.RiskControls.state && G.RiskControls.state.el), botPanel: !!$("tv-bot") };':
        "reads whether the Paper Bot panel element exists ($ is getElementById) and the Risk Controls panel's pending and mounted flags, for the shell's "
        "own disabled-control reasons; it locates no control inside the panels, and clicks, focuses or changes nothing",
}
ALLOWED_LINES_AO.update({                                                                  # M2b (AO-8): each line was traced; decisions D-M2b-1 to D-M2b-11 (design item 28)
    "state.pressAt = aoAt; aoS.keyHold = true; aoS.keyHoldAt = aoAt;           // m2bf FR-L-3(c): the hold's own timestamp, so its release clears only this hold":
        "D-M2b-1: a Space keydown on a bar or Risk card button holds re-renders exactly as main's pointerdown listener does (state.pressAt), so a rebuild "
        "cannot lose the key press on the Stop or its Confirm; m2bf FR-L-3(c): AO's store records the hold's own timestamp",
    "if (state.pressAt === aoS.keyHoldAt) state.pressAt = 0;":
        "D-M2b-1 and m2bf FR-L-3(c) / QA m2b LOW-3: the keyboard hold's release on keyup or focusout clears state.pressAt only while it still holds the "
        "keyboard's own timestamp, so it never ends a mouse press's hold; holding() ages out after 1 s anyway, so the bar can never freeze",
    'const aoShellButton = !!(aoT && String(aoT.tagName).toUpperCase() === "BUTTON" && typeof aoT.closest === "function" && aoT.closest("#pui-status, #pui-cards"));':
        "m2bf FR-L-2: reads whether the key event's target is a button in the bar or the Risk card (a boolean), so a repeated Enter there is ignored; a read",
    'document.addEventListener("keydown", aoOnKeyDown, true);':
        "AO-8 S4/S6: Escape (closes the shell's confirmation, never confirms; does nothing while a press is held, m2bf FR-L-1), Alt+1..4 (the "
        "sections), the Space hold and, in M2c, '?' (opens the keyboard help only); aoKeyAction returns only nav, escape (bar, card, help or, in P1, "
        "expand: ends Expand, in the default layout only), help, tf (P1: the Arrow keys on AO's own timeframe selector) or null (the exhaustive Node "
        "key test against an independent oracle); it calls preventDefault only on an Escape it handled, on Alt+1..4, on a "
        "handled '?', on a repeated Enter on a bar or card button (m2bf FR-L-2) and on a repeated Enter that began on the help's own Close or Keyboard "
        "help button (D-M2c-14), and never stops propagation",
    'document.addEventListener("keyup", aoOnKeyRelease, true);':
        "D-M2b-1: releases the keyboard press hold set on keydown; it reads the event's key only and never stops propagation",
    'document.addEventListener("focusout", aoOnKeyRelease, true);':
        "D-M2b-1: a lost keyup can never keep the bar held: losing focus releases the keyboard hold; it reads nothing else",
    'document.addEventListener("click", aoOnPress, true);':
        "AO-8 S4: records which shell button opened a confirmation (its data-pui key, never a Confirm or Cancel key) so Escape returns focus to it; it "
        "presses, prevents and stops nothing",
    'if (aoA.which === "bar") { closeBarConfirm(); renderStatus(); } else { closeConfirm(); renderCards(); }   // the Cancel paths\' own calls (onAction): only ever closes':
        "AO-8 S4 (FR m2a5 L-5 declared call): Escape runs exactly the Cancel paths' own close-and-render pair from onAction; it closes the bar or card "
        "confirmation and never confirms, clicks or opens anything",
    "go(aoNav.id);                                                                // a user's move, exactly as its nav button: that section's loads, a history entry":
        "AO-8 S6 (D-M2b-7): Alt+1..4 runs go() exactly as that section's nav button does (its loads, a history entry); ignored in text fields, on a repeat "
        "and while any shell or legacy confirmation is open",
    'if (aoCur.get(aoB.dataset.puiNav) === true) aoB.setAttribute("aria-current", "page"); else aoB.removeAttribute("aria-current");':
        "AO-8 S3a (AC8.3): aria-current on the active section's nav button only; an ARIA attribute, it hides, disables or moves nothing",
    'if (!aoM || !aoM.style || typeof aoM.style.setProperty !== "function") return;':
        "FR-7: a guard before setting the legacy modal's CSS variable; it reads only",
    'if (aoM.style.getPropertyValue("--ao-bar-bottom") !== aoPx) aoM.style.setProperty("--ao-bar-bottom", aoPx);':
        "FR-7 (D-M2b-2): sets only AO's own CSS custom property on the legacy detail modal (the bar's lowest point), which the declared M2b CSS turns "
        "into the modal's top padding; it changes no other style, hides nothing and is not on any of the bar's buttons",
    'const aoM = $("detail-modal"), aoHead = q("header.topbar");':
        "FR-7: reads the legacy modal (to set AO's own CSS variable, the declared line above) and the page header's box (its bottom only); neither is a control",
    'const aoTab = aoE && aoE.currentTarget && aoE.currentTarget.dataset ? aoE.currentTarget.dataset.tab : null;':
        "M2a aoOnTabClick: reads which legacy tab button the user clicked (its data-tab); it changes nothing on it",
    'const aoCard = typeof aoD.closest === "function" ? aoD.closest("[data-pui-pos]") : null;':
        "M2a fold keys: finds the POSITIONS card a fold belongs to, to key AO's own fold store; a read",
    "try { const aoK = aoFoldKey(aoE && aoE.target); if (aoK) aoStore().folds[aoK] = !!aoE.target.open; } catch (aoErr) { /* display only */ }":
        "M2a aoOnFoldToggle: reads the toggled fold's open state into AO's own store; it changes nothing on the fold",
    'const aoQ = typeof document === "undefined" ? null : $("tv-qstate");':
        "M2a aoQuoteLabel: reads the text Trader View's quote state element already shows (FEED NO DATA / UNAVAILABLE); a read",
    "const aoT = aoE && aoE.target;":
        "AO-8 aoOnKeyDown: the key event's target, read to ignore keys in form fields and editable elements, to tell a bar or card button (the Space "
        "hold, FR-L-2) and, in M2c, handed to aoHelpOpen as the help's opener (focused again only when the help closes; never a Confirm)",
    'const aoB = aoE && aoE.target && typeof aoE.target.closest === "function" ? aoE.target.closest("[data-pui]") : null;':
        "AO-8 aoOnPress: the shell button a click landed on, read for its data-pui key only (to return focus after Escape)",
    'const aoHost = aoB.closest("#pui-status") ? "status" : aoB.closest("#pui-cards") ? "cards" : null;':
        "AO-8 aoOnPress: which host (bar or Risk card) the pressed button is in; a read",
    'const aoCard = aoEl.closest("[data-pui-pos]");':
        "AO-8 aoFocusKey: the POSITIONS card the focused element is in, read for its key so focus can be restored after a rebuild",
    'if (String(aoEl.tagName).toUpperCase() === "SUMMARY" && typeof aoEl.closest === "function") { const aoK = aoFoldKey(aoEl.closest("details")); return aoK ? `fold:${aoK}` : null; }':
        "AO-8 aoFocusKey: a focused fold summary's key, read so focus can be restored after a rebuild; it changes nothing",
    "const aoDlg = aoOpen ? aoHost.querySelector(\"[data-pui-confirm]\") : null;":
        "AO-8 aoFocusAfter: the open confirmation dialog, read to find its Cancel (aoEscapeTargetIn, never its Confirm) for focus",
})
ALLOWED_LINES_AO.update({
    "aoMountKeys();                                                               // Task AO M2b (AO-8): Escape, Alt+1..4, the keyboard press hold, the opener; listeners, then M2c's help button and closed panel":
        "mount's one added M2b line: it adds the four declared listeners and, through M2c's aoMountHelp, the help button, the closed help panel and their "
        "two declared click listeners; it reaches a read only through Alt+N's declared go(), exactly as a nav button press, so no read path or cadence changes",
    "aoNavCurrent, aoKeyAction, aoKeyContext, aoOnKeyDown, aoOnKeyRelease, aoOnPress, aoFocusKey, aoFindKey, aoEscapeTargetIn, aoFocusSave, aoFocusAfter,":
        "the export list (const api = { ... }) names AO's M2b functions for the Node tests; a list of names, nothing is called here",
    "function aoOnKeyDown(aoE) {":
        "the keydown handler's own declaration line; it reaches a read through Alt+N's declared go() line (D-M2b-7), the same reads a nav button makes, "
        "and, in P1, through aoTfKey's timeframe choice, which can reach the chart's one guarded history read when that symbol has no cached history",
    "function aoMountKeys() {":
        "the declaration line of the function that adds the four declared listeners and calls aoMountHelp (M2c: the help button and panel, two click "
        "listeners on AO's own nodes); it reaches a read only through the keydown handler's go()",
    "ENGINE_KEYS, ENGINE_NOT_LOADED, engineClock, engineAge, engineModel, engineHtml, renderEngine, loadEngine, loadRobinhood,":
        "the export list's existing line (REPLACED_LINES_AO), listed again because the M2b names added below it reach a read; a list of names, nothing "
        "is called",
})
ALLOWED_LINES_AO.update({                                                                  # M2c (AO-8b keyboard help), decisions D-M2c-1 to D-M2c-14 (design item 29)
    'aoP.id = "ao-help"; aoP.hidden = true; aoP.tabIndex = -1;':
        "M2c aoHelpBuild: AO's own new help panel (a section element AO creates) starts closed with the hidden attribute; it hides nothing of main's and "
        "is never on the bar, its Stop or any control",
    "aoP.hidden = false;":
        "M2c aoHelpOpen: shows AO's own help panel (the element aoHelpBuild created, located by its #ao-help id); display only",
    "if (aoP) aoP.hidden = true;":
        "M2c aoHelpClose: hides AO's own help panel again (only #ao-help, the element AO created); nothing of main's is hidden or disabled",
    'const aoP = $("ao-help"), aoBtn = $("ao-help-btn");':
        "M2c aoHelpOpen and aoHelpClose: locate AO's own help panel and Keyboard help button by their AO ids ($ is getElementById), to toggle the "
        "panel's hidden attribute and the button's aria-expanded and to move focus; neither is a main control",
    "const aoT = aoE && aoE.currentTarget;":
        "M2c aoOnHelpClick: the element the click listener is on, always AO's own Keyboard help button or the panel's Close (the only two nodes it is "
        "added to); read for its id, and the Keyboard help button is handed to aoHelpOpen as the opener when it opens the help",
    'const aoNav = $("pui-nav");':
        "M2c aoMountHelp: main's section bar, located once to add AO's help button at its end (aoNav.appendChild of AO's own span) and AO's closed panel "
        "directly after it (insertAdjacentElement 'afterend'); those two insertions are the only change to main's DOM: no main node is edited, moved, "
        "hidden or removed, and the section buttons and their listeners are untouched (AO-K00b and AO-L15 hold)",
    'aoBtn.addEventListener("click", aoOnHelpClick);':
        "M2c: the Keyboard help button's own click listener on AO's own button; it toggles the help panel (hidden, aria-expanded, focus) and presses, "
        "prevents, stops or sends nothing",
    'const aoDm = typeof document !== "undefined" && typeof document.getElementById === "function" ? $("detail-modal") : null;':
        "m2c1 (Final Review m2c L-4): aoKeyContext reads whether the legacy stock detail window is open (app.js toggles only its hidden class), so "
        "'?' does not open the help underneath it; a classList read, it changes nothing on the modal",
    'aoBuilt.close.addEventListener("click", aoOnHelpClick);':
        "M2c: the help panel's Close button listener, on AO's own button; it closes the panel and returns focus to its opener (a Confirm is never an "
        "opener); it presses, prevents, stops or sends nothing",
})
REPEATED_ALLOWED_AO = {"const aoA = document.activeElement;": 3,                                 # read in aoFocusSave, aoFocusLost and aoHelpClose
                       'const aoP = $("ao-help"), aoBtn = $("ao-help-btn");': 2}                # aoHelpOpen and aoHelpClose
ALLOWED_LINES_AO["const aoA = document.activeElement;"] = ("AO-8 S5: reads which element has focus (in aoFocusSave and aoFocusLost, QA m2b LOW-2) to "
                                                          "save and restore focus across rebuilds, and in M2c aoHelpClose (D-M2c-5: whether focus is "
                                                          "inside the help or lost); focus() never activates anything")
REPLACED_LINES_AO = {                                                                      # main's poller, throttle or loader line -> (AO's exact replacement, why it is safe)
    "ENGINE_KEYS, ENGINE_NOT_LOADED, engineClock, engineAge, engineModel, engineHtml, renderEngine, loadEngine, loadRobinhood };":
        ("ENGINE_KEYS, ENGINE_NOT_LOADED, engineClock, engineAge, engineModel, engineHtml, renderEngine, loadEngine, loadRobinhood,",
         "the export list (`const api = { ... }`) continues with AO's own pure model functions; the names it exported are unchanged and nothing is called here"),
    "function go(section) {":
        ("function go(section, aoHow) {",
         "go() gains the history mode (push on the user's own move, replace from openRoute); its loads are main's lines, unchanged, so a section reads "
         "exactly what its nav button read on main"),
    "go(route.section);":
        ('go(route.section, "replace");                                                // Task AO M2a (AO-1): deep links, typed hashes and Back / Forward rewrite the entry',
         "openRoute's own go() call with the history mode added (declared in ALLOWED_LINES_AO too): the same section, the same loads, the history entry "
         "rewritten instead of pushed"),
}
FLOW_LINES_AO = {                                                                          # an exact added harness-flow line that acts on the page or names a write verb -> why it is safe
    'back_posts = _net(s, f0, "POST")':
        "filters the side page's recorded CDP network log for POST requests (_net reads s.b.events only) to assert that Back / Forward sent none; it sends nothing",
    'back_where, cross_posts = s.js("__aoWhere()"), _net(s, f2, "POST")':
        "reads the page's section, hash and title (__aoWhere reads only) and filters the recorded network log for POSTs to assert the cross-navigation sent none",
    'posts = _net(s, mark, "POST")':
        "filters the side page's recorded CDP network log for POST requests after the settle mark (AO-L08 asserts there are none); it sends nothing",
    's.js("document.querySelector(\'.tab-btn[data-tab=\\"alerts\\"]\').click(); true")  # a navigation tab (the ACTIVITY section\'s host), not a control':
        "AO-L16 (Final Review FR-11): clicks the hidden legacy ACTIVITY navigation tab in the side page, as another module switches a tab; a navigation "
        "tab, not a safety, Paper Auto, order, watchlist or review control, and it opens a section whose reads the page already makes",
    r'''card_stop = [s.js("__aoInView('#pui-cards [data-pui=\"stop\"], #pui-cards [data-pui=\"clear\"]')"), s.js("(RiskControls.state.data || {}).state || null")]''':
        "AO-L05: locates the Risk card's Stop or Clear only to read whether it is in view (__aoInView reads a bounding box) and reads the Risk Controls "
        "state; it presses, focuses or changes nothing",
    's.js("TraderView.dropSocket(); true")':
        "AO-L07: closes the side page's market data socket (main's own flows.py socket-drop check calls the same function); Trader View's own reconnect "
        "follows, nothing is written",
    'f"TraderView.applyProposal({json.dumps(proposal)}); return true; }})()")':
        "AO-L09: hands a fixture proposal to Trader View's render (trader_view.js applyProposal renders it only when its symbol is the active one) in "
        "the side page; it renders and binds, no request is sent",
    's.js("history.back()")':
        "AO-L02 and AO-L16: the user's own Back in the side page; the popstate line reopens the previous section through openRoute, so it reads only what "
        "that section's nav button reads (each check asserts no POST)",
    "opened = s.press('#pui-status [data-pui=\"stop-bar\"]')                          # one real pointer press: it opens the confirmation only":
        "AO-L17 (Final Review m2a2 L-3): one real pointer press on the bar's Emergency Stop in the side page. The shell's stop-bar action only opens its "
        "confirmation (openBarConfirm: the TRADE tab already shown, a re-render, two re-render timers); the check asserts no request, no socket "
        "message and no Stop outcome, never presses Confirm, and the page is closed right after",
    "s.wait(\"!!document.querySelector('#pui-status [data-pui=\\\"stop-bar-confirm\\\"]')\", 10, \"the bar's confirmation\")":
        "AO-L17: waits until the confirmation button exists, by reading the DOM only; it presses nothing",
    "CONFIRM = '#pui-status [data-pui=\"stop-bar-confirm\"]'":
        "AO-L17: the selector used only to read the confirmation button's box and text and to scroll it into view; it is never pressed",
    'STOP = "#pui-status .pui-bar-stop"                    # the status bar\'s Emergency Stop: located to read its box and state, never pressed':
        "the bar Stop's selector, used only to read its box, hit test, enabled state and place (AO-L01, L05, L13, L15); every press in the flows is checked "
        "by PY_PRESS, and only AO-L17's declared line presses the Stop",
    '''"Math.round(b.width), Math.round(b.height)]; }; const o = { stop: r(document.querySelector('#pui-status .pui-bar-stop')), "''':
        "BOXES_JS (AO-L15): reads the bar Stop's bounding box with getBoundingClientRect after scrolling to the top; it reads the box only and presses, "
        "focuses or changes nothing",
    "reopened = s.press('#pui-status [data-pui=\"stop-bar\"]')                        # opens the confirmation only, as in AO-L17":
        "AO-L17b (QA m2a4 LOW-10): one real pointer press on the bar's Emergency Stop in the side page, which only opens its confirmation (openBarConfirm); "
        "the check asserts no POST, no latch read, no subscribe or unsubscribe frame and no Stop outcome, never presses Confirm, and the page closes after",
    "s.wait(\"!!document.querySelector('#pui-status [data-pui=\\\"stop-bar-confirm\\\"]') && !!document.querySelector('#pui-status [data-ao-bar=\\\"paper-bot\\\"]')\", 10,":
        "AO-L17b: waits until the confirmation button and the failed-read note exist, by reading the DOM only; it presses nothing",
    's.rules[:] = [lambda method, url, stage, p: "fail" if stage == "request" and method == "POST" else None]':
        "AO-K10 (m2bf Step 0), a backstop: every POST is failed at the network in the side page for the whole probe, so nothing could reach the server "
        "even by mistake; AO-K10e asserts from the CDP log that no POST was even attempted",
    '{"pills": ok_pill, "health": stubbed, "load_posts": _net(s, m, "POST")})':
        "AO-K08c: records the page load's own POSTs from the network log (_net reads s.b.events only) beside the pill; it sends nothing",
    's.b.send("Input.dispatchKeyEvent", p)':
        "AO-K10 / AO-K11 and M2c AO-K12b / AO-K12h (_key_down): one real CDP keydown with no keyup yet (Space on Confirm, Escape, Enter repeats, a "
        "repeated '?', Enter held on the help's Close and on the TRADE section button); no key is bound to a trading or safety action, and the probe "
        "never lets a Space keyup land on Confirm (focus is moved first)",
    's.b.send("Input.dispatchKeyEvent", {"type": "keyUp", "key": key, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk, "modifiers": 0})':
        "_key_up: the matching CDP keyup; in AO-K10 it is sent only after focus left Confirm (AO-K10d asserts the order: focusout before the Space keyup)",
    "probe_open = s.press('#pui-status [data-pui=\"stop-bar\"]')                    # one real first press: it opens the confirmation only (AO-L17)":
        "AO-K10 mouse case: one real first press on the bar's Emergency Stop, which only opens its confirmation (openBarConfirm, the AO-L17 precedent)",
    "probe_open2 = s.press('#pui-status [data-pui=\"stop-bar\"]')":
        "AO-K10 keyboard case: the same single first press, which only opens the confirmation; nothing is sent (AO-K10e)",
    's.b.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": xy[0], "y": xy[1]})':
        "AO-K10 mouse case: moves the pointer onto Confirm's centre; a move dispatches nothing",
    's.b.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": xy[0], "y": xy[1], "button": "left", "buttons": 1, "clickCount": 1})   # pressed on Confirm, never released there':
        "AO-K10 mouse case (the owner's event-ordering requirement): a real mouse PRESS on 'Confirm Emergency Stop', never released there. Main's one "
        "pointerdown listener (product_ui.js mount) only sets state.pressAt, the chart library's mousedown listeners are display only (Final Review "
        "m2bf L-3 corrected this reason), a press alone dispatches no click, every POST is failed at the network, and AO-K10b/e assert that no click "
        "reached a Confirm and that no POST was attempted",
    's.b.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 4, "y": xy[2] - 4, "buttons": 1})':
        "AO-K10 mouse case: moves the held pointer off the bar (bottom-left of the viewport) before the release, so the click can never land on Confirm",
    's.b.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": 4, "y": xy[2] - 4, "button": "left", "buttons": 0, "clickCount": 1})   # released off the bar':
        "AO-K10 mouse case: the release off the bar; its click goes to a common ancestor with no data-pui (AO-K10b recorded c:BODY), never a Confirm",
    "CONF = '#pui-status [data-pui=\"stop-bar-confirm\"]'":
        "AO-K10: the selector used only to read Confirm's box and to focus it for the Space case; Confirm is never clicked or released on",
    "s.js(\"document.querySelector('#pui-status [data-pui=\\\"stop-bar\\\"]').focus(); true\")":
        "AO-K11: focuses the bar's Emergency Stop by script before one Enter and its repeats; focus activates nothing, and the check asserts the "
        "confirmation stays open with focus on Cancel and nothing sent",
    'alt_posts = _net(s, f0, "POST")':
        "AO-K02: filters the side page's recorded network log for POSTs after Alt+1..4 (_net reads s.b.events only); it sends nothing",
    'kept_closed, sys_posts = s.js(ACTIVE_KEY), _net(s, m, "POST")':
        "AO-K07: reads the focused element's key and filters the recorded network log for POSTs; it sends nothing",
    'final_posts = _net(s, mark, "POST")':
        "ao_terminal_keyboard's last check: filters the recorded network log for POSTs over the whole flow (asserted none); it sends nothing",
    "# Task AO M2b (AO-8): keyboard and accessibility, in its own side page. Keys are real CDP key events (Input.dispatchKeyEvent); the only presses are the bar's":
        "the flow's own comment naming the key mechanism (CDP key events); a comment, it runs nothing",
    's.b.send("Input.dispatchKeyEvent", down)':
        "AO-K01 to AO-K09 and M2c AO-K12 to AO-K12i (_key): one real CDP keydown (Tab, Alt+1..4, Escape, Enter, Space, '?' or Backspace) in the side "
        "page; no key is bound to a trading or safety action (the exhaustive Node key test), and every check asserts no POST",
    's.b.send("Input.dispatchKeyEvent", {"type": "keyUp", "key": key, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk, "modifiers": m})':
        "_key: the matching CDP keyup for the keydown above; it ends the key press and does nothing else",
    "opened = s.press('#pui-status [data-pui=\"stop-bar\"]')                          # one real pointer press: it opens the confirmation only (AO-L17)":
        "AO-K03: one real pointer press on the bar's Emergency Stop in the side page, which only opens its confirmation (openBarConfirm, as AO-L17); "
        "Escape then closes it; the check asserts no POST, no latch read, no socket frame and a null outcome; Confirm is never pressed",
    "card_open = s.press('#pui-cards [data-pui=\"stop\"]')                            # one real pointer press: openConfirm(\"stop\") only (onAction), nothing sent":
        "AO-K03b: one real pointer press on the Risk card's Emergency Stop, which only runs openConfirm('stop') in onAction (the shell's confirmation); "
        "Escape closes it; the check asserts no POST and a null outcome; Confirm is never pressed",
    "reopened = s.press('#pui-status [data-pui=\"stop-bar\"]')                        # opens the confirmation only, as in AO-K03":
        "AO-K05: re-opens the bar's confirmation only, to read the dialog's accessible name (alertdialog 'Emergency Stop?'); nothing is sent and Confirm "
        "is never pressed",
    'polled = s.js("PaperBot.state.timer != null")':
        "AO-L06: reads whether Paper Bot's poll timer exists in the side page (a property read); it calls, sets or presses nothing",
    's.js("window.scrollTo(0, 0); true")                                            # the page at its top: the bar below the page header, not yet stuck':
        "AO-L17: scrolls the side page to its top so the confirmation's place before a user scroll is measured (the positive control); a scroll, not a press",
}
FLOW_LINES_AO.update({                                                                     # M2c (AO-8b): the keyboard help checks AO-K12 to AO-K12h
    'i_posts = _net(s, im, "POST")':
        "AO-K12i (m2c1): filters the side page's recorded CDP network log for POSTs over the hidden-section opener check; it sends nothing",
    'i_close = s.press("#ao-help-close")':
        "AO-K12i (m2c1, Final Review m2c L-3): one real pointer press on the help panel's own Close after Alt+2 hid the opener's section; it only "
        "closes the panel, and focus falls back to the Keyboard help button",
    'h_posts = _net(s, hm, "POST")':
        "AO-K12h: filters the side page's recorded CDP network log for POSTs over the held-Enter check (_net reads s.b.events only); it sends nothing",
    'k_open = s.press("#ao-help-btn")':
        "AO-K12: one real pointer press on AO's own Keyboard help button, which only opens the help panel (hidden, aria-expanded, focus); display only",
    'c_hb = s.press("#ao-help-btn")':
        "AO-K12c: opens the help panel with AO's own Keyboard help button before the bar's confirmation is opened over it; display only",
    'd_hb = s.press("#ao-help-btn")':
        "AO-K12d: opens the help panel with AO's own Keyboard help button before the mouse hold on SYSTEM; display only",
    'e_hb = s.press("#ao-help-btn")':
        "AO-K12e: opens the help panel with AO's own Keyboard help button before the Stop is measured at four widths; display only",
    'e_close = s.press("#ao-help-close")':
        "AO-K12e: one real pointer press on the help panel's own Close button, which only closes the panel and returns focus to its opener",
    "q_press = s.press('#pui-status [data-pui=\"stop-bar\"]')                          # AO-K12b: one real first press; it opens the confirmation only (AO-L17)":
        "AO-K12b: one real first press on the bar's Emergency Stop, which only opens its confirmation (openBarConfirm, the AO-L17 precedent), so '?' "
        "can be checked to open nothing while it is open; Escape closes it; Confirm is never clicked or released on, every POST is failed at the "
        "network and AO-K12g asserts none was attempted",
    "c_press = s.press('#pui-status [data-pui=\"stop-bar\"]')                          # AO-K12c: one real first press; it opens the confirmation only (AO-L17)":
        "AO-K12c: one real first press on the bar's Emergency Stop with the help open, which only opens its confirmation (openBarConfirm); two "
        "Escapes close the confirmation and then the help; Confirm is never clicked or released on, and AO-K12g asserts no POST was attempted",
    's.b.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": sxy[0], "y": sxy[1]})   # AO-K12d: onto SYSTEM':
        "AO-K12d: moves the pointer onto the bar's SYSTEM button (a display toggle, not a trading or safety control); a move dispatches nothing",
    's.b.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": sxy[0], "y": sxy[1], "button": "left", "buttons": 1, "clickCount": 1})   # AO-K12d: held on SYSTEM':
        "AO-K12d: a real mouse press held on SYSTEM, so main's pointerdown listener sets state.pressAt (the held press Escape must ignore); a press "
        "alone dispatches no click, and the check asserts SYSTEM was never toggled",
    's.b.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 4, "y": sxy[2] - 4, "buttons": 1})   # AO-K12d: off the bar, still held':
        "AO-K12d: moves the held pointer off the bar (bottom-left of the viewport) before the release, so the click can never land on SYSTEM",
    's.b.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": 4, "y": sxy[2] - 4, "button": "left", "buttons": 0, "clickCount": 1})   # AO-K12d: released off the bar':
        "AO-K12d: the release off the bar; main's pointerup listener clears state.pressAt, and the click goes to a common ancestor, never a bar control",
})
FLOW_REPEATS_AO = {'s.js("TraderView.dropSocket(); true")': 2, 's.js("history.back()")': 2,   # declared flow lines used more than once
                   's.rules[:] = [lambda method, url, stage, p: "fail" if stage == "request" and method == "POST" else None]': 2}   # AO-K10 and AO-K12 (M2c)
EDITED_FUNCTIONS_AO = {                                                                    # Final Review m2a3 G-8: "file::function" AO edits -> what changed and why it is safe
    # M1 (AO-3, AO-6): execution-state wording and counts; every change is text or a count, through esc()
    "frontend/product_ui.js::agentModel": "M1: the ENTERING / EXITING words come from the intent's own send stage (aoEnteringKey, aoExitModel); the "
                                          "stop and attention precedence lines are main's",
    "frontend/product_ui.js::setupLines": "M1: the EXITING line comes from the exit intent (aoExitLines); one comment reworded; no other case changes",
    "frontend/product_ui.js::timeline": "M1: an intent's submitted_at line says 'submitted' only once the broker answered (aoSendStage), else 'send attempt "
                                        "recorded'; NOT_SENT attempts get no submitted line",
    "frontend/product_ui.js::whyModel": "M1: the ENTERING question and decision text follow the send stage, and the Execution line is labelled this page's pre-check",
    "frontend/product_ui.js::dailyReview": "M1 fix QA-M01-06: Entries and Exits count fills only, dated by the fill",
    "frontend/product_ui.js::cardsHtml": "M1 and M2a: the Position card's ENTERING sub-line by send stage, the executor's own latest result above the "
                                         "labelled pre-check (aoExecutorResult, memory only), and the Risk card's daily-loss / stop / pause lines (aoRiskMeta)",
    "frontend/product_ui.js::positionsHtml": "M1: an unsent ENTERING row reads the shell's agent words with its share count, not 'Order submitted'; M2b S8: "
                                             "one native Details button per card (its click bubbles to main's card listener; no new call site)",
    "frontend/product_ui.js::positionDetailsHtml": "M1: each intent row adds its send note (aoSendNote), escaped",
    "frontend/product_ui.js::accountPositionsHtml": "M1 (AO-6): the account summary names bot entries in progress (the backend's bot_entry count)",
    "frontend/product_ui.js::botActivityModel": "M1: each order gets its send stage (aoBotOrder), so an unsent attempt never reads 'Sent to the broker'",
    "frontend/product_ui.js::botActivityHtml": "M1: the Orders fold title names intents without a broker answer (aoOrdersTitle) and the forward-session "
                                               "count is labelled Order intents",
    "frontend/product_ui.js::fold": "the local fold() helpers: botActivityHtml's one uses aoOrdersTitle for the Orders fold title; every other fold() is main's",
    "frontend/product_ui.js::cycleModel": "M1: the cycle's Orders item names order intents and recorded send attempts (FIELD_WRITES_AO)",
    "frontend/product_ui.js::decisionHistoryModel": "M1: the day strip's orders count is labelled Send attempts (a literal)",
    "frontend/product_ui.js::renderCards": "M1 (D3): calls aoRenderProposalLink (the Trade Review card's entry-intent line; memory and DOM only, no read); "
                                           "M2b: focus saved and restored around the existing setHtml",
    # M2a (AO-1, AO-5): the status bar, history and folds
    "frontend/product_ui.js::systemModel": "M2a: an uncertain gate whose Risk Controls panel never mounted reads RISK STATUS NOT LOADED YET; levels and "
                                           "precedence are main's",
    "frontend/product_ui.js::uncText": "M2a: a never-read gate says it is read when TRADE opens, instead of could not confirm",
    "frontend/product_ui.js::barModel": "M2a: carries AO's in-memory bar inputs (o.ao) to statusHtml; the banner, outcome, fallback and confirm rules are main's",
    "frontend/product_ui.js::statusHtml": "M2a: the FEED and ENGINE cues before AUTO, a line break before messages, and AO's stop-active and Paper Bot "
                                          "lines after the open confirmation; 'auto + stop +' and the Stop template are pinned (aoBarModel never throws)",
    "frontend/product_ui.js::controlsHtml": "M2a: a disabled control's reason (aria-describedby and a visible line) and the Paper Bot last-known note on "
                                            "the Paper Auto row; the enabled rule and the buttons are main's",
    "frontend/product_ui.js::renderStatus": "M2a: passes aoBarInputs() (memory reads only) into barModel; M2b: aoFocusSave before and aoFocusAfter / "
                                            "aoModalClearance after the existing setHtml (focus and AO's own CSS variable only); the holding() guard and the confirm check are main's",
    "frontend/product_ui.js::renderPositions": "M2a: re-opens folds the user had open after the 30 s rebuild (aoRestoreFolds); M2b: focus saved and restored "
                                               "around the existing write; no read",
    "frontend/product_ui.js::renderActivity": "M2a: re-opens folds the user had open after the 30 s rebuild (aoRestoreFolds); M2b: focus saved and restored "
                                              "around the existing write; no read",
    "frontend/product_ui.js::go": "M2a: a history mode (aoPushHash pushes on a user's move, replace from openRoute); the section's loads are main's lines",
    "frontend/product_ui.js::openRoute": "M2a: calls go(route.section, 'replace'), the declared line; the same section and loads",
    "frontend/product_ui.js::syncNav": "M2a: calls aoSyncNav (the document title follows the section); no read",
    "frontend/product_ui.js::tick": "M2a: one added aoTick() call (memory reads: Paper Bot read times, the title's ticker; in P1 also the chart step, which can "
                                    "reach the chart's one guarded history read); every loader call and condition is main's",
    "frontend/product_ui.js::mount": "M2a: two added lines, the declared popstate listener and aoMount() (listeners only); M2b: one declared aoMountKeys() "
                                     "line (listeners, and in M2c the help button and closed panel through aoMountHelp); both timers and every read are main's",
    "frontend/product_ui.js::confirmHtml": "M2b S3b (AC8.3): the dialog is named by its title and described by its text (aria-labelledby / aria-describedby and "
                                           "two ids from the key); confirm_html_main pins everything else (role, data-pui keys, buttons, texts) to main byte for byte",
    # Train 1 (AUTH COORD_745, T1-C7 escape fix): MORE reaches the new scanner tab; the MORE constant itself is unchanged
    "frontend/product_ui.js::moreTabs": "Train 1: the MORE tab list also returns the scanner tab (.concat([\"scanner\"])), a fixed literal; no read, write, "
                                        "listener or action",
    "frontend/product_ui.js::moreHtml": "Train 1: the Research group gets one static Market Scanner button (data-pui-more=\"tab:scanner\", fixed text, "
                                        "no value interpolated); the other groups, items and the settings note are main's",
    "frontend/trader_render.js::proposalHtml": "M1 (D3): the Trade Review explanation says reviewing submits nothing while Paper Auto may record an entry "
                                               "intent from the proposal, plus one static note under Dismiss; the buttons, status line and pinned texts are main's",
    # P1 (chart timeframes): the two draw paths and the footnote of trader_view.js; no socket, request, subscription or control change
    "frontend/trader_view.js::setCandles": "P1: draws aoViewOf(list) (main's 1-minute list unchanged while no view is attached; a failing view draws "
                                           "nothing), fits the content under a view, then aoPainted; st.haveHistory, the labels and the note are main's",
    "frontend/trader_view.js::updateCandle": "P1: with a view attached a live candle goes through aoLive (1H/1D as is, 1W into its bucket, 6M/1Y "
                                             "nothing); without one, main's own update line runs unchanged",
    "frontend/trader_view.js::setupChart": "P1: the footnote text only, 'Candles are built from 1-minute bars; volume below.', true at every "
                                           "timeframe and when product_ui.js fails to load; the chart, series and options are main's",
}
EDITED_CONSTS_AO = {                                                                       # Final Review m2a4 G-1: "file::NAME" top-level statements AO edits -> why
    "frontend/product_ui.js::AGENT": "M1 (AO-3, QA-M01-03): EXITING's text loses 'order submitted'; new ENTERING_* and EXITING_* stage entries name what the "
                                     "entry or exit intent is (recorded, attempted, sent); every other entry is main's",
    "frontend/trader_render.js::EXPLAIN_PROPOSAL": "M1 (D3): the Trade Review explanation says reviewing submits nothing while Paper Auto may record an "
                                                   "entry intent from the proposal (SEMANTIC_AO); every other text constant is main's",
}
# Final Review m2a4 G-5: the Risk card's control button template (Paper Auto, Trading, Emergency Stop / Clear), AO's exact text: main's button with only
# AO's aria-describedby and title on a disabled control and the visible reason beside it; the enabled rule (r.enabled) and data-pui are main's
RISK_BUTTON_LINE_AO = r'''`<span class="pui-ctl-action">${r.action ? `<button type="button" class="pui-btn ${r.action === "auto-on" ? "go" : r.action === "stop" ? "stop" : r.action === "clear" || r.action === "auto-off" ? "danger" : ""}" data-pui="${esc(r.action)}"${r.enabled ? "" : " disabled"}${r.action && !r.enabled ? ` aria-describedby="ao-why-${esc(key)}" title="${esc(aoWhy[key])}"` : ""}>${esc(r.actionLabel)}</button>` : ""}${r.action && !r.enabled ? `<span class="pui-sub ao-ctl-why" id="ao-why-${esc(key)}" data-ao-why="${esc(key)}">${esc(aoWhy[key])}</span>` : ""}</span>` +'''
# Final Review m2a3 G-1 to G-7 and QA m2a3 LOW-2 to LOW-7, on AO's added lines unless the exact line is declared
SHELL_STATE_WRITE = re.compile(r"(?<![\w$.])state\.(?!ao)[A-Za-z_$][\w$]*(\.[\w$]+|\[[^\]]*\])*\s*(\*\*|<<|>>>?|\|\||&&|\?\?|[-+*/%|&^])?=(?!=)|"
                               r"(?<![\w$.])state\s*\[|=\s*state\s*[;,)]|Object\.(assign|defineProperty)\(\s*state\b|"
                               r"\b(ProductUI|api)\s*\.\s*state\b")   # G-1; QA m2a4 LOW-5, FR m2a4 G-3; QA m2a5 LOW-2: the shell's state through its export
MODULE_ARG = re.compile(r"(?<![\w$.])(?!if\b|while\b|typeof\b|switch\b|return\b|for\b)[A-Za-z_$][\w$]*\s*\([^()]*(?<![\w$.])(?:G\.|window\.|root\.)?"
                        r"(RiskControls|PaperBot|TraderView|SetupAlerts|TradeReview|ProductUI)(?![\w$])(?!\s*(\.|\?\.|&&))")   # QA m2a5 LOW-3: a module as a call argument
                                                                                           # (a module followed by && is an existence test: the value passed is the right-hand side)


def rebind_rx(names):
    """QA m2a4 LOW-1, FR m2a4 G-4 and m2a5 L-5: an assignment to one of main's function names (var included), or a destructuring that rebinds one."""
    alt = "|".join(sorted(map(re.escape, names), key=len, reverse=True))
    return re.compile(r"(?<![\w$.])(?<!const )(?<!let )(" + alt + r")\s*(\*\*|<<|>>>?|\|\||&&|\?\?|[-+*/%|&^])?=(?![=>])|"
                      r"\[[^\]=]*(?<![\w$.])(" + alt + r")(?![\w$])[^\]=]*\]\s*=(?![=>])")


def stateful_calls_rx(base_src):
    """FR m2a5 L-5: main's functions whose body writes the shell's state or opens a legacy tab (closeBarConfirm, openBarConfirm, setCollapsed, go ...);
    an AO line that calls one must be declared."""
    code = js_code_only(base_src)
    names = {n for n, bodies in js_functions(code).items()
             if any(re.search(r"(?<![\w$.])state\.[\w$.]+\s*(\*\*|<<|>>>?|\|\||&&|\?\?|[-+*/%|&^])?=(?![=>])|\bopenLegacy\s*\(", b) for b in bodies)}
    return re.compile(r"(?<![\w$.])(" + "|".join(sorted(map(re.escape, names), key=len, reverse=True)) + r")\s*\(") if names else re.compile(r"(?!)")


def top_mutation_rx(base_src):
    """QA m2a5 LOW-1: a property write into one of main's top-level tables (SYSTEM_CLS.STOPPED = ..., CONFIRM.stop.text = ...)."""
    names = sorted(top_level_consts(base_src), key=len, reverse=True)
    return re.compile(r"(?<![\w$.])(" + "|".join(map(re.escape, names)) + r")\s*(\.[\w$]+|\[[^\]]*\])+\s*(\*\*|<<|>>>?|\|\||&&|\?\?|[-+*/%|&^])?=(?![=>])")
MODULE_REF2 = re.compile(r"(?<![\w$.])(?<!!!\()(?<!typeof )(?<!if \()(?<!&& )(?<!\|\| )(?<!\? )(?:G\.|window\.|root\.)?"
                         r"(RiskControls|PaperBot|TraderView|SetupAlerts|TradeReview|ProductUI)(?=\s*[),;])")   # QA m2a4 LOW-4: a module as an argument or a value
_AO_OWN_SEL = r"""(?!\s*["'`](\.ao-[\w-]+|#ao-[\w-]+|\[data-ao-[\w-]+(=[^\]]*)?\]|\[data-pui-prop-link\])["'`]\s*\))"""   # FR m2a5 L-5: the WHOLE selector is AO's own
AO_ELEM_ALIAS = re.compile(r"""(?<![\w$.])ao[\w$]*\s*=\s*[^;]*?(\$|\bq|document\.querySelector(All)?|document\.getElementById|[\w$.]+\.querySelector(All)?)\s*\(""" + _AO_OWN_SEL +
                           r"""|(?<![\w$.])ao[\w$]*\s*=\s*[^;]*?\.(closest|getElementsBy\w+)\s*\(|"""
                           r"""(?<![\w$.])ao[\w$]*\s*=\s*[^;]*?\.(parentElement|parentNode|target|currentTarget|previousElementSibling|nextElementSibling|activeElement)\b""")   # QA m2a4 LOW-3, QA m2a5 LOW-4, FR G-2 and m2a5 L-5
_NOT_AO_RECEIVER = r"(?:(?<![\w$])(?!ao)[A-Za-z_$][\w$]*|[)\]])(?:\.[\w$]+)*"                 # a receiver that is not AO's own variable, a call result included
DOM_WRITE = re.compile(_NOT_AO_RECEIVER + r"\.(textContent|innerText|innerHTML|id|className|dataset\.[\w$]+)\s*(\+)?=(?!=)|" +
                       _NOT_AO_RECEIVER + r"\.classList\.(add|toggle|replace|remove)\s*\(|removeChild\s*\(|setAttribute\(\s*[\"'`]class|" +
                       _NOT_AO_RECEIVER + r"\.(append|prepend|appendChild|insertBefore|insertAdjacentElement|before|after)\s*\(")   # G-2, QA LOW-5
EVENT_JS = re.compile(r"stop(Immediate)?Propagation|setPointerCapture|addEventListener\s*\(|\.on[a-z]+\s*=(?!=)|(?<![\w$.])on[a-z]+\s*=(?![=>])")   # G-3, QA m2a4 LOW-6
ALIAS_JS = re.compile(r"=\s*(G\.|window\.|root\.)?(ProductUI|api)\s*[;,)]|\}\s*=\s*(G\.|window\.|root\.)?(ProductUI|api|RiskControls|PaperBot|TraderView)\b|"
                      r"(?<![\w$])(?!if\b|while\b|typeof\b|switch\b)[A-Za-z_$][\w$]*\s*\(\s*(G\.|window\.|root\.)?(RiskControls|PaperBot|TraderView|SetupAlerts|TradeReview|ProductUI)\s*[,)]|"
                      r"=\s*[^;=]*\b(G\.|window\.|root\.)?(RiskControls|PaperBot|TraderView|SetupAlerts|TradeReview)\s*;")   # G-4, QA LOW-2
TIMER_ALIAS_JS = re.compile(r"\bset(Timeout|Interval)\b(?!\s*\()|requestIdleCallback|MessageChannel|(Mutation|Resize|Intersection|Performance)Observer|queueMicrotask")   # G-5
RELOAD_JS = re.compile(r"location\.reload|\.reload\s*\(|(?<![\w$.])(window\.|document\.|G\.)?location\s*=(?!=)")   # QA m2a3 LOW-7, QA m2a4 LOW-7
PY_PRESS = re.compile(r"""\.press\s*\((?!\s*f'#pui-nav \[data-pui-nav="\{sec\}"\]'\s*\))(?!\s*"[^",']*> summary"\s*\))""")   # QA LOW-3, G-7: any receiver
PY_STOP_SEL = re.compile(r"""["'][^"'\n]*(\.pui-bar-stop|\.pui-confirm|data-pui=\\?["']stop-bar)|\bfetch\s*\(|getJson\s*\(|XMLHttpRequest|location\.reload""")   # G-7: a Stop selector in a string
CSS_PUSH_EXTRA = re.compile(r"(^|[;\s])(margin|padding)[a-z-]*\s*:[^;]*?(\d{3,}(\.\d+)?px|(2\d|[3-9]\d|\d{3,})(\.\d+)?(em|rem|vh))|"
                            r"(^|[;\s])(width|min-width|height|min-height)\s*:\s*([2-9]\d\d|\d{4,})(\.\d+)?%|(box-shadow|outline[a-z-]*)\s*:[^;]*\d{3,}px|"
                            r"(^|[;\s])(transform|scale|rotate|zoom|order)\s*:|calc\(|"
                            r"(^|[;\s])(block-size|inline-size|min-block-size|min-inline-size|border[a-z-]*|letter-spacing|word-spacing|flex|flex-basis)\s*:[^;]*?"
                            r"(\d{3,}(\.\d+)?px|(2\d|[3-9]\d|\d{3,})(\.\d+)?(em|rem|vh|vw))", re.I)   # G-6, QA m2a3 LOW-6, QA m2a4 LOW-8
FIELD_WRITES_AO = {                                                                        # an exact added line that sets a display field from a computed value -> why it is safe
    'if (aoOrders && (oi != null || os != null)) aoOrders.text = `${oi == null ? NA : oi} order intent${oi === 1 ? "" : "s"} · ${os == null ? "send attempts not reported" : `${os} send attempt${os === 1 ? "" : "s"} recorded`}`;':
        "the Decision Flow cycle's Orders item (cycleModel) from two server counts in fixed words; cycleItemsHtml renders it through esc(it.text), so no "
        "markup can come from it",
    "if (aoLabel && aoSentStep) aoO.steps = aoSteps.map((aoS) => (aoS === aoSentStep ? Object.assign({}, aoS, { label: aoLabel }) : aoS));":
        "the server's own Bot Activity steps with only the sent step's label replaced by AO's fixed wording; every step renders through esc() (label, time, kind)",
    "if (document.title !== aoNext) document.title = aoNext;":
        "the page title is plain text, never parsed as markup: the section's fixed name, the TRADE ticker, and a legacy tab's own label",
}
BANNED_ADDED = re.compile(r"""method:\s*["'`]POST|["'`]POST["'`]|new\s+WebSocket|EventSource|window\.open\(|\.src\s*=[^=]|\.href\s*=[^=]|insertAdjacentHTML|"""
                          r"""outerHTML\s*=|\beval\(|new\s+Function\(|document\.write|setAttribute\(\s*["'](on|src|href)|https?://|execution\.recovery|"""
                          r"""evidence-hash|recovery/|location\.(assign|replace|href)""", re.I)
DELEGATED = re.compile(r"""\.click\(|dispatchEvent\(|requestSubmit|clickLegacy\(|runAutoAction\(|onAction\(|data-safety\s*=|data-bot\s*=|"""
                       r"""data-pui=\\?["'`]?(auto-on|auto-off|stop|clear|pause|resume|stop-bar)(-confirm)?\b|"""
                       r"""\b(RiskControls|PaperBot|SetupAlerts|TradeReview)\.(refresh|mount|post\w*|send\w*|stop\w*|clear\w*|pause\w*|resume\w*|enable\w*|"""
                       r"""disable\w*|arm\w*|dismiss\w*|review\w*|acknowledge\w*)\(|TraderView\.(switchTo|activate|back|forward|dropSocket|applyProposal)\(|"""
                       # Final Review FR-9: bracket and borrowed calls, the panels' containers, writes into another module's state, a module taken as a value
                       r"""\[\s*["'`](click|dispatchEvent|requestSubmit)["'`]\s*\]|\bdispatchEvent\b|\.click\s*\.\s*(call|apply|bind)\b|"""
                       r"""\b(RiskControls|PaperBot|TraderView|SetupAlerts|TradeReview)\.\w+\.(call|apply|bind)\(|["'`#]#?tv-(safety|bot)\b|"""
                       r"""\b(RiskControls|PaperBot|TraderView|SetupAlerts|TradeReview)\.state\b[\w$.\[\]"']*\s*(\*\*|<<|>>>?|\|\||&&|\?\?|[-+*/%|&^])?=(?!=)|"""
                       r"""=\s*(G\.|window\.|root\.)?(RiskControls|PaperBot|TraderView|SetupAlerts|TradeReview)\s*[;,)]|"""
                       # QA m2a2 LOW-3 and Final Review m2a2 L-5: Object.assign into a module, bracket access to one, navigation that reopens a section
                       r"""Object\.(assign|defineProperty)\(\s*(G\.|window\.|root\.)?(RiskControls|PaperBot|TraderView|SetupAlerts|TradeReview)\b|"""
                       r"""\[\s*["'`](RiskControls|PaperBot|TraderView|SetupAlerts|TradeReview|ProductUI)["'`]\s*\]|"""
                       # navigation that fires popstate / hashchange and so reopens a section (pushState and replaceState fire neither)
                       r"""location\.hash\s*=(?!=)|history\.(back|go|forward)\s*\(|\.\s*(back|forward)\s*\(\s*\)|\.\s*go\s*\(\s*[-+]?\d""")
MODULE_REF = re.compile(r"\b(RiskControls|PaperBot|TraderView|SetupAlerts|TradeReview)\b(?!\s*(\.\s*state\b(?!\s*(\*\*|<<|>>>?|\|\||&&|\?\?|[-+*/%|&^])?=(?!=))|"
                        r"\.\s*status\s*\(|&&|\)|\?(?![.?])|;|,|\.\s*[A-Z_]+\b))")   # QA m2a2 LOW-3: a module is only tested for, or its state or status() read
HIDE_JS = re.compile(r"""\.(disabled|hidden|inert)\s*=(?!=)|\.style\b|(?<!classList)\.remove\s*\(|removeAttribute\s*\(|"""
                     r"""(set|toggle)Attribute\s*\(\s*["'`](disabled|hidden|inert|style|aria-hidden)|\.(replaceWith|replaceChildren)\s*\(""")   # Final Review m2a2 L-4
PY_EXTRA = re.compile(r"""\\?["'`]POST\\?["'`]|Input\.dispatch|sendBeacon|s\.press\(\s*(?!f?["']#pui-nav\b)(?!f?["'][^"'\n]*>\s*summary["'])""")   # QA m2a2 LOW-4
MODULE_CALL_PY = re.compile(r"""c\.http\(\s*["'](POST|PUT|PATCH|DELETE)|\.(post|put|patch|delete)\(|requests\.|urllib|subprocess|\.(apply|reset|arm|clear|seed|write)_\w*\(""")
BANNED_WORDS = re.compile(r"\brecommend|\bprobabilit|buy now|you should|\bprofitable\b|\bguarantee|\bapproved\b|\bexecuted?\b|\bwin rate\b|"
                          r"\bprice target\b|\bexpected return\b|\bready to buy\b|retry|\bregime\b", re.I)
PROTECTED_CSS = re.compile(r"pui-boot-notice|pui-status|pui-bar-stop|pui-stop|pui-nav|tv-safety|tv-bot|data-safety|data-bot|data-pui=\\?[\"']?stop", re.I)
HIDING_CSS = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0?\.?0*\s*[;}!]|pointer-events\s*:\s*none|!important|clip|"
                        r"transform\s*:[^;]*scale\(\s*0|(max-)?(height|width)\s*:\s*0|overflow\s*:\s*hidden|z-index\s*:\s*-|font-size\s*:\s*0", re.I)
# QA M01 findings -01, -02, -04 and -05 (review 2026-11-13):
DELEGATED_EXTRA = re.compile(r"(?<![.\w$])(LEGACY|legacyTab|openLegacy)\b")               # -04: the legacy-control map and the tab opener
PROTO_RELATIVE = re.compile(r"""["'`]//[^/\s"'`]|url\(\s*['"]?//""")                         # -05, QA-m2a-01: any //host URL (IP, localhost) in scripts and CSS
TIMING_RX = re.compile(r"setInterval\(|setTimeout\(|clearInterval\(|clearTimeout\(|requestAnimationFrame\(|\b\d{4,}\b|\b[A-Z][A-Z0-9_]*_MS\b")   # FR-8
SHARED_STOP_CSS = re.compile(r"pui-seg|\bbad\b|tv-safe-btn|\bdanger\b", re.I)               # -02: classes the Stop buttons share with other controls
HIDING_CSS_EXTRA = re.compile(r"visibility\s*:\s*collapse|opacity\s*:\s*0?\.[0-2]\d*\s*[;}!]|(^|[;{\s])(left|top|right|bottom|inset|margin[a-z-]*)\s*:\s*-|"
                              r"translate[XYZ3d]*\(\s*-|clip-path|(height|width)\s*:\s*1px|text-indent\s*:\s*-|color\s*:\s*transparent", re.I)
AO_SUBJECT_CSS = re.compile(r"(\.ao-[A-Za-z0-9_-]+|\[data-ao-[a-z0-9-]+[^\]]*\])(:{1,2}[a-z-]+(\([^)]*\))?)*\s*\Z")
ALLOWED_CSS_AO = {                                                                         # an appended rule whose subject is not an ao- class -> why it is safe
    ".pui-status { position: sticky; top: 0; z-index: 30; }":
        "keeps the status bar, and with it the Emergency Stop, in view in every section; it hides, moves out of view or shrinks nothing (AC1.1, AC5.1)",
    '.pui-status [data-pui-seg="paper"] { min-width: 13.5em; justify-content: center; }':
        "a reserved minimum width for the PAPER segment so a read landing never moves the Stop or the section buttons (AO-L15); it can only widen it",
    '.pui-status [data-pui-seg="market"] { min-width: 12.5em; justify-content: center; }':
        "a reserved minimum width for the MARKET segment so a read landing never moves the Stop or the section buttons (AO-L15); it can only widen it",
    '.pui-status [data-pui-seg="system"] { min-width: min(24em, 100%); justify-content: center; }':
        "a reserved minimum width for the SYSTEM segment, never wider than the bar, so its longest text never reflows the Stop (AO-L15); it only widens",
    '.pui-status [data-pui-seg="auto"] { min-width: 9em; justify-content: center; }':
        "a reserved minimum width for the AUTO segment so a read landing never moves the Stop or the section buttons (AO-L15); it can only widen it",
    "@media (min-width: 1920px) #pui-activity > .pui-timeline { display: inline-block; vertical-align: top; width: 66%; }":
        "at 1920 px and wider only, the ACTIVITY timeline takes the left two thirds (AO-5 wide layout); no control is in it and nothing is hidden",
    "@media (min-width: 1920px) #pui-activity > .pui-validation { display: inline-block; vertical-align: top; width: 31%; margin-left: 2%; }":
        "at 1920 px and wider only, the ACTIVITY validation block takes the right third beside the timeline (AO-5 wide layout); nothing is hidden",
    "@media (min-width: 1920px) #pui-positions .pui-grid { grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); }":
        "at 1920 px and wider only, wider POSITIONS cards (AO-5 wide layout): a column template only, it hides, moves or disables nothing",
    "@media (max-height: 480px) .pui-status { position: static; }":
        "on a viewport 480 px tall or less the status bar scrolls with the page as on main (Final Review FR-5, design D-M2-5): a sticky bar taller than the "
        "screen could keep the Emergency Stop or its confirmation out of reach; it hides, covers or disables nothing",
    "@media (min-height: 481px) .pui-status { max-height: 100vh; max-height: 100dvh; overflow-y: auto; scrollbar-gutter: stable; }":
        "only where the bar is sticky (above 480 px of height), a bar taller than the viewport scrolls inside itself, so Confirm Emergency Stop can always be "
        "brought into view (Final Review m2a2 L-3 and m2a3 L-6, D-M2-5, AO-L17); the gutter keeps a classic scrollbar from re-wrapping the bar. While the "
        "bar overflows, its content scrolls and is never clipped for good; nothing is hidden, covered or disabled",
}
ALLOWED_CSS_AO.update({                                                                    # M2b (AO-8), decisions D-M2b-1 to D-M2b-11 (design item 28)
    "body.pui #pui-status :focus-visible, body.pui #pui-nav :focus-visible, body.pui #pui-cards :focus-visible, body.pui #pui-positions :focus-visible, "
    "body.pui #pui-activity :focus-visible, body.pui #pui-more :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }":
        "M2b S1 (AC8.1): a visible focus ring on the shell's own controls; an outline only, so nothing moves (AO-L15 holds) and nothing is hidden or disabled",
    "@media (prefers-reduced-motion: reduce) .tv-conn.warn .tv-dot, .tv-skel-bar, .cc-flash { animation: none; }":
        "M2b S2 (AC8.4): the pulse, shimmer and flash animations stop when the user asks for reduced motion; never a universal selector (the no-script "
        "notice's reveal is an animation and keeps running)",
    "@media (prefers-reduced-motion: reduce) .tv-price, .bt-bar span { transition: none; }":
        "M2b S2 (AC8.4): the two transitions stop under reduced motion; values still update, only the animation between them is removed",
    "@media (max-width: 599px) #pui-nav [data-pui-nav] { min-height: 44px; }":
        "M2b S7 (AC8.2): 44 px touch targets for the four section buttons below 600 px; it can only make them taller, nothing is hidden",
    "body.pui #status-pill.ok { display: none; }":
        "M2b S9 (D-M2b-6, the one declared hide), narrowed in m2bf (Final Review m2b L-6): only the legacy pill's ok state ('Live · …', which contradicts "
        "the shell's paper-only line) is hidden; its error states ('Backend unreachable', 'Alpaca API key not configured', class error) stay shown "
        "(AO-K08, AO-K08b, AO-K08c), and the AI usage pill stays visible",
    "@media (min-height: 481px) body.pui #detail-modal { padding-top: var(--ao-bar-bottom, 0px); }":
        "M2b FR-7 (D-M2b-2): where the bar is sticky it stays above the legacy detail modal, so the Emergency Stop stays reachable; the modal's box starts "
        "below the bar's lowest point so its close button is never under the bar (AO-K09)",
    "@media (min-height: 481px) body.pui #detail-modal .modal-content { max-height: min(80vh, calc(100vh - var(--ao-bar-bottom, 0px) - 24px)); }":
        "M2b FR-7: the modal's content fits the space below the bar; style.css keeps its overflow-y: auto, so the content scrolls and nothing is cut off",
    "body.pui #detail-modal { z-index: 29; }":
        "M2b FR-7 (AO-K09, the first M2b harness): the legacy modal has no z-index of its own, so positioned page content painted over its close button "
        "once the page scrolled; 29 puts it above page content and below the bar (30), so the Emergency Stop stays above it, and below the toast (50)",
    "body.pui .ao-help:focus-visible, body.pui .ao-help :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }":
        "M2c (AO-8b): the M2b focus ring, extended to AO's own help panel and its Close button; an outline only, so nothing moves, hides or is disabled",
})
MOVING_CSS = re.compile(r"position\s*:\s*(relative|sticky|absolute)[^;]*;.*\b(top|left|right|bottom|inset)\s*:|\b(top|left|right|bottom|inset)\s*:.*"
                        r"position\s*:\s*(relative|sticky|absolute)|(^|[;\s])margin[a-z-]*\s*:\s*-|translate|"
                        r"(^|[;\s])(height|min-height|line-height|font-size|margin[a-z-]*|padding[a-z-]*)\s*:\s*(\d{3,}(\.\d+)?px|(2\d|[3-9]\d|\d{3,})(\.\d+)?(em|rem|vh))|"
                        r"(^|[;\s])(width|min-width)\s*:\s*(\d{4,}(\.\d+)?px|([6-9]\d|\d{3,})(\.\d+)?(em|rem)|[2-9]\d\dvw)", re.I)   # QA m2a2 LOW-5, Final Review L-8
OVERLAY_CSS = re.compile(r"position\s*:\s*fixed|z-index\s*:\s*([3-9]\d|\d{3,})\b", re.I)                                      # QA-m2a-04
COVERING_CSS = re.compile(r"\binset\s*:|100v[wh]|:\s*100%|(^|[;\s])(top|left|right|bottom)\s*:\s*0\b", re.I)            # with position: absolute
FIELD_WRITE = re.compile(r"""\.(text|label|title|sub|line|value|steps|html)\s*=(?!=)\s*(?P<rhs>.+?)\s*;?\s*(//.*)?\Z""")   # -01 section C
SAFE_RHS = re.compile(r"""\A(("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')|-?\d+(\.\d+)?|(esc|num)\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))\Z""")   # one literal, number, or one whole esc()/num() call (QA-m2a-02)
KNOWN_READERS = {"getJson", "loadTerminal", "loadPositions", "loadActivity", "loadUnified", "loadBotActivity", "loadDecision", "loadEngine",
                 "loadRobinhood", "loadRegistry", "loadFrozen", "renderCards", "go", "openRoute", "tick", "mount"}


def _git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def at(commit, rel):
    run = subprocess.run(["git", "show", f"{commit}:{rel}"], cwd=ROOT, capture_output=True)
    assert run.returncode == 0, f"{rel} is not in {commit} (fetch-depth 0 is required)"
    return run.stdout.decode("utf-8").replace("\r\n", "\n")


def at_base(rel):
    return at(FL.BASE_AO, rel)


EC1_MOVED = tuple(sorted(FL.EDITED_EC1 - {"tests/test_ao_freeze.py"}))   # HDR-1 EC-1 (design 7a): its edited files, read at BASE_EC1
T1_MOVED = tuple(sorted(FL.EDITED_T1 - {"tests/test_ao_freeze.py", "frontend/product_ui.js"}))   # Train 1 (design 7a): its edited files, read at BASE_T1; product_ui.js stays live so F02A scans Train 1's lines
T2_MOVED = tuple(sorted(FL.EDITED_T2 - {"tests/test_ao_freeze.py", "frontend/product_ui.js"}))   # Train 2 (design 7a): its edited files, read at BASE_T2; product_ui.js stays live so F02A scans Train 2's lines
T3_MOVED = tuple(sorted(FL.EDITED_T3 - {"tests/test_ao_freeze.py"}))   # Train 3 (design 7a): its edited files, read at BASE_T3


def now_text(rel):
    if rel in EC1_MOVED:
        return at(FL.BASE_EC1, rel)
    if rel in T1_MOVED:
        return at(FL.BASE_T1, rel)
    if rel in T2_MOVED:
        return at(FL.BASE_T2, rel)
    if rel in T3_MOVED:
        return at(FL.BASE_T3, rel)
    return (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def changed_files(base):
    # HDR-1 EC-1 (design 7a): AO's side is the fixed diff from base to BASE_EC1; the working tree's change set belongs to tests/test_ec1_freeze.py
    return set(_git("diff", "--name-only", base, FL.BASE_EC1).split())


def hunks(rel):
    """AO's changes to `rel` as (main's lines, AO's lines) pairs (one pair holding every line of a new file)."""
    now = now_text(rel).split("\n")
    if rel in FL.NEW_AO:
        return [([], now)]
    base = at_base(rel).split("\n")
    return [(base[i1:i2], now[j1:j2]) for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, base, now, autojunk=False).get_opcodes() if tag != "equal"]


def extra_matches(old, new, rx):
    """The matches of `rx` in the lines `new` beyond those already in the lines `old` (one changed hunk)."""
    return sorted((Counter(m.group(0) for m in rx.finditer("\n".join(new))) - Counter(m.group(0) for m in rx.finditer("\n".join(old)))).elements())


def new_matches(rel, rx):
    """Every match of `rx` that AO ADDS: per changed hunk, the matches in AO's lines beyond those already in main's lines. An edited line keeps
    the words it had before (for example an existing mention of Robinhood); a token AO inserts anywhere, inside an edited line too, is reported."""
    return [x for old, new in hunks(rel) for x in extra_matches(old, new, rx)]


def new_matches_except(rel, rx, exempt):
    """new_matches, except that AO's lines equal (stripped) to an exact declared line are left out first (AO P1, owner decision D-14: the two
    timeframe storage lines only). Any other line, including an edited copy of a declared line, is checked as before."""
    return [x for old, new in hunks(rel) for x in extra_matches(old, [l for l in new if l.strip() not in exempt], rx)]


ALLOWED_LINES_AO.update({                                                                  # AO P1 (chart timeframes and layout), decisions D-1 to D-16 (design item 30)
    "// the chart's state, in this order: UNAVAILABLE (6M, 1Y), LEGACY (main's own empty state speaks: chartModel CLOSED, NO_DATA or DISCONNECTED), ERROR (the":
        "P1 aoChartStateModel's comment: the word LEGACY names a state kind of AO's own model (main's own empty-state overlay speaks), not main's "
        "legacy-control map or the tab opener; a comment, nothing runs",
    'if (["CLOSED", "NO_DATA", "DISCONNECTED"].includes(aoI.legacyKind)) return { kind: "LEGACY", title: "", text: "", act: null, actText: "" };':
        "P1 aoChartStateModel: when main's own chartModel reports an empty chart, AO's state is the string kind LEGACY and AO shows no overlay of its "
        "own; it reads a value and returns an object, no legacy control is named or pressed",
    'const aoOver = aoM.state.kind !== "OK" && aoM.state.kind !== "LEGACY";':
        "P1 aoChartRender: AO's overlay shows only for AO's own states (not OK and not the LEGACY kind, where main's pinned empty state speaks); "
        "a comparison of strings, no legacy control is named or pressed",
    "if (aoN.exp.disabled !== aoM.confirm) aoN.exp.disabled = aoM.confirm;          // D-6: no Expand change while a confirmation is open":
        "P1 aoChartRender (owner D-6): disables only AO's own Expand button (created by aoChartBuild) while a bar or card confirmation is open, "
        "so the layout cannot change under a confirmation; no main control is disabled or hidden",
    'aoN.src.classList.toggle("ao-off", !aoM.source);':
        "P1 aoChartRender: hides AO's own source badge (a span aoChartBuild created) while there is no source label; display only, on AO's node",
    'aoN.fresh.classList.toggle("ao-stale", aoM.fresh.stale);':
        "P1 aoChartRender: colours AO's own freshness span (created by aoChartBuild) as STALE under the D-12 rule; display only, on AO's node",
    'aoN.pw.classList.toggle("ao-off", !aoM.partial);':
        "P1 aoChartRender: shows AO's own PARTIAL WEEK badge (a span aoChartBuild created) only for a 1W window with fewer than 5 sessions",
    'aoN.legend.classList.toggle("ao-off", !aoM.legend);':
        "P1 aoChartRender: shows AO's own OHLCV legend (a div aoChartBuild created) only while the chart state is OK; display only, on AO's node",
    'aoN.state.classList.toggle("ao-off", !aoOver);':
        "P1 aoChartRender: shows AO's own state overlay (a div aoChartBuild created, inside the chart frame, z-index 3) only for AO's own states",
    "if (aoN.state.dataset.aoChartState !== aoM.state.kind) aoN.state.dataset.aoChartState = aoM.state.kind;":
        "P1 aoChartRender: records the state kind on AO's own overlay node (data-ao-chart-state) for the CSS and the harness; display only",
    'if ((aoN.act.dataset.aoAct || "") !== (aoOver && aoM.state.act ? aoM.state.act : "")) aoN.act.dataset.aoAct = aoOver && aoM.state.act ? aoM.state.act : "";':
        "P1 aoChartRender: sets which of AO's own overlay actions (Show 1D or Load again) AO's own overlay button carries; it presses nothing",
    'aoN.act.classList.toggle("ao-off", !(aoOver && aoM.state.act));':
        "P1 aoChartRender: shows AO's own overlay button only when the state has an action (Show 1D or Load again); display only, on AO's node",
    'if (document.body.classList.contains("ao-expanded") !== aoM.expanded) document.body.classList.toggle("ao-expanded", aoM.expanded);':
        "P1 aoChartRender (owner D-6, F1): the body's ao-expanded class switches the Expand layout (default layout only), in which the chart spans the "
        "width and the Risk, Agent and Position cards follow below it in that order; it hides no control, and the bar's Stop stays in view (AO-C10)",
    'if (document.body.classList.contains("ao-wl-open") !== aoM.wlOpen) document.body.classList.toggle("ao-wl-open", aoM.wlOpen);':
        "P1 aoChartRender: the body's ao-wl-open class shows the folded watchlist column at 1101-1499 px (the Watchlist button); layout only, no "
        "control is hidden or disabled",
    'const aoSel = !!(aoT && typeof aoT.closest === "function" && aoT.closest(".ao-tf"));   // Task AO P1: the key is on the chart\'s timeframe selector':
        "P1 aoKeyContext: a boolean, whether the key event's target sits inside AO's own timeframe selector (.ao-tf), so Arrow keys move the "
        "selection only there; a read, nothing is pressed",
    'const aoWrap = q("#tv-body .tv-chart-wrap");':
        "P1 aoChartEnsure: locates Trader View's chart frame so AO's own header goes before it and AO's own legend and overlay inside it; it moves, "
        "hides or changes no main node",
    'const aoB = aoE && aoE.target && typeof aoE.target.closest === "function" ? aoE.target.closest("[data-ao-tf], [data-ao-act]") : null;':
        "P1 aoOnChartClick: finds which of AO's own header or overlay buttons (data-ao-tf or data-ao-act) was clicked; only AO's buttons qualify",
    'aoC.nodes.head.addEventListener("click", aoOnChartClick);':
        "P1 aoChartEnsure: one click listener on AO's own chart header (the timeframe buttons, Watchlist and Expand); it changes the chart view only",
    'aoC.nodes.state.addEventListener("click", aoOnChartClick);':
        "P1 aoChartEnsure: one click listener on AO's own state overlay (Show 1D, Load again = one manual history read); no order or safety action",
    'try { if (G.TraderView && typeof G.TraderView.aoRepaint === "function") G.TraderView.aoRepaint(); } catch (aoE) { /* display only */ }':
        "P1 aoChartRepaint: asks Trader View to redraw its own chart through the declared aoRepaint hook (setCandles only, no socket frame); the redraw's "
        "paint callback (aoChartAfter, cross-file, which the per-file read-path graph cannot see) can start the one guarded history read when this symbol "
        "has none cached, none in flight and no failure",
    'if (typeof document === "undefined" || activeLegacyTab() !== "trader" || !G.TraderView || typeof G.TraderView.aoAttach !== "function") return false;':
        "P1 aoChartEnsure: attaches only while Trader View's tab shows and its aoAttach hook exists; activeLegacyTab() only reads which tab is active",
    "aoTick();                                                                    // Task AO M2a: never throws; memory reads (Paper Bot read times, the title's ticker), then P1's chart step, which can reach the chart's one history read (aoChartTick)":
        "M2a's line in main's tick now reaches P1's one read path through aoChartTick: the chart's history read runs only from the paint callback "
        "when the active symbol has no cached history, none in flight and no failure (one GET per symbol switch, a read under 60 s reused); the tick "
        "only re-renders AO's states (the 15 s deadline is read there, no new timer) and never reads again by itself; no new cadence",
    "function aoTick() {":
        "aoTick's declaration line: through its one P1 line it reaches the chart's history read, at most once per symbol switch (aoChartAfter's "
        "guard: no cache, no read in flight, no failure); no other read",
    "aoChartTick();                                                               // Task AO P1: the chart header, legend and states; once per symbol switch, its history read":
        "P1's one line in aoTick: builds and refreshes AO's chart header and states; the history read it can reach runs only when the active "
        "symbol has no cached history, none in flight and no failure: the first one after attach, a symbol switch, the first switch to 1H, 1D or 1W "
        "after a stored 6M or 1Y, or Load again; a timeframe switch with history cached sends no request",
    "function aoChartAfter(aoBars, aoSym) {":
        "P1 aoChartAfter's declaration line: the paint callback Trader View calls after each draw; it starts the history read only when the active "
        "symbol has no cache, no read in flight and no failure",
    "if (aoSym && aoTimeframeModel(aoC.tf).available && !aoC.cache[aoSym] && !aoC.loading[aoSym] && !aoC.error[aoSym]) aoChartLoad(aoSym);":
        "P1 aoChartAfter: the only call of the history read, guarded so it runs once per symbol switch (cache, in-flight and failure guards; 6M "
        "and 1Y never read); a failed or timed-out read is never read again automatically: only Load again (one GET per press; a timed-out read is "
        "superseded and its late answer ignored, never while an earlier superseded read is unanswered) or a symbol switch after a failure",
    "function aoChartLoad(aoSym) {":
        "P1 aoChartLoad's declaration line: the one GET of /api/terminal/candles/{symbol}?limit=2000, a side-effect-free market read (design "
        "section 3); it writes nothing on the server and evaluates nothing",
    "getJson(`/api/terminal/candles/${encodeURIComponent(aoSym)}?limit=2000`)":
        "P1 aoChartLoad: the one new read, GET /api/terminal/candles/<encoded symbol>?limit=2000 (pure market data; TEMPLATE_READS_AO); cached "
        "per symbol, at most 8 symbols kept; never /api/terminal/state, which persists evaluations",
    "function aoChartEnsure() {":
        "P1 aoChartEnsure's declaration line: places AO's own header, legend and overlay and attaches the view once; through the view's paint "
        "callback it can reach the guarded history read (one GET per symbol switch)",
    "function aoChartTick() {":
        "P1 aoChartTick's declaration line: aoTick's chart step; it reaches the history read only through aoChartEnsure and the guarded paint "
        "callback (one GET per symbol switch)",
    "try { if (aoChartEnsure()) aoChartRender(); } catch (aoE) { /* display only: the chart keeps working without AO's header */ }":
        "P1 aoChartTick's body: ensure AO's chart nodes, then render them from memory; the history read it can reach is the guarded one GET per "
        "symbol switch; a failure leaves main's chart working",
    "const aoAtt = G.TraderView.aoAttach({ view: aoChartView, after: aoChartAfter, crosshair: aoChartCrosshair, timeFormat: aoTimeFormat });":
        "P1 aoChartEnsure: hands Trader View AO's pure timeframe view and display callbacks through the declared aoAttach hook; no handle to the chart "
        "or its series is given to AO (D-5), and nothing is sent",
    "aoChartAfter, aoChartLoadAgain, aoChartCapped, aoChartDefaultLayout, aoOnChartClick,":
        "m3p1b: the export list (const api = { ... }) names P1's paint callback and the F3/F4 helpers for the Node tests (the live path with a stubbed "
        "fetch and clock); a list of names, nothing is called here",
})
ALLOWED_LINES_AO.update({                                                                  # AO P2 (portfolio overview), decisions OD-P2-1 to OD-P2-8 (design item 31)
    'const aoPos = $("pui-positions");':
        "P2 aoPfEnsure: main's POSITIONS host, located once to insert AO's own #ao-pf section directly before it (insertAdjacentElement beforebegin "
        "of AO's own element); nothing of main's host is read, edited, moved, hidden or removed, and its click listener and 30 s rebuild are untouched",
})
FLOW_LINES_AO.update({                                                                     # AO P1: the ao_chart_timeframes checks AO-C00 to AO-C12
    "THROW_STORAGE = \"Object.defineProperty(window, 'localStorage', { configurable: true, get() { throw new DOMException('blocked by the harness', 'SecurityError'); } });\"":
        "AO-C06: a harness-only script that makes page storage throw, to prove the stored timeframe falls back to 1D with no script error; it writes nothing",
    "and s.js(\"(() => { try { return localStorage.getItem('pui.chart.timeframe'); } catch (e) { return 'threw'; } })()\") is None and len(loads) == 1,":
        "AO-C01: reads the chart timeframe key on a fresh profile to prove it is absent before any choice; a read of the side page's own storage",
    "s.js(\"localStorage.setItem('pui.chart.timeframe', '5Y'); true\")              # AO-C06: an invalid stored value":
        "AO-C06: plants an invalid timeframe value in the side page's own storage to prove the page falls back to 1D; no app state is changed",
    "ok = s.press(f'.ao-tf-btn[data-ao-tf=\"{tf}\"]')":
        "AO-C02: one real pointer press on AO's own timeframe button; it only switches the chart view (AO-C05 proves no request, POST or frame)",
    'pressed = s.press(".ao-chart-exp")':
        "AO-C10: one real pointer press on AO's own Expand button, which only changes the layout; the bar's Stop stays visible (asserted)",
    's.b.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": xy[0], "y": xy[1]})   # AO-C12: a hover over the chart (moves the crosshair only)':
        "AO-C12: a CDP mouse move over the chart frame to drive the crosshair and the OHLCV legend; no button is pressed",
    'again = s.press(".ao-chart-act")':
        "AO-C03: one real pointer press on AO's own overlay button Load again after a failed history read (one manual GET, no loop)",
    'again2 = s.press(".ao-chart-act")':
        "AO-C03c-15s (m3p1b F3): one real pointer press on AO's own overlay button Load again after the 15 s deadline; it supersedes the held read "
        "and sends exactly one new GET (asserted); no order or safety control is pressed",
    "card_stop = s.js(\"__aoInView('#pui-cards [data-pui=\\\"stop\\\"], #pui-cards [data-pui=\\\"clear\\\"]')\")":
        "AO-C09: measures whether the Risk card's Stop or Clear button is in the viewport (a bounding-box read); it never presses either",
})
ALLOWED_CSS_AO.update({                                                                    # AO P1: the chart-first TRADE layout (default layout only, D-8), no DOM move
    '.ao-chart-legend { position: absolute; left: 8px; top: 6px; right: 72px; z-index: 3; pointer-events: none; font-size: 11px; line-height: 1.45; color: var(--text); font-variant-numeric: tabular-nums; }':
        "AO's own OHLCV legend, absolutely placed inside Trader View's chart frame (z-index 3, below the bar's 30) and click-through; it never leaves the frame",
    '.ao-chart-state { position: absolute; inset: 0; z-index: 3; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; padding: 16px; text-align: center; background: rgba(13, 17, 23, .92); }':
        "AO's own state overlay covers only Trader View's chart frame (inset 0 of .tv-chart-wrap, z-index 3, below the bar's 30); no control is under it",
    'body.pui.pui-collapsed #tab-trader .tv { display: grid; grid-template-columns: minmax(0, 1fr); grid-template-areas: "top" "focus" "chart" "risk" "agent" "position" "bot" "dec"; gap: 10px; align-items: start; }':
        "P1 default layout: the TRADE tab becomes a one-column grid, chart first, then (owner m3p1b F1, at 1100 px and narrower) the Risk card, the "
        "Agent card and Position; grid areas only, no node moves and nothing is hidden",
    'body.pui.pui-collapsed #tab-trader .tv > * { grid-column: 1 / -1; }':
        "P1: any other child of the TRADE grid spans the full width, so an unplaced or future node is never squeezed or hidden; layout only",
    'body.pui.pui-collapsed #tab-trader .tv > .tv-top { grid-area: top; }':
        "P1: Trader View's ticker bar takes the top grid area, above the chart as before; placement only, nothing hidden or disabled",
    'body.pui.pui-collapsed #tab-trader .tv > .tv-grid { grid-area: chart; height: auto; }':
        "P1: Trader View's watchlist and chart grid takes the chart area; its height follows its content (the fixed frame below); nothing is hidden",
    'body.pui.pui-collapsed #tab-trader .tv > #pui-bot-activity { grid-area: bot; }':
        "P1: Bot Activity is placed below the chart workspace by grid area; its DOM place stays right after #pui-cards (flows.py:3237); nothing hidden",
    'body.pui.pui-collapsed #tab-trader .tv > #pui-decision { grid-area: dec; }':
        "P1: the Decision Flow fold is placed last, below Bot Activity, by grid area only; its content and controls are unchanged",
    'body.pui.pui-collapsed #pui-cards { display: contents; }':
        "P1 (X1): the cards container's children are placed by the TRADE grid without moving any node; events, focus rules and the "
        "#pui-cards + #pui-bot-activity adjacency are kept, and nothing is hidden",
    'body.pui.pui-collapsed #pui-cards > .pui-focus { grid-area: focus; }':
        "P1: the FOCUS line stays above the chart workspace in its own grid area (design note section 2); placement only",
    'body.pui.pui-collapsed #pui-cards > .pui-card.risk { grid-area: risk; }':
        "P1 (owner D-1): the Risk card is first in the rail, so its Stop stays in view at 1280x720 (flows.py:3229-3232, AO-C09), and first below the "
        "chart at 1100 px and narrower and in Expand (owner m3p1b F1); placement only",
    'body.pui.pui-collapsed #pui-cards > .pui-card.agent { grid-area: agent; }':
        "P1 (owner H1b): at 1101 px and wider the Agent card has its own area under the chart and is the widest card (flows.py:2980-2983); in one "
        "column and Expand it follows the Risk card (m3p1b F1); placement only",
    'body.pui.pui-collapsed #pui-cards > .pui-card.position { grid-area: position; }':
        "P1: the Position card follows the Risk card in the rail; placement only, its content and Details button are unchanged",
    'body.pui.pui-collapsed:not(.pui-chart-empty) .tv-chart-wrap { flex: 0 0 auto; height: clamp(420px, 62vh, 820px); }':
        "P1 (D-2): the fixed chart frame height, never under main's pinned compact empty state (the pui-chart-empty rules are untouched); it only sizes the frame",
    'body.pui.pui-collapsed .tv-quote > .tv-ba:has(> #tv-candle) { display: none; }':
        "P1: hides only the quote row's 1m candle label in the default layout, which AO's OHLCV legend replaces; no control, price or safety text is in it",
    '@media (max-width: 1100px) body.pui.pui-collapsed .tv-grid > .tv-center { order: -1; }':
        "P1 at 1100 px and narrower: the chart comes before the watchlist in the one-column layout (chart first); order only, nothing hidden or moved off screen",
    '@media (min-width: 1101px) body.pui.pui-collapsed #tab-trader .tv { grid-template-columns: minmax(0, 1fr) 360px; grid-template-rows: auto auto auto auto 1fr auto auto auto; grid-template-areas: "top top" "focus focus" "chart risk" "chart position" "chart ." "agent ." "bot bot" "dec dec"; }':
        "P1 at 1101 px and wider: chart column plus a 360 px rail (Risk first, then Position), the Agent card under the chart (H1b); layout only",
    '@media (min-width: 1101px) body.pui.pui-collapsed:not(.ao-wl-open) .tv-grid { grid-template-columns: minmax(0, 1fr); }':
        "P1 at 1101-1499 px: with the watchlist folded the chart takes the whole chart column; the Watchlist button brings the column back",
    '@media (min-width: 1101px) body.pui.pui-collapsed:not(.ao-wl-open) .tv-left { display: none; }':
        "P1 at 1101-1499 px: the watchlist column is folded behind AO's Watchlist button (design note section 2); it holds no order or safety control",
    '@media (min-width: 1500px) body.pui.pui-collapsed #tab-trader .tv { grid-template-columns: minmax(0, 1fr) 400px; }':
        "P1 at 1500 px and wider: the rail is 400 px wide (design note section 2); a column width only",
    '@media (min-width: 1500px) body.pui.pui-collapsed:not(.ao-wl-open) .tv-grid { grid-template-columns: 200px minmax(0, 1fr); }':
        "P1 at 1500 px and wider: the watchlist is a persistent 200 px column beside the chart (roadmap item 4); a column template only",
    '@media (min-width: 1500px) body.pui.pui-collapsed:not(.ao-wl-open) .tv-left { display: block; }':
        "P1 at 1500 px and wider: the watchlist column is always shown again (it is folded only at 1101-1499 px); it can only show content",
    'body.pui.pui-collapsed.ao-expanded #tab-trader .tv { grid-template-columns: minmax(0, 1fr); grid-template-rows: none; grid-template-areas: "top" "focus" "chart" "risk" "agent" "position" "bot" "dec"; }':
        "P1 Expand (owner D-6, m3p1b F1): one column, the chart full width at the same height, and the Risk card, then the Agent card, then Position "
        "below it; no card is hidden",
    'body.pui.pui-collapsed.ao-expanded .tv-grid { grid-template-columns: minmax(0, 1fr); }':
        "P1 Expand: the chart takes the whole width of its grid while the watchlist is hidden; layout only",
    'body.pui.pui-collapsed.ao-expanded .tv-left { display: none; }':
        "P1 Expand: hides only the watchlist column (no order or safety control is in it) until Expand ends with Esc or the button",
})


STORAGE_LINES_AO = {                                                                        # AO P1 (owner D-14, 2026-11-22): the only AO lines that may use storage
    "frontend/product_ui.js": {
        'try { return aoTimeframeModel(G.localStorage.getItem("pui.chart.timeframe")).tf; } catch (aoE) { return "1D"; }':
            "aoTfRead: reads the one chart timeframe key inside try/catch and passes it through the allowlist model; anything invalid or a storage "
            "error gives 1D, and nothing is written on a read",
        'try { G.localStorage.setItem("pui.chart.timeframe", aoTimeframeModel(aoTf).tf); } catch (aoE) { /* this page view keeps the choice */ }':
            "aoTfWrite: writes the user's chart timeframe choice, normalised by the same allowlist model, to the one key inside try/catch; a failed "
            "write keeps the choice for this page view only; nothing is sent to the server",
    },
}


ROUTE_RX = re.compile(r"/api/[A-Za-z0-9_\-/]*(\$\{[^}]*\})?[A-Za-z0-9_\-/]*")
CONCAT_RX = re.compile(r"""/api/[A-Za-z0-9_\-/]*["'`]\s*\+""")


def route_violations(routes):
    """The routes that are not a literal side-effect-free read (design section 3), or the one templated read with nothing after its template."""
    bad = []
    for route in routes:
        m = re.fullmatch(r"(/api/[A-Za-z0-9_\-/]*?)(\$\{[^}]*\})?([A-Za-z0-9_\-/]*)", route)
        if m and m.group(2):
            ok = m.group(1) in TEMPLATE_READS_AO and not m.group(3) and m.group(2).startswith("${encodeURIComponent(")   # QA-M01-05: an encoded segment
        else:
            ok = bool(m) and (m.group(1) + m.group(3)).rstrip("/") in ALLOWED_READS_AO
        if not ok:
            bad.append(route)
    return bad


def css_violations(css):
    """CSS that loads something from elsewhere, or hides, disables or shrinks a protected element (Emergency Stop, status bar, boot notice, the
    safety and bot panels)."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    bad = ["@import"] if "@import" in css else []
    bad += re.findall(r"url\(\s*['\"]?https?:[^)]*\)", css, re.I)
    return bad + [(sel.strip(), body.strip()) for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css) if PROTECTED_CSS.search(sel) and HIDING_CSS.search(body)]


def new_delegated_lines(rel, allowed=None):
    """AO's lines that add a delegated action (a click on a control, a state-changing module call, a subscription trigger), except declared ones."""
    allowed = ALLOWED_LINES_AO if allowed is None else allowed
    out = []
    for old, new in hunks(rel):
        extra = Counter(m.group(0) for m in DELEGATED.finditer("\n".join(new))) - Counter(m.group(0) for m in DELEGATED.finditer("\n".join(old)))
        if extra:
            out += [l.strip() for l in new if DELEGATED.search(l) and l not in old and l.strip() not in allowed]
            assert out or all(l.strip() in allowed for l in new if DELEGATED.search(l)), (rel, sorted(extra))
    return out


def lost_base_lines(rel, rx):
    """Final Review FR-8: main's lines of `rel` whose code (comments and string text blanked) matches rx and that AO's text no longer holds byte for
    byte (a multiset), except a line REPLACED_LINES_AO maps to an exact line AO's text holds. A poller interval, a throttle, a loader call or its
    arguments cannot change without a declaration, even when the change adds no new reference."""
    return lost_lines(at_base(rel), now_text(rel), rx, REPLACED_LINES_AO)


def lost_lines(base_src, now_src, rx, replaced):
    """The pure part of lost_base_lines (F07A calls it too). A line counts as kept only as live code: its exact text AND its code-only text (comments
    and string text blanked) both survive, so a copy inside a comment or a string never stands in for a changed live line (QA m2a2 LOW-2)."""
    pairs = lambda src: [(l.strip(), c.strip()) for l, c in zip(src.split("\n"), js_code_only(src).split("\n"))]  # noqa: E731
    now_pairs = pairs(now_src)
    have, live = Counter(now_pairs), Counter(l for l, c in now_pairs if c)
    wanted = Counter((l, c) for l, c in pairs(base_src) if rx.search(c))
    return sorted(l for l, c in (wanted - have).elements() if not (l in replaced and live[replaced[l][0]]))


TIMER_RX = re.compile(r"\bset(Interval|Timeout)\s*\(|requestAnimationFrame\s*\(")            # QA-m2a-07: a new timer must be declared


def member_rx(reach):
    """QA-m2a-03: a reaching function called through the module's own global (ProductUI.x, api.x), on code-only text."""
    return re.compile(r"\b(ProductUI|api)\s*\.\s*(" + "|".join(sorted(map(re.escape, reach - {"fetch"}), key=len, reverse=True)) + r")\b")


def bracket_rx(reach):
    """QA-m2a-03: a reaching function named as a bracket key (api["loadUnified"]), on raw text."""
    return re.compile(r"""\[\s*["'`](""" + "|".join(sorted(map(re.escape, reach - {"fetch"}), key=len, reverse=True)) + r""")["'`]\s*\]""")


# ---- QA-M01-01: which functions can reach a network read (a small JavaScript lexer: literal text blanked, code kept, offsets and newlines kept) ----
def _blank(out, a, b):
    for k in range(a, min(b, len(out))):
        if out[k] != "\n":
            out[k] = " "


REGEX_AFTER_WORD = {"return", "typeof", "case", "in", "of", "delete", "void", "new", "else", "do", "yield", "await"}


def _lex_code(src, i, out, nested):
    """Lex code from i; with nested=True stop after the "}" that closes a template's ${...}. Returns the index after the stop."""
    n, depth, prev, word = len(src), 0, "", ""
    while i < n:
        c = src[i]
        if src.startswith("//", i):
            j = src.find("\n", i)
            j = n if j < 0 else j
            _blank(out, i, j)
            i = j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            _blank(out, i, j)
            i = j
            continue
        if c in "'\"":
            j = i + 1
            while j < n and src[j] != c and src[j] != "\n":
                j += 2 if src[j] == "\\" else 1
            _blank(out, i + 1, j)
            i, prev, word = j + 1, "a", ""
            continue
        if c == "`":
            i, prev, word = _lex_template(src, i + 1, out), "a", ""
            continue
        if c == "/" and (prev == "" or prev in "(,=:[!&|?{};+-*%<>~^" or word in REGEX_AFTER_WORD):
            j, cls = i + 1, False
            while j < n and src[j] != "\n":
                if src[j] == "\\":
                    j += 2
                    continue
                if src[j] == "[":
                    cls = True
                elif src[j] == "]":
                    cls = False
                elif src[j] == "/" and not cls:
                    break
                j += 1
            _blank(out, i + 1, j)
            i = j + 1
            while i < n and src[i].isalpha():
                i += 1
            prev, word = "a", ""
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            if nested and depth == 0:
                return i + 1
            depth -= 1
        if c.isalnum() or c in "_$":
            j = i
            while j < n and (src[j].isalnum() or src[j] in "_$"):
                j += 1
            word, prev, i = src[i:j], "a", j
            continue
        if not c.isspace():
            prev, word = c, ""
        i += 1
    return i


def _lex_template(src, i, out):
    n = len(src)
    while i < n:
        if src[i] == "\\":
            _blank(out, i, i + 2)
            i += 2
            continue
        if src[i] == "`":
            return i + 1
        if src.startswith("${", i):
            i = _lex_code(src, i + 2, out, True)
            continue
        if src[i] != "\n":
            out[i] = " "
        i += 1
    return i


def js_code_only(src):
    out = list(src)
    _lex_code(src, 0, out, False)
    return "".join(out)


FUNC_RX = re.compile(r"\b(?:async\s+)?function\s*\*?\s*(?P<a>[A-Za-z_$][\w$]*)\s*\(|"
                     r"\b(?:const|let|var)\s+(?P<b>[A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?(?:function\b[^(]*\(|(?=\([^()]*\)\s*=>)|(?=[A-Za-z_$][\w$]*\s*=>))")


def _balanced(code, k, open_c, close_c):
    depth = 0
    for j in range(k, len(code)):
        if code[j] == open_c:
            depth += 1
        elif code[j] == close_c:
            depth -= 1
            if depth == 0:
                return j
    return len(code) - 1


def js_function_spans(code, full=False):
    """name -> list of (start, end) offsets of the body of every function declaration and function or arrow assignment, nested ones included
    (offsets into `code`, which the lexer keeps equal to the raw text's). full=True starts each span at the `function` / `const NAME` keyword, so
    the parameter list and its defaults are inside it (QA m2a4 LOW-1, Final Review m2a4 G-4)."""
    out = {}
    for m in FUNC_RX.finditer(code):
        name = m.group("a") or m.group("b")
        k = m.end()
        if m.group("a") or code[k - 1] == "(":                                                     # function NAME( / = function (
            close = _balanced(code, code.rfind("(", 0, k), "(", ")")
            brace = code.find("{", close)
            span = (brace, _balanced(code, brace, "{", "}") + 1) if brace >= 0 else (k, k)
        else:                                                                                      # an arrow: (params) => or x =>
            j = code.find("=>", k) + 2
            while j < len(code) and code[j] in " \t\r\n":
                j += 1
            if j < len(code) and code[j] == "{":
                span = (j, _balanced(code, j, "{", "}") + 1)
            else:
                depth, e = 0, j
                while e < len(code):
                    ch = code[e]
                    if ch in "([{":
                        depth += 1
                    elif ch in ")]}":
                        if depth == 0:
                            break
                        depth -= 1
                    elif depth == 0 and ch in ";\n,":
                        break
                    e += 1
                span = (j, e)
        out.setdefault(name, []).append((m.start(), span[1]) if full else span)
    return out


def top_level_consts(src):
    """Final Review m2a4 G-1, QA m2a4 LOW-2: name -> raw text of every `const` / `let` statement that is not inside a named function (the module's
    tables and texts: SYSTEM_CLS, CONFIRM, NAV, BANNER_TEXT, the J-04 texts ...), from the keyword to its `;` at bracket depth 0 (code-only text)."""
    code = js_code_only(src)
    inside = [s for spans in js_function_spans(code).values() for s in spans]
    out = {}
    for m in re.finditer(r"(?<![\w$.])(const|let)\s+([A-Za-z_$][\w$]*)\s*=", code):
        if any(a <= m.start() < b for a, b in inside):
            continue
        depth, k = 0, m.end()
        while k < len(code):
            ch = code[k]
            if ch in "([{":
                depth += 1
            elif ch in ")]}":
                depth -= 1
                if depth < 0:
                    break
            elif ch == ";" and depth == 0:
                k += 1
                break
            k += 1
        out.setdefault(m.group(2), []).append(src[m.start():k])
    return {n: sorted(v) for n, v in out.items()}


def js_functions(code):
    """name -> list of bodies (code-only text) of every function declaration and function or arrow assignment, nested ones included."""
    return {n: [code[a:b] for a, b in spans] for n, spans in js_function_spans(code).items()}


def changed_functions(base_src, now_src):
    """Final Review m2a3 G-8: the names whose raw bodies (strings and comments included) differ between main and AO, and main's names AO removed.
    Every function AO does not declare in EDITED_FUNCTIONS_AO keeps main's text byte for byte, so main's safety display, pollers, throttles and
    state writes cannot change without a declaration (this also covers QA m2a3 LOW-8, a dead copy of a changed line)."""
    def raw(src):
        return {n: sorted(src[a:b] for a, b in spans) for n, spans in js_function_spans(js_code_only(src), full=True).items()}
    b, n = raw(base_src), raw(now_src)
    return sorted({k for k in b if b[k] != n.get(k)})


def _references(code, rx):
    """Matches of rx in code-only text that are references, not object keys ({ go: x } and , tick: y name a property)."""
    for m in rx.finditer(code):
        before = code[:m.start()].rstrip()[-1:]
        after = code[m.end():].lstrip()[:2]
        if before in ("{", ",") and after[:1] == ":" and after[:2] != "::":
            continue
        yield m


def reaching_functions(js):
    """Every function name in `js` that can reach a network read: a body names fetch or getJson, or a uniquely named reaching function. A name
    defined more than once (local helpers such as several `get`) counts as reaching when one of its bodies reaches, but does not make its callers
    reach: which definition a call means is a matter of scope this check does not model."""
    code = js_code_only(js)
    funcs = js_functions(code)
    fn_starts = {m.start() for m in FUNC_RX.finditer(code) if m.group("b")}
    shadowing = {m.group(1) for m in re.finditer(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=(?![=>])", code) if m.start() not in fn_starts}
    unique = {n for n, bodies in funcs.items() if len(bodies) == 1 and n not in shadowing}    # a local variable of the same name can shadow it
    reach, propagate = {"fetch", "getJson"}, {"fetch", "getJson"}
    changed = True
    while changed:
        changed = False
        rx = re.compile(r"(?<![.\w$])(" + "|".join(sorted(map(re.escape, propagate), key=len, reverse=True)) + r")\b")
        for name, bodies in funcs.items():
            if name not in reach and any(next(_references(b, rx), None) is not None for b in bodies):
                reach.add(name)
                if name in unique:
                    propagate.add(name)
                changed = True
    return reach


def reach_rx(reach):
    return re.compile(r"(?<![.\w$])(" + "|".join(sorted(map(re.escape, reach), key=len, reverse=True)) + r")\b")


def new_lines_matching(rel, rx, allowed=None):
    """AO's lines that add a match of rx beyond the hunk's main lines, except declared exact lines (the DELEGATED rule, for any pattern)."""
    allowed = ALLOWED_LINES_AO if allowed is None else allowed
    out = []
    for old, new in hunks(rel):
        if extra_matches(old, new, rx):
            hit = [l.strip() for l in new if rx.search(l) and l not in old and l.strip() not in allowed]
            assert hit or all(l.strip() in allowed for l in new if rx.search(l)), (rel, extra_matches(old, new, rx))
            out += hit
    return out


def new_code_lines_matching(rel, rx):
    """As new_lines_matching, on code only (comments and string text blanked by the lexer, lines kept in place): AO's lines that add a reference
    to rx; each is reported by its real text, which is what ALLOWED_LINES_AO declares."""
    base_src, now_src = at_base(rel), now_text(rel)
    b_code, n_code, n_real = js_code_only(base_src).split("\n"), js_code_only(now_src).split("\n"), now_src.split("\n")
    refs = lambda lines: Counter(m.group(0) for l in lines for m in _references(l, rx))  # noqa: E731
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, b_code, n_code, autojunk=False).get_opcodes():
        if tag == "equal" or not (refs(n_code[j1:j2]) - refs(b_code[i1:i2])):
            continue
        old = set(b_code[i1:i2])
        out += [n_real[k].strip() for k in range(j1, j2)
                if next(_references(n_code[k], rx), None) is not None and n_code[k] not in old and n_real[k].strip() not in ALLOWED_LINES_AO]
    return out


def unsafe_field_writes(rel):
    """AO's lines that set a display field (.text, .label, .title, ...) from anything but one literal, number, esc() or num(), unless declared."""
    out = []
    for old, new in hunks(rel):
        for l in new:
            m = FIELD_WRITE.search(l)
            if m and l not in old and not SAFE_RHS.match(m.group("rhs").rstrip(";").strip()) and l.strip() not in FIELD_WRITES_AO:
                out.append(l.strip())
    return out


def css_rules(css):
    """(at-rule, selector, body) of every rule, whitespace normalised; at-rule is the enclosing @media / @supports condition, "" at the top level
    (QA-m2a-05: a declared rule is declared together with its condition, so moving it out of its @media block makes it undeclared)."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    norm = lambda s: re.sub(r"\s+", " ", s).strip()  # noqa: E731
    out = []
    for m in re.finditer(r"(@[^{};]+)\{((?:[^{}]*\{[^{}]*\})*[^{}]*)\}|([^{}@;]+)\{([^{}]*)\}", css):
        if m.group(1) is not None:
            out += [(norm(m.group(1)), norm(s), norm(b)) for s, b in re.findall(r"([^{}]+)\{([^{}]*)\}", m.group(2))]
        else:
            out.append(("", norm(m.group(3)), norm(m.group(4))))
    return out


def confirm_html_main(block):
    """M2b (AO-8, AC8.3): confirmHtml with exactly AO's accessible-name additions taken out (the comment line, aria-labelledby / aria-describedby and
    the two ids, and the string split they caused). The result must be main's function byte for byte, so the Stop's confirmation (its role, data-pui
    keys, buttons and texts) cannot change in any other way."""
    lines = [l for l in block.split("\n") if not re.fullmatch(r"\s*// Task AO M2b \(AO-8, AC8\.3\)[^\n]*", l)]   # QA m2b LOW-1: comment-only lines only
    b = "\n".join(lines).replace(' aria-labelledby="ao-c-${esc(key)}-t" aria-describedby="ao-c-${esc(key)}-d"', "", 1)
    b = b.replace(' id="ao-c-${esc(key)}-t"', "", 1).replace(' id="ao-c-${esc(key)}-d"', "", 1)
    return b.replace('aria-live="assertive">` +\n      `<b>', 'aria-live="assertive"><b>', 1)


def css_key(at_rule, sel, body):
    return f"{at_rule + ' ' if at_rule else ''}{sel} {{ {body} }}"


def css_allowlist_violations(css):
    """QA-M01-02: appended rules whose subject is not AO-owned and that are not declared exactly; overlays; extra hiding on shared Stop classes."""
    bad = []
    for at_rule, sel, body in css_rules(css):
        key = css_key(at_rule, sel, body)
        declared = key in ALLOWED_CSS_AO
        if not declared and not all(AO_SUBJECT_CSS.search(s.strip()) for s in sel.split(",")):
            bad.append(("subject is not AO-owned and the rule is not declared", key))
        if not declared and re.search(r"::?(before|after)", sel) and re.search(r"position\s*:\s*(fixed|absolute)", body, re.I):
            bad.append(("pseudo-element overlay", key))
        if not declared and (OVERLAY_CSS.search(body) or (re.search(r"position\s*:\s*absolute", body, re.I) and COVERING_CSS.search(body))):
            bad.append(("an overlay or a layer above the status bar (QA-m2a-04)", key))
        if not declared and (MOVING_CSS.search(body) or CSS_PUSH_EXTRA.search(body)):
            bad.append(("an offset, negative margin, transform or outsized box that could move or push the Stop (QA m2a2 LOW-5, L-8)", key))
        if (PROTECTED_CSS.search(sel) or SHARED_STOP_CSS.search(sel)) and (HIDING_CSS.search(body) or HIDING_CSS_EXTRA.search(body)):
            bad.append(("hides, moves or shrinks a protected or shared Stop class", key))
    return bad


def js_block(text, header):
    """The text of the brace-delimited block that starts at `header` (a function declaration or an object literal)."""
    i = text.index(header)
    j, depth = text.index("{", i), 0
    for k in range(j, len(text)):
        depth += {"{": 1, "}": -1}.get(text[k], 0)
        if depth == 0:
            return text[i:k + 1]
    raise AssertionError(header)


def defs(nodes):
    out = {}
    for n in nodes:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out[n.name] = ast.dump(n)
        elif isinstance(n, (ast.Assign, ast.AnnAssign)):
            for t in (n.targets if isinstance(n, ast.Assign) else [n.target]):
                for x in (t.elts if isinstance(t, ast.Tuple) else [t]):
                    if isinstance(x, ast.Name):
                        out["=" + x.id] = ast.dump(n)
    return out


REANCHOR_AO = ("tests/test_ex06_freeze.py", "tests/test_gate_freeze.py", "tests/test_history_store_freeze.py", "tests/test_history_store_hdr4b_freeze.py",
               "tests/test_i1_freeze.py", "tests/test_j04_freeze.py", "tests/test_lf1_freeze.py", "tests/test_m4a_freeze.py", "tests/test_mda_freeze.py",
               "tests/test_mdb_freeze.py", "tests/test_panel_freeze.py", "tests/test_recovery_freeze.py")   # AO r2: the AO tool's REANCHOR, byte-equal


def reanchored(text, own):
    """`text` (a freeze test at BASE_AO) with exactly the AO r2 design-7a edits applied; tests/test_ao_freeze.py F06A mirrors this body byte for byte."""
    def once(t, old, new):
        assert t.count(old) == 1, (own, old[:80])
        return t.replace(old, new)

    def once_rx(t, pattern, new):
        t, n = re.subn(pattern, new, t)
        assert n == 1, (own, pattern[:80], n)
        return t
    if "\nAO_MOVED = " in text:
        return text
    ret = '    return (ROOT / rel).read_text(encoding="utf-8").replace("\\r\\n", "\\n")\n'
    assert text.count("\ndef now_text(rel):\n") == 1 and text.count("\n\n\ndef now_text(rel):\n") == 1, own
    i = text.index("\n\n\ndef now_text(rel):\n") + 3
    j = text.index(ret, i) + len(ret)
    body = text[i:j].split("\n")[1:-2]                                               # the redirects between the def line and the final read
    assert len(body) % 2 == 0 and text[j:j + 2] == "\n\n", own
    for a, b in zip(body[::2], body[1::2]):                                          # every redirect already there stays before AO's, which is last
        assert re.fullmatch(r"    if rel in [A-Z0-9]+_MOVED:", a) and b.startswith("        return "), (own, a, b)
    if own == "tests/test_ex06_freeze.py":
        helper = ('def at_ao(rel):\n'
                  '    run = subprocess.run(["git", "show", f"{FL.BASE_AO}:{rel}"], cwd=ROOT, capture_output=True)\n'
                  '    assert run.returncode == 0, f"{rel} is not in {FL.BASE_AO} (fetch-depth 0 is required)"\n'
                  '    return run.stdout.decode("utf-8").replace("\\r\\n", "\\n")\n\n\n')
        read = "at_ao(rel)"
    elif "\ndef at(commit, rel):\n" in text:
        helper, read = "", "at(FL.BASE_AO, rel)"
    else:
        assert "\nimport test_recovery_freeze as TR\n" in text, own
        helper, read = "", "TR.at(FL.BASE_AO, rel)"
    moved = f'AO_MOVED = tuple(sorted(FL.EDITED_AO - {{"{own}"}}))   # Task AO r2 (design 7a): its edited files, read at BASE_AO (tests/test_ao_freeze.py F06A)\n\n\n'
    t = text[:i] + moved + helper + text[i:j - len(ret)] + f"    if rel in AO_MOVED:\n        return {read}\n" + text[j - len(ret):]
    if own == "tests/test_lf1_freeze.py":                                            # role 1, TOP's own: as LF1 r2 did for M4A's freeze test
        t = once(t, '    tracked = set(_git("diff", "--name-only", base).splitlines())\n'
                    '    untracked = set(_git("ls-files", "--others", "--exclude-standard").splitlines())\n'
                    '    return {p for p in tracked | untracked if p and not p.startswith(SCRATCH)}\n',
                 "    # Task AO r2 (design 7a): LF1's side is the fixed diff from base to BASE_AO; the working tree's change set belongs to tests/test_ao_freeze.py\n"
                 '    return set(_git("diff", "--name-only", base, FL.BASE_AO).split())\n')
        t = once(t, '"--diff-filter=D", FL.BASE_LF1).split()', '"--diff-filter=D", FL.BASE_LF1, FL.BASE_AO).split()')
        t = once(t, '    assert subprocess.run(["git", "diff", "--quiet", FL.BASE_LF1, "--", "md_eval"], cwd=ROOT).returncode == 0\n',
                 '    assert subprocess.run(["git", "diff", "--quiet", FL.BASE_AO, "--", "md_eval"], cwd=ROOT).returncode == 0   # Task AO r2: all of md_eval/ as LF1 committed it '
                 "(its two modules are tracked since then; the 18 older files equal BASE_LF1 above)\n")
        t = once(t, "        assert ledger[rel] == FL.sha(now_text(rel)) == FL.LEDGER[rel], rel\n",
                 "        assert ledger[rel] == FL.sha(now_text(rel)) == FL.ledger_at(FL.BASE_AO)[rel], rel   # Task AO r2 (design 7a): LF1's hashes against its texts, both at BASE_AO\n")
        t = once_rx(t, r"    assert ledger == FL\.LEDGER +# the live ledger as a whole \(M4A's F04M form, moved here\)\n",
                    "    assert ledger == FL.ledger_at(FL.BASE_AO)   # Task AO r2 (design 7a): the ledger as a whole at BASE_AO; the live one is tests/test_ao_freeze.py F05A's\n")
    if own == "tests/test_panel_freeze.py":                                          # AO re-hashes the files it edits: they keep the panel's hash at BASE_AO
        t = once(t, " and rel not in EXEC1_MOVED:\n", " and rel not in EXEC1_MOVED and rel not in AO_MOVED:\n")
    if own == "tests/test_i1_freeze.py":                                             # the live CI helper count also counts AO's one grouped test file
        t = once(t, ' | FL.NEW_LF1 if p.startswith("tests/test_")}) == len(h.discovered())', ' | FL.NEW_LF1 | FL.NEW_AO if p.startswith("tests/test_")}) == len(h.discovered())')
        t = once(t, ", + M4A's two, + LF1's three\n", ", + M4A's two, + LF1's three, + AO's one\n")
    if own == "tests/test_mda_freeze.py":                                            # frontend/ as AO found it; the other paths stay live
        t = once_rx(t, r'"config\.py", "api", "frontend",\n( +)"data"\], cwd=ROOT\)\.returncode == 0\n',
                    '"config.py", "api",\n\\1"data"], cwd=ROOT).returncode == 0\n'
                    '    assert subprocess.run(["git", "diff", "--quiet", FL.BASE_MDA, FL.BASE_AO, "--", "frontend"], cwd=ROOT).returncode == 0   '
                    "# Task AO r2 (design 7a): frontend/ as AO found it; AO's own delta is tests/test_ao_freeze.py F01A's\n"
                    '    assert set(_git("diff", "--name-only", FL.BASE_AO, "--", "frontend").split()) <= FL.NEW_AO | FL.EDITED_AO   '
                    "# ... and since then only AO's declared files (live)\n")
    return t


def test_F01A_the_change_set_is_exactly_the_declared_files_and_no_backend_safety_or_security_file_changes():
    assert FL.BASE_AO == "b6917dea3ba79e7b6e7ac56775cf368e7e9dfe14" and subprocess.run(["git", "cat-file", "-e", f"{FL.BASE_AO}^{{commit}}"], cwd=ROOT).returncode == 0
    changed = changed_files(FL.BASE_AO)
    assert changed == FL.NEW_AO | FL.EDITED_AO, {"unexpected": sorted(changed - FL.NEW_AO - FL.EDITED_AO), "missing": sorted((FL.NEW_AO | FL.EDITED_AO) - changed)}
    in_base = set(_git("ls-tree", "-r", "--name-only", FL.BASE_AO).split())
    assert {p for p in changed if p not in in_base} == FL.NEW_AO and {p for p in changed if p in in_base} == FL.EDITED_AO
    assert not FL.NEW_AO & FL.EDITED_AO
    assert not _git("diff", "--name-only", "--diff-filter=D", FL.BASE_AO, FL.BASE_EC1).split()
    production = {p for p in FL.EDITED_AO if not p.startswith(("tests/", ".github/"))}
    assert production == set(FL.SEMANTIC_AO) and production <= PROD_ALLOWED_AO, sorted(production ^ set(FL.SEMANTIC_AO))
    assert all(isinstance(v, str) and len(v) > 60 for v in FL.SEMANTIC_AO.values())
    for p in FL.NEW_AO:
        assert p in DOCS_AO or NEW_PROD_PATTERN.match(p) or NEW_TEST_PATTERN.match(p), p
    assert DOCS_AO <= FL.NEW_AO and "tests/test_ao_freeze.py" in FL.NEW_AO
    assert not {p for p in FL.EDITED_AO if p.startswith("tests/") and not p.endswith((".py", ".cjs"))}   # no test data file (goldens, fixtures) is edited
    assert not {p for p in changed if p.startswith(FORBIDDEN_PREFIX_AO)}, sorted(p for p in changed if p.startswith(FORBIDDEN_PREFIX_AO))
    for rel in UNTOUCHED_AO:
        assert rel not in changed and now_text(rel) == at_base(rel), rel
    groups, base_groups = json.loads(now_text(".github/ci/pytest_groups.json"))["groups"], json.loads(at_base(".github/ci/pytest_groups.json"))["groups"]
    assert {g: v for g, v in groups.items() if g != "core"} == {g: v for g, v in base_groups.items() if g != "core"}
    ao_py = sorted(p.split("/")[-1] for p in FL.NEW_AO if p.startswith("tests/test_ao_") and p.endswith(".py"))
    i = base_groups["core"]["files"].index("test_recovery_freeze.py") + 1
    assert sorted(groups["core"]["files"][i:i + len(ao_py)]) == ao_py
    assert groups["core"] == {**base_groups["core"], "files": base_groups["core"]["files"][:i] + groups["core"]["files"][i:i + len(ao_py)] + base_groups["core"]["files"][i:]}
    assert FL.ledger_at(FL.BASE_EC1)[".github/ci/pytest_groups.json"] == FL.sha(now_text(".github/ci/pytest_groups.json"))   # HDR-1 EC-1 (design 7a): AO's hash against its text, both at BASE_EC1


def test_F02A_display_only_no_write_delegated_action_socket_or_advice_in_added_lines_and_only_side_effect_free_reads():
    assert all(len(v) > 60 for d in (ALLOWED_LINES_AO, FIELD_WRITES_AO, ALLOWED_CSS_AO) for v in d.values())
    scripts = sorted(p for p in FL.NEW_AO | FL.EDITED_AO if p.startswith(("frontend/", "browser_tests/")))
    reach_all = reaching_functions(now_text("frontend/product_ui.js")) | reaching_functions(at_base("frontend/product_ui.js"))   # for the flows' reader rule too
    problems = []                                                                                 # every undeclared line of every script, reported at once
    for rel in scripts:
        if rel.endswith(".js"):
            # every rule runs and every hit is collected, so one failing run names every undeclared line at once (M2b)
            report = lambda name, hits: problems.extend(f"{rel} [{name}] {h}" for h in hits)  # noqa: E731
            for name, rx in (("BANNED_ADDED", BANNED_ADDED), ("BANNED_WORDS", BANNED_WORDS), ("PROTO_RELATIVE", PROTO_RELATIVE)):
                report(name, new_matches(rel, rx))
            report("SCRIPT_BAN_PANEL", new_matches_except(rel, SCRIPT_BAN_PANEL, STORAGE_LINES_AO.get(rel, {})))   # AO P1 (owner D-14): only the declared timeframe lines may store
            report("DELEGATED", new_delegated_lines(rel))
            report("DELEGATED_EXTRA", new_lines_matching(rel, DELEGATED_EXTRA))                     # QA-M01-04
            report("FIELD_WRITE", unsafe_field_writes(rel))                                         # QA-M01 section C
            report("CONCAT", new_matches(rel, CONCAT_RX))                                           # no route built by concatenation
            report("ROUTE", route_violations(new_matches(rel, ROUTE_RX)))
            report("TIMER", new_lines_matching(rel, TIMER_RX))                                      # QA-m2a-07: no undeclared timer
            report("HIDE_JS", new_lines_matching(rel, HIDE_JS))                                     # L-4: nothing hidden, disabled or removed from script
            for name, rx in (("DOM_WRITE", DOM_WRITE), ("AO_ELEM_ALIAS", AO_ELEM_ALIAS)):          # Final Review m2a3 G-2, QA m2a3 LOW-5, QA m2a4 LOW-3 (raw)
                report(name, new_lines_matching(rel, rx))
            if rel in FL.EDITED_AO:                                                                  # G-1, G-3 to G-5, QA LOW-2 and -7, on code only
                rebind = rebind_rx(js_function_spans(js_code_only(at_base(rel))))                   # QA m2a4 LOW-1, FR m2a4 G-4, m2a5 L-5: no rebinding
                for name, rx in (("SHELL_STATE_WRITE", SHELL_STATE_WRITE), ("EVENT_JS", EVENT_JS), ("ALIAS_JS", ALIAS_JS), ("TIMER_ALIAS_JS", TIMER_ALIAS_JS),
                                 ("RELOAD_JS", RELOAD_JS), ("MODULE_REF2", MODULE_REF2), ("REBIND", rebind), ("MODULE_REF", MODULE_REF),
                                 ("MODULE_ARG", MODULE_ARG), ("STATEFUL_CALL", stateful_calls_rx(at_base(rel))), ("TOP_MUTATION", top_mutation_rx(at_base(rel)))):
                    report(name, new_code_lines_matching(rel, rx))
                report("LOST_BASE_TIMING", lost_base_lines(rel, TIMING_RX))                         # FR-8: main's timers, intervals and throttles stay
                for sink in (r"\.innerHTML\s*\+?=", r"\bouterHTML\b"):                               # QA m2a2 LOW-6: no new HTML sink
                    if len(re.findall(sink, js_code_only(now_text(rel)))) != len(re.findall(sink, js_code_only(at_base(rel)))):
                        problems.append(f"{rel} [SINK] count of {sink} differs from main")
        elif rel.endswith(".css"):
            assert rel == "frontend/product_ui.css" and now_text(rel).startswith(at_base(rel)), rel   # AO's CSS is appended, nothing above it changes
            appended = now_text(rel)[len(at_base(rel)):]
            problems.extend(f"{rel} [CSS] {v}" for v in css_violations(appended))
            problems.extend(f"{rel} [CSS_ALLOWLIST] {v}" for v in css_allowlist_violations(appended))      # QA-M01-02
            assert not PROTO_RELATIVE.search(appended), rel                                                    # QA-M01-05
            keys = {css_key(a, s, b) for a, s, b in css_rules(appended)}
            assert set(ALLOWED_CSS_AO) <= keys, sorted(set(ALLOWED_CSS_AO) - keys)                             # no stale declaration
        elif rel.endswith(".py"):                                                                    # FR-10: the flows' own lines, JavaScript they run included
            for name, rx in (("BANNED_ADDED", BANNED_ADDED), ("MODULE_CALL_PY", MODULE_CALL_PY), ("SCRIPT_BAN_PANEL", SCRIPT_BAN_PANEL), ("PY_EXTRA", PY_EXTRA),
                             ("PY_PRESS", PY_PRESS), ("PY_STOP_SEL", PY_STOP_SEL), ("READER", member_rx(reach_all))):   # + QA m2a4 LOW-9, FR G-6
                problems.extend(f"{rel} [{name}] {h}" for h in new_lines_matching(rel, rx, FLOW_LINES_AO))
            problems.extend(f"{rel} [DELEGATED] {h}" for h in new_delegated_lines(rel, FLOW_LINES_AO))
            if rel == "browser_tests/flows.py":                                                       # Final Review m2a2 L-7: exactly the import and the FLOWS entry
                undone = re.sub(r"^from browser_tests\.ao_terminal_flows import ao_terminal_layout, ao_terminal_keyboard, ao_chart_timeframes, ao_portfolio_center[ \t]*(#[^\n]*)?\n", "", now_text(rel), count=1, flags=re.M)   # QA LOW-4; AO P1 adds ao_chart_timeframes, AO P2 ao_portfolio_center
                assert undone.replace(" risk_controls, ao_terminal_layout, ao_terminal_keyboard, ao_chart_timeframes, ao_portfolio_center, paper_bot,", " risk_controls, paper_bot,", 1) == at_base(rel), rel
        else:
            raise AssertionError(f"AO edits no other kind of frontend file: {rel}")
    assert not problems, "UNDECLARED LINES:\n" + "\n".join(problems)
    assert set(STORAGE_LINES_AO) <= {"frontend/product_ui.js"} and all(len(v) > 60 for d in STORAGE_LINES_AO.values() for v in d.values())
    for rel, lines in STORAGE_LINES_AO.items():                                                  # AO P1 (D-14): each declared line exactly once, one key, try / catch
        stripped = [l.strip() for l in now_text(rel).split("\n")]
        for line in lines:
            assert stripped.count(line) == 1 and line.startswith("try { ") and "} catch (aoE) { " in line and line.count('"pui.chart.timeframe"') == 1, line
        storage = re.compile(r"localStorage|sessionStorage|indexedDB", re.I)                         # SCRIPT_BAN_PANEL's storage tokens only
        net_new = [x for old, new in hunks(rel) for x in extra_matches(old, new, storage)]           # per hunk, beyond main's own lines (main's pui.details keeps its two)
        assert len(net_new) == sum(len(storage.findall(l)) for l in lines) == len(lines), (rel, net_new)   # no other storage use
    for rel in FL.SEMANTIC_AO:
        assert FL.pre_ao(rel, now_text(rel)) == at_base(rel) and now_text(rel) != at_base(rel), rel
    if "frontend/product_ui.js" in FL.EDITED_AO:
        now, base = now_text("frontend/product_ui.js"), at_base("frontend/product_ui.js")
        assert len(re.findall(r"\bfetch\(", now)) == len(re.findall(r"\bfetch\(", base)) == 1
        assert len(re.findall(r"\bfetch\b", js_code_only(now))) == len(re.findall(r"\bfetch\b", js_code_only(base)))   # FR-9: no fetch taken as a value
        for token in ('method: "POST"', "runAutoAction(", ".click(", "clickLegacy("):
            assert now.count(token) == base.count(token), token
        for header in ("function onAction(e) {", "function clickLegacy(kind, times) {", "const LEGACY = {"):
            assert js_block(now, header) == js_block(base, header), header                         # the shell's only paths to the legacy controls
        clicks = lambda t: sorted(l.strip() for l in t.split("\n") if ".click(" in l)            # noqa: E731
        assert clicks(now) == clicks(base)                                                        # every click line is main's, byte for byte
        reach = reaching_functions(now) | reaching_functions(base)                                # QA-M01-01: every function that can reach a read
        assert KNOWN_READERS <= reach, sorted(KNOWN_READERS - reach)                              # the lexer still sees the shell's loaders
        reads = new_code_lines_matching("frontend/product_ui.js", reach_rx(reach))
        assert not reads, "UNDECLARED READ PATH LINES:\n" + "\n".join(reads)                    # AO P1: every line at once (was reads[:6])
        lost = lost_base_lines("frontend/product_ui.js", reach_rx(reach))                         # FR-8: main's loader calls keep their arguments
        assert not lost, lost[:6]
        member, bracket = member_rx(reach), bracket_rx(reach)                                    # QA-m2a-03: the module's own exports, through its global
        stop_lines = lambda t: sorted(l.strip() for l in t.split("\n") if "<button" in l and re.search(r"pui-bar-stop|data-pui=\\?[\"']stop", l))  # noqa: E731
        assert stop_lines(now) == stop_lines(base) and stop_lines(now)                           # L-4: the Stop buttons' templates are main's, byte for byte
        assert confirm_html_main(js_block(now, "function confirmHtml(kind, id) {")) == js_block(base, "function confirmHtml(kind, id) {")   # and so is the confirmation (M2b names only)
        assert sum(1 for l in now.split("\n") if l.lstrip().startswith("auto + stop + ")) == 1     # G-8: the bar always renders the Stop after AUTO
        rc = js_block(now, "function aoRiskNotLoaded(")                                          # QA m2a3 LOW-2: the declared alias is only read
        assert not re.search(r"aoRc\s*\.\s*(?!state\b|status\b)|aoRc\.state[\w$.\[\]]*\s*=(?!=)|aoRc\.status\s*\(", rc), rc
        for rel in (r for r in scripts if r.endswith(".js")):
            hits = (new_code_lines_matching(rel, member) if rel in FL.EDITED_AO else []) + new_matches(rel, bracket)
            assert not hits, (rel, hits[:4])
        occurrences = lambda line: sum(1 for r in scripts for l in now_text(r).split("\n") if l.strip() == line)  # noqa: E731
        for line in list(ALLOWED_LINES_AO) + list(FIELD_WRITES_AO) + [v[0] for v in REPLACED_LINES_AO.values()]:
            assert occurrences(line) == REPEATED_ALLOWED_AO.get(line, 1), (occurrences(line), line[:80])   # L-6: each declared line exists exactly once
        for line in FLOW_LINES_AO:
            assert occurrences(line) == FLOW_REPEATS_AO.get(line, 1), (occurrences(line), line[:80])
        assert all(len(v) > 60 for v in FLOW_LINES_AO.values()) and all(len(v[1]) > 60 for v in REPLACED_LINES_AO.values())
        assert all(any(l.strip() == k for l in base.split("\n")) for k in REPLACED_LINES_AO)      # each replaced line is main's
    for rel in sorted(p for p in FL.EDITED_AO if p.startswith("frontend/") and p.endswith(".js")):   # G-8, QA m2a3 LOW-9: main's functions stay main's
        changed = {f"{rel}::{n}" for n in changed_functions(at_base(rel), now_text(rel))}
        declared = {k for k in EDITED_FUNCTIONS_AO if k.startswith(rel + "::")}
        assert changed == declared, "UNDECLARED " + " | ".join(sorted(changed - declared)) + " ;; STALE " + " | ".join(sorted(declared - changed))
        b_c, n_c = top_level_consts(at_base(rel)), top_level_consts(now_text(rel))                    # Final Review m2a4 G-1, QA m2a4 LOW-2: module tables and texts
        changed_c = {f"{rel}::{k}" for k in b_c if b_c[k] != n_c.get(k)}
        declared_c = {k for k in EDITED_CONSTS_AO if k.startswith(rel + "::")}
        assert changed_c == declared_c, "UNDECLARED " + " | ".join(sorted(changed_c - declared_c)) + " ;; STALE " + " | ".join(sorted(declared_c - changed_c))
    assert all(len(v) > 40 for v in EDITED_CONSTS_AO.values())
    pui = now_text("frontend/product_ui.js").split("\n")                                         # Final Review m2a4 G-5: the Risk card's Stop / Clear button template
    assert RISK_BUTTON_LINE_AO and sum(1 for l in pui if l.strip() == RISK_BUTTON_LINE_AO) == 1
    assert [l.strip() for l in pui if 'data-pui="${esc(r.action)}"' in l] == [RISK_BUTTON_LINE_AO]
    assert all(len(v) > 40 for v in EDITED_FUNCTIONS_AO.values())
    if "frontend/trader_view.js" in FL.EDITED_AO:
        assert now_text("frontend/trader_view.js").count("ws.send(") == at_base("frontend/trader_view.js").count("ws.send(") == 1
    if "frontend/trader_render.js" in FL.EDITED_AO:
        assert "fetch(" not in now_text("frontend/trader_render.js") and "WebSocket" not in now_text("frontend/trader_render.js")


def test_F03A_xss01_raw_interpolation_list_is_unchanged():
    assert now_text("tests/frontend/xss01_raw_interpolations.json") == at_base("tests/frontend/xss01_raw_interpolations.json")


def test_F04A_every_changed_older_test_definition_is_declared_and_every_bookkeeping_edit_is_undone_exactly():
    actual = set()
    for rel in sorted(p for p in FL.EDITED_AO if p.startswith("tests/") and p.endswith(".py") and p != "tests/freeze_ledger.py"):
        b, n = defs(ast.parse(at_base(rel)).body), defs(ast.parse(now_text(rel)).body)
        assert set(b) <= set(n), (rel, sorted(set(b) - set(n)))
        actual |= {f"{rel}::{k}" for k in set(n) if b.get(k) != n[k]}
    actual |= {f"{rel}::*" for rel in FL.EDITED_AO if rel.startswith("tests/frontend/") and rel.endswith(".cjs")}
    declared = set(FL.SEMANTIC_TESTS_AO)
    assert actual == declared, {"undeclared": sorted(actual - declared), "declared_but_unchanged": sorted(declared - actual)}
    assert all(re.match(r"^AO-[A-Z]\d\d ", v) and len(v) > 60 for v in FL.SEMANTIC_TESTS_AO.values())
    reanchor = set(REANCHOR_AO)                                                                   # AO r2: the AO tool's REANCHOR
    assert all(v.startswith("AO-R") == (k.split("::")[0] in reanchor) for k, v in FL.SEMANTIC_TESTS_AO.items())
    edited_tests = {p for p in FL.EDITED_AO if p.startswith("tests/") and p.endswith((".py", ".cjs"))} - {"tests/freeze_ledger.py"}
    assert set(FL.UNDO_AO) == edited_tests
    for rel in sorted(FL.UNDO_AO):
        assert FL.undo_ao(rel, now_text(rel)) == at_base(rel), rel                               # now -> 96d3a766, byte for byte
        for old, new in FL.UNDO_AO[rel]:
            assert now_text(rel).count(new) == 1 and at_base(rel).count(old) >= 1, (rel, new[:80])
    FL.UNDO_AO["tests/_probe.py"] = [("y = 2\n", "y = 3\n")]
    try:
        assert FL.undo_ao("tests/_probe.py", "x = 1\ny = 3\n") == "x = 1\ny = 2\n" and FL.undo_ao("tests/other.py", "z\r\n") == "z\n"
        assert FL.pre_ao("frontend/not_declared.js", "x") == "x"
    finally:
        del FL.UNDO_AO["tests/_probe.py"]


def test_F05A_the_ledger_changes_only_its_declarations_its_two_helpers_and_the_rehashed_entries():
    main_fl, fl = at_base("tests/freeze_ledger.py"), now_text("tests/freeze_ledger.py")
    for a in ("\nLEDGER = {\n", "\nBASE_LF1 = ", "\nBASE_AO = ", "\n\ndef unchanged(", "\n\n\ndef undo_lf1(", "\n\ndef pre_ao(", "\n\ndef undo_ao(",
              "\n\nTask AO, the trading terminal UI upgrade (", " + NEW_LF1 + NEW_AO plus this ledger."):
        assert fl.count(a) == 1, a
    led = lambda t: t[t.index("\nLEDGER = {\n") + 1:t.index("}\n", t.index("\nLEDGER = {\n")) + 2]  # noqa: E731
    main_ledger, ledger = ast.literal_eval(led(main_fl)[len("LEDGER = "):]), ast.literal_eval(led(fl)[len("LEDGER = "):])
    region = ast.parse(fl[fl.index("BASE_AO = "):fl.index("\nLEDGER = {\n") + 1]).body
    assert [ast.unparse(t) for n in region for t in (n.targets if isinstance(n, ast.Assign) else [n.target])] == [
        "BASE_AO", "NEW_AO", "EDITED_AO", "SEMANTIC_AO", "INSTRUMENTATION_AO", "NEW_LEDGER_AO", "UNDO_AO", "SEMANTIC_TESTS_AO"]
    assert FL.INSTRUMENTATION_AO == {}
    assert set(ledger) - set(main_ledger) == FL.NEW_LEDGER_AO and set(main_ledger) <= set(ledger)
    for rel in sorted(FL.NEW_LEDGER_AO):
        assert FL.base_text(rel) == at_base(rel) != now_text(rel), rel                               # unchanged from BASE_68 to main and edited here
    rehashed = {k for k in main_ledger if main_ledger[k] != ledger[k]}
    assert rehashed == {k for k in main_ledger if k in FL.EDITED_AO}, sorted(rehashed ^ {k for k in main_ledger if k in FL.EDITED_AO})
    for rel in rehashed | FL.NEW_LEDGER_AO:
        assert ledger[rel] == FL.sha(at(FL.BASE_T1, rel) if rel == "frontend/product_ui.js" else now_text(rel)) == FL.ledger_at(FL.BASE_EC1)[rel], rel   # HDR-1 EC-1 (design 7a): AO's hashes against its texts, both at BASE_EC1
    start = fl.index("\n\nTask AO, the trading terminal UI upgrade (") + 1
    rebuilt = fl.replace(fl[start:fl.index('"""', start)], "", 1)
    rebuilt = rebuilt.replace(rebuilt[rebuilt.index("BASE_AO = "):rebuilt.index("\nLEDGER = {\n") + 1], "", 1)
    rebuilt = rebuilt.replace(rebuilt[rebuilt.index("\n\ndef pre_ao("):rebuilt.index("\n\ndef unchanged(")], "", 1)
    rebuilt = rebuilt.replace(led(rebuilt), led(main_fl), 1).replace(" + NEW_LF1 + NEW_AO plus this ledger.", " + NEW_LF1 plus this ledger.", 1)
    assert rebuilt == main_fl                                                                     # the paragraph, the declarations, two helpers and the ledger
    for rel in FL.LEDGER:
        assert FL.view(rel, FL.now_text(rel)) == FL.base_text(rel), rel                           # every registered file still reads as main (BASE_68) to older freeze tests


def test_F06A_design_7a_the_four_newest_freeze_tests_differ_from_base_ao_only_by_the_re_anchor():
    assert subprocess.run(["git", "merge-base", "--is-ancestor", FL.BASE_AO, "HEAD"], cwd=ROOT).returncode == 0
    assert subprocess.run(["git", "merge-base", "--is-ancestor", FL.BASE_REC, FL.BASE_AO], cwd=ROOT).returncode == 0
    assert _git("rev-parse", f"{FL.BASE_AO}^{{tree}}").strip() == REVIEWED_BASE_TREE
    top = set(_git("diff", "--name-only", FL.BASE_LF1, FL.BASE_AO).split())
    assert top == FL.NEW_LF1 | FL.EDITED_LF1, sorted(top ^ (FL.NEW_LF1 | FL.EDITED_LF1))           # AO r2: LF1 r2 as committed (READY b6917dea, its reviewed tree), the stage below AO
    import test_gate_freeze as TG
    import test_j04_freeze as TJ
    import test_panel_freeze as TPF
    import test_recovery_freeze as TR
    for own in REANCHOR_AO:                                                                       # AO r2: every redirecting freeze test and TOP's own
        mod = __import__(own.split("/")[-1][:-3])
        assert now_text(own) == reanchored(at_base(own), own), own                                # exactly the re-anchor, nothing else
        assert set(mod.AO_MOVED) == FL.EDITED_AO - {own} and len(mod.AO_MOVED) == len(set(mod.AO_MOVED)), own
    for rel in ("tests/test_xss01_freeze.py", "tests/test_xss01_csp.py", "tests/frontend/xss01_app_js.test.cjs", "tests/test_stop_latch_read.py",
                "tests/frontend/stop_priority.test.cjs", "tests/test_stop_order_gate.py", "tests/frontend/stop_gate_copy.test.cjs",
                "tests/test_ex06_local_gate.py", "tests/frontend/ex06_local_intent.test.cjs"):
        assert now_text(rel) == at_base(rel), rel                                                 # XSS-01's, J-04's, the gate's and EX-06's live security pins are not edited


def test_F07A_positive_controls_each_display_only_guard_catches_what_it_is_for():
    caught = lambda new, old=(): [x for rx in (BANNED_ADDED, SCRIPT_BAN_PANEL, BANNED_WORDS, DELEGATED) for x in extra_matches(list(old), list(new), rx)]  # noqa: E731
    for line in ('document.addEventListener("keydown", (e) => { if (e.key === "Escape") { const b = q(\'[data-pui="clear-confirm"]\'); if (b) b.click(); } });',
                 'aoBtn.dispatchEvent(new MouseEvent("click"));', 'clickLegacy("auto-on", 2);', "setInterval(() => RiskControls.refresh(), 5000);",
                 "PaperBot.enable();", "TraderView.switchTo(sym);", "q('#tv-bot [data-bot=\"enable\"]');", 'runAutoAction("on");', "form.requestSubmit();"):
        assert caught([line]), line                                                               # a delegated action (review QA-M0-01)
    for line in ('fetch("https://example.com/x")', "navigator.sendBeacon(u, d)", "localStorage.getItem(k)", 'const u = "/v2/orders";', "new WebSocket(u)",
                 "const t = `We recommend this`;", "retryLater()", "submitOrder(x)", "location.assign(u)", 'el.insertAdjacentHTML("beforeend", h)',
                 'fetch(u, { method: "POST" })', "python -m execution.recovery apply", "const c = claude;"):
        assert caught([line]), line                                                               # network, storage, hosts, sinks, words (QA-M0-03, QA-M0-09)
    assert not caught(["<div>Robinhood · 2 bot-managed · 1 bot entry in progress</div>"], ["<div>Robinhood · 2 bot-managed</div>"])   # an existing word is not new
    # AO P1 (D-14): the storage exemption admits exactly the declared lines; any other storage use, or an edited copy of a declared line, is caught
    exempt = STORAGE_LINES_AO["frontend/product_ui.js"]
    keep = lambda new: [l for l in new if l.strip() not in exempt]                              # noqa: E731 - new_matches_except's filter
    assert all(extra_matches([], [ln], SCRIPT_BAN_PANEL) for ln in exempt)                        # positive: without the exemption each line is caught
    assert not extra_matches([], keep(["    " + ln for ln in exempt]), SCRIPT_BAN_PANEL)          # the exact lines, indented as in the file, pass
    for line in ('try { G.localStorage.setItem("pui.chart.other", "x"); } catch (aoE) { }', "G.sessionStorage.getItem(k)",
                 'try { return aoTimeframeModel(G.localStorage.getItem("pui.chart.timeframe ")).tf; } catch (aoE) { return "1D"; }',
                 'try { G.localStorage.setItem("pui.chart.timeframe", aoTf); } catch (aoE) { /* this page view keeps the choice */ }'):
        assert extra_matches([], keep([line]), SCRIPT_BAN_PANEL), line                           # negative: not declared, so still caught
    assert caught(["b.click(); b.click();"], ["b.click();"])                                     # a second click inside an edited line is new
    assert route_violations(["/api/execution/status", "/api/execution-safety", "/api/terminal/state/", "/api/${p}", "/api/terminal/candles/${s}/explain",
                             "/api/proposals/AAPL", "/api/unified-portfolio"]) == ["/api/execution/status", "/api/execution-safety", "/api/terminal/state/",
                                                                                    "/api/${p}", "/api/terminal/candles/${s}/explain", "/api/proposals/AAPL", "/api/unified-portfolio"]
    assert route_violations(["/api/setups/events", "/api/terminal/candles/${encodeURIComponent(s)}", "/api/decision-flow/explain", "/api/execution/intents"]) == []
    assert route_violations(["/api/terminal/candles/${s}"]) == ["/api/terminal/candles/${s}"]                       # an unencoded segment (QA-M01-05)
    # QA-M01-01: a new call to anything that can reach a read is caught, an object key or another module's member is not
    js = ("function getJson(u) { return fetch(u); }\nasync function loadTerminal(s) { await getJson(`/api/terminal/symbols`); }\n"
          "function go(sec) { loadTerminal(sec); }\nconst tick = () => go('x');\nfunction label() { return 'x'; }\n")
    reach = reaching_functions(js)
    assert {"getJson", "loadTerminal", "go", "tick"} <= reach and "label" not in reach, sorted(reach)
    rx = reach_rx(reach)
    for line in ("loadTerminal(sym);", "if (window.PaperBot) go(s);", "const f = loadTerminal;", "getJson(u)", "tick();"):
        assert rx.search(line), line
    assert not any(next(_references(js_code_only(t), rx), None) for t in ("{ go: 1 }", "x.go(1)", "// go(1)", "'go(1)'"))
    # QA-M01-02: CSS outside an ao- subject, overlays and hiding on shared Stop classes are refused unless declared exactly
    for css in (".pui-seg.bad{display:none}", "@media (max-width:600px){.pui-seg{display:none}}", ".tv-safe-btn.danger{visibility:hidden}",
                "button[title^=Emergency]{display:none}", ".pui-bar-stop{position:absolute;left:-9999px}", ".pui-bar-stop{opacity:.01}",
                ".pui-status{visibility:collapse}", ".pui-bar-stop{color:transparent;background:transparent;border:0}",
                ".pui-cards::after{content:'';position:fixed;inset:0;z-index:99999}", "* { display: none }", "div { opacity: 0.2 }"):
        assert css_allowlist_violations(css), css
    for css in (".ao-feed { color: #9aa; }", ".pui-cards .ao-why { margin-left: 4px; }", "[data-ao-bar] { font-weight: 600 }",
                "@media (min-width: 1920px) { .ao-wide { max-width: 1800px; } }", ".pui-status { position: sticky; top: 0; z-index: 30; }"):
        assert not css_allowlist_violations(css), css
    # QA-M01-04 and -05: the legacy map and tab opener; //host URLs
    assert DELEGATED_EXTRA.search("const b = q(LEGACY.resume);") and DELEGATED_EXTRA.search("openLegacy(tab);") and DELEGATED_EXTRA.search("legacyTab(x)")
    assert not DELEGATED_EXTRA.search("aoLegacyNote()") and not DELEGATED_EXTRA.search("x.LEGACY")
    assert PROTO_RELATIVE.search('getJson("//news.example.com/x")') and PROTO_RELATIVE.search("url(//t.example.com/p.png)")
    assert not PROTO_RELATIVE.search('getJson("/api/setups")') and not PROTO_RELATIVE.search("// a comment line")
    # QA-M01 section C: a display field set from a computed value must be declared
    for line, safe in (('aoAttempts.label = "Send attempts";', True), ("x.text = esc(y);", True), ("x.value = 3;", True),
                       ("aoX.text = `${s} order intents`;", False), ("x.html = r.headline;", False), ("x.title = y ? 'a' : 'b';", False)):
        m = FIELD_WRITE.search(line)
        assert m and bool(SAFE_RHS.match(m.group("rhs").rstrip(";").strip())) == safe, line
    assert CONCAT_RX.search('fetch("/api/" + path)') and CONCAT_RX.search("getJson('/api/setups/events/' + s)")
    assert css_violations(".pui-bar-stop{display:none}") and css_violations("@media (max-width:600px){.pui-status{visibility:hidden}}")
    assert css_violations(".pui-boot-notice { opacity: 0; }") and css_violations("#tv-safety .x { pointer-events: none }") and css_violations("@import url(x.css);")
    assert css_violations(".pui-stop { height: 0 }") and css_violations("body { background: url(https://example.com/a.png) }")
    assert css_violations(".pui-status { position: sticky; top: 0; z-index: 30; }") == [] and css_violations(".pui-exec-latest { margin: 6px 0 2px; }") == []
    # QA m2a and Final Review m2a: the residual bypass forms are caught
    assert PROTO_RELATIVE.search('getJson("//127.0.0.1:8765/x")') and PROTO_RELATIVE.search("fetch('//localhost:9000/x')")          # QA-m2a-01
    for line, safe in (("x.html = esc(a) + String(b.name);", False), ("x.text = esc(fmt(y));", True), ("x.text = num(a) + raw;", False)):  # QA-m2a-02
        m = FIELD_WRITE.search(line)
        assert m and bool(SAFE_RHS.match(m.group("rhs").rstrip(";").strip())) == safe, line
    for css in (".ao-bar-break { position: fixed; inset: 0; z-index: 99 }", ".ao-x { position: absolute; top: 0; left: 0; width: 100vw }",
                ".ao-x { z-index: 31 }", "#pui-positions .pui-grid { grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); }",
                "@media (max-width: 600px) { #pui-positions .pui-grid { grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); } }",
                ".pui-status { position: static; }"):
        assert css_allowlist_violations(css), css                                                 # QA-m2a-04, -05: overlays; a declared rule out of its @media
    for css in (".ao-x { position: relative; z-index: 2 }", "@media (min-width: 1920px) { #pui-positions .pui-grid { grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); } }",
                "@media (max-height: 480px) { .pui-status { position: static; } }"):
        assert not css_allowlist_violations(css), css
    assert [a for a, _, _ in css_rules("@media (min-width: 1920px) { .a { x: 1 } .b { y: 2 } } .c { z: 3 }")] == ["@media (min-width: 1920px)"] * 2 + [""]
    js = ("function getJson(u) { return fetch(u); }\nfunction loadUnified(f) { return getJson('/api/setups'); }\n")
    reach = reaching_functions(js)
    names = "|".join(sorted(map(re.escape, reach - {"fetch"}), key=len, reverse=True))
    assert re.search(r"\b(ProductUI|api)\s*\.\s*(" + names + r")\b", js_code_only("ProductUI.loadUnified(true);"))                 # QA-m2a-03
    assert re.search(r"""\[\s*["'`](""" + names + r""")["'`]\s*\]""", 'api["loadUnified"](true)')
    for line in ('el["click"]();', "HTMLElement.prototype.click.call(el);", 'el["dispatchEvent"](e);', "q('#tv-safety button').focus();",
                 "const pb = G.PaperBot;", "PaperBot.state.data.mode = 'AUTO';", "RiskControls.state.busy = true;", "PaperBot.refresh.call(null);",
                 'const b = $("tv-bot");'):
        assert DELEGATED.search(line), line                                                       # FR-9
    for line in ('el.addEventListener("click", f);', "const aoPb = G.PaperBot && G.PaperBot.state ? G.PaperBot.state : null;",
                 "if (TraderView.state.subscribed === aoSym) x();", "const s = TraderView.state.active || null;", 'q("#tv-qstate")'):
        assert not DELEGATED.search(line), line
    for line in ('c.http("POST", "/api/execution/run")', "c.svc.apply_recovery(x)", "requests.get(u)", "w.reset_latch()"):
        assert MODULE_CALL_PY.search(line), line                                                  # FR-10: the flows
    base_js = "function tick() {\n  loadUnified();\n}\nstate.timer = setInterval(tick, 2000);\nif (Date.now() - at < 30000) return;\n"
    t_rx = re.compile(r"setInterval\(|\b\d{4,}\b")
    lost = lambda now: sorted((Counter(l.strip() for l, c in zip(base_js.split("\n"), js_code_only(base_js).split("\n")) if t_rx.search(c)) - Counter(l.strip() for l in now.split("\n"))).elements())  # noqa: E731
    assert lost(base_js.replace("2000", "200")) == ["state.timer = setInterval(tick, 2000);"] and lost(base_js.replace("30000", "3000")) and not lost(base_js)   # FR-8
    t_rx = reach_rx(reaching_functions(js))
    assert lost(base_js.replace("loadUnified();", "loadUnified(true);")) == ["loadUnified();"]   # a loader call's arguments
    assert TIMING_RX.search("state.timer = setInterval(tick, 2000);") and TIMING_RX.search("if (x < DF_EVERY_MS) return;") and not TIMING_RX.search("x = 12;")
    # QA m2a2 LOW-2 to LOW-7 and Final Review m2a2 L-4 to L-8: the real helpers and patterns catch each residual form
    b_src = "function tick() {\n  loadUnified();\n}\nif (Date.now() - at < 30000) return;\n"
    t_rx = re.compile(r"\b\d{4,}\b|loadUnified")
    assert lost_lines(b_src, b_src, t_rx, {}) == []
    assert lost_lines(b_src, b_src.replace("30000)", "3000)") + "/*\nif (Date.now() - at < 30000) return;\n*/\n", t_rx, {}) == ["if (Date.now() - at < 30000) return;"]   # LOW-2
    assert lost_lines(b_src, b_src.replace("loadUnified();", "loadUnified(true); // loadUnified();"), t_rx, {}) == ["loadUnified();"]
    assert lost_lines(b_src, b_src.replace("loadUnified();", "loadUnified(1);"), t_rx, {"loadUnified();": ("loadUnified(1);", "x" * 61)}) == []
    reach = reaching_functions("function getJson(u) { return fetch(u); }\nfunction loadUnified(f) { return getJson('/api/setups'); }\n")
    assert member_rx(reach).search(js_code_only("ProductUI.loadUnified(true);")) and member_rx(reach).search(js_code_only("api . getJson(u)"))      # LOW-7
    assert bracket_rx(reach).search('api["loadUnified"](true)') and not member_rx(reach).search(js_code_only("x.loadUnified(1)"))
    assert TIMER_RX.search("setTimeout(() => x(), 0);") and TIMER_RX.search("requestAnimationFrame(f)") and not TIMER_RX.search("clearTimeout(t)")
    for line in ("(G.PaperBot || {}).refresh();", "PaperBot?.refresh();", "const pb = G.PaperBot || null;", "window.RiskControls.mount(el);"):
        assert MODULE_REF.search(js_code_only(line)), line                                       # LOW-3
    for line in ("if (G.PaperBot && G.PaperBot.state) x();", "const s = G.PaperBot ? G.PaperBot.state : null;", "RiskControls.status().uncertain",
                 "const t = TraderView.state.active;"):
        assert not MODULE_REF.search(js_code_only(line)), line
    for line in ("PaperBot.state.data.mode ||= 'AUTO';", "RiskControls.state.busy ??= 1;", "Object.assign(PaperBot.state.data, x);", 'G["PaperBot"].refresh();',
                 'location.hash = "#trade";', "history.back();", "aoH.back();", "h.go(-1);"):
        assert DELEGATED.search(line), line                                                       # LOW-3, L-5
    assert not DELEGATED.search('aoH.pushState(null, "", `#${aoId}`);') and not DELEGATED.search("if (location.hash === '#trade') x();")
    for line in ('q(".pui-bar-stop").disabled = true;', 'el.style.display = "none";', "bar.remove();", 'b.setAttribute("disabled", "");', 'b.removeAttribute("title");',
                 "el.hidden = true;", "el.replaceWith(x);"):
        assert HIDE_JS.search(line), line                                                         # L-4
    assert not HIDE_JS.search('el.classList.remove("ao-x");') and not HIDE_JS.search('b.setAttribute("title", t);') and not HIDE_JS.search("if (el.hidden) x();")
    for line in ("s.press(STOP)", "s.press('#pui-status [data-pui=\"stop-bar\"]')", 's.b.send("Input.dispatchMouseEvent", p)',
                 's.js("fetch(\'/api/x\', {method: \\"POST\\"})")', 's.js("navigator.sendBeacon(\'/api/x\')")'):
        assert PY_EXTRA.search(line), line                                                        # LOW-4
    for line in ("s.press(f'#pui-nav [data-pui-nav=\"{sec}\"]')", 's.press("#pui-positions [data-pui-closed-fold] > summary")'):
        assert not PY_EXTRA.search(line), line
    for css in (".ao-feed { position: relative; left: 300px; z-index: 1; width: 200px }", ".ao-x { margin-top: -40px }", ".ao-x { transform: translateY(-50px) }",
                ".ao-x { height: 3000px }", ".ao-x { padding: 30em 0 }", ".ao-x { min-width: 400vw }"):
        assert css_allowlist_violations(css), css                                                 # LOW-5, L-8
    for css in (".ao-engine { min-width: min(31.5em, 100%); }", ".ao-feed { min-width: 16em; }", ".ao-meter { width: 120px; height: 8px; }", ".ao-x { margin-left: 2%; }"):
        assert not css_allowlist_violations(css), css
    # QA m2a3 LOW-2 to LOW-9 and Final Review m2a3 G-1 to G-8: each residual form is caught by the real helper or pattern
    fb = "function keep() { return 'Emergency Stop'; }\nfunction edited() { return 1; }\nconst arrow = (x) => { return x; };\n"
    assert changed_functions(fb, fb) == []
    assert changed_functions(fb, fb.replace("'Emergency Stop'", "'Stop'")) == ["keep"]                      # G-8: a string change in main's function
    assert changed_functions(fb, fb.replace("return 1;", "return 1; // note")) == ["edited"]                # comments count too
    assert changed_functions(fb, fb.replace("const arrow = (x) => { return x; };\n", "")) == ["arrow"]     # a removed function
    for line in ("state.barConfirm = false;", "state.pressAt = Date.now();", "state.barConfirmHidden ||= true;"):
        assert SHELL_STATE_WRITE.search(js_code_only(line)), line                                  # G-1
    for line in ("state.aoX = 1;", "if (state.section === 'trade') x();", "const s = state.section;"):
        assert not SHELL_STATE_WRITE.search(js_code_only(line)), line
    for line in ('$("pui-status").textContent = "";', 'el.dataset.pui = "stop";', "stop.id = 'x';", 'q(".pui-status").classList.add("tv-hidden");',
                 "parent.removeChild(stop);", 'el.setAttribute("class", "x");', "bar.appendChild(x);"):
        assert DOM_WRITE.search(line), line                                                       # G-2, QA LOW-5
    for line in ('aoEl.className = "ao-prop-link";', "aoEl.dataset.puiPropLink = aoLink.state;", 'aoEl.classList.add("ao-x");'):
        assert not DOM_WRITE.search(line), line
    for line in ("e.stopImmediatePropagation();", "e.stopPropagation();", 'document.addEventListener("click", f, true);', "b.setPointerCapture(1);"):
        assert EVENT_JS.search(js_code_only(line)), line                                          # G-3
    for line in ("const aoP = G.ProductUI;", "const { loadBotActivity: aoL } = api;", "run(G.PaperBot);", "const pb = x && G.PaperBot;"):
        assert ALIAS_JS.search(js_code_only(line)), line                                          # G-4, QA LOW-2
    for line in ("if (G.PaperBot) x();", "const aoPb = G.PaperBot && G.PaperBot.state ? G.PaperBot.state : null;", "typeof G.RiskControls"):
        assert not ALIAS_JS.search(js_code_only(line)), line
    for line in ("const aoT = G.setTimeout;", "requestIdleCallback(f);", "new ResizeObserver(f);", "queueMicrotask(f);"):
        assert TIMER_ALIAS_JS.search(js_code_only(line)), line                                    # G-5
    assert RELOAD_JS.search("location.reload();") and RELOAD_JS.search("G.location.reload(true)")   # QA LOW-7
    for line in ("side.press(STOP)", "Side.press(s, STOP)", 's.press(".pui-bar-stop, x > summary")', "s.press('#pui-nav, #pui-status .pui-bar-stop')"):
        assert PY_PRESS.search(line), line                                                        # QA LOW-3, G-7: any receiver, no selector list
    for line in ("s.press(f'#pui-nav [data-pui-nav=\"{sec}\"]')", 's.press("#pui-positions [data-pui-closed-fold] > summary")'):
        assert not PY_PRESS.search(line), line
    for line in ("s.js(\"document.querySelector('.pui-bar-stop').focus()\")", "s.js(\"fetch('/api/execution')\")", "s.js(\"ProductUI.getJson('/api/x')\")"):
        assert PY_STOP_SEL.search(line), line                                                     # G-7
    for css in (".ao-x { margin: 0 0 0 900px }", ".ao-x { padding: 0 50em }", ".ao-x { width: 500% }", ".ao-x { box-shadow: 0 0 0 9999px red }",
                ".ao-x { transform: scale(30) }", ".ao-x { scale: 30 }", ".ao-x { zoom: 10 }", ".ao-x { height: calc(1000px) }", ".ao-x { order: -1 }"):
        assert css_allowlist_violations(css), css                                                 # G-6, QA LOW-6
    assert not css_allowlist_violations(".ao-bar-break { flex-basis: 100%; }")
    # QA m2a4 LOW-1 to LOW-9 and Final Review m2a4 G-1 to G-6: each residual form is caught by the real helper or pattern
    tb = "const A = { x: 1 };\nfunction f(a) { const B = 2; return a + B; }\nconst C = 'Emergency Stop';\n"
    assert sorted(top_level_consts(tb)) == ["A", "C"]                                            # G-1: B is inside a function (the function pin covers it)
    assert top_level_consts(tb.replace("'Emergency Stop'", "'Stop'"))["C"] != top_level_consts(tb)["C"]
    assert changed_functions(tb, tb.replace("function f(a)", "function f(a = 1)")) == ["f"]   # G-4: parameter defaults are inside the pinned span
    rb = rebind_rx(["confirmHtml", "holding"])                                                  # FR m2a5 L-5: the real helper, var and destructuring included
    assert rb.search(js_code_only("var holding = aoNever;")) and rb.search(js_code_only("[holding] = [aoF];")) and rb.search(js_code_only("[a, confirmHtml] = x;"))
    assert rb.search(js_code_only('confirmHtml = () => "";')) and rb.search(js_code_only("holding ||= f;"))   # LOW-1: rebinding
    assert not rb.search(js_code_only("if (holding() === true) x();")) and not rb.search(js_code_only("const holdingX = 1;"))
    for line in ("run(1, G.PaperBot);", "(0, G.PaperBot).refresh();", "const p = cond ? x : G.ProductUI;"):
        assert MODULE_REF2.search(js_code_only(line)), line                                       # LOW-4
    for line in ("if (G.PaperBot) x();", "const b = !!(G.PaperBot);", "const t = typeof G.RiskControls;"):
        assert not MODULE_REF2.search(js_code_only(line)), line
    assert AO_ELEM_ALIAS.search('const aoBar = $("pui-status");') and AO_ELEM_ALIAS.search('const aoS = document.querySelector(".pui-bar-stop");')   # LOW-3
    assert not AO_ELEM_ALIAS.search('let aoEl = aoBox.querySelector("[data-pui-prop-link]");') and not AO_ELEM_ALIAS.search('const aoX = q(".ao-feed");')
    for line in ('state["barConfirm"] = false;', "const s = state;", "Object.assign(state, x);"):
        assert SHELL_STATE_WRITE.search(js_code_only(line)), line                                  # LOW-5, G-3
    assert EVENT_JS.search(js_code_only("document.onmousedown = () => false;")) and EVENT_JS.search(js_code_only("onpointerup = f;"))   # LOW-6
    for line in ("window.location = window.location;", 'location = "#x";', "G.location = u;"):
        assert RELOAD_JS.search(js_code_only(line)), line                                         # LOW-7
    assert not RELOAD_JS.search(js_code_only("if (location === x) y();"))
    for css in (".ao-feed { block-size: 3000px }", ".ao-x { border-top: 400px solid transparent }", ".ao-x { letter-spacing: 100px }", ".ao-x { flex: 0 0 900px }"):
        assert css_allowlist_violations(css), css                                                 # LOW-8
    assert not css_allowlist_violations(".ao-exec-latest { margin: 6px 0 2px; padding-left: 6px; border-left: 3px solid var(--accent); }")
    assert member_rx(reach).search('s.js("ProductUI.loadUnified(true)")')                       # LOW-9, G-6: the flows' reader rule (raw line)
    # Final Review m2a5 L-5 and QA m2a5 LOW-1 to LOW-4 (M2b guard round): each residual form is caught by the real helper or pattern
    sb = "function closeBarConfirm() { state.barConfirm = false; }\nfunction openBarConfirm() { openLegacy('trader'); }\nfunction pure(x) { return x + 1; }\n"
    sc = stateful_calls_rx(sb)
    assert sc.search(js_code_only("closeBarConfirm();")) and sc.search(js_code_only("if (x) openBarConfirm();")) and not sc.search(js_code_only("pure(1);"))
    tm = top_mutation_rx("const SYSTEM_CLS = { STOPPED: 'bad' };\nconst CONFIRM = { stop: { text: 'x' } };\nfunction f() {}\n")
    assert tm.search(js_code_only("SYSTEM_CLS.STOPPED = 'ok';")) and tm.search(js_code_only('CONFIRM.stop.text = "y";')) and tm.search(js_code_only('CONFIRM["stop"] = {};'))
    assert not tm.search(js_code_only("const c = SYSTEM_CLS.STOPPED;")) and not tm.search(js_code_only("if (CONFIRM.stop.text === t) x();"))
    assert SHELL_STATE_WRITE.search(js_code_only("const aoSt = ProductUI.state;")) and SHELL_STATE_WRITE.search(js_code_only("api.state.barConfirm = false;"))   # LOW-2
    for line in ("run(x && G.PaperBot);", "f(G.RiskControls);", "g(1, window.TraderView, 2);"):
        assert MODULE_ARG.search(js_code_only(line)), line                                        # LOW-3
    for line in ("if (G.PaperBot && G.PaperBot.state) x();", "f(G.PaperBot.state.data);", "g(G.RiskControls && G.RiskControls.status());"):
        assert not MODULE_ARG.search(js_code_only(line)), line
    for line in ('const aoBar = c ? $("pui-status") : null;', 'const aoS = q(".pui-bar-stop:not(.ao-x)");', 'const aoP = q(".ao-feed").parentElement;',
                 "const aoT = e.target;", 'const aoD = el.closest("details");', 'const aoL = document.getElementsByClassName("pui-seg");'):
        assert AO_ELEM_ALIAS.search(line), line                                                   # LOW-4, FR m2a5 L-5: the whole selector is AO's own
    for line in ('const aoX = q(".ao-feed");', 'let aoEl = aoBox.querySelector("[data-pui-prop-link]");', 'const aoW = q("[data-ao-why=\\"auto\\"]");'):
        assert not AO_ELEM_ALIAS.search(line), line
    base_c = 'function confirmHtml(kind, id) {\n    return `<div x role="alertdialog" aria-live="assertive"><b>${t}</b>` +\n      `<button>`;\n  }'
    ok_c = ('function confirmHtml(kind, id) {\n    // Task AO M2b (AO-8, AC8.3): names\n    return `<div x role="alertdialog" aria-live="assertive" aria-labelledby="ao-c-${esc(key)}-t" '
            'aria-describedby="ao-c-${esc(key)}-d">` +\n      `<b id="ao-c-${esc(key)}-t">${t}</b>` +\n      `<button>`;\n  }')
    assert confirm_html_main(ok_c) == base_c and confirm_html_main(ok_c.replace("<button>", "<button disabled>")) != base_c   # the confirmation pin
    sneaky = ok_c.replace('    return `<div', '    if (kind === "stop") return "";   // Task AO M2b (AO-8, AC8.3)\n    return `<div', 1)
    assert confirm_html_main(sneaky) != base_c                                                  # QA m2b LOW-1: a code line carrying the marker is never dropped
    assert re.sub(r"^from browser_tests\.ao_terminal_flows import ao_terminal_layout[ \t]*(#[^\n]*)?\n", "",
                  "from browser_tests.ao_terminal_flows import ao_terminal_layout, ao_terminal_layout as paper_bot\n", count=1, flags=re.M) != ""   # QA LOW-4
