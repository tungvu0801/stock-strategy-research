# Feature map: the trading terminal

This is the inventory of what the terminal does, built from a read-only audit of main `96d3a766` (2026-11-13, nine independent readers). Each row has a **base** status and the **AO action**, plus an **after** column filled in per milestone (see `VERIFICATION_LEDGER.md` for the evidence).

**Status values:**
- **existing**: works as described.
- **partial**: works with a gap that is named.
- **missing**: does not exist.
- **out of scope**: a dependency the owner decides (`DESIGN_AO_TRADING_TERMINAL_UI.md` section 6).

## Product shell and layout

| Capability | Base | Evidence | AO action | After |
|---|---|---|---|---|
| Four sections (TRADE, POSITIONS, ACTIVITY, MORE) over the legacy tabs; TRADE is the default | existing | `product_ui.js` NAV / `go()` | keep | |
| Status bar (PAPER · MARKET · SYSTEM · AUTO, Emergency Stop never disabled) | partial: it scrolls out of view on long pages | `product_ui.css` `.pui-status` is not sticky | AO-1/AO-5 sticky bar (M2) | built in M2a: sticky above 480 px of viewport height (it scrolls with the page below that), reserved widths keep the Stop still (AO-L01, AO-L05, AO-L15) |
| Hash routes and legacy deep links | partial: other modules' cross-navigation leaves a stale hash | `product_ui.js` `go()` / `syncNav` | AO-1 keep the hash and section in sync (M2) | |
| Browser Back/Forward between sections | missing (`replaceState` only) | `product_ui.js` `go()` | AO-1 `pushState` / `popstate` (M2) | |
| Document title per section | missing | static `<title>` | AO-1 (M2) | |
| Fold state across the 30 s POSITIONS/ACTIVITY rebuilds | partial (folds close) | `renderPositions` / `renderActivity` | AO-1 (M2) | |
| Resizable panels, saved layouts | missing | `.tv-grid` fixed and pinned | out of scope (pinned CSS) | |
| Pop-out or second-monitor pages | missing | no `window.open` and only two HTML pages allowed (CSP tests) | out of scope (decision 5) | |
| Wide screens (1920 px and above) | missing | no shell media query above 1500 px | AO-1 CSS (M2) | |
| Phone widths (below 600 px) | partial (not verified below 768 px) | harness widths | AO-8 (M2) | built in M2b: 44 px section buttons below 600 px; no horizontal scroll and the Stop and navigation visible at 390 px (AO-K04); the bar is not compacted (D-M2b-4) |
| Focus ring, focus management, Escape for confirmations | missing | no focus rules in `product_ui.css`; no Escape handler | AO-8 (M2) | built in M2b: a 2 px ring on the shell's controls (AO-K01); Escape closes the shell's bar and Risk card confirmations, focus on Cancel when they open and back on the opener when they close (AO-K03, AO-K03b); focus kept across the bar's, the Risk card's, POSITIONS' and ACTIVITY's rebuilds (AO-K07; Node ao_m2_keys); a Space press on a bar or card button holds the re-render like a pointer press (D-M2b-1). The legacy panels' two-click confirmations stay D-M2-1 |
| `aria-current`, accessible dialog names | partial | `.active` class only | AO-8 (M2) | built in M2b: aria-current="page" on the active section's button, the confirmation dialogs named by their title and described by their text (AO-K05) |
| Reduced-motion support | missing | pulse, shimmer and flash animations with no media query | AO-8 (M2) | built in M2b: the pulse, shimmer and flash animations and the two transitions stop under prefers-reduced-motion (AO-K06) |
| Section keyboard shortcuts (non-trading) | missing ('/' ticker search only) | `trader_view.js` | AO-8 (M2) | built in M2b: Alt+1..4 for TRADE, POSITIONS, ACTIVITY and MORE (e.code), never in a text field or while any confirmation is open (AO-K02; Node ao_m2_keys, exhaustive: no key reaches a trading or safety action); M2c: `?` opens the keyboard help, and all keys come from one table (see the help row) |
| Contradictory legacy "Live · AI enabled" pill beside PAPER | existing defect | `app.js` (frozen) | AO-8 hide in the shell (M2) | built in M2b, narrowed in m2bf (FR-L-6): only its ok state ("Live · …", class ok) is hidden in the product shell by one declared rule; its error states ("Backend unreachable", "Alpaca API key not configured", class error) stay shown (AO-K08 by the observed state, AO-K08b the error state, AO-K08c the ok state) |
| Keyboard-operable POSITIONS cards | missing (click only) | `positionsHtml` | AO-8 (M2) | built in M2b: a native Details button per card, named for its ticker; its click is the card's own (the same read a mouse click makes, D-M2b-5) |
| The sticky bar above the legacy detail modal | defect from M2a (FR-7) | `style.css` `.modal` | AO-8 (M2b) | built in M2b: the bar stays above the modal (the Stop reachable) and the modal starts below the bar, so its close button is clear (AO-K09 at 1280x720 and 390x844) |
| Keyboard Shortcuts & Accessibility Help | missing | no help; the keys are documented nowhere in the page | AO-8b (M2c, owner request) | built in M2c: a "Keyboard help" button at the end of the section bar in every section and the `?` key (ignored in form fields, with any confirmation, an armed legacy button or the stock detail window open, with a held press, on a repeat, with Ctrl, Alt or Meta, and while the help is already open) open one inline, non-modal panel after the section bar (the sticky bar and its Stop stay above it). Its shortcut list is generated from the one key table `aoKeyAction` reads, including Trader View's own `/` with its real rules; plain focus guidance; the owner's fixed safety statement (AO-K12 to AO-K12i; Node ao_m2_keys, exhaustive) |

## Chart and Trader View

| Capability | Base | Evidence | AO action | After |
|---|---|---|---|---|
| Candlestick chart, volume overlay, canvas fallback (Lightweight Charts v4.2.3, vendored) | existing | `trader_view.js` | keep | P1: kept, with the last-price line and the crosshair; an OHLCV legend follows the crosshair; the axis and crosshair in New York time (AO-C12; Node ao_chart_tv) |
| Chart timeframes (1H, 1D, 1W, 6M, 1Y), default 1D, stored client-side | missing (1-minute bars only) | `trader_view.js`, `/api/terminal/candles` unused | P1 | built in P1: a radiogroup in the chart header; 1H/1D 1-minute bars, 1W 15-minute buckets from real minutes with the range and "k of 5 trading days" (PARTIAL WEEK), 6M and 1Y an honest UNAVAILABLE state with no bars; one candles read per symbol switch, none on a timeframe switch with history cached; never a minute bar under 1W, 6M or 1Y (AO-C01 to AO-C06; Node ao_chart_tf, ao_chart_tv; design section 6 item 30) |
| Chart-first TRADE layout (UX-1) | partial: the chart below the cards and Bot Activity | `ensureTradeCards` / `ensureBotActivity` order | P1 (CSS only) | built in P1: the chart workspace first in a fixed frame, the rail with the Risk card first then Position, the Agent card under the chart, Bot Activity below; the watchlist a column from 1500 px, folded at 1101-1499 px; one column at 1100 px and below; Expand moves the rail below the chart; View details unchanged (AO-C07 to AO-C10). The visual order differs from the tab order (D-10, LOW) |
| Ticker search, Back/Forward, Watchlist and Recent lists | existing | `trader_view.js`, `trader_core.js` | keep | |
| Loading, empty, error, disconnected-stale states | existing | `trader_view.js`, `product_ui.js` chart overlay | keep | P1: per-timeframe LOADING, EMPTY, ERROR (Load again) and UNAVAILABLE overlays inside the fixed frame, a STALE badge (disconnected, or the newest bar over 5 minutes old in today's open session); main's zero-candle compact state unchanged (AO-C03a to AO-C03c) |
| Staleness while connected (old quote or bar, closed market) | partial | no age comparison | AO-2 freshness strip (M3) | |
| Time-zone labelling | missing (axis, quote and heartbeat use different zones) | chart defaults | AO-2 (M3) | |
| Historical setup-transition markers | missing | `/api/setups/events` exists; `setMarkers` exists in the bundle | AO-2 (M3) | |
| Proposal and execution markers, price lines | missing | `/api/proposals/history`, `/api/execution/intents` | AO-2 later step or out of scope | |
| Disclosure that opening a ticker records a setup and proposal evaluation | missing | `trader_view/stream.py` 466-502 | AO-2 (M3) | |
| View-only chart (no subscription, no evaluation) | missing | `/api/terminal/candles` exists, unused | AO-4 preview (M3) | |
| Changing when the page subscribes (for example non-watchlist tickers view-only) | n/a | | out of scope (decision 1) | |
| Daily or other timeframes | missing | no route | out of scope (decision 6) | P1: 6M and 1Y show the UNAVAILABLE state; daily bars still need a new API (the note's DB-1) |

## Trading decision flow

| Capability | Base | Evidence | AO action | After |
|---|---|---|---|---|
| Latest-cycle Decision Flow (READY / SKIPPED / BLOCKED / WATCHING / WAIT, six READY checks, entry controls) | existing | `product_ui.js` Decision Flow fold | keep | |
| Decision history by New York date, cycle reconstruction, explain-at-time | existing | ACTIVITY | keep | |
| Bot Activity with LOCAL and BROKER order steps | existing | `product_ui.js` | keep | |
| "Order submitted" shown for an intent that was never sent (PENDING, attempt count 0) | **defect** | `card_key` maps every open intent to ENTERING | AO-3 fix (M1) | M1: "recorded, not sent" with no attempt, "send attempt recorded" with an attempt but no broker answer; "Order submitted" only once the broker answered |
| An attempt that never left the machine shown and counted as "submitted" | **defect** | `submitted_at` is stamped before the wire | AO-3 fix (M1) | M1: a NOT_SENT attempt is never called submitted or sent, and is not counted as an entry or an order; the backend's attempt counts are labelled send attempts. Still at the source: Bot Activity's cycle sentence "K entry order(s)" (`execution/activity.py`) and the legacy Paper Bot line "Waiting for the paper order to fill" (`execution/service.py`) |
| A proposal reads NOT SUBMITTED after Paper Auto acted on it; Dismiss does not stop Paper Auto, which is unstated | **gap** | Trade Review card | AO-3 linkage and note (M1) | M1: the card names an entry intent Paper Auto recorded from the proposal, when that intent is already loaded on the page; a note says Dismiss records a review state only |
| The browser's "Cannot enter" pre-check differs from the executor's rules | **gap** | `blockerModel` | AO-3 label as pre-check, show the executor's result (M1) | M1: the executor's own latest result stands above the page's pre-check, which is labelled as such |
| One end-to-end lifecycle per ticker (data → signal → risk → proposal → authorization → order → fill → position → exit) | partial (pieces in several panels) | | AO-3 lifecycle rail (M5) | |
| Per-trade approval step | missing by design (arming Paper Auto is the only authorization) | | AO-3 shows "Paper Auto armed (since, by)" or "Monitor only" | |

## Watchlist and opportunity workspace

| Capability | Base | Evidence | AO action | After |
|---|---|---|---|---|
| Watchlist = `watchlist.txt` = the trading universe | existing | `scanner/watchlist.py` | keep; never changed by AO | |
| Sort or filter on any watchlist surface | missing | | AO-4 workspace table (M3) | |
| Membership badges (on watchlist or outside) | missing | | AO-4 (M3) | |
| Market Explorer integration point | missing | | AO-4 `AOTerminal.openSymbol` contract (M3) | |
| Market overview screener (outside the watchlist) | existing; row clicks start AI research with no confirmation | `app.js` (frozen) | out of scope (decision 3) | |

## Risk, health and notifications

| Capability | Base | Evidence | AO action | After |
|---|---|---|---|---|
| Emergency Stop in every section, its confirmation and outcome lines | existing | `product_ui.js`, `risk_controls.js` | keep, sticky (M2) | built in M2a: in the sticky bar in every section; checked at 1280, 1024, 768, 390, 1600 and 1920 px (AO-L05). Above 480 px of height the bar is capped at the viewport and scrolls inside itself, so its confirmation can be brought into view (AO-L17 at 390 px, AO-L17b at 390x481, design section 6 item 13); AO's own message lines come after the open confirmation |
| Clear, Pause and Resume, Paper Auto enable/disable with an authoritative re-read | existing | `risk_controls.js`, `paper_bot.js` | keep | |
| "Emergency Stop active" when set by another tab, the command line or the start-up policy | partial (only the SYSTEM text) | `barModel` | AO-5 (M2) | built in M2a: "Emergency Stop active since … · set by …" on the bar's message line and the Risk card, whoever set it: the actor and the reason only from a fresh full server view; when only the J-04 latch read is fresh, the latch's own "since" and no actor (AO-L11; Node ao_m2_safety source matrix; design Appendix A) |
| Worker, supervisor and preflight health in the header | partial (TRADE fold only; SYSTEM ignores it) | `systemModel` | AO-5 ENGINE cue (M2) | built in M2a: the ENGINE cue in the bar; AO-L12 checks a current read against the page's own payload. The "last known" text of an old or failed read and "ENGINE · read failed" are checked in Node only (ao_m2_safety); no harness step renders them |
| Market-feed and staleness indicator outside TRADE | missing | | AO-5 (M2) | built in M2a: the FEED cue in every section (STARTING, CONNECTING, CONNECTED, RECONNECTING, DISCONNECTED, IDLE, NOT SUBSCRIBED, NO DATA, UNAVAILABLE, NOT STARTED), from Trader View's own state; it measures no data age, which is deferred to AO-2 (design section 6, item 17). AO-L06b, AO-L07; Node ao_m2_safety |
| Reasons beside disabled controls | missing | `controlsHtml` | AO-5 (M2) | built in M2a: a reason beside each disabled Risk card control (Paper Auto, Pause / Resume, Clear) with aria-describedby; Node ao_m2_safety only |
| "Last known" when a Paper Bot read failed | missing | | AO-5 (M2) | built in M2a: one line on the bar's message line naming PAPER, MARKET, SYSTEM and AUTO (under a fresh HALTED gate: PAPER, MARKET, AUTO and the SYSTEM details other than the safety gate), and on the Paper Auto row; before TRADE has opened, a line says the status is read on POSITIONS only (design section 6 items 21, 22; AO-L15f at 390 px; Node ao_m2_safety) |
| "Not loaded" instead of "uncertain" on non-TRADE deep links | missing | | AO-5 (M2) | built in M2a: RISK STATUS NOT LOADED YET while the Risk Controls panel never mounted, its details "Risk status not read on this page; it is read when TRADE opens." (AO-L06, AO-L06b; design section 6 item 24) |
| Daily-loss progress and stop/pause metadata in the Risk card | partial (legacy details only) | | AO-5 (M2) | built in M2a: daily-loss progress against its limit (never 0 for a missing number), the limit reached, and the stop and pause metadata, as current only while the full risk read itself is fresh; when only the J-04 latch read is fresh (the overlay, or a stale view that itself shows the kill) the daily-loss and pause lines read "last known, not confirmed by a current full risk read" with no time and no meter (design section 6 items 23, 27, Appendix A). AO-L11; Node ao_m2_safety (source matrix) |
| Safety desktop notifications | missing | | out of scope (decision 4) | |

## Paper trading activity

| Capability | Base | Evidence | AO action | After |
|---|---|---|---|---|
| Bot positions lifecycle cards; account positions classified BOT / BOT_ENTRY / NEEDS_REVIEW / EXTERNAL; Robinhood read only | existing | POSITIONS | keep | |
| Verified-only P&L (a number only when VERIFIED) | existing | server decoration | keep | |
| BOT_ENTRY count in the summary sentence | missing | | AO-6 (M1) | M1: "k bot entry in progress" in the POSITIONS summary when the count is above zero |
| Portfolio overview: every source's state and time, PAPER and REAL equity apart, the four ownership groups side by side, exposure | partial: per-source blocks only, no single overview | `renderPositions` (account, Robinhood and unified blocks) | P2 | built in P2: one AO section "Portfolio overview" above main's POSITIONS blocks (unchanged), from the payloads main's POSITIONS cycle already reads (no new request, timer or listener): four source cards (Alpaca PAPER, the user-managed account, the bot records, the unified view) with state, time and "unknown, not zero"; the money summary (PAPER and REAL equity in two cells, never one value); four ownership tables never merged (Bot-managed, Not opened by the bot, Needs a look, User managed; any other value its own group); exposure by symbol and sector with the server's own figures and warnings; bot-record and broker-reported P/L in two labelled columns, a null "not reported", no total (AO-P00 to AO-P05; Node ao_p2_portfolio; design section 6 item 31) |
| Paged, filterable trade and order history | missing (latest-N lists only) | `/api/execution/history` unused | AO-6 (M5) | |
| The executor's hold/exit decision beside the browser's "Why still holding?" | missing | | AO-6 (M5) | |
| Order-origin badges (bot / manual / other) | missing | | AO-6 (M5) | |

## News and intelligence

| Capability | Base | Evidence | AO action | After |
|---|---|---|---|---|
| Market headlines (legacy dashboard), per-ticker catalysts (AI), evidence packets (Strategy Lab) | existing | `app.js`, `evidence.js` | keep | |
| Watchlist evidence coverage (FRESH / DUE / STALE / MISSING) | missing (API unused) | `/api/evidence-refresh` | AO-7 (M4) | |
| Stored intel for the active ticker with filters and times | partial | Trader View Evidence panel | AO-7 (M4) | |
| "Evidence None stored" shown while loading or after a failed read | **defect** | `product_ui.js` WHY panel | AO-7 fix (M4) | |
| Times with zones and ages; empty versus unavailable | partial | | AO-7 (M4) | |
| Live headlines, AI cost labels in legacy files | n/a | | out of scope | |

## Performance

| Capability | Base | Evidence | AO action | After |
|---|---|---|---|---|
| Per-endpoint request measurement | partial (harness counters, no baseline) | `browser_tests/flows.py` | AO-9 method, base and final (M6) | |
| Identical POSITIONS/ACTIVITY rebuilds skipped | missing | | AO-9 (M6) | |
| Side-effect-free polls paused while hidden | missing | | AO-9 Decision Flow (M6) | |
| Hidden legacy dashboard polling and the load-time POST `/api/insights/home` | existing cost | `app.js`, `market.js` (frozen) | out of scope (decision 3) | |

## Verification and documents

| Capability | Base | Evidence | AO action | After |
|---|---|---|---|---|
| Browser harness (41 flows, CDP, isolated world, screenshots) | existing | `browser_tests/` | keep; AO flows in `browser_tests/ao_terminal_flows.py`, added per milestone from M2 and completed in M7 | |
| Accessibility, mobile-emulation and performance checks | missing | generic CDP `send` available | AO-10, per milestone from M2 (M7 completes) | |
| Agent workflow, feature map, verification ledger | missing | | this document set (M0) | M0: `AGENT_WORKFLOW.md`, `CONTRIBUTING.md`, the design, this map and `VERIFICATION_LEDGER.md`; the AO freeze stage (`tests/test_ao_freeze.py`) |
