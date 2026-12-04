# Agent workflow: development with independent verification

This is the process the owner authorized on 2026-11-13 for **Task AO**. It applies to a later task only when the owner explicitly authorizes that task to use it. It never widens a task's scope.

## 1. Roles

| Role | Owns | Must not |
|---|---|---|
| **Coordinator** | Scope and acceptance criteria; the milestone plan; `FEATURE_MAP.md` and `VERIFICATION_LEDGER.md`; triage of findings; all git operations (snapshots, local commits); the freeze bookkeeping script; the final report | Count its own assessment as independent verification; implement product code; push, open a PR, merge or deploy |
| **Developer** | The implementation and its focused tests, in the development worktree only; a changed-file manifest; a reason for every edited production file | Approve its own code; touch the QA worktree, git state or Coordinator tooling; widen scope |
| **QA Verifier** | A verification plan written while development runs; review of the snapshot against the acceptance criteria; tests, static checks and browser checks in the QA worktree; findings with severity and reproducible evidence; re-verification after fixes | Edit the development worktree; fix code; verify code it wrote |
| **Final Reviewer** | An independent PASS, BLOCKED or FAIL verdict on the final snapshot, reading the code, the tests and the QA evidence | Review a different revision from the one tested; approve its own work |

**Models:**
- The Coordinator, Developer and QA Verifier run on Claude Opus 5.5.
- The Final Reviewer runs on Claude Fable 5.2 for architecture, security and trading-safety reviews, and on Opus 5.5 otherwise.
- A substitution is reported.

Independence comes from separate agents with separate context, separate worktrees and a review of the exact snapshot. A different model alone does not make a review independent.

**Reviewer unavailable:** if the reviewer cannot run (for example an external API outage), the result is **REVIEW BLOCKED**, never PASS. Evidence is preserved, and attempts are not repeated indefinitely.

## 2. Worktrees, snapshots and evidence

**Worktrees:**
- `stock-agent-<task>` holds the Developer's branch, created from the latest approved `main`.
- `stock-agent-<task>-qa` is detached, and is checked out at the snapshot under test.
- Both sit beside `stock-agent\`, never inside it. `config.py` loads the `.env` of the checkout it runs from. Some tools still search parent folders for one, so a worktree inside `stock-agent\` could pick up the real `.env`.

**Snapshots:**
- A snapshot is a commit object of the development worktree's exact tree. It is made with `git write-tree` from a copy of the index, then `git commit-tree <tree> -p <branch head>`, and no branch moves.
- QA checks it out detached.
- Evidence is valid only for the tree it ran on. Never set `GIT_INDEX_FILE` for a whole test suite: tests that build their own repositories inherit it.

**Concurrency:**
- At most one writer per worktree at a time.
- Nothing changes the code under an active verification run.
- Heavy runs (pytest, harness) go one at a time.

**Milestone commits:**
- A milestone is committed only when its staged tree equals the verified snapshot's tree. This is asserted before `git commit`.
- The ledger records the commit and the tree.

## 3. The module lifecycle and its gates

1. The Coordinator defines the scope, the acceptance criteria and the files the Developer may touch.
2. The Developer implements in the development worktree. At the same time, QA writes its verification plan from the criteria, reading only.
3. The Developer runs the focused tests and hands over a manifest: files, reasons, tests and results.
4. The Coordinator runs the freeze bookkeeping script, then snapshots.
5. QA verifies the snapshot in the QA worktree. It records findings as HIGH, MED, LOW or INFO, each with a reproduction.
6. The Coordinator triages by evidence. Confirmed findings go back to the Developer. QA re-verifies the new snapshot, and every affected check runs again.
7. The Final Reviewer reviews the final snapshot.
8. Regression on the final snapshot: Node tests, the affected pytest files and the freeze tests, the CI core group in CI order, and the browser harness when UI changed.
9. The local commit (tree equals snapshot) and its ledger entry.

The full test suite runs once implementation and fixes have settled, on the final tree. A result from an earlier tree is never reused for changed code.

**PASS:** a module is PASS only with no open HIGH or MED finding and a Final Reviewer PASS.

**Severity:**
- **HIGH:**
  - a trading-safety or security defect;
  - a display that misrepresents execution, positions or safety state;
  - an unrequested side effect (a write, an evaluation, a broker or model call);
  - a regression of a pinned behaviour.
- **MED:**
  - a functional defect;
  - an unmet acceptance criterion;
  - misleading text;
  - a test that cannot fail;
  - test-environment contamination.
- **LOW:** a minor defect, or a test gap with no present impact.
- **INFO:** a note.

## 4. Approval boundaries

**Authorized for an approved task:**
- reading the repository and the read-only API contracts;
- changing frontend presentation and navigation;
- refactoring the frontend within scope;
- client-side performance work;
- tests;
- isolated development servers and the browser harness (simulated data, temporary databases);
- documentation;
- local branches and commits.

**Each needs the owner's separate approval:**
- push;
- a remote PR;
- a merge;
- a deploy;
- any change to the live server, its database, its scheduled tasks or deployment scripts;
- broker accounts, orders and positions;
- credentials and secret stores;
- Paper Auto, arming, the trading mode, Emergency Stop or Pause behaviour;
- strategy evaluation, proposal generation, execution and risk engines;
- new APIs, migrations, broker integrations or paid providers;
- package installation.

When an action needs approval, it is recorded as a blocker and other safe work continues. A permission check is never worked around.

## 5. Verification commands

Tests and checks run through one Coordinator-owned wrapper. The allow rules match its exact command lines:

```
& '<scratchpad>\ao\tools\ao_verify.ps1' -Worktree <ao|ao-qa> -Suite <node|pytest|group|harness|ci-check|diff|status>
```

**How it works:**
- Variable inputs are data in `<scratchpad>\ao\jobs\<worktree>.<suite>.json`, written with the Write tool before the run, for example: `{"tests": ["tests/test_ao_freeze.py"], "tag": "qa-m1"}`.
- The wrapper validates every value. It only runs inside the two task worktrees.
- It refuses when a `GIT_*` variable other than the interactive ones is set or when a stray `data\stock_agent.db` exists, and it reports one created by the run.
- It ends with `AO_VERIFY result=... exit=...`.

**Version 2 (since 2026-11-14):**
- **One heavy run at a time.** pytest, group and harness take an exclusive lock with no queue. A second heavy run ends BUSY (exit 75) at once and writes no log, and so does a heavy run while any pytest, harness or CI-group process is running. Launch the next run only after the previous run's completion notification.
- **The tested source.** Each run records a SHA256 fingerprint of the exact tested source (staged, unstaged and untracked changes) and the content tree id.
- **Changes during the run.** A source change, even one made and undone, or a HEAD move during the run makes the result INVALID (exit 67), never PASS. The changed paths are listed in the log.
- **Commit evidence.** Only a QA run on a clean snapshot checkout whose tree id equals the snapshot's tree can count. The QA worktree must also have no `.env` file and no assume-unchanged or skip-worktree flag.
- **Bytecode.** Python's bytecode cache goes to a per-run folder outside the worktree.
- **Rules for agents.** Do not edit the worktree while a run of it is running. Do not poll progress: the completion notification arrives by itself.

**Rules for agents:**
- The wrapper's folder is denied to the file tools, so agents cannot change it.
- Read files with the Read, Grep and Glob tools.
- Inspect git with the Bash tool's read-only forms.
- Never import project modules outside pytest: importing `config` loads `.env`, and importing the server creates `data\stock_agent.db`.

The whole suite runs with `{"full": true}`, takes about 100 minutes, and runs in the background.

The permission rules and why each is safe are in the owner's audit (`project-planning\TASK_AO_PERMISSION_AUDIT_2026-11-13.md`). A new session's scratchpad path needs new rules of the same exact form.

## 6. Freeze bookkeeping

Every earlier stage is frozen by tests that pin its change set and texts. Each new task is one more stage in `tests/freeze_ledger.py`, which declares:
- `BASE_<x>`, `NEW_<x>` and `EDITED_<x>`;
- `SEMANTIC_<x>`: each production file changed on purpose, with its reason;
- `INSTRUMENTATION_<x>` and `NEW_LEDGER_<x>`;
- `UNDO_<x>`: exact old/new pairs for every edit to an older test;
- `SEMANTIC_TESTS_<x>`: each changed test definition, with its reason;
- the `pre_<x>` and `undo_<x>` helpers, and the re-hashed ledger entries.

The task's own freeze test pins all of this. The newest earlier freeze tests are re-anchored ("design 7a"), so they read the task's files at its base commit.

The Coordinator regenerates this with a script after each milestone, from the base texts, so the result is reproducible. A freeze failure is a finding, never something to silence.

## 7. Recovering interrupted work

- **Developer interrupted:** the worktree on disk is the truth. The Coordinator inspects `git status`, re-runs the focused tests and snapshots again.
- **Verification interrupted:** its partial evidence is discarded, and the run repeats on the same snapshot.
- **A stray `data\stock_agent.db`:** stop. Find the import that made it (always an import outside pytest). Remove it only after inspection.
- **A long run killed or the machine asleep:** check the power events before killing anything. A sleep pauses the run, it does not fail it. Kill by the pytest arguments, never by the worktree path. Remove the wrapper's lock only if its process is gone.
- **A permission refusal:** record the action and the reason as a blocker, and continue the other safe work.
- **API outage for an agent:** preserve the evidence, report BLOCKED and do not retry indefinitely.
