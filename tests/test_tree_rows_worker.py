"""X-PerfD: a single-file Compare builds the Differences table rows in the worker (res["tree_rows"]) and
_fill_diff_tree takes them out of res. Every test here goes through app._start_comparison() on real files in
tmp_path (compare() / make_res() of the other test files never make "tree_rows"). All data is synthetic."""
import gc
import threading

import pytest

import text_compare_tool_new as m
from test_fill_diff_tree_tcl import SPECIALS, expected_rows, raw_rows, special_lines
from test_sbs_long_lines import pump, pump_until

BUILD = m.iter_tree_rows


def write(folder, old, new, name_old="old.txt", name_new="new.txt"):
    paths = folder / name_old, folder / name_new
    for p, lines in zip(paths, (old, new)):
        p.write_bytes("".join(x + "\n" for x in lines).encode("utf-8"))
    return paths


def choose(app, tmp_path, name, old, new, delim=None):
    d = tmp_path / name
    d.mkdir()
    po, pn = write(d, old, new)
    app.old_file_path.set(str(po))
    app.new_file_path.set(str(pn))
    app.detect_columns.set(delim is not None)
    if delim is not None:
        app.column_delimiter.set({"\t": "Tab"}.get(delim, delim))


def finish(app):
    pump_until(app, lambda: not app._busy, timeout=120)


def run(app, tmp_path, name, old, new, delim=None):
    before = app.result
    choose(app, tmp_path, name, old, new, delim)
    app._start_comparison()
    finish(app)
    assert app.result is not None and app.result is not before
    assert "tree_rows" not in app.result
    return app.result


@pytest.fixture
def callback_errors(app):
    seen = []
    app.root.report_callback_exception = lambda *a: seen.append(a)
    yield seen
    assert seen == []


@pytest.fixture
def builds(monkeypatch):
    """One entry per iter_tree_rows call: True when it ran on the main thread."""
    calls = []

    def spy(res, cancel=None):
        calls.append(threading.current_thread() is threading.main_thread())
        yield from BUILD(res, cancel)

    monkeypatch.setattr(m, "iter_tree_rows", spy)
    return calls


@pytest.fixture
def handed_over(app, monkeypatch):
    """len(res["tree_rows"]) seen by each _fill_diff_tree call (None: the key was not there)."""
    seen, real = [], app._fill_diff_tree

    def spy(res):
        seen.append(len(res["tree_rows"]) if "tree_rows" in res else None)
        real(res)

    monkeypatch.setattr(app, "_fill_diff_tree", spy)
    return seen


@pytest.mark.parametrize("delim", [None, ",", "|", "\t"])
def test_table_built_in_worker_reads_back_as_expected(app, tmp_path, dialogs, callback_errors, builds,
                                                      handed_over, delim):
    # newlines cannot be part of a line read from a file
    old, new = ([x for x in side if "\n" not in x and "\r" not in x] for side in special_lines(delim))
    res = run(app, tmp_path, "a", old, new, delim)
    want = expected_rows(res, m.MAX_TREE_ROWS)
    assert len(want) > len(SPECIALS) // 2
    assert raw_rows(app.diff_tree) == want
    assert builds == [False]  # built once, not on the main thread
    assert handed_over == [len(want)]
    assert dialogs["showerror"] == []


def test_identical_files_empty_rows_are_not_built_again(app, tmp_path, callback_errors, builds, handed_over):
    run(app, tmp_path, "same", ["a", "b"], ["a", "b"])
    assert builds == [False]  # [] from the worker must not count as "no rows yet"
    assert handed_over == [0]
    assert app.diff_tree.get_children() == ()
    assert "No differences" in app.diff_count_var.get()


@pytest.mark.parametrize("count", [19999, 20000, 20001])
def test_row_limit_boundary(app, tmp_path, callback_errors, builds, handed_over, count):
    assert m.MAX_TREE_ROWS == 20000
    res = run(app, tmp_path, "n", [f"o{i}" for i in range(count)], [f"n{i}" for i in range(count)])
    shown = min(count, 20000)
    kids = app.diff_tree.get_children()
    assert len(kids) == shown
    assert handed_over == [count]  # never more than one row past the limit
    assert str(app.diff_tree.item(kids[-1], "values")[0]) == str(shown)
    assert ("showing first 20,000 rows" in app.diff_count_var.get()) is (count > 20000)
    assert ("only the first 20,000" in app.summary_text.get("1.0", "end")) is (count > 20000)
    assert res["stats"]["total"] == count and builds == [False]


@pytest.mark.parametrize("limit", [5, 9, 10])
def test_limit_cuts_inside_a_line_with_several_rows(app, tmp_path, monkeypatch, callback_errors, handed_over, limit):
    monkeypatch.setattr(m, "MAX_TREE_ROWS", limit)
    old = ["h1,h2,h3"] + [f"a{i},b{i},c{i}" for i in range(3)]
    new = ["h1,h2,h3"] + [f"x{i},y{i},z{i}" for i in range(3)]
    res = run(app, tmp_path, "cols", old, new, ",")
    assert raw_rows(app.diff_tree) == expected_rows(res, limit)
    assert len(app.diff_tree.get_children()) == min(limit, 9)
    assert handed_over == [min(limit + 1, 9)]
    assert ("showing first" in app.diff_count_var.get()) is (limit < 9)


def run_worker_without_main_loop(app, tmp_path):
    """Start a compare and let the worker finish while the main thread serves no Tk call."""
    choose(app, tmp_path, "w", ["k,1", "a,2", "b,3"], ["k,1", "a,9", "c,3"], ",")
    others = set(threading.enumerate())
    app._start_comparison()
    worker = [t for t in threading.enumerate() if t not in others]
    assert len(worker) == 1
    worker[0].join(30)
    assert not worker[0].is_alive()
    finish(app)


def test_worker_needs_no_tk(app, tmp_path, dialogs, callback_errors, builds):
    run_worker_without_main_loop(app, tmp_path)
    assert dialogs["showerror"] == [] and builds == [False]
    assert app.result is not None and app.diff_tree.get_children()


def test_the_no_tk_check_catches_a_tk_call(app, tmp_path, dialogs, monkeypatch):
    """Control for test_worker_needs_no_tk."""
    def touches_tk(res, cancel=None):
        app.ignore_case.get()
        return BUILD(res, cancel)

    monkeypatch.setattr(m, "iter_tree_rows", touches_tk)
    run_worker_without_main_loop(app, tmp_path)
    assert len(dialogs["showerror"]) == 1 and app.result is None


class Held:
    """iter_tree_rows that stops in the worker after `after` rows until release is set."""

    def __init__(self, after=3):
        self.after, self.calls = after, 0
        self.reached, self.release = threading.Event(), threading.Event()

    def __call__(self, res, cancel=None):
        self.calls += 1
        for n, row in enumerate(BUILD(res, cancel)):  # the real generator: its cancel check is exercised
            if n == self.after:
                self.reached.set()
                assert self.release.wait(30)
            yield row


def snapshot(app):
    return (raw_rows(app.diff_tree), app.diff_count_var.get(), app.summary_text.get("1.0", "end"),
            app.unified_text.get("1.0", "end"))


OLD = [f"o{i}" for i in range(40)]
NEW = [f"n{i}" for i in range(40)]


def test_cancel_and_second_compare_while_rows_are_built(app, tmp_path, monkeypatch, dialogs, callback_errors):
    kept = run(app, tmp_path, "first", ["p", "q"], ["p", "Q"])
    shown = snapshot(app)
    held = Held()
    monkeypatch.setattr(m, "iter_tree_rows", held)
    choose(app, tmp_path, "second", OLD, NEW)
    app._start_comparison()
    pump_until(app, held.reached.is_set)
    token = app._cancel
    app._start_comparison()  # ignored while busy
    assert app._cancel is token and app._busy
    app._cancel_task()
    held.release.set()
    finish(app)
    pump(app)
    assert held.calls == 1
    assert app.status_var.get() == "Comparison cancelled"
    assert app.result is kept and snapshot(app) == shown
    assert dialogs["showerror"] == []
    monkeypatch.setattr(m, "iter_tree_rows", BUILD)
    res = run(app, tmp_path, "third", OLD, NEW)
    assert raw_rows(app.diff_tree) == expected_rows(res, m.MAX_TREE_ROWS)


def test_real_row_builder_raises_cancelled_part_way(app, tmp_path, callback_errors):
    res = run(app, tmp_path, "x", OLD, NEW)
    cancel = threading.Event()
    rows = BUILD(res, cancel)
    next(rows)
    cancel.set()
    with pytest.raises(m.Cancelled):
        next(rows)


def test_error_while_rows_are_built(app, tmp_path, monkeypatch, dialogs, callback_errors):
    kept = run(app, tmp_path, "first", ["p", "q"], ["p", "Q"])
    shown = snapshot(app)

    def broken(res, cancel=None):
        yield next(BUILD(res, cancel))
        raise ValueError("boom in rows")

    monkeypatch.setattr(m, "iter_tree_rows", broken)
    choose(app, tmp_path, "second", OLD, NEW)
    app._start_comparison()
    finish(app)
    pump(app)
    assert [a for a, _ in dialogs["showerror"]] == [("Error", "Comparison failed:\nboom in rows")]
    assert app.status_var.get() == "Error occurred"
    assert app.result is kept and snapshot(app) == shown
    monkeypatch.setattr(m, "iter_tree_rows", BUILD)
    res = run(app, tmp_path, "third", OLD, NEW)
    assert raw_rows(app.diff_tree) == expected_rows(res, m.MAX_TREE_ROWS)


@pytest.mark.parametrize("way_out", ["compare", "clear"])
def test_rows_left_by_a_display_error_are_dropped_later(app, tmp_path, monkeypatch, dialogs, callback_errors,
                                                        way_out):
    """An error before the table is filled leaves the rows in res; the next Compare or Clear must let res go."""
    def broken(res):
        raise RuntimeError("summary broke")

    with monkeypatch.context() as mp:
        mp.setattr(app, "_generate_summary", broken)
        choose(app, tmp_path, "first", OLD, NEW)
        app._start_comparison()
        finish(app)
    assert [a for a, _ in dialogs["showerror"]] == [("Error", "Error while showing results: summary broke")]
    stale = app.result
    if way_out == "compare":
        res = run(app, tmp_path, "second", ["a"], ["b"])
        assert raw_rows(app.diff_tree) == expected_rows(res, m.MAX_TREE_ROWS)
    else:
        app._clear_file_result()
        assert app.result is None
    gc.collect()
    holders = [r for r in gc.get_referrers(stale) if not type(r).__name__ == "frame"]
    assert holders == [], [type(r).__name__ for r in holders]


def test_folder_mode_does_not_build_rows_in_its_worker(app, tmp_path, monkeypatch, dialogs, callback_errors,
                                                       builds, handed_over):
    old_dir, new_dir = tmp_path / "o", tmp_path / "n"
    old_dir.mkdir()
    new_dir.mkdir()
    for name, count in (("a.txt", 30), ("b.txt", 3)):
        (old_dir / name).write_text("".join(f"o{i}\n" for i in range(count)), encoding="utf-8")
        (new_dir / name).write_text("".join(f"n{i}\n" for i in range(count)), encoding="utf-8")
    monkeypatch.setattr(app, "_show_folder_results", lambda: None)
    app.folder_mode.set(True)
    app.old_file_path.set(str(old_dir))
    app.new_file_path.set(str(new_dir))
    app.file_extension.set(".txt")
    app._start_comparison()
    finish(app)
    entries = app.folder_result["entries"]
    assert [e["status"] for e in entries] == ["diff", "diff"] and builds == []
    assert all("tree_rows" not in e["res"] for e in entries)
    for e in entries + entries[:1]:  # the first one again: the same res can be shown twice
        app._show_in_main(e["res"])
        assert raw_rows(app.diff_tree) == expected_rows(e["res"], m.MAX_TREE_ROWS)
        assert "tree_rows" not in e["res"]
    assert builds == [True] * 3 and handed_over == [None] * 3
    assert dialogs["showerror"] == []


@pytest.mark.parametrize("mode", ["single file", "folder"])
def test_s_cut_long_old_new_are_marked(app, tmp_path, monkeypatch, dialogs, callback_errors, builds, mode):
    """S-Cut on both ways into the table: rows built in the worker, and a file opened from a folder result."""
    old, new = ["o" * 300, "a", "p" * 301], ["n" * 301, "a", "q" * 300]
    want = [("o" * 300, "n" * 300 + "\u2026 (cut)"), ("p" * 300 + "\u2026 (cut)", "q" * 300)]
    if mode == "folder":
        for d, lines in (("o", old), ("n", new)):
            (tmp_path / d).mkdir()
            (tmp_path / d / "a.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        monkeypatch.setattr(app, "_show_folder_results", lambda: None)
        app.folder_mode.set(True)
        app.old_file_path.set(str(tmp_path / "o"))
        app.new_file_path.set(str(tmp_path / "n"))
        app.file_extension.set(".txt")
        app._start_comparison()
        finish(app)
        app._show_in_main(app.folder_result["entries"][0]["res"])
    else:
        run(app, tmp_path, "cut", old, new)
    assert [(v[5], v[6]) for v, _ in raw_rows(app.diff_tree)] == want
    assert builds == [mode == "folder"] and dialogs["showerror"] == []
