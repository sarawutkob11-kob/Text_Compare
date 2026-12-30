"""X-PerfC: a result with more than SBS_INLINE_PAIRS changed line pairs is not put in the Side by side tab right
after the compare; the worker fills it when the tab is shown. The tab must end up as it did when it was filled at
once, and smaller results (and results with only added / removed lines) are still filled at once.

"filled at once" (the old behaviour) is got by raising SBS_INLINE_PAIRS. All data is synthetic."""
import threading

import pytest

import text_compare_tool_new as m
from test_sbs_long_lines import (CALC, Gate, HeldSlices, assert_read_only, left, no_gc_in_workers, pump,  # noqa: F401
                                 pump_until, right, select, shown_app, view, wait_done)
from test_stats_worker import compare

LIMIT = 2000


def changed(pairs):
    """Exactly `pairs` changed line pairs, each in a block of its own."""
    old, new = [], []
    for i in range(pairs):
        old += [f"keep {i}", f"old value {i}"]
        new += [f"keep {i}", f"new text {i}!"]
    return old, new


def mixed(pairs):
    """changed() with Thai text, plus blocks of only added and only removed lines, and an uneven block."""
    old, new = changed(pairs - 2)
    old[1], new[1] = "สวัสดี ครับ", "สวัสดี ค่ะ!"
    old += ["k1", "gone 1", "gone 2", "k2", "k3", "u1", "u2", "k4"]
    new += ["k1", "k2", "extra 1", "extra 2", "k3", "U1", "U2", "U3", "U4", "k4"]
    return old, new


def cmp_in(tmp_path, name, old, new):
    (tmp_path / name).mkdir()
    return compare(tmp_path / name, old, new)


@pytest.fixture
def big(tmp_path):
    res = cmp_in(tmp_path, "big", *changed(LIMIT + 1))
    assert m.sbs_paired_lines(res["ops"]) == LIMIT + 1 and m.sbs_run_inline(res)
    return res


@pytest.fixture
def small(tmp_path):
    return cmp_in(tmp_path, "small", ["p", "q", "r"], ["p", "Q!", "r"])


@pytest.fixture
def builds(monkeypatch):
    """The thread of every build_side_by_side call."""
    calls, real = [], m.TextComparisonApp.build_side_by_side

    def spy(*args):
        calls.append(threading.current_thread())
        return real(*args)

    monkeypatch.setattr(m.TextComparisonApp, "build_side_by_side", staticmethod(spy))
    return calls


def filled_at_once(app, res, monkeypatch):
    """What the tab showed before X-PerfC."""
    with monkeypatch.context() as mp:
        mp.setattr(m, "SBS_INLINE_PAIRS", 10 ** 9)
        app._on_compare_done(res)
        assert app._sbs_for is res
        return view(app)


def assert_empty(app):
    assert left(app) == right(app) == "" and app.diff_blocks == []
    assert not app._sbs_running and app._sbs_for is None and app._sbs_job is None


def assert_next_prev_do_nothing(app):
    app._goto_next_diff()
    app._goto_prev_diff()
    assert app.current_diff_index == -1
    for w in (app.left_text, app.right_text):
        assert not w.tag_ranges("current_diff")


def test_limit_is_2000():
    assert m.SBS_INLINE_PAIRS == LIMIT


def test_paired_lines_counts_only_pairs_of_replaced_blocks():
    ops = [("equal", 0, 50, 0, 50), ("delete", 50, 3000, 50, 50), ("insert", 3000, 3000, 50, 4000),
           ("replace", 3000, 3005, 4000, 4002), ("replace", 3005, 3006, 4002, 4010),
           ("replace", 3006, 3010, 4010, 4014)]
    assert m.sbs_paired_lines(ops) == 2 + 1 + 4
    assert m.sbs_paired_lines([]) == 0


def test_at_the_limit_the_tab_is_filled_at_once(shown_app, tmp_path, builds):
    app = shown_app
    res = cmp_in(tmp_path, "at", *changed(LIMIT))
    assert m.sbs_paired_lines(res["ops"]) == LIMIT
    app._on_compare_done(res)
    assert app._sbs_for is res and len(app.diff_blocks) == LIMIT
    assert builds == [threading.main_thread()]
    assert "new text 1999!" in right(app)


def test_over_the_limit_nothing_is_built_until_the_tab_is_opened(shown_app, big, builds):
    app = shown_app
    app._on_compare_done(big)
    pump(app, 0.5)
    assert_empty(app)
    assert builds == []
    assert_next_prev_do_nothing(app)


@pytest.mark.parametrize("side", ["added", "removed"])
def test_only_added_or_removed_lines_are_still_filled_at_once(shown_app, tmp_path, builds, side):
    app = shown_app
    lines = ["keep"] + [f"line {i}" for i in range(LIMIT + 500)]
    old, new = (["keep"], lines) if side == "added" else (lines, ["keep"])
    res = cmp_in(tmp_path, side, old, new)
    assert res["stats"][side] == LIMIT + 500 and m.sbs_paired_lines(res["ops"]) == 0
    app._on_compare_done(res)
    assert app._sbs_for is res and app.diff_blocks
    assert builds == [threading.main_thread()]


@pytest.mark.parametrize("numbers", [True, False])
def test_opened_tab_shows_what_filling_at_once_showed(shown_app, tmp_path, monkeypatch, builds, numbers):
    app = shown_app
    res = cmp_in(tmp_path, "mixed", *mixed(LIMIT + 1))
    assert m.sbs_paired_lines(res["ops"]) == LIMIT + 1
    app.show_line_numbers.set(numbers)
    expected = filled_at_once(app, res, monkeypatch)
    app._goto_next_diff()
    first = app.current_diff_index
    app._clear_results()
    del builds[:]

    app.show_line_numbers.set(numbers)
    app._on_compare_done(res)
    app.show_line_numbers.set(not numbers)  # the option of the compare counts
    select(app, app.sbs_frame)
    wait_done(app, res)
    assert view(app) == expected
    assert len(builds) == 1 and builds[0] is not threading.main_thread()
    assert_read_only(app)
    assert app.current_diff_index == -1
    app._goto_next_diff()
    assert app.current_diff_index == first == 0 and app.left_text.tag_ranges("current_diff")

    select(app, app.stats_frame)  # opening it again does not compute it again
    select(app, app.sbs_frame)
    pump(app, 0.3)
    assert len(builds) == 1


def test_previous_before_next_goes_to_the_last_block(shown_app, big):
    app = shown_app
    app._on_compare_done(big)
    select(app, app.sbs_frame)
    wait_done(app, big)
    assert len(app.diff_blocks) == LIMIT + 1
    app._goto_prev_diff()
    assert app.current_diff_index == LIMIT and app.left_text.tag_ranges("current_diff")


def test_tab_already_selected_at_compare_time_fills_by_itself(shown_app, big, small, builds):
    app = shown_app
    app._on_compare_done(small)
    select(app, app.sbs_frame)
    del builds[:]
    app._on_compare_done(big)
    wait_done(app, big)
    assert "new text 2000!" in right(app) and len(app.diff_blocks) == LIMIT + 1
    assert len(builds) == 1 and builds[0] is not threading.main_thread()


@pytest.fixture
def gate(monkeypatch):
    g = Gate(monkeypatch)
    yield g
    g.release_all()


@pytest.mark.parametrize("action", ["compare", "clear"])
def test_new_compare_or_clear_while_calculating(shown_app, big, small, gate, action):
    app = shown_app
    app._on_compare_done(big)
    select(app, app.sbs_frame)
    pump_until(app, lambda: len(gate.calls) == 1)
    assert left(app) == CALC
    assert_next_prev_do_nothing(app)
    if action == "compare":
        app._on_compare_done(small)
        final = view(app)
        assert app._sbs_for is small
    else:
        app._clear_results()
        assert app.result is None
    assert gate.cancels[0].is_set()
    gate.release_all()
    gate.threads[0].join(30)
    pump(app, 0.5)
    if action == "compare":
        assert view(app) == final and app._sbs_for is small
    else:
        assert_empty(app)


@pytest.fixture
def mid_insert(shown_app, big, monkeypatch):
    """The big result, stopped between two slices of the insertion."""
    app = shown_app
    monkeypatch.setattr(m, "CHAR_TAB_SLICE_SECONDS", 1e-9)
    held = HeldSlices(app.root, monkeypatch)
    monkeypatch.setattr(app, "release_slices", held.release, raising=False)
    app._on_compare_done(big)
    select(app, app.sbs_frame)
    pump_until(app, lambda: app._sbs_job)
    assert app._sbs_running and app._sbs_for is None
    assert left(app) not in ("", CALC) and "new text 2000!" not in right(app)
    yield app, held
    for job in held.pending():
        app.root.after_cancel(job)


def test_next_and_previous_wait_for_the_last_slice(mid_insert, big):
    app, held = mid_insert
    assert app.diff_blocks == []
    assert_next_prev_do_nothing(app)
    pump_until(app, lambda: held.release() or app._sbs_for is big, timeout=120)  # one held slice at a time
    assert not app._sbs_running and len(app.diff_blocks) == LIMIT + 1 and "new text 2000!" in right(app)
    app._goto_next_diff()
    assert app.current_diff_index == 0 and app.left_text.tag_ranges("current_diff")
    assert_read_only(app)


@pytest.mark.parametrize("action", ["compare", "clear"])
def test_new_compare_or_clear_between_slices(mid_insert, small, action):
    app, held = mid_insert
    if action == "compare":
        app._on_compare_done(small)
        final = view(app)
    else:
        app._clear_results()
    assert held.pending() == []
    pump(app, 0.9)
    if action == "compare":
        assert view(app) == final and app._sbs_for is small and len(app.diff_blocks) == 1
    else:
        assert_empty(app)
    assert_read_only(app)


@pytest.mark.parametrize("when", ["done", "partly filled"])
def test_result_opened_from_the_folder_window(shown_app, big, small, monkeypatch, builds, when):
    app = shown_app
    expected = filled_at_once(app, big, monkeypatch)
    app._on_compare_done(small)
    del builds[:]
    if when == "partly filled":
        monkeypatch.setattr(m, "CHAR_TAB_SLICE_SECONDS", 1e-9)
    d = m.FolderResultDialog(app, {"entries": [{"name": "pick.txt", "status": "diff", "res": big}],
                                   "compared": 1, "single": False, "old_dir": "C:/fake/old", "new_dir": "C:/fake/new"})
    try:
        # X-Perf2: 4,002 rows are over PREVIEW_INLINE_ROWS, so the preview is built in a worker
        assert d._preview_running and d.blocks == [] and d.left_text.get("1.0", "end-1c") == CALC
        if when == "partly filled":
            real_after = d.top.after  # hold each next slice, or one update() may run them all
            monkeypatch.setattr(d.top, "after", lambda ms, f=None, *a: real_after(ms if ms != 5 else 300, f, *a))
            pump_until(app, lambda: d.left_text.get("1.0", "end-1c") not in ("", CALC), timeout=60)
            assert d._preview_running and d.blocks == []
        else:
            pump_until(app, lambda: not d._preview_running, timeout=60)
            assert len(d.blocks) == LIMIT + 1
            assert "new text 2000!" in d.right_text.get("1.0", "end-1c")
        assert builds and all(t is not threading.main_thread() for t in builds)
        d._open_in_main()
        assert app.result is big
        if when == "partly filled":  # opening in the main window leaves the preview to finish
            pump_until(app, lambda: not d._preview_running, timeout=120)
            assert len(d.blocks) == LIMIT + 1
            assert "new text 2000!" in d.right_text.get("1.0", "end-1c")
    finally:
        d.top.destroy()
    assert app.result is big
    select(app, app.sbs_frame)
    wait_done(app, big)
    assert view(app) == expected
