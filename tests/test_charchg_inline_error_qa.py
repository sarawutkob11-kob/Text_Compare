"""X-Y11, QA: the other ways into a failing inline Character changes tab: opening a file from the real folder
results dialog, the automatic Save diff after a compare, Side by side failing in the same compare, a compare made
while the tab is already open, and the Compare button with a retry that fails too.

All errors are simulated, all data is synthetic."""
import sys
import tkinter as tk

import pytest

import text_compare_tool_new as m
from test_charchg_inline_error import FAILED, Fail, error, small, where, window  # noqa: F401
from test_charchg_worker import pump, pump_until, select, shown, shown_app, view, wait_done  # noqa: F401
from test_sbs_inline_error import FAILED as SBS_FAILED
from test_sbs_inline_error import show
from test_sbs_inline_error_qa import fail_fill
from test_sbs_long_lines import left, no_gc_in_workers, right  # noqa: F401


def assert_failed(app):
    assert shown(app) == FAILED and str(app.char_diff_text.cget("state")) == "disabled"
    assert app._charchg_for is None and not app._charchg_running and app._charchg_job is None


def count_threads(monkeypatch):
    started = []
    real = m.threading.Thread

    def thread(*args, **kwargs):
        started.append(kwargs.get("target"))
        return real(*args, **kwargs)
    monkeypatch.setattr(m.threading, "Thread", thread)
    return started


def open_from_folder_dialog(app, res):
    d = m.FolderResultDialog(app, {"entries": [{"name": "pick.txt", "status": "diff", "res": res}],
                                   "compared": 1, "single": False, "old_dir": "C:/fake/old",
                                   "new_dir": "C:/fake/new"})
    try:
        d.top.update()
        d.listbox.selection_clear(0, tk.END)
        d.listbox.selection_set(0)
        d._on_select()
        d._open_in_main()
    finally:
        d.top.destroy()
    pump(app)


def test_folder_dialog_opens_the_whole_result(shown_app, small, dialogs, monkeypatch, where, error):  # noqa: F811
    app, (first, second) = shown_app, small
    open_from_folder_dialog(app, second)
    expected, expected_char = window(app), None
    select(app, app.char_frame)
    wait_done(app, second)
    expected_char = view(app)
    select(app, app.summary_text.master)
    open_from_folder_dialog(app, first)
    assert window(app)["texts"] != expected["texts"]
    Fail(monkeypatch, app, where, error)
    open_from_folder_dialog(app, second)
    assert app.result is second
    assert_failed(app)
    assert window(app) == expected
    assert dialogs["showerror"] == []
    select(app, app.char_frame)
    wait_done(app, second)
    assert view(app) == expected_char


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
            Fail(monkeypatch, app, "calc", RuntimeError)
            if tab_open:
                select(app, app.char_frame)
        show(app, res)
        pump_until(app, lambda: not app._busy and len(dialogs["showinfo"]) == len(saved) + 1)
        saved.append(path.read_bytes())
    assert saved[0] and saved[0] == saved[1]
    assert len(dialogs["asksaveasfilename"]) == 2 and dialogs["showerror"] == []
    assert app.status_var.get() == "Diff saved"
    if tab_open:
        wait_done(app, res)
        assert "ฃ!" in shown(app)
    else:
        assert_failed(app)
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.parametrize("opened", ["other", "sbs", "char"])
@pytest.mark.parametrize("via", ["compare", "show_in_main"])
def test_side_by_side_and_character_changes_fail_together(shown_app, small, dialogs, monkeypatch,  # noqa: F811
                                                          capsys, where, error, via, opened):  # noqa: F811
    app, (first, second) = shown_app, small

    def rest():
        return ([w.get("1.0", "end-1c") for w in (app.summary_text, app.unified_text, app.encoding_info_text)],
                [app.diff_tree.item(i, "values") for i in app.diff_tree.get_children()],
                [v.get() for v in (app.res_total_var, app.res_changed_var, app.res_removed_var,
                                   app.res_added_var)],
                [b.instate(["!disabled"]) for b in (app.export_btn, app.export_tab_btn)])

    show(app, second)
    expected = rest()
    show(app, first)
    assert rest() != expected
    select(app, {"other": app.summary_text.master, "sbs": app.sbs_frame, "char": app.char_frame}[opened])
    fail_fill(monkeypatch, app, "build", error)
    Fail(monkeypatch, app, where, error)
    started = count_threads(monkeypatch)
    if via == "compare":
        show(app, second)
    else:
        app._show_in_main(second)
    pump(app, 1.0)
    assert app.result is second and not app._busy
    assert rest() == expected
    assert len(started) == (0 if opened == "other" else 1)  # only the open tab is retried, once
    if opened != "sbs":
        assert app._sbs_for is None and left(app) == SBS_FAILED and right(app) == "" and app.diff_blocks == []
    if opened != "char":
        assert_failed(app)
    err = capsys.readouterr().err
    assert err.count("Traceback") == 2 and err.count(f"{error.__name__}: boom") == 2
    select(app, app.sbs_frame)
    pump_until(app, lambda: app._sbs_for is second and not app._sbs_running)
    assert "ฃ!" in right(app) and app.diff_blocks
    app._goto_next_diff()
    assert app.current_diff_index == 0
    select(app, app.char_frame)
    wait_done(app, second)
    assert "ฃ!" in shown(app)
    select(app, app.stats_frame)
    pump_until(app, lambda: app._stats_for is second and not app._stats_running)
    assert dialogs["showerror"] == []


@pytest.mark.parametrize("times", [1, 99])
@pytest.mark.parametrize("via", ["compare", "show_in_main"])
def test_open_tab_gets_one_retry_and_never_loops(shown_app, small, monkeypatch, capsys, via, times):  # noqa: F811
    app, (first, second) = shown_app, small
    show(app, first)
    select(app, app.char_frame)
    fail = Fail(monkeypatch, app, "calc", RuntimeError, times)
    started = count_threads(monkeypatch)
    if via == "compare":
        show(app, second)
    else:
        app._show_in_main(second)
    pump_until(app, lambda: started and not app._charchg_running and app._q.empty())
    pump(app, 1.0)
    assert len(started) == 1 and fail.calls == 2
    assert str(app.char_diff_text.cget("state")) == "disabled"
    if times == 1:
        assert app._charchg_for is second and "ฃ!" in shown(app)
    else:
        assert_failed(app)
    assert capsys.readouterr().err.count("Traceback") == (1 if times == 1 else 2)


@pytest.mark.parametrize("where_open", ["insert", "half"])
def test_open_tab_recovers_from_an_insert_error(shown_app, small, monkeypatch, error, where_open):  # noqa: F811
    app, (first, second) = shown_app, small
    show(app, first)
    select(app, app.char_frame)
    Fail(monkeypatch, app, where_open, error)
    started = count_threads(monkeypatch)
    show(app, second)
    wait_done(app, second)
    assert len(started) == 1 and "ฃ!" in shown(app) and FAILED not in shown(app)
    assert str(app.char_diff_text.cget("state")) == "disabled"


def test_compare_button_and_a_retry_that_fails_too(shown_app, dialogs, monkeypatch, tmp_path, error):  # noqa: F811
    app = shown_app
    old, new = tmp_path / "old.txt", tmp_path / "new.txt"
    old.write_text("a\nb one\nc\n", encoding="utf-8")
    new.write_text("a\nb two\nc\n", encoding="utf-8")
    app.old_file_path.set(str(old))
    app.new_file_path.set(str(new))
    fail = Fail(monkeypatch, app, "calc", error, times=2)
    app._start_comparison()
    pump_until(app, lambda: not app._busy)
    pump(app)
    assert_failed(app)
    assert app.status_var.get().startswith("Comparison complete")
    assert app.res_changed_var.get() and app._last_run == "file" and app._input_collapsed
    assert app.notebook.winfo_ismapped() and app.export_btn.instate(["!disabled"])
    select(app, app.char_frame)  # the retry runs in a worker and fails
    pump_until(app, lambda: fail.calls == 2 and not app._charchg_running and app._q.empty())
    pump(app)
    assert_failed(app)
    select(app, app.stats_frame)
    select(app, app.char_frame)
    wait_done(app, app.result)
    assert fail.calls == 3 and "Change 1 " in shown(app)
    assert dialogs["showerror"] == []


def test_without_a_console(shown_app, small, monkeypatch, error):  # noqa: F811
    """The exe is built with --noconsole: sys.stdout and sys.stderr are None, so reporting must not raise."""
    app, res = shown_app, small[1]
    fail = Fail(monkeypatch, app, "calc", error, times=2)
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    show(app, res)
    assert_failed(app)
    assert app.notebook.winfo_ismapped() and app.export_btn.instate(["!disabled"])
    select(app, app.char_frame)  # the failing retry prints from the worker
    pump_until(app, lambda: fail.calls == 2 and not app._charchg_running and app._q.empty())
    pump(app)
    assert_failed(app)
