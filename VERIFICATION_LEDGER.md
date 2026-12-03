# Verification ledger: Task AO

One section per milestone, in order. Each records:
- the exact revision tested;
- the changed files;
- the commands and their exit codes;
- the independent QA findings;
- the Final Reviewer's verdict;
- open risks.

A result belongs only to the revision it names. When code changes, the earlier evidence for the affected checks is marked superseded.

The wrapper and its job files are described in `AGENT_WORKFLOW.md` section 5. Logs live in the session scratchpad (`<scratchpad>\ao\logs\`); the result lines are copied here.

## Baseline: main `96d3a766` (tree `409baf11`)

| Check | Where | Result |
|---|---|---|
| CI manifest | `stock-agent-ao-qa` at `96d3a766`, `ci-check` | PASS, exit 0 (118 test files in 8 groups) |
| Node tests | the same, `node` | 360 passed, 0 failed, exit 0 |
| Focused pytest (wrapper self-test) | the same, `tests/test_ci_groups_603.py` | 7 passed, exit 0 |
| Full Python suite on main | CI #159 (GitHub, `push` to main) | 3605 passed, 11 skipped, 0 failed |
| Browser harness on main | CI #159 | 874 checks, 0 failed |

- **Wrapper:** `ao_verify.ps1`, SHA256 `BF96FF4EBA9F07BE49C98BF8796879C734FD111C2B2AF8EEED09CE3082B6DEF9`.
- **Permissions:** see `project-planning\TASK_AO_PERMISSION_AUDIT_2026-11-13.md`.

## M0: foundation

**Revision:**
- Snapshot commit `c70778699ca56ecf247e32d42a0c8d8cf208c3f1`, tree `2c9ee0e992779053f17571b8bee147b5da40436b`, parent `96d3a766`.
- It was not committed on its own. QA's findings were fixed after M1 development had started in the same worktree, so M0 and M1 are committed together (design section 5).

**Changed files:** 40 paths, none of them production files:
- the 5 root documents;
- `tests/test_ao_freeze.py` and `tests/freeze_ledger.py`;
- 32 older tests;
- one line of `.github/ci/pytest_groups.json`.

**Independent QA:** Opus 5.5, in `stock-agent-ao-qa` at `c7077869`.

| Check | Result |
|---|---|
| `status`, start and end | PASS, 0 status lines, no stray database |
| `node` | 360 passed, 0 failed, exit 0 |
| `ci-check` | PASS, 119 test files in 8 groups |
| `pytest`, 8 focused files | 125 passed, exit 0 |
| `pytest`, full suite | 3611 passed, 0 failed, 11 skipped, exit 0 (main's 3605 plus 6 new tests), 5941 s |
| Browser harness | not run (no UI change and no AO flows yet) |

**QA verdict:** BLOCK (HIGH 1, MED 3, LOW 5, INFO 1). Every run passed. The block was about holes in the freeze test that later milestones depend on. The report is verbatim in `project-planning\TASK_AO_REVIEWS_VERBATIM_2026-11-13.md`, section "QA M0".

**Dispositions** (Coordinator triage; QA re-verifies them on snapshot M01):

| Finding | Severity | Disposition |
|---|---|---|
| QA-M0-01: delegated writes, exported refresh calls and built routes pass F02A | HIGH | Fixed. `DELEGATED` bans net-new clicks, dispatches, legacy and auto-action calls, the safety and bot selectors, the state-changing `RiskControls`/`PaperBot`/`SetupAlerts`/`TradeReview` calls and the `TraderView` switch, activate, back, forward, drop and apply calls. Exact lines need an `ALLOWED_LINES_AO` entry (none today). Concatenated `/api/` strings are banned, and the only templated read is the candles route. `product_ui.js` pins: one `fetch(`; unchanged counts of POST, `runAutoAction(`, `.click(` and `clickLegacy(`; the `onAction`, `clickLegacy` and `LEGACY` blocks equal to the base. F07A holds a positive control for each guard. |
| QA-M0-02: CSS unchecked | MED | Fixed. AO CSS is append-only. `css_violations` rejects `@import`, remote `url()`, and any rule that hides, disables or shrinks a protected selector (Stop, status bar, navigation, boot notice, safety and bot panels). |
| QA-M0-03: weaker ban list, absolute URLs | MED | Fixed. `SCRIPT_BAN_PANEL`, the R-2 recovery strings, `https?://` and `location` navigation are banned in added lines. |
| QA-M0-04: re-anchoring reasons inaccurate and unchecked | MED | Fixed. Each re-anchored file has its own reason. `reg_ao.py` uses a re-anchor reason only when the definition equals the re-anchor transform, and otherwise requires a declared reason. F06A pins each of the four files as exactly `reanchored(base)`. |
| QA-M0-05: no check on edited test data | LOW | Fixed. F01A asserts that no test data file is edited. |
| QA-M0-06: index.html load-order blind spots | LOW | Resolved. `index.html` is not editable: byte identity in `UNTOUCHED_AO`. |
| QA-M0-07: the design conflicted with EX-06 X17 | LOW | Resolved. `index.html` and the EX-06 security tests are in the "Not edited" class, and all AO page code lives in `product_ui.js` and `product_ui.css`. |
| QA-M0-08: documentation inaccuracies (a)-(e) | LOW | Fixed in the design, `AGENT_WORKFLOW.md` and `CONTRIBUTING.md`. |
| QA-M0-09: banned-word conflicts | LOW | Fixed. `retry` and `regime` are banned. A disclaimer that needs a banned word is rendered from server text (principle 6). |
| QA-M0-10: the evidence-packets prefix also admits POST paths | INFO | Fixed. Only the candles template is allowed. The exact GET packet forms will be added when AO-7 needs them. |

**Wrapper:** SHA256 unchanged since the baseline record (`BF96FF4E…6DEF9`). That record was taken after the PowerShell 5.1 one-element-array fix, which QA's self-test found.

## M0+M1: foundation and execution-state accuracy

**Revision:** snapshot M01, which also adds M1 (design AO-3 accuracy fixes and the AO-6 BOT_ENTRY count). It is identified in its own commit message, and its QA and Final Review results are recorded in the next milestone's commit: a commit cannot carry evidence about its own tree.

**Coordinator pre-gate** (development worktree; not independent evidence). Both runs were on the worktree before the last design edit, which changed only the milestone table:
- the 56-file regression (all 53 freeze-ledger tests, `test_xss01_csp.py`, `test_ex06_local_gate.py` and `test_regression_isolation.py`): 1651 passed, 0 failed, exit 0, 3638 s;
- the browser harness: 874 checks, 0 failed, 0 flow, JS or console errors, 0 HTTP 5xx, 0 blocked external calls, exit 0, 863 s.

**Independent QA of snapshot M01** (`8962ae20`, tree `4303cf93`; agent acbb2b0d1a3c60e87; report saved verbatim in the owner's review record): **NOT PASS**, 0 HIGH, 3 MED, 6 LOW, although every run passed:
- full suite: 3612 passed, 0 failed, 11 skipped;
- the core group;
- the harness, 874 checks;
- Node, 376 tests.

So M01 was not committed. Its MEDs and their fixes:

| Finding | Fix |
|---|---|
| QA-M01-01: loaders could be reached indirectly, unseen by the route check | F02A's call-graph read guard: every function that can reach `fetch` or `getJson`, found by a small lexer; a new reference needs an exact declared line |
| QA-M01-02: CSS could hide the Stop through a shared or generic selector | F02A's CSS allow-list: an `ao-` subject, or an exact declared rule; no overlays; extra hiding patterns on shared Stop classes |
| QA-M01-03: an EXITING card took its words from the entry intent | M2a: the card's words come from its exit intent |

The LOWs (-04 legacy map and tab opener, -05 `//host` URLs and unencoded templated segments, -06 to -09 wording, counts and the intent matrix) are fixed in M2a code and guarded in F02A. Every guard has a positive control in F07A.

## M0+M1+M2a: QA-M01 fixes, safety visibility and layout

**Revision:** the next snapshot. It carries M0, M1, the QA-M01 fixes and M2a (AO-1, AO-5), and gets one QA pass and one Final Review.

**Developer evidence** (development worktree, wrapper version 1, so not bound to a tree; recorded for completeness):
- harness: 898 checks, 0 failed, 1007 s, on the final flow file;
- targeted non-freeze pytest: 31 passed;
- Node: 401 passed;
- ci-check: PASS.

An earlier harness (897 checks) loaded the flow file before its last edit and is superseded.

**Wrapper version 2** was installed before this snapshot (SHA256 `85133849…664AA`; owner-approved; two independent reviews; self-test 87/87; live check 10/10). This snapshot's QA evidence is the first that is bound to the content tree.

**Coordinator pre-gate:** `tests/test_ao_freeze.py`, with the new guards: 7 passed under wrapper version 2.

**Independent QA of snapshot m2a** (`c7d398f6`, tree `9640967c`; agent acbb2b0d1a3c60e87; report saved verbatim in the owner's review record): **PASS**, 0 HIGH, 0 MED, 9 LOW, 3 INFO. All four runs were in the clean QA worktree, with one source fingerprint (`c1901df2…`), `source_changed=False` and `fp_unhashed=0`:
- Node: 401 passed, 0 failed;
- core group: 968 passed, 5 skipped;
- harness: 898 checks, 0 failed;
- full suite: 3612 passed, 0 failed, 11 skipped.

**Independent Final Review of snapshot m2a** (Fable 5.2, agent aa1a1bb42a7e12cb3; saved verbatim): **NOT PASS**, 0 HIGH, 2 MED, 11 LOW, 3 INFO. So m2a was not committed. Its MEDs and their fixes:

| Finding | Fix |
|---|---|
| FR-1: FEED read STREAMING once the subscribe message was sent, not when the server accepted it, so an unknown ticker or a market-data outage showed green | FEED reads CONNECTING or CONNECTED (neutral) and never claims streaming. NO DATA and UNAVAILABLE come only from Trader View's own quote state, candle count and loading grace |
| FR-2: an old ENGINE read (outside TRADE, or a failed read) said "last known" only in its tooltip | the text says "last known", in amber; an unknown worker state is amber too |

Its LOWs:
- **Fixed in code:**
  - FR-3: the Paper Bot note moved to the message line, with the AO-L15f failed-read step at 390 px;
  - FR-4: only a status read failure counts;
  - FR-5: the bar is not sticky at max-height 480 px;
  - FR-12: dated "since" times;
  - FR-14: FEED CONNECTING on the first connection;
  - FR-11: AO-L16 cross-navigation;
  - FR-13 / QA-m2a-09: the Stop probe at 1600x900 and 1920x1080;
  - FR-15 and FR-16: docs.
- **Fixed in F02A**, each with a positive control in F07A:
  - QA-m2a-01 to -06;
  - FR-8: main's timer, interval, throttle and loader-call lines stay byte for byte, with `REPLACED_LINES_AO`, and every new timer is declared;
  - FR-9: bracket and borrowed clicks, dispatch in any form, the panels' containers, writes into another module's state, module aliases, `fetch` as a value;
  - FR-10: the harness flows' lines, with `FLOW_LINES_AO`.
- **Deferred to M2b:** FR-6 (keyboard focus across bar rebuilds) and FR-7 (the bar above the legacy modal). Both are recorded in design section 6.

**Fix-round Developer evidence** (development worktree, wrapper version 2, tree `db8f971f`, before the Coordinator's guard edits; not independent evidence): Node 401 passed; harness 902 checks, 0 failed; targeted non-freeze pytest 31 passed. **Coordinator pre-gate** after the guard edits: `tests/test_ao_freeze.py`, 7 passed.

## M0+M1+M2a, snapshot m2a2: the Final Review m2a fixes

**Revision:** snapshot m2a2 (`8cfdf269`, tree `d2d844e0`): m2a plus the fix round above.

**Independent QA of m2a2** (agent acbb2b0d1a3c60e87; saved verbatim): **PASS**, 0 HIGH, 0 MED, 9 LOW, 5 INFO. All four runs were in the clean QA worktree with one source fingerprint (`d0e12db4…`), `source_changed=False` and `fp_unhashed=0`:
- Node: 401 passed, 0 failed.
- Core group: 968 passed, 5 skipped.
- Harness: 902 checks, 0 failed.
- Full suite: 3612 passed, 0 failed, 11 skipped.

**Independent Final Review of m2a2** (Fable 5.2, agent aef77f2109d9fbe30; saved verbatim): **NOT PASS**, 0 HIGH, 1 MED, 10 LOW, 5 INFO. So m2a2 was not committed. The MED was M-1: a failed Paper Bot status read's note said only AUTO showed the last read, although PAPER, MARKET and SYSTEM rest on the same read. Fix: the note names PAPER, MARKET and AUTO, and SYSTEM unless a fresh HALTED gate alone sets its text. It is checked in Node across every gate case and asserted in AO-L15f.

**The LOWs, fixed in code:**
- L-1: outside TRADE, a stalled reconnect reads FEED DISCONNECTED.
- L-2: a failed first Bot Activity read reads "ENGINE · read failed".
- L-3: the sticky bar is capped at the viewport height and scrolls inside itself. The new AO-L17, at 390x560, presses the bar Stop once (that only opens the confirmation, and the check asserts nothing is sent), then checks that "Confirm Emergency Stop" is in view and enabled; at that size it was already in view before any scroll, so it was not a positive control for the cap (fixed in m2a4: 390x500).
- QA LOW-1: "preflight unknown", with an exhaustive length test.
- I-1 and I-5: ENGINE and FEED titles.
- QA LOW-9 and L-9: docs.

**Fixed in F02A**, each with a positive control in F07A:
- QA LOW-2: main's kept lines count only as live code.
- QA LOW-3: module references, extended write operators, `Object.assign`, bracket access.
- QA LOW-4: flow presses, CDP input, beacons, escaped POSTs.
- QA LOW-5 and L-8: CSS offsets, transforms and outsized boxes.
- QA LOW-6: HTML sink counts.
- QA LOW-7: F07A calls the real helpers.
- L-4: no hiding or disabling from script; the Stop templates and `confirmHtml` pinned.
- L-5: navigation that fires popstate or hashchange.
- L-6: each declared line occurs exactly once.
- L-7: the `flows.py` delta pinned.

QA LOW-8, the one-line field-write check, is recorded as a known limit.

**Deferred to M2b** (design section 6): FR-6, FR-7 and I-4.

**Fix-round 2 Developer evidence** (development worktree, wrapper version 2, tree `d7843d24`, before the Coordinator's guard edits; not independent): Node 401 passed; harness 903 checks, 0 failed; targeted non-freeze pytest 31 passed.

**Coordinator pre-gate** after the guard edits: `tests/test_ao_freeze.py`, 7 passed.

## M0+M1+M2a, snapshot m2a3: the Final Review m2a2 fixes

**Revision:** snapshot m2a3 (`886af0ba`, tree `492e6749`), which is m2a2 plus fix round 2 above.

**Independent QA of m2a3** (agent acbb2b0d1a3c60e87; saved verbatim): **NOT PASS** (1 MED, 9 LOW, 6 INFO).
- The MED, QA-m2a3-M1: under a fresh HALTED gate, with the Paper Bot read failed and SYSTEM's details open, the note left SYSTEM out. The details below the safety gate line still showed reconciliation, account and attention items from the failed read.
- Runs, in the clean QA worktree with one fingerprint (`eaa29272…`): Node 401 passed, 0 failed; core group 968 passed, 5 skipped.
- The harness and the full suite were intentionally not run once the MED was known, because the next snapshot reruns them.

**Independent Final Review of m2a3** (Fable 5.2, agent ae1ac98739ef4aff3; saved verbatim; run on the same snapshot before any fix, so that one round fixes everything): **NOT PASS** (2 MED, 16 LOW, 3 INFO).
- It confirmed QA-m2a3-M1.
- The new MED, FR3-M1: under the J-04 latch overlay, the Risk card showed the daily loss, its meter and the pause line from a stale full view as current.

So m2a3 was not committed. The fixes:

| Finding | Fix |
|---|---|
| FR3-M1 | under the latch overlay the meter is dropped, and the daily-loss and pause lines read last known with the time of the last full risk read (`RiskControls.status().lastGoodAt`) |
| QA-m2a3-M1 | under a fresh HALTED gate the note names "the SYSTEM details other than the safety gate" |

**The LOWs, fixed in code:**
- L-1: a not-polled line before TRADE opens.
- L-2: FEED STARTING.
- L-3: a failed action keeps the note and its time.
- L-4: the gate is "not read on this page".
- L-5: AO's lines come after the open confirmation.
- L-6: the cap applies only at min-height 481px, with a stable gutter.
- L-7: wording.
- QA LOW-1: AO-L17 runs at 390x500, where Confirm is out of view before the scroll (a positive control).

**Fixed in F02A** (each with a positive control in F07A):
- G-8: every function in an edited frontend file keeps main's raw text unless `EDITED_FUNCTIONS_AO` declares it (29 declared). This covers the function bodies for QA LOW-8 and LOW-9. It does not cover module-level tables and texts, function rebinding or parameter lists; those were added in m2a5 (Final Review m2a4 G-1 and G-4).
- G-1: writes to the shell's own state.
- G-2 and QA LOW-5: DOM writes, class changes and node moves on elements that are not AO's.
- G-3: listeners and propagation stops.
- G-4 and QA LOW-2: aliases of modules and of the shell's exports.
- G-5: other schedulers.
- G-6 and QA LOW-6: CSS shorthands, percentages, paint covers, transform, zoom, calc, order.
- G-7 and QA LOW-3: flow presses with any receiver, a single literal selector, and no Stop selector, fetch or getJson.
- QA LOW-4: the import-line tail.
- QA LOW-7: reload.

Every new declaration was checked against the code.

**Fix-round 3 Developer evidence** (development worktree, wrapper version 2, tree `bc83ae43`, before the Coordinator's guard edits; not independent): Node 401 passed; harness 903 checks, 0 failed; targeted non-freeze pytest 31 passed. One earlier Node run failed and was superseded: XSS-01's N15 walk counted three new raw identifiers, which were then inlined so the raw-interpolation list stays unchanged.

**Coordinator pre-gate** after the guard edits: `tests/test_ao_freeze.py`, 7 passed.

## M0+M1+M2a, snapshot m2a4: the m2a3 fixes

**Revision:** snapshot m2a4 (`0d48fe88`, tree `f20c3c67`), which is m2a3 plus fix round 3 above. QA and a fresh Final Review ran in parallel.

**Independent Final Review of m2a4** (Fable 5.2, agent a5e160bb796134956; saved verbatim): **NOT PASS** (1 MED, 12 LOW).
- **The MED, FR4-M1:** the other branch of FR3-M1. A fresh latch read over a stale full view that already shows the kill made `effectiveSafety` return that view as certain, with no `latch` flag. The Risk card then showed the stale daily loss, meter, pause and "set by" as current.

**Independent QA of m2a4** (agent acbb2b0d1a3c60e87; saved verbatim): **NOT PASS** on the same MED, confirmed by its own trace (10 LOW, 5 INFO).
- QA found no other HIGH or MED, and verified all 29 function-pin declarations against the diff.
- Runs on one fingerprint (`b04f8eae…`): Node 401 passed, 0 failed; core group 968 passed, 5 skipped. The harness and full suite were skipped because of the MED.

So m2a4 was not committed.

**The owner's instruction before the fix round** (2026-11-14): a bounded root-cause review, not a branch patch. The Developer delivered it as Step 0 and the Coordinator checked it before any heavy run. It is recorded in `DESIGN_AO_TRADING_TERMINAL_UI.md` section 6 item 27 and Appendix A:
- a trace of every source that can make a field current;
- the invariant "a successful read from one source never refreshes or validates fields from another source";
- a 12-row state matrix with transitions T1-T6;
- Node regression tests per row, with negative controls;
- an adversarial self-review in 12 points.

**The fix, for the class:**
- A Risk card or bar field is current only while its own source read is fresh (`aoRiskFullFresh`, mirroring `risk_controls.js` `STALE_MS`, pinned by a Node test).
- Daily loss and pause otherwise read "last known, not confirmed by a current risk read" (worded "current full risk read" since M2b, QA m2a5 INFO-2), with no time and no meter.
- The kill line takes its time, actor and reason from the view only while the full read is fresh; otherwise only the latch read's own time.
- The Paper Bot note clears on new data (QA I-3).

**Product LOWs:**
- L-1: no time claimed after a POST-body view.
- L-2: no module-level consts.
- L-3: the not-polled line has no cadence.
- L-4: FEED STARTING turns amber after 8 s.
- L-5: `100dvh`.
- QA LOW-10: AO-L17b, the cap's inner scroll at 390x481, a thin but deterministic positive control (design item 13).

**Guard round 4 in F02A, each with a positive control in F07A:**
- Function spans start at the keyword (QA LOW-1, G-4).
- The top-level const pin, with `EDITED_CONSTS_AO` (AGENT, EXPLAIN_PROPOSAL; G-1, QA LOW-2).
- No rebinding of a main function name.
- A module as an argument or a value (QA LOW-4).
- An ao variable holding a non-AO element must be declared (QA LOW-3, G-2).
- State bracket, alias and `Object.assign` writes (QA LOW-5, G-3).
- `on*` handler properties (QA LOW-6).
- `location` assignment (QA LOW-7).
- Logical, border, spacing and flex sizes (QA LOW-8).
- The flows' reader rule (QA LOW-9, G-6).
- The Risk card's control button line, pinned (G-5).

Residual 9 (main's `systemModel` text under the latch) is recorded, not changed.

**Fix-round 4 Developer evidence** (development worktree, tree `cb299ab7`; not independent): Node 402 passed; harness 904 checks, 0 failed; targeted pytest 31 passed. These runs came after the Step 0 checkpoint.

After those runs, the Coordinator reworded two comments in AO's own code so they name no route or module call: the comment above `aoRiskFullFresh` and the `aoPbModel` note.

**Coordinator pre-gate:** `tests/test_ao_freeze.py`, 7 passed.

## M0+M1+M2a, snapshot m2a5: the m2a4 fixes, COMMITTED

**Revision:** snapshot m2a5 (`c50c95b7`, tree `75a2ec66`), m2a4 plus fix round 4 above. It is committed locally as `e29c84f5b36da13362444f1b3e3171f2bc2ad516` on `ao-trading-terminal-ui` (parent main `96d3a766`), after the owner approved the commit step. It is not pushed, merged or deployed.

**Independent QA of m2a5** (agent acbb2b0d1a3c60e87; saved verbatim): **PASS**, 0 HIGH, 0 MED, 4 LOW, 5 INFO. QA checked the invariant against `risk_controls.js` independently. All four runs were on the committed tree, with one fingerprint (`00834da9…`), `source_changed=False` and `fp_unhashed=0`. This records them as Final Review m2a5 L-7 asked:
- Node: 402 passed, 0 failed (`ao-qa-node-qa-m2a5-20261114-161134.log`).
- Core group: 968 passed, 5 skipped (`ao-qa-group-qa-m2a5-20261114-161155.log`).
- Harness: 904 checks, 0 failed (`ao-qa-harness-qa-m2a5-20261114-162541.log`).
- Full suite: 3612 passed, 0 failed, 11 skipped (`ao-qa-pytest-qa-m2a5-full-20261114-164419.log`).

Byte copies of these logs, with their SHA-256, are in `project-planning\ao_evidence\m2a5\`, outside the repository (owner decision D-R1).

**Independent Final Review of m2a5** (Fable 5.2, agent aae59ec503907aaa6; saved verbatim): **PASS**, 0 HIGH, 0 MED, 7 LOW, 3 INFO. It found that the root-cause fix holds for every matrix field in its own trace. The LOWs from both reports were carried into M2b.

## M2b: keyboard and accessibility (AO-8), and the m2a5 follow-ups

**Revision:** the next snapshot, m2b. Its plan was saved verbatim as "Developer m2b", and the Coordinator decided its open questions D-M2b-1 to D-M2b-11 (design item 28). The Developer's manifest is "Developer m2b1".

**Contents:**
- **AO-8:**
  - the focus ring, reduced motion and `aria-current`;
  - named confirmation dialogs;
  - Escape closes and never confirms; focus goes to Cancel on open and back to the opener on close, and is kept across rebuilds;
  - Alt+1..4, ignored in text fields and while any confirmation is open;
  - 44 px phone section buttons;
  - a keyboard Details button on POSITIONS cards;
  - the legacy "Live · AI enabled" pill hidden.

  No key is bound to a trading or safety action; the exhaustive Node key test checks this.
- **FR-7:** the bar stays above the legacy detail modal, and the modal is moved below the bar with z-index 29. AO-K09 checks this at 1280x720 and 390x844, naming the element painted at each centre.
- **The m2a5 follow-ups:** L-1 to L-4, INFO-1 and INFO-2. Appendix A.3 and A.4 cover the control reasons and the Bot Activity fields.

**Developer evidence** (development worktree, tree `dc6e4641`, before the Coordinator's guard and rename edits; not independent):
- Node: 413 passed, 0 failed.
- Harness: 917 checks, 0 failed, on the second run. The first harness, `dev-m2b`, failed only AO-K09 and is superseded: with the page scrolled, positioned page content covered the modal's close button, and the declared z-index 29 fixed it.
- Targeted pytest: 31 passed.

**Coordinator guard round (M2b)**, each with a positive control in F07A:
- the M2b declarations: listeners, the keyboard press hold, the Escape close-and-render pair, Alt+N's `go()`, the ARIA and CSS-variable writes, element reads, and seven CSS rules;
- `confirmHtml` pinned to main except AO's accessible names (`confirm_html_main`);
- calls to main's state-changing helpers declared (Final Review m2a5 L-5);
- the AO element-alias rule now needs the whole selector to be AO's own, and covers `closest`, `parentElement` and `.target`;
- rebinding by `var` or by destructuring;
- property writes into main's top-level tables (QA m2a5 LOW-1);
- the shell's state reached through its export (LOW-2);
- a module passed as a call argument (LOW-3);
- ternary element aliases (LOW-4);
- every rule now reports all its hits at once.

Final Review m2a5 L-6 needs no pin: `risk_controls.js` is byte-identical to main (`UNTOUCHED_AO`).

The Coordinator also renamed AO's own helper `aoCancelIn` to `aoEscapeTargetIn` (in `product_ui.js` and its Node test). The old name matched the broker-cancel ban `cancel…(`. Nothing else changed.

**Coordinator pre-gate:**
- `tests/test_ao_freeze.py`: 7 passed.
- After the rename: Node 413 passed, 0 failed, on tree `837e122a` (`ao-node-coord-m2b-20261114-200350.log`).

This corrects Final Review m2b D-1: there were eight CSS rules, not seven.

**M2b was committed locally** as `e3fe9e2f6db5cb8271cee66be889c3ac5d773111` (snapshot `091f4559`, tree `837e122a`, parent `e29c84f5`), after the owner approved the commit step.

**Independent QA of m2b** (agent acbb2b0d1a3c60e87; saved verbatim): **PASS**, 0 HIGH, 0 MED, 3 LOW, 5 INFO. It checked principle 5: no key reaches a trading or safety action. All four runs ran on the committed tree, with one fingerprint (`e568a283…`):
- Node: 413 passed, 0 failed.
- Core group: 968 passed, 5 skipped.
- Harness: 917 checks, 0 failed.
- Full suite: 3612 passed, 0 failed, 11 skipped.

Byte copies of the logs, with their SHA-256, are in `project-planning\ao_evidence\m2b\`.

**Independent Final Review of m2b** (Fable 5.2, agent aed98601de64bc1fe; saved verbatim): **PASS**, 0 HIGH, 0 MED, 16 LOW, 3 INFO.

## m2bf: the owner's fix round after M2b (FR-L-1, FR-L-2, FR-L-3, FR-L-6)

**Revision:** the next snapshot, m2bf. It covers only:
- four Final Review m2b findings, FR-L-1, FR-L-2, FR-L-3 and FR-L-6;
- QA m2b LOW-3, which is the same defect as FR-L-3(c);
- the Coordinator's QA m2b LOW-1 and LOW-2.

The owner decided this round on 2026-11-14: a separate, narrowly scoped round before M2c, with independent verification before the fixes are accepted. The Developer's manifest is "Developer m2bf".

**FR-L-1 evidence first, as the owner required.**
- **The probe.** AO-K10a to e measure the real browser event ordering: a press held on "Confirm Emergency Stop" by mouse and by Space, then Escape, then the release. The probe never releases a press on Confirm. It releases off the bar and blurs before the Space keyup.
- **Safety.** One main listener sees the press: `product_ui.js` `mount`'s pointerdown listener, which only sets `state.pressAt` (corrected in M2c, Final Review m2bf L-3; the m2bf text said no main script listened). The chart library's mousedown listeners are display only. A press alone dispatches no click. Every POST is failed at the network, and AO-K10e asserts, from the CDP log, that no POST was even attempted.
- **The measured ordering:**
  - mouse case: mousedown on Confirm, then Escape (which did nothing), then a release off the bar (its click went to BODY), then Escape, which closed;
  - Space case: keydown on Confirm, then Escape (which did nothing), then Confirm's focusout, then the Space keyup on BODY, then Escape, which closed.
- **The rule (AC-1a).** While a press is held, Escape does nothing and the held press decides. After a Confirm has run, its own dialog is already closed, so Escape changes nothing there and never says "cancelled" (wording corrected in M2c, Final Review m2bf L-2). The rule has no time bound, by the owner's decision (b) of 2026-11-15 on Final Review m2bf L-1: a release that never reaches the page leaves Escape inert until the next release, Cancel stays available, and the confirmation expires after 20 seconds. It stays a documented LOW.

**The other fixes:**
- FR-L-2: a repeated Enter is ignored (AO-K11).
- FR-L-3: focus is restored only from inside its host; a kind change focuses the new Cancel; the keyboard hold clears only its own timestamp.
- FR-L-6: only the legacy pill's ok state is hidden. AO-K08 is state-conditional; AO-K08b forces the error state and AO-K08c the ok state, by answering GET `/api/health` in the side page.

**Developer evidence** (tree `cf29fc1f`; not independent):
- Node: 416 passed.
- Harness `dev-m2bf2`: 925 checks, 0 failed.
- Targeted pytest: 31 passed.
- The first harness, `dev-m2bf`, is superseded. It failed only AO-K08, which wrongly expected the ok state while the harness world shows the error state, and its AO-K10 detail was cut off. Both are fixed.

**The Coordinator's part:**
- the m2bf declarations, including the probe's mouse press on Confirm and its reason;
- the narrowed CSS key;
- `confirm_html_main` drops comment-only lines only (QA m2b LOW-1), with a positive control;
- two declared reasons corrected (QA m2b LOW-2).

**Coordinator pre-gate:** `tests/test_ao_freeze.py`, 7 passed. QA's and the Final Review's results are recorded in the next milestone's commit.

**m2bf independent results** (snapshot `fbf223af`, tree `e21844e4`, committed as `28a2d0c3`):
- QA m2bf: PASS, 0 HIGH, 0 MED, 1 LOW.
- Final Review m2bf: PASS, 0 HIGH, 0 MED, 6 LOW. L-1 is the owner's decision (b) (above). L-2, L-3 and L-4 are corrected in M2c. L-5 and L-6 are carried over.

## M2c: Keyboard Shortcuts & Accessibility Help (AO-8b)

The owner asked for this on 2026-11-14 (D-AO8b-1: the button plus `?`; D-AO8b-2: right after M2b, before M3). The scope was kept narrow. The plan is "Plan m2c"; the manifest is "Developer m2c".

**What it adds:**
- A "Keyboard help" button at the end of the section bar, in every section (D-M2c-1: `.pui-tools` is TRADE-only).
- `?`, which opens the help and nothing else.
- One inline, non-modal panel directly after the section bar, with no position and no z-index (D-M2c-2), built with `createElement` and `textContent` only.
- The shortcut list, generated from the one key table that `aoKeyAction` reads, including Trader View's own `/` with its real rules (D-M2c-8).
- Plain focus guidance.
- The safety statement in the owner's corrected wording (D-M2c-9, decided 2026-11-15). The original text was false in two clauses: the Risk Controls panel under View details stops on its first press, and Paper Auto places paper orders itself.

**Key rules:**
- Escape closes the bar's confirmation, then the Risk card's, then the help (D-M2c-3). It does nothing while a press is held (D-M2c-4).
- When Escape closes the help, focus returns to the opener only from inside the help or when focus was lost (D-M2c-5). Close and the Keyboard help button always return it, and a Confirm is never an opener.
- Alt+N stays allowed with the help open (D-M2c-6).
- D-M2c-14, found in the Developer's own adversarial review: a held Enter that began on the help's Close or Keyboard help button never reaches the element focus returned to. This is the M2c-only form. Every other held key behaves as before, so the legacy panels' held-Enter behaviour (D-M2c-12, the owner's separate investigation after M2c) is unchanged.
- One edge is recorded in design item 29 and pinned by Node (`[0, 0, 1, 1]`): when the help was opened from its own button, holding Enter on that button closes it and reopens it once. That is display only.

**Developer evidence** (tree `68e8a311`; not independent):
- Node `dev-m2c2`: 426 passed.
- Harness `dev-m2c`: 933 checks, 0 failed. AO-K12 to K12h cover open and close, focus return, Escape priority, the held press, the Stop uncovered at 390, 768, 1280 and 1920 px, the list against the table, the held Enter on Close, and nothing sent.
- Targeted pytest: 31 passed.

**The Coordinator's part:**
- the M2c declarations;
- the third `document.activeElement` read;
- the help's presses and CDP mouse lines in the flow;
- the help panel's focus-ring CSS key;
- `SEMANTIC_AO`;
- the m2bf L-2 and L-3 wording corrections (above, and in the probe's declared reason).

**Independent results on snapshot m2c** (`18c40f88`, tree `038e94ee`; superseded, never committed):
- Final Review m2c: PASS, 0 HIGH, 0 MED, 9 LOW.
- QA m2c: PASS, 0 HIGH, 0 MED, 2 LOW, partial: review, Node 426 and core 968/5. The harness and full suite were stopped by the Coordinator because the LOWs were fixed in m2c1.

Final Review L-1 and QA LOW-1 were the Coordinator's error: `reg-write` regenerates `SEMANTIC_AO` from its declarations file, so the direct edit was lost. It is fixed in m2c1.

### m2c1: the M2c fix round
- **L-2, D-M2c-14 reworked.** A held Enter's repeats are stopped once the help has closed during that hold, including by a mouse click on Close. The help button now acts once too. A hold during which the help did not close is unchanged.
- **L-3 and QA LOW-2.** If the opener cannot take focus, for example because it is in a hidden section, focus falls back to the Keyboard help button (AO-K12i). Three focus sentences are worded with their real conditions.
- **L-4.** "Form field" wording, matched to the code. `?` is ignored while the legacy stock detail window is open (a classList read).
- **L-5, L-6.** AO-K12e asserts the stuck bar overlapping the panel as its positive control. AO-K12h first proves on the TRADE section button that CDP repeats click a focused button.
- **L-7.** Node pins `aoNav` to exactly four uses.
- **L-9.** The documents.
- **The Coordinator's part:** L-1 (`SEMANTIC_AO`, now present for the JS and CSS), L-8 (four stale declared reasons and mount's comment), and the m2c1 declarations.

**Developer evidence** (not independent):
- The first harness, `dev-m2c1`, failed 1 of 934 checks: AO-K12h. Its new positive control expected 5 clicks, but each TRADE click also fires main's nested legacy tab click (`go("trade")` → `openLegacy("trader")`). The guarded case passed every step. The Developer and the Coordinator each classified it as a test assertion error, from the recorded events.
- The second attempt, `dev-m2c1b`, on tree `04f8d9c4`:
  - AO-K12h's control counts the 5 TRADE clicks and the 5 `tab:trader` clicks separately;
  - AO-K12e is split per width (its detail had been cut off at 1920);
  - Node 426, harness 938 checks with 0 failed, targeted pytest 31.

**Coordinator pre-gate:** the freeze test and Node pass on the final tree, before the snapshot.

## P1: Chart and Trade Layout (owner, 2026-11-22)

**Authority:** the owner authorized P1 only, on 2026-11-22. P2 to P5 are planning only (`project-planning\TASK_AO_UI_ROADMAP_P1_P5_2026-11-22.md`).

**Binding design input:** `project-planning\chart-ux\CHART_UX_DESIGN_NOTE_2026-11-22.md` (sha `de5f6e65…7f39`). The owner confirmed it in the Coordinator's session. Its file table (§8) is replaced by AO's edit scope:
- the logic goes in `product_ui.js`;
- `product_ui.css` is append-only;
- `trader_view.js` gets small hooks only;
- `trader_view.css` and `trader_render.js` are not edited;
- the `pui-chart-empty` rules are untouched.

**Owner decisions:**
- AO's own freeze bookkeeping only.
- The standard run cap: the Developer gets Node, at most 2 harness runs and 1 targeted pytest.
- D-1: Risk first in the rail.
- D-6: Expand moves the rail below the chart.
- D-14: exactly two storage lines, `STORAGE_LINES_AO`.
- H1b: the Agent card goes in its own area under the chart, so it stays the widest card (`flows.py:2980-2983`).

The Coordinator decided D-2 to D-5, D-7 to D-10, D-12, D-13, D-15 (stricter: Arrow keys are ignored while a confirmation is open) and D-16. Design item 30 records them all, with the note's requirements that the frozen pins rule out (X1 to X14).

**What it adds:**
- **The timeframe selector:** a radiogroup, default 1D. Every window is built from the existing 1-minute bars only:
  - 1H: the rolling 60 one-minute slots ending at the current minute (not a calendar hour), "N of 60 minutes have bars". *(Wording corrected in m3p1b.)*
  - 1D: the newest regular session.
  - 1W: up to 5 sessions in 15-minute ET buckets, with the real range, the count of trading days that have bars and PARTIAL WEEK. *(m3p1b: "k of 5 trading days have bars", the 2000-bar read limit, a late first day named.)*
  - Simulated data is labelled as having no exchange sessions.
- **6M and 1Y:** zero bars, under the note's exact unavailable text.
- **The chart view:**
  - the header, the OHLCV legend, and ET axis and crosshair labels;
  - the states LOADING, EMPTY, STALE, ERROR ("Load again", one manual read) and UNAVAILABLE, all inside the fixed frame;
  - main's pinned compact empty state stays as it is.
- **Reads:** one `GET /api/terminal/candles/{symbol}?limit=2000` per symbol switch, cached. A timeframe switch with history cached sends no request, and no timeframe switch sends a socket frame. *(Corrected in m3p1b, FR L-2 / QA-2. The first read can also come from the 2 s tick at attach, or from the first switch to 1H, 1D or 1W after a stored 6M or 1Y. Load again reaches the read through the cross-file repaint, which the per-file read-path graph cannot see; FR L-3.)*
- **Layout:**
  - the chart-first TRADE grid places the cards by `display: contents` and grid areas, with no DOM move;
  - the watchlist folds at 1101–1499 px;
  - Expand.

**Developer evidence** (not independent):
- Node `dev-p1` run 1: 9 failed; run 2: 3 failed (main's route lists, E4). Both are superseded.
- Node `dev-p1b`: 447 passed, 0 failed.
- Harness run 1 `dev-p1`: 966 of 968 passed. Every new check, AO-C00 to C12, passed. The 2 failures:
  - AO-K12f's row count, 4 to 5, because of the timeframe key row: a test assertion;
  - main's "Agent card widest" check: the layout, fixed by H1b.
- Node `dev-p1c`: 447 passed, 0 failed. Harness run 2 `dev-p1`: 968 checks, 0 failed (1135 s). Both on tree `89453a35`.
- Targeted pytest `dev-p1`: 260 passed and 3 failed. All 3 were registration pending (`NEW_AO` / the `flows.py` ledger hash), and they clear after `reg-write`.

**The Coordinator's part:**
- **Declarations** (`ao_declarations.json`):
  - `SEMANTIC_AO` sentences for `product_ui.js`, `product_ui.css`, `trader_view.js` and `flows.py`;
  - `test_reasons` for the three main Node route lists (`/api/terminal/candles/`).
- **`test_ao_freeze.py`:**
  - the `flows.py` import and FLOWS regex gain `ao_chart_timeframes`;
  - **`STORAGE_LINES_AO`** (D-14): `new_matches_except` exempts only the two exact lines from `SCRIPT_BAN_PANEL`. F02A asserts each line occurs exactly once, inside try/catch, with the one key, and that AO adds exactly two storage tokens net. F07A has the positive control and four negative controls: another key, sessionStorage, an edited copy, and an unnormalised write;
  - the P1 `ALLOWED_LINES_AO`, including the 10 read-path lines with their cadence (one GET per symbol switch), `FLOW_LINES_AO`, `ALLOWED_CSS_AO` (25 rules) and `EDITED_FUNCTIONS_AO` (`setCandles`, `updateCandle`, `setupChart`);
  - the read-path assertion now lists every undeclared line, not the first six.
- **Two comment rewordings in `product_ui.js`.** They no longer name the route path, so the ROUTE rule sees only the real templated read (the M2a5 precedent).

`reg-write` passed: NEW_AO 14, EDITED_AO 44, UNDO 86 pairs. The freeze test passes 7 of 7.

**Independent results for snapshot m3p1** (`e0b2286d83586c4920cb53976e15470e36ac08f1`, tree `c62cf985`): QA PASS (Node 447/0, core 968 passed / 5 skipped, harness 968/0) and Final Review PASS. Both have 0 HIGH and 0 MED, with 9 and 10 LOW. Both reports are verbatim in `project-planning\TASK_AO_REVIEWS_VERBATIM_2026-11-13.md`.

## P1 correction round m3p1b (owner, 2026-11-22)

**Authority:** the owner approved fixes F1–F6 of `project-planning\TASK_AO_P1_LOW_FIX_PLAN_2026-11-22.md` exactly as planned, plus two weak-assertion fixes confined to AO tests. The deferred LOWs are accepted as documented follow-ups, not resolved findings:
- FR L-5, L-6 (the sleep holes), L-7 and L-8;
- the rest of FR L-10;
- the rest of QA-7, QA-9, and QA-2 scenario 3.

**Caps:** Developer phase: Node ≤3, AO freeze pytest ≤2, harness ≤2. QA: Node 1, core 1, harness 1. A fresh Final Review.

**What it changes:**
- **F1:** at 1100 px and narrower and in Expand, the order below the chart is Risk, Agent, Position. Wide desktop is unchanged. This is CSS grid areas only, with no DOM change.
- **F2:** "current minute" and "in progress" are said only for the clock's current minute or current 15-minute bucket. With no clock, nothing is said.
- **F3:** a history read unanswered for 15 s (`AO_HISTORY_WAIT_MS`, read on the existing 2 s render; no new timer, no automatic read) shows "Chart history did not arrive within 15 s." with Load again.
  - Load again supersedes the read through a per-symbol generation number and sends exactly one GET.
  - A superseded read's late answer changes nothing. Only the page's count of unanswered superseded reads goes down.
  - While one superseded read is unanswered, Load again is not offered and is refused. A Load-again chain therefore has at most 2 unanswered reads.
  - The GET stays a GENERAL read under `stop_priority.js`, so an Emergency Stop preempts it.
- **F4:** Expand is hidden in View details (an AO-subject CSS rule) and refused there. Escape counts Expand only in the default layout. The key table's Escape row says so.
- **F5:** the real-data 1W text reads "k of 5 trading days have bars", adds "first day from HH:MM" when the first minute is after 09:30, and names the 2000-bar read limit.
- **F6:**
  - Coordinator: the reasons and keys in `test_ao_freeze.py`, the three `SEMANTIC_AO` sentences (including `aoRepaint`), and this ledger.
  - Developer: the comments, design item 30, `FEATURE_MAP.md` row 39, and the check names AO-C09, AO-C10 and AO-C10b.

**Developer evidence** (not independent):
- Node `dev-p1b-1`: 451 passed, 0 failed.
- Node `dev-p1b-2`: 451/0 (tree `63caa316`).
- Harness `dev-p1b-1`: 970 checks, 0 failed (1159.6 s, tree `63caa316`). It includes the new AO-C13 and AO-C03c-15s.
- One Developer harness run was left unused.

**Independent results for snapshot m3p1b** (`20608ee571be7a0482ed6ba7b05d4e7fb50d82fb`, tree `6c0f7814`), from the QA logs in `ao-tooling\logs` (one fingerprint `4749ac46…` across the four kinds):
- Node `qa-m3p1b`: 451 tests, 451 passed, 0 failed.
- Core group `qa-m3p1b`: 968 passed.
- Harness `qa-m3p1b`: PASS, 970 checks, 0 failed, 0 flow, JS or console errors, 0 HTTP 5xx, 0 blocked external calls (1153.7 s).
- Full suite `qa-m3p1b-full`: 3612 passed.
- The review index `ao-tooling\tools\ao_reviews.idx` holds a QA PASS (agent `a630d0c29235da5d9`, Opus 5.5) and a Final Review PASS (agent `a8259fa1a6173a4b5`, Fable 5.2) for that commit; both reports are verbatim in `project-planning\TASK_AO_REVIEWS_VERBATIM_2026-11-13.md`.

**Committed locally** as `267bb1c14ee75d7745827e31605e670fe92f2546` (tree `6c0f7814`, the snapshot tree) through `ao_coord -Action commit`. The branch has no upstream; not pushed.

## P2: Portfolio overview (owner COA `AUTH\COORD_206.md`, 2026-11-28)

**Authority:** the owner's COA `COORD_206` item 1 (`AO/AO-P2-DEV`, AO owner `da-idx-6d`): the design `project-planning\TASK_AO_P2_SCOPE_AND_DESIGN_2026-11-22.md` §1–§7, OD-P2-1 to OD-P2-6 and OD-P2-8 option (a) each, OD-P2-7 option (b) (one QA full suite, so the commit gate can pass).

**Caps (whole milestone):** Node ≤ 5, targeted pytest ≤ 4, core group 1, harness ≤ 3, full suite 1 (QA only). Developer: Node ≤ 3, harness ≤ 2, targeted pytest ≤ 1. AO Coordinator: Node 1, targeted pytest ≤ 3.

**What it adds:** AO's own `#ao-pf` section, directly before main's `#pui-positions` on POSITIONS (see `DESIGN_AO_TRADING_TERMINAL_UI.md` item 31): the four source cards with state and time, the money summary (PAPER and the user-managed account's equity in two cells, no P/L total), the four ownership groups as separate tables, the exposure folds and the P/L footnote. Built from memory only (no request, timer or listener), rebuilt by `aoTick` only when an input changed.

**Coordinator bookkeeping:**
- the P2 `SEMANTIC_AO` sentences (in `ao-tooling\ao_declarations.json`) for `product_ui.js`, `product_ui.css` and `flows.py`;
- one P2 `ALLOWED_LINES_AO` entry, the `#pui-positions` alias line of `aoPfEnsure`;
- the `flows.py` undo regex and replace string with `ao_portfolio_center`;
- one restoration in `product_ui.js`: P1's declared line `aoChartTick(); … // Task AO P1 …` in `aoTick` had lost two spaces before its comment in the Developer's edit; it is back byte for byte to the declared text.

Evidence and the independent results follow in the next milestone's commit (a commit cannot hold evidence about its own tree).
