"""
Train 3 (TRAIN3_TASK.md section 5.2, COORD_814/3): the owner's five refusal tests of the HDR_STORE_BUNDLE allow-list kind, at its real limits.

  B-1  more than 64 bars                          -> ("CAP_EXCEEDED",)
  B-2  more than 3 instruments, at most 64 bars   -> ("CAP_EXCEEDED",)
  B-3  one id without SYN:                        -> ("PREFIX_NOT_SYNTHETIC",)
  B-4  a SYN: id whose symbol is not invented     -> ("SYMBOL_NOT_INVENTED",)
  B-5  a side channel other than the pinned one   -> ("SIDE_CHANNEL_MISMATCH",)

SAL.CAPS is never patched. For B-1 to B-4 only SAL.ENTRIES is replaced, by the row generated from the test's own bundle (as _guarded_with does
in test_i1_synthetic_boundary.py), so each bundle is pinned and is refused by its limit, not by a missing pin. B-5 patches nothing: it is G-2
with its shards compressed at another level, so its content is the pinned one and only its files differ. The controls: the unchanged G-2 is
admitted by the real table, and a bundle of exactly 64 bars is admitted.

Synthetic data only: every price is a formula, every file lies under pytest's temporary folder, and the builders are here (tests/i1_builders.py
is not edited). G-2's own builders there make their scratch folders in the system's temporary folder, so B00 and B05 point tempfile at the test's
folder first (temp_here). The sessions come from the contract package's calendar.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

import historical_data as HD
import i1_builders as I1
import research_gate as RG
from history_store import archive as A
from history_store import builds as B
from history_store import bundle as BU
from history_store import contract_form as CF
from history_store import ingest as I
from history_store import store as S
from research_gate import bridge as RGB
from research_gate import synthetic_allowlist as SAL

UTC = timezone.utc
KIND = "HDR_STORE_BUNDLE"
LIMITS = {"max_bars": 64, "max_instruments": 3, "id_prefixes": ("SYN:",), "invented_symbols": ("QZXC", "QZXD")}
START = "2026-01-05"
PORT = I1._G2Port()
DAYS = PORT.sessions(START, "2026-04-30")                                     # at least 65 sessions
RETRIEVED = datetime(2026, 5, 1, 2, 0, tzinfo=UTC)                            # after the last of them closed
RUN = datetime(2026, 5, 2, 0, 0, tzinfo=UTC)
CUTOFF = datetime(2026, 5, 3, 0, 0, tzinfo=UTC)
CONTRACT = CF.ContractIdentity(HD.CONTRACT_VERSION, HD.CONTRACT_SHA256, HD.CONTRACT_BASE_SHA256)


# ============================================================================================================ builders
@pytest.fixture
def temp_here(tmp_path, monkeypatch):
    """The test's own folder, where every tempfile call of the test now makes its folders too."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    return tmp_path


def bundle_files(work, series) -> dict:
    """{relative path: bytes} of the bundle history_store writes for `series` ((instrument_id, symbol, sessions), one gap-free body; an
    instrument starts at its id's date)."""
    work = Path(work)
    bars = [{"instrument_id": iid, "symbol": sym, "session": d, "open": base + k, "high": base + k + 0.5, "low": base + k - 0.5, "close": base + k,
             "volume": 1000 + k} for base, (iid, sym, n) in zip((40.0, 60.0, 80.0, 100.0), series)
            for k, d in enumerate([d for d in DAYS if d >= iid.split(":")[2]][:n])]
    raw = json.dumps({"format": I.BODY_FORMAT, "feed": "CONSOLIDATED", "bars": bars, "events": []}, sort_keys=True).encode("utf-8")
    arch, rel = work / "archive", f"{RETRIEVED:%Y-%m-%d}/b.json.gz"
    (arch / rel).parent.mkdir(parents=True)
    (arch / rel).write_bytes(gzip.compress(raw, mtime=0))
    line = {"fetch_id": "b", "path": rel, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "provider": "SYN",
            "endpoint": "/synthetic/daily", "retrieved_at": RETRIEVED.isoformat(timespec="microseconds")}
    anchor = {"dataset_id": "DS-T3-LIMITS", "content_sha256": "4" * 64, "records_sha256": "5" * 64, "metadata_sha256": "6" * 64, "status": "SEALED",
              "sealed_at": RETRIEVED.isoformat(timespec="microseconds")}
    (arch / "manifest.jsonl").write_text(json.dumps(line, sort_keys=True) + "\n", encoding="utf-8")
    (arch / "anchors.jsonl").write_text(json.dumps(anchor, sort_keys=True) + "\n", encoding="utf-8")
    with S.Store(work / "b.sqlite") as st:
        I.ingest(st, A.read_archive(arch), run_at=RUN)
        b = B.build(st, cutoff=CUTOFF, calendar=PORT, recorded_at=CUTOFF)
        assert b.published and b.validation["status"] == "CLEAN", b.validation["reasons"]
        out = BU.write_bundle(st, b.build_hash, work / "out", provider="SYN", feed="CONSOLIDATED", contract=CONTRACT, calendar=PORT,
                              events_completeness="COMPLETE", recorded_at=CUTOFF)
    assert out["status"] == "WRITTEN", out
    folder = Path(out["path"])
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def source_bundle(tmp_path, files):
    """The files as one source bundle in a fresh folder of the test."""
    root = Path(tempfile.mkdtemp(prefix="t3_bundle_", dir=tmp_path))
    for rel, data in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(data)
    return I1.SourceBundle(RGB.STORE_BUNDLE_VERSION, root)


def builder_of(tmp_path, *series):
    files = bundle_files(tmp_path / "work", series)

    def t3_store_bundle():
        return source_bundle(tmp_path, files)
    return t3_store_bundle


def pin(monkeypatch, builder, counts) -> dict:
    """Pin the test's own bundle and nothing else; `counts` (instruments, bars) are the gate's own counts of it."""
    row = I1.generated_row(builder)
    assert (row["kind_of_object"], row["instrument_count"], row["bar_count"]) == (KIND, *counts)
    monkeypatch.setattr(SAL, "ENTRIES", (row,))
    return row


def refusal(fixture) -> tuple:
    """(code, reasons) of a refusal, under the real limits."""
    assert SAL.CAPS[KIND] == LIMITS
    with pytest.raises(RG.AdmissionRefused) as e:
        I1.admit_any(fixture)
    return e.value.code, e.value.reasons


# ============================================================================================================ the positive controls
def test_B00_the_unchanged_G2_is_admitted_by_the_real_table(temp_here):
    fixture = I1.pb_store_bundle_g2()
    assert Path(fixture.root).parent == temp_here and len(list(temp_here.glob("i1_g2_*"))) == 2      # both of its folders are the test's
    adm = I1.admit_any(fixture).admission
    assert (adm.admitted_as, adm.kind_of_object, adm.allowlist_entry_id) == ("SYNTHETIC_PINNED", KIND, "SAL-0062")


def test_B01c_a_pinned_bundle_of_exactly_64_bars_is_admitted(tmp_path, monkeypatch):
    builder = builder_of(tmp_path, ("SYN:QZXC:" + START, "QZXC", 64))
    row = pin(monkeypatch, builder, (1, 64))
    assert SAL.CAPS[KIND] == LIMITS and row["expected_fail_step"] is None
    assert I1.admit_any(builder()).admission.kind_of_object == KIND


# ============================================================================================================ B-1 .. B-5
def test_B01_more_than_64_bars_is_refused_CAP_EXCEEDED(tmp_path, monkeypatch):
    builder = builder_of(tmp_path, ("SYN:QZXC:" + START, "QZXC", 65))
    pin(monkeypatch, builder, (1, 65))
    assert refusal(builder()) == ("ALLOWLIST_GUARD_FAILED", ("CAP_EXCEEDED",))


def test_B02_more_than_3_instruments_with_at_most_64_bars_is_refused_CAP_EXCEEDED(tmp_path, monkeypatch):
    # Only the instrument limit breaks: the gate reads the symbol from the id, and each of the four ids names an invented one (two start dates
    # each). The body's symbols differ, because one symbol under two instruments is refused earlier (TICKER_REUSE_COLLISION).
    series = (("SYN:QZXC:" + DAYS[0], "QZXC", 3), ("SYN:QZXD:" + DAYS[0], "QZXD", 3), ("SYN:QZXC:" + DAYS[1], "QZXE", 2),
              ("SYN:QZXD:" + DAYS[1], "QZXF", 2))
    assert all(iid.startswith(LIMITS["id_prefixes"]) and iid.split(":")[1] in LIMITS["invented_symbols"] for iid, _sym, _n in series)
    three = builder_of(tmp_path / "three", *series[:3])
    pin(monkeypatch, three, (3, 8))
    assert I1.admit_any(three()).admission.kind_of_object == KIND                           # without the fourth instrument it is admitted
    builder = builder_of(tmp_path, *series)
    pin(monkeypatch, builder, (4, 10))
    assert refusal(builder()) == ("ALLOWLIST_GUARD_FAILED", ("CAP_EXCEEDED",))


def test_B03_one_id_without_the_SYN_prefix_is_refused_PREFIX_NOT_SYNTHETIC(tmp_path, monkeypatch):
    builder = builder_of(tmp_path, ("SYN:QZXC:" + START, "QZXC", 3), ("ALPACA:QZXD:" + START, "QZXD", 3))
    pin(monkeypatch, builder, (2, 6))
    assert refusal(builder()) == ("ALLOWLIST_GUARD_FAILED", ("PREFIX_NOT_SYNTHETIC",))


def test_B04_a_SYN_id_whose_symbol_is_not_invented_is_refused_SYMBOL_NOT_INVENTED(tmp_path, monkeypatch):
    builder = builder_of(tmp_path, *(("SYN:" + s + ":" + START, s, 3) for s in ("QZXC", "QZXD", "QZXE")))      # 3 instruments: within the cap
    pin(monkeypatch, builder, (3, 9))
    assert refusal(builder()) == ("ALLOWLIST_GUARD_FAILED", ("SYMBOL_NOT_INVENTED",))


def test_B05_a_side_channel_other_than_the_pinned_one_is_refused_SIDE_CHANNEL_MISMATCH(tmp_path, temp_here):
    files = I1.store_bundle_g2_files()
    assert len(list(temp_here.glob("i1_g2_work_*"))) == 1                                   # its scratch folder is the test's
    head = json.loads(files["manifest.json"])
    again = {rel: gzip.compress(gzip.decompress(data), compresslevel=1, mtime=0) for rel, data in files.items() if rel.endswith(".gz")}
    assert set(again) == set(files) - {"manifest.json"} and any(again[rel] != files[rel] for rel in again)
    head["files"] = {rel: hashlib.sha256(data).hexdigest() for rel, data in sorted(again.items())}
    fixture = source_bundle(tmp_path, {**again, "manifest.json": CF.dumps(head)})
    (entry,) = [e for e in SAL.ENTRIES if e["kind_of_object"] == KIND]
    kind, counts, side = I1.describe(fixture)
    assert BU.read_bundle(fixture.root).content_sha256 == entry["fingerprint"]             # the pinned content ...
    assert (kind, counts) == (KIND, (entry["instrument_count"], entry["bar_count"], tuple(entry["session_span"])))
    assert side != entry["side_channel_sha256"]                                            # ... in other files
    assert refusal(fixture) == ("ALLOWLIST_GUARD_FAILED", ("SIDE_CHANNEL_MISMATCH",))
