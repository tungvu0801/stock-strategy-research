"""
history_store/builds.py - HDR-4a: pinned builds "as known at T", published only without a BLOCK (fail closed).

A build is defined by the archive anchors it read (those of every ingested archive), the cut-off T, the calendar's version and sha256 and
VERSION. Its hash covers those four and the sha256 of the content it selected (bars, events, gaps and the validation record, a function of
the four), so two builds with one hash are one build.
As known at T: per natural key, only rows with retrieved_at <= T are candidates, and the one with the latest retrieved_at is used - never
the first or the last ingested, so the result does not depend on the ingest order. Two different contents at that latest retrieved_at are
a DUPLICATE_KEY (BLOCK), never a silent choice.
Publish only without a BLOCK: a build with a BLOCK is recorded REFUSED with its reasons, and the previous published build stays current.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from history_store import VERSION
from history_store import validate as V
from history_store.archive import utc_text
from history_store.calendar_port import guard
from history_store.store import Store, canonical, sha256_of

PUBLISHED, REFUSED = "PUBLISHED", "REFUSED"
BAR_KEY = ("provider", "feed", "instrument_id", "session")
BAR_VALUES = ("symbol", "status", "open", "high", "low", "close", "volume")
EVENT_KEY = ("instrument_id", "type", "effective_session", "provider_event_id")


@dataclass(frozen=True)
class Build:
    build_hash: str
    status: str
    cutoff: str
    anchors: list
    calendar_version: str
    calendar_sha256: str
    content_sha256: str
    validation: dict
    previous_build_hash: Optional[str]

    @property
    def published(self) -> bool:
        return self.status == PUBLISHED


def select(rows: List[dict], key_fields: Tuple[str, ...], cutoff: str) -> Tuple[List[dict], List[tuple]]:
    """As known at `cutoff`: per natural key, the row with the latest retrieved_at at or before it; two contents there are a duplicate key."""
    by_key: Dict[tuple, List[dict]] = {}
    for r in rows:
        if r["retrieved_at"] <= cutoff:
            by_key.setdefault(tuple(r[k] for k in key_fields), []).append(r)
    chosen, duplicates = [], []
    for key in sorted(by_key):
        rs = by_key[key]
        latest = max(r["retrieved_at"] for r in rs)
        if len({r["content_sha256"] for r in rs if r["retrieved_at"] == latest}) > 1:
            duplicates.append(key)
            continue
        chosen.append(next(r for r in rs if r["retrieved_at"] == latest))
    return chosen, duplicates


def anchors_read(store: Store) -> Tuple[list, List[str]]:
    """The anchors of every ingested archive as [[dataset_id, fields]] in a fixed order, and the dataset ids with two different anchors."""
    pairs = {(did, canonical(fields)) for run in store.rows("ingest_runs") for did, fields in json.loads(run["anchors_json"]).items()}
    ids = [did for did, _ in pairs]
    return [[did, json.loads(f)] for did, f in sorted(pairs)], sorted({did for did in ids if ids.count(did) > 1})


def current(store: Store) -> Optional[dict]:
    """The current build: the last PUBLISHED one (a REFUSED build never replaces it)."""
    rows = store.rows("builds", "WHERE status = ?", (PUBLISHED,))
    return rows[-1] if rows else None


def build(store: Store, *, cutoff, calendar, recorded_at) -> Build:
    """Build as known at `cutoff` with the injected `calendar`; record it (PUBLISHED or REFUSED) at `recorded_at` and return it."""
    cal = guard(calendar)
    t, at = utc_text(cutoff), utc_text(recorded_at)
    anchors, conflicts = anchors_read(store)
    bars, bar_dups = select(store.rows("bars"), BAR_KEY, t)
    events, event_dups = select(store.rows("events"), EVENT_KEY, t)
    duplicates = [(k[2], k[3], "bar " + "/".join(k)) for k in bar_dups] + [(k[0], k[2], "event " + "/".join(k)) for k in event_dups]
    record = V.validate([{k: r[k] for k in BAR_KEY + BAR_VALUES} for r in bars],
                        [{**{k: r[k] for k in EVENT_KEY}, "provider": r["provider"], "fields": json.loads(r["fields_json"])} for r in events],
                        cal, duplicates=duplicates, anchor_conflicts=conflicts)
    content = sha256_of(record)
    build_hash = sha256_of({"builder_version": VERSION, "anchors": anchors, "cutoff": t,
                            "calendar": {"version": cal.version, "sha256": cal.sha256}, "content_sha256": content})
    status = PUBLISHED if record["status"] != V.BLOCK else REFUSED
    previous = current(store)
    previous_hash = previous["build_hash"] if previous else None
    with store.transaction():
        store.insert_if_absent("calendar_versions", {"version": cal.version, "sha256": cal.sha256, "retrieved_at": at})
        store.insert("builds", {"build_hash": build_hash, "status": status, "cutoff": t, "calendar_version": cal.version,
                                "calendar_sha256": cal.sha256, "builder_version": VERSION, "anchors_json": canonical(anchors),
                                "content_sha256": content, "validation_json": canonical(record), "previous_build_hash": previous_hash,
                                "retrieved_at": at})
    return Build(build_hash, status, t, anchors, cal.version, cal.sha256, content, record, previous_hash)
