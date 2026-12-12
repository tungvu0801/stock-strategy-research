"""Train 2 (COORD_784/1, T2-BE-TEST2): the timed scan producer ``scan_automation.save`` and its install script.

Contract: T2_API_CONTRACT.md r1 (3c18fffd...) section 2.5 (D-BE-1 T-A, D-BE-2, D-BE-3) and AC-2, AC-7, AC-9.

Interface fixed by these tests (test first; the build supplies it):
- ``scan_automation.save.save(store, *, as_of, folder=None, interval_minutes=1440,
  schedule="WEEKDAYS_AFTER_CLOSE", **scan_kwargs) -> dict``: it calls ``market_scan.run.run_scan`` (looked up
  on the module at call time) with ``store``, ``as_of`` and ``scan_kwargs``, writes
  ``scan_<as_of UTC as %Y%m%dT%H%M%SZ>.json`` (the bytes of ``market_scan.run.dumps(doc)`` as UTF-8, no BOM)
  and ``automation_status.json`` into ``folder`` (default ``None``, meaning ``scanner_feed.feed.SCAN_DIR`` looked up on
  that module at call time, never bound at import or as a default argument; D-T2-10), each through a
  temporary file in that folder and a move, and returns the document. It never overwrites a scan file:
  it records ERROR and raises ``FileExistsError``. When ``run_scan`` raises, it records ERROR and re-raises.
- ``scan_automation.save.build_parser()`` -> the CLI's argparse parser (``--store`` required, ``--as-of``,
  ``--folder``, ``--interval-minutes`` default 1440, ``--schedule`` default WEEKDAYS_AFTER_CLOSE).
- ``scripts/install_market_scan_task.ps1``: one weekday task after the close; read here as text only.

Safety (AC-7): the store is synthetic, built under tmp_path by the helpers of tests/test_market_scan_75.py
(no real data, no live store); every output folder is under tmp_path; the CLI's main is never called and
the install script is never run; socket connects are refused for the producer run. D-T2-10 (COORD_788/1):
every test that reaches the default folder first redirects every module-level binding of it to tmp_path
(P06, P12), and every test checks that the worktree's real data/market_scans/ is unchanged.
"""
from __future__ import annotations

import ast
import hashlib
import importlib
import inspect
import json
import os
import shutil
import socket
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

import test_market_scan_75 as M75
from market_scan import run as R

ROOT = Path(__file__).resolve().parents[1]
STATUS_KEYS = {"format", "last_run_at", "last_run_status", "interval_minutes", "schedule"}
FORBIDDEN_TOP = {
    "execution", "safety", "paper", "proposals", "setups", "autorun", "history_store", "broker", "robinhood",
    "account_refresh", "api", "config", "socket", "ssl", "http", "urllib", "requests", "ftplib", "smtplib",
    "subprocess", "threading", "_thread", "multiprocessing", "concurrent", "asyncio", "sched",
}


def _save():
    return importlib.import_module("scan_automation.save")


def _world(tmp_path):
    w = M75.world(tmp_path / "world")
    kwargs = dict(archive_root=w.archive.root, core=M75.TEST_CORE, watchlist=M75.WATCH, tmp_root=None)
    return w, kwargs


def _scan_name(as_of: datetime) -> str:
    return "scan_" + as_of.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ".json"


@pytest.fixture()
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("network use in the producer")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


# D-T2-10 (COORD_788/1): the worktree's real data/market_scans/ is the same before and after every test.
REAL_SCANS = Path(__file__).resolve().parents[1] / "data" / "market_scans"


def _real_scans_state():
    if not REAL_SCANS.exists():
        return None
    if not REAL_SCANS.is_dir():
        return [("", hashlib.sha256(REAL_SCANS.read_bytes()).hexdigest())]
    return sorted((p.relative_to(REAL_SCANS).as_posix(),
                   hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "<dir>")
                  for p in REAL_SCANS.rglob("*"))


@pytest.fixture(autouse=True)
def _real_market_scans_unchanged():
    before = _real_scans_state()
    yield
    assert _real_scans_state() == before, "the real data/market_scans/ changed"


# BE-S2/BE-S3 (COORD_789/1): before any call or request, every module-level binding of a default folder is
# redirected. Values are compared as resolved paths (a relative value is taken from the worktree root, where
# pytest starts). A binding equal to the folder, or to a proper ancestor of it below the worktree root, is
# pointed at its counterpart under tmp_base; a container (dict, list, tuple, set, one level deep) holding
# either fails the test before any call. The worktree root itself is never redirected.
_WT_ROOT = Path(__file__).resolve().parents[1]


def _resolved(value):
    try:
        p = Path(value)
        return (p if p.is_absolute() else _WT_ROOT / p).resolve()
    except (TypeError, ValueError, OSError):
        return None


def _loaded(*prefixes) -> list:
    return [m for n, m in sorted(list(sys.modules.items()), key=lambda kv: kv[0])
            if m is not None and any(n == p or n.startswith(p + ".") for p in prefixes)]


def _redirect_default(monkeypatch, modules, original, tmp_base: Path) -> Path:
    root = _WT_ROOT.resolve()
    original = _resolved(original)
    assert original is not None and original != root, original
    inside = root in original.parents
    target = tmp_base / (original.relative_to(root) if inside else original.name)
    swaps = {original: target}
    if inside:
        for anc in original.parents:
            if anc == root:
                break
            swaps[anc] = tmp_base / anc.relative_to(root)
    for mod in modules:
        for name, value in list(vars(mod).items()):
            if name.startswith("__"):
                continue
            if isinstance(value, (str, os.PathLike)):
                hit = _resolved(value)
                if hit in swaps:
                    monkeypatch.setattr(mod, name, swaps[hit])
            elif isinstance(value, (dict, list, tuple, set, frozenset)):
                items = [x for kv in value.items() for x in kv] if isinstance(value, dict) else list(value)
                for item in items:
                    if isinstance(item, (str, os.PathLike)):
                        assert _resolved(item) not in swaps, (
                            f"{mod.__name__}.{name} holds the default folder or an ancestor of it in a container")
    target.mkdir(parents=True, exist_ok=True)
    return target


def _redirect_default_folder(monkeypatch, save_mod, tmp_base: Path) -> Path:
    """BE-S1: the default must be None before anything is changed or called; then the default folder
    scanner_feed.feed.SCAN_DIR is redirected in every loaded scanner_feed and scan_automation module."""
    assert inspect.signature(save_mod.save).parameters["folder"].default is None
    feed = importlib.import_module("scanner_feed.feed")
    return _redirect_default(monkeypatch, _loaded("scanner_feed", "scan_automation"), feed.SCAN_DIR, tmp_base)


# --- the producer -------------------------------------------------------------------------

def test_P01_save_writes_exactly_the_scan_file_and_the_status_file(tmp_path, no_network):
    w, kwargs = _world(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    doc = _save().save(w.store.path, as_of=M75.T, folder=out, **kwargs)
    assert isinstance(doc, dict) and doc["scan"] == "market_scan_v1"
    assert sorted(p.name for p in out.iterdir()) == sorted([_scan_name(M75.T), "automation_status.json"])


def test_P02_the_scan_file_is_utf8_without_bom_and_reads_back_as_the_document(tmp_path, no_network):
    w, kwargs = _world(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    doc = _save().save(w.store.path, as_of=M75.T, folder=out, **kwargs)
    raw = (out / _scan_name(M75.T)).read_bytes()
    assert raw == R.dumps(doc).encode("utf-8")
    assert not raw.startswith(b"\xef\xbb\xbf")
    feed = importlib.import_module("scanner_feed.feed")
    assert feed._parse(out / _scan_name(M75.T)) == json.loads(R.dumps(doc))


def test_P03_the_status_file_records_the_run(tmp_path, no_network):
    w, kwargs = _world(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    doc = _save().save(w.store.path, as_of=M75.T, folder=out, interval_minutes=720, schedule="TEST_SCHEDULE", **kwargs)
    status = json.loads((out / "automation_status.json").read_bytes())
    assert set(status) == STATUS_KEYS
    assert status["format"] == "t2_scan_automation_status_v1"
    assert status["last_run_status"] == doc["run"]["status"]
    assert status["interval_minutes"] == 720 and status["schedule"] == "TEST_SCHEDULE"
    ran = datetime.fromisoformat(status["last_run_at"])
    assert ran.tzinfo is not None and ran.utcoffset() is not None


def test_P04_an_existing_scan_file_is_never_overwritten(tmp_path, no_network):
    w, kwargs = _world(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / _scan_name(M75.T)).write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        _save().save(w.store.path, as_of=M75.T, folder=out, **kwargs)
    assert (out / _scan_name(M75.T)).read_bytes() == b"keep"
    assert json.loads((out / "automation_status.json").read_bytes())["last_run_status"] == "ERROR"
    assert sorted(p.name for p in out.iterdir()) == sorted([_scan_name(M75.T), "automation_status.json"])


def test_P05_a_failed_scan_leaves_no_scan_file_and_records_error(tmp_path, monkeypatch, no_network):
    w, kwargs = _world(tmp_path)
    out = tmp_path / "out"
    out.mkdir()

    def boom(*a, **k):
        raise RuntimeError("synthetic failure")
    monkeypatch.setattr(R, "run_scan", boom)
    with pytest.raises(RuntimeError):
        _save().save(w.store.path, as_of=M75.T, folder=out, **kwargs)
    assert [p.name for p in out.iterdir()] == ["automation_status.json"]
    status = json.loads((out / "automation_status.json").read_bytes())
    assert status["last_run_status"] == "ERROR"
    assert "synthetic failure" not in json.dumps(status)


def test_P06_the_default_folder_is_the_feed_scan_dir(tmp_path, monkeypatch, no_network):
    save_mod = _save()
    assert inspect.signature(save_mod.save).parameters["folder"].default is None
    monkeypatch.chdir(tmp_path)
    w, kwargs = _world(tmp_path)
    out = _redirect_default_folder(monkeypatch, save_mod, tmp_path / "default")
    save_mod.save(w.store.path, as_of=M75.T, **kwargs)
    assert (out / _scan_name(M75.T)).is_file() and (out / "automation_status.json").is_file()


def test_P07_two_runs_at_two_times_keep_both_scan_files(tmp_path, no_network):
    w, kwargs = _world(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    later = M75.T + M75.S * 60
    _save().save(w.store.path, as_of=M75.T, folder=out, **kwargs)
    _save().save(w.store.path, as_of=later, folder=out, **kwargs)
    names = sorted(p.name for p in out.iterdir())
    assert names == sorted([_scan_name(M75.T), _scan_name(later), "automation_status.json"])


def test_P12_the_real_market_scans_folder_is_never_modified_by_the_producer(tmp_path, monkeypatch, no_network):
    assert inspect.signature(_save().save).parameters["folder"].default is None
    monkeypatch.chdir(tmp_path)
    before = _real_scans_state()
    save_mod = _save()
    w, kwargs = _world(tmp_path)
    explicit = tmp_path / "explicit"
    explicit.mkdir()
    save_mod.save(w.store.path, as_of=M75.T, folder=explicit, **kwargs)
    assert _real_scans_state() == before
    redirected = _redirect_default_folder(monkeypatch, save_mod, tmp_path / "redirected")
    save_mod.save(w.store.path, as_of=M75.T, **kwargs)
    assert _real_scans_state() == before
    assert (explicit / _scan_name(M75.T)).is_file() and (redirected / _scan_name(M75.T)).is_file()


def test_P13_a_failed_move_leaves_no_scan_file(tmp_path, monkeypatch, no_network):
    # The moves fail only after run_scan has returned, so that the failure is the producer's own move.
    save_mod = _save()
    w, kwargs = _world(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    failing = pytest.MonkeyPatch()
    reached = []

    def refuse(*a, **k):
        raise OSError("synthetic move failure")

    real_run_scan = R.run_scan

    def run_then_fail_moves(*a, **k):
        doc = real_run_scan(*a, **k)
        reached.append(True)
        for owner, name in ((os, "replace"), (os, "rename"), (Path, "replace"), (Path, "rename"), (shutil, "move")):
            failing.setattr(owner, name, refuse)
        return doc

    monkeypatch.setattr(R, "run_scan", run_then_fail_moves)
    try:
        save_mod.save(w.store.path, as_of=M75.T, folder=out, **kwargs)
    except OSError:
        pass
    finally:
        failing.undo()
    assert reached == [True]
    assert sorted(p.name for p in out.glob("scan_*.json")) == []


# --- the CLI surface, without running it ---------------------------------------------------

def test_P08_the_parser_declares_the_contract_options():
    parser = _save().build_parser()
    args = parser.parse_args(["--store", "x.db"])
    assert args.store == "x.db" and args.interval_minutes == 1440 and args.schedule == "WEEKDAYS_AFTER_CLOSE"
    assert args.as_of is None and args.folder is None
    with pytest.raises(SystemExit):
        parser.parse_args([])


# --- static checks ------------------------------------------------------------------------

def _package_files():
    files = sorted((ROOT / "scan_automation").glob("*.py"))
    assert {f.name for f in files} >= {"__init__.py", "save.py"}
    return files


def test_P09_the_producer_imports_no_order_account_or_network_module():
    stdlib = set(sys.stdlib_module_names)
    for path in _package_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                tops = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    continue
                tops = [(node.module or "").split(".")[0]]
            else:
                continue
            for top in tops:
                assert top not in FORBIDDEN_TOP, f"{path.name}: import {top}"
                assert top in stdlib or top in {"market_scan", "scanner_feed", "scan_automation"}, f"{path.name}: import {top}"


def test_P10_the_producer_has_no_dynamic_code():
    for path in _package_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                assert node.id not in {"eval", "exec", "__import__", "compile"}, f"{path.name}: {node.id}"
            if isinstance(node, ast.Attribute):
                assert node.attr not in {"rmtree", "unlink", "remove", "rmdir"}, f"{path.name}: .{node.attr}"


def test_P11_the_install_script_registers_one_weekday_task_running_the_producer():
    text = (ROOT / "scripts" / "install_market_scan_task.ps1").read_text(encoding="utf-8")
    low = text.lower()
    assert low.count("register-scheduledtask") == 1
    assert "scan_automation.save" in text
    assert "-daysofweek" in low
    for day in ("monday", "tuesday", "wednesday", "thursday", "friday"):
        assert day in low, day
    for day in ("saturday", "sunday"):
        assert day not in low, day
    for word in ("-runlevel highest", "invoke-webrequest", "invoke-restmethod", "set-executionpolicy",
                 "downloadstring", "start-bitstransfer", "market_scan.run "):
        assert word not in low, word
    # BE-1 (T2_AMEND6_NOTE, AUTH COORD_805): the default is 20:30 New York time on a Pacific-time machine, and the
    # header says that -At is local time and that the run must start after 20:00 New York time
    assert text.count("[string]$At = '5:30PM'") == 1
    header = low.split("#>")[0]
    assert "local time" in header and "new york" in header and "20:00" in header
