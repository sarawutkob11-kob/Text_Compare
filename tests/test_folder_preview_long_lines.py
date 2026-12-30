"""Preview of the folder results window with long lines: calculated in a worker and inserted in slices, with a
limited number of coloured pieces per line (which the user is told about). Everything else must look as it did
before: golden/folder_preview.json was made with commit a0c9259 (view_hash of CASES run through its _on_select).

The worker tests replace the calculation by a gated wrapper, so each test decides when it finishes.
All data is synthetic."""
import hashlib
import json
import random
import threading
import time
import tkinter as tk
from pathlib import Path

import pytest
from _tkinter import DONT_WAIT

import text_compare_tool_new as m
from test_sbs_long_lines import (CALC, CASES, LAZY, Gate, edited, force_worker, gate, many_edits,  # noqa: F401
                                 no_gc_in_workers, rnd, two)
from test_stats_worker import compare, mixed_lines

GOLDEN = Path(__file__).parent / "golden" / "folder_preview.json"
TAGS = ("changed_line", "added_line", "removed_line", "filler_line", "added_char", "removed_char", "line_number",
        "hunk_header", "current_diff")


class FakeApp:
    def __init__(self, root):
        self.root = root


def panes(d):
    return d.left_text, d.right_text, d.left_gutter, d.right_gutter


def view(d):
    """What the preview shows: texts, the ranges of every colour, the blocks and the detail line."""
    return [[(w.get("1.0", "end-1c"), {t: [str(i) for i in w.tag_ranges(t)] for t in TAGS}) for w in panes(d)],
            [list(b) for b in d.blocks], d.block_idx, d.detail_var.get()]


def view_hash(d):
    return hashlib.sha256(json.dumps(view(d), ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def golden(name):
    return json.loads(GOLDEN.read_text(encoding="utf-8"))[name]


def left(d):
    return d.left_text.get("1.0", "end-1c")


def right(d):
    return d.right_text.get("1.0", "end-1c")


def pump(d, seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        d.app.root.update()
        time.sleep(0.01)


def pump_until(d, cond, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        d.app.root.update()
        if cond():
            return
        time.sleep(0.01)
    raise AssertionError("condition not reached")


def wait_done(d):
    pump_until(d, lambda: not d._preview_running)


def click(d, i):
    """Select a row the way a click does: through <<TreeviewSelect>>."""
    d.listbox.selection_set(i)
    d.app.root.update()


def assert_idle(d):
    assert not d._preview_running and d._preview_job is None
    for w in panes(d):
        assert str(w.cget("state")) == "disabled"
        assert w.bindtags() == (str(w), "Text", str(d.top), "all")


@pytest.fixture
def open_dialog(tk_root):
    """Opens the window with one row per result; an entry can also be given as a dict."""
    errors, opened = [], []
    tk_root.report_callback_exception = lambda *a: errors.append(a)

    def make(*results):
        entries = [r if "status" in r else {"name": f"f{i}.txt", "status": "diff", "res": r}
                   for i, r in enumerate(results)]
        d = m.FolderResultDialog(FakeApp(tk_root), {"entries": entries, "compared": len(entries), "single": False,
                                                    "old_dir": "C:/fake/old", "new_dir": "C:/fake/new"})
        opened.append(d)
        return d

    yield make
    for d in opened:
        if d.top.winfo_exists():
            d.top.destroy()
    assert errors == []


ERROR_ROW = {"name": "bad.txt", "status": "error", "error": "boom"}


# ---------------------------------------------------------------------------------- same output as before

@pytest.mark.parametrize("name", sorted(CASES))
def test_preview_is_identical_to_the_old_code(open_dialog, tmp_path, name):
    old, new, col = CASES[name]()
    d = open_dialog(compare(tmp_path, old, new, col))
    if name in LAZY:
        assert left(d) == CALC and d.blocks == []
        wait_done(d)
    else:  # shown at once, without the event loop
        assert not d._preview_running and d._preview_gen == 1
    assert view_hash(d) == golden(name)
    assert not d._note_label.winfo_manager()
    assert_idle(d)


@pytest.mark.parametrize("name", sorted(CASES))
def test_worker_gives_the_same_preview(open_dialog, tmp_path, monkeypatch, force_worker, name):  # noqa: F811
    monkeypatch.setattr(m, "CHAR_TAB_SLICE_SECONDS", 1e-9)  # one batch per slice
    old, new, col = CASES[name]()
    d = open_dialog(compare(tmp_path, old, new, col))
    assert left(d) == CALC
    wait_done(d)
    assert view_hash(d) == golden(name)
    assert_idle(d)


def test_batches_are_whole_rows():
    parts = ([("a", ""), ("b", "x"), ("\n", ""), ("c", ""), ("\n", ""), ("\n", "")],
             [("a", ""), ("\n", ""), ("d", ""), ("e", ""), ("\n", ""), ("\n", "")],
             [("1", ""), ("\n", ""), ("2", ""), ("\n", ""), ("3", ""), ("\n", "")],
             [("1", ""), ("\n", ""), ("2", ""), ("\n", ""), ("3", ""), ("\n", "")])
    for size, count in ((1, 3), (4, 2), (100, 1)):
        batches = m.preview_batches(parts, size)
        assert len(batches) == count
        assert tuple(sum((b[i] for b in batches), []) for i in range(4)) == parts
        for b in batches:
            assert len({sum(t == "\n" for t, _ in p) for p in b}) == 1
    assert m.preview_batches(([], [], [], [])) == []


# ---------------------------------------------------------------------------------- the limit and its notice

def test_notice_for_limited_lines(open_dialog, tmp_path):
    old = ["k"] + [rnd(1500, i) for i in range(3)]
    new = ["k", edited(old[1], 700)] + [many_edits(s, 100) for s in old[2:]]
    d = open_dialog(compare(tmp_path, old, new), ERROR_ROW)
    wait_done(d)
    pump(d, 0.1)
    assert "2 long lines with many changes (line 3, 4)" in d._note_label.cget("text")
    assert d._note_label.winfo_ismapped()
    assert left(d).splitlines() == old and right(d).splitlines() == new  # nothing is cut from the text
    click(d, 1)
    assert not d._note_label.winfo_ismapped() and left(d) == ""


# ---------------------------------------------------------------------------------- the window stays responsive

@pytest.mark.parametrize("kind", ["all_different", "spread_edits"])
def test_long_lines_do_not_block_the_window(open_dialog, tmp_path, kind):
    """Compared with the old way (everything at once) measured on the same machine, so a busy one does not
    matter. What keeps Tk fast is checked as well: few pieces per line and no long piece."""
    old = [rnd(20000, i) for i in range(2)]
    new = [rnd(20000, i + 50) if kind == "all_different" else many_edits(s, 600) for i, s in enumerate(old)]
    res = compare(tmp_path, old, new)
    d = open_dialog(compare(tmp_path, ["a"], ["b"]), res)
    pump(d)
    t = time.perf_counter()
    L, R, _ = m.TextComparisonApp.build_side_by_side(res, True)
    for w, segs in zip(panes(d), d._preview_segments(L, R)):
        d._set_text(w, segs)
    d.app.root.update()
    old_way = time.perf_counter() - t
    d._clear_texts()
    d.app.root.update()

    t = time.perf_counter()
    d.listbox.selection_set(1)
    d._on_select()
    longest = time.perf_counter() - t
    end = time.time() + 60
    while time.time() < end:
        t = time.perf_counter()
        d.app.root.tk.dooneevent(DONT_WAIT)
        longest = max(longest, time.perf_counter() - t)
        if not d._preview_running and end > time.time() + 1:
            end = time.time() + 0.4  # the layout after the last slice counts too
    assert not d._preview_running and d.block_idx == 0
    print(f"{kind}: longest block {longest:.3f}s, old way {old_way:.3f}s")
    assert longest < old_way / 5
    for w in (d.left_text, d.right_text):
        for row in (1, 2):
            pieces = [v for _, v, _ in w.dump(f"{row}.0", f"{row}.end", text=True)]
            assert len(pieces) <= m.SBS_LINE_PIECES + 2 + 20000 // m.SBS_PIECE_CHARS
            assert max(map(len, pieces)) <= m.SBS_PIECE_CHARS


# ---------------------------------------------------------------------------------- stale results

def test_result_of_the_file_left_is_dropped(open_dialog, two, gate):  # noqa: F811
    first, second = two
    d = open_dialog(first, second)
    pump_until(d, lambda: len(gate.calls) == 1)
    click(d, 1)
    assert gate.cancels[0].is_set()
    pump_until(d, lambda: len(gate.calls) == 2)
    assert not gate.cancels[1].is_set()
    gate.release(first)
    pump(d)
    assert left(d) == CALC and d.title_var.get() == "f1.txt"
    gate.release(second)
    wait_done(d)
    assert right(d).splitlines() == ["p", "Q!", "r"] and len(d.blocks) == 1


def test_old_worker_finishing_last_does_not_overwrite(open_dialog, two, gate):  # noqa: F811
    first, second = two
    d = open_dialog(first, second)
    pump_until(d, lambda: len(gate.calls) == 1)
    click(d, 1)
    pump_until(d, lambda: len(gate.calls) == 2)
    gate.release(second)
    wait_done(d)
    final = view(d)
    gate.release(first)
    pump(d)
    assert view(d) == final
    assert_idle(d)


def test_queued_result_of_an_older_selection_is_dropped(open_dialog, two, gate):  # noqa: F811
    """The worker finished just before the click: its result is already in the queue."""
    d = open_dialog(*two)
    pump_until(d, lambda: len(gate.calls) == 1)
    stale = d._preview_gen
    click(d, 1)
    d._preview_q.put((stale, [([("STALE", "")], [], [], [])], [(1, 1)], []))
    pump(d, 0.2)
    assert left(d) == CALC and d.blocks == []
    gate.release_all()
    wait_done(d)
    assert right(d).splitlines() == ["p", "Q!", "r"]


def test_fast_clicking_ends_with_the_last_file(open_dialog, tmp_path, force_worker):  # noqa: F811
    results = []
    for i in range(6):
        (tmp_path / str(i)).mkdir()
        results.append(compare(tmp_path / str(i), ["k", f"old {i}"], ["k", f"new {i}"]))
    d = open_dialog(*results)
    for i in (1, 2, 3, 4, 5, 0, 3):
        click(d, i)
        assert left(d) in (CALC, f"k\nold {i}\n")
    wait_done(d)
    pump(d)
    assert (left(d), right(d)) == ("k\nold 3\n", "k\nnew 3\n")


@pytest.mark.parametrize("leave", ["short file", "error row", "search"])
def test_leaving_a_running_preview(open_dialog, two, gate, monkeypatch, leave):  # noqa: F811
    first, second = two
    d = open_dialog(first, second, ERROR_ROW)
    pump_until(d, lambda: len(gate.calls) == 1)
    monkeypatch.setattr(m, "sbs_run_inline", lambda res: True)
    if leave == "search":
        d.search_var.set("no such file")
        d.app.root.update()
    else:
        click(d, 1 if leave == "short file" else 2)
    assert gate.cancels[0].is_set()
    final = view(d)
    gate.release_all()
    pump(d)
    assert view(d) == final
    assert right(d) == ("p\nQ!\nr\n" if leave == "short file" else "")
    assert_idle(d)


# ---------------------------------------------------------------------------------- between two slices

@pytest.fixture
def mid_insert(open_dialog, two, force_worker, monkeypatch):  # noqa: F811
    """Window stopped between two slices of a finished calculation."""
    monkeypatch.setattr(m, "CHAR_TAB_SLICE_SECONDS", 1e-9)
    d = open_dialog(*two)
    real_after = d.top.after
    monkeypatch.setattr(d.top, "after", lambda ms, f=None, *a: real_after(ms if ms != 5 else 600, f, *a))
    pump_until(d, lambda: left(d) not in ("", CALC))
    assert d._preview_running and d._preview_job and d.blocks == []
    return d


def test_between_slices_rows_match_and_cannot_be_edited(mid_insert):
    d = mid_insert
    assert len({w.get("1.0", "end-1c").count("\n") for w in panes(d)}) == 1
    d._step(1)  # nothing to go to yet
    assert d.block_idx == -1
    before = left(d)
    d.left_text.focus_force()
    d.app.root.update()
    for sequence in ("<Key-x>", "<<Paste>>", "<BackSpace>"):
        d.left_text.event_generate(sequence)
    d.app.root.update()
    assert left(d) == before


def test_other_file_between_slices(mid_insert, monkeypatch):
    d = mid_insert
    monkeypatch.setattr(m, "sbs_run_inline", lambda res: True)
    click(d, 1)
    final = view(d)
    pump(d, 0.9)
    assert view(d) == final and right(d) == "p\nQ!\nr\n"
    assert_idle(d)


# ---------------------------------------------------------------------------------- close, error

def close_from_python(d):
    d.top.destroy()


def close_with_x(d):
    d.top.tk.call("destroy", d.top._w)  # what Tk does for the X button


@pytest.mark.parametrize("close", [close_from_python, close_with_x])
def test_close_while_calculating(open_dialog, two, gate, monkeypatch, close):  # noqa: F811
    errors = []
    monkeypatch.setattr(threading, "excepthook", lambda a: errors.append(a))
    d = open_dialog(two[0])
    pump_until(d, lambda: len(gate.calls) == 1)
    close(d)
    assert gate.cancels[0].is_set() and d._preview_job is None
    gate.release_all()
    gate.threads[0].join(10)
    assert not gate.threads[0].is_alive()
    pump(d)  # open_dialog checks that no callback raised
    assert errors == [] and d._preview_q.empty()


@pytest.mark.parametrize("close", [close_from_python, close_with_x])
def test_close_between_slices(mid_insert, close):
    d = mid_insert
    close(d)
    assert d._preview_job is None
    pump(d, 0.9)


def test_worker_keeps_no_reference_to_the_window(open_dialog, two, gate):  # noqa: F811
    """Otherwise the window's tk variables could be freed in the worker thread."""
    d = open_dialog(two[0])
    pump_until(d, lambda: len(gate.calls) == 1)
    args = gate.threads[0]._args
    assert not any(isinstance(a, (m.FolderResultDialog, tk.Misc, tk.Variable)) for a in args)
    assert gate.threads[0]._target is m.folder_preview_worker


def test_worker_error_is_shown_and_the_next_file_works(open_dialog, two, force_worker, monkeypatch,  # noqa: F811
                                                       capsys):
    with monkeypatch.context() as mp:
        mp.setattr(m, "split_long_pieces", lambda segs: 1 / 0)
        d = open_dialog(*two)
        wait_done(d)
    assert left(d) == "Preview failed: division by zero" and right(d) == ""
    assert "ZeroDivisionError" in capsys.readouterr().err
    click(d, 1)
    wait_done(d)
    assert right(d) == "p\nQ!\nr\n"


def test_cancelled_worker_reports_nothing(tmp_path):
    import queue
    out, cancel = queue.Queue(), threading.Event()
    cancel.set()
    m.folder_preview_worker(compare(tmp_path, *mixed_lines(9)), 1, cancel, out)
    assert out.empty()


# ---------------------------------------------------------------------------------- X-Perf2: many short rows

ROWS = m.PREVIEW_INLINE_ROWS


def one_change(n):
    old = [f"row {i}" for i in range(n)]
    return old, old[:5] + ["row 5!"] + old[6:]


def spread(total, every):
    old = [f"row {i}" for i in range(total)]
    return old, [s + "!" if i % every == 5 else s for i, s in enumerate(old)]


MANY = {  # name: (old lines, new lines): short lines only, over ROWS rows
    "replaced": lambda: spread(2500, 10),
    "added_only": lambda: (["k"], ["k"] + [f"new {i}" for i in range(2500)]),
    "removed_only": lambda: (["k"] + [f"old {i}" for i in range(2500)], ["k"]),
    "folded": lambda: spread(11000, 30),  # over FULL_VIEW_LIMIT: equal runs folded, still over ROWS rows
    "just_under_long": lambda: ([f"{i} " + rnd(190, i) for i in range(2100)],
                                [f"{i} " + many_edits(rnd(190, i), 60) if i % 20 == 3 else f"{i} " + rnd(190, i)
                                 for i in range(2100)]),
}


def steps(d):
    seen = []
    for direction in (1, 1, -1, -1, -1):
        d._step(direction)
        seen.append(view(d))
    return seen


@pytest.mark.parametrize("name", sorted(MANY))
def test_x_perf2_worker_preview_equals_the_inline_one(open_dialog, tmp_path, monkeypatch, name):
    res = compare(tmp_path, *MANY[name]())
    assert m.sbs_run_inline(res) and m.preview_has_many_rows(res)
    with monkeypatch.context() as mp:
        mp.setattr(m, "PREVIEW_INLINE_ROWS", 10 ** 9)
        mp.setattr(m, "PREVIEW_INLINE_COST", 10 ** 12)
        at_once = open_dialog(res)
        assert not at_once._preview_running
    d = open_dialog(res)
    assert d._preview_running and left(d) == CALC and d.blocks == []
    wait_done(d)
    assert view(d) == view(at_once)
    assert not d._note_label.winfo_manager()
    assert_idle(d)
    assert steps(d) == steps(at_once)


@pytest.mark.parametrize("rows, worker", [(ROWS - 1, False), (ROWS, False), (ROWS + 1, True)])
def test_x_perf2_row_boundary(open_dialog, tmp_path, rows, worker):
    d = open_dialog(compare(tmp_path, *one_change(rows)))
    assert d._preview_running is worker and (left(d) == CALC) is worker
    wait_done(d)
    assert len(left(d).splitlines()) == rows and len(d.blocks) == 1


def test_x_perf2_large_file_with_one_change_stays_instant(open_dialog, tmp_path):
    res = compare(tmp_path, *one_change(30000))
    assert not m.preview_has_many_rows(res)
    d = open_dialog(res)
    assert not d._preview_running and len(d.blocks) == 1 and "row 5!" in right(d)


@pytest.mark.parametrize("leave", ["short file", "close"])
def test_x_perf2_leaving_a_many_row_preview(open_dialog, tmp_path, monkeypatch, leave):
    (tmp_path / "2").mkdir()
    many = compare(tmp_path, *one_change(ROWS + 1))
    short = compare(tmp_path / "2", ["p", "q", "r"], ["p", "Q!", "r"])
    gate = Gate(monkeypatch)  # not force_worker: the row count alone sends `many` to the worker
    try:
        d = open_dialog(many, short)
        pump_until(d, lambda: len(gate.calls) == 1)
        if leave == "close":
            d.top.destroy()
        else:
            click(d, 1)
            final = view(d)
            assert right(d) == "p\nQ!\nr\n"
        assert gate.cancels[0].is_set() and d._preview_job is None
    finally:
        gate.release_all()
    gate.threads[0].join(30)
    assert not gate.threads[0].is_alive()
    if leave != "close":
        pump(d)
        assert view(d) == final
        assert_idle(d)


# ---------------------------------------------------------------------------------- X-Perf2: few rows, many pieces

COST = m.PREVIEW_INLINE_COST


def amounts(rows, columns):
    """CSV whose amounts all change: many coloured pieces per line, every line short."""
    def lines(seed):
        r = random.Random(seed)
        return [",".join(f"{r.randrange(10 ** 8) / 100:.2f}" for _ in range(columns)) for _ in range(rows)]
    return lines(1), lines(2)


def cost_of(res):
    L, R, _ = m.TextComparisonApp.build_side_by_side(res, True)
    total = 0
    for segs in (L, R):
        pieces = 0
        for text, _ in segs:
            pieces += 1
            if text == "\n":
                total, pieces = total + pieces * pieces, 0
    return total


def test_x_perf2_cost_limit_is_exclusive():
    line = [("a", "")] * 99 + [("\n", "")]  # 100 pieces: 10,000
    half = line * (COST // 20000)
    assert COST % 20000 == 0
    assert not m.preview_has_many_pieces(half, half)
    assert m.preview_has_many_pieces(half + [("\n", "")], half)
    assert m.preview_has_many_pieces(half, half + [("\n", "")])


@pytest.mark.parametrize("over", [False, True])
def test_x_perf2_files_just_under_and_over_the_cost(open_dialog, tmp_path, over):
    old, new = amounts(1000, 8)
    per_row = cost_of(compare(tmp_path, old[:100], new[:100])) / 100
    rows = int(COST / per_row * (1.05 if over else 0.95))
    res = compare(tmp_path, old[:rows], new[:rows])
    assert (cost_of(res) > COST) is over and 0.9 * COST < cost_of(res) < 1.1 * COST
    assert m.sbs_run_inline(res) and not m.preview_has_many_rows(res)
    d = open_dialog(res)
    assert d._preview_running is over and (left(d) == CALC) is over
    wait_done(d)
    assert left(d).splitlines() == old[:rows]


def test_x_perf2_2000_rows_with_small_differences_stay_instant(open_dialog, tmp_path):
    old = [f"{i:05d},name,100" for i in range(ROWS)]
    d = open_dialog(compare(tmp_path, old, [s[:-1] + "1" for s in old]))
    assert not d._preview_running and len(left(d).splitlines()) == ROWS
    assert d.left_text.tag_ranges("removed_char")


@pytest.mark.parametrize("rows, columns, col", [(1000, 4, None), (1000, 8, None), (400, 15, None),
                                                (400, 15, ",")])
def test_x_perf2_dense_file_goes_to_the_worker_and_looks_the_same(open_dialog, tmp_path, monkeypatch,
                                                                  rows, columns, col):
    res = compare(tmp_path, *amounts(rows, columns), col)
    assert m.sbs_run_inline(res) and not m.preview_has_many_rows(res) and cost_of(res) > COST
    with monkeypatch.context() as mp:
        mp.setattr(m, "PREVIEW_INLINE_COST", 10 ** 12)
        at_once = open_dialog(res)
        assert not at_once._preview_running
    d = open_dialog(res)
    assert d._preview_running and left(d) == CALC and d.blocks == []
    wait_done(d)
    assert view(d) == view(at_once)
    assert d.left_text.tag_ranges("removed_char") and d.right_text.tag_ranges("added_char")
    assert not d._note_label.winfo_manager()
    assert_idle(d)
    assert steps(d) == steps(at_once)


# ---------------------------------------------------------------------------------- X-Perf2: two-step deletion

@pytest.fixture
def heavy(open_dialog, tmp_path, monkeypatch):
    """Window showing a preview that is deleted in two steps, a short file, an error row and another big file."""
    monkeypatch.setattr(m, "PREVIEW_HEAVY_BATCHES", 1)
    for sub in ("2", "3"):
        (tmp_path / sub).mkdir()
    big = compare(tmp_path, *one_change(ROWS + 1))
    short = compare(tmp_path / "2", ["p", "q", "r"], ["p", "Q!", "r"])
    other = compare(tmp_path / "3", *spread(2500, 10))
    d = open_dialog(big, short, ERROR_ROW, other)
    wait_done(d)
    assert d._preview_heavy
    return d


def fresh(open_dialog, d, i):
    """What row i looks like in a window that never showed anything else."""
    other = open_dialog(d.shown[i])
    if d.shown[i]["status"] == "diff":
        wait_done(other)
    return view(other)


def pick(d, i):
    """Select and handle a row without letting the event loop run."""
    d.listbox.selection_set(i)
    d._on_select()


def assert_between_the_steps(d):
    assert left(d) == "" and right(d) != ""
    assert d._preview_running and d._preview_job and d.blocks == []
    before = view(d)
    d._step(1)  # Next does nothing: there are no blocks now
    assert view(d) == before
    for w in panes(d):
        assert str(w.cget("state")) == "disabled"


@pytest.mark.parametrize("row", [1, 2, 3])
def test_x_perf2_switching_from_a_heavy_preview(open_dialog, heavy, row):
    d = heavy
    pick(d, row)
    assert_between_the_steps(d)
    pump_until(d, lambda: not d._preview_running)
    pump(d)
    assert d.title_var.get() == d.shown[row]["name"]
    assert view(d) == fresh(open_dialog, d, row)
    assert_idle(d)


def test_x_perf2_switching_back_and_forth(open_dialog, heavy):
    d = heavy
    first = view(d)
    for _ in range(2):
        click(d, 1)
        pump_until(d, lambda: right(d) == "p\nQ!\nr\n")
        assert not d._preview_heavy
        click(d, 0)
        wait_done(d)
        assert view(d) == first and d._preview_heavy


@pytest.mark.parametrize("then", [0, 1, 2, 3])
def test_x_perf2_another_row_between_the_steps(open_dialog, heavy, then):
    """Including a return to the file whose preview is half deleted (then=0)."""
    d = heavy
    pick(d, 1 if then != 1 else 3)
    assert_between_the_steps(d)
    pick(d, then)
    wait_done(d)
    pump(d)
    assert d.title_var.get() == d.shown[then]["name"]
    assert view(d) == fresh(open_dialog, d, then)
    assert_idle(d)


@pytest.mark.parametrize("close", [close_from_python, close_with_x])
def test_x_perf2_close_between_the_steps(heavy, close):
    d = heavy
    pick(d, 3)
    assert_between_the_steps(d)
    close(d)
    assert d._preview_job is None and not d._preview_running
    pump(d)  # open_dialog checks that no callback raised


def test_x_perf2_search_from_a_heavy_preview(open_dialog, heavy):
    d = heavy
    d.search_var.set("no such file")
    pump(d)
    assert [left(d), right(d), d.title_var.get(), d.detail_var.get(), d.blocks] == ["", "", "", "", []]
    assert_idle(d)
    d.search_var.set("")
    d.app.root.update()
    click(d, 0)
    wait_done(d)
    assert view(d) == fresh(open_dialog, d, 0)


@pytest.mark.parametrize("extra, is_heavy", [(0, True), (1, False)])
def test_x_perf2_heavy_limit(open_dialog, tmp_path, monkeypatch, extra, is_heavy):
    res = compare(tmp_path, *one_change(ROWS + 1))
    L, R, _ = m.TextComparisonApp.build_side_by_side(res, True)
    count = len(m.preview_batches(m.FolderResultDialog._preview_segments(L, R)))
    monkeypatch.setattr(m, "PREVIEW_HEAVY_BATCHES", count + extra)
    d = open_dialog(res)
    wait_done(d)
    assert d._preview_heavy is is_heavy


@pytest.mark.parametrize("lines, is_heavy", [(lambda: amounts(2000, 15), True),
                                             (lambda: spread(2500, 10), False)], ids=["dense", "plain"])
def test_x_perf2_real_heavy_limit(tmp_path, lines, is_heavy):
    L, R, _ = m.TextComparisonApp.build_side_by_side(compare(tmp_path, *lines()), True, None, [])
    count = len(m.preview_batches(m.FolderResultDialog._preview_segments(L, R)))
    assert (count >= m.PREVIEW_HEAVY_BATCHES) is is_heavy
