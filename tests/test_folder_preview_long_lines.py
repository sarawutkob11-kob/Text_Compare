"""Preview of the folder results window with long lines: calculated in a worker and inserted in slices, with a
limited number of coloured pieces per line (which the user is told about). Everything else must look as it did
before: golden/folder_preview.json was made with commit a0c9259 (view_hash of CASES run through its _on_select).

The worker tests replace the calculation by a gated wrapper, so each test decides when it finishes.
All data is synthetic."""
import hashlib
import json
import threading
import time
import tkinter as tk
from pathlib import Path

import pytest
from _tkinter import DONT_WAIT

import text_compare_tool_new as m
from test_sbs_long_lines import (CALC, CASES, LAZY, edited, force_worker, gate, many_edits,  # noqa: F401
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
