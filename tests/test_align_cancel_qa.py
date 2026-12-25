"""QA for X-Align: Excel export cancel, folder compare cancel, equality with the pre-change code, stale results."""
import importlib.util
import random
import threading
import time
import zipfile
from pathlib import Path

import pytest

import text_compare_tool_new as m
from test_align_cancel import wide_block, random_lines, result, options

GOLDEN = Path(__file__).parent / "golden" / "options_before" / "text_compare_tool_new.py"


@pytest.fixture(scope="module")
def before():
    spec = importlib.util.spec_from_file_location("text_compare_before_align_qa", GOLDEN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def pump(app, limit=30):
    end = time.perf_counter() + limit
    while time.perf_counter() < end:
        app.root.update()
        if not app._busy and app._q.empty():
            return
        time.sleep(0.01)
    raise AssertionError("did not finish")


def write_wide(d, name_old="old.csv", name_new="new.csv"):
    for name, lines in zip((name_old, name_new), wide_block()):
        (d / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_item1_excel_export_cancel_reaches_cancel_cancel_line(app, dialogs, tmp_path, monkeypatch):
    """Cancel during a real Excel export of a wide column block: stops promptly, no xlsx, no tmp left."""
    write_wide(tmp_path)
    o = {"old_path": str(tmp_path / "old.csv"), "new_path": str(tmp_path / "new.csv")}
    app.old_file_path.set(o["old_path"])
    app.new_file_path.set(o["new_path"])
    app.detect_columns.set(True)
    app.column_delimiter.set("|")
    app._start_comparison()
    pump(app, 60)
    assert app.result is not None
    out = tmp_path / "out.xlsx"
    dialogs["returns"]["asksaveasfilename"] = str(out)
    seen, real = threading.Event(), m._align_block

    def spy(*args):
        # the export passes the cancel event as the 5th argument: it must be the real event, not None
        assert args[4] is not None
        seen.set()
        return real(*args)

    monkeypatch.setattr(m, "_align_block", spy)
    app._export_excel()
    assert seen.wait(20)
    time.sleep(0.1)
    app._cancel_task()
    t0 = time.perf_counter()
    pump(app, 10)
    assert time.perf_counter() - t0 < 1
    assert not out.exists()
    assert [p.name for p in tmp_path.iterdir() if p.suffix not in (".csv",)] == []
    assert dialogs["showerror"] == []
    # export again without cancel still works
    monkeypatch.setattr(m, "_align_block", real)
    app.result["opts"]["col_delim"] = "|"
    app._export_excel()
    pump(app, 120)
    assert zipfile.is_zipfile(out)


def test_item2_folder_compare_cancel_in_column_mode(app, dialogs, tmp_path, monkeypatch):
    od, nd = tmp_path / "o", tmp_path / "n"
    od.mkdir()
    nd.mkdir()
    a, b = wide_block()
    for d, lines in ((od, a), (nd, b)):
        for name in ("x.csv", "y.csv"):
            (d / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
    app.folder_mode.set(True)
    app.folder_scope.set("two")
    app.old_file_path.set(str(od))
    app.new_file_path.set(str(nd))
    app.detect_columns.set(True)
    app.column_delimiter.set("|")
    aligning, real = threading.Event(), m._align_block

    def spy(*args):
        aligning.set()
        return real(*args)

    monkeypatch.setattr(m, "_align_block", spy)
    shown = []
    monkeypatch.setattr(app, "_on_folder_done", lambda r: shown.append(r), raising=False)
    app._start_comparison()
    assert aligning.wait(20)
    time.sleep(0.1)
    app._cancel_task()
    t0 = time.perf_counter()
    pump(app, 10)
    assert time.perf_counter() - t0 < 1
    assert shown == [] and dialogs["showerror"] == []


@pytest.mark.parametrize("ws", [False, True])
@pytest.mark.parametrize("case", [False, True])
def test_item4_rows_same_as_before_mixed_ops(before, ws, case):
    r = random.Random(77)
    for _ in range(60):
        na, nb, cols = r.randrange(1, 12), r.randrange(1, 12), r.randrange(1, 6)
        old, new = random_lines(r, na, cols), random_lines(r, nb, cols)
        # also a mixed script: equal + replace + insert ops from the real diff engine
        res = result(old, new, ws=ws, case=case)
        o = options(ws, case)
        nf = res["norm"] or (lambda x: x)
        ops = m.compute_opcodes([nf(x) for x in old], [nf(x) for x in new])
        res2 = dict(res, ops=ops, stats=m.count_changes(ops))
        args = (res2["A"], res2["B"], ops, "|", res2["norm"])
        want = list(before.iter_diff_rows(*args))
        assert list(m.iter_diff_rows(*args)) == want
        assert list(m.iter_changed_pairs(res2)) == [x for x in want if x[0] == "Changed"]
        assert list(m.iter_column_diff_rows(*args, with_segs=True)) == list(
            before.iter_column_diff_rows(*args, with_segs=True))
        # displayed_stats (new only): equals counting the reference rows
        n = {"Changed": 0, "Removed": 0, "Added": 0}
        for x in want:
            n[x[0]] += 1
        st = m.displayed_stats(res2, threading.Event())
        assert (st["changed"], st["removed"], st["added"]) == (n["Changed"], n["Removed"], n["Added"])


def test_item5_compare_cancel_then_new_compare_works(app, dialogs, tmp_path):
    """Compare -> Cancel during a wide column block -> Compare again: no error dialog and the new result is right.
    (Dropping a stale Statistics answer is covered by tests/test_stats_worker.py and tests/test_charchg_qa.py.)"""
    (tmp_path / "o.csv").write_text("h|x\na|1\n", encoding="utf-8")
    (tmp_path / "n.csv").write_text("h|x\na|2\n", encoding="utf-8")
    app.old_file_path.set(str(tmp_path / "o.csv"))
    app.new_file_path.set(str(tmp_path / "n.csv"))
    app.detect_columns.set(True)
    app.column_delimiter.set("|")
    app._start_comparison()
    pump(app)
    first = app.result
    assert first["stats"]["changed"] == 1
    # a wide column compare is started, then cancelled part-way
    write_wide(tmp_path, "o.csv", "n.csv")
    app._start_comparison()
    time.sleep(0.2)
    app._cancel_task()
    pump(app, 10)
    assert dialogs["showerror"] == []
    (tmp_path / "o.csv").write_text("h|x\na|1\nb|2\n", encoding="utf-8")
    (tmp_path / "n.csv").write_text("h|x\na|2\nb|2\n", encoding="utf-8")
    app._start_comparison()
    pump(app)
    assert app.result["stats"]["changed"] == 1 and dialogs["showerror"] == []
