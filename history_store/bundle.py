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
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

from history_store import contract_form as CF
from history_store.archive import utc_text

FORMAT = "history_store_bundle_v1"
TOP_SHARDS = ("instruments.jsonl.gz", "events.jsonl.gz", "membership.jsonl.gz")


class BundleRefused(ValueError):
    """The folder is not a complete, unedited bundle: nothing of it is read."""


@dataclass(frozen=True)
class Bundle:
    path: str
    manifest: dict             # with content_sha256
    document: dict             # the canonical document (manifest without content_sha256)
    content_sha256: str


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
                 kind=CF.KIND) -> dict:
    """Write the bundle of one series of a bound build (see the module text); returns the build_outputs result and the bundle's path."""
    at = utc_text(recorded_at)
    root = Path(root)
    name = CF.output_name(build_hash, provider, feed)
    target, partial = root / name, root / f".{name}.partial"
    if target.exists() or partial.exists():
        raise FileExistsError(f"{target} (or its .partial) exists: a bundle is never overwritten")
    try:
        sel, sd = CF.prepare(store, build_hash, provider=provider, feed=feed, contract=contract, calendar=calendar,
                             events_completeness=events_completeness, provider_series=provider_series, kind=kind)
    except CF.OutputRefused as exc:
        return {**CF.refused(store, exc, kind="BUNDLE", build_hash=build_hash, provider=provider, feed=feed, recorded_at=at), "path": None}
    doc = sd.document
    content = CF.content_sha256(doc)
    files = shards(doc, sd.instrument_ids)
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
    if set(listed) != expected:
        raise BundleRefused(f"{p}: the shard list is not the layout's")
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
    return Bundle(str(p), {**manifest, "content_sha256": stored}, document, stored)
