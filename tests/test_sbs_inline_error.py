"""X-Y8: an error while the Side by side tab of a small result is filled on the main thread must not stop the
rest of the result from being shown. The tab shows the failure, and opening it again retries.

Results are delivered as the worker does, through a "done" message. All errors are simulated, all data is
synthetic."""
import tkinter as tk

import pytest

import text_compare_tool_new as m
from test_sbs_long_lines import (assert_read_only, left, no_gc_in_workers, pump, pump_until, right,  # noqa: F401
                                 select, shown_app, view, wait_done)
from test_stats_worker import compare

FAILED = "Side by side failed: boom"
ERRORS = [tk.TclError, RuntimeError]


class Fail:
    """Makes one step of filling the tab raise: the calculation, or inserting real text into one pane."""

    def __init__(self, monkeypatch, app, where, error, times=1):
        self.app, self.where, self.error, self.times, self.calls = app, where, error, times, []
        owner, name = (m.TextComparisonApp, "build_side_by_side") if where == "build" else (app, "_bulk_insert")
        self.real = getattr(owner, name)
        monkeypatch.setattr(owner, name, staticmethod(self) if where == "build" else self)

    def __call__(self, *args):
        target = self.where == "build" or (args[0] is getattr(self.app, self.where) and args[1])
        if target:
            self.calls.append(args)
            if len(self.calls) <= self.times:
                raise self.error("boom")
        return self.real(*args)


@pytest.fixture
def small(tmp_path):
    """Two small results that differ in every tab; everything is filled on the main thread."""
    (tmp_path / "2").mkdir()
    found = (compare(tmp_path, ["a", "b one", "c"], ["a", "b two", "c"]),
             compare(tmp_path / "2", ["p", "q", "r", "s x", "t"], ["p", "Q!", "r", "s y", "t", "u"]))
    for res in found:
        assert m.sbs_run_inline(res) and m.char_tab_run_inline(res) and m.stats_run_inline(res)
    return found


def show(app, res):
    """Deliver a finished comparison the way the worker does."""
    app._set_busy(True)
    app._q.put(("done", app._on_compare_done, res))
    pump_until(app, lambda: not app._busy)
    pump(app)


def others(app):
    """What the rest of the window shows, Side by side excluded."""
    select(app, app.stats_frame)
    texts = [w.get("1.0", "end-1c") for w in (app.summary_text, app.unified_text, app.char_diff_text,
                                              app.stats_text)]
    rows = [app.diff_tree.item(i, "values") for i in app.diff_tree.get_children()]
    bar = [v.get() for v in (app.res_total_var, app.res_changed_var, app.res_removed_var, app.res_added_var)]
    return texts, rows, bar, app._last_run, app._input_collapsed, bool(app.encoding_info_frame.winfo_manager())


@pytest.fixture(params=["build", "left_text", "right_text"])
def where(request):
    return request.param


@pytest.mark.parametrize("error", ERRORS)
def test_rest_of_the_result_is_shown(shown_app, small, dialogs, monkeypatch, where, error):  # noqa: F811
    app, (first, second) = shown_app, small
    show(app, second)
    expected = others(app)
    show(app, first)
    assert others(app) != expected
    select(app, app.summary_text.master)
    fail = Fail(monkeypatch, app, where, error)
    show(app, second)
    assert len(fail.calls) >= 1
    assert others(app) == expected  # nothing left over from the first result
    assert app._charchg_for is second and app._stats_for is second
    assert app.status_var.get().startswith("Comparison complete") and not app._busy
    assert dialogs["showerror"] == []


@pytest.mark.parametrize("error", ERRORS)
def test_failure_is_shown_and_reported(shown_app, small, monkeypatch, capsys, where, error):  # noqa: F811
    app, res = shown_app, small[0]
    Fail(monkeypatch, app, where, error)
    show(app, res)
    assert left(app) == FAILED and right(app) == ""
    assert app._sbs_for is None and not app._sbs_running and app._sbs_job is None
    assert app.diff_blocks == [] and app.sbs_note_var.get() == ""
    assert_read_only(app)
    app._goto_next_diff()
    app._goto_prev_diff()
    assert app.current_diff_index == -1
    err = capsys.readouterr().err
    assert err.count("Traceback") == 1 and f"{error.__name__}: boom" in err


@pytest.mark.parametrize("error", ERRORS)
def test_opening_the_tab_retries_then_caches(shown_app, small, monkeypatch, where, error):  # noqa: F811
    app, res = shown_app, small[1]
    show(app, res)
    expected = view(app)
    fail = Fail(monkeypatch, app, where, error)
    show(app, res)
    assert app._sbs_for is None
    select(app, app.sbs_frame)
    wait_done(app, res)
    assert view(app) == expected and len(app.diff_blocks) > 1
    assert_read_only(app)
    app._goto_next_diff()
    assert app.current_diff_index == 0
    calls = len(fail.calls)
    select(app, app.stats_frame)
    select(app, app.sbs_frame)
    pump(app)
    assert len(fail.calls) == calls  # the success is cached


@pytest.mark.parametrize("times", [1, 99])
def test_tab_already_open_is_refilled_once(shown_app, small, monkeypatch, times):  # noqa: F811
    """An open tab is refilled after every compare, so a failure there is followed by one worker, never a loop."""
    app, (first, second) = shown_app, small
    show(app, first)
    select(app, app.sbs_frame)
    fail = Fail(monkeypatch, app, "build", RuntimeError, times)
    show(app, second)
    pump_until(app, lambda: len(fail.calls) == 2 and not app._sbs_running)
    pump(app, 0.5)
    assert len(fail.calls) == 2
    if times == 1:
        assert app._sbs_for is second and "Q!" in right(app)
    else:
        assert app._sbs_for is None and left(app) == FAILED and right(app) == ""


def test_next_compare_after_a_failure_is_normal(shown_app, small, monkeypatch):  # noqa: F811
    app, (first, second) = shown_app, small
    Fail(monkeypatch, app, "build", RuntimeError)
    show(app, first)
    show(app, second)
    assert app._sbs_for is second and "Q!" in right(app) and app.diff_blocks
