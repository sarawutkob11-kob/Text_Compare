"""Side by side tab with long lines: off the main thread, inserted in slices, and with a limited number of
coloured pieces per line (which the user is told about). Everything else must look as it did before: the golden
file was made with commit 31f83d5 (view_hash of the CASES run through its _display_side_by_side).

The worker tests replace the calculation by a gated wrapper, so each test decides when it finishes.
All data is synthetic."""
import gc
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
from test_stats_worker import compare, mixed_lines, opts

GOLDEN = Path(__file__).parent / "golden" / "sbs_tab.json"
TAGS = ("added_line", "removed_line", "filler_line", "added_char", "removed_char", "line_number", "hunk_header",
        "current_diff")
CALC = "Calculating..."


def rnd(n, seed):
    return "".join(random.Random(seed).choices("0123456789,abcdef ", k=n))


def edited(line, *positions):
    out = list(line)
    for p in positions:
        out[p] = "X"
    return "".join(out)


def many_edits(line, n):
    """n separate one-character changes, spread over the line."""
    step = len(line) // n
    return edited(line, *range(step // 2, step * n, step))


def normal_1k():
    old = [f"{i},name{i},{i * 7},{rnd(40, i)}" for i in range(1000)]
    new = [edited(s, 3, 20) if i % 7 == 6 else s + "tail" if i % 50 == 1 else s for i, s in enumerate(old)]
    del new[500:505]
    new[700:700] = ["added 1", "added 2"]
    return old, new


def big_collapsed():
    """Over FULL_VIEW_LIMIT lines: runs of identical lines are folded."""
    old = [f"row {i}" for i in range(11000)]
    return old, [s + "!" if i % 100 == 50 else s for i, s in enumerate(old)]


CASES = {  # name: (old lines, new lines, column delimiter)
    "normal_1k": lambda: (*normal_1k(), None),
    "big_collapsed": lambda: (*big_collapsed(), None),
    "mixed": lambda: (*mixed_lines(60), None),
    "identical": lambda: (["a", "b"], ["a", "b"], None),
    "thai": lambda: ([f"สวัสดี ครับ {i}" for i in range(9)], [f"สวัสดี ค่ะ {i}!" for i in range(9)], None),
    "unequal_blocks": lambda: (["a", "b", "c", "d", "e"], ["a", "x1", "x2", "x3", "b", "e"], None),
    "columns": lambda: (["id,n,p,q", "1,a,b,c", "2,a,b,c", "3,a,b,c", "end,,,"],
                        ["id,n,p,q", "1,a,b,X", "3,a,b,Y", "end,,,"], ","),
    "short_and_long": lambda: (["k", rnd(20000, 5), "short", rnd(900, 6), rnd(3000, 7), rnd(2500, 8), "z"],
                               ["k", edited(rnd(20000, 5), 3, 1500, 19000), "shOrt", "ZZ" + edited(rnd(900, 6), 400),
                                rnd(3000, 7)[:900] + "y" * 700 + rnd(3000, 7)[900:], rnd(2500, 8), "z"], None),
    "long_columns": lambda: (["id,text", "1," + rnd(1200, 9).replace(",", ";"), "2,b"],
                             ["id,text", "1," + edited(rnd(1200, 9).replace(",", ";"), 10, 1100), "2,c"], ","),
    "wide_199": lambda: ([rnd(199, 1), "k"], [rnd(199, 3), "k"], None),
}
LAZY = {"short_and_long", "long_columns"}


def view(app):
    """What the tab shows: texts, the ranges of every colour, and the blocks Next Difference steps through."""
    return [[(w.get("1.0", "end-1c"), {t: [str(i) for i in w.tag_ranges(t)] for t in TAGS})
             for w in (app.left_text, app.right_text)], [list(b) for b in app.diff_blocks]]


def view_hash(app):
    return hashlib.sha256(json.dumps(view(app), ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def left(app):
    return app.left_text.get("1.0", "end-1c")


def right(app):
    return app.right_text.get("1.0", "end-1c")


def pump(app, seconds=0.3):
    release = getattr(app, "release_slices", None)  # mid_insert: a slice that was not cancelled runs now
    if release:
        release()
    end = time.time() + seconds
    while time.time() < end:
        app.root.update()
        time.sleep(0.01)


def pump_until(app, cond, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        app.root.update()
        if cond():
            return
        time.sleep(0.01)
    raise AssertionError("condition not reached")


def select(app, frame):
    app.notebook.select(frame)
    app.root.update()


def wait_done(app, res):
    pump_until(app, lambda: app._sbs_for is res and not app._sbs_running)


def assert_read_only(app):
    for w in (app.left_text, app.right_text):
        assert str(w.cget("state")) == "disabled"
        assert "Text" in w.bindtags()


@pytest.fixture(autouse=True)
def no_gc_in_workers():
    """Tk objects left by earlier tests must be freed on the main thread, not by a collection in a worker."""
    gc.collect()
    gc.disable()
    yield
    gc.enable()


@pytest.fixture
def force_worker(monkeypatch):
    monkeypatch.setattr(m, "sbs_run_inline", lambda res: False)


@pytest.fixture
def shown_app(app):
    app.root.geometry("1100x800+-3000+-3000")
    app.root.deiconify()
    app.root.update()
    return app


@pytest.fixture
def two(tmp_path):
    """Two results whose tabs differ."""
    (tmp_path / "2").mkdir()
    return compare(tmp_path, *mixed_lines(90)), compare(tmp_path / "2", ["p", "q", "r"], ["p", "Q!", "r"])


class Gate:
    """Replaces build_side_by_side: every call blocks until release(res). cancel is recorded, not obeyed."""

    def __init__(self, monkeypatch):
        self.real = m.TextComparisonApp.build_side_by_side
        self.calls, self.cancels, self.threads, self.events = [], [], [], {}
        self.open = False
        monkeypatch.setattr(m.TextComparisonApp, "build_side_by_side", staticmethod(self))

    def __call__(self, res, shownum, cancel=None, limited=None):
        if threading.current_thread() is threading.main_thread():  # preview of the folder window
            return self.real(res, shownum)
        ev = self.events.setdefault(id(res), threading.Event())
        self.cancels.append(cancel)
        self.threads.append(threading.current_thread())
        self.calls.append(res)
        assert self.open or ev.wait(60), "gate never released"
        return self.real(res, shownum, None, limited)

    def release(self, res):
        self.events[id(res)].set()

    def release_all(self):
        self.open = True
        for e in list(self.events.values()):
            e.set()


@pytest.fixture
def gate(monkeypatch, force_worker):
    g = Gate(monkeypatch)
    yield g
    g.release_all()


def start(app, res, gate, calls=1):
    app._on_compare_done(res)
    select(app, app.sbs_frame)
    pump_until(app, lambda: len(gate.calls) == calls)


# ---------------------------------------------------------------------------------- same output as before

@pytest.mark.parametrize("worker", [False, True])
@pytest.mark.parametrize("name", sorted(CASES))
def test_tab_is_identical_to_the_old_code(app, tmp_path, monkeypatch, name, worker):
    old, new, col = CASES[name]()
    res = compare(tmp_path, old, new, col)
    monkeypatch.setattr(m, "sbs_run_inline", lambda res: not worker)
    app.result = res
    app._display_side_by_side(res)
    if worker:
        assert left(app) == right(app) == ""
        app._fill_side_by_side_tab()
        assert left(app) == CALC and app.diff_blocks == []
        wait_done(app, res)
    assert view_hash(app) == json.loads(GOLDEN.read_text(encoding="utf-8"))[name]
    assert app.sbs_note_var.get() == ""
    assert_read_only(app)


@pytest.mark.parametrize("name", sorted(CASES))
def test_short_lines_show_at_once_long_ones_wait_for_the_tab(shown_app, tmp_path, name):
    app = shown_app
    old, new, col = CASES[name]()
    res = compare(tmp_path, old, new, col)
    app._on_compare_done(res)
    if name in LAZY:
        assert left(app) == "" and not app._sbs_running and app._sbs_for is None
        select(app, app.sbs_frame)
        wait_done(app, res)
    else:
        assert app._sbs_for is res
    assert view_hash(app) == json.loads(GOLDEN.read_text(encoding="utf-8"))[name]


def test_inline_limits(tmp_path, monkeypatch):
    def inline(a, b):
        return m.sbs_run_inline(compare(tmp_path, a, b))
    n = m.STAT_LONG_LINE
    assert inline(["x" * (n - 1), "k"], ["y" * (n - 1), "k"])
    assert not inline(["x" * n, "k"], ["y", "k"])
    assert not inline(["x", "k"], ["y" * n, "k"])
    monkeypatch.setattr(m, "SBS_INLINE_WORK", 20)
    assert inline(["abcd"], ["vwxyz"]) and inline(["a" * 50], ["b" * 50])
    monkeypatch.setattr(m, "SBS_INLINE_WORK", 19)
    assert not inline(["abcd"], ["vwxyz"])


def test_line_numbers_after_sort_and_filter(app, tmp_path):
    """The numbers shown (and named in the notice) are those of the files, not of the sorted view."""
    base = {k: k + many_edits(rnd(1500, i), 1) for i, k in enumerate("abcd")}
    old = [base["d"], "drop me", base["b"], base["a"], base["c"]]
    new = [base["a"], many_edits(base["c"], 60), base["b"], "drop me too", base["d"]]
    po, pn = tmp_path / "o.txt", tmp_path / "n.txt"
    po.write_text("\n".join(old), encoding="utf-8")
    pn.write_text("\n".join(new), encoding="utf-8")
    o = dict(opts(po, pn), sort_on=True, filter_on=True,
             filters=[{"type": "regex", "column_pattern": "^.{50}", "condition": "contains", "value": "",
                       "case_sensitive": True}])
    res = m.compare_files(o, threading.Event())
    assert len(res["A"].lines) == len(res["B"].lines) == 4
    app.result = res
    app._display_side_by_side(res)
    app._fill_side_by_side_tab()
    wait_done(app, res)
    for w, lines in ((app.left_text, old), (app.right_text, new)):
        for row in w.get("1.0", "end-1c").splitlines():
            num, text = row.split(": ", 1)
            assert lines[int(num) - 1] == text
    assert "(line 5/2)" in app.sbs_note_var.get()


# ---------------------------------------------------------------------------------- the limit and its notice

LONG_KINDS = {
    "spread_edits": lambda: (rnd(4000, 1), many_edits(rnd(4000, 1), 200)),
    "all_different": lambda: ("[" + rnd(4000, 2) + "]", "[" + rnd(4000, 3) + "]"),
    "no_common_end": lambda: (rnd(4000, 4) + "1", rnd(4000, 5) + "2"),
    "other_length": lambda: ("[" + rnd(390, 6) + "]", "[" + rnd(350, 7) + "]"),
}


@pytest.mark.parametrize("name", sorted(LONG_KINDS))
def test_limited_line(name):
    old, new = LONG_KINDS[name]()
    full = m.char_segments(old, new)
    assert max(map(len, full)) > m.SBS_LINE_PIECES
    ls, rs, cut = m.limit_char_pieces(*full)
    assert cut
    keep = m.SBS_LINE_PIECES // 2
    for segs, before, text, line, char in ((ls, full[0], old, "removed_line", "removed_char"),
                                           (rs, full[1], new, "added_line", "added_char")):
        assert "".join(t for t, _ in segs) == text  # nothing is lost
        assert len(segs) <= m.SBS_LINE_PIECES + 1
        tail = 1 if segs[-1][1] == line else 0
        head = segs[:len(segs) - 1 - tail]
        assert head == before[:len(head)] and len(head) >= keep  # the first changes are as before
        assert segs[len(head)][1] == char
        if tail:
            assert segs[-1] == before[-1]
    # what is not coloured as changed is the same on both sides: no difference is hidden
    assert [t for t, g in ls if g == "removed_line"] == [t for t, g in rs if g == "added_line"]


def test_at_the_limit_nothing_is_cut():
    old = rnd(4000, 1)
    full = m.char_segments(old, many_edits(old, m.SBS_LINE_PIECES // 2 - 1))
    assert m.limit_char_pieces(*full) == (*full, False)


@pytest.mark.parametrize("col", [None, ","])
def test_notice_names_the_limited_lines(shown_app, tmp_path, col):
    app = shown_app
    old = ["id,text"] + [f"{i},{rnd(1500, i).replace(',', ';')}" for i in range(9)]
    new = ["id,text"] + [many_edits(s, 100) if i >= 2 else edited(s, 700) for i, s in enumerate(old[1:])]
    res = compare(tmp_path, old, new, col)
    app._on_compare_done(res)
    assert app.sbs_note_var.get() == ""
    select(app, app.sbs_frame)
    wait_done(app, res)
    app.root.update()
    note = app.sbs_note_var.get()
    assert note.startswith("⚠ 7 long lines with many changes (line 4, 5, 6, 7, 8, …)")
    assert app._sbs_note_label.winfo_ismapped()
    assert left(app).splitlines() == [f"{i:>7}: {s}" for i, s in enumerate(old, 1)]
    assert right(app).splitlines() == [f"{i:>7}: {s}" for i, s in enumerate(new, 1)]
    small = compare(tmp_path, ["a"], ["b"])
    app._on_compare_done(small)
    app.root.update()
    assert app.sbs_note_var.get() == "" and not app._sbs_note_label.winfo_ismapped()
    app._on_compare_done(res)
    wait_done(app, res)
    assert app.sbs_note_var.get() == note
    app._clear_results()
    app.root.update()
    assert app.sbs_note_var.get() == "" and not app._sbs_note_label.winfo_ismapped()


def test_limited_lines_note_text():
    assert m.limited_lines_note([]) == ""
    assert "1 long line with many changes (line 3/4)" in m.limited_lines_note([(3, 4)])


def test_split_long_pieces():
    n = m.SBS_PIECE_CHARS
    segs = [("a" * n, "x"), ("b" * (2 * n + 1), "x"), ("c" * (n + 1), ""), ("\n", "")]
    out = m.split_long_pieces(segs)
    assert out == [("a" * n, "x"), ("b" * n, "x"), ("b" * n, ("x", "piece")), ("b", "x"),
                   ("c" * n, ""), ("c", "piece"), ("\n", "")]


# ---------------------------------------------------------------------------------- the window stays responsive

@pytest.mark.parametrize("kind", ["all_different", "spread_edits"])
def test_long_lines_do_not_block_the_window(shown_app, tmp_path, kind):
    """Compared with the old way (everything at once) measured on the same machine, so a busy one does not
    matter. What keeps Tk fast is checked as well: few pieces per line and no long piece."""
    app = shown_app
    old = [rnd(20000, i) for i in range(4)]
    new = [rnd(20000, i + 50) if kind == "all_different" else many_edits(s, 600) for i, s in enumerate(old)]
    res = compare(tmp_path, old, new)
    app._on_compare_done(compare(tmp_path, ["a"], ["b"]))  # the first result also lays out the window
    select(app, app.sbs_frame)
    t = time.perf_counter()
    app._set_sbs_text(*app.build_side_by_side(res, True)[:2])
    app.root.update()
    old_way = time.perf_counter() - t
    app._display_side_by_side()  # removing all those pieces is slow too
    app.root.update()
    longest = 0
    for _ in range(2):  # the second time replaces a filled tab
        t = time.perf_counter()
        app._on_compare_done(res)
        longest = max(longest, time.perf_counter() - t)
        end = time.time() + 60
        while time.time() < end:
            t = time.perf_counter()
            app.root.tk.dooneevent(DONT_WAIT)
            longest = max(longest, time.perf_counter() - t)
            if app._sbs_for is res and end > time.time() + 1:
                end = time.time() + 0.4  # the layout after the last slice counts too
            # no sleep here: Tk's timers would then always be due and its idle callbacks never run
        assert app._sbs_for is res
    print(f"{kind}: longest block {longest:.3f}s, old way {old_way:.3f}s")
    assert longest < old_way / 5
    for w in (app.left_text, app.right_text):
        for row in (1, 4):
            pieces = [v for k, v, _ in w.dump(f"{row}.0", f"{row}.end", text=True)]
            assert len(pieces) <= m.SBS_LINE_PIECES + 2 + 20000 // m.SBS_PIECE_CHARS
            assert max(map(len, pieces)) <= m.SBS_PIECE_CHARS


def test_the_result_is_inserted_in_slices(app, tmp_path, monkeypatch, force_worker):
    res = compare(tmp_path, *normal_1k())
    monkeypatch.setattr(m, "CHAR_TAB_SLICE_SECONDS", 1e-9)
    slices, real = [], app._insert_sbs_slice
    monkeypatch.setattr(app, "_insert_sbs_slice", lambda *a: slices.append(a[-1]) or real(*a))
    app.result = res
    app._display_side_by_side(res)
    app._fill_side_by_side_tab()
    wait_done(app, res)
    assert len(slices) > 5
    assert view_hash(app) == json.loads(GOLDEN.read_text(encoding="utf-8"))["normal_1k"]
    assert_read_only(app)


# ---------------------------------------------------------------------------------- stale, repeated, cached

def test_line_number_option_is_the_one_of_the_compare(shown_app, two, force_worker):
    app, (res, _) = shown_app, two
    app.show_line_numbers.set(False)
    app._on_compare_done(res)
    app.show_line_numbers.set(True)
    select(app, app.sbs_frame)
    wait_done(app, res)
    assert left(app).startswith("row 0")


def test_new_compare_while_calculating_discards_the_old_result(shown_app, two, gate):
    app, (first, second) = shown_app, two
    start(app, first, gate)
    assert left(app) == CALC and not app._busy
    app._on_compare_done(second)
    assert gate.cancels[0].is_set()
    pump_until(app, lambda: len(gate.calls) == 2)  # the open tab is refilled for the new result
    assert gate.calls[1] is second and not gate.cancels[1].is_set()
    gate.release(first)
    pump(app)
    assert left(app) == CALC
    gate.release(second)
    wait_done(app, second)
    assert "Q!" in right(app) and "row" not in left(app) and len(app.diff_blocks) == 1


def test_old_worker_finishing_last_does_not_overwrite(shown_app, two, gate):
    app, (first, second) = shown_app, two
    start(app, first, gate)
    app._on_compare_done(second)
    pump_until(app, lambda: len(gate.calls) == 2)
    gate.release(second)
    wait_done(app, second)
    final = view(app)
    gate.release(first)
    pump(app)
    assert view(app) == final and app._sbs_for is second


def test_small_result_after_a_long_one_is_not_overwritten(shown_app, two, gate, monkeypatch):
    app, (first, second) = shown_app, two
    start(app, first, gate)
    monkeypatch.setattr(m, "sbs_run_inline", lambda res: True)
    app._on_compare_done(second)
    final = view(app)
    gate.release(first)
    pump(app)
    assert view(app) == final and "Q!" in right(app)


def test_switching_tabs_does_not_start_again_and_result_is_cached(shown_app, two, gate):
    app, (res, _) = shown_app, two
    start(app, res, gate)
    for _ in range(3):
        select(app, app.stats_frame)
        select(app, app.sbs_frame)
        assert left(app) == CALC
    app._goto_next_diff()  # nothing to go to yet
    assert app.current_diff_index == -1
    gate.release_all()
    wait_done(app, res)
    app._goto_next_diff()
    final = view(app)
    assert final[0][0][1]["current_diff"]
    select(app, app.stats_frame)
    select(app, app.sbs_frame)
    pump(app, 0.2)
    assert view(app) == final and len(gate.calls) == 1


def test_show_in_main_from_folder_dialog_while_calculating(shown_app, two, gate):
    app, (first, picked) = shown_app, two
    start(app, first, gate)
    d = m.FolderResultDialog(app, {"entries": [{"name": "pick.txt", "status": "diff", "res": picked}],
                                   "compared": 1, "single": False, "old_dir": "C:/fake/old", "new_dir": "C:/fake/new"})
    try:
        d.top.update()
        d._open_in_main()
    finally:
        d.top.destroy()
    assert app.result is picked
    gate.release_all()
    wait_done(app, picked)
    pump(app)
    assert "Q!" in right(app) and "row" not in left(app)


# ---------------------------------------------------------------------------------- clear, close, cancel, error

def test_clear_results_while_calculating(shown_app, two, gate):
    app, (res, _) = shown_app, two
    start(app, res, gate)
    app._clear_results()
    assert gate.cancels[0].is_set()
    gate.release_all()
    pump(app)
    assert left(app) == right(app) == "" and app.diff_blocks == []
    assert not app._sbs_running and app._sbs_for is None and len(gate.calls) == 1


class HeldSlices:
    """The timer of the next slice (after 5 ms) never expires by itself, however slow the machine is: the test
    decides when it may run. It is a real Tk timer, so the app cancels it as usual."""

    def __init__(self, root, monkeypatch):
        self.root, self.real_after = root, root.after
        self.jobs = {}
        monkeypatch.setattr(root, "after", self.after)

    def after(self, ms, func=None, *args):
        if ms != 5:
            return self.real_after(ms, func, *args)
        job = self.real_after(2 ** 31 - 1, func, *args)
        self.jobs[job] = func, args
        return job

    def pending(self):
        """The held timers that the app has not cancelled."""
        waiting = self.root.tk.splitlist(self.root.tk.call("after", "info"))
        return [job for job in self.jobs if job in waiting]

    def release(self):
        """Held timers that were not cancelled expire now; cancelled ones never run. A slice that one of them
        schedules is held again, so a chain that should have stopped is still there to be seen."""
        for job in self.pending():
            func, args = self.jobs.pop(job)
            self.root.after_cancel(job)
            self.real_after(0, func, *args)


@pytest.fixture
def mid_insert(shown_app, two, force_worker, monkeypatch):
    """App stopped between two slices of a finished calculation, until app.release_slices() (pump calls it)."""
    app, (res, _) = shown_app, two
    monkeypatch.setattr(m, "CHAR_TAB_SLICE_SECONDS", 1e-9)
    held = HeldSlices(app.root, monkeypatch)
    monkeypatch.setattr(app, "release_slices", held.release, raising=False)
    monkeypatch.setattr(app, "held_slices", held.pending, raising=False)
    app._on_compare_done(res)
    select(app, app.sbs_frame)
    pump_until(app, lambda: app._sbs_job)
    assert app._sbs_running and left(app) not in ("", CALC) and app.diff_blocks == []
    assert held.pending() == [app._sbs_job]
    yield app
    for job in held.pending():
        app.root.after_cancel(job)


def test_panes_cannot_be_edited_between_slices(mid_insert):
    app = mid_insert
    before = left(app)
    app.left_text.focus_force()
    app.root.update()
    app.left_text.event_generate("<Key-x>")
    app.left_text.event_generate("<<Paste>>")
    app.left_text.event_generate("<BackSpace>")
    app.root.update()
    assert left(app) == before
    assert app._sbs_running and app.held_slices() == [app._sbs_job]  # all of that was between two slices


def test_clear_results_between_slices(mid_insert):
    app = mid_insert
    app._clear_results()
    assert app.held_slices() == []  # the next slice was cancelled
    pump(app, 0.9)
    assert left(app) == right(app) == "" and app._sbs_job is None and not app._sbs_running
    assert app._sbs_for is None and app.diff_blocks == []
    assert_read_only(app)


def test_new_compare_between_slices(mid_insert, two, monkeypatch):
    app = mid_insert
    monkeypatch.setattr(m, "sbs_run_inline", lambda res: True)
    app._on_compare_done(two[1])
    assert app.held_slices() == []  # the next slice of the old result was cancelled
    final = view(app)
    pump(app, 0.9)
    assert view(app) == final and "Q!" in right(app)
    assert_read_only(app)


def test_close_between_slices(mid_insert):
    app, errs = mid_insert, []
    app.root.report_callback_exception = lambda *a: errs.append(a)
    app._on_closing()
    assert app._sbs_job is None and errs == []
    assert app.held_slices() == []  # the timer of the next slice was cancelled, not only forgotten


def test_close_while_calculating(tk_root, dialogs, two, gate, monkeypatch):
    errs = []
    monkeypatch.setattr(threading, "excepthook", lambda a: errs.append(a))
    tk_root.report_callback_exception = lambda *a: errs.append(a)
    top = tk.Toplevel(tk_root)
    top.geometry("1100x800+-3000+-3000")
    app = m.TextComparisonApp(top)
    app.parent_app = tk_root
    start(app, two[0], gate)
    app._on_closing()
    assert gate.cancels[0].is_set()
    gate.release_all()
    gate.threads[0].join(10)
    assert not gate.threads[0].is_alive() and not top.winfo_exists()
    end = time.time() + 0.4
    while time.time() < end:  # timers left behind by the closed window would fire here
        tk_root.update()
        time.sleep(0.01)
    app._poll_queue()  # a late poll must not raise either
    assert errs == []


def test_cancel_stops_the_calculation(tmp_path):
    res = compare(tmp_path, *mixed_lines(90))

    class CancelLater:
        calls = 0

        def is_set(self):
            self.calls += 1
            return self.calls > 3

    later = CancelLater()
    with pytest.raises(m.Cancelled):
        m.TextComparisonApp.build_side_by_side(res, True, later)
    assert later.calls == 4


def test_worker_exception_shows_in_the_tab_and_next_result_recovers(shown_app, two, force_worker, monkeypatch,
                                                                    dialogs, capsys):
    app, (first, second) = shown_app, two
    with monkeypatch.context() as mp:
        mp.setattr(m, "split_long_pieces", lambda segs: 1 / 0)
        app._on_compare_done(first)
        select(app, app.sbs_frame)
        # a failure is not cached (X-Y6): wait for the message, not for _sbs_for
        pump_until(app, lambda: left(app).startswith("Side by side failed") and not app._sbs_running)
    assert app._sbs_for is None
    assert left(app) == "Side by side failed: division by zero" and right(app) == ""
    assert "ZeroDivisionError" in capsys.readouterr().err
    assert dialogs["showerror"] == []
    app._on_compare_done(second)
    wait_done(app, second)
    assert "Q!" in right(app)
