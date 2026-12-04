"""
history_store/builds.py - HDR-4a: pinned builds "as known at T", published only without a BLOCK (fail closed).

A build is defined by the archive anchors it read (those of every ingested archive), the cut-off T, the calendar's version and sha256 and
VERSION. Its hash covers those four and the sha256 of the content it selected (bars, events, gaps and the validation record, a function of
the four), so two builds with one hash are one build.
Publish only without a BLOCK: a build with a BLOCK is recorded REFUSED with its reasons, and the previous published build stays current.

HDR-4b - selection at T over the OBSERVATIONS (ingest.py): per natural key, the observations with retrieved_at <= T, then the latest instant
among them. One content there is the value; two or more are a DUPLICATE_KEY (BLOCK), never a silent choice. The value's fields are read
from the key's content row with that content_sha256 (unique by content-addressing). Its provenance is the observation with the least
(fetch_id, file_sha256, row_index) at that instant with that content. The selection depends only on the set of observations, never on the
ingest order. selection_sha256 is the sha256 of the sorted list of (kind, natural key, content_sha256, fetch_id, file_sha256, body_sha256,
row_index, retrieved_at) over every selected bar and event (N3-L1: retrieved_at fixes a source file's path); build() records it in
build_selections in the transaction of its builds row. build()'s signature, the record and the build hash are HDR-4a's.

bound_selection(store, build_hash, calendar) serves the bundle and app-index writers: it takes the latest PUBLISHED builds row with that hash
(none: BuildNotPublished) and checks, in this order (N3-L3): (1) its builder_version is VERSION (BUILDER_VERSION); (2) the calendar's
(version, sha256) is the build's (CALENDAR), before anything is re-selected; (3) it re-selects at the build's cut-off and re-validates; (4)
the record's sha256 is the build's content_sha256 (RECORD); (5) every PUBLISHED row of the hash has a build_selections row, they carry one
selection_sha256 (N3-L2), and the re-selection's digest equals it (SELECTION). Any failure is BuildNotReproducible with that detail; any
exception raised on the way (an uncovered calendar date, for one) is BuildNotReproducible with the detail EXCEPTION:<its type name>, never an
unrecorded crash.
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
PROVENANCE = ("fetch_id", "file_sha256", "body_sha256", "row_index", "retrieved_at")
BUILD_NOT_REPRODUCIBLE, BUILD_NOT_PUBLISHED = "BUILD_NOT_REPRODUCIBLE", "BUILD_NOT_PUBLISHED"


class BuildNotReproducible(ValueError):
    """The build a writer names cannot be reproduced from the store as it is now (detail: BUILDER_VERSION, CALENDAR, RECORD, SELECTION or
    EXCEPTION:<type>)."""
    reason = BUILD_NOT_REPRODUCIBLE

    def __init__(self, detail: str):
        super().__init__(f"{BUILD_NOT_REPRODUCIBLE}: {detail}")
        self.detail = detail


class BuildNotPublished(ValueError):
    """No PUBLISHED build has that hash (a REFUSED build is never written out)."""
    reason = BUILD_NOT_PUBLISHED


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
    selection_sha256: Optional[str] = None

    @property
    def published(self) -> bool:
        return self.status == PUBLISHED


@dataclass(frozen=True)
class Selection:
    """A bound build: its builds row, the selected bar and event rows (each with its content_sha256 and provenance), the record, the digest."""
    build: dict
    bars: list
    events: list
    record: dict
    selection_sha256: str


def _least(o: dict) -> tuple:
    return o["fetch_id"], o["file_sha256"], o["row_index"]


def select(observations: List[dict], key_fields: Tuple[str, ...], cutoff: str) -> Tuple[List[tuple], List[tuple]]:
    """As known at `cutoff`, over observations: [(key, content_sha256, provenance observation)] and the duplicate keys."""
    by_key: Dict[tuple, List[dict]] = {}
    for o in observations:
        if o["retrieved_at"] <= cutoff:
            by_key.setdefault(tuple(o[k] for k in key_fields), []).append(o)
    chosen, duplicates = [], []
    for key in sorted(by_key):
        seen = by_key[key]
        latest = max(o["retrieved_at"] for o in seen)
        at_latest = [o for o in seen if o["retrieved_at"] == latest]
        contents = {o["content_sha256"] for o in at_latest}
        if len(contents) > 1:
            duplicates.append(key)
            continue
        prov = min(at_latest, key=_least)
        chosen.append((key, prov["content_sha256"], prov))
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


def _assemble(store: Store, t: str, cal) -> tuple:
    """(anchors, selected bars, selected events, the validation record, selection_sha256) as known at `t`."""
    bar_content = {(tuple(r[k] for k in BAR_KEY), r["content_sha256"]): r for r in store.rows("bars")}
    event_content = {(tuple(r[k] for k in EVENT_KEY), r["content_sha256"]): r for r in store.rows("events")}
    bar_sel, bar_dups = select(store.rows("bar_observations"), BAR_KEY, t)
    event_sel, event_dups = select(store.rows("event_observations"), EVENT_KEY, t)
    bars = [{**{k: bar_content[(key, sha)][k] for k in BAR_KEY + BAR_VALUES}, "content_sha256": sha, "provenance": {k: o[k] for k in PROVENANCE}}
            for key, sha, o in bar_sel]
    events = []
    for key, sha, o in event_sel:
        r = event_content[(key, sha)]
        events.append({**{k: r[k] for k in EVENT_KEY}, "provider": r["provider"], "fields": json.loads(r["fields_json"]), "content_sha256": sha,
                       "provenance": {k: o[k] for k in PROVENANCE}})
    anchors, conflicts = anchors_read(store)
    duplicates = [(k[2], k[3], "bar " + "/".join(k)) for k in bar_dups] + [(k[0], k[2], "event " + "/".join(k)) for k in event_dups]
    record = V.validate([{k: b[k] for k in BAR_KEY + BAR_VALUES} for b in bars],
                        [{**{k: e[k] for k in EVENT_KEY}, "provider": e["provider"], "fields": e["fields"]} for e in events],
                        cal, duplicates=duplicates, anchor_conflicts=conflicts)
    digest = sha256_of(sorted([["BAR", [b[k] for k in BAR_KEY], b["content_sha256"], *(b["provenance"][k] for k in PROVENANCE)] for b in bars]
                              + [["EVENT", [e[k] for k in EVENT_KEY], e["content_sha256"], *(e["provenance"][k] for k in PROVENANCE)] for e in events]))
    return anchors, bars, events, record, digest


def build(store: Store, *, cutoff, calendar, recorded_at) -> Build:
    """Build as known at `cutoff` with the injected `calendar`; record it (PUBLISHED or REFUSED) at `recorded_at` and return it."""
    cal = guard(calendar)
    t, at = utc_text(cutoff), utc_text(recorded_at)
    anchors, _bars, _events, record, digest = _assemble(store, t, cal)
    content = sha256_of(record)
    build_hash = sha256_of({"builder_version": VERSION, "anchors": anchors, "cutoff": t,
                            "calendar": {"version": cal.version, "sha256": cal.sha256}, "content_sha256": content})
    status = PUBLISHED if record["status"] != V.BLOCK else REFUSED
    previous = current(store)
    previous_hash = previous["build_hash"] if previous else None
    with store.transaction():
        store.insert_if_absent("calendar_versions", {"version": cal.version, "sha256": cal.sha256, "retrieved_at": at})
        seq = store.insert("builds", {"build_hash": build_hash, "status": status, "cutoff": t, "calendar_version": cal.version,
                                      "calendar_sha256": cal.sha256, "builder_version": VERSION, "anchors_json": canonical(anchors),
                                      "content_sha256": content, "validation_json": canonical(record), "previous_build_hash": previous_hash,
                                      "retrieved_at": at})
        store.insert("build_selections", {"build_seq": seq, "build_hash": build_hash, "selection_sha256": digest, "recorded_at": at})
    return Build(build_hash, status, t, anchors, cal.version, cal.sha256, content, record, previous_hash, digest)


def _require(ok: bool, detail: str) -> None:
    if not ok:
        raise BuildNotReproducible(detail)


def bound_selection(store: Store, build_hash: str, calendar) -> Selection:
    """The selection of the PUBLISHED build `build_hash`, reproduced now and bound to it (see the module text)."""
    rows = store.rows("builds", "WHERE build_hash = ? AND status = ?", (build_hash, PUBLISHED))
    if not rows:
        raise BuildNotPublished(f"{BUILD_NOT_PUBLISHED}: no PUBLISHED build {build_hash}")
    row = rows[-1]
    try:
        _require(row["builder_version"] == VERSION, "BUILDER_VERSION")
        cal = guard(calendar)
        _require((cal.version, cal.sha256) == (row["calendar_version"], row["calendar_sha256"]), "CALENDAR")
        _anchors, bars, events, record, digest = _assemble(store, row["cutoff"], cal)
        _require(sha256_of(record) == row["content_sha256"], "RECORD")
        stored = {s["build_seq"]: s["selection_sha256"] for s in store.rows("build_selections", "WHERE build_hash = ?", (build_hash,))}
        digests = [stored.get(r["build_seq"]) for r in rows]
        _require(None not in digests and len(set(digests)) == 1, "SELECTION")
        _require(digest == digests[-1], "SELECTION")
    except BuildNotReproducible:
        raise
    except Exception as exc:  # noqa: BLE001 - N3-L3: any failure on the way is a recorded refusal, never an unrecorded crash
        raise BuildNotReproducible(f"EXCEPTION:{type(exc).__name__}") from exc
    return Selection(row, bars, events, record, digest)
