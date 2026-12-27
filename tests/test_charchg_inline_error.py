"""X-Y11: an error while the Character changes tab of a small result is filled on the main thread must not stop
the rest of the result from being shown. The tab shows the failure, and opening it again retries.

All errors are simulated, all data is synthetic."""
import tkinter as tk

import pytest

import text_compare_tool_new as m
from test_charchg_worker import pump, pump_until, select, shown, shown_app, view, wait_done  # noqa: F401
from test_sbs_inline_error import show
from test_sbs_long_lines import no_gc_in_workers  # noqa: F401
from test_sbs_long_lines import view as sbs_view
from test_stats_worker import compare

FAILED = "Character changes failed: boom"


class Fail:
    """Makes the first `times` fills of the tab raise: in the calculation, before the text is inserted, or
    after half of it was."""

    def __init__(self, monkeypatch, app, where, error, times=1):
        self.app, self.where, self.error, self.times, self.calls = app, where, error, times, 0
        owner, name = (m, "char_change_segments") if where == "calc" else (app, "_bulk_insert")
        self.real = getattr(owner, name)
        monkeypatch.setattr(owner, name, self)

    def __call__(self, *args):
        if self.where == "calc" or (args[0] is self.app.char_diff_text and args[1]):
            self.calls += 1
            if self.calls <= self.times:
                if self.where == "half":
                    self.real(args[0], args[1][:len(args[1]) // 2])
                raise self.error("boom")
        return self.real(*args)


@pytest.fixture(params=["calc", "insert", "half"])
def where(request):
    return request.param


@pytest.fixture(params=[tk.TclError, RuntimeError])
def error(request):
    return request.param


@pytest.fixture
def small(tmp_path):
    """Two small results that differ in every tab and in encoding; everything is filled on the main thread."""
    (tmp_path / "2").mkdir()
    found = (compare(tmp_path, ["a", "b one", "c"], ["a", "b two", "c"]),
             compare(tmp_path / "2", ["ก", "ข", "ค", "ง x", "จ"], ["ก", "ฃ!", "ค", "ง y", "จ", "ฉ"],
                     encoding="cp874"))
    for res in found:
        assert m.sbs_run_inline(res) and m.char_tab_run_inline(res) and m.stats_run_inline(res)
    return found


def window(app):
    """What the window shows, Character changes excluded."""
    select(app, app.stats_frame)
    seen = dict(
        texts=[w.get("1.0", "end-1c") for w in (app.summary_text, app.unified_text, app.stats_text,
                                                app.encoding_info_text)],
        sbs=sbs_view(app),
        rows=[app.diff_tree.item(i, "values") for i in app.diff_tree.get_children()],
        bar=[v.get() for v in (app.res_total_var, app.res_changed_var, app.res_removed_var, app.res_added_var,
                               app.res_time_var)],
        encoding_shown=bool(app.encoding_info_frame.winfo_manager()),
        results_shown=bool(app.notebook.winfo_ismapped()),
        export=[b.instate(["!disabled"]) for b in (app.export_btn, app.export_tab_btn)],
        last_run=app._last_run, collapsed=app._input_collapsed, busy=app._busy, status=app.status_var.get())
    select(app, app.summary_text.master)
    return seen


def test_first_compare_shows_the_result(shown_app, small, dialogs, monkeypatch, where, error):  # noqa: F811
    app, res = shown_app, small[1]
    assert not app.notebook.winfo_ismapped()
    fail = Fail(monkeypatch, app, where, error)
    show(app, res)
    assert fail.calls >= 1 and shown(app) == FAILED
    after = window(app)
    assert after["results_shown"] and after["export"] == [True, True] and after["collapsed"]
    assert app._stats_for is res and app._sbs_for is res
    assert dialogs["showerror"] == []
    show(app, res)  # the same compare without the error
    assert window(app) == after


@pytest.mark.parametrize("via", ["compare", "show_in_main"])
def test_nothing_is_left_of_the_previous_result(shown_app, small, dialogs, monkeypatch, where, error,  # noqa: F811
                                                via):
    app, (first, second) = shown_app, small

    def deliver(res):
        if via == "compare":
            show(app, res)
        else:
            app._show_in_main(res)
            pump(app)

    deliver(second)
    expected = window(app)
    deliver(first)
    before = window(app)
    assert all(before[k] != expected[k] for k in ("texts", "sbs", "rows", "bar"))
    assert all(a != b for a, b in zip(before["texts"], expected["texts"]))  # the encoding text included
    Fail(monkeypatch, app, where, error)
    deliver(second)
    assert shown(app) == FAILED
    assert window(app) == expected
    assert dialogs["showerror"] == []


def test_failure_is_read_only_not_cached_and_reported(shown_app, small, monkeypatch, capsys, where,  # noqa: F811
                                                      error):
    app, (first, second) = shown_app, small
    show(app, first)
    fail = Fail(monkeypatch, app, where, error)
    show(app, second)
    calls = fail.calls
    pump(app, 0.5)
    assert fail.calls == calls  # no retry while the tab is closed
    assert view(app) == (FAILED, {t: [] for t in view(app)[1]})
    assert str(app.char_diff_text.cget("state")) == "disabled"
    assert app._charchg_for is None and not app._charchg_running and app._charchg_job is None
    err = capsys.readouterr().err
    assert err.count("Traceback") == 1 and f"{error.__name__}: boom" in err


def test_opening_the_tab_retries_then_caches(shown_app, small, monkeypatch, where, error):  # noqa: F811
    app, res = shown_app, small[1]
    show(app, res)
    expected = view(app)
    fail = Fail(monkeypatch, app, where, error)
    show(app, res)
    assert app._charchg_for is None
    select(app, app.char_frame)
    wait_done(app, res)
    assert view(app) == expected and "Change 1 " in shown(app)
    assert str(app.char_diff_text.cget("state")) == "disabled"
    calls = fail.calls
    select(app, app.stats_frame)
    select(app, app.char_frame)
    pump(app)
    assert fail.calls == calls  # the success is cached


@pytest.mark.parametrize("times", [1, 99])
def test_tab_already_open_is_refilled_once(shown_app, small, monkeypatch, times):  # noqa: F811
    """An open tab is refilled after every compare, so a failure there is followed by one worker, never a loop."""
    app, (first, second) = shown_app, small
    show(app, first)
    select(app, app.char_frame)
    fail = Fail(monkeypatch, app, "calc", RuntimeError, times)
    show(app, second)
    pump_until(app, lambda: fail.calls == 2 and not app._charchg_running)
    pump(app, 0.5)
    assert fail.calls == 2
    if times == 1:
        assert app._charchg_for is second and "ฃ!" in shown(app)
    else:
        assert app._charchg_for is None and shown(app) == FAILED


def test_next_compare_and_clear_after_a_failure_are_normal(shown_app, small, monkeypatch):  # noqa: F811
    app, (first, second) = shown_app, small
    fail = Fail(monkeypatch, app, "calc", RuntimeError)
    show(app, first)
    show(app, second)
    assert app._charchg_for is second and "ฃ!" in shown(app)
    fail.times = 99
    show(app, first)
    assert shown(app) == FAILED
    app._clear_results()
    pump(app)
    assert shown(app) == "" and app._charchg_for is None
