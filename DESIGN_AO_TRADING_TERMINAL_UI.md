# Task AO: Trading Terminal UI/UX upgrade (design, scope and acceptance criteria)

**Base:** main `96d3a7665d11206111e88dd7dace588d374b42e9` (tree `409baf11…`, CI #159 green) · **Branch:** `ao-trading-terminal-ui` · **Worktrees:** `stock-agent-ao` (Developer) and `stock-agent-ao-qa` (QA, detached) · **Authorization:** the owner's Task AO message of 2026-11-13: plan, implement, test, review and locally commit frontend-only work. Pushing, PRs, merging, deploying and any change to trading behaviour are not authorized.

The process is in `AGENT_WORKFLOW.md`, the capability inventory in `FEATURE_MAP.md`, and the evidence per milestone in `VERIFICATION_LEDGER.md`.

## 1. Principles

These hold for every module. A change that breaks one is a HIGH finding.

1. **Display only.** No change to:
   - strategy evaluation or proposal generation;
   - risk, safety or execution logic;
   - Paper Auto, arming or the trading mode;
   - Emergency Stop, Pause on New Entries, the daily-loss halt;
   - broker integrations, API routes, database schemas or migrations;
   - `watchlist.txt` or the trading universe.
2. **Never fabricate.**
   - No invented fill, position, timestamp, approval, P&L or order state.
   - Unknown stays "unknown", never zero or "none".
   - Stale data is labelled stale or "last known".
   - A value is shown as current only when its source read succeeded.
3. **No new side-effecting reads.**
   - New code reads only the side-effect-free endpoints in section 3.
   - It never adds a call to an endpoint that persists an evaluation, reads a broker or gateway, runs a market scan or calls a model.
4. **No new live subscriptions.** Nothing AO adds opens or switches the Trader View websocket. New chart contexts use `GET /api/terminal/candles`, which only reads market data. Opening a ticker in Trader View keeps today's behaviour (a recorded setup and proposal evaluation); AO only discloses it.
5. **Emergency Stop stays visible and enabled** in every section, layout and width. No keyboard shortcut is bound to:
   - Emergency Stop, Clear, Pause or Resume;
   - enabling Paper Auto or arming;
   - any order;
   - any watchlist change.
6. **Wording.** No recommendation, score or advice. The banned words in the existing pins (`recommend`, `probability`, `buy now`, `you should`, `profitable`, `guaranteed`, `approved`, `execute`, `retry`, `regime`, and the per-file lists) are not used. `tests/test_ao_freeze.py` enforces this on every line AO adds. Order sides come from server data, escaped. A disclaimer that needs a banned word, such as evidence strength "is not a price probability", is rendered from the server's own text (`evidence/__init__.py`), not hard-coded.
7. **Security.**
   - Every interpolation goes through the project's `esc()` encoder.
   - No inline script or handler, `eval`, string timer, `insertAdjacentHTML`, `.src=`/`.href=` assignment, `window.open` or new HTML page.
   - New reads go through `window.fetch` (the EX-06 wrapper) and tolerate an Emergency Stop abort silently. No `console.error` for handled conditions.

## 2. What may be edited

| Class | Files | Rule |
|---|---|---|
| **Not edited** (security pins, raw byte hashes, safety code, harness core, CI, the universe) | `frontend/app.js`, `market.js`, `command_center.js`, `evidence_research.js`, `backtest_lab.js`, `strategy_fit.css`, `stock_result.js`, `style.css`, `alpaca_orders.js`, `alpaca_paper.js`, `paper_portfolio.js`, `strategy_fit.js`, `risk_controls.js`, `stop_priority.js`, `paper_bot.js`, `forward_validation.js`, `forward_validation.html`, `trader_core.js`, `trader_view.css`, `setup_alerts.js`, `trade_review.js`, **`index.html`**; `browser_tests/cdp.py`, `run.py`, `app_server.py`; `.github/workflows/tests.yml`; `watchlist.txt`, `scanner/`, `trader_view/`, every backend package; the XSS-01, J-04, gate and EX-06 security tests (`tests/test_ex06_local_gate.py` pins `index.html` byte for byte in X17) | Never. An AO wish that needs one of these is recorded as a dependency (section 6) |
| **Edited with the AO freeze bookkeeping** | `frontend/product_ui.js` (it loads last, so all AO page code lives here), `frontend/product_ui.css` (AO rules are appended at its end), `frontend/trader_view.js` and `frontend/trader_render.js` (only small hooks, all raw pins kept), `browser_tests/flows.py` (one import line and FLOWS entries only; TA42 pins `forward_validation()`, defined at line 2593, and lines 2641-2661 inside it) | Each such file gets a `SEMANTIC_AO` reason, a ledger re-hash and AO re-anchoring of the older freeze tests. Older Node or pytest pins change only where they encode a defect AO fixes, and each such change is declared |
| **New** | `tests/frontend/ao_*.test.cjs`, `tests/test_ao_*.py`, `browser_tests/ao_*.py` (harness flows), the AO documents. No new frontend file: a page script needs an `index.html` line, and `index.html` is pinned | New Node tests go in new files only; existing files have pinned pass counts |

## 3. Reads AO may use (verified side-effect free) and reads it must not add

**May use** (no database write, no evaluation, no broker or model call):
- `GET /api/setups`, `/api/setups/events?symbol=&limit<=200`, `/api/setups/evaluations?symbol=&limit<=500`;
- `/api/proposals/history?symbol=&limit<=200`;
- `/api/execution/history?limit<=200`, `/api/execution/intents?symbol=&limit<=500`, `/api/execution/positions`;
- `/api/execution-safety/events`;
- `/api/account-refresh` and `/api/account-refresh/positions`;
- `/api/decision-flow` and its `/history`, `/cycle`, `/explain` and `/universe`;
- `/api/evidence-refresh`;
- `/api/terminal/symbols` (reads `watchlist.txt`);
- `/api/terminal/candles/{symbol}` (market data only; at most once per 60 s per symbol);
- `GET /api/evidence/packets?ticker=` and `GET /api/evidence/packets/{id}` with its `/items`, `/fetches` and `/explanations` (stored packets read through a read-only connection, confirmed by QA M0). The POST forms of these paths build packets or call a model, so the AO freeze test admits only exact GET forms, added when AO-7 needs them.

**Must not add calls to:**
- `/api/terminal/state`, `/api/proposals`, `/api/proposals/{symbol}`, `/api/proposals/id/{id}`, `/api/execution` and `/api/execution/symbol/{symbol}` (they run `safety.current()`);
- `/api/execution/status`, `/api/execution/activity` and `/api/execution-safety` (persisted gate evaluations);
- `/api/cash-flow-status`;
- `/api/unified-portfolio` (Robinhood gateway). P2 finding 1: the route also runs the entry gate's pre-check for every READY ticker (`api/routes/unified_portfolio.py:44,59-60`: `ExecutionService.exposure_precheck` → `proposals.current` → `execution_eligibility` → `safety.current()`, which re-evaluates with `persist=True` and writes when the gate state changed, `safety/service.py:207-211,219,227-236`), so it is side-effecting twice over. AO adds no call to it; P2 reuses the payload main's own POSITIONS cycle already loads;
- `/api/market/overview` and `/api/watchlist` (market scans);
- `/api/insights/*` and `/api/stocks/*` (AI and network);
- `/api/ops/status` (FRED warm-up);
- any POST.

Data the page already holds is reused instead of re-read:
- `TraderView.state`;
- `RiskControls.status()`;
- `PaperBot.state`;
- the shell's Bot Activity and Decision Flow payloads.

## 4. Modules

Each module lists its scope, what is out of scope, and acceptance criteria (AC). An AC is met only by a test or browser check on the exact revision tested.

### AO-1 Trading terminal layout

**Scope:**
- A **sticky status bar**, so Emergency Stop and the PAPER · MARKET · SYSTEM · AUTO segments stay in view in every section.
- **Section history** (`pushState` and `popstate`), with the hash and the active section kept in sync for every navigation path, including cross-navigation from other modules. For cross-navigation, "in sync" means the hash, the title and the active navigation item. The refresh timers keep today's behaviour (section 6, item 11).
- A **per-section document title**.
- **Fold state kept** across the 30 s POSITIONS and ACTIVITY rebuilds.
- **Wide-screen use** of spare width at 1920 px and above (CSS only).

**Out of scope:**
- resizable columns (the `.tv-grid` rules are pinned);
- pop-out windows (no new HTML page);
- restoring the last ticker at load, which would record an evaluation for it.

**Acceptance criteria:**
- AC1.1 At 1280x720 and 768x1024, after scrolling each section to its end, the Emergency Stop button is inside the viewport.
- AC1.2 Navigating TRADE → POSITIONS → ACTIVITY, then Back twice, returns to TRADE. Each step updates the hash and the active nav item, with no POST and no extra websocket subscribe beyond today's TRADE behaviour.
- AC1.3 The document title names the section, and the ticker on TRADE.
- AC1.4 Every existing harness layout contract still passes.
- AC1.5 An open fold stays open across a 30 s rebuild.

### AO-2 Advanced chart experience

**Scope:**
- **Setup-transition markers** on the Trader View chart, from `GET /api/setups/events?symbol=` (stored transitions only), through a small `TraderView` marker hook. Markers snap to loaded bar times and are omitted outside the loaded window.
- A **freshness strip**: last bar time with an explicit time zone, its age, connection state, and STALE wording when disconnected or old.
- An **evaluation disclosure**: opening a ticker here records a setup review.
- An **"Outside watchlist" tag** for the active ticker.

**Out of scope:**
- changing when the page subscribes (an owner decision; section 6);
- daily bars (no route);
- extra live subscriptions;
- model-like indicators.

**Acceptance criteria:**
- AC2.1 Given stored transitions for a symbol, each transition inside the loaded window appears as exactly one marker, and none appears without a stored transition (Node model test and browser check).
- AC2.2 Loading markers sends no websocket message and calls no endpoint outside section 3 (browser request log).
- AC2.3 The freshness strip shows the last bar time with a zone label. It shows STALE when the stream is disconnected or the last bar is older than the threshold, and never shows stale data as current.
- AC2.4 The disclosure is visible on TRADE. The "Outside watchlist" tag shows exactly when the active symbol is not in the watchlist list.
- AC2.5 No banned word appears.

### AO-3 Trading decision flow

**Scope:**
- **Accuracy fixes:**
  - An entry intent that was never sent (PENDING, attempt count 0) is labelled "recorded, not sent", never "Order submitted".
  - An attempt that never left the machine (NOT_SENT) is never "submitted" and is not counted as an entry or an order.
  - The Trade Review card says when Paper Auto recorded an intent from that proposal, and that Dismiss records a review state only.
  - The browser's "Cannot enter" pre-check is labelled a pre-check, with the executor's own latest result shown as the authoritative one.
- **A per-ticker lifecycle rail:**
  - Stages: Market data → Signal → Risk check → Proposal → Authorization → Order → Fill → Position → Exit.
  - Each stage is ACTUAL (with the stored time), PENDING, BLOCKED (with the reason), NOT REACHED or NOT APPLICABLE.
  - It uses data the page already holds, plus intents and positions.
  - Authorization reads "Paper Auto armed (since, by)" or "Monitor only: not sent". There is no per-trade approval in this system.

**Out of scope:** any change to what the executor does; renaming backend texts at the source.

**Acceptance criteria:**
- AC3.1 For fixtures PENDING(0), SUBMITTED(1), NOT_SENT, PARTIAL, FILLED, CANCELED and REJECTED, every surface's label and count matches its true state (Node model tests). No unsent intent reads as submitted.
- AC3.2 A fill is shown only from a broker-reported `filled_qty > 0`.
- AC3.3 The rail never shows Order, Fill or Position as ACTUAL without a stored row. Timestamps come only from stored rows (Node tests and a browser check against the simulated world).
- AC3.4 Proposal linkage and the Dismiss note show as specified.
- AC3.5 No banned word appears.

### AO-4 Watchlist and opportunity workspace

**Scope:**
- **A watchlist workspace table** joining data already on the page (price and %, setup state and unmet checks), with **client-side sort and filter**. This is display order only, with no score.
- **Membership badges**: "On watchlist (trading universe)" or "Outside watchlist".
- **A Market Explorer integration point**, `AOTerminal.openSymbol(symbol, {origin})`. A watchlist symbol opens in Trader View (today's behaviour). Any other symbol opens a read-only preview from `GET /api/terminal/candles` with no subscription. It is inert unless called, and depends on no Task AN code.

**Out of scope:**
- adding or removing watchlist symbols;
- AI research from rows;
- rankings.

**Acceptance criteria:**
- AC4.1 Sort and filter change order only. The set of rows equals the watchlist.
- AC4.2 Badges are correct for watchlist and non-watchlist symbols.
- AC4.3 `openSymbol` for a non-watchlist symbol sends no websocket message and reads only `/api/terminal/candles`.
- AC4.4 No route that writes `watchlist.txt` is called.

### AO-5 Risk, health and notifications (display only)

**Scope:**
- A sticky Stop bar (with AO-1).
- A market-feed and staleness indicator visible in every section, from the Trader View state the page already has.
- A separate ENGINE cue for:
  - worker STOPPED, STALE, STANDBY or DISABLED;
  - a supervisor error;
  - preflight DEGRADED;
  - a start-up demotion.
- "Emergency Stop active (since, by)" whenever a fresh server view shows the stop, whoever set it.
- A reason beside each disabled control.
- "Last known · read failed at HH:MM" for a failed Paper Bot read.
- "RISK STATUS NOT LOADED YET" instead of "RISK STATUS UNCERTAIN" when the risk panel never mounted; SYSTEM's details then say "Risk status not read on this page; it is read when TRADE opens." (section 6, item 24).
- Daily-loss progress and the stop and pause metadata in the Risk card.

**Out of scope:**
- any change to risk logic, cadence or controls;
- new reads of the safety endpoints;
- desktop notifications (backend).

**Acceptance criteria:**
- AC5.1 Emergency Stop is visible and enabled in every section at 1280, 1024, 768 and 390 px.
- AC5.2 No surface claims allowed, armed or stopped without a fresh server read. Uncertain and never-read states are worded as such (Node model tests).
- AC5.3 When the stream is disconnected, the indicator shows it in every section (browser check with the existing `dropSocket` lever).
- AC5.4 Every disabled safety control shows a reason.
- AC5.5 No new request to a safety or execution endpoint (browser request log).

### AO-6 Paper trading activity

**Scope:**
- **On-demand history**: closed trades and entries that did not fill (`/api/execution/history`), plus intents by symbol (`/api/execution/intents?symbol=`). It has client-side filters (symbol, ENTRY/EXIT, state, date) and "show more".
- **One set of management badges** (Bot-managed, Bot entry in progress, Not managed · needs a look, External) on every surface, with the BOT_ENTRY count in the summary.
- **The executor's own hold or exit decision** shown beside the browser-derived "Why still holding?".
- **Order-origin badges** derived from the client order id prefix, and labelled as derived.

**Out of scope:** any broker call, cancel or close; Robinhood changes.

**Acceptance criteria:**
- AC6.1 P/L appears as a number only when `pnl_status` is VERIFIED.
- AC6.2 History loads only on demand, from the reads in section 3.
- AC6.3 Badges match the server's classification.
- AC6.4 No fill is inferred.

### AO-7 News and intelligence

**Scope:**
- **Watchlist evidence coverage** from `/api/evidence-refresh`: FRESH, DUE, STALE or MISSING, age, stale-at, strength with the server's own disclaimer text, and the refresh mode.
- **A stored-intel panel for the active ticker** from stored evidence packets: status, strength, created and as-of times in ET with age, failed fetches, and headline items with published and retrieved times. It has source and type filters, and external links go through the safe link helper.
- **A fix for the "Evidence None stored" mislabel** shown while loading or after a failed read.
- **Honest empty states** ("no headlines returned; the source may be unavailable").

**Out of scope:**
- live headline fetches;
- AI calls;
- cost labels inside the XSS-pinned legacy files;
- the offline `market_intel/` package.

**Acceptance criteria:**
- AC7.1 Every time is shown with a zone and an age.
- AC7.2 An empty or failed read is never shown as "no news" or "none stored".
- AC7.3 Only stored data is read; no network fetch, model call or POST.
- AC7.4 All provider text is escaped, and links use the safe helper.

### AO-8 Responsive design and usability

**Scope:**
- A `:focus-visible` ring for shell controls.
- A `prefers-reduced-motion` block.
- `aria-current` on the active section, and accessible names on the confirmation dialogs.
- Escape closes a confirmation, never confirms it, and returns focus.
- Focus kept across re-renders for keyed controls.
- Non-trading shortcuts: Alt+1..4 for the sections, ignored in inputs or while a confirmation is open.
- A phone-width pass for the shell below 600 px.
- Keyboard-operable POSITIONS cards.
- The contradictory legacy "Live · AI enabled" pill hidden in the product shell, with its harness reads kept.

**Out of scope:** keyboard bindings for any trading or safety action; a light theme.

**Acceptance criteria:**
- AC8.1 With keyboard only, every section is reachable, the focus ring is visible, and Escape cancels an open confirmation without acting.
- AC8.2 At 390 px (mobile emulation) there is no horizontal page scroll, and Stop and the navigation are visible.
- AC8.3 The new controls have names and roles in the accessibility tree.
- AC8.4 Reduced motion disables the pulse, shimmer and flash animations.

### AO-9 Frontend performance

**Scope:**
- **A reproducible measurement**: per-endpoint request counts over a fixed idle window per section, plus ticker-switch timing. It runs as a harness flow on the base and on the final revision.
- **Optimisations limited to side-effect-free display reads:**
  - skip identical POSITIONS and ACTIVITY rebuilds, and guard overlapping loads;
  - pause the side-effect-free Decision Flow poll while the tab is hidden, and refresh it on return;
  - diff the AO-owned renders.

**Out of scope:** any change to the cadence, timeouts or visibility handling of the safety, execution, account or Paper Bot reads; the frozen legacy pollers (an owner decision; section 6).

**Acceptance criteria:**
- AC9.1 The before and after measurements are recorded with the method.
- AC9.2 There are no more requests per endpoint than before, except AO's own on-demand reads.
- AC9.3 Safety and execution read cadence is unchanged.

### AO-10 Browser verification and documentation

**Scope:**
- **`browser_tests/ao_terminal_flows.py`**, inserted in free FLOWS slots. It checks AO-1 to AO-8 against the simulated, isolated world, using the existing levers:
  - sticky Stop at several widths;
  - markers against stored rows;
  - badges;
  - the lifecycle rail against stored rows;
  - the disclosure;
  - keyboard and Escape;
  - `aria-current`;
  - mobile emulation;
  - the accessibility tree;
  - screenshots.
- **Each flow restores any layout state it changes.**
- **Documents:** this design, `FEATURE_MAP.md`, `VERIFICATION_LEDGER.md`, `AGENT_WORKFLOW.md` and `CONTRIBUTING.md`.

**Acceptance criteria:**
- AC10.1 The harness passes with no JS error, unhandled rejection, console error or HTTP 5xx.
- AC10.2 Every AO acceptance criterion marked "browser check" has a named check.
- AC10.3 The documents describe the final state.

## 5. Milestones (dependency order)

| Milestone | Modules | Main files |
|---|---|---|
| M0 Foundation | AO-10 documents, the AO freeze stage | documents, `tests/test_ao_freeze.py`, bookkeeping |
| M1 Accuracy | AO-3 accuracy fixes, AO-6 BOT_ENTRY count | `product_ui.js`, `product_ui.css`, `trader_render.js`, new Node tests |
| M2a Safety visibility and layout | AO-1, AO-5, their browser checks and M1's AC3.4 check | `product_ui.js`, `product_ui.css`, `browser_tests/ao_terminal_flows.py` (new), `flows.py` (the import line and FLOWS entries) |
| M2b Keyboard and accessibility | AO-8 shell parts and their browser checks | `product_ui.js`, `product_ui.css`, `ao_terminal_flows.py`, `flows.py` (FLOWS entries) |
| M3 Chart and watchlist | AO-2, AO-4 and their browser checks | `product_ui.js`, `product_ui.css`, a small `trader_view.js` marker hook, `ao_terminal_flows.py` |
| M4 Intelligence | AO-7 and its browser checks | `product_ui.js`, `ao_terminal_flows.py` |
| M5 Lifecycle and history | AO-3 rail, AO-6 history and their browser checks | `product_ui.js`, `ao_terminal_flows.py` |
| M6 Performance | AO-9 measurement (base and final) and optimisations | `product_ui.js`, `browser_tests/ao_*.py` |
| M7 Verification | AO-10 completion: the remaining checks and screenshots, the final documents | `ao_terminal_flows.py`, `flows.py` |

M1 comes before the layout work because it removes misrepresentation of execution state, the highest-value safety fix found by the audit. Each milestone ends with the gates in `AGENT_WORKFLOW.md` and one local commit. M0's QA found gaps in the freeze test it delivers (QA-M0-01 to 10). They were fixed after M1 development had started in the same worktree, so M0 and M1 are verified and committed together.

From M2 on, each milestone adds the harness checks for its own "browser check" criteria. A criterion counts as met only on the exact revision tested (section 4), and QA can drive a browser only through the harness. M1's AC3.4 linkage line has no harness check yet, so its check arrives with M2's flow file.

## 6. Dependencies and decisions reserved for the owner

These are recorded, not implemented:

1. **Subscription policy.**
   - Opening, switching to or returning to any ticker in Trader View records a setup and proposal evaluation, and the default ticker is opened on every page load.
   - An episode opened that way can later become a Paper Auto entry candidate (the open AN-1 allow-list finding).
   - Making non-watchlist tickers view-only by default is a behaviour change for the owner to decide.
2. **The Paper Auto symbol allow-list** (ledger row AN-1).
3. **The XSS-pinned legacy dashboard files** (`app.js`, `market.js`, `command_center.js`):
   - stopping their hidden polling and load-time scans (POST `/api/insights/home` at every load);
   - cost labels on one-click AI actions.

   Both need a security re-pin decision.
4. **Safety desktop notifications** need backend work.
5. **Pop-out or multi-monitor pages** need a new HTML page and a CSP and local-gate review.
6. **Daily bars or other timeframes** need a new API.
7. **Bundling, cache headers or compression** of static files need server changes.
8. **Escape on the legacy two-click confirmations** (D-M2-1). Risk Controls' Clear (`risk_controls.js`) and Paper Bot's Enable (`paper_bot.js`) arm a second click inside Not-edited files. M2b's Escape covers only the shell's own confirmations (the bar's and the Risk card's), and its Alt+1..4 is ignored while a legacy confirmation is armed (D-M2b-7). Built in M2b.
9. **Reasons beside the disabled buttons of the legacy panels** (D-M2-2):
   - the Risk Controls panel, rendered by `safetyHtml` in `trader_render.js`, the J-04 Stop panel;
   - Paper Bot (`paper_bot.js`, Not edited).
   Both show only under View details. AO gives reasons for the shell's own controls, so AC5.4 is met for the shell. Changing the J-04 panel's render for display text was judged not worth its risk.
10. **Measured phone-width overflow from a pinned stylesheet** (D-M2-3), if the 390 px pass finds one in `trader_view.css`, `style.css` or another Not-edited file.
11. **The 30 s POSITIONS and ACTIVITY refresh after another module navigates.**
    - Today a tab switch made by another module (setup alerts, evidence, Trader View's Research action, the bar Stop's switch to TRADE) leaves the shell's `state.section` unchanged, so that refresh does not run there.
    - AO keeps the hash, the document title and the active navigation item in step with what is shown, but does not change `state.section`.
    - Making the refresh follow such a switch would add `PaperBot.refresh()` reads (`GET /api/execution/status`, which runs `safety.current()`). That would change safety-read cadence (AC9.3), so it is left to the owner.
12. **Trader View does not re-subscribe after a drop outside TRADE** (D-M2-4, pre-existing in `trader_view.js`). When the socket drops while another section is shown, coming back to TRADE reconnects but sends no new subscription. AO's FEED cue says FEED NOT SUBSCRIBED in that state, never CONNECTED, so the bar does not claim a subscription that was not sent. (Since the M2a fix round the cue never claims streaming at all: Trader View's "subscribed" means the message was sent, not accepted, so the subscribed state reads FEED CONNECTED. It reads FEED NO DATA when Trader View shows NO DATA (the server's UNKNOWN_SYMBOL) or INVALID SYMBOL (a quote the server marks invalid), or when no candles arrived after the chart's loading grace. It reads FEED UNAVAILABLE only while Trader View's quote state for the ticker is FEED UNAVAILABLE: after MARKET_UNAVAILABLE the server still subscribes and sends a state and a quote (`trader_view/stream.py:478-489`), so the cue follows the quote and goes back to CONNECTED with the next available quote. A server INVALID_SYMBOL error or a failed state load in the browser sets the same label, so the cue's title says "Trader View shows …", never "the server reports" (QA m2a2 INFO-1, Final Review m2a2 I-5, fixed in the M2a fix round 2).) Outside TRADE a stream left at "connecting" or "reconnecting" reads FEED DISCONNECTED ("reconnects when TRADE opens"): `trader_view.js`'s backoff timer connects only while TRADE is shown (Final Review m2a2 L-1). Fixing the subscription itself is a Trader View change (principle 4).
13. **The sticky bar's height on a phone** (D-M2-5). At 390 px the bar wraps to about 209 px, about a quarter of the screen. M2b (AO-8) decided not to compact it (D-M2b-4); the Emergency Stop must stay in it.
    - Decided in the M2a fix round (FR-5): on a viewport 480 px tall or less (a landscape phone, heavy zoom) the bar is not sticky; it scrolls with the page as on main (`@media (max-height: 480px) { .pui-status { position: static } }`). A sticky bar taller than the screen cannot be scrolled, so it could keep the Stop or its confirmation out of reach. Above 480 px the bar stays sticky.
    - Decided in the M2a fix round 2 (Final Review m2a2 L-3): above 480 px a narrow window can still make the sticky bar taller than the viewport (at 390 px the bar is about 209 px, the Stop's confirmation adds about 245 px, a message line or the NOT confirmed fallback more), so the bar is capped at the viewport's height and scrolls inside itself. "Confirm Emergency Stop" can then always be scrolled into view; overflow `hidden` stays banned on the bar. The width-aware alternative was not chosen: a cap needs no thresholds that the bar's wrapping (D-M2-6) would have to track.
    - Corrected in the M2a fix round 3 (Final Review m2a3 L-6, QA m2a3 I-4): the cap applies only where the bar is sticky, `@media (min-height: 481px) { .pui-status { max-height: 100vh; overflow-y: auto; scrollbar-gutter: stable; } }`; at 480 px and below the static bar is not a nested scroller. "Nothing is hidden" was loose: while a capped bar overflows, part of it can be scrolled out of the bar's own view, the Emergency Stop included (for example the NOT confirmed fallback with the SYSTEM details open on a short, narrow window). It is never clipped away for good: scrolling the bar brings it back. `scrollbar-gutter: stable` keeps a classic scrollbar's space reserved, so a scrollbar appearing does not re-wrap the bar's lines; with classic scrollbars the bar is that much narrower at all times.
    - AO's own message lines render after the open Stop confirmation (Final Review m2a3 L-5), so the button never shifts when one arrives or leaves; J-04's lines stay where main has them, before it.
    - AO-L17 (QA m2a3 LOW-1) runs at 390 px wide (at 390x500 until M2b; since M2b at a height taken from the measurement, item 28): the Stop pressed once (it opens the confirmation, and nothing is sent), the page at its top puts "Confirm Emergency Stop" below the fold (asserted, the positive control), and a scroll brings it into view. It is a control for "can be brought into view", not for the cap itself: with AO's lines after the confirmation, no state the side page can reach without a write puts more than the viewport above the button at 481 px or more (J-04's outcome lines and fallback need a Stop POST).
    - M2a fix round 4 (QA m2a4 LOW-10, Final Review m2a4 L-5): AO-L17b exercises the cap's own scrolling at 390x481, the smallest capped height. A failed Paper Bot read (failed at the network, nothing written) puts its note after the open confirmation, the stuck bar becomes taller than the viewport, the note is out of view at the bar's own top and in view once the bar scrolls inside itself; without the cap a sticky bar that tall could not be scrolled at all. Measured in the fix-round-4 harness: the bar overflows by 13 px (scrollHeight 493, clientHeight 480 at a 481 px viewport), the note is out of view by 2 px before the inner scroll (its bottom at 484 against the 482 px limit) and the bar's scrollTop is 4 after it. That makes AO-L17b a thin but deterministic positive control: if the margin disappears the check fails, it never passes falsely. The cap also gives `max-height: 100dvh` after the `vh` value, for phone browsers whose toolbar collapses.
14. **Where the Emergency Stop sits depends on the window width** (D-M2-6). Since the M2a fix round widened the ENGINE cue to 31.5 em (an old read says "last known" in its text), it is on line 2 below about 1378 px, starts line 2 from about 1378 to 1521 px, and is on line 1 from about 1522 px (computed from the reserved widths; not measured at those widths). No state change moves it: a failed Paper Bot read's "last known" note is now on the bar's message line, below the Stop's line, at every width (the earlier marks beside AUTO and SYSTEM moved the Stop at 820 px and below and between about 1312 and 1455 px; AO-L15f checks it at 390 px). Two cases remain:
    - classic, space-taking scrollbars when switching between a section that scrolls and MORE, which does not, as on main (the harness hides scrollbars);
    - with classic scrollbars, the bar's own reserved scrollbar gutter (item 13) makes the bar narrower, so these thresholds sit that much higher; it does not change with the bar's state.

    `html { scrollbar-gutter: stable }` would fix it, but it is a page-wide rule, so it is left to the owner.
15. **The sticky bar covers content scrolled to the top edge** (D-M2-7). A `scroll-padding-top` would offset it. Decide before M2b moves keyboard focus.
16. **ENGINE labels are a fixed copy** of the worker labels in `execution/activity.py` (D-M2-8). A new backend state shows "unknown", in amber, until AO's copy is updated.
17. **FEED staleness is deferred to AO-2** (FR-16). AO-5's scope names "a market-feed and staleness indicator". The FEED cue says whether the stream is connected, subscribed and answered (no data, unavailable), but it measures no data age: Trader View holds no server time for its bars. AO-2's freshness strip owns the data age.
18. **Keyboard focus across bar rebuilds** (FR-6), built in M2b (D-M2b-1, D-M2b-8; see below), first deferred to M2b. The ENGINE read time and the FEED title change at least once a minute on TRADE, so the bar's HTML is rebuilt; pointer presses are protected (`holding()`), but keyboard focus on the Stop or its confirmation is dropped. M2b owns focus and must keep it across rebuilds.
19. **The sticky bar above the legacy detail modal** (FR-7), deferred to M2b. The bar (z-index 30) paints above `.modal`, which has none; at phone width it may cover the modal's top and its close button. On desktop a tall modal (80vh, its top near 72 px at 720 px tall, `frontend/style.css:156-185`) may also sit under the bar once the page is scrolled (computed, not measured in a browser). M2b checks it at 390 px and on desktop.
    - Decided in M2b (D-M2b-2, option a): the bar stays above the modal, so the Emergency Stop stays reachable while it is open. Measured by arithmetic, the close button was under the bar at both sizes, so the modal is moved, not the bar: product_ui.js sets `--ao-bar-bottom` on `#detail-modal` from each bar render (the page header's bottom in the page plus the bar's height, at most the viewport), and product_ui.css, where the bar is sticky (481 px tall or more), gives the modal that top padding and its content `max-height: min(80vh, calc(100vh - var(--ao-bar-bottom) - 24px))`. AO-K09 shows the modal by its class and checks the close button and the Stop at 1280x720 and 390x844, page at its top and scrolled. Trade-off: the modal's content gets less height under a tall bar; at 481 px and close to it a bar that fills the viewport leaves the modal no room (below 481 px the bar is static and the modal covers it, as on main).
    - Corrected after the first M2b harness (AO-K09 failed at 1280x720 with the page scrolled to its end: the close button, at 400-428 px and clear of the bar, was covered by positioned page content, because `.modal` has no z-index of its own): one unconditional, declared `body.pui #detail-modal { z-index: 29; }` puts the modal above page content and below the bar (30) and the toast (50). The invariant is that the Emergency Stop stays above the modal at every measured point; the close button's reach comes second. AO-K09 now runs one check per size and names the element painted at the close button's and the Stop's centres (`elementFromPoint`).
20. **The bar's `role="status"` re-announcement** (Final Review m2a2 I-4), deferred to M2b with FR-6 (item 18). The bar is a live region and is rebuilt at least once a minute on TRADE (the ENGINE read time, the FEED title), so a screen reader may announce it again. M2b decides the live region together with keyboard focus.
    - Decided in M2b (D-M2b-3): `role="status"` is left unchanged (main's `mount` line is not edited). Recorded as an open accessibility item.
21. **The failed Paper Bot read note's scope** (Final Review m2a2 M-1, QA m2a3 M1, M2a fix rounds 2 and 3). PAPER, MARKET, SYSTEM (its level and its details) and AUTO are all built from the Paper Bot status read. The note names PAPER, MARKET, SYSTEM and AUTO, except under a fresh HALTED gate, whose text alone sets the SYSTEM segment: there it names PAPER, MARKET, AUTO "and the SYSTEM details other than the safety gate", whether the details are open or not. Its time is the first failure's, kept across a failed Paper Auto action, and cleared only by a read or an action that succeeded (Final Review m2a3 L-3).
22. **Paper Bot status before TRADE has opened** (Final Review m2a3 L-1). `paper_bot.js` polls only once TRADE has mounted its panel; before that the status is read by POSITIONS only (`loadPositions`, every 30 s while POSITIONS is shown, and not at all when the positions read fails). The bar says so on its message line, with no cadence (Final Review m2a4 L-3): "Paper Bot status: read on POSITIONS only, until TRADE opens". Making it poll earlier would add safety reads (AC9.3), so it is left as main has it.
23. **The Risk card when only the latch read is fresh** (Final Review m2a3 FR3-M1, m2a4 FR4-M1 and L-1; superseded by item 27). A fresh J-04 latch read makes the page "not uncertain" but validates the kill switch only. Whenever the full risk read is not itself fresh (under the overlay, and also when the stale view already shows the kill, where the overlay is off and no `latch` flag is set), the daily-loss and pause lines read "· last known, not confirmed by a current full risk read", with no time (a Stop or Clear POST body can replace the view without moving `lastGoodAt`, so no time is provably theirs), and the meter is dropped. The Emergency Stop line keeps only the latch read's own `activated_at`; the actor ("set by") and the reason come only from a fresh full view.
24. **A never-mounted Risk Controls panel, outside TRADE** (Final Review m2a3 L-4). Where the bar reads RISK STATUS NOT LOADED YET, SYSTEM's details, the Risk card's trading row and MORE say "Risk status not read on this page; it is read when TRADE opens." (AO's own wording in `uncText`; no main string changes).
25. **FEED STARTING** (Final Review m2a3 L-2): TRADE open but Trader View has not chosen its ticker yet (its boot awaits two reads first). The cue reads FEED STARTING, neutral, never "it starts when TRADE opens"; after the chart's own loading grace (`PENDING_GRACE_MS`, 8 s) since this page first saw that state, it turns amber (Final Review m2a4 L-4). The start time is noted in AO's own store on each render; no timer is added.
26. **Disabled-control reasons** (Final Review m2a3 L-7): a pending request is named as the control's own or another control's; Resume under a server UNKNOWN gets the specific reason, as Clear does. The ENGINE titles give loadBotActivity's real cadence: every 10 s, or every 2 s while a cycle runs.
27. **Invariant: a successful read from one source never refreshes or validates fields that came from another source** (owner's root-cause review of FR3-M1, QA-m2a3-M1 and FR4-M1, M2a fix round 4). Every field AO renders is shown as current only while its own source read is fresh; otherwise it is marked last known, with a time only when that time is provably the field's own. The sources, what each validates, and the matrix are in Appendix A. One accepted exception (QA m2a5 INFO-1): a Stop, Clear, Pause or Resume POST body that replaced the view while the full risk read is fresh (row R11a) is shown as current. It is the server's own answer, newer than the read, but `status()` cannot tell it apart, and a body that lands after a newer read (risk_controls.js applies only the latest action's body, not the latest view) could be older than that read; within the 65 s window this is accepted. The last-known wording names the "full risk read" (QA m2a5 INFO-2).
28. **M2b decisions (AO-8), D-M2b-1 to D-M2b-11** (the Coordinator's M2b brief):
    - **D-M2b-1, keyboard press protection.** Main's pointer rule (a pointerdown in the bar or the Risk card sets `state.pressAt`; `holding()` defers re-renders for at most 1 s) is mirrored for the keyboard: a Space keydown on a button there sets it, its keyup or a focusout releases it (only a hold the keyboard code set, compared by its own timestamp since m2bf; a pointer's hold is left to main's listeners). Enter is not held: its click fires during keydown itself, so a hold would only defer that click's own render.
    - **D-M2b-2, FR-7:** option (a), see item 19.
    - **D-M2b-3, I-4:** `role="status"` unchanged, see item 20.
    - **D-M2b-4, the phone bar:** not compacted in M2b (about 209 px at 390 px, item 13).
    - **D-M2b-5, the POSITIONS Details button:** a native button in each card; its click bubbles to the card's own listener, so it triggers the same user-initiated `openPosition` read as a mouse click. The harness never presses it.
    - **D-M2b-6, the legacy pill:** one declared rule, in both CSS guards; nothing else is hidden. Its text keeps updating (app.js), and the AI usage pill stays. Narrowed in m2bf (Final Review m2b L-6, FR-L-6): `body.pui #status-pill.ok { display: none; }` hides only the "Live · …" state; the pill is also the page's "Backend unreachable" and "Alpaca API key not configured" indicator (class error, `app.js:383-391`), and those stay shown. AO-K08 follows whichever state the harness world shows (ok hidden, error shown with its text); AO-K08b forces the error state (GET `/api/health` failed at the network) and AO-K08c the ok state (that GET answered by the side page's own interception, a display-only answer, no write); Node pins the rule itself.
    - **D-M2b-7, Alt+1..4:** `e.code` Digit1-4 with Alt alone, never in a text field, on a repeat, or while any confirmation is open: the shell's, or a legacy panel's armed second click (`RiskControls.state.confirmClear`, `PaperBot.state.confirmEnable`, read only).
    - **Escape with Ctrl, Alt or Meta** does nothing, as built in M2b (its Escape branch required no Alt, Ctrl or Meta; Shift is allowed) and unchanged in M2c (Final Review m2c L-9).
    - **D-M2b-8, focus scope:** the bar, the Risk card, POSITIONS and ACTIVITY only. A confirmation that opens takes focus on its Cancel, never its Confirm; when it closes focus goes back to its opener; a rebuild that drops focus gives it back to the same control (a Confirm's lost focus goes to its Cancel); focus anywhere else is never taken.
    - **m2bf (Final Review m2b L-1, L-2, L-3; QA m2b LOW-3), the owner's fix round after M2b:**
      - **Escape during a held press (FR-L-1, AC-1a, the default rule).** While a press is held in the bar or the Risk card (`state.pressAt` is set: main's pointerdown until its pointerup, or the keyboard's Space hold until its keyup or a focusout), Escape does nothing: no close, no render, no `preventDefault`. The dialog stays and the held press decides. Before, Escape cleared the confirmation's state while the re-render waited for the hold, so the dialog stayed live and a mouse-up on Confirm still acted: "Escape closes" was false there. A true cancel (AC-1a′) is not proposed: the re-render waits for the hold by main's design, so any close during the hold either changes state the screen does not show or needs the hold released early. Once a Confirm click has run, its own dialog is already closed (every Confirm path closes it first, `onAction`), so Escape there changes nothing and shows no message (AC-1b; wording per Final Review m2bf L-2). With no press held, Escape closes as in M2b (AC-1c). **The limit (Final Review m2bf L-1, owner decision b):** the held-press rule has no time bound, by design. If a release never reaches the page (a scrollbar drag, the operating system taking the pointer capture), Escape stays inert until the next release; Cancel stays available and the confirmation expires after 20 seconds. Since M2c (D-M2c-4) the same stale press also makes `?` and Escape-to-help inert; the help's Close and Keyboard help buttons still work, and the help has no expiry of its own (Final Review m2c L-9). The rule is unchanged; it stays a documented LOW for a future dedicated review if evidence shows it needs improving. AO-K10a to AO-K10e record and assert the ordering in a side page without ever releasing a press on Confirm: the mouse case's and the keyboard case's states after each step (a, c), each case's measured event order (b, d) and nothing sent, with no POST attempted in the CDP Network log (e).
      - **A held Enter (FR-L-2, AC-2).** A repeated Enter keydown on a button in the bar or the Risk card is ignored (`preventDefault`): holding Enter on the Stop opens its confirmation once and never toggles it. The first Enter keeps its native click (AO-K11).
      - **Focus rules (FR-L-3).** (a) Focus is given back after a rebuild only if it was inside that host before it: a confirmation that times out while focus is on the page body never moves focus. (b) A confirmation whose kind changes (the Risk card's Stop, then Enable Paper Auto) takes focus on its new Cancel. (c) The keyboard hold records its own timestamp, and its keyup or focusout clears `state.pressAt` only while it still holds that timestamp, so a pointer's hold that started meanwhile is never ended by the keyboard code (QA m2b LOW-3).
    - **D-M2b-9, the Paper Bot age before TRADE opens:** "this read seen at HH:MM UTC", AO's own observation, never "read at" (Appendix A.2).
    - **D-M2b-10, the run order:** Node, then a checkpoint, then one harness.
    - **D-M2b-11, harness presses:** confirmations are opened with one real first press, never a `ProductUI.state` write; each such press asserts no POST, no latch read, no socket frame and a null outcome; Confirm is never clicked or released on (AO-K10 holds a press on it, a mouse button and then Space, and releases them off it; Final Review m2bf L-4); Details, Clear, Pause, Resume and Paper Auto are never pressed.
    - **The phone pass** adds only 44 px section buttons below 600 px; AO-K04 measures overflow at 390 px. **AO-L17** now takes its viewport height from a measurement (the confirmation's bottom with the page at its top, less 16 px, at least 481 px), because hiding the legacy pill changed the header's height.
29. **M2c, Keyboard Shortcuts & Accessibility Help (AO-8b, the owner's request; D-AO8b-1, D-AO8b-2, D-M2c-1 to D-M2c-14; the m2c1 fix round).** Frontend display and focus only.
    - **Access (D-AO8b-1, D-M2c-1).** A "Keyboard help" button at the end of the section bar, in its own span, so it shows in every section (`.pui-tools` shows only in TRADE), and the `?` key. Both only open the help. `?` is ignored in a form field (any input, a checkbox included, a dropdown or a text area) or an editable field (and during IME composition), while any Trading Terminal confirmation is open or a legacy panel's button is armed for its second press, while the stock detail window is open (m2c1, Final Review m2c L-4: `#detail-modal` without app.js's `hidden` class, a read), while a press is held, on a repeat, with Ctrl, Alt or Meta (Shift, which `?` needs, is allowed), and while the help is already open (D-M2c-7: it never toggles). Escape with Ctrl, Alt or Meta does nothing, as in M2b.
    - **One key table (AC8b.2).** `aoKeyTable()` holds every key the page answers to: Escape, Alt+1..4 and `?` (the shell's) and `/` (Trader View's own handler, `trader_view.js:104-110`, listed with its real rules: it also works in a dropdown and while a confirmation is open, and only moves focus; D-M2c-8). `aoKeyAction` now reads the shell's rows: a row's ignored codes (`aoKeyIgnored`) make the key do nothing, and the help shows the same codes in words (`aoKeyIgnoredText`). It still returns only escape, nav or help. Field Enter handlers (chat, Strategy Fit, the scanner) are not shortcuts and are not listed (D-M2c-11).
    - **The panel (D-M2c-2, D-M2c-10).** One static panel, `role="dialog"`, `aria-modal="false"`, named by its title, inline directly after the section bar, with no position and no z-index, so the sticky bar (z-index 30) and its Emergency Stop always paint above it; closed by default (`hidden`). It is built with `createElement` and `textContent` only, from the table, with a Close button, plain focus guidance and the owner's fixed safety statement (D-M2c-9, one constant: `aoHelpSafety()`). No read, write, storage, timer, socket, animation or transition.
    - **Escape and focus (D-M2c-3 to D-M2c-6).** Escape closes the status bar's confirmation first, then the Risk card's, then the help; the help stays open while a confirmation opens and closes. A held press blocks all three; m2bf's guard line stays as the second layer. When Escape closes the help, focus goes back to its opener only if focus was inside the panel or lost; otherwise it stays. Close and the Keyboard help button always return focus to the opener; an opener that has left the page, or one that does not take focus (in a section now hidden, m2c1, Final Review m2c L-3), gives the Keyboard help button, and a Confirm is never an opener. Alt+1..4 still works with the help open and leaves it open. The help's focus sentences state these rules with their conditions (m2c1, Final Review m2c L-3 and QA m2c LOW-2): a rebuild keeps focus on the same control only if it is still there (a focused Confirm's goes to its Cancel); Escape returns focus to a confirmation's opener only when focus was in that confirmation's own area (the status bar, or the TRADE cards).
    - **A held Enter after the help closes (D-M2c-14; reworked in m2c1 to the Final Review m2c L-2 rule).** `aoHelpClose` sets `aoStore().helpClosedDuringKey`; a first (non-repeat) Enter keydown clears it; a repeated Enter with it set is stopped (`preventDefault`). So once the help has closed during a held Enter, however it closed (that Enter on Close or Keyboard help, or a mouse click mid-hold), the repeats never reach the element focus returned to, which can be a legacy one-press button. The Keyboard help button now acts once too (the m2c edge, which reopened the help once, is gone). A held Enter during which the help did not close is unchanged: m2bf FR-L-2's bar and card guard (still first and byte-identical), legacy buttons' own repeats (D-M2c-12) and fields' repeats. No keyup handling and no timer: a repeat always follows its own first keydown. The help's text makes no claim about holding Enter.
    - **Out of M2c (D-M2c-12).** Holding Enter on a legacy panel's button is not measured in M2c and the help makes no claim about it; the Coordinator records it for the owner.
    - **Verification.** Node `ao_m2_keys` (D-M2c-13): the exhaustive key grid against an independent oracle, the ignored words against the behaviour both ways, the panel's rows against the table, the safety text word for word, the `/` handler pinned byte for byte, the wiring and the CSS. The harness: AO-K12 to AO-K12i (open by mouse and by `?`, Escape and focus return, the confirmation and held-press priorities, the Stop visible at 390, 768, 1280 and 1920 px with the help open, including with the panel scrolled under the stuck bar as the positive control (m2c1 L-5), the list against the page's table, a held Enter on Close with a harmless opener after a positive control showing that CDP's repeats click a focused button (m2c1 L-6), nothing sent, and an opener in a section that is then hidden (m2c1 L-3)).

30. **P1, Chart and Trade Layout** (the owner's roadmap `TASK_AO_UI_ROADMAP_P1_P5_2026-11-22.md`, the binding `CHART_UX_DESIGN_NOTE_2026-11-22.md`, decisions D-1 to D-16 and H1b). Frontend display only; no control, execution, risk or broker change.
    - **Timeframes.** A `radiogroup` of five buttons (1H, 1D, 1W, 6M, 1Y) in a chart header above the frame; 1D by default. The only source is 1-minute bars: Trader View's stream plus one `GET /api/terminal/candles/{symbol}?limit=2000` per symbol switch (cached; a read under 60 s old is reused; a timeframe switch with history cached makes no request; 6M and 1Y read nothing). No subscription, socket or POST is added. On real data: 1H is the 60 one-minute slots ending at the current minute ("N of 60 minutes have bars", extended hours named); 1D is the regular session (09:30–16:00 New York) of the newest date that has one ("Today" or "Last session · Fri 21 Nov"); 1W is the newest five such sessions in 15-minute buckets aligned to New York boundaries (O first open, H highest, L lowest, C last close, V sum; a missing minute stays missing; the last bucket is "in progress" only while the clock is inside its 15-minute window), with the text "1W · showing <from> → <to> ET · k of 5 trading days have bars", then " · first day from HH:MM" when the first shown minute is after 09:30, then " (the chart reads the latest 2000 one-minute bars, extended hours included; the feed keeps about 5 calendar days)" (m3p1b F5: the page's own 2000-bar read is the usual limit, and k counts the dates that have at least one regular-session bar), and a PARTIAL WEEK badge below five. The simulator has no exchange sessions (its minutes run around the clock, D-3), so there 1D is its newest 390 minutes and 1W all its minutes, each labelled SIMULATED; the session rules are proven in Node. **6M and 1Y have no daily source**: zero bars and the UNAVAILABLE overlay ("… no 6-month chart is shown, and none is substituted", Show 1D).
    - **No relabelling (D-16).** `trader_view.js` draws only what `product_ui.js`'s attached view returns (`aoAttach`); a view that throws or answers anything but a list draws nothing. Live candles go through the same view: 1H and 1D update the minute, 1W folds it into its bucket, 6M and 1Y draw nothing. Node `ao_chart_tv` drives the real `onmessage` against a stubbed page and chart; the harness compares `series.data()` with a Python oracle (AO-C02, AO-C04).
    - **States.** Overlays inside the fixed frame, in this order: UNAVAILABLE (6M, 1Y), main's own empty state (`chartModel` CLOSED, NO_DATA, DISCONNECTED: AO adds nothing), ERROR ("Couldn't load chart history (…). Nothing shown is from another timeframe." with Load again, one manual read), ERROR for a read with no answer (m3p1b F3: from 15 s, `AO_HISTORY_WAIT_MS`, evaluated by the existing 2 s tick's render, no new timer: "Chart history did not arrive within 15 s." / "Nothing shown is from another timeframe." with Load again; nothing re-reads by itself, a switch away and back lands on the same state), LOADING (after 8 s, `PENDING_GRACE_MS`, it says so), EMPTY, OK. Load again is re-checked by its handler against the clock: on a timed-out read it raises that symbol's read generation, clears the in-flight flag and the redraw sends exactly one new GET through the same guard; inside the deadline, with history cached or for 6M and 1Y it sends nothing. A superseded read's late answer, success or failure, is ignored entirely (no cache, no error, no flag, no repaint; only the page's count of superseded unanswered reads goes down); an answer before any Load again is accepted. At most two outstanding unanswered reads (the owner's rule): while one superseded read on the page has not answered, the timed-out state has no button and says "Load again is not offered while an earlier chart history read on this page has not answered.", and the handler refuses; once that read answers (its answer still ignored) the button returns, so a Load again chain never has more than 2 unanswered reads. The GET stays a GENERAL read under `stop_priority.js`, so an Emergency Stop's preempt aborts it. STALE is a header badge (D-12): the stream not connected, or the newest bar ended more than 5 minutes ago by this browser's clock while it is from today's regular session and the session is open by the clock (no holiday calendar; a holiday or a closed market is never STALE). AO's states never toggle `body.pui-chart-empty`; main's zero-candle compact layout (250 px, pinned) is unchanged.
    - **Legend and labels.** An OHLCV legend follows the crosshair (the hovered time only reaches `product_ui.js`); the axis and crosshair are labelled in New York time (D-7). The clock decides the two live labels (m3p1b F2): "· current minute" only for the newest bar, not final, whose minute is the clock's current minute; "· in progress" only for the last 15-minute bucket while the clock is inside its window. A bar from an earlier minute, a closed bucket or a closed market shows its time only; with no clock neither label shows. The quote row's "1m" label is hidden in the default layout; the footnote reads "Candles are built from 1-minute bars; volume below."
    - **Layout (default layout only, D-8).** `#tv-body` becomes a grid; `#pui-cards` is re-hosted by `display: contents` (no node moves, so `#pui-cards + #pui-bot-activity` holds). The chart workspace comes first with a fixed frame `clamp(420px, 62vh, 820px)`; the rail beside it holds the Risk card first (D-1), then Position; the Agent card sits under the chart in the chart column and stays the widest card (H1b); Bot Activity and Decision Flow follow below. At 1500 px and wider the watchlist is a 200 px column; from 1101 to 1499 px it folds into a "Watchlist ▾" button; at 1100 px and below one column: chart, watchlist, Risk, Agent, Position (m3p1b F1, the owner's order; 1101 px and wider is unchanged). **Expand** (`aria-pressed`, not stored) gives the chart the full width at the same height, hides the watchlist and moves the cards below the chart in the order Risk, Agent, Position (D-6, F1); it is disabled while a status bar or Risk card confirmation is open, and Escape ends it after the confirmations and the help. Expand exists only in the default layout (m3p1b F4): in View details its button is hidden (`body.pui:not(.pui-collapsed) .ao-chart-exp { display: none; }`), `aoChartExpand(true)` is refused, and the key context's `expanded` is false, so Escape never acts on it there; an Expand already on stays on, so going back to the default layout shows what the user left. View details keeps the Stage 5.5 three-column layout.
    - **Keys (D-15).** On the selector, Left/Up, Right/Down, Home and End choose a timeframe; ignored while any status bar or Risk card confirmation is open, on a repeat and with Ctrl, Alt or Meta. Both rows are in the one key table and the keyboard help.
    - **Stored choice (D-14).** `localStorage["pui.chart.timeframe"]`, read once and written on a choice, each inside try/catch (the only two storage lines); anything outside the allow-list or a storage error gives 1D; 6M and 1Y are restored as chosen. Nothing is sent.
    - **Known limit (D-10, LOW).** The visual order differs from the DOM and keyboard tab order: the cards and Bot Activity precede the chart in the DOM, so Tab reaches the Risk card and Bot Activity before the watchlist and the chart header. A DOM move would break the pinned `#pui-cards + #pui-bot-activity` order and main's own placement code. Also recorded (LOW): main's harness check named "Bot Activity right below the TRADE cards" still holds by DOM adjacency, while Bot Activity now appears below the chart.
    - **Verification.** Node `ao_chart_tf` and `ao_chart_tv` (m3p1b: the clock cases of both live labels, the state table with the 15 s deadline and the cap, and, under a stubbed clock and a controllable fetch, the timeout, exactly one GET per Load again, late old answers ignored, the cap, and "6M stored, then the first switch to 1D with no cache = exactly one GET"); harness flow `ao_chart_timeframes` (AO-C00 to AO-C13 and AO-C03c-15s: the oracle per timeframe, the frame's box across every timeframe and state with main's compact state as the positive control, the request and frame log, the layout and the bar's Emergency Stop at 390, 768, 1280, 1400 and 1920 px with the narrow order Risk, Agent, Position, Expand with the same order and the bar's Stop hit-testable, the arrow keys, the legend, Expand only in the default layout (AO-C13), a read held past 15 s with Load again and a late answer ignored (AO-C03c-15s), the stored choice with an invalid value and a throwing storage).

31. **P2, Portfolio overview** (the owner's roadmap `TASK_AO_UI_ROADMAP_P1_P5_2026-11-22.md`, the binding `TASK_AO_P2_SCOPE_AND_DESIGN_2026-11-22.md`, decisions OD-P2-1 to OD-P2-6 and OD-P2-8, option (a) each). Frontend display only; no request, control, execution, risk, broker or backend change.
    - **Placement.** One AO section, `#ao-pf` "Portfolio overview", created by `aoPfEnsure` with `insertAdjacentElement("beforebegin")` on main's `#pui-positions` (the declared alias line), so main's 30 s rebuild of that host never touches it. Main's POSITIONS blocks stay unchanged below it (OD-P2-2 a).
    - **Inputs.** Memory only, the payloads main's POSITIONS cycle already holds: `state.posData` and `state.error` (the executor's positions; a failed read keeps the old data, which AO labels with its own first-shown time), `state.acctPos` / `acctPosError` (the Alpaca PAPER account's positions), `state.unified` / `unifiedError` / `unifiedBusy` / `unifiedReadAt` (the unified payload) and the Paper Bot status (`exec()`). No GET, POST, timer, listener or socket frame is added; finding 1 above is why the unified route gets no extra call.
    - **Trigger (OD-P2-6 a).** `aoTick`'s one added line calls `aoPfTick()`: only while `state.section` is POSITIONS, and a rebuild only when one of its inputs is a different object or value than at the last build (identity compare), so at most a few rebuilds per 30 s cycle, up to 2 s after the data lands. A failure shows "Portfolio overview could not be displayed (…)." and is not rebuilt until an input changes; main's POSITIONS and the bar are unaffected.
    - **Blocks.** A: heading and note ("Read only. Every value is the server's. Nothing here places, changes or cancels an order. Times UTC."). B: four source cards (the Alpaca PAPER account, the user-managed account, the bot records, the unified view), each with its state, its time and the server's message; STALE and STARTING amber; a source without data "unknown, not zero"; loading "Reading… (started HH:MM UTC)". C: the money summary: PAPER and the user-managed account's equity in two cells, never one value; the known invested value with the server's measure ("(known sources only)" when partial; for a SYNTHETIC source a neutral measure, never the word REAL); by ownership in four fixed cells ("none" when the source is known, "unknown, not zero" when it is not); by account type, largest, top 5, unvalued rows. D: four ownership tables in a fixed order, never merged (OD-P2-1 a): Bot-managed (BOT and BOT_ENTRY; the executor's open records without an account row are listed too), Not opened by the bot (EXTERNAL, with the server's text, the manual-order line and the R3 line, OD-P2-5 a), Needs a look (NEEDS_REVIEW), User managed (read only); any other ownership value gets its own "Unrecognised ownership" group; the same symbol in two accounts stays two rows in two groups. E: exposure in three folds (by symbol with the server's own weight and the per-account breakdown, by sector with the unclassified value, the server's warnings verbatim); a fold's open state survives a rebuild (read before clearing, no listener). F: the P/L footnote.
    - **P/L (OD-P2-3 a, OD-P2-4 a).** Bot rows show two labelled columns: the executor's value by `pnl_status` (main's `positionModel`: VERIFIED shows `pnl_display`, UNVERIFIED "P/L unverified", UNKNOWN or unpriced "unknown", missing "P/L unknown") and the broker-reported value with its source and time; the user-managed rows show the gateway-reported value with its source and time. A null reads "not reported", never 0.00. No total, no subtotal, no sum of any kind: closed trades are status counts only.
    - **Security.** Built with `createElement` and `textContent` only (no markup string, no `innerHTML`), so the XSS-01 raw list is unchanged; server strings reach `dataset` on AO's own nodes only for the tests; table lookups by a server value use own keys only (`aoPfPick`), so a value such as `constructor` is text. The AO lines never name the user-managed broker literally (the panel freeze's script ban); its name comes from the server's own labels.
    - **Fixture hook (OD-P2-8 a).** `aoPfForce(payloads | null)` puts an in-memory fixture in place of the inputs and renders at once on POSITIONS; `null` brings the page's own payloads back. No request.
    - **CSS.** Appended, `.ao-pf-*` subjects under `body.pui` only, in-flow (no position, z-index, negative margin or hide); the source cards wrap (`flex: 1 1 14em`, one per row below 600 px); the tables reuse main's `.pui-acct-table`, which scrolls inside itself.
    - **Known limits.** Manual paper orders placed in this app are not told apart from other external positions by the server (finding 2; stated in the External group). Restart Recovery R3 does not exist at this commit (finding 3; the R3 line says so). The unified rows carry no per-row quote quality for the user-managed account (finding 6). The account and unified snapshots are read at different moments; each table names its source and time.
    - **Verification.** Node `ao_p2_portfolio` (grouping, P/L labels and the no-sum detector with its mutation control, every source state, PAPER and REAL equity apart, SYNTHETIC never REAL, exposure strings exact, hostile payloads, the trigger with identity compare, fold keeping, the contained failure and the fixture hook against a fake page, the source rules and the CSS); harness flow `ao_portfolio_center` (AO-P00 to AO-P05: the live page with no user-managed source, one 30 s POSITIONS cycle's request log, three fixtures (loaded, stale, unavailable) with hostile strings, the bar's Emergency Stop and no sideways scroll at 390, 800, 1100, 1280 and 1920 px, the live page again; screenshots `ao_p2_live_1920`, `ao_p2_live_390`, `ao_p2_fixture_loaded`, `ao_p2_fixture_stale`, `ao_p2_fixture_unavailable`).

## Appendix A. Sources and freshness of the Risk card and status bar fields (M2a fix round 4, item 27)

### A.1 Sources (traced in `risk_controls.js`, `stop_priority.js`, `paper_bot.js` and `product_ui.js`)

| Source | Sets | Its own time | Carries | Validates |
|---|---|---|---|---|
| Full risk read, `GET /api/execution-safety` (`risk_controls.js` `read`, :157-171) | `state.data` (applyView), `readOk`, `lastGoodAt`, `error` | `lastGoodAt` (set on a good read only) | the whole view: state, label, reason, `daily_loss`, `no_new_entries`, `kill_switch` (active, activated_at, activated_by, reason), events | the whole view, while `now - lastGoodAt <= STALE_MS` (65 s) and the last read did not fail (`readOk`; `status().error` is set exactly then) |
| Latch read, `GET /api/execution-safety/latch` (`latchRead`, :175-194), during a Stop press only | `latchKill = { active, at, activated_at }` when it says saved; null when it says not saved; `latchLast` | `latchKill.at` | the kill switch's active flag and its `activated_at` only | the kill switch only, for `STALE_MS` (`latchFresh`, :89) |
| Stop or Clear (or Pause, Resume) POST body (`simpleAction` :258, `stopFlow` :284) | `state.data` via `applyView(view, false)` | none: `lastGoodAt` does not move | a whole view, from the server at POST time | nothing in `status()`; the page cannot tell such a view from the last read |
| Cached last good view | `state.data` kept | `lastGoodAt` | the last view | nothing once stale |
| Failed full read | `readOk = false`, `error` | none | nothing (the old view stays) | nothing; the page is uncertain unless the latch is fresh |
| Aborted read (J-04 preempt, `stop_priority.js` :148 aborts this tab's general reads) | the same as a failed read for that reader | none | nothing | nothing |
| Paper Bot status, `GET /api/execution/status` (`paper_bot.js` `refresh` :192-197; also via `loadPositions` before TRADE) | `PaperBot.state.data` (a new object on success; the same object on failure), `error` | none (AO notes the first failure's time in its own store) | PAPER, MARKET, SYSTEM's executor items, AUTO | those four segments and SYSTEM's details below the safety gate line |
| Paper Auto action POST (`act` :198-204) | `state.data` only when the reply has `mode`; `error` on failure | none | a status | the same fields as the status read, when applied |
| Bot Activity, `GET /api/execution/activity` (`loadBotActivity`) | `state.botAct`, `state.botConn.okAt` / `error` | `botConn.okAt` | the ENGINE cue's fields and the Agent card's "Executor's own result" | both, while the read did not fail and `okAt` is at most 30 s old (FR-2; Final Review m2a5 L-3 for the Agent card) |

`status()` (:108-116) exposes `uncertain` (= stale and no fresh latch), `lastGoodAt`, `error`, `latchKill`, `latchShown` (the overlay), `outcomes`, `now`; it exposes neither `stale()` nor `STALE_MS`, so AO mirrors the 65 s in `aoRiskFullFresh` and a Node test pins it against `risk_controls.js`. Timing: `STALE_MS` expiry makes the page uncertain unless a latch read is fresh; `latchFresh` expiry makes it uncertain unless a full read is fresh; a full read landing after a latch read that shows the kill keeps the latch (:137) and makes the view fresh; one that shows the stop cleared drops the latch. A second Stop press sets `outcomes.stop` PENDING and clears `latchLast` (:275-276) until its own latch reads count.

### A.2 Matrix (Risk card and bar fields AO renders)

Cells: **C** current, **LK** last known (no time unless named), **—** hidden. "Before" marks cells the m2a4 code rendered differently from the invariant. "SYSTEM note" is the failed Paper Bot read note's SYSTEM scope; "set by" and "reason" are the kill line's view parts; "since" names whose `activated_at` is used.

| Row | Full read | Latch | Last view shows the kill | Daily loss | Meter | Pause | Kill line | Since | Set by, reason | SYSTEM note |
|---|---|---|---|---|---|---|---|---|---|---|
| R1 | fresh | none | no | C | C | C | — | — | — | SYSTEM whole (details only under a fresh daily-loss HALTED) |
| R2 | fresh | none | yes | C | C | C | C | view's | C | details only (fresh HALTED) |
| R3 | fresh | fresh | yes (no overlay) | C | C | C | C | view's | C | details only |
| R4 | fresh | fresh | no (overlay) | C (before: LK with lastGoodAt) | C (before: —) | C (before: LK) | C | latch's (before: latch's, else the view's) | — | details only |
| R5 (FR3-M1) | stale | fresh | no (overlay) | LK (before: LK "from the full risk read at" lastGoodAt, not provably its time) | — | LK (before: same time claim) | C | latch's | — | SYSTEM whole (before: details only) |
| R6 (FR4-M1) | stale | fresh | yes (no overlay, no `latch` flag) | LK (before: **C**) | — (before: **C**) | LK (before: **C**) | C | latch's (before: the stale view's) | — (before: **C**) | SYSTEM whole (before: details only) |
| R7 | stale | none | either | "unknown while uncertain" | — | — | — | — | — | SYSTEM whole |
| R8 | stale | expired | either | as R7 | — | — | — | — | — | SYSTEM whole |
| R9 | failed (error), lastGoodAt recent | none / fresh | yes | as R7 / as R6 | — | as R7 / LK | — / C | — / latch's | — | SYSTEM whole |
| R10 | never | fresh | no view | — | — | — | C | latch's | — | SYSTEM whole |
| R11a | POST body over a fresh read | none | yes | C | C | C | C | view's | C | details only |
| R11b | POST body over a stale read | fresh | yes | LK, no time (before: **C**) | — (before: **C**) | LK (before: **C**) | C | latch's | — (before: **C**) | SYSTEM whole |
| R12 | stale | said "not saved" (null) | either | as R7 | — | — | — | — | — | SYSTEM whole |
| T6 | any | second press pending | any | per its row | per its row | per its row | — (the press's own outcome line speaks) | — | — | per its row |

Paper Bot note column (status read, `aoTrackPaperBot`): a fresh read: no note; a failed read: "last known · read failed at" the first failure's time; a failed action after it: kept; a read that succeeded (a new data object), even with a failed action in the same render gap (QA m2a4 I-3, before: the note stayed): cleared; a new failure over newer data: its own time; before TRADE opens: "read on POSITIONS only, until TRADE opens · this read seen at HH:MM UTC" (M2b, Final Review m2a5 L-2, before: no age at all). The time is when this page first saw the current data object (AO's own observation, at most one 2 s render after the read landed), so it says "seen", never "read at".

### A.3 Disabled-control reasons on the Risk card (M2b, Final Review m2a5 L-1)

The reason beside a disabled Resume or Clear quotes the gate's UNKNOWN state, a field of the full view. It reads "it reports the status as unknown" only while the full risk read is itself fresh (R1-R4, R11a with an UNKNOWN view); when the page is certain through the latch alone (R5, R6, R9 with a latch, R11b, with a stale view whose state is UNKNOWN) it reads "the last full risk read reported the status as unknown" (before: the present tense). The pending-request and panel reasons come from the panels' own in-memory flags and are current.

### A.4 Bot Activity fields (M2b, Final Review m2a5 L-3)

| Row | Bot Activity read | ENGINE cue | Agent card "Executor's own result" |
|---|---|---|---|
| E1 | at most 30 s old, last read succeeded | C, with the read time | C |
| E2 | over 30 s old | "last known", amber | "last known: the Bot Activity read is over 30 s old" (before: shown as current) |
| E3 | the last read failed, a payload kept | "last known", amber | "last Bot Activity read failed; this is the earlier read" |
| E4 | never read | "ENGINE —" (or "read failed") | "Not loaded" |

Outside AO's lines (residual 9, Final Review m2a4 and m2a5 L-4): main's own text renders the shown view as main does, and AO changes none of it. Under the latch alone (R5, R6, R9 with a latch, R11b) these show the stale full view's fields with no last-known mark: the SYSTEM segment text (`systemModel`, `product_ui.js:236`, for example "RISK STATUS UNKNOWN" from a stale UNKNOWN view), the SYSTEM details' safety gate line, the Risk card's detail lines (`riskModel`, `:266`), the Resume-or-Pause choice on the trading row (`controlsModel`, `:299`) and the legacy Risk Controls panel (QA m2a4: main's J-04 panel treats the view as fresh too). There the failed Paper Bot read's note names SYSTEM whole ("PAPER, MARKET, SYSTEM and AUTO show the last read"), which over-includes the latch-validated kill rather than claiming the gate line is current.
