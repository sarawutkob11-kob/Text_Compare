"""X-Freeze QA: end to end (real files in tmp_path, real compare_with_row_stats) against the module as it was
before X-Freeze, pinned to commit 137c562 (read with git show, so it stays the reference after X-Freeze is
committed). Synthetic data only."""
import importlib.util
import random
import threading
from pathlib import Path

import pytest

import text_compare_tool_new as m
from test_freeze_plan import FakeApp

REFERENCE_COMMIT = "137c562"  # last commit before X-Freeze; do not move to HEAD


@pytest.fixture(scope="module")
def before(tmp_path_factory):
    """The module as committed at REFERENCE_COMMIT (before X-Freeze)."""
    import subprocess
    src = subprocess.run(["git", "show", REFERENCE_COMMIT + ":text_compare_tool_new.py"], capture_output=True,
                         cwd=str(Path(__file__).parent), check=True).stdout
    f = tmp_path_factory.mktemp("ref") / "tc_ref.py"
    f.write_bytes(src)
    spec = importlib.util.spec_from_file_location("text_compare_ref_freeze_qa", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write_pair(tmp_path, seed, rows=60, cols=8, ragged=False, tag="x", delim=","):
    rnd = random.Random(seed)
    hdr = delim.join(f"H{c}" for c in range(cols))
    vals = ["a", "A ", " b", "B", "c d", "7", "", "q"]
    a = [hdr]
    for r in range(rows):
        n = cols + (rnd.randint(-2, 2) if ragged else 0)
        a.append(delim.join(rnd.choice(vals) + (str(r) if rnd.random() < .3 else "") for _ in range(max(n, 1))))
    b = []
    for line in a[1:]:
        x = rnd.random()
        if x < .15:
            continue
        if x < .5:
            line = delim.join(c + rnd.choice(["", "x", " ", "A"]) for c in line.split(delim))
        b.append(line)
    b = [hdr] + b + a[1:6][::-1]
    pa, pb = tmp_path / f"{tag}_a.csv", tmp_path / f"{tag}_b.csv"
    pa.write_text("\n".join(a) + "\n", encoding="utf-8")
    pb.write_text("\n".join(b) + "\n", encoding="utf-8")
    return str(pa), str(pb)


def opts(mod, pa, pb, ws=False, case=False, delim=",", **kw):
    o = {"old_path": pa, "new_path": pb, "col_delim": delim, "ignore_ws": ws, "ignore_case": case,
         "filter_on": False, "filters": [], "sort_on": False, "enc_mode": "auto", "context": 3,
         "sort_mode": "column", "sort_order": "asc", "sort_col": 1, "sort_delim": ","}
    o.update(kw)
    return o


def run(mod, o, tmp=None):
    try:
        return mod.compare_with_row_stats(dict(o), threading.Event())
    except TypeError:
        raise


def rows_of(mod, res, plans):
    kw = {"plans": plans} if plans is not None else {}
    return list(mod.iter_column_diff_rows(res["A"], res["B"], res["ops"], res["opts"]["col_delim"],
                                          res["norm"], with_segs=True, **kw))


def table(res):
    app = FakeApp()
    m.TextComparisonApp._fill_diff_tree(app, res)
    return app.diff_tree.rows, app.diff_count_var.v, app.header_note_var.v


def old_table(before, res_old):
    app = FakeApp()
    before.TextComparisonApp._fill_diff_tree(app, res_old)
    return app.diff_tree.rows, app.diff_count_var.v, app.header_note_var.v


@pytest.mark.parametrize("ws,case", [(False, False), (True, False), (False, True), (True, True)])
@pytest.mark.parametrize("ragged", [False, True])
@pytest.mark.parametrize("seed", [11, 12, 13])
def test_e2e_table_stats_export_rows_match_old_code(before, tmp_path, ws, case, ragged, seed):
    pa, pb = write_pair(tmp_path, seed, ragged=ragged)
    o = opts(m, pa, pb, ws, case)
    new_res, old_res = run(m, o), run(before, o)
    assert new_res["stats"] == old_res["stats"]
    assert new_res["align_plans"]
    assert table(new_res) == old_table(before, old_res)
    # export / character-change rows (callers without plans) and with plans are identical to the old rows
    assert rows_of(m, new_res, None) == rows_of(before, old_res, None) == rows_of(m, new_res, new_res["align_plans"])
    assert list(m.iter_diff_rows(new_res["A"], new_res["B"], new_res["ops"], ",", new_res["norm"])) == \
        list(before.iter_diff_rows(old_res["A"], old_res["B"], old_res["ops"], ",", old_res["norm"]))
    assert m.char_statistics_text(new_res) == before.char_statistics_text(old_res)


def test_non_column_path_unchanged(before, tmp_path):
    pa, pb = write_pair(tmp_path, 3)
    o = opts(m, pa, pb, col_delim=None)
    new_res, old_res = run(m, o), run(before, o)
    assert "align_plans" not in new_res
    assert new_res["stats"] == old_res["stats"]
    assert list(m.iter_diff_rows(new_res["A"], new_res["B"], new_res["ops"], None, new_res["norm"])) == \
        list(before.iter_diff_rows(old_res["A"], old_res["B"], old_res["ops"], None, old_res["norm"]))


def test_option_change_between_compares_gets_own_plans(before, tmp_path):
    pa, pb = write_pair(tmp_path, 21)
    pa2, pb2 = write_pair(tmp_path, 22, rows=90, cols=5, tag="y", delim=";")
    seq = [opts(m, pa, pb), opts(m, pa, pb, ws=True, case=True), opts(m, pa2, pb2, delim=";"),
           opts(m, pa, pb, sort_on=True, sort_order="desc")]
    results = [run(m, o) for o in seq]
    # the first result is rendered after later ones were computed: its plans must still be its own
    for o, r in zip(seq, results):
        assert table(r) == old_table(before, run(before, o))
    keys = [set(r["align_plans"]) for r in results]
    assert keys[0] != keys[2]


def test_foreign_plans_are_not_validated_but_do_not_crash(tmp_path):
    """Documents the contract: plans of another comparison are not validated (they are never mixed in the app,
    res is built and read as one unit). Checks only that misuse does not raise; the rows are not specified."""
    pa, pb = write_pair(tmp_path, 31)
    pa2, pb2 = write_pair(tmp_path, 32, rows=90, cols=5, tag="z")
    r1, r2 = run(m, opts(m, pa, pb)), run(m, opts(m, pa2, pb2))
    rows = rows_of(m, r2, r1["align_plans"])  # must not raise
    assert isinstance(rows, list) and rows


def test_align_max_cells_block_plan_is_none_and_matches_old(before, tmp_path, monkeypatch):
    pa, pb = write_pair(tmp_path, 41)
    o = opts(m, pa, pb)
    old_res = run(before, o)
    monkeypatch.setattr(m, "ALIGN_MAX_CELLS", 4)
    monkeypatch.setattr(before, "ALIGN_MAX_CELLS", 4)
    old_res = run(before, o)
    new_res = run(m, o)
    assert any(p is None for p in new_res["align_plans"].values())
    assert new_res["stats"] == old_res["stats"]
    assert table(new_res) == old_table(before, old_res)


def test_cancel_mid_displayed_stats_raises_cancelled_and_stops_early(tmp_path):
    """Cancel during displayed_stats raises Cancelled (so compare_with_row_stats returns no res, and the
    half-built align_plans on it is dropped with it) and stops soon after, not after every block."""
    pa, pb = write_pair(tmp_path, 51, rows=200)
    o = opts(m, pa, pb)
    ev = threading.Event()
    real = m._align_block
    n = [0]

    def spy(*a, **k):
        n[0] += 1
        if n[0] == 3:
            ev.set()
        return real(*a, **k)

    m._align_block = spy
    try:
        with pytest.raises(m.Cancelled):
            m.compare_with_row_stats(dict(o), ev)
    finally:
        m._align_block = real
    assert n[0] <= 4  # stopped right after the cancel, not after aligning every block
