"""The scan producer: run one market scan and save its document and the automation status file.

T2_API_CONTRACT r1, section 2.5 (D-BE-1, D-BE-2, D-BE-3):

    python -m scan_automation.save --store <path> [--as-of <iso>] [--folder <path>]
                                   [--interval-minutes 1440] [--schedule WEEKDAYS_AFTER_CLOSE]

- The default folder is ``scanner_feed.feed.SCAN_DIR``, looked up when ``save`` is called.
- It writes exactly two files, each to a temporary file in the same folder that is then moved into place:
  ``scan_<as_of UTC as YYYYMMDDTHHMMSSZ>.json`` (the bytes of the scan's ``dumps``, UTF-8 without BOM) and
  ``automation_status.json``. An existing scan file is never overwritten: the run then records ``ERROR``.
- ``last_run_status`` is the document's ``run.status``, or ``ERROR`` when the scan or the save failed. Only
  the exception's type name is printed; no exception text is stored.
- It deletes nothing, opens no network connection and imports no order, account or broker module.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import market_scan.run as _scan_run
from scanner_feed import feed as _feed

DEFAULT_INTERVAL_MINUTES = 1440
DEFAULT_SCHEDULE = "WEEKDAYS_AFTER_CLOSE"
ERROR = "ERROR"


def _aware(value) -> datetime:
    """The scan time: now (UTC) for None, else an aware datetime or ISO 8601 string with an offset."""
    if value is None:
        return datetime.now(timezone.utc)
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("as_of must be a timezone-aware time")
    return value


def scan_file_name(as_of: datetime) -> str:
    return "scan_" + as_of.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ".json"


def _move_into_place(folder: Path, name: str, data: bytes, *, overwrite: bool) -> None:
    """Write ``data`` to a temporary file in ``folder`` (its name never matches scan_*.json), then move it."""
    temporary = folder / ("." + name + ".tmp")
    temporary.write_bytes(data)
    if overwrite:
        os.replace(temporary, folder / name)
    else:
        os.rename(temporary, folder / name)


def _write_status(folder: Path, run_status, interval_minutes: int, schedule: str) -> None:
    status = {
        "format": _feed.AUTOMATION_FORMAT,
        "last_run_at": datetime.now(timezone.utc).isoformat(),
        "last_run_status": run_status if isinstance(run_status, str) else ERROR,
        "interval_minutes": interval_minutes,
        "schedule": schedule,
    }
    _move_into_place(folder, _feed.STATUS_FILE, json.dumps(status).encode("utf-8"), overwrite=True)


def save(store, *, as_of, folder=None, interval_minutes: int = DEFAULT_INTERVAL_MINUTES,
         schedule: str = DEFAULT_SCHEDULE, **scan_kwargs) -> dict:
    """Run one scan and save its document and the status file; returns the document."""
    target = Path(_feed.SCAN_DIR if folder is None else folder)
    when = _aware(as_of)
    name = scan_file_name(when)
    target.mkdir(parents=True, exist_ok=True)
    try:
        doc = _scan_run.run_scan(store, as_of=when, **scan_kwargs)
    except Exception:
        _write_status(target, ERROR, interval_minutes, schedule)
        raise
    if (target / name).exists():
        _write_status(target, ERROR, interval_minutes, schedule)
        raise FileExistsError(name)
    try:
        _move_into_place(target, name, _scan_run.dumps(doc).encode("utf-8"), overwrite=False)
    except Exception:
        _write_status(target, ERROR, interval_minutes, schedule)
        raise
    _write_status(target, doc.get("run", {}).get("status"), interval_minutes, schedule)
    return doc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m scan_automation.save",
                                     description="Run one market scan and save its document and status file.")
    parser.add_argument("--store", required=True)
    parser.add_argument("--as-of", default=None)
    parser.add_argument("--folder", default=None)
    parser.add_argument("--interval-minutes", type=int, default=DEFAULT_INTERVAL_MINUTES)
    parser.add_argument("--schedule", default=DEFAULT_SCHEDULE)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        doc = save(args.store, as_of=args.as_of, folder=args.folder,
                   interval_minutes=args.interval_minutes, schedule=args.schedule)
    except Exception as exc:  # the message may contain a path: print the type only
        sys.stderr.write(f"scan_automation.save: ERROR ({type(exc).__name__})\n")
        return 1
    sys.stdout.write(f"scan_automation.save: {doc.get('run', {}).get('status')}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
