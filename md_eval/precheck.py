"""md_eval/precheck.py - LF1 / R4-T3: the outcome-free TEST count. Before a pre-registration's TEST segment is opened, it counts what the frozen
book COULD enter there, from the decision views alone, so the owner can see whether the TEST range can reach the pre-registered n_min before the
one look is spent. It never opens TEST, never fills, never marks and never computes a return.

Reads (P-1): the manifest (the dataset identity, the contract and the licence gates), the calendar (provider.sessions, provider.session_times)
and, for each decision session d of the TEST range (every session but the last, as the engine decides), provider.as_of(close of d) only, handed
to the source in a DecisionContext. It never calls the provider's fill-price channel (A2) or any full-history query, never reads a bar knowable
after d for a decision at d, and never builds or runs the engine (md_eval.engine is not imported). The holdout ledger is only read (P-3). The
counting runs inside isolation.offline().

Refused before any data read (P-2, PrecheckRefused): book overrides (book.check_frozen); a range other than the pre-registration's
segments.TEST; no PREREG_RECORDED entry for the pre-registration's sha256; a TEST_OPENED entry for (pre-registration, dataset)
(HoldoutLedger.test_open_entry).

Counts (P-4), with the frozen book (md_eval.BOOK through book.rank and book.decide_strategy_entries, the engine's own decision rule) and the fixed,
outcome-free equity cfg.initial_cash for sizing; no fill, mark or outcome is used:
  test_signals          every signal the source returns at the decision sessions
  upper_bound_entries   each session on its own, holdings ignored: the rank, max_new_per_session and max_per_sector among that session's picks
                        (and the book's per-signal refusals: embargo, purge boundary, sizing)
  conservative_entries  every accepted entry fills at the next session and then holds its slot and its sector for exactly max_hold sessions
                        (the fill session included: the engine's TIME exit; no early exit by stop, target or source), under max_positions and
                        max_per_sector; a signal without max_hold holds to the end of the range
  refused               each schedule's refusals counted by reason (strategy_notional's NO_DECISION_PRICE / INVALID_STOP included)
The source sees a book snapshot with cfg.initial_cash as cash and equity and no position (the same context for both schedules).
n_min (P-5, decision D-1): exposure_sessions = the distinct TEST sessions with at least one open position under the conservative schedule;
meets_n_min = exposure_sessions >= thresholds.n_min_sessions. The precheck reports this and never opens TEST itself.
Deterministic (P-6): the same inputs give the same output; it carries the pre-registration sha256, the dataset sha256, the source identity,
PRECHECK_VERSION and its own sha256 (precheck_sha256)."""
from __future__ import annotations

import hashlib
import json
from typing import Dict, Optional

from md_eval import BOOK
from md_eval import book as BK
from md_eval import prereg as PR
from md_eval.contract import check_version, is_missing, licence_gate
from md_eval.isolation import offline
from md_eval.view import BookSnapshot, DecisionContext

PRECHECK_VERSION = "md_eval_precheck_v1"


class PrecheckRefused(RuntimeError):
    pass


def _sha256(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()


def _test_opened(holdout, prereg_sha256: str, dataset_sha256: str):
    """The TEST_OPENED entry for (pre-registration, dataset), or None: HoldoutLedger.test_open_entry, a read."""
    return holdout.test_open_entry(prereg_sha256, dataset_sha256)


def _decision_view(provider, session: str):
    """The point-in-time view at the close of `session`: the only data the precheck reads."""
    return provider.as_of(provider.session_times(session)[1])


def _sector(instruments: dict, static_map: Optional[dict], iid: str) -> str:
    """The engine's sector rule: the instrument's sector, else the static map's, else the one shared UNKNOWN bucket."""
    ins = instruments.get(iid)
    if ins is not None and not is_missing(ins.sector) and ins.sector:
        return str(ins.sector)
    entry = (static_map or {}).get(iid) or {}
    return str(entry["sector"]) if entry.get("sector") else "UNKNOWN"


def _tally(counts: Dict[str, int], refused) -> None:
    for _signal, why in refused:
        counts[why] = counts.get(why, 0) + 1


def precheck(provider, source, cfg, prereg: dict, *, holdout) -> dict:
    """The outcome-free TEST count of `source` on the pre-registration's TEST range (cfg: the TEST run's configuration). See the module."""
    try:
        BK.check_frozen(cfg.book_overrides)
    except ValueError as e:
        raise PrecheckRefused(str(e)) from e
    if getattr(source, "role", None) != "STRATEGY":
        raise ValueError("the precheck counts the frozen STRATEGY book: a STRATEGY source only")
    sha = PR.validate(prereg)
    test = list(prereg["segments"]["TEST"])
    if [cfg.start_session, cfg.end_session] != test:
        raise PrecheckRefused(f"the range {cfg.start_session}..{cfg.end_session} is not the pre-registered TEST segment {test[0]}..{test[1]}")
    m = provider.manifest()
    check_version(m)
    licence = licence_gate(m)
    if holdout.prereg_entry(sha) is None:
        raise PrecheckRefused("no PREREG_RECORDED entry for this pre-registration: the precheck runs only on a recorded pre-registration")
    if _test_opened(holdout, sha, m.content_sha256) is not None:
        raise PrecheckRefused("TEST_OPENED already exists for this pre-registration and dataset: the precheck runs only before the look")
    equity = float(cfg.initial_cash)
    with offline() as attempts:
        sessions = list(provider.sessions(test[0], test[1]))
        if not sessions:
            raise PrecheckRefused("the TEST range holds no calendar session")
        last = len(sessions) - 1
        n_signals = n_upper = n_conservative = 0
        refused_upper: Dict[str, int] = {}
        refused_conservative: Dict[str, int] = {}
        held_windows = []                                    # (instrument_id, sector, fill index, last held index): the conservative schedule
        exposed = set()
        for i, d in enumerate(sessions[:-1]):                # the engine decides at every session but the last
            view = _decision_view(provider, d)
            ctx = DecisionContext(view, d, BookSnapshot(session=d, cash=equity, equity=equity, stale_equity=False, positions=()))
            signals = list(source.entries(ctx))
            n_signals += len(signals)
            ranked = BK.rank(signals)
            instruments = {x.instrument_id: x for x in view.instruments()}
            sector_of = lambda iid: _sector(instruments, cfg.static_map, iid)  # noqa: E731
            accepted, refused = BK.decide_strategy_entries(ranked, i=i, last_index=last, embargo=cfg.embargo_sessions, held={}, exiting=set(),
                                                           equity=equity, sector_of=sector_of)
            n_upper += len(accepted)
            _tally(refused_upper, refused)
            held = {iid: sec for iid, sec, f, z in held_windows if f <= i <= z}
            exiting = {iid for iid, sec, f, z in held_windows if f <= i and z == i}          # its last held close is d: the TIME exit is decided at d
            accepted, refused = BK.decide_strategy_entries(ranked, i=i, last_index=last, embargo=cfg.embargo_sessions, held=held, exiting=exiting,
                                                           equity=equity, sector_of=sector_of)
            n_conservative += len(accepted)
            _tally(refused_conservative, refused)
            for s, _notional, sec in accepted:
                f = i + 1
                z = last if s.max_hold is None else min(last, f + max(int(s.max_hold), 1) - 1)
                held_windows.append((s.instrument_id, sec, f, z))
                exposed.update(range(f, z + 1))
        identity = source.identity()
    if attempts:
        raise PrecheckRefused(f"a socket or SQLite access was attempted while counting: {attempts}")
    n_min = prereg["thresholds"]["n_min_sessions"]
    out = {"precheck_version": PRECHECK_VERSION, "prereg_sha256": sha, "dataset_sha256": m.content_sha256, "dataset_id": m.dataset_id,
           "source": identity, "licence": licence, "test_range": test, "test_sessions": len(sessions), "decision_sessions": last,
           "book": dict(BOOK), "sizing_equity": equity, "embargo_sessions": cfg.embargo_sessions,
           "static_map_sha256": _sha256(cfg.static_map) if cfg.static_map else None,
           "test_signals": n_signals, "upper_bound_entries": n_upper, "conservative_entries": n_conservative,
           "refused": {"upper_bound": dict(sorted(refused_upper.items())), "conservative": dict(sorted(refused_conservative.items()))},
           "exposure_sessions": len(exposed), "n_min_sessions": n_min, "meets_n_min": len(exposed) >= n_min}
    out["precheck_sha256"] = _sha256(out)
    return out
