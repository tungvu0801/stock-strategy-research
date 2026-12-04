"""
HDR-4b: the observation tables that resolve HDR-4a's L-1 and L-2, and the anchored-archive check that resolves its L-3 (HDR's specification r3
sections 2.4 and 4.3). Offline, on synthetic fixtures under pytest's tmp_path, with HDR-4a's FixtureCalendar.
  TOBS1-4  order independence over observations (L-1), the duplicate key across instants (L-2), a tie at the latest instant, one fetch_id at
           two instants (N-L2)
  OB01-05  idempotence, content-addressing, the provenance rule, append-only over ALL_TABLES, a version 1 store refused
  A05      an anchored archive without a manifest, with an empty one, or with an unnamed day-folder body is refused (L-3); M-2's file_sha256
"""
import hashlib
import itertools
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

import test_history_store_core as TC
from history_store import archive as A
from history_store import builds as B
from history_store import contract_form as CF
from history_store import ingest as I
from history_store import store as S

UTC = timezone.utc
K = "SYN:OBS"
T1, T2, T3, T4 = (datetime(2026, 1, d, 22, 0, tzinfo=UTC) for d in (5, 6, 7, 8))
X, Y = 10.0, 11.0
US = timedelta(microseconds=1)


def one(tmp_path, name, t, close, fid=None, session="2026-01-05", anchor=None):
    return TC.write_archive(tmp_path / name, [(fid or f"f{name}", t, TC.body([TC.bar(K, session, close)]))], anchors=((anchor or f"DS-{name}", "a"),))


def closes(b):
    return [c for _s, c in TC.bars_of(b, K)]


# ============================================================================================================ TOBS1-TOBS4
def test_TOBS1_order_independence_every_permutation_of_observations_gives_the_same_build_at_every_T(tmp_path):
    scenarios = {"two": [(T1, X), (T3, X)], "three": [(T1, X), (T2, Y), (T3, X)], "four": [(T1, X), (T2, Y), (T3, X), (T4, Y)]}
    cutoffs = [T1 - US, T1, T2 - US, T2, T3, T4, T4 + timedelta(days=1)]
    expect = {"two": [[], [X], [X], [X], [X], [X], [X]], "three": [[], [X], [X], [Y], [X], [X], [X]], "four": [[], [X], [X], [Y], [X], [Y], [Y]]}
    for name, obs in scenarios.items():
        roots = [one(tmp_path, f"{name}{i}", t, c) for i, (t, c) in enumerate(obs)]
        results = {}
        for perm in itertools.permutations(range(len(obs))):
            st = TC.new_store(tmp_path, f"{name}-{''.join(map(str, perm))}")
            for j, i in enumerate(perm):
                TC.ingest(st, roots[i], hour=j)
            builds = [TC.build(st, cutoff=c, hour=k) for k, c in enumerate(cutoffs)]
            results[perm] = tuple(b.build_hash for b in builds)
            assert [closes(b) for b in builds] == expect[name], (name, perm)
            assert len(st.rows("bar_observations")) == len(obs) and len(st.rows("bars")) == len({c for _, c in obs}), (name, perm)
        assert len(set(results.values())) == 1, name                                     # the build is the same at every T, in every order


def test_TOBS2_two_contents_at_T_A_are_a_duplicate_key_until_a_later_observation_in_either_order(tmp_path):
    qa = TC.write_archive(tmp_path / "qa", [("q1", TC.T_A, TC.body([TC.bar(K, "2026-01-05", 10.0)])),
                                            ("q2", TC.T_A, TC.body([TC.bar(K, "2026-01-05", 11.0)]))], anchors=(("DS-QA", "a"),))
    qb = TC.write_archive(tmp_path / "qb", [("q3", TC.T_B, TC.body([TC.bar(K, "2026-01-05", 12.0)]))], anchors=(("DS-QB", "b"),))
    for name, order in (("ab", (qa, qb)), ("ba", (qb, qa))):
        st = TC.new_store(tmp_path, name)
        for i, root in enumerate(order):
            TC.ingest(st, root, hour=i)
        for k, t in enumerate((TC.T_A, TC.T_MID, TC.T_B - US)):
            b = TC.build(st, cutoff=t, hour=k)
            assert b.status == B.REFUSED and [r["code"] for r in b.validation["reasons"]] == ["DUPLICATE_KEY"], (name, t)
        for k, t in enumerate((TC.T_B, TC.T_END)):
            b = TC.build(st, cutoff=t, hour=10 + k)
            assert b.published and closes(b) == [12.0], (name, t)


def test_TOBS3_two_contents_at_the_latest_instant_stay_a_duplicate_key_whatever_the_fetch_ids(tmp_path):
    for name, (c1, c2) in (("lo", (10.0, 11.0)), ("hi", (11.0, 10.0))):
        st = TC.new_store(tmp_path, name)
        TC.ingest(st, TC.write_archive(tmp_path / f"tie-{name}", [("a1", TC.T_A, TC.body([TC.bar(K, "2026-01-05", c1)])),
                                                                 ("z9", TC.T_A, TC.body([TC.bar(K, "2026-01-05", c2)]))]))
        b = TC.build(st)
        assert b.status == B.REFUSED and [(r["code"], r["instrument_id"]) for r in b.validation["reasons"]] == [("DUPLICATE_KEY", K)], name


def test_TOBS4_one_fetch_id_with_the_same_bytes_in_two_archives_at_two_times_of_one_day_keeps_both_observations(tmp_path):
    early, late = datetime(2026, 1, 9, 21, 30, tzinfo=UTC), datetime(2026, 1, 9, 23, 30, tzinfo=UTC)
    same = TC.body([TC.bar(K, "2026-01-05", X), TC.bar(K, "2026-01-06", Y)])
    r1 = TC.write_archive(tmp_path / "r1", [("fr", early, same)], anchors=(("DS-R1", "a"),))
    r2 = TC.write_archive(tmp_path / "r2", [("fr", late, same)], anchors=(("DS-R2", "b"),))
    assert (r1 / "2026-01-09" / "fr.json.gz").read_bytes() == (r2 / "2026-01-09" / "fr.json.gz").read_bytes()
    results = {}
    for name, order in (("12", (r1, r2)), ("21", (r2, r1))):
        st = TC.new_store(tmp_path, f"obs4-{name}")
        for i, root in enumerate(order):
            TC.ingest(st, root, hour=i)
        assert len(st.rows("bar_observations")) == 4 and len(st.rows("bars")) == 2
        between, after = TC.build(st, cutoff=datetime(2026, 1, 9, 22, 30, tzinfo=UTC)), TC.build(st, cutoff=TC.T_END, hour=13)
        results[name] = (between.build_hash, between.selection_sha256, after.build_hash, after.selection_sha256)
        assert between.content_sha256 == after.content_sha256 and between.selection_sha256 != after.selection_sha256
        sel, _dups = B.select(st.rows("bar_observations"), B.BAR_KEY, "2026-01-20T00:00:00.000000Z")
        assert {o["retrieved_at"] for _k, _sha, o in sel} == {"2026-01-09T23:30:00.000000Z"}
    assert results["12"] == results["21"]


# ============================================================================================================ OB01-OB05
def test_OB01_idempotence_re_ingesting_an_archive_adds_no_observation(tmp_path):
    root = TC.archive_a(tmp_path)
    st = TC.new_store(tmp_path)
    first = TC.ingest(st, root)
    before = {t: len(st.rows(t)) for t in S.ALL_TABLES}
    second = TC.ingest(st, root, hour=1)
    assert first["observations_inserted"] == 11 and second["observations_inserted"] == 0
    assert {t: len(st.rows(t)) for t in S.ALL_TABLES} == {**before, "ingest_runs": before["ingest_runs"] + 1}
    assert TC.build(st).build_hash == TC.build(st, hour=13).build_hash


def test_OB02_content_addressing_X_Y_X_gives_two_content_rows_and_three_observations(tmp_path):
    st = TC.new_store(tmp_path)
    for i, (t, c) in enumerate(((T1, X), (T2, Y), (T3, X))):
        counts = TC.ingest(st, one(tmp_path, f"xyx{i}", t, c), hour=i)
        assert (counts["bars_inserted"], counts["bars_revised"], counts["bars_duplicate"]) == [(1, 0, 0), (0, 1, 0), (0, 0, 1)][i]
    content = st.rows("bars")
    assert [(r["revision"], r["close"], r["flag"]) for r in content] == [(0, X, None), (1, Y, I.REVISED_BAR)]
    assert content[1]["supersedes"] == content[0]["bar_id"]
    assert [(o["retrieved_at"][:10], o["content_sha256"]) for o in st.rows("bar_observations")] == [
        ("2026-01-05", content[0]["content_sha256"]), ("2026-01-06", content[1]["content_sha256"]), ("2026-01-07", content[0]["content_sha256"])]


def test_OB03_provenance_is_the_least_fetch_file_and_row_at_the_selected_instant_in_either_order(tmp_path):
    pa = one(tmp_path, "pa", TC.T_A, X, fid="pa")
    pb = one(tmp_path, "pb", TC.T_A, X, fid="pb")
    early = one(tmp_path, "p0", T1, X, fid="p0")                                          # an earlier instant: never the provenance at T
    for name, order in (("ab", (pa, pb, early)), ("ba", (early, pb, pa))):
        st = TC.new_store(tmp_path, f"prov-{name}")
        for i, root in enumerate(order):
            TC.ingest(st, root, hour=i)
        sel, dups = B.select(st.rows("bar_observations"), B.BAR_KEY, "2026-01-20T00:00:00.000000Z")
        assert dups == [] and [(o["fetch_id"], o["row_index"], o["retrieved_at"]) for _k, _s, o in sel] == [("pa", 0, "2026-01-09T22:00:00.000000Z")]
        b = TC.build(st)
        assert b.published and b.selection_sha256 == TC.build(st, hour=13).selection_sha256


def test_OB04_append_only_on_every_table_of_ALL_TABLES(tmp_path):
    st = TC.new_store(tmp_path)
    TC.ingest(st, TC.archive_a(tmp_path))
    b = TC.build(st)
    CF.record_output(st, kind="BUNDLE", build_hash=b.build_hash, build_seq=1, provider="SYN", feed="SIP", status="REFUSED",
                     reason="FEED_NOT_CONTRACT_FORM", content_sha256=None, file_sha256=None, name=None, findings=[], recorded_at="2026-02-03T00:00:00.000000Z")
    assert set(S.ALL_TABLES) == set(S.TABLES) | {"bar_observations", "event_observations", "build_selections", "build_outputs"} and len(S.TABLES) == 7
    before = {t: st.rows(t) for t in S.ALL_TABLES}
    for t in S.ALL_TABLES:
        assert before[t], t
        pk = S.PRIMARY_KEYS[t]
        for sql in (f"UPDATE {t} SET {pk} = {pk}", f"DELETE FROM {t}"):
            with pytest.raises(sqlite3.DatabaseError, match="append-only"):
                st.connection.execute(sql)
        row = before[t][0]
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            st.connection.execute(f"INSERT OR REPLACE INTO {t} ({', '.join(row)}) VALUES ({', '.join('?' for _ in row)})", list(row.values()))
    assert {t: st.rows(t) for t in S.ALL_TABLES} == before


def test_OB05_a_version_1_store_is_refused_from_its_header_before_any_write(tmp_path):
    path = tmp_path / "v1.sqlite"
    con = sqlite3.connect(path)
    con.execute(f"PRAGMA application_id = {S.APPLICATION_ID}")
    con.execute("PRAGMA user_version = 1")
    con.execute("CREATE TABLE bars (x)")
    con.commit()
    con.close()
    raw = path.read_bytes()
    with pytest.raises(S.StoreRefused, match="schema version 1"):
        S.Store(path)
    assert path.read_bytes() == raw and sorted(p.name for p in tmp_path.iterdir()) == ["v1.sqlite"]
    with S.Store(tmp_path / "v2.sqlite") as fresh:
        assert fresh.connection.execute("PRAGMA user_version").fetchone()[0] == S.SCHEMA_VERSION == 2


# ============================================================================================================ A05
def test_A05_an_anchored_archive_without_a_manifest_with_an_empty_one_or_with_an_unnamed_body_is_refused(tmp_path):
    root = TC.archive_a(tmp_path)
    snap = A.read_archive(root)
    assert [f.file_sha256 for f in snap.fetches] == [hashlib.sha256((root / f.path).read_bytes()).hexdigest() for f in snap.fetches]   # M-2
    import shutil
    cases = {name: shutil.copytree(root, tmp_path / name) for name in ("no_manifest", "empty_manifest", "unnamed_body")}
    (cases["no_manifest"] / "manifest.jsonl").unlink()
    (cases["empty_manifest"] / "manifest.jsonl").write_bytes(b"\n")
    (cases["unnamed_body"] / "2026-01-09" / "extra.json.gz").write_bytes((root / snap.fetches[0].path).read_bytes())
    for name, match in (("no_manifest", "no manifest.jsonl"), ("empty_manifest", "no manifest line"), ("unnamed_body", "no manifest line names")):
        with pytest.raises(A.ArchiveRefused, match=match) as refused:
            A.read_archive(cases[name])
        assert refused.value.code == "ARCHIVE_INTEGRITY", name
    (tmp_path / "not-a-day" / "x").mkdir(parents=True)
    other = shutil.copytree(root, tmp_path / "other_folder")
    (other / "notes").mkdir()
    (other / "notes" / "x.json.gz").write_bytes(b"")                                          # outside a YYYY-MM-DD folder: not a body
    assert len(A.read_archive(other).fetches) == 2
