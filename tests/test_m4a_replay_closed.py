"""
S5 M4a (E12, owner D2 option A, D7): the ungated replay over the app's own bar store is closed, fail-closed, at its single history loader.
  R01  load_stored_series refuses before any database access (sqlite3.connect is never called)
  R02  the refusal is unconditional: a valid synthetic store with a bar still refuses, and nothing is read or written
  R03  python -m ppe.replay (main) refuses and writes nothing
  R04  python -m demand.replay (main) refuses and writes nothing
  R05  the pure replay functions run as before on a synthetic series (their text is byte-identical to BASE_M4A: tests/test_m4a_freeze.py F02M)
Synthetic data only; temporary files only; no network; no real database.
"""
import hashlib
import json
import random
import sqlite3
import sys
from dataclasses import asdict
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from demand import replay as DR  # noqa: E402
from ppe import replay as RP  # noqa: E402
from ppe.inputs import DailyBar  # noqa: E402

CODE = "UNGATED_REPLAY_CLOSED"


def _sessions(n, end=date(2026, 9, 28)):
    out, d = [], end
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return list(reversed(out))


def _walk(seed, n=160, vol=0.015):
    rnd, c, out = random.Random(seed), 100.0, []
    for d in _sessions(n):
        o = c
        c = max(1.0, c * (1.0 + rnd.gauss(0.0, vol)))
        out.append(DailyBar(date=d, open=o, high=max(o, c) * 1.004, low=min(o, c) * 0.996, close=c, volume=1_000_000.0 + rnd.randint(0, 50_000)))
    return out


def _store(path: Path):
    """A synthetic Stage 3.2-shaped store with one dataset and one bar (the shape tests/test_ppe_56.py:_bar_store writes)."""
    conn = sqlite3.connect(str(path))
    conn.executescript("""
    CREATE TABLE historical_bar_datasets (dataset_id TEXT PRIMARY KEY, symbol TEXT NOT NULL, source TEXT NOT NULL, feed TEXT NOT NULL, adjustment TEXT NOT NULL,
      timeframe TEXT NOT NULL, requested_start TEXT NOT NULL, requested_end TEXT NOT NULL, first_session TEXT, last_session TEXT, bar_count INTEGER NOT NULL,
      content_hash TEXT NOT NULL, fetched_at TEXT NOT NULL);
    CREATE TABLE historical_daily_bars (dataset_id TEXT NOT NULL, session_date TEXT NOT NULL, bar_timestamp TEXT NOT NULL, open REAL NOT NULL, high REAL NOT NULL,
      low REAL NOT NULL, close REAL NOT NULL, volume REAL NOT NULL, PRIMARY KEY (dataset_id, session_date));""")
    conn.execute("INSERT INTO historical_bar_datasets VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                 ("0" * 32, "NVDA", "test", "iex", "all", "1Day", "2026-09-28", "2026-09-28", "2026-09-28", "2026-09-28", 1, "0" * 64, "2026-09-29T00:00:00Z"))
    conn.execute("INSERT INTO historical_daily_bars VALUES (?,?,?,?,?,?,?,?)", ("0" * 32, "2026-09-28", "2026-09-28T04:00:00Z", 10.0, 11.0, 9.0, 10.5, 1000.0))
    conn.commit()
    conn.close()
    return path


def _connect_spy(monkeypatch):
    calls = []
    real = sqlite3.connect

    def spy(*a, **k):
        calls.append((a, k))
        return real(*a, **k)
    monkeypatch.setattr(RP.sqlite3, "connect", spy)
    return calls


def _refused(e):
    assert isinstance(e.value, RP.ReplayClosed) and isinstance(e.value, RuntimeError)
    assert e.value.code == RP.UNGATED_REPLAY_CLOSED == CODE and str(e.value).startswith(CODE + ": ")


def test_R01_load_stored_series_refuses_before_any_database_access(tmp_path, monkeypatch):
    calls = _connect_spy(monkeypatch)
    missing = tmp_path / "never_created.db"
    for args in ((str(missing),), (str(missing), ["NVDA"])):
        with pytest.raises(RP.ReplayClosed) as e:
            RP.load_stored_series(*args)
        _refused(e)
    assert calls == [] and not missing.exists() and list(tmp_path.iterdir()) == []


def test_R02_the_refusal_is_unconditional_even_for_a_valid_store(tmp_path, monkeypatch):
    db = _store(tmp_path / "bars.db")
    assert RP.stored_symbols(str(db)) == ["NVDA"]                                                   # the store is valid (stored_symbols stays open)
    before, files = hashlib.sha256(db.read_bytes()).hexdigest(), sorted(p.name for p in tmp_path.iterdir())
    calls = _connect_spy(monkeypatch)
    for args in ((str(db),), (str(db), ["NVDA"]), (str(db), None)):
        with pytest.raises(RP.ReplayClosed) as e:
            RP.load_stored_series(*args)
        _refused(e)
    assert calls == []                                                                               # no bar is read
    assert hashlib.sha256(db.read_bytes()).hexdigest() == before and sorted(p.name for p in tmp_path.iterdir()) == files


def test_R03_ppe_replay_main_refuses_and_writes_nothing(tmp_path, monkeypatch):
    db, out = _store(tmp_path / "bars.db"), tmp_path / "out"
    calls = _connect_spy(monkeypatch)
    with pytest.raises(RP.ReplayClosed) as e:
        RP.main(["--db", str(db), "--out", str(out)])
    _refused(e)
    assert calls == [] and not out.exists()
    with pytest.raises(RP.ReplayClosed) as e:
        RP.run(str(db), out, symbols=["NVDA"], packets_by_symbol={})
    _refused(e)
    assert calls == [] and not out.exists()


def test_R04_demand_replay_main_refuses_and_writes_nothing(tmp_path, monkeypatch):
    db, out = _store(tmp_path / "bars.db"), tmp_path / "out"
    calls = _connect_spy(monkeypatch)
    assert DR.load_stored_series is RP.load_stored_series                                           # demand reuses the single loader
    with pytest.raises(RP.ReplayClosed) as e:
        DR.main(["--db", str(db), "--out", str(out), "--sim-symbols", "0"])
    _refused(e)
    assert calls == [] and not out.exists()
    with pytest.raises(RP.ReplayClosed) as e:
        DR.run(str(db), out, symbols=["NVDA"], sim_symbols=0)
    _refused(e)
    assert calls == [] and not out.exists()


def test_R05_the_pure_replay_functions_are_unchanged(tmp_path, monkeypatch):
    series = {"NVDA": _walk(31), "SPY": _walk(33, vol=0.008)}
    bench = RP.benchmark_for("NVDA", series)
    rows = RP.replay_symbol("NVDA", series["NVDA"], bench)
    assert rows == RP.replay_symbol("NVDA", series["NVDA"], RP.benchmark_for("NVDA", series))        # deterministic
    assert len(rows) == 160 - RP.FIRST_EVAL_SESSIONS and [r.session for r in rows] == [b.date.isoformat() for b in series["NVDA"][RP.FIRST_EVAL_SESSIONS:]]
    assert any(r.stretch is not None for r in rows) and all(-100 <= r.stretch <= 100 for r in rows if r.stretch is not None)
    k = RP.FIRST_EVAL_SESSIONS + 30
    cut = {s: bars[:k + 1] for s, bars in series.items()}                                            # point in time: no session after k exists
    early = RP.replay_symbol("NVDA", cut["NVDA"], RP.benchmark_for("NVDA", cut))

    def score(r):
        return (r.session, r.stretch, r.stretch_status, r.label, r.coverage, r.direction, r.components, r.confidence, r.confidence_status, r.benchmark_kind)
    assert len(early) == 31 and [score(r) for r in early] == [score(r) for r in rows[:31]]           # the score never reads a later session
    calls = []

    def stored_series_double(db_path):                                                                # test-only seam (the loader itself refuses: R01-R04)
        calls.append(db_path)
        return series
    monkeypatch.setattr(RP, "load_stored_series", stored_series_double)
    summary = RP.run("synthetic-only", tmp_path / "out", symbols=["NVDA"], packets_by_symbol={})
    written = [json.loads(line) for line in (tmp_path / "out" / "ppe_replay_rows.jsonl").read_text(encoding="utf-8").splitlines()]
    assert calls == ["synthetic-only"] and written == [json.loads(json.dumps(asdict(r), separators=(",", ":"))) for r in rows]
    assert {k: v for k, v in summary.items() if k not in ("per_symbol", "regimes", "weights")} == RP.summarize(rows)
    assert summary["regimes"] == RP.regime_notes(series["SPY"]) and summary["weights"] == RP.WEIGHTS
