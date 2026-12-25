"""X-Align: Cancel stops the column alignment (_align_block) part way; results without a cancel are unchanged.

The reference is the frozen copy in tests/golden/options_before, whose _align_block and row iterators are the
ones from before cancel was added. Synthetic data only."""
import importlib.util
import random
import threading
import time
from pathlib import Path

import pytest

import text_compare_tool_new as m

GOLDEN = Path(__file__).parent / "golden" / "options_before" / "text_compare_tool_new.py"


@pytest.fixture(scope="module")
def before():
    spec = importlib.util.spec_from_file_location("text_compare_before_align_cancel", GOLDEN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class CancelAfter:
    """Event stand-in that becomes set after n checks, so a cancel lands at an exact place."""

    def __init__(self, n):
        self.left = n

    def is_set(self):
        self.left -= 1
        return self.left < 0


def options(ws=False, case=False):
    return {"col_delim": "|", "ignore_ws": ws, "ignore_case": case,
            "filter_on": False, "filters": [], "sort_on": False}


def result(old, new, ops=None, **kw):
    """A compare result; by default both files are one replaced block."""
    o = options(**kw)
    A, B = m.prepare_side(old, o), m.prepare_side(new, o)
    if ops is None:
        ops = [("replace", 0, len(old), 0, len(new))]
    return {"A": A, "B": B, "ops": ops, "stats": m.count_changes(ops), "opts": o, "norm": m.make_norm(o)}


def random_lines(r, n, cols):
    def cell():
        return r.choice(["", " "]) + r.choice("abAB12") + r.choice(["", " "])
    return ["|".join(cell() for _ in range(max(1, cols + r.randrange(-1, 2)))) for _ in range(n)]


def wide_block(rows=400, cols=300):
    r = random.Random(1)
    return [["|".join(f"{p}{r.randrange(5)}" if c % 3 else str(r.randrange(5)) for c in range(cols))
             for _ in range(rows)] for p in "ab"]


# ---- same results
@pytest.mark.parametrize("ws", [False, True])
@pytest.mark.parametrize("case", [False, True])
def test_plan_and_rows_same_as_before(before, ws, case):
    r = random.Random(11)
    shapes = [(1, 1), (1, 40), (40, 1)] + [(r.randrange(1, 14), r.randrange(1, 14)) for _ in range(40)]
    for na, nb in shapes:
        cols = r.randrange(1, 7)
        old, new = random_lines(r, na, cols), random_lines(r, nb, cols)
        res = result(old, new, ws=ws, case=case)
        plan = before._align_block(old, new, "|", res["norm"])
        args = (res["A"], res["B"], res["ops"], "|", res["norm"])
        rows = list(before.iter_diff_rows(*args))
        col_rows = list(before.iter_column_diff_rows(*args, with_segs=True))
        for cancel in (None, threading.Event()):
            assert m._align_block(old, new, "|", res["norm"], cancel) == plan
            assert list(m.iter_diff_rows(*args, cancel=cancel)) == rows
            assert list(m.iter_column_diff_rows(*args, with_segs=True, cancel=cancel)) == col_rows


def test_block_over_the_limit_still_not_aligned():
    n = m.ALIGN_MAX_CELLS + 1
    assert m._align_block(["a|b"], ["a|c"] * n, "|", None, CancelAfter(0)) is None


# ---- cancel
# checks: one per line while splitting, then one per compared pair
@pytest.mark.parametrize("na, nb, after", [
    (5, 5, 0), (5, 5, 7), (5, 5, 10), (5, 5, 20), (5, 5, 34), (1, 50, 80), (50, 1, 80)])
def test_cancel_at_every_stage(na, nb, after):
    r = random.Random(3)
    old, new = random_lines(r, na, 3), random_lines(r, nb, 3)
    with pytest.raises(m.Cancelled):
        m._align_block(old, new, "|", None, CancelAfter(after))
    assert m._align_block(old, new, "|", None, CancelAfter(na + nb + na * nb)) is not None


def test_displayed_stats_raises_cancelled_inside_a_block():
    r = random.Random(4)
    with pytest.raises(m.Cancelled):
        m.displayed_stats(result(random_lines(r, 6, 3), random_lines(r, 6, 3)), CancelAfter(20))


@pytest.mark.parametrize("func", [m.char_statistics_text, m.char_change_segments])
def test_tab_workers_return_none_inside_a_block(func):
    r = random.Random(5)
    res = result(random_lines(r, 6, 3), random_lines(r, 6, 3))
    assert func(res, CancelAfter(20)) is None
    assert func(res, threading.Event()) == func(res)


def test_excel_export_cancel_inside_a_block_leaves_no_file(tmp_path):
    r = random.Random(6)
    res = result(random_lines(r, 6, 3), random_lines(r, 6, 3))
    rows = m.iter_column_diff_rows(res["A"], res["B"], res["ops"], "|", res["norm"], with_segs=True,
                                   cancel=CancelAfter(20))
    with pytest.raises(m.Cancelled):
        m.export_diff_to_excel(str(tmp_path / "out.xlsx"), [("a", "b")], rows, 6, None, threading.Event())
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("func", [m.displayed_stats, m.char_statistics_text, m.char_change_segments])
def test_wide_block_stops_quickly(func):
    """400 x 400 lines, 300 columns: 2 seconds or more to align, about 0.01 second to stop."""
    res, ev, out = result(*wide_block()), threading.Event(), {}

    def run():
        try:
            out["result"] = func(res, ev)
        except m.Cancelled:
            out["result"] = None
        out["end"] = time.perf_counter()

    th = threading.Thread(target=run)
    th.start()
    time.sleep(0.3)
    t0 = time.perf_counter()
    ev.set()
    th.join(30)
    assert not th.is_alive() and out["result"] is None
    assert out["end"] - t0 < 0.5


def test_cancel_button_during_alignment_then_compare_again(app, dialogs, tmp_path, monkeypatch):
    """Through the app: Cancel while aligning ends as cancelled, without a result; the next compare works."""
    for name, lines in zip(("old.csv", "new.csv"), wide_block()):
        (tmp_path / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
    app.old_file_path.set(str(tmp_path / "old.csv"))
    app.new_file_path.set(str(tmp_path / "new.csv"))
    app.detect_columns.set(True)
    app.column_delimiter.set("|")
    aligning, real = threading.Event(), m._align_block

    def spy(*args):
        aligning.set()
        return real(*args)

    monkeypatch.setattr(m, "_align_block", spy)

    def wait_idle(limit):
        end = time.perf_counter() + limit
        while app._busy and time.perf_counter() < end:
            app.root.update()
            time.sleep(0.01)
        assert not app._busy

    app._start_comparison()
    assert aligning.wait(20)
    time.sleep(0.1)
    app._cancel_task()
    t0 = time.perf_counter()
    wait_idle(10)
    assert time.perf_counter() - t0 < 1  # includes the 0.1 second queue polling
    assert app.result is None and dialogs["showerror"] == []

    (tmp_path / "old.csv").write_text("h|x\na|1\n", encoding="utf-8")
    (tmp_path / "new.csv").write_text("h|x\na|2\n", encoding="utf-8")
    app._start_comparison()
    wait_idle(20)
    assert app.result["stats"]["changed"] == 1 and dialogs["showerror"] == []
