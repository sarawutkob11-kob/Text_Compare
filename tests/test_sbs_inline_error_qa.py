"""X-Y8, QA: the other ways into a failing inline Side by side: opening a file from the folder results, the
automatic Save diff after a compare, and a compare made while the tab is already open.

All errors are simulated, all data is synthetic."""
import tkinter as tk

import pytest

import text_compare_tool_new as m
from test_sbs_inline_error import ERRORS, FAILED, others, show, small  # noqa: F401
from test_sbs_long_lines import (assert_read_only, left, no_gc_in_workers, pump, pump_until, right,  # noqa: F401
                                 select, shown_app, view, wait_done)

WHERE = ["build", "left_text", "right_text"]


def fail_fill(monkeypatch, app, where, error, times=1):
    """Like test_sbs_inline_error.Fail, but leaves "Calculating..." and the failure message alone, so a
    failure that keeps happening still leaves a way to say so."""
    calls = []

    def boom():
        calls.append(where)
        if len(calls) <= times:
            raise error("boom")

    if where == "build":
        real = m.TextComparisonApp.build_side_by_side

        def build(*args):
            boom()
            return real(*args)
        monkeypatch.setattr(m.TextComparisonApp, "build_side_by_side", staticmethod(build))
    else:
        real_insert = app._bulk_insert

        def insert(widget, segs):
            if widget is getattr(app, where) and segs and segs[0][0] not in (FAILED, "Calculating..."):
                boom()
            return real_insert(widget, segs)
        monkeypatch.setattr(app, "_bulk_insert", insert)
    return calls


@pytest.mark.parametrize("error", ERRORS)
@pytest.mark.parametrize("where", WHERE)
def test_show_in_main_shows_the_rest_and_retries(shown_app, small, dialogs, monkeypatch, where, error):  # noqa: F811
    app, (first, second) = shown_app, small
    app._show_in_main(second)
    pump(app)
    expected = others(app)
    select(app, app.sbs_frame)
    expected_sbs = view(app)
    select(app, app.summary_text.master)
    app._show_in_main(first)
    pump(app)
    assert others(app) != expected
    select(app, app.summary_text.master)
    fail_fill(monkeypatch, app, where, error)
    app._show_in_main(second)
    pump(app)
    assert app.result is second and left(app) == FAILED and right(app) == ""
    assert others(app) == expected
    assert app.status_var.get() == "Showing old.txt" and not app._busy
    assert app._sbs_for is None and app.diff_blocks == []
    assert_read_only(app)
    select(app, app.sbs_frame)
    wait_done(app, second)
    assert view(app) == expected_sbs
    assert dialogs["showerror"] == []


@pytest.mark.parametrize("times", [1, 99])
@pytest.mark.parametrize("where", WHERE)
@pytest.mark.parametrize("via", ["compare", "show_in_main"])
def test_open_tab_gets_one_retry_and_never_loops(shown_app, small, monkeypatch, capsys, via, where,  # noqa: F811
                                                 times):
    app, (first, second) = shown_app, small
    show(app, first)
    select(app, app.sbs_frame)
    calls = fail_fill(monkeypatch, app, where, RuntimeError, times)
    started = []
    real_thread = m.threading.Thread

    def thread(*args, **kwargs):
        started.append(kwargs.get("target"))
        return real_thread(*args, **kwargs)
    monkeypatch.setattr(m.threading, "Thread", thread)
    if via == "compare":
        show(app, second)
    else:
        app._show_in_main(second)
    pump_until(app, lambda: started and not app._sbs_running and app._sbs_job is None and app._q.empty())
    pump(app, 1.0)
    assert len(started) == 1
    assert_read_only(app)
    if times == 1:
        assert app._sbs_for is second and "Q!" in right(app) and app.diff_blocks
    else:
        assert app._sbs_for is None and left(app) == FAILED and right(app) == "" and app.diff_blocks == []
        assert len(calls) == 2
    assert capsys.readouterr().err.count("Traceback") == (1 if times == 1 else 2)


@pytest.mark.parametrize("tab_open", [False, True])
@pytest.mark.parametrize("fmt", ["unified", "html"])
def test_auto_save_diff_still_runs(shown_app, small, dialogs, monkeypatch, tmp_path, fmt, tab_open):  # noqa: F811
    app, res = shown_app, small[1]
    app.save_diff.set(True)
    app.diff_format.set(fmt)
    saved = []
    for name, broken in (("good", False), ("bad", True)):
        path = tmp_path / f"{name}.out"
        dialogs["returns"]["asksaveasfilename"] = str(path)
        if broken:
            fail_fill(monkeypatch, app, "build", RuntimeError)
            if tab_open:
                select(app, app.sbs_frame)
        show(app, res)
        pump_until(app, lambda: not app._busy and len(dialogs["showinfo"]) == len(saved) + 1)
        saved.append(path.read_bytes())
    assert saved[0] and saved[0] == saved[1]
    assert len(dialogs["asksaveasfilename"]) == 2 and dialogs["showerror"] == []
    assert app.status_var.get() == "Diff saved"
    if tab_open:
        wait_done(app, res)
        assert "Q!" in right(app)
    else:
        assert left(app) == FAILED
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.parametrize("error", [tk.TclError, RuntimeError])
def test_compare_button_with_a_real_worker(shown_app, dialogs, monkeypatch, tmp_path, error):  # noqa: F811
    app = shown_app
    old, new = tmp_path / "old.txt", tmp_path / "new.txt"
    old.write_text("a\nb one\nc\n", encoding="utf-8")
    new.write_text("a\nb two\nc\n", encoding="utf-8")
    app.old_file_path.set(str(old))
    app.new_file_path.set(str(new))
    fail_fill(monkeypatch, app, "build", error)
    app._start_comparison()
    pump_until(app, lambda: not app._busy)
    pump(app)
    assert left(app) == FAILED
    assert app.status_var.get().startswith("Comparison complete")
    assert app.res_changed_var.get() and app._last_run == "file" and app._input_collapsed
    assert app.unified_text.get("1.0", "end-1c") and app.diff_tree.get_children()
    assert dialogs["showerror"] == []
    select(app, app.sbs_frame)
    wait_done(app, app.result)
    assert "b two" in right(app)
