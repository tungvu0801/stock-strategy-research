"""
history_store/bundle.py - HDR-4b: the L3a bundle writer and its reader (HDR's specification r3 section 2.5).

write_bundle(store, build_hash, root, *, provider, feed, contract, calendar, events_completeness, recorded_at, provider_series=None) writes
one series (provider, feed) of the PUBLISHED build `build_hash`. It calls builds.bound_selection first (N-M1): a build that cannot be
reproduced from the store as it is now is refused (BUILD_NOT_REPRODUCIBLE: <detail>), and so is every case of contract_form.REFUSALS; a
refusal records a REFUSED build_outputs row and writes no file. An existing target or a leftover .partial of the same name raises
FileExistsError before anything is done.

The layout, in a new folder <root>/<name>: manifest.json (the manifest with content_sha256, scheduled_events' UNAVAILABLE object, the
instrument order and the sha256 of every shard), instruments.jsonl.gz, events.jsonl.gz, membership.jsonl.gz, bars/NNNNN.jsonl.gz and
gaps/NNNNN.jsonl.gz by the instrument's sorted place. Every line is one row's canonical form. Gzip uses mtime 0, no file name and level 9;
the shard hashes are integrity evidence only and never part of content_sha256, which is the sha256 of the canonical document reassembled in
contract order. The folder is written as .<name>.partial (every file fsynced), then renamed by one os.replace.

read_bundle(path) refuses (BundleRefused) a .partial, a missing file, a shard whose bytes differ from its recorded sha256, a line that is not
canonical, a row out of order and a document whose content_sha256 differs from the manifest's.

HDR-4c-A (r3 R3-1.3, R3-6; r6 R6-1.2): a HISTORICAL bundle also carries boundary.json (a byte copy of the pinned boundary) and, under route A,
total_return_scope.json ({"boundary_sha256", "scope"}, canonical); both are listed in manifest.json's files with their sha256 and are the only
files allowed beside the layout's shards. read_bundle verifies them like the shards and returns them in Bundle.extras. boundary_problems() gives
the consumer checks 1 (the boundary copy's sha256 equals the pin) and 2 (the latest bar session in the shards, not the manifest, is <= the
boundary's last session) that HDR-4c-B's admission and the consumers apply.

Route A needs the caller's statement events_complete_for=(<benchmark symbol>, ...): the benchmark symbols whose records are complete over the
whole window. Without it a HISTORICAL bundle is written without TOTAL_RETURN, without total_return_scope.json and with no float
total_return_factor. A statement that does not fit the boundary, or a stated benchmark without a written bar, is refused
(TOTAL_RETURN_SCOPE_INVALID, no file); one with another kind is a ValueError. LIMITATION: the statement is the caller's. Its form and its scope
are checked, not whether a response or a page is missing; before any real data the completeness of the records needs its own evidence and the
owner's approval (contract_form's module text).
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List

from history_store import contract_form as CF
from history_store.archive import utc_text

FORMAT = "history_store_bundle_v1"
TOP_SHARDS = ("instruments.jsonl.gz", "events.jsonl.gz", "membership.jsonl.gz")
EXTRA_FILES = ("boundary.json", "total_return_scope.json")


class BundleRefused(ValueError):
    """The folder is not a complete, unedited bundle: nothing of it is read."""


@dataclass(frozen=True)
class Bundle:
    path: str
    manifest: dict             # with content_sha256
    document: dict             # the canonical document (manifest without content_sha256)
    content_sha256: str
    extras: dict = field(default_factory=dict)     # HDR-4c-A: boundary.json / total_return_scope.json -> bytes, verified


def _lines(rows: List[dict]) -> bytes:
    return b"".join(CF.dumps(r) + b"\n" for r in rows)


def _gz(data: bytes) -> bytes:
    return gzip.compress(data, compresslevel=9, mtime=0)


def _write(path: Path, data: bytes) -> None:
    with open(path, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def shards(document: dict, ids: List[str]) -> Dict[str, bytes]:
    """The shard files of a document (relative path -> bytes)."""
    out = {"instruments.jsonl.gz": _gz(_lines(document["instruments"])), "events.jsonl.gz": _gz(_lines(document["events"])),
           "membership.jsonl.gz": _gz(_lines(document["membership"]))}
    for n, iid in enumerate(ids):
        out[f"bars/{n:05d}.jsonl.gz"] = _gz(_lines([b for b in document["bars"] if b["instrument_id"] == iid]))
        out[f"gaps/{n:05d}.jsonl.gz"] = _gz(_lines([g for g in document["gaps"] if g["instrument_id"] == iid]))
    return out


def write_bundle(store, build_hash, root, *, provider, feed, contract, calendar, events_completeness, recorded_at, provider_series=None,
                 kind=CF.KIND, boundary=None, boundary_sha256=None, licence_record=None, licence_sha256=None, events_complete_for=()) -> dict:
    """Write the bundle of one series of a bound build (see the module text); returns the build_outputs result and the bundle's path.
    HDR-4c-A: kind HISTORICAL takes the pinned boundary and licence record (contract_form.prepare), and the statement events_complete_for."""
    at = utc_text(recorded_at)
    root = Path(root)
    name = CF.output_name(build_hash, provider, feed)
    target, partial = root / name, root / f".{name}.partial"
    if target.exists() or partial.exists():
        raise FileExistsError(f"{target} (or its .partial) exists: a bundle is never overwritten")
    try:
        sel, sd = CF.prepare(store, build_hash, provider=provider, feed=feed, contract=contract, calendar=calendar,
                             events_completeness=events_completeness, provider_series=provider_series, kind=kind, writer="BUNDLE",
                             boundary=boundary, boundary_sha256=boundary_sha256, licence_record=licence_record, licence_sha256=licence_sha256,
                             events_complete_for=events_complete_for)
    except CF.OutputRefused as exc:
        return {**CF.refused(store, exc, kind="BUNDLE", build_hash=build_hash, provider=provider, feed=feed, recorded_at=at), "path": None}
    doc = sd.document
    content = CF.content_sha256(doc)
    files = {**shards(doc, sd.instrument_ids), **sd.extras}
    head = CF.dumps({"format": FORMAT, "manifest": {**doc["manifest"], "content_sha256": content}, "scheduled_events": doc["scheduled_events"],
                     "instrument_ids": sd.instrument_ids, "files": {rel: hashlib.sha256(data).hexdigest() for rel, data in sorted(files.items())}})
    root.mkdir(parents=True, exist_ok=True)
    (partial / "bars").mkdir(parents=True)
    (partial / "gaps").mkdir()
    for rel, data in sorted(files.items()):
        _write(partial / rel, data)
    _write(partial / "manifest.json", head)
    os.replace(partial, target)
    out = CF.record_output(store, kind="BUNDLE", build_hash=build_hash, build_seq=sel.build["build_seq"], provider=provider, feed=feed,
                           status="WRITTEN", reason=None, content_sha256=content, file_sha256=hashlib.sha256(head).hexdigest(), name=name,
                           findings=sd.findings, recorded_at=at)
    return {**out, "path": str(target)}


def _rows(data: bytes, what: str) -> List[dict]:
    try:
        text = gzip.decompress(data)
    except (OSError, EOFError, ValueError) as exc:
        raise BundleRefused(f"{what} is not a gzip file") from exc
    out = []
    for line in text.split(b"\n")[:-1] if text.endswith(b"\n") else ([] if not text else [None]):
        if line is None:
            raise BundleRefused(f"{what} does not end with a newline")
        try:
            row = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise BundleRefused(f"{what} holds a line that is not JSON") from exc
        if not isinstance(row, dict) or CF.dumps(row) != line:
            raise BundleRefused(f"{what} holds a line that is not one row's canonical form")
        out.append(row)
    return out


def _ordered(rows: List[dict], key, what: str) -> List[dict]:
    keys = [key(r) for r in rows]
    if any(a >= b for a, b in zip(keys, keys[1:])):
        raise BundleRefused(f"{what}: a row is out of order")
    return rows


def read_bundle(path) -> Bundle:
    """The bundle at `path`, verified (see the module text)."""
    p = Path(path)
    if p.name.startswith(".") or p.name.endswith(".partial"):
        raise BundleRefused(f"{p.name}: a .partial folder is never read")
    if not p.is_dir():
        raise BundleRefused(f"{p} is not a bundle folder")
    try:
        raw = (p / "manifest.json").read_bytes()
        head = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise BundleRefused(f"{p}: manifest.json is missing or unreadable") from exc
    if not isinstance(head, dict) or CF.dumps(head) != raw or head.get("format") != FORMAT:
        raise BundleRefused(f"{p}: manifest.json is not this format's canonical form")
    try:
        manifest, ids, listed = dict(head["manifest"]), list(head["instrument_ids"]), dict(head["files"])
        stored = manifest.pop("content_sha256")
    except (KeyError, TypeError, ValueError) as exc:
        raise BundleRefused(f"{p}: manifest.json lacks a field") from exc
    expected = set(TOP_SHARDS) | {f"{d}/{n:05d}.jsonl.gz" for d in ("bars", "gaps") for n in range(len(ids))}
    extra_names = set(listed) - expected
    if not expected <= set(listed) or not extra_names <= set(EXTRA_FILES):
        raise BundleRefused(f"{p}: the shard list is not the layout's")
    extras: Dict[str, bytes] = {}
    for rel in sorted(extra_names):                                                  # HDR-4c-A: the listed boundary copy and scope file
        try:
            data = (p / rel).read_bytes()
        except OSError as exc:
            raise BundleRefused(f"{p}: {rel} is missing") from exc
        if hashlib.sha256(data).hexdigest() != listed[rel]:
            raise BundleRefused(f"{p}: {rel} differs from its recorded sha256 (an edited byte)")
        extras[rel] = data
    rows: Dict[str, List[dict]] = {}
    for rel in sorted(expected):
        try:
            data = (p / rel).read_bytes()
        except OSError as exc:
            raise BundleRefused(f"{p}: {rel} is missing") from exc
        if hashlib.sha256(data).hexdigest() != listed[rel]:
            raise BundleRefused(f"{p}: {rel} differs from its recorded sha256 (an edited byte)")
        rows[rel] = _rows(data, rel)
    instruments = _ordered(rows["instruments.jsonl.gz"], lambda r: r["instrument_id"], "instruments")
    if [r["instrument_id"] for r in instruments] != ids:
        raise BundleRefused(f"{p}: the instruments are not the manifest's")
    bars, gaps = [], []
    for n, iid in enumerate(ids):
        b, g = rows[f"bars/{n:05d}.jsonl.gz"], rows[f"gaps/{n:05d}.jsonl.gz"]
        if any(r["instrument_id"] != iid for r in b + g):
            raise BundleRefused(f"{p}: shard {n:05d} holds another instrument's rows")
        bars += _ordered(b, CF.bar_order, f"bars/{n:05d}")
        gaps += _ordered(g, CF.gap_order, f"gaps/{n:05d}")
    document = {"manifest": manifest, "instruments": instruments, "bars": bars, "gaps": gaps,
                "events": _ordered(rows["events.jsonl.gz"], CF.event_order, "events"),
                "membership": _ordered(rows["membership.jsonl.gz"], CF.membership_order, "membership"),
                "scheduled_events": head["scheduled_events"]}
    if CF.content_sha256(document) != stored:
        raise BundleRefused(f"{p}: the reassembled document's content_sha256 is not the manifest's")
    return Bundle(str(p), {**manifest, "content_sha256": stored}, document, stored, extras)


def boundary_problems(bundle: Bundle, boundary_sha256: str, last_session: str) -> List[str]:
    """HDR-4c-A (r4 R4-3 items 1 and 2, after read_bundle's own verification): BOUNDARY_COPY_MISMATCH when boundary.json is absent or does not
    hash to the pin; LATEST_BAR_AFTER_BOUNDARY when a shard holds a bar after last_session, whatever the manifest's end_session says."""
    out = []
    copy = bundle.extras.get("boundary.json")
    if copy is None or hashlib.sha256(copy).hexdigest() != boundary_sha256:
        out.append("BOUNDARY_COPY_MISMATCH")
    if any(b["session"] > last_session for b in bundle.document["bars"]):
        out.append("LATEST_BAR_AFTER_BOUNDARY")
    return out
