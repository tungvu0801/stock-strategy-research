# Contributing

This repository is a stock trading research agent with a paper-trading executor. Work happens in numbered, owner-authorized stages. Every earlier stage is frozen by tests.

- `AGENT_WORKFLOW.md`: roles, gates and approval boundaries for authorized multi-agent tasks.
- `DESIGN_*.md`: each stage's design.
- `FEATURE_MAP.md`: what the terminal can do today.

## Running the checks

| Check | Command (from the repository root, with the project's Python 3.12 virtual environment) |
|---|---|
| All Python tests | `python -m pytest tests -q -p no:cacheprovider` (about 75 minutes; CI splits it into the groups in `.github/ci/pytest_groups.json`) |
| One CI group in CI's order | `python scripts/ci_pytest_groups.py run core -- -q -ra` |
| The group manifest | `python scripts/ci_pytest_groups.py check` (every `tests/test_*.py` must belong to exactly one group) |
| Node tests (frontend models) | `node --test "tests/frontend/*.test.cjs"` (no packages; `node:test` only) |
| Browser harness | `python -m browser_tests.run --out <a folder outside the repository>` (headless Edge, simulated data, its own temporary database) |

Rules that keep the checks honest:

- **Use only isolated data.** The test suite works on a temporary copy of the checkout's `data/stock_agent.db` when one exists, and never writes the real one. The harness builds its own database and refuses an existing one. Never run tests in the live folder.
- **Never import project modules outside pytest.** Importing `config` loads `.env`, and importing the server creates `data/stock_agent.db`.
- **Keep the worktree clean.** An untracked file inside the repository counts as a change for the freeze tests. Write harness output outside it.

## Frontend conventions

- Plain JavaScript, no build step, no packages. Testable logic lives in pure UMD factories (`module.exports` under Node, a global in the page) with no DOM, network or storage at module scope.
- New Node tests go in **new** `tests/frontend/*.test.cjs` files. Existing files have pinned pass counts.
- **Escaping.** Every value that reaches markup goes through the project's `esc()` encoder. The XSS-01 tests walk every module.
- **No unsafe constructs.** The CSP is `script-src 'self'`. So no inline script or handler, `eval`, string timer, `insertAdjacentHTML`, `.src=` or `.href=` assignment, `window.open`, or new HTML page.
- **Load order.** `frontend/index.html` keeps `app.js` first, `stop_priority.js` second and `product_ui.js` last.
- **Reads.** Reads go through `window.fetch`, so the intent header and the Emergency Stop priority apply. A read must handle an abort quietly; the harness fails on any `console.error`.
- **Wording.** No recommendations, scores or advice, and none of the banned words the tests pin. Never show an unsent order as sent, an unreported fill as filled, or an unknown value as zero.

## Freeze bookkeeping

Each stage registers itself in `tests/freeze_ledger.py`:
- its base commit;
- its new, edited and intentionally changed files, with a reason for each;
- exact undo pairs for every edit to an older test;
- every changed test definition;
- the re-hashed ledger entries.

Its own freeze test pins all of this (see `AGENT_WORKFLOW.md`, section 6). If an older freeze test fails, declare the change or undo it. Never weaken the older test.

## Git

- Branch from the latest approved `main` into a sibling worktree, outside `stock-agent/`.
- Commit or push only with the owner's approval. Never force-push, rebase shared history, amend or skip hooks.
- Commit and PR texts end with the attribution lines in use for the session.
