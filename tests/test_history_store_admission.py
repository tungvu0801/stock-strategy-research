"""
HDR-4c-A: the A-tests of the store-bundle reader inside research_gate/bridge.py (option (d)), its SYNTHETIC admission as HDR_STORE_BUNDLE,
the HDR-4c writer changes (L-1, start_session, HISTORICAL with a licence record and the pinned boundary, the app-index refusal) and route A's
total-return scope (HDR-4c specification chain r2 section 7.3, r3 R3-9, r4 R4-9, r5 R5-1 / R5-9, r6 R6-1 / R6-2 / R6-4 / R6-8). Offline,
synthetic only: G-1 is HDR-4b's golden bundle, G-2 the pinned admission fixture of tests/i1_builders.py, the HISTORICAL bundles come from the
V-tests' invented December-2019 responses.
"""
from __future__ import annotations

import ast
import gzip
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest

import historical_data as HD
import history_store
import i1_builders as I1
import research_gate as RG
import test_history_store_bundle as TB
import test_history_store_vendor_alpaca as TV
from historical_data import acceptance as ACC
from historical_data import validate as HV
from historical_data.provider import _TableProvider
from historical_data.schema import Gap
from history_store import app_index as AI
from history_store import builds as B
from history_store import bundle as BU
from history_store import contract_form as CF
from history_store import factors as F
from research_gate import bridge as BR
from research_gate import licence_evidence as LE
from research_gate import snapshot as SN
from research_gate import synthetic_allowlist as SAL
from test_i1_admission import _child

RGA = __import__("sys").modules["research_gate.admit"]               # the module: the package attribute `admit` is the admit() function
UTC = timezone.utc
ROOT = Path(__file__).resolve().parents[1]
AAA, BBB = "SYN:AAA:2026-01-05", "SYN:BBB:2026-01-05"
SPY = TV.iid("SPY")


def _code(e):
    return e.value.code


def g1_path(tmp_path):
    return TB.g1(tmp_path)[2]["path"]


def g2():
    return I1.pb_store_bundle_g2().root


def copy(src, dst):
    shutil.copytree(src, dst)
    return Path(dst)


def reseal(src, dst, mutate):
    """A copy of the bundle at `src` whose document is mutate(document), re-sealed consistently (shards, their sha256, content_sha256)."""
    b = BU.read_bundle(src)
    doc = json.loads(CF.dumps(b.document))
    mutate(doc)
    head = json.loads((Path(src) / "manifest.json").read_bytes())
    ids = head["instrument_ids"]
    files = BU.shards(doc, ids)
    extra = {k: (Path(src) / k).read_bytes() for k in head["files"] if k not in files}
    dst = Path(dst)
    (dst / "bars").mkdir(parents=True)
    (dst / "gaps").mkdir()
    for rel, data in {**files, **extra}.items():
        (dst / rel).write_bytes(data)
    head["manifest"] = {**doc["manifest"], "content_sha256": CF.content_sha256(doc)}
    head["files"] = {rel: hashlib.sha256(data).hexdigest() for rel, data in sorted({**files, **extra}.items())}
    (dst / "manifest.json").write_bytes(CF.dumps(head))
    return dst


# ============================================================================================================ the HISTORICAL bundles
LICENCE = {"provider": "ALPACA", "evidence_source": {"document": "synthetic test record", "retrieval_date": "2020-01-03", "sha256": "0" * 64},
           "permitted_usage": "personal research (synthetic test record)", "retention_rights": "local", "expiry": "none",
           "commercial_restrictions": "none", "t1_personal_noncommercial": "YES", "t2_non_professional": "YES", "t3_local_storage": "YES",
           "t3b_no_cloud_sync": "YES", "t10_records_permitted": "YES", "personal_research_use": "CONFIRMED",
           "confirmed_by": "owner (synthetic test record)", "confirmed_on": "2020-01-03"}


def licence(tmp_path, name="licence_record.json", **over):
    p = Path(tmp_path) / name
    raw = json.dumps({**LICENCE, **over}, sort_keys=True).encode("utf-8")
    p.write_bytes(raw)
    return p, hashlib.sha256(raw).hexdigest()


def historical(tmp_path, name="h", fetches=None, bover=None, write=True, **wover):
    fetches = fetches if fetches is not None else [TV.page(**TV.GOOD)]
    st, root, bpath, bsha = TV.setup(tmp_path, fetches, name=name, **(bover or {}))
    TV.go(st, root, bpath, bsha)
    b = B.build(st, cutoff=datetime(2020, 1, 4, tzinfo=UTC), calendar=TV.PORT, recorded_at=TV.RUN, boundary=bpath, boundary_sha256=bsha)
    assert b.published, b.validation
    if not write:
        return st, b, bpath, bsha
    lpath, lsha = licence(tmp_path, name=f"{name}-licence.json")
    args = dict(provider="ALPACA", feed="CONSOLIDATED", contract=TB.CONTRACT, calendar=TV.PORT, events_completeness="NONE", recorded_at=TV.RUN,
                kind="HISTORICAL", boundary=bpath, boundary_sha256=bsha, licence_record=lpath, licence_sha256=lsha)
    args.update(wover)
    out = BU.write_bundle(st, b.build_hash, tmp_path / f"{name}-out", **args)
    return st, b, out, bpath, bsha


# ============================================================================================================ A01 - A10 (r2 section 7.3)
def test_A01_G1_read_by_the_reader_re_emits_the_golden_content_sha256(tmp_path):
    p = BR.StoreBundleProvider(g1_path(tmp_path))
    assert HD.canonical.content_sha256(_TableProvider.canonical_document(p)) == TB.G1_CONTENT_SHA256
    m = _TableProvider.manifest(p)
    assert m.content_sha256 == TB.G1_CONTENT_SHA256
    assert m.adapter_version == BR.STORE_BUNDLE_VERSION == history_store.VERSION
    assert RGA.KIND_OF_OBJECT[BR.STORE_BUNDLE_VERSION] == "HDR_STORE_BUNDLE" and BR.STORE_BUNDLE_VERSION in RGA.SOURCE_ADAPTERS
    assert BR.StoreBundleProvider in BR.MDA_PROVIDER_TYPES


def test_A02_G2_validates_without_a_BLOCK_and_is_usable_for_evaluation():
    p = BR.StoreBundleProvider(g2())
    record = HV.validate(p)
    assert record["verdict"] != HD.BLOCK, record["reasons"]
    decision = ACC.decide(record, _TableProvider.manifest(p), instruments=_TableProvider.instruments(p))
    assert decision["usable_for"] == ACC.EVALUATION and "SURVIVORSHIP_BIAS_PRESENT" in [c["flag"] for c in decision["verdict_caps"]]


def test_A03_the_reader_has_exactly_the_snapshot_attributes(tmp_path):
    for root in (g1_path(tmp_path), g2()):
        assert set(vars(BR.StoreBundleProvider(root))) == SN.SNAPSHOT_ATTRS


def _typed_gap_bundle(tmp_path):
    bars = [TB.TC.bar(AAA, s, 10.0 + k) for k, s in enumerate(TB.DAYS[:6])]
    bars[2] = {"instrument_id": AAA, "symbol": "AAA", "session": TB.DAYS[2], "status": "SUSPENDED"}
    bars[4] = {"instrument_id": AAA, "symbol": "AAA", "session": TB.DAYS[4], "status": "UNKNOWN"}
    st = TB.store_of(tmp_path, "tg", TB.archive(tmp_path / "tg-a", [("f1", TB.T_A, TB.body(bars))]))
    b = TB.build(st)
    return TB.write(BU.write_bundle, st, b.build_hash, tmp_path / "tg-out", provider="SYN")["path"]


def test_A04_typed_gaps_are_served_exactly(tmp_path):
    assert BR.StoreBundleProvider(g1_path(tmp_path)).gaps(BBB) == [Gap(BBB, "2026-01-08", "HALT")]
    p = BR.StoreBundleProvider(_typed_gap_bundle(tmp_path))
    assert p.gaps(AAA) == [Gap(AAA, TB.DAYS[2], "SUSPENDED"), Gap(AAA, TB.DAYS[4], "UNKNOWN")]


def test_A05_a_consistently_resealed_count_edit_blocks_and_refuses_and_a_shard_edit_is_unreadable(tmp_path):
    def more(doc):
        doc["manifest"]["instrument_count"] += 1
    bad = reseal(g2(), tmp_path / "count", more)
    p = BR.StoreBundleProvider(bad)
    assert HV.validate(p)["verdict"] == HD.BLOCK
    with pytest.raises(RG.AdmissionRefused) as e:
        RG.admit_from_source(BR.STORE_BUNDLE_VERSION, bad)
    assert _code(e) == "CONTENT_HASH_STALE"
    edited = copy(g2(), tmp_path / "edited")
    shard = edited / "bars" / "00000.jsonl.gz"
    shard.write_bytes(gzip.compress(gzip.decompress(shard.read_bytes()).replace(b"1", b"2", 1), mtime=0))
    with pytest.raises(BU.BundleRefused):
        BR.StoreBundleProvider(edited)
    with pytest.raises(RG.AdmissionRefused) as e:
        RG.admit_from_source(BR.STORE_BUNDLE_VERSION, edited)
    assert _code(e) == "SOURCE_UNREADABLE"


def test_A06_G2_is_admitted_pinned_re_verified_and_a_later_shard_edit_is_detected(tmp_path):
    root = g2()
    ds = RG.admit_from_source(BR.STORE_BUNDLE_VERSION, root)
    adm = ds.admission
    assert (adm.admitted_as, adm.kind_of_object) == ("SYNTHETIC_PINNED", "HDR_STORE_BUNDLE")
    assert adm.fingerprint == adm.content_sha256 == BU.read_bundle(root).content_sha256
    note = [n["bundle_files"] for n in _TableProvider.adapter_notes(BR.StoreBundleProvider(root)) if "bundle_files" in n]
    assert [list(x) for x in adm.source_files] == note[0] and adm.source_files[0][0] == "bars/00000.jsonl.gz"
    assert all("/" not in p or p.split("/")[0] in ("bars", "gaps") for p, _f, _b in adm.source_files)
    assert RG.admit_for_engine(ds) is ds
    RG.verify(ds)
    fields, _ = RGA._guarded(None, lambda: RGA._recompute(ds))
    assert fields["source_files"] == adm.source_files
    shard = Path(root) / "gaps" / "00000.jsonl.gz"
    shard.write_bytes(shard.read_bytes() + b"\x00")
    with pytest.raises(RG.AdmissionRefused) as e:
        RG.verify(ds)
    assert _code(e) == "SOURCE_CHANGED_DURING_RUN"


def test_A07_refusals_each_with_its_code(tmp_path, monkeypatch):
    with pytest.raises(RG.AdmissionRefused) as e:
        RG.admit_from_source(BR.STORE_BUNDLE_VERSION, g1_path(tmp_path))                       # G-1: a typed gap
    assert _code(e) == "SNAPSHOT_ROUNDTRIP_FAILED"
    partial = copy(g2(), tmp_path / ".g2.partial")
    with pytest.raises(RG.AdmissionRefused) as e:
        RG.admit_from_source(BR.STORE_BUNDLE_VERSION, partial)
    assert _code(e) == "SOURCE_UNREADABLE"
    with pytest.raises(RG.AdmissionRefused) as e:
        RG.admit_from_source("history_store_v1", g2())
    assert _code(e) == "NOT_A_REGISTERED_PROVIDER"
    _st, _b, out, _bp, _bs = historical(tmp_path)
    with pytest.raises(RG.AdmissionRefused) as e:
        RG.admit_from_source(BR.STORE_BUNDLE_VERSION, out["path"])
    assert _code(e) == "LICENCE_EVIDENCE_UNDEFINED"
    row = I1.generated_row(I1.pb_store_bundle_g2)
    monkeypatch.setattr(SAL, "ENTRIES", (dict(row, bar_count=row["bar_count"] + 1),))
    with pytest.raises(RG.AdmissionRefused) as e:
        RG.admit_from_source(BR.STORE_BUNDLE_VERSION, g2())
    assert _code(e) == "ALLOWLIST_GUARD_FAILED" and e.value.reasons == ("COUNTS_MISMATCH",)


def test_A08_a_removed_row_is_noted_and_cross_checked_and_start_session_is_the_least_session(tmp_path):
    bars = [TB.TC.bar(AAA, s, 10.0 + k) for k, s in enumerate(TB.DAYS[:5])]
    bars[2] = dict(bars[2], high=1.0, low=2.0)                         # high < low: REMOVED_INVALID, strictly between two valid bars
    late = [TB.TC.bar("SYN:AAB:2026-01-07", s, 30.0) for s in TB.DAYS[2:5]]
    early = [TB.TC.bar("SYN:ZZZ:2026-01-05", s, 40.0) for s in TB.DAYS[:5]]
    st = TB.store_of(tmp_path, "rm", TB.archive(tmp_path / "rm-a", [("f1", TB.T_A, TB.body(bars + late + early))]))
    path = TB.write(BU.write_bundle, st, TB.build(st).build_hash, tmp_path / "rm-out", provider="SYN")["path"]
    doc = BU.read_bundle(path).document
    assert {"instrument_id": AAA, "session": TB.DAYS[2], "reason": "REMOVED_INVALID"} in doc["gaps"]
    assert doc["manifest"]["start_session"] == "2026-01-05"
    p = BR.StoreBundleProvider(path)
    assert {"removed_invalid": [[AAA, TB.DAYS[2]]]} in list(_TableProvider.adapter_notes(p))
    with pytest.raises(RG.AdmissionRefused) as e:
        RG.admit_from_source(BR.STORE_BUNDLE_VERSION, path)
    assert _code(e) == "SYNTHETIC_NOT_PINNED"                           # past the round trip and its removed-row cross-check (step 4)
    stag = [TB.TC.bar("SYN:AAA:2026-01-07", s, 10.0) for s in TB.DAYS[2:5]] + [TB.TC.bar("SYN:BBB:2026-01-05", s, 20.0) for s in TB.DAYS[:5]]
    st2 = TB.store_of(tmp_path, "stag", TB.archive(tmp_path / "stag-a", [("f1", TB.T_A, TB.body(stag))]))
    out = TB.write(BU.write_bundle, st2, TB.build(st2).build_hash, tmp_path / "stag-out", provider="SYN")
    assert BU.read_bundle(out["path"]).document["manifest"]["start_session"] == "2026-01-05"


@pytest.mark.parametrize("writer", TB.WRITERS)
def test_A09_L1_both_writers_refuse_an_instrument_with_no_valid_bar(tmp_path, writer):
    bars = [TB.TC.bar(AAA, s, 10.0) for s in TB.DAYS[:4]] + [dict(TB.TC.bar("SYN:CCC:2026-01-05", TB.DAYS[0], 5.0), high=1.0, low=2.0)]
    st = TB.store_of(tmp_path, "l1", TB.archive(tmp_path / "l1-a", [("f1", TB.T_A, TB.body(bars))]))
    out = TB.write(writer, st, TB.build(st).build_hash, tmp_path / "l1-out", provider="SYN")
    assert out["status"] == "REFUSED" and out["reason"] == "INSTRUMENT_NO_VALID_BAR: SYN:CCC:2026-01-05"
    rows = st.rows("build_outputs")
    assert len(rows) == 1 and rows[0]["status"] == "REFUSED" and rows[0]["reason"] == "INSTRUMENT_NO_VALID_BAR: SYN:CCC:2026-01-05"
    assert not (tmp_path / "l1-out").exists() or not any((tmp_path / "l1-out").iterdir())
    assert "INSTRUMENT_NO_VALID_BAR" in CF.REFUSALS
    with pytest.raises(CF.OutputRefused) as e:
        CF.prepare(st, TB.build(st, hour=13).build_hash, provider="SYN", feed="CONSOLIDATED", contract=TB.CONTRACT, calendar=TB.PORT,
                   events_completeness="COMPLETE", provider_series=None, kind="SYNTHETIC")
    assert str(e.value) == "INSTRUMENT_NO_VALID_BAR: SYN:CCC:2026-01-05"


def test_A10_historical_writing_needs_a_pinned_licence_record_and_states_it(tmp_path):
    st, b, bpath, bsha = historical(tmp_path, write=False)
    args = dict(provider="ALPACA", feed="CONSOLIDATED", contract=TB.CONTRACT, calendar=TV.PORT, events_completeness="NONE", recorded_at=TV.RUN,
                kind="HISTORICAL", boundary=bpath, boundary_sha256=bsha)
    out = BU.write_bundle(st, b.build_hash, tmp_path / "no-lic", **args)
    assert (out["status"], out["reason"]) == ("REFUSED", "LICENCE_RECORD_REQUIRED") and not (tmp_path / "no-lic").exists()
    lpath, lsha = licence(tmp_path)
    out = BU.write_bundle(st, b.build_hash, tmp_path / "lic", **args, licence_record=lpath, licence_sha256=lsha)
    assert out["status"] == "WRITTEN", out
    m = BU.read_bundle(out["path"]).manifest
    assert m["kind"] == "HISTORICAL" and m["licence"] == {"licence_ref": lsha, "personal_research_use": "CONFIRMED", "redistribution": "NONE",
                                                          "licence_file_sha256": lsha, "confirmed_by": "owner (synthetic test record)",
                                                          "confirmed_on": "2020-01-03"}
    assert m["retrieved_at"] == "2020-01-02T23:00:00Z"
    out = BU.write_bundle(st, b.build_hash, tmp_path / "lic-bad", **args, licence_record=lpath, licence_sha256="0" * 64)
    assert (out["status"], out["reason"]) == ("REFUSED", "LICENCE_RECORD_PIN_MISMATCH")


# ============================================================================================================ A11 - A14 (r3 R3-9)
def test_A11_the_historical_writer_re_checks_the_boundary(tmp_path, monkeypatch):
    st, b, bpath, bsha = historical(tmp_path, write=False)
    lpath, lsha = licence(tmp_path)
    args = dict(provider="ALPACA", feed="CONSOLIDATED", contract=TB.CONTRACT, calendar=TV.PORT, events_completeness="NONE", recorded_at=TV.RUN,
                kind="HISTORICAL", licence_record=lpath, licence_sha256=lsha)
    other, osha = TV.write_boundary(tmp_path, tmp_path / "h-root", name="other.json", boundary_id="OTHER")
    out = BU.write_bundle(st, b.build_hash, tmp_path / "o1", boundary=other, boundary_sha256=osha, **args)
    assert (out["status"], out["reason"]) == ("REFUSED", "BOUNDARY_STORE_MISMATCH")
    real = CF.bound_selection

    def with_extra(sym, session):
        def fake(store, build_hash, calendar):
            sel = real(store, build_hash, calendar)
            src = dict(sel.bars[0])
            extra = dict(src, instrument_id=TV.iid(sym), symbol=sym, session=session)
            rec = dict(sel.record, bars=list(sel.record["bars"]) + [{k: extra[k] for k in B.BAR_KEY + B.BAR_VALUES}])
            return B.Selection(sel.build, list(sel.bars) + [extra], sel.events, rec, sel.selection_sha256)
        return fake
    for n, (sym, session, code) in enumerate((("ZZA", "2020-01-02", "BOUNDARY_AFTER_END"), ("ZZC", "2019-12-27", "BOUNDARY_SYMBOL"))):
        monkeypatch.setattr(CF, "bound_selection", with_extra(sym, session))
        out = BU.write_bundle(st, b.build_hash, tmp_path / f"x{n}", boundary=bpath, boundary_sha256=bsha, **args)
        assert (out["status"], out["reason"]) == ("REFUSED", code), out


def test_A12_SPY_is_a_benchmark_with_bars_and_no_membership_and_the_boundary_copy_is_listed(tmp_path):
    _st, _b, out, bpath, _bsha = historical(tmp_path)
    bundle = BU.read_bundle(out["path"])
    doc = bundle.document
    assert SPY in [i["instrument_id"] for i in doc["instruments"]] and any(x["instrument_id"] == SPY for x in doc["bars"])
    assert SPY not in [m["instrument_id"] for m in doc["membership"]] and len(doc["membership"]) == 2
    head = json.loads((Path(out["path"]) / "manifest.json").read_bytes())
    assert (Path(out["path"]) / "boundary.json").read_bytes() == Path(bpath).read_bytes()
    assert head["files"]["boundary.json"] == hashlib.sha256(Path(bpath).read_bytes()).hexdigest()
    assert doc["manifest"]["end_session"] <= TV.LAST
    assert "total_return_scope" not in doc["manifest"]


def test_A13_the_app_index_writer_refuses_historical(tmp_path):
    st, b, bpath, bsha = historical(tmp_path, write=False)
    out = AI.write_app_index(st, b.build_hash, tmp_path / "ix", provider="ALPACA", feed="CONSOLIDATED", contract=TB.CONTRACT, calendar=TV.PORT,
                             events_completeness="NONE", recorded_at=TV.RUN, kind="HISTORICAL")
    assert (out["status"], out["reason"]) == ("REFUSED", "APP_INDEX_HISTORICAL_REFUSED")


@pytest.mark.parametrize("over", [dict(t2_non_professional="NO"), dict(t10_records_permitted="NO"),
                                  dict(personal_research_use="UNKNOWN"), dict(t3b_no_cloud_sync="MAYBE"), dict(confirmed_on=None),
                                  dict(confirmed_by="")])
def test_A14_the_licence_record_is_refused_when_CONFIRMED_disagrees_with_the_typed_answers(tmp_path, over):
    assert CF.LICENCE_REQUIRED_FIELDS == LE.REQUIRED_FIELDS
    p, sha = licence(tmp_path, **over)
    with pytest.raises(CF.OutputRefused) as e:
        CF.load_licence_record(p, sha)
    assert e.value.reason == "LICENCE_RECORD_INCONSISTENT"
    p2, sha2 = licence(tmp_path, name="np.json", personal_research_use="NOT_PERMITTED", t1_personal_noncommercial="NO")
    assert CF.load_licence_record(p2, sha2)["personal_research_use"] == "NOT_PERMITTED"
    p3, sha3 = licence(tmp_path, name="short.json", permitted_usage=None)
    data = json.loads(p3.read_bytes())
    del data["permitted_usage"]
    p3.write_bytes(json.dumps(data, sort_keys=True).encode("utf-8"))
    with pytest.raises(CF.OutputRefused) as e:
        CF.load_licence_record(p3, hashlib.sha256(p3.read_bytes()).hexdigest())
    assert e.value.reason == "LICENCE_RECORD_INCONSISTENT"


# ============================================================================================================ A15 - A18 (r4, r5, r6)
def _function_level_imports(path: Path, names) -> set:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names:
            for n in ast.walk(node):
                if isinstance(n, ast.Import):
                    out |= {a.name for a in n.names}
                elif isinstance(n, ast.ImportFrom):
                    out |= {f"{n.module}.{a.name}" if n.module == "history_store" else n.module for a in n.names}
    return out


A15_CHILD = r'''
import json, sys
from pathlib import Path
ROOT, BUNDLE, WARM = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path[:] = [ROOT if p == "" else p for p in sys.path]
import research_gate
from research_gate import bridge as BR
RGA = sys.modules["research_gate.admit"]
from historical_data import calendar as CAL
before = "history_store" in sys.modules
CAL.reset_caches()
code = None
ds = None
last = None
try:
    if WARM == "skip":
        RGA._guarded(Path(BUNDLE), lambda: BR.StoreBundleProvider(Path(BUNDLE)))
    else:
        ds = research_gate.admit_from_source(BR.STORE_BUNDLE_VERSION, BUNDLE)
        last = research_gate.read_log()[-1][0]
        research_gate.verify(ds)
        research_gate.admit_for_engine(ds)
except research_gate.AdmissionRefused as exc:
    code = exc.code
log = research_gate.read_log()
print(json.dumps({"before": before, "code": code, "last": last,
                  "pyc_write": any("PYC_WRITE" in str(e) for e in log)}))
'''


def test_A15_the_reader_imports_history_store_only_at_function_level_in_the_pre_guard_warm_up(tmp_path):
    tree = ast.parse((ROOT / "research_gate" / "bridge.py").read_text(encoding="utf-8"))
    top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert not any((isinstance(n, ast.Import) and any(a.name.split(".")[0] == "history_store" for a in n.names))
                   or (isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "history_store") for n in top)        # (i)
    report = _child("import json, sys\nsys.path[:] = [sys.argv[1] if p == '' else p for p in sys.path]\nimport research_gate\n"
                    "print(json.dumps({'loaded': 'history_store' in sys.modules}))")
    assert report == {"loaded": False}                                                                                       # (ii)
    bundle = g2()
    for warm, want in (("skip", {"before": False, "code": "FILE_READ_NOT_ALLOWED"}), ("warm", {"before": False, "code": None, "last": "ADMIT_READ",
                                                                                                "pyc_write": False})):
        prefix = tmp_path / f"pyc-{warm}"
        prefix.mkdir()
        rep = _child(A15_CHILD, str(bundle), warm, bytecode=True, extra_env={"PYTHONPYCACHEPREFIX": str(prefix)})
        assert {k: rep[k] for k in want} == want, rep                                                                         # (iii), (iv)
    warm_list = _function_level_imports(ROOT / "research_gate" / "bridge.py", {"warm_store_bundle"})
    used = (_function_level_imports(ROOT / "research_gate" / "bridge.py", {"StoreBundleProvider"})
            | _function_level_imports(ROOT / "research_gate" / "admit.py", {"admit_from_source", "_admit_mda", "_mda_fields", "_recompute", "verify",
                                                                             "_guarded"}))
    assert used and used <= warm_list, (used, warm_list)                                                                     # (v)


def test_A16_the_consumer_checks_the_bundle_offers_items_1_and_2(tmp_path):
    _st, _b, out, bpath, bsha = historical(tmp_path)
    good = BU.read_bundle(out["path"])
    assert BU.boundary_problems(good, bsha, TV.LAST) == []
    edited = copy(out["path"], tmp_path / "e1")
    s = edited / "bars" / "00000.jsonl.gz"
    s.write_bytes(s.read_bytes()[:-1] + bytes([s.read_bytes()[-1] ^ 1]))
    with pytest.raises(BU.BundleRefused):
        BU.read_bundle(edited)                                                                                               # item 1

    def late(doc):
        b0 = dict(doc["bars"][-1], session="2020-01-02")
        doc["bars"].append(b0)
        doc["manifest"]["end_session"] = "2019-12-31"
    resealed = BU.read_bundle(reseal(out["path"], tmp_path / "e2", late))
    assert BU.boundary_problems(resealed, bsha, TV.LAST) == ["LATEST_BAR_AFTER_BOUNDARY"]                                    # item 2
    assert BU.boundary_problems(good, "0" * 64, TV.LAST) == ["BOUNDARY_COPY_MISMATCH"]


def _spy_records(*events):
    return [TV.page(**TV.GOOD), TV.records(events=list(events))]


DIVS = (TV.spy_event("CASH_DIVIDEND", "2019-12-24", "D1", cash_amount=2.0, pay_session="2019-12-30"),
        TV.spy_event("SPLIT", "2019-12-27", "S1", ratio=2.0),
        TV.spy_event("CASH_DIVIDEND", "2019-12-31", "D2", cash_amount=1.5, pay_session="2019-12-31"))


def test_A17_route_A_declares_TOTAL_RETURN_for_the_scoped_benchmark_only(tmp_path):
    _st, _b, out, _bp, bsha = historical(tmp_path, fetches=_spy_records(*DIVS), events_complete_for=("SPY",))
    bundle = BU.read_bundle(out["path"])
    m, doc = bundle.document["manifest"], bundle.document
    assert "TOTAL_RETURN" in m["price_views_available"] and "SPLIT_ADJUSTED" not in m["price_views_available"]
    assert "total_return_scope" not in m
    scope = json.loads((Path(out["path"]) / "total_return_scope.json").read_bytes())
    assert scope == {"boundary_sha256": bsha, "scope": [SPY]}
    head = json.loads((Path(out["path"]) / "manifest.json").read_bytes())
    assert "total_return_scope.json" in head["files"]
    for x in doc["bars"]:
        if x["instrument_id"] == SPY:
            assert isinstance(x["total_return_factor"], float)
        else:
            assert x["total_return_factor"] == {"status": "UNAVAILABLE", "reason": "DISTRIBUTIONS_NOT_IN_SCOPE"}
    assert SPY not in [r["instrument_id"] for r in doc["membership"]]
    p = BR.StoreBundleProvider(out["path"])
    assert {"total_return_scope": [SPY]} in list(_TableProvider.adapter_notes(p))
    _s2, _b2, out2, _bp2, _bs2 = historical(tmp_path, name="noscope", fetches=[TV.page(**TV.GOOD)], bover={"records": None})
    assert "TOTAL_RETURN" not in BU.read_bundle(out2["path"]).document["manifest"]["price_views_available"]
    assert not (Path(out2["path"]) / "total_return_scope.json").exists()


def test_A18_the_benchmark_factor_steps_exactly_at_each_ex_date_and_a_wrong_step_is_refused(tmp_path, monkeypatch):
    _st, _b, out, _bp, _bs = historical(tmp_path, fetches=_spy_records(*DIVS), events_complete_for=("SPY",))
    spy = [x for x in BU.read_bundle(out["path"]).document["bars"] if x["instrument_id"] == SPY]
    tr = {x["session"]: x["total_return_factor"] for x in spy}
    close = {x["session"]: x["raw_close"] for x in spy}
    ratio = {s: tr[p] / tr[s] for p, s in zip(TV.SESSIONS, TV.SESSIONS[1:])}
    assert ratio["2019-12-24"] == pytest.approx(close["2019-12-23"] / (close["2019-12-23"] - 2.0), rel=1e-12)
    assert ratio["2019-12-27"] == pytest.approx(2.0, rel=1e-12)
    assert ratio["2019-12-31"] == pytest.approx(close["2019-12-30"] / (close["2019-12-30"] - 1.5), rel=1e-12)
    assert all(ratio[s] == pytest.approx(1.0, rel=1e-12) for s in ("2019-12-26", "2019-12-30"))
    real = F.compute
    for n, damage in enumerate((lambda k, v: (v[0], v[1] * 1.01) if k[1] == "2019-12-23" else v,            # a wrong amount
                                lambda k, v: (v[0], v[1] * (1.0 if k[1] != "2019-12-24" else 1.0 / ratio["2019-12-24"])))):  # the step moved a session
        monkeypatch.setattr(CF.F, "compute", lambda *a, **kw: {k: (damage(k, v) if k[0] == SPY else v) for k, v in real(*a, **kw).items()})
        st, b, bpath, bsha = historical(tmp_path, name=f"dmg{n}", fetches=_spy_records(*DIVS), write=False)
        lpath, lsha = licence(tmp_path, name=f"dmg{n}-l.json")
        out = BU.write_bundle(st, b.build_hash, tmp_path / f"dmg{n}-out", provider="ALPACA", feed="CONSOLIDATED", contract=TB.CONTRACT,
                              calendar=TV.PORT, events_completeness="NONE", recorded_at=TV.RUN, kind="HISTORICAL", boundary=bpath,
                              boundary_sha256=bsha, licence_record=lpath, licence_sha256=lsha, events_complete_for=("SPY",))
        assert (out["status"], out["reason"]) == ("REFUSED", "BENCHMARK_FACTOR_STEP_MISMATCH"), out
        monkeypatch.setattr(CF.F, "compute", real)


def test_A18b_record_and_pay_dates_after_the_boundary_are_UNAVAILABLE_in_the_bundle_with_their_findings(tmp_path):
    div = TV.spy_event("CASH_DIVIDEND", "2019-12-27", "D9", cash_amount=1.0, record_session="2020-01-02", pay_session="2020-01-03")
    _st, _b, out, _bp, _bs = historical(tmp_path, fetches=_spy_records(div))
    (ev,) = BU.read_bundle(out["path"]).document["events"]
    assert ev["pay_session"] == ev["record_session"] == {"status": "UNAVAILABLE", "reason": "AFTER_BOUNDARY"}
    codes = sorted({(f["code"], f["instrument_id"]) for f in out["findings"]} & {("PAY_DATE_UNKNOWN", SPY), ("RECORD_DATE_AFTER_BOUNDARY", SPY)})
    assert codes == [("PAY_DATE_UNKNOWN", SPY), ("RECORD_DATE_AFTER_BOUNDARY", SPY)]


# ============================================================================================================ A19 - A22 (Train 3 review F-1, F-2)
def _records_object(symbols=("SPY",), **over):
    return {"endpoint": TV.RECORDS_ENDPOINT, "query_template": TV.RECORDS_TEMPLATE, "symbols": list(symbols), "first_session": TV.FIRST,
            "last_session": TV.LAST, **over}


TWO = {"universe_symbols": ["ZZA"], "benchmark_symbols": ["ZZB", "SPY"], "records": _records_object(("ZZB", "SPY"))}       # two benchmarks
ONE_LETTER = {"benchmark_symbols": ["Q"], "records": _records_object(("Q",))}             # the text "Q" holds the same items as the list ["Q"]
ONE_LETTER_PAGE = TV.page(ep=TV.endpoint(symbols="ZZA,ZZB,Q"), ZZA=TV.GOOD["ZZA"], ZZB=TV.GOOD["ZZB"], Q=TV.GOOD["SPY"])
NO_SPY_PAGE = TV.page(ZZA=TV.GOOD["ZZA"], ZZB=TV.GOOD["ZZB"])


@pytest.mark.parametrize("records_ingested, completeness, bover", [(False, "NONE", {}), (True, "NONE", {}), (False, "COMPLETE", {}),
                                                                   (False, "COMPLETE", {"records": None})],
                         ids=["bars_only", "records_ingested", "complete", "complete_without_a_records_object"])
def test_A19_without_a_statement_the_bundle_is_written_without_any_total_return(tmp_path, records_ingested, completeness, bover):
    fetches = _spy_records(*DIVS) if records_ingested else None
    _st, _b, out, _bp, _bs = historical(tmp_path, fetches=fetches, bover=bover, events_completeness=completeness)
    assert out["status"] == "WRITTEN", out
    bundle = BU.read_bundle(out["path"])
    assert "TOTAL_RETURN" not in bundle.document["manifest"]["price_views_available"]
    assert set(bundle.extras) == {"boundary.json"} and not (Path(out["path"]) / "total_return_scope.json").exists()
    bars = bundle.document["bars"]
    assert {x["instrument_id"] for x in bars} == {TV.iid("ZZA"), TV.iid("ZZB"), SPY}
    assert all(x["total_return_factor"]["status"] == "UNAVAILABLE" for x in bars if not isinstance(x["total_return_factor"], float))
    assert not [x for x in bars if isinstance(x["total_return_factor"], float)]


@pytest.mark.parametrize("bover, fetch, stated", [
    (TWO, None, ("SPY",)),
    ({}, None, ("SPY", "ZZA")),
    ({"records": None}, None, ("SPY",)),
    ({"records": _records_object(("ZZA",))}, None, ("SPY",)),
    ({"records": _records_object(last_session="2019-12-30")}, None, ("SPY",)),
    (ONE_LETTER, ONE_LETTER_PAGE, "Q"),
    ({}, None, ("SPY", "SPY")),
], ids=["a_benchmark_missing", "not_a_benchmark", "no_records_object", "records_without_the_benchmark", "shorter_records_window", "plain_text",
        "named_twice"])
def test_A20_a_statement_that_does_not_fit_the_boundary_is_refused_and_nothing_is_written(tmp_path, bover, fetch, stated):
    st, _b, out, _bp, _bs = historical(tmp_path, fetches=[fetch] if fetch else None, bover=bover, events_complete_for=stated)
    assert (out["status"], out["reason"], out["path"]) == ("REFUSED", "TOTAL_RETURN_SCOPE_INVALID", None), out
    assert not (tmp_path / "h-out").exists()
    assert [(r["status"], r["reason"]) for r in st.rows("build_outputs")] == [("REFUSED", "TOTAL_RETURN_SCOPE_INVALID")]


def test_A21_a_stated_benchmark_without_a_written_bar_is_refused(tmp_path):
    _st, _b, out, _bp, bsha = historical(tmp_path, name="both", bover=TWO, events_complete_for=["SPY", "ZZB"])         # the control: both have bars
    assert out["status"] == "WRITTEN", out
    scope = json.loads((Path(out["path"]) / "total_return_scope.json").read_bytes())
    assert scope == {"boundary_sha256": bsha, "scope": [SPY, TV.iid("ZZB")]}
    for name, bover, stated in (("two", TWO, ("ZZB", "SPY")), ("only", {}, ("SPY",))):
        _st, _b, out, _bp, _bs = historical(tmp_path, name=name, fetches=[NO_SPY_PAGE], bover=bover, events_complete_for=stated)
        assert (out["status"], out["reason"], out["path"]) == ("REFUSED", "TOTAL_RETURN_SCOPE_INVALID", None), (name, out)
        assert not (tmp_path / f"{name}-out").exists()


def test_A22_a_statement_with_kind_SYNTHETIC_is_a_ValueError(tmp_path):
    st, b, _bp, _bs = historical(tmp_path, write=False)
    with pytest.raises(ValueError) as e:
        BU.write_bundle(st, b.build_hash, tmp_path / "syn-out", provider="ALPACA", feed="CONSOLIDATED", contract=TB.CONTRACT, calendar=TV.PORT,
                        events_completeness="NONE", recorded_at=TV.RUN, events_complete_for=("SPY",))
    assert not isinstance(e.value, CF.OutputRefused) and "events_complete_for" in str(e.value)
    assert not (tmp_path / "syn-out").exists() and not st.rows("build_outputs")
