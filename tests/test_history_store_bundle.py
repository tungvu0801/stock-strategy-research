"""
HDR-4b: the bundle, the app index and their binding to the build they name (HDR's specification r3 sections 2.5, 2.6, 3, 4.4, 4.5 and the
developer brief's binding requirements B-1 to B-8).

Offline, on synthetic fixtures built here under pytest's tmp_path; nothing is fetched and no real data is read. The calendar port of these
tests is HDCalendarPort over the contract package's calendar (its sha256 is the sha256 of that module's bytes, N-L4c).
  G1          the conformance and golden fixture with fixed archive bytes (stored_gzip), read back by a test-side _TableProvider: validate is
              CLEAN, acceptance EVALUATION, and the three golden equalities, the third from an independently built document
  N1-N4       the named negative fixtures
  H01-H05     hash stability, reassembly, the reader's refusals, an existing target, a REFUSED build
  RC01        every refusal code on its fixture, for both writers
  R1-R6, RB   the binding (N-M1, N3-L1..L3), for both writers
  IX01-IX04   the app index: bar for bar, read-only, injected failures, the pointer
  FD01-FD04   the findings
  CP01        the calendar port's close_utc / open_utc
"""
import dataclasses
import gzip
import hashlib
import json
import sqlite3
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import historical_data as HD
from historical_data import acceptance as ACC
from historical_data import calendar as CAL
from historical_data import canonical as CN
from historical_data import validate as HV
from historical_data.provider import _TableProvider
from historical_data.schema import (CorporateEvent, DailyBar, DatasetManifest, Gap, Instrument, Licence, MembershipChange, SourceFile,
                                    SourceRef, SymbolSpan, licence_unknown)
from historical_data.status import EARNINGS_DATA_UNAVAILABLE, Missing, unavailable, unknown

import test_history_store_core as TC
from history_store import actions as AC
from history_store import app_index as AI
from history_store import archive as A
from history_store import builds as B
from history_store import bundle as BU
from history_store import calendar_port as CP
from history_store import contract_form as CF
from history_store import ingest as I
from history_store import store as S

ROOT = Path(__file__).resolve().parents[1]
UTC = timezone.utc
CONTRACT = CF.ContractIdentity(HD.CONTRACT_VERSION, HD.CONTRACT_SHA256, HD.CONTRACT_BASE_SHA256)
CALENDAR_PY_SHA256 = "f3cdc106577cd1fb97a8495c87b9b62673f238973a1c2d7b21afc43acd303e73"   # r3 section 12 (stable under .gitattributes:5)
T = datetime(2026, 1, 20, 0, 0, tzinfo=UTC)                     # the one cut-off
REC = datetime(2026, 2, 3, 12, 0, tzinfo=UTC)
AAA, BBB = "SYN:AAA:2026-01-05", "SYN:BBB:2026-01-05"
DAYS = ("2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09", "2026-01-12", "2026-01-13", "2026-01-14", "2026-01-15",
        "2026-01-16")
T_A = TC.T_A                                                    # 2026-01-09 22:00Z
T_C = datetime(2026, 1, 12, 22, 0, tzinfo=UTC)                  # t_A < t_C <= T
T_LATE = datetime(2026, 1, 15, 22, 0, tzinfo=UTC)               # a later instant <= T
T_AFTER = datetime(2026, 1, 25, 22, 0, tzinfo=UTC)              # after T
UNAVAILABLE_ENC = {"status": "UNAVAILABLE", "reason": "EVENTS_NOT_COMPLETE"}
TYPE_FIELDS = CF.TYPE_FIELDS


class HDCalendarPort:
    """The calendar port over the contract package's calendar (r3 section 4.5)."""
    version = CAL.CALENDAR_VERSION
    sha256 = hashlib.sha256((ROOT / "historical_data" / "calendar.py").read_bytes()).hexdigest()

    def covered(self, day):
        return CAL.covered(day)

    def sessions(self, first, last):
        return CAL.sessions(first, last)

    def is_session(self, day):
        return CAL.is_session(day)

    def last_session_closed_by(self, t):
        return CAL.last_session_closed_by(t)

    def close_utc(self, session):
        return CAL.close_utc(session)

    def open_utc(self, session):
        return CAL.open_utc(session)


PORT = HDCalendarPort()
WRITERS = [BU.write_bundle, AI.write_app_index]


# ============================================================================================================ helpers
def archive(root, fetches, anchors=(("DS-1", "a"),), provider="SYN"):
    """The raw-archive layout (gzip mtime 0); fetches: (fetch_id, retrieved_at, body dict)."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for fid, t, b in fetches:
        raw = json.dumps(b, sort_keys=True).encode("utf-8")
        rel = f"{t.astimezone(UTC):%Y-%m-%d}/{fid}.json.gz"
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(gzip.compress(raw, mtime=0))
        line = {"fetch_id": fid, "path": rel, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "provider": provider,
                "endpoint": "/synthetic/daily", "retrieved_at": t.astimezone(UTC).isoformat(timespec="microseconds")}
        with (root / "manifest.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, sort_keys=True) + "\n")
    with (root / "anchors.jsonl").open("a", encoding="utf-8") as f:
        for did, h in anchors:
            f.write(json.dumps({"dataset_id": did, "content_sha256": h * 64, "records_sha256": h * 64, "metadata_sha256": h * 64,
                                "status": "SEALED", "sealed_at": "2026-03-01T00:00:00.000000+00:00"}, sort_keys=True) + "\n")
    return root


def body(bars=(), events=(), feed="CONSOLIDATED"):
    return TC.body(bars, events, feed=feed)


def rows(iid, closes, days=DAYS, **over):
    return [TC.bar(iid, s, c, **over) for s, c in zip(days, closes)]


def event(iid, typ, session, peid, **fields):
    return {"instrument_id": iid, "type": typ, "effective_session": session, "provider_event_id": peid, "fields": fields}


def store_of(tmp_path, name, *roots):
    st = S.Store(tmp_path / f"{name}.sqlite")
    for i, root in enumerate(roots):
        I.ingest(st, A.read_archive(root), run_at=datetime(2026, 2, 1, i, tzinfo=UTC))
    return st


def ingest_more(st, root, hour=9):
    return I.ingest(st, A.read_archive(root), run_at=datetime(2026, 2, 1, hour, tzinfo=UTC))


def build(st, cutoff=T, calendar=PORT, hour=12):
    return B.build(st, cutoff=cutoff, calendar=calendar, recorded_at=datetime(2026, 2, 2, hour, tzinfo=UTC))


def write(writer, st, h, root, **kw):
    args = dict(provider="SYN", feed="CONSOLIDATED", contract=CONTRACT, calendar=PORT, events_completeness="COMPLETE", recorded_at=REC)
    args.update(kw)
    return writer(st, h, root, **args)


def tree(root):
    root = Path(root)
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()} if root.exists() else {}


def last_output(st):
    return st.rows("build_outputs")[-1]


def index_bars(path):
    con = AI.open_app_index(path)
    try:
        cur = con.execute("SELECT i.instrument_id, b.session, b.raw_open, b.raw_high, b.raw_low, b.raw_close, b.raw_volume, b.split_factor, "
                          "b.split_factor_missing, b.total_return_factor, b.total_return_factor_missing, b.known_at, b.fetch_id, b.file_sha256, "
                          "b.body_sha256, b.row_index, b.retrieved_at FROM bars b JOIN instruments i ON i.instrument_key = b.instrument_key "
                          "ORDER BY i.instrument_id, b.session")
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]
    finally:
        con.close()


def index_meta(path):
    con = AI.open_app_index(path)
    try:
        return {k: json.loads(v) for k, v in con.execute("SELECT key, value FROM meta")}
    finally:
        con.close()


# ============================================================================================================ G-1: fixed bytes (N-M2)
def stored_gzip(body_bytes: bytes) -> bytes:
    """gzip of one final STORED deflate block: header 1f 8b 08 00 00000000 00 ff, block 01 LEN NLEN, the bytes, CRC-32 and ISIZE (LE)."""
    assert len(body_bytes) <= 65535                                                       # one stored block (I3-4)
    n = len(body_bytes)
    return (b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\xff" + b"\x01" + n.to_bytes(2, "little") + (n ^ 0xFFFF).to_bytes(2, "little") + body_bytes
            + zlib.crc32(body_bytes).to_bytes(4, "little") + n.to_bytes(4, "little"))


G1_BODY_A = (
    b'{"format":"history_store_body_v1","feed":"CONSOLIDATED","bars":['
    b'{"instrument_id":"SYN:AAA:2026-01-05","symbol":"AAA","session":"2026-01-05","open":34.0,"high":34.25,"low":33.75,"close":34.0,"volume":1000},'
    b'{"instrument_id":"SYN:AAA:2026-01-05","symbol":"AAA","session":"2026-01-06","open":34.5,"high":34.75,"low":34.25,"close":34.5,"volume":1100},'
    b'{"instrument_id":"SYN:AAA:2026-01-05","symbol":"AAA","session":"2026-01-07","open":35.0,"high":35.25,"low":34.75,"close":35.0,"volume":1200},'
    b'{"instrument_id":"SYN:AAA:2026-01-05","symbol":"AAA","session":"2026-01-08","open":34.0,"high":34.25,"low":33.75,"close":34.0,"volume":1300},'
    b'{"instrument_id":"SYN:AAA:2026-01-05","symbol":"AAA","session":"2026-01-09","open":34.25,"high":34.5,"low":34.0,"close":34.25,"volume":1400},'
    b'{"instrument_id":"SYN:AAA:2026-01-05","symbol":"AAA","session":"2026-01-12","open":17.25,"high":17.5,"low":17.0,"close":17.25,"volume":2800},'
    b'{"instrument_id":"SYN:AAA:2026-01-05","symbol":"AAA","session":"2026-01-13","open":17.0,"high":17.25,"low":16.75,"close":17.0,"volume":2900},'
    b'{"instrument_id":"SYN:AAA:2026-01-05","symbol":"AAA","session":"2026-01-14","open":16.25,"high":16.5,"low":16.0,"close":16.25,"volume":3000},'
    b'{"instrument_id":"SYN:AAA:2026-01-05","symbol":"AAA","session":"2026-01-15","open":16.5,"high":16.75,"low":16.25,"close":16.5,"volume":3100},'
    b'{"instrument_id":"SYN:AAA:2026-01-05","symbol":"AAA","session":"2026-01-16","open":16.75,"high":17.0,"low":16.5,"close":16.75,"volume":3200}'
    b'],"events":['
    b'{"instrument_id":"SYN:AAA:2026-01-05","type":"SPLIT","effective_session":"2026-01-12","provider_event_id":"SPL-1","fields":{"ratio":2.0}},'
    b'{"instrument_id":"SYN:AAA:2026-01-05","type":"CASH_DIVIDEND","effective_session":"2026-01-14","provider_event_id":"DIV-1",'
    b'"fields":{"cash_amount":1.0,"pay_session":"2026-01-16"}}'
    b']}')
G1_BODY_B = (
    b'{"format":"history_store_body_v1","feed":"CONSOLIDATED","bars":['
    b'{"instrument_id":"SYN:BBB:2026-01-05","symbol":"BBB","session":"2026-01-05","open":50.0,"high":50.25,"low":49.75,"close":50.0,"volume":500},'
    b'{"instrument_id":"SYN:BBB:2026-01-05","symbol":"BBB","session":"2026-01-06","open":50.5,"high":50.75,"low":50.25,"close":50.5,"volume":510},'
    b'{"instrument_id":"SYN:BBB:2026-01-05","symbol":"BBB","session":"2026-01-07","open":51.0,"high":51.25,"low":50.75,"close":51.0,"volume":520},'
    b'{"instrument_id":"SYN:BBB:2026-01-05","symbol":"BBB","session":"2026-01-08","status":"HALT"},'
    b'{"instrument_id":"SYN:BBB:2026-01-05","symbol":"BBB","session":"2026-01-09","open":51.5,"high":51.75,"low":51.25,"close":51.5,"volume":540},'
    b'{"instrument_id":"SYN:BBB:2026-01-05","symbol":"BBB","session":"2026-01-12","open":51.25,"high":51.5,"low":51.0,"close":51.25,"volume":550},'
    b'{"instrument_id":"SYN:BBB:2026-01-05","symbol":"BBB","session":"2026-01-13","open":51.5,"high":51.75,"low":51.25,"close":51.5,"volume":560},'
    b'{"instrument_id":"SYN:BBB:2026-01-05","symbol":"BBB","session":"2026-01-14","open":51.75,"high":52.0,"low":51.5,"close":51.75,"volume":570},'
    b'{"instrument_id":"SYN:BBB:2026-01-05","symbol":"BBB","session":"2026-01-15","open":52.0,"high":52.25,"low":51.75,"close":52.0,"volume":580},'
    b'{"instrument_id":"SYN:BBB:2026-01-05","symbol":"BBB","session":"2026-01-16","open":52.25,"high":52.5,"low":52.0,"close":52.25,"volume":590}'
    b'],"events":[]}')
G1_RETRIEVED = "2026-01-17T02:00:00.000000+00:00"
G1_ANCHOR = ('{"content_sha256": "' + "1" * 64 + '", "dataset_id": "DS-G1", "metadata_sha256": "' + "3" * 64 + '", "records_sha256": "'
             + "2" * 64 + '", "sealed_at": "2026-01-17T03:00:00.000000+00:00", "status": "SEALED"}')
G1_BUILD_HASH = "7be34350ffde1fd10271acae77030e630fa97ac75667e8c5da3844e1fd293d46"        # H: every input of builds.py's hash is fixed
G1_CONTENT_SHA256 = "e0e9fca5bfa867e19a299ee27b3a2d180350f66e57821bce8e8804399d2a8ddc"    # equality 3 derives it independently
# the independent derivation's table (developer log section 5): (session, open, high, low, close, volume, split_factor, total_return_factor,
# row_index in the body) - raw values copied from the body literals, factors hand-computed: AAA split 2.0 before 2026-01-12 (SPL-1, ratio
# 2.0); AAA distribution 17.0 / (17.0 - 1.0) = 1.0625 before 2026-01-14 (DIV-1, cash 1.0, raw_close(2026-01-13) = 17.0); total = split x
# distribution, so 2.0 x 1.0625 = 2.125 before 2026-01-12; BBB has no event: 1.0 throughout
G1_AAA = [("2026-01-05", 34.0, 34.25, 33.75, 34.0, 1000.0, 2.0, 2.125, 0), ("2026-01-06", 34.5, 34.75, 34.25, 34.5, 1100.0, 2.0, 2.125, 1),
          ("2026-01-07", 35.0, 35.25, 34.75, 35.0, 1200.0, 2.0, 2.125, 2), ("2026-01-08", 34.0, 34.25, 33.75, 34.0, 1300.0, 2.0, 2.125, 3),
          ("2026-01-09", 34.25, 34.5, 34.0, 34.25, 1400.0, 2.0, 2.125, 4), ("2026-01-12", 17.25, 17.5, 17.0, 17.25, 2800.0, 1.0, 1.0625, 5),
          ("2026-01-13", 17.0, 17.25, 16.75, 17.0, 2900.0, 1.0, 1.0625, 6), ("2026-01-14", 16.25, 16.5, 16.0, 16.25, 3000.0, 1.0, 1.0, 7),
          ("2026-01-15", 16.5, 16.75, 16.25, 16.5, 3100.0, 1.0, 1.0, 8), ("2026-01-16", 16.75, 17.0, 16.5, 16.75, 3200.0, 1.0, 1.0, 9)]
G1_BBB = [("2026-01-05", 50.0, 50.25, 49.75, 50.0, 500.0, 1.0, 1.0, 0), ("2026-01-06", 50.5, 50.75, 50.25, 50.5, 510.0, 1.0, 1.0, 1),
          ("2026-01-07", 51.0, 51.25, 50.75, 51.0, 520.0, 1.0, 1.0, 2), ("2026-01-09", 51.5, 51.75, 51.25, 51.5, 540.0, 1.0, 1.0, 4),
          ("2026-01-12", 51.25, 51.5, 51.0, 51.25, 550.0, 1.0, 1.0, 5), ("2026-01-13", 51.5, 51.75, 51.25, 51.5, 560.0, 1.0, 1.0, 6),
          ("2026-01-14", 51.75, 52.0, 51.5, 51.75, 570.0, 1.0, 1.0, 7), ("2026-01-15", 52.0, 52.25, 51.75, 52.0, 580.0, 1.0, 1.0, 8),
          ("2026-01-16", 52.25, 52.5, 52.0, 52.25, 590.0, 1.0, 1.0, 9)]


def g1_archive(root):
    """G-1's archive: the two bodies as stored_gzip files, the manifest and anchor lines as fixed text."""
    root = Path(root)
    lines = []
    for fid, raw in (("g1a", G1_BODY_A), ("g1b", G1_BODY_B)):
        rel = f"2026-01-17/{fid}.json.gz"
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(stored_gzip(raw))
        lines.append(json.dumps({"fetch_id": fid, "path": rel, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "provider": "SYN",
                                 "endpoint": "/synthetic/daily", "retrieved_at": G1_RETRIEVED}, sort_keys=True))
    (root / "manifest.jsonl").write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    (root / "anchors.jsonl").write_bytes((G1_ANCHOR + "\n").encode("utf-8"))
    return root


def g1(tmp_path, name="g1", calendar=PORT, completeness="COMPLETE"):
    st = S.Store(tmp_path / f"{name}.sqlite")
    I.ingest(st, A.read_archive(g1_archive(tmp_path / f"{name}-archive")), run_at=datetime(2026, 1, 18, 0, 0, tzinfo=UTC))
    b = B.build(st, cutoff=T, calendar=calendar, recorded_at=datetime(2026, 1, 19, 0, 0, tzinfo=UTC))
    out = write(BU.write_bundle, st, b.build_hash, tmp_path / f"{name}-out", calendar=calendar, events_completeness=completeness)
    return st, b, out, BU.read_bundle(out["path"])


# ============================================================================================================ the conformance reader
def _v(x):
    return Missing(x["status"], x["reason"]) if isinstance(x, dict) and set(x) == {"status", "reason"} else x


def _t(x):
    return _v(x) if isinstance(x, dict) else datetime.fromisoformat(x)


class BundleReader(_TableProvider):
    """A test-side _TableProvider built from read_bundle's document (r3 section 4.5): the bundle's typed gaps are set before
    _TableProvider.__init__ and returned by _compute_gaps; after construction the manifest carries the bundle's stored content_sha256."""

    def __init__(self, document, stored_content_sha256):
        m = document["manifest"]
        self._bundle_gaps = tuple(Gap(g["instrument_id"], g["session"], g["reason"]) for g in document["gaps"])
        lic = m["licence"]
        fields = dict(dataset_id=m["dataset_id"], kind=m["kind"], provider=m["provider"], adapter=m["adapter"], adapter_version=m["adapter_version"],
                      source_files=tuple(SourceFile(**s) for s in m["source_files"]), price_views_available=tuple(m["price_views_available"]),
                      volume_feed=m["volume_feed"], price_source=m["price_source"], membership_basis=m["membership_basis"],
                      events_completeness=m["events_completeness"], adjustment_as_of=_v(m["adjustment_as_of"]), retrieved_at=_t(m["retrieved_at"]),
                      licence=Licence(licence_ref=_v(lic["licence_ref"]), personal_research_use=lic["personal_research_use"],
                                      redistribution=lic["redistribution"]),
                      data_exposure=_v(m["data_exposure"]), contract_version=m["contract_version"], contract_sha256=m["contract_sha256"],
                      contract_base_sha256=m["contract_base_sha256"])
        instruments = [Instrument(instrument_id=i["instrument_id"], symbol_history=tuple(SymbolSpan(s["symbol"], s["valid_from_session"],
                                                                                                    s["valid_to_session"]) for s in i["symbol_history"]),
                                  symbol_history_status=i["symbol_history_status"], asset_type=_v(i["asset_type"]), listing=_v(i["listing"]),
                                  sector=_v(i["sector"]), issuer_id=_v(i["issuer_id"])) for i in document["instruments"]]
        bars = [DailyBar(instrument_id=b["instrument_id"], session=b["session"], raw_open=_v(b["raw_open"]), raw_high=_v(b["raw_high"]),
                         raw_low=_v(b["raw_low"]), raw_close=b["raw_close"], raw_volume=b["raw_volume"], split_factor=_v(b["split_factor"]),
                         total_return_factor=_v(b["total_return_factor"]), volume_feed=b["volume_feed"], price_source=b["price_source"],
                         known_at=datetime.fromisoformat(b["known_at"]), source_ref=SourceRef(**b["source_ref"])) for b in document["bars"]]
        events = [CorporateEvent(event_id=e["event_id"], instrument_id=e["instrument_id"], type=e["type"], effective_session=e["effective_session"],
                                 known_at=_t(e["known_at"]), record_session=_v(e["record_session"]), pay_session=_v(e["pay_session"]),
                                 **{k: _v(e[k]) for k in TYPE_FIELDS}) for e in document["events"]]
        membership = [MembershipChange(c["universe_id"], c["instrument_id"], c["session"], c["action"], _t(c["known_at"])) for c in document["membership"]]
        assert document["scheduled_events"] == EARNINGS_DATA_UNAVAILABLE.to_json()
        super().__init__(manifest_fields=fields, instruments=instruments, bars=bars, events=events, membership=membership,
                         scheduled_events=EARNINGS_DATA_UNAVAILABLE)
        self._manifest = dataclasses.replace(self._manifest, content_sha256=stored_content_sha256)

    def _compute_gaps(self):
        return self._bundle_gaps


def conformance(bundle):
    reader = BundleReader(bundle.document, bundle.content_sha256)
    record = HV.validate(reader)
    return reader, record, ACC.decide(record, reader.manifest(), instruments=reader.instruments())


def independent_g1_document():
    """G-1's canonical document built from the contract package's schema objects and hand-computed values, without history_store code."""
    def sha(b):
        return hashlib.sha256(b).hexdigest()
    files = {fid: SourceFile(f"2026-01-17/{fid}.json.gz", sha(stored_gzip(raw)), sha(raw)) for fid, raw in (("g1a", G1_BODY_A), ("g1b", G1_BODY_B))}
    bars = [DailyBar(iid, s, o, h, lo, c, v, sf, tr, "CONSOLIDATED", "CONSOLIDATED", CAL.close_utc(s),
                     SourceRef(files[fid].file_sha256, files[fid].body_sha256, idx))
            for iid, fid, table in ((AAA, "g1a", G1_AAA), (BBB, "g1b", G1_BBB)) for s, o, h, lo, c, v, sf, tr, idx in table]
    instruments = [Instrument(iid, (SymbolSpan(sym, "2026-01-05", None),), "UNKNOWN", unknown("NOT_IN_SOURCE"), unknown("NOT_IN_SOURCE"))
                   for iid, sym in ((AAA, "AAA"), (BBB, "BBB"))]
    events = [CorporateEvent(f"{AAA}|SPLIT|2026-01-12|SPL-1", AAA, "SPLIT", "2026-01-12", unknown("NOT_IN_SOURCE"), ratio=2.0),
              CorporateEvent(f"{AAA}|CASH_DIVIDEND|2026-01-14|DIV-1", AAA, "CASH_DIVIDEND", "2026-01-14", unknown("NOT_IN_SOURCE"),
                             pay_session="2026-01-16", cash_amount=1.0)]
    membership = [MembershipChange("STORE_BUILD_UNIVERSE", iid, "2026-01-05", "ADD", unknown("FIXED_CURRENT_UNIVERSE")) for iid in (AAA, BBB)]
    manifest = DatasetManifest(dataset_id=f"hs-build:{G1_BUILD_HASH}:SYN:CONSOLIDATED", kind="SYNTHETIC", provider="SYN",
                               adapter="HistoryStoreBundleWriter", adapter_version="history_store_v2",
                               source_files=(files["g1a"], files["g1b"]), start_session="2026-01-05", end_session="2026-01-16", instrument_count=2,
                               price_views_available=("RAW_CLOSE", "RAW_OHL", "SPLIT_ADJUSTED", "TOTAL_RETURN"), volume_feed="CONSOLIDATED",
                               price_source="CONSOLIDATED", membership_basis="FIXED_CURRENT_UNIVERSE", events_completeness="COMPLETE",
                               adjustment_as_of="2026-01-16", retrieved_at=unavailable("SYNTHETIC"), licence=licence_unknown(),
                               data_exposure=unknown("NO_EXPOSURE_RECORD"))
    gaps = [Gap(BBB, "2026-01-08", "HALT")]
    return CN.document(manifest, instruments, bars, gaps, events, membership, EARNINGS_DATA_UNAVAILABLE)


# ============================================================================================================ G-1
def test_G1_conformance_and_the_golden_with_an_independent_derivation(tmp_path):
    assert PORT.sha256 == CALENDAR_PY_SHA256 and PORT.version == CAL.CALENDAR_VERSION
    assert (CONTRACT.version, CONTRACT.sha256, CONTRACT.base_sha256) == (HD.CONTRACT_VERSION, HD.CONTRACT_SHA256, HD.CONTRACT_BASE_SHA256)
    assert gzip.decompress(stored_gzip(G1_BODY_A)) == G1_BODY_A and stored_gzip(G1_BODY_B)[:11] == b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\xff\x01"
    st, b, out, bundle = g1(tmp_path)
    assert b.published and b.validation["status"] == "CLEAN" and out["status"] == "WRITTEN"
    reader, record, decision = conformance(bundle)
    assert CN.dumps(reader.canonical_document()) == CF.dumps(bundle.document)                 # the reader's document, byte for byte
    assert record["verdict"] == HD.CLEAN and record["reasons"] == [], record["reasons"]
    assert decision["usable_for"] == ACC.EVALUATION and decision["reasons"] == []
    assert [c["flag"] for c in decision["verdict_caps"]] == ["SURVIVORSHIP_BIAS_PRESENT"]
    assert decision["flags"] == ["EARNINGS_DATA_UNAVAILABLE", "SYMBOL_HISTORY_UNKNOWN", "STATIC_CLASSIFICATION_MAP_NEEDED"]
    assert reader.gaps(BBB) == [Gap(BBB, "2026-01-08", "HALT")] and reader.gaps(AAA) == []      # the HALT gap round-trips
    independent = CN.content_sha256(independent_g1_document())
    assert (bundle.content_sha256, b.build_hash, independent) == (G1_CONTENT_SHA256, G1_BUILD_HASH, G1_CONTENT_SHA256), \
        (bundle.content_sha256, b.build_hash, independent)
    assert out["content_sha256"] == last_output(st)["content_sha256"] == G1_CONTENT_SHA256


# ============================================================================================================ N-1 to N-4
def test_N1_an_in_memory_edit_of_the_document_gives_MANIFEST_HASH_MISMATCH(tmp_path):
    _st, _b, _out, bundle = g1(tmp_path)
    doc = json.loads(CF.dumps(bundle.document))
    doc["bars"][3]["raw_close"] = doc["bars"][3]["raw_close"] + 0.25
    doc["bars"][3]["raw_high"] = doc["bars"][3]["raw_high"] + 0.25
    record = HV.validate(BundleReader(doc, bundle.content_sha256))
    assert record["verdict"] == HD.BLOCK and [r["code"] for r in record["reasons"]] == [HD.MANIFEST_HASH_MISMATCH]


class EarlyClosePort(HDCalendarPort):
    """N-2: a port that reports an early close (18:00Z) on G-1's session 2026-01-09, with its own version and sha256."""
    version = "hd-port-early-close-2026-01-09"
    sha256 = hashlib.sha256(b"hd-port-early-close-2026-01-09").hexdigest()

    def close_utc(self, session):
        return datetime(2026, 1, 9, 18, 0, tzinfo=UTC) if session == "2026-01-09" else super().close_utc(session)


def test_N2_a_port_with_an_early_close_gives_KNOWN_AT_MISMATCH_on_the_real_calendar(tmp_path):
    _st, b, out, bundle = g1(tmp_path, name="n2", calendar=EarlyClosePort())
    assert b.published and out["status"] == "WRITTEN"
    _reader, record, _decision = conformance(bundle)
    mismatch = {(r["instrument_id"], r["session"]) for r in record["reasons"] if r["code"] == HD.KNOWN_AT_MISMATCH}
    assert mismatch == {(AAA, "2026-01-09"), (BBB, "2026-01-09")} and record["verdict"] == HD.BLOCK
    assert {r["code"] for r in record["reasons"]} == {HD.KNOWN_AT_MISMATCH}


@pytest.mark.parametrize("completeness", ["PARTIAL", "NONE"])
def test_N3_partial_and_none_cap_the_dataset_omit_the_adjusted_views_and_write_no_factor(tmp_path, completeness):
    _st, _b, out, bundle = g1(tmp_path, name=f"n3{completeness}", completeness=completeness)
    _reader, record, decision = conformance(bundle)
    assert record["verdict"] == HD.CLEAN and decision["usable_for"] == ACC.EVALUATION
    assert [c["flag"] for c in decision["verdict_caps"]] == ["SURVIVORSHIP_BIAS_PRESENT", "CORPORATE_ACTION_UNACCOUNTED", "SPLIT_UNADJUSTED"]
    assert bundle.manifest["price_views_available"] == ["RAW_CLOSE", "RAW_OHL"] and bundle.manifest["events_completeness"] == completeness
    assert all(b["split_factor"] == UNAVAILABLE_ENC and b["total_return_factor"] == UNAVAILABLE_ENC for b in bundle.document["bars"])
    assert len(bundle.document["bars"]) == 19
    assert [(f["code"], f["instrument_id"]) for f in out["findings"]] == [(AC.CORPORATE_ACTION_UNACCOUNTED, AAA), (AC.CORPORATE_ACTION_UNACCOUNTED, BBB)]


def test_N4_the_readers_gaps_are_the_builds_typed_gaps(tmp_path):
    rows_ = [TC.bar(AAA, "2026-01-05", 20.0), TC.status_row(AAA, "2026-01-06", "SUSPENDED"), TC.bar(AAA, "2026-01-07", 20.0),
             TC.status_row(AAA, "2026-01-08", "UNKNOWN"), TC.bar(AAA, "2026-01-09", 20.0)]
    st = store_of(tmp_path, "n4", archive(tmp_path / "n4", [("n4a", T_A, body(rows_))]))
    b = build(st)
    out = write(BU.write_bundle, st, b.build_hash, tmp_path / "n4-out")
    reader, record, _decision = conformance(BU.read_bundle(out["path"]))
    typed = [Gap(g["instrument_id"], g["session"], g["reason"]) for g in b.validation["gaps"]]
    assert typed == [Gap(AAA, "2026-01-06", "SUSPENDED"), Gap(AAA, "2026-01-08", "UNKNOWN")]
    assert reader.gaps(AAA) == typed and record["verdict"] == HD.CLEAN


# ============================================================================================================ H01-H05
def two_archives(tmp_path):
    a = archive(tmp_path / "h-a", [("ha1", T_A, body(rows(AAA, [20.0, 20.5, 21.0, 20.75, 21.25], DAYS[:5]))),
                                   ("ha2", T_A, body(rows(BBB, [40.0, 40.5, 41.0, 40.5, 41.5], DAYS[:5])))], anchors=(("DS-HA", "a"),))
    b = archive(tmp_path / "h-b", [("hb1", T_LATE, body(rows(AAA, [21.25, 21.5, 21.75], DAYS[4:7])
                                                         + [TC.status_row(AAA, "2026-01-14", "HALT")] + rows(AAA, [22.0], DAYS[8:9]),
                                                         [event(AAA, "SPLIT", "2026-01-13", "S1", ratio=1.05)]))], anchors=(("DS-HB", "b"),))
    return a, b


def test_H01_hash_stability_the_same_build_written_twice_and_after_either_ingest_order_is_byte_identical(tmp_path):
    a, b = two_archives(tmp_path)
    outs, hashes = {}, set()
    for name, order in (("ab", (a, b)), ("ba", (b, a))):
        st = store_of(tmp_path, name, *order)
        h = build(st).build_hash
        hashes.add(h)
        for k in (1, 2):
            outs[(name, k)] = write(BU.write_bundle, st, h, tmp_path / f"{name}-{k}")
    assert len(hashes) == 1 and len({o["content_sha256"] for o in outs.values()}) == 1
    trees = [tree(o["path"]) for o in outs.values()]
    assert all(t == trees[0] for t in trees) and len(trees[0]) == 3 + 2 * 2 + 1


def test_H02_reassembly_equals_the_canonical_document_and_the_fixture_has_a_typed_gap(tmp_path):
    a, b = two_archives(tmp_path)
    st = store_of(tmp_path, "h2", a, b)
    h = build(st).build_hash
    out = write(BU.write_bundle, st, h, tmp_path / "h2-out")
    sel = B.bound_selection(st, h, PORT)
    doc = CF.series_document(sel, build_hash=h, provider="SYN", feed="CONSOLIDATED", contract=CONTRACT, calendar=PORT,
                             events_completeness="COMPLETE").document
    bundle = BU.read_bundle(out["path"])
    assert bundle.document == doc and CF.dumps(bundle.document) == CF.dumps(doc) and bundle.content_sha256 == CF.content_sha256(doc)
    assert [(g["instrument_id"], g["session"], g["reason"]) for g in doc["gaps"]] == [(AAA, "2026-01-14", "HALT")]
    reader, record, _decision = conformance(bundle)
    assert CN.dumps(reader.canonical_document()) == CF.dumps(doc) and record["verdict"] in (HD.CLEAN, HD.WARN)


def test_H03_the_reader_refuses_a_missing_shard_a_reordered_row_an_edited_byte_and_a_partial(tmp_path):
    a, b = two_archives(tmp_path)
    st = store_of(tmp_path, "h3", a, b)
    h = build(st).build_hash
    base = write(BU.write_bundle, st, h, tmp_path / "h3-base")["path"]
    BU.read_bundle(base)
    import shutil
    cases = {}
    for case in ("missing", "reordered", "edited", "edited_manifest"):
        p = tmp_path / f"h3-{case}" / Path(base).name
        shutil.copytree(base, p)
        cases[case] = p
    (cases["missing"] / "gaps" / "00000.jsonl.gz").unlink()
    shard = cases["reordered"] / "bars" / "00000.jsonl.gz"
    lines = gzip.decompress(shard.read_bytes()).split(b"\n")[:-1]
    lines[0], lines[1] = lines[1], lines[0]
    shard.write_bytes(gzip.compress(b"\n".join(lines) + b"\n", mtime=0))
    head = json.loads((cases["reordered"] / "manifest.json").read_bytes())
    head["files"]["bars/00000.jsonl.gz"] = hashlib.sha256(shard.read_bytes()).hexdigest()       # the integrity check passes: the order check refuses
    (cases["reordered"] / "manifest.json").write_bytes(CF.dumps(head))
    raw = bytearray((cases["edited"] / "events.jsonl.gz").read_bytes())
    raw[-9] ^= 0x01
    (cases["edited"] / "events.jsonl.gz").write_bytes(bytes(raw))
    m = (cases["edited_manifest"] / "manifest.json").read_bytes()
    (cases["edited_manifest"] / "manifest.json").write_bytes(m.replace(b'"instrument_count":2', b'"instrument_count":3', 1))
    for case, p in cases.items():
        with pytest.raises(BU.BundleRefused):
            BU.read_bundle(p)
    with pytest.raises(BU.BundleRefused, match="order"):
        BU.read_bundle(cases["reordered"])
    partial = tmp_path / "h3-partial" / f".{Path(base).name}.partial"
    shutil.copytree(base, partial)
    with pytest.raises(BU.BundleRefused, match="partial"):
        BU.read_bundle(partial)


@pytest.mark.parametrize("writer", WRITERS)
def test_H04_an_existing_target_is_refused_and_never_overwritten(tmp_path, writer):
    a, _b = two_archives(tmp_path)
    st = store_of(tmp_path, "h4", a)
    h = build(st).build_hash
    first = write(writer, st, h, tmp_path / "h4-out")
    before = tree(tmp_path / "h4-out")
    with pytest.raises(FileExistsError):
        write(writer, st, h, tmp_path / "h4-out")
    assert tree(tmp_path / "h4-out") == before and first["status"] == "WRITTEN"


@pytest.mark.parametrize("writer", WRITERS)
def test_H05_a_refused_build_writes_nothing(tmp_path, writer):
    st = store_of(tmp_path, "h5", archive(tmp_path / "h5", [("q1", T_A, body([TC.bar(AAA, "2026-01-05", 10.0)])),
                                                            ("q2", T_A, body([TC.bar(AAA, "2026-01-05", 11.0)]))]))
    b = build(st)
    assert b.status == B.REFUSED
    out = write(writer, st, b.build_hash, tmp_path / "h5-out")
    assert (out["status"], out["reason"], out["path"]) == ("REFUSED", "BUILD_NOT_PUBLISHED", None) and tree(tmp_path / "h5-out") == {}
    assert (last_output(st)["status"], last_output(st)["reason"]) == ("REFUSED", "BUILD_NOT_PUBLISHED")


# ============================================================================================================ RC01: every refusal code
def test_RC01_each_refusal_code_appears_on_its_fixture_for_both_writers(tmp_path):
    good = rows(AAA, [20.0, 20.5, 21.0], DAYS[:3])
    fixtures = {
        "BUILD_NOT_PUBLISHED": ([("p1", T_A, body([TC.bar(AAA, "2026-01-05", 10.0)])), ("p2", T_A, body([TC.bar(AAA, "2026-01-05", 11.0)]))], {}),
        "MULTI_SOURCE_SERIES": ([("m1", T_A, body(good)), ("m2", T_A, body(good, feed="SINGLE_VENUE:IEX"))], {}),
        "FEED_NOT_CONTRACT_FORM": ([("f1", T_A, body(good, feed="SIP"))], {"feed": "SIP"}),
        "EVENT_FIELDS_MISSING": ([("e1", T_A, body(good, [event(AAA, "SPLIT", "2026-01-06", "S", )]))], {}),
        "FIELD_NOT_IN_CONTRACT": ([("c1", T_A, body(good, [event(AAA, "CASH_DIVIDEND", "2026-01-06", "D", cash_amount=1.0, ratio=2.0)]))], {}),
        "SYMBOL_HISTORY_NOT_SUPPORTED": ([("y1", T_A, body([TC.bar(AAA, "2026-01-05", 20.0), TC.bar(AAA, "2026-01-06", 20.0, symbol="AAB")]))], {}),
        "SYMBOL_NOT_CONTRACT_FORM": ([("y2", T_A, body(rows(AAA, [20.0, 20.5], DAYS[:2], symbol="aaa")))], {}),
        "PROVIDER_SERIES_INVALID": ([("v1", T_A, body(good))], {"provider_series": {"split": {AAA: {"2026-01-05": -1.0}}}}),
        "INSTRUMENT_NO_VALID_BAR": ([("n1", T_A, body(good + [dict(TC.bar(BBB, "2026-01-05", 5.0), high=1.0, low=2.0)]))], {}),   # HDR-4c-A (L-1)
    }
    for code, (fetches, kw) in fixtures.items():
        st = store_of(tmp_path, code, archive(tmp_path / f"{code}-archive", fetches))
        h = build(st).build_hash
        for writer in WRITERS:
            root = tmp_path / f"{code}-{writer.__name__}"
            out = write(writer, st, h, root, **kw)
            assert (out["status"], out["reason"].split(": ")[0], out["path"]) == ("REFUSED", code, None), (code, writer.__name__, out)   # HDR-4c-A: the code before ": "
            assert tree(root) == {} and last_output(st)["reason"].split(": ")[0] == code, code
    st = store_of(tmp_path, "historical", archive(tmp_path / "historical-archive", [("k1", T_A, body(good))]))   # HDR-4c-A: HISTORICAL by writer
    h = build(st).build_hash
    for writer, code in ((BU.write_bundle, "BOUNDARY_REQUIRED"), (AI.write_app_index, "APP_INDEX_HISTORICAL_REFUSED")):
        root = tmp_path / f"historical-{writer.__name__}"
        out = write(writer, st, h, root, kind="HISTORICAL")
        assert (out["status"], out["reason"], out["path"]) == ("REFUSED", code, None) and tree(root) == {}, (writer.__name__, out)
    st = store_of(tmp_path, "collision", archive(tmp_path / "col-1", [("fx", datetime(2026, 1, 9, 21, 30, tzinfo=UTC), body(rows(AAA, [20.0], DAYS[:1])))],
                                                 anchors=(("DS-C1", "a"),)),
                  archive(tmp_path / "col-2", [("fx", datetime(2026, 1, 9, 23, 30, tzinfo=UTC), body(rows(AAA, [20.5], DAYS[1:2])))],
                          anchors=(("DS-C2", "b"),)))
    h = build(st).build_hash
    for writer in WRITERS:
        out = write(writer, st, h, tmp_path / f"collision-{writer.__name__}")
        assert (out["status"], out["reason"]) == ("REFUSED", "SOURCE_PATH_COLLISION"), out
    seen = {r["reason"].split(": ")[0] for name in ("collision", "historical", *fixtures)                       # HDR-4c-A: the code before ": "
            for r in S.Store(tmp_path / f"{name}.sqlite").rows("build_outputs")}
    assert seen >= set(CF.REFUSALS) - {"BUILD_NOT_REPRODUCIBLE"}


# ============================================================================================================ R-1 to R-6: the binding
BASE_BODY = body([TC.bar(AAA, s, c) for s, c in TC.AAA_A])


def r_base(tmp_path, name):
    st = store_of(tmp_path, name, archive(tmp_path / f"{name}-a", [("fa", T_A, BASE_BODY)], anchors=(("DS-A", "a"),)))
    return st, build(st)


def assert_refused(out, st, root, detail):
    assert (out["status"], out["reason"], out["path"]) == ("REFUSED", f"BUILD_NOT_REPRODUCIBLE: {detail}", None), out
    assert last_output(st)["reason"] == f"BUILD_NOT_REPRODUCIBLE: {detail}" and tree(root) == {}


@pytest.mark.parametrize("writer", WRITERS)
def test_R1_a_new_content_at_or_before_T_after_the_build_is_refused_RECORD(tmp_path, writer):
    st, b = r_base(tmp_path, "r1")
    ingest_more(st, archive(tmp_path / "r1-c", [("fc", T_C, body([TC.bar(AAA, "2026-01-09", 10.9)]))], anchors=(("DS-C", "c"),)))
    assert_refused(write(writer, st, b.build_hash, tmp_path / "r1-out"), st, tmp_path / "r1-out", "RECORD")


@pytest.mark.parametrize("writer", WRITERS)
def test_R2_the_same_contents_with_another_provenance_at_or_before_T_are_refused_SELECTION(tmp_path, writer):
    st, b = r_base(tmp_path, "r2a")                                                                # the same instant, a smaller fetch_id
    ingest_more(st, archive(tmp_path / "r2a-z", [("f0", T_A, body([TC.bar(AAA, "2026-01-05", 10.0)]))], anchors=(("DS-Z", "z"),)))
    assert B.build(st, cutoff=T, calendar=PORT, recorded_at=REC).content_sha256 == b.content_sha256   # the record alone would pass
    st2, b2 = r_base(tmp_path, "r2b")                                                              # B-1: one fetch_id, the same bytes, a later instant <= T
    ingest_more(st2, archive(tmp_path / "r2b-l", [("fa", T_LATE, BASE_BODY)], anchors=(("DS-L", "l"),)))
    assert len(st2.rows("bar_observations")) == 10
    assert_refused(write(writer, st2, b2.build_hash, tmp_path / "r2b-out"), st2, tmp_path / "r2b-out", "SELECTION")
    st3, b3 = r_base(tmp_path, "r2c")
    ingest_more(st3, archive(tmp_path / "r2c-z", [("f0", T_A, body([TC.bar(AAA, "2026-01-05", 10.0)]))], anchors=(("DS-Z", "z"),)))
    assert_refused(write(writer, st3, b3.build_hash, tmp_path / "r2c-out"), st3, tmp_path / "r2c-out", "SELECTION")


class OtherSessions(HDCalendarPort):
    version = "other-calendar-v1"
    sha256 = hashlib.sha256(b"other-calendar-v1").hexdigest()

    def is_session(self, day):
        return day != "2026-01-07" and CAL.is_session(day)

    def sessions(self, first, last):
        return [s for s in CAL.sessions(first, last) if s != "2026-01-07"]


class Resealed(HDCalendarPort):
    sha256 = hashlib.sha256(b"the same sessions, another table file").hexdigest()


@pytest.mark.parametrize("writer", WRITERS)
def test_R3_a_calendar_other_than_the_builds_is_refused_CALENDAR(tmp_path, writer):
    st, b = r_base(tmp_path, "r3")
    for k, cal in enumerate((OtherSessions(), Resealed())):
        assert_refused(write(writer, st, b.build_hash, tmp_path / f"r3-out{k}", calendar=cal), st, tmp_path / f"r3-out{k}", "CALENDAR")


@pytest.mark.parametrize("writer", WRITERS)
def test_R4_observations_all_after_T_change_nothing_the_outputs_are_byte_identical(tmp_path, writer):
    st, b = r_base(tmp_path, "r4")
    before = write(writer, st, b.build_hash, tmp_path / "r4-before")
    ingest_more(st, archive(tmp_path / "r4-d", [("fd", T_AFTER, body([TC.bar(AAA, "2026-01-09", 10.9)]))], anchors=(("DS-D", "d"),)))
    after = write(writer, st, b.build_hash, tmp_path / "r4-after")
    assert before["status"] == after["status"] == "WRITTEN" and before["content_sha256"] == after["content_sha256"]
    assert tree(tmp_path / "r4-before") == tree(tmp_path / "r4-after") != {}


@pytest.mark.parametrize("writer", WRITERS)
def test_R5_a_builder_version_changed_between_the_build_and_the_write_is_refused_BUILDER_VERSION(tmp_path, writer, monkeypatch):
    st, b = r_base(tmp_path, "r5")
    monkeypatch.setattr(B, "VERSION", "history_store_v9")
    assert_refused(write(writer, st, b.build_hash, tmp_path / "r5-out"), st, tmp_path / "r5-out", "BUILDER_VERSION")


@pytest.mark.parametrize("writer", WRITERS)
def test_R6_rebuilding_the_hash_after_a_provenance_changing_ingest_then_writing_is_refused_SELECTION(tmp_path, writer):
    st, b = r_base(tmp_path, "r6")
    ingest_more(st, archive(tmp_path / "r6-e", [("f0", T_A, body([TC.bar(AAA, "2026-01-05", 10.0)]))], anchors=(("DS-A", "a"),)))  # A's own anchor
    again = build(st, hour=13)
    assert again.build_hash == b.build_hash and again.selection_sha256 != b.selection_sha256                # one hash, two digests (N3-L2)
    assert_refused(write(writer, st, b.build_hash, tmp_path / "r6-out"), st, tmp_path / "r6-out", "SELECTION")


class Exploding(HDCalendarPort):
    def sessions(self, first, last):
        raise CP.CalendarNotCovered("injected: the source cannot answer")


@pytest.mark.parametrize("writer", WRITERS)
def test_RB_a_missing_selection_row_is_SELECTION_and_an_exception_on_the_way_is_a_recorded_refusal(tmp_path, writer):
    st, b = r_base(tmp_path, "rb")
    assert_refused(write(writer, st, b.build_hash, tmp_path / "rb-out1", calendar=Exploding()), st, tmp_path / "rb-out1",
                   "EXCEPTION:CalendarNotCovered")
    row = {k: v for k, v in st.rows("builds")[-1].items() if k != "build_seq"}
    with st.transaction():
        st.insert("builds", row)                                                                   # a PUBLISHED row of H without a selection row
    assert_refused(write(writer, st, b.build_hash, tmp_path / "rb-out2"), st, tmp_path / "rb-out2", "SELECTION")
    with pytest.raises(B.BuildNotPublished):
        B.bound_selection(st, "f" * 64, PORT)


# ============================================================================================================ IX01-IX04: the app index
def test_IX01_the_index_agrees_with_the_bundle_bar_for_bar_on_a_store_with_a_revision_after_T(tmp_path):
    st, b = r_base(tmp_path, "ix1")
    ingest_more(st, archive(tmp_path / "ix1-d", [("fd", T_AFTER, body([TC.bar(AAA, "2026-01-09", 10.9)]))], anchors=(("DS-D", "d"),)))
    assert len(st.rows("bars")) == 6                                                               # the revision after T is stored
    bundle = BU.read_bundle(write(BU.write_bundle, st, b.build_hash, tmp_path / "ix1-b")["path"])
    ix = write(AI.write_app_index, st, b.build_hash, tmp_path / "ix1-i")
    got = index_bars(ix["path"])
    assert len(got) == len(bundle.document["bars"]) == 5
    for r, bar in zip(got, bundle.document["bars"]):
        assert (r["instrument_id"], r["session"]) == (bar["instrument_id"], bar["session"])
        assert (r["raw_open"], r["raw_high"], r["raw_low"], r["raw_close"], r["raw_volume"]) == \
            (bar["raw_open"], bar["raw_high"], bar["raw_low"], bar["raw_close"], bar["raw_volume"])
        assert (r["split_factor"], r["total_return_factor"], r["known_at"]) == (bar["split_factor"], bar["total_return_factor"], bar["known_at"])
        assert (r["file_sha256"], r["body_sha256"], r["row_index"]) == (bar["source_ref"]["file_sha256"], bar["source_ref"]["body_sha256"],
                                                                         bar["source_ref"]["index"])
        assert (r["fetch_id"], r["retrieved_at"]) == ("fa", "2026-01-09T22:00:00.000000Z")
    assert [r["raw_close"] for r in got] == [c for _, c in TC.AAA_A]                               # as known at T: never the later revision
    meta = index_meta(ix["path"])
    assert meta["content_sha256"] == bundle.content_sha256 and meta["build_hash"] == b.build_hash
    assert meta["selection_sha256"] == b.selection_sha256 and meta["builder_version"] == "history_store_v2"


def test_IX02_the_index_opens_read_only_immutable_and_a_write_raises(tmp_path):
    st, b = r_base(tmp_path, "ix2")
    path = write(AI.write_app_index, st, b.build_hash, tmp_path / "ix2")["path"]
    raw = Path(path).read_bytes()
    con = AI.open_app_index(path)
    try:
        assert con.execute("SELECT COUNT(*) FROM bars").fetchone()[0] == 5
        with pytest.raises(sqlite3.OperationalError):
            con.execute("INSERT INTO meta VALUES ('x', '\"y\"')")
    finally:
        con.close()
    assert Path(path).read_bytes() == raw


def _failing_replace(monkeypatch, suffix):
    real = AI.os.replace

    def fake(src, dst):
        if str(dst).endswith(suffix):
            raise OSError(f"injected failure replacing {dst}")
        return real(src, dst)
    monkeypatch.setattr(AI.os, "replace", fake)


def test_IX03_a_failure_during_the_index_write_or_after_its_rename_leaves_the_previous_pointer(tmp_path, monkeypatch):
    st, b = r_base(tmp_path, "ix3")
    other = build(st, cutoff=T_LATE, hour=14)
    assert other.build_hash != b.build_hash
    for case in ("fill", "index_rename", "pointer_replace"):
        root = tmp_path / f"ix3-{case}"
        write(AI.write_app_index, st, b.build_hash, root)
        previous = (root / "current.json").read_bytes()
        with monkeypatch.context() as m:
            if case == "fill":
                m.setattr(AI, "_fill", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("injected failure during the index write")))
            else:
                _failing_replace(m, ".sqlite" if case == "index_rename" else "current.json")
            with pytest.raises((RuntimeError, OSError)):
                write(AI.write_app_index, st, other.build_hash, root)
        assert (root / "current.json").read_bytes() == previous, case
        assert json.loads(previous)["build_hash"] == b.build_hash
        assert (root / (CF.output_name(other.build_hash, "SYN", "CONSOLIDATED") + ".sqlite")).exists() == (case == "pointer_replace"), case


def test_IX04_the_pointer_names_the_index_file_and_its_sha256(tmp_path):
    st, b = r_base(tmp_path, "ix4")
    out = write(AI.write_app_index, st, b.build_hash, tmp_path / "ix4")
    pointer = json.loads((tmp_path / "ix4" / "current.json").read_bytes())
    assert pointer == {"build_hash": b.build_hash, "file": Path(out["path"]).name, "file_sha256": hashlib.sha256(Path(out["path"]).read_bytes()).hexdigest()}
    assert out["file_sha256"] == pointer["file_sha256"] == last_output(st)["file_sha256"] and last_output(st)["kind"] == "APP_INDEX"
    assert sorted(p.name for p in (tmp_path / "ix4").iterdir()) == sorted([pointer["file"], "current.json"])


# ============================================================================================================ FD01-FD04: the findings
F_CLOSES = [34.0, 34.5, 35.0, 34.0, 34.25, 17.25, 17.0, 16.25, 16.5, 16.75]
F_EVENTS = [event(AAA, "SPLIT", "2026-01-12", "SPL-1", ratio=2.0), event(AAA, "CASH_DIVIDEND", "2026-01-14", "DIV-1", cash_amount=1.0)]
OUR_SPLIT = {s: (2.0 if s < "2026-01-12" else 1.0) for s in DAYS}
OUR_TOTAL = {s: (2.125 if s < "2026-01-12" else 1.0625 if s < "2026-01-14" else 1.0) for s in DAYS}


def f_store(tmp_path, name):
    st = store_of(tmp_path, name, archive(tmp_path / f"{name}-a", [("fa", T_LATE, body(rows(AAA, F_CLOSES[:9], DAYS[:9]), F_EVENTS)),
                                                                   ("fb", T_LATE, body(rows(BBB, [40.0] * 9, DAYS[:9])))]))
    return st, build(st)


def disagreeing_series():
    split = {**OUR_SPLIT, "2026-01-05": 2.0 * (1 + 2e-5), "2026-01-06": 2.0 * (1 + 5e-6)}
    total = {**OUR_TOTAL, "2026-01-07": 2.125 * (1 - 3e-5), "2026-01-08": 2.125 * (1 + 9e-6)}
    return {"split": {AAA: {s: v for s, v in split.items() if s <= "2026-01-15"}},
            "all": {AAA: {s: v for s, v in total.items() if s <= "2026-01-15"}}}


def test_FD01_each_finding_code_on_its_fixture_with_both_arms_of_the_tolerance(tmp_path):
    st, b = f_store(tmp_path, "fd1")
    out = write(BU.write_bundle, st, b.build_hash, tmp_path / "fd1", provider_series=disagreeing_series())
    assert [(f["code"], f["instrument_id"], f["session"]) for f in out["findings"]] == [
        (AC.PAY_DATE_UNKNOWN, AAA, "2026-01-14"), (AC.SPLIT_FACTOR_CROSSCHECK_DISAGREEMENT, AAA, "2026-01-05"),
        (AC.TOTAL_RETURN_FACTOR_CROSSCHECK_DISAGREEMENT, AAA, "2026-01-07")]                     # 2e-5 and 3e-5 over 1e-5; 5e-6 and 9e-6 under
    partial = write(BU.write_bundle, st, b.build_hash, tmp_path / "fd1-partial", events_completeness="PARTIAL")
    assert [(f["code"], f["instrument_id"]) for f in partial["findings"]] == [
        (AC.CORPORATE_ACTION_UNACCOUNTED, AAA), (AC.CORPORATE_ACTION_UNACCOUNTED, BBB), (AC.PAY_DATE_UNKNOWN, AAA)]
    ost = store_of(tmp_path, "fd1-out", archive(tmp_path / "fd1-o1", [("fa", T_A, body(rows(AAA, [20.0, 20.5, 21.0], DAYS[:3]),
                                                                                       [event("SYN:ZZZ:2026-01-05", "SPLIT", "2026-01-06", "Z1", ratio=2.0)]))]),
                   archive(tmp_path / "fd1-o2", [("fo", T_A, body([], [event(AAA, "SPLIT", "2026-01-06", "O1", ratio=3.0)]))], anchors=(("DS-O", "o"),),
                           provider="OTH"))
    ob = build(ost)
    oout = write(BU.write_bundle, ost, ob.build_hash, tmp_path / "fd1-o")
    assert [(f["code"], f["instrument_id"], f["detail"]) for f in oout["findings"]] == [
        (AC.EVENT_OUTSIDE_SERIES, AAA, "1 event(s) of provider OTH outside the series"),
        (AC.EVENT_OUTSIDE_SERIES, "SYN:ZZZ:2026-01-05", "1 event(s) of provider SYN outside the series")]
    doc = BU.read_bundle(oout["path"]).document
    assert doc["events"] == [] and all(x["split_factor"] == 1.0 and x["total_return_factor"] == 1.0 for x in doc["bars"])


def test_FD02_no_finding_changes_a_factor_a_view_or_publication(tmp_path):
    st, b = f_store(tmp_path, "fd2")
    plain = write(BU.write_bundle, st, b.build_hash, tmp_path / "fd2-plain")
    checked = write(BU.write_bundle, st, b.build_hash, tmp_path / "fd2-checked", provider_series=disagreeing_series())
    assert plain["status"] == checked["status"] == "WRITTEN" and len(checked["findings"]) == 3 and len(plain["findings"]) == 1
    p, c = BU.read_bundle(plain["path"]), BU.read_bundle(checked["path"])
    assert CF.dumps(p.document) == CF.dumps(c.document) and p.content_sha256 == c.content_sha256
    assert [x["split_factor"] for x in c.document["bars"] if x["instrument_id"] == AAA] == [OUR_SPLIT[s] for s in DAYS[:9]]
    assert [x["total_return_factor"] for x in c.document["bars"] if x["instrument_id"] == AAA] == [OUR_TOTAL[s] for s in DAYS[:9]]
    assert c.manifest["price_views_available"] == ["RAW_CLOSE", "RAW_OHL", "SPLIT_ADJUSTED", "TOTAL_RETURN"]


def test_FD03_the_findings_are_identical_in_the_bundles_output_row_and_the_indexs_meta(tmp_path):
    st, b = f_store(tmp_path, "fd3")
    series = disagreeing_series()
    out = write(BU.write_bundle, st, b.build_hash, tmp_path / "fd3-b", provider_series=series)
    bundle_row = last_output(st)
    ix = write(AI.write_app_index, st, b.build_hash, tmp_path / "fd3-i", provider_series=series)
    assert json.loads(bundle_row["findings_json"]) == index_meta(ix["path"])["findings"] == out["findings"] == ix["findings"]
    assert json.loads(last_output(st)["findings_json"]) == out["findings"] and len(out["findings"]) == 3


def test_FD04_the_HON_pattern_gives_COMBINED_CORPORATE_ACTION_and_the_contracts_product(tmp_path):
    hon = "SYN:HON:2026-01-05"
    closes = [17.5, 17.25, 17.0, 17.25, 17.0, 8.0, 8.25]                                      # raw_close(2026-01-09) = 17.0; the split halves it
    st = store_of(tmp_path, "fd4", archive(tmp_path / "fd4-a", [("h1", T_LATE, body(rows(hon, closes, DAYS[:7]),
                                                                                    [event(hon, "SPLIT", "2026-01-12", "HS", ratio=2.0),
                                                                                     event(hon, "SPECIAL_DIVIDEND", "2026-01-12", "HD", cash_amount=1.0)]))]))
    b = build(st)
    out = write(BU.write_bundle, st, b.build_hash, tmp_path / "fd4")
    assert [(f["code"], f["instrument_id"], f["session"]) for f in out["findings"]] == [(AC.COMBINED_CORPORATE_ACTION, hon, "2026-01-12"),
                                                                                       (AC.PAY_DATE_UNKNOWN, hon, "2026-01-12")]
    bars = {x["session"]: x for x in BU.read_bundle(out["path"]).document["bars"]}
    assert (bars["2026-01-09"]["split_factor"], bars["2026-01-09"]["total_return_factor"]) == (2.0, 2.0 * (17.0 / (17.0 - 1.0))) == (2.0, 2.125)
    assert (bars["2026-01-12"]["split_factor"], bars["2026-01-12"]["total_return_factor"]) == (1.0, 1.0)


# ============================================================================================================ CP01: the calendar port
def test_CP01_close_utc_and_open_utc_are_checked_on_call():
    cal = CP.guard(PORT)
    assert cal.close_utc("2026-01-05") == datetime(2026, 1, 5, 21, 0, tzinfo=UTC) and cal.open_utc("2026-01-05") == datetime(2026, 1, 5, 14, 30, tzinfo=UTC)
    for fn in (cal.close_utc, cal.open_utc):
        with pytest.raises(CP.CalendarNotCovered):
            fn("2027-01-04")
        with pytest.raises(CP.NotASession):
            fn("2026-01-10")
    fixture = CP.guard(TC.FixtureCalendar())                                                        # HDR-4a's FixtureCalendar still guards
    assert fixture.is_session("2026-01-05") and fixture.sessions("2026-01-05", "2026-01-06") == ["2026-01-05", "2026-01-06"]
    for fn in (fixture.close_utc, fixture.open_utc):
        with pytest.raises(CP.CalendarPortError, match="no (close|open)_utc"):
            fn("2026-01-05")

    class Naive(HDCalendarPort):
        def close_utc(self, session):
            return datetime(2026, 1, 5, 21, 0)
    with pytest.raises(CP.CalendarPortError):
        CP.guard(Naive()).close_utc("2026-01-05")
    with pytest.raises(ValueError):
        CF.ContractIdentity("v", "x" * 64, HD.CONTRACT_BASE_SHA256)
