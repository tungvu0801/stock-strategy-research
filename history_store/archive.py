"""
history_store/archive.py - HDR-4a: the L1 reader of the raw provider-response archive. It reads and never writes; the root is passed in.

The layout (the existing raw-archive writer's, implemented here from its documented form; this package imports no other project module):
  <root>/YYYY-MM-DD/<fetch_id>.json.gz   one provider response body, byte for byte, gzipped; the day is the UTC day of retrieved_at
  <root>/manifest.jsonl                  one line per body: {fetch_id, path, sha256, bytes, provider, endpoint, retrieved_at}
  <root>/anchors.jsonl                   one line per sealed dataset: {dataset_id, content_sha256, records_sha256, metadata_sha256, status,
                                         sealed_at}
read_archive() verifies every body against its manifest line and refuses, fail closed (ArchiveRefused, code ARCHIVE_INTEGRITY): a body
whose sha256 or length differs, a missing or unreadable body, a malformed or repeated manifest line, a path outside the layout, an archive
without any anchor, a requested anchor that is missing, two different anchors for one dataset. Nothing is skipped silently.
HDR-4b (L-3): an anchored archive without a manifest.jsonl, or whose manifest holds no line, is refused, and so is a *.json.gz in a
YYYY-MM-DD folder that no manifest line names. (M-2) Each Fetch also carries file_sha256, the sha256 of the stored (gzipped) bytes.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import zlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

ARCHIVE_INTEGRITY = "ARCHIVE_INTEGRITY"
MANIFEST_KEYS = ("fetch_id", "path", "sha256", "bytes", "provider", "endpoint", "retrieved_at")
ANCHOR_FIELDS = ("content_sha256", "records_sha256", "metadata_sha256", "status")


class ArchiveRefused(ValueError):
    """The archive fails an integrity check: nothing of it is read."""
    code = ARCHIVE_INTEGRITY

    def __init__(self, detail: str):
        super().__init__(f"{ARCHIVE_INTEGRITY}: {detail}")
        self.detail = detail


def utc_text(value) -> str:
    """A timezone-aware time (a datetime or an ISO 8601 text) as the one canonical UTC text YYYY-MM-DDTHH:MM:SS.ffffffZ; naive raises."""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"not an ISO 8601 time: {value!r}") from exc
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"a time must be timezone-aware: {value!r}")
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


@dataclass(frozen=True)
class Fetch:
    """One archived response: its manifest line (entry, as written), the canonical retrieved_at and the verified body."""
    fetch_id: str
    path: str
    sha256: str
    size: int
    provider: str
    endpoint: str
    retrieved_at: str
    entry: dict
    body: bytes
    file_sha256: str                         # HDR-4b (M-2): the sha256 of the stored file's bytes (the .json.gz as read)


@dataclass(frozen=True)
class ArchiveSnapshot:
    root: str
    fetches: Tuple[Fetch, ...]               # in manifest order
    anchors: Dict[str, Dict[str, str]]       # dataset_id -> its four sealed fields


def _lines(path: Path, what: str) -> List[dict]:
    if not path.exists():
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ArchiveRefused(f"{what} is unreadable ({type(exc).__name__})") from exc
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except ValueError as exc:
            raise ArchiveRefused(f"{what} line {n} is not JSON") from exc
        if not isinstance(obj, dict):
            raise ArchiveRefused(f"{what} line {n} is not an object")
        out.append(obj)
    return out


def read_anchors(root) -> Dict[str, Dict[str, str]]:
    """{dataset_id: {content_sha256, records_sha256, metadata_sha256, status}}; a repeated identical line is one anchor, a different one refuses."""
    out: Dict[str, Dict[str, str]] = {}
    for n, e in enumerate(_lines(Path(root) / "anchors.jsonl", "anchors.jsonl"), 1):
        did = e.get("dataset_id")
        if not (isinstance(did, str) and did and all(isinstance(e.get(k), str) and e.get(k) for k in ANCHOR_FIELDS)):
            raise ArchiveRefused(f"anchors.jsonl line {n} is not an anchor")
        fields = {k: e[k] for k in ANCHOR_FIELDS}
        if out.get(did, fields) != fields:
            raise ArchiveRefused(f"dataset {did} has two different anchors")
        out[did] = fields
    return out


def read_archive(root, *, anchors: Optional[Iterable[str]] = None) -> ArchiveSnapshot:
    """Every body of the archive at `root`, verified; `anchors` names dataset ids that must be anchored (a missing one refuses)."""
    root = Path(root)
    if not root.is_dir():
        raise ArchiveRefused(f"{root} is not an archive directory")
    found = read_anchors(root)
    if not found:
        raise ArchiveRefused("the archive has no anchor: an unsealed archive is never read")
    for did in sorted(set(anchors or ())):
        if did not in found:
            raise ArchiveRefused(f"anchor {did} is missing")
    manifest = root / "manifest.jsonl"
    if not manifest.is_file():
        raise ArchiveRefused("the anchored archive has no manifest.jsonl")
    entries = _lines(manifest, "manifest.jsonl")
    if not entries:
        raise ArchiveRefused("manifest.jsonl of the anchored archive holds no manifest line")
    fetches, seen = [], set()
    for n, e in enumerate(entries, 1):
        missing = [k for k in MANIFEST_KEYS if k not in e]
        if missing:
            raise ArchiveRefused(f"manifest.jsonl line {n} lacks {missing}")
        fid, rel, sha, size = e["fetch_id"], e["path"], e["sha256"], e["bytes"]
        if not (isinstance(fid, str) and fid and not fid.startswith(".") and not any(c in fid for c in "/\\:")
                and isinstance(rel, str) and isinstance(sha, str) and isinstance(size, int) and not isinstance(size, bool)
                and isinstance(e["provider"], str) and e["provider"] and isinstance(e["endpoint"], str)):
            raise ArchiveRefused(f"manifest.jsonl line {n} has a field of the wrong type or an unsafe fetch_id")
        if fid in seen:
            raise ArchiveRefused(f"fetch {fid} appears twice in the manifest")
        seen.add(fid)
        try:
            at = utc_text(e["retrieved_at"])
        except ValueError as exc:
            raise ArchiveRefused(f"fetch {fid}: retrieved_at is not a timezone-aware time") from exc
        if rel != f"{at[:10]}/{fid}.json.gz":
            raise ArchiveRefused(f"fetch {fid}: the path {rel!r} is not the layout's {at[:10]}/{fid}.json.gz")
        try:
            stored = (root / rel).read_bytes()
            body = gzip.decompress(stored)
        except FileNotFoundError as exc:
            raise ArchiveRefused(f"fetch {fid}: the body is missing") from exc
        except (OSError, EOFError, ValueError, zlib.error) as exc:
            raise ArchiveRefused(f"fetch {fid}: the body is unreadable ({type(exc).__name__})") from exc
        if len(body) != size or hashlib.sha256(body).hexdigest() != sha:
            raise ArchiveRefused(f"fetch {fid}: the body does not match its manifest line (sha256 or length)")
        fetches.append(Fetch(fid, rel, sha, size, e["provider"], e["endpoint"], at, dict(e), body, hashlib.sha256(stored).hexdigest()))
    named = {f.path for f in fetches}
    for p in sorted(root.glob("*/*.json.gz")):
        day = p.parent.name
        if len(day) == 10 and day[4] == "-" and day[7] == "-" and (day[:4] + day[5:7] + day[8:]).isdigit() and f"{day}/{p.name}" not in named:
            raise ArchiveRefused(f"{day}/{p.name} is a body in a day folder that no manifest line names")
    return ArchiveSnapshot(str(root), tuple(fetches), found)
