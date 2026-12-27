"""X-Y7 (QA): what happens around an error or around a half-inserted result: a new Compare, Clear, tab switching,
closing a child window, and a retry that fails again. All errors are injected; all data is synthetic."""
import tkinter as tk

import pytest

import text_compare_tool_new as m
from test_poll_queue_errors import FailOnce, Tab, fail_while_showing, polls, tab  # noqa: F401
from test_sbs_long_lines import no_gc_in_workers, pump, pump_until, select, shown_app, two  # noqa: F401


def slice_jobs(root):
    ids = root.tk.splitlist(root.tk.call("after", "info"))
    return [j for j in ids if "_slice" in str(root.tk.call("after", "info", j))]


def small_slices(app, monkeypatch, name):
    """Several slices, 600 ms apart, so a test can act while the insertion is certainly half done."""
    monkeypatch.setattr(m, "CHAR_TAB_SLICE_SECONDS", 1e-9)
    if name == "charchg":  # one slice is 400 pieces
        held = m.char_change_segments
        monkeypatch.setattr(m, "char_change_segments", lambda *a: held(*a) * 10)
    real_after = app.root.after
    monkeypatch.setattr(app.root, "after",
                        lambda ms, f=None, *a: real_after(600 if ms == 5 else ms, f, *a))


def expected_text(t, res):
    if t.name == "sbs":
        pieces = m.TextComparisonApp.__dict__["build_side_by_side"]
        pieces = getattr(pieces, "__func__", pieces)(res, t.app._sbs_show_nums)[0]
    else:
        pieces = m.char_change_segments(res)
    return "".join(p[0] for p in pieces)


def half_inserted(t, res, monkeypatch):
    small_slices(t.app, monkeypatch, t.name)
    t.start(res)
    t.go.set()
    job = t.flag + "_job"
    pump_until(t.app, lambda: getattr(t.app, job))
    assert t.running and t.cached is None and t.text not in ("", "Calculating...")


def assert_read_only(app):
    for w in (app.left_text, app.right_text, app.char_diff_text, app.stats_text):
        assert str(w.cget("state")) == "disabled"


@pytest.mark.parametrize("action", ["compare", "clear"])
def test_new_compare_or_clear_right_after_error(tab, two, monkeypatch, action):  # noqa: F811
    app, (first, second) = tab.app, two
    fail_while_showing(tab, first, monkeypatch)
    if action == "compare":
        app._on_compare_done(second)
        select(app, tab.frame)
        pump_until(app, lambda: tab.cached is second and not tab.running, timeout=10)
        assert "failed" not in tab.text and len(tab.text) > 20 and tab.calls == 2
    else:
        app._clear_results()
        pump(app, 0.5)
        assert tab.text == "" and tab.cached is None and not tab.running and tab.calls == 1
    assert_read_only(app)
    assert len(polls(app.root)) == 1


@pytest.mark.parametrize("tab", ["sbs", "charchg"], indirect=True)
@pytest.mark.parametrize("action", ["compare", "clear"])
def test_new_compare_or_clear_between_slices(tab, two, monkeypatch, capsys, action):  # noqa: F811
    app, (first, second) = tab.app, two
    half_inserted(tab, first, monkeypatch)
    if action == "compare":
        app._on_compare_done(second)
        select(app, tab.frame)
        pump_until(app, lambda: tab.cached is second and not tab.running, timeout=20)
        pump(app, 0.8)  # longer than the delay of the dropped slice
        assert tab.text == expected_text(tab, second)
    else:
        app._clear_results()
        pump(app, 0.9)
        assert tab.text == "" and tab.cached is None and not tab.running
    assert slice_jobs(app.root) == [] and getattr(app, tab.flag + "_job") is None
    assert_read_only(app)
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("tab", ["sbs", "charchg"], indirect=True)
def test_switching_tabs_between_slices_does_not_start_again(tab, two, monkeypatch):  # noqa: F811
    app, res = tab.app, two[0]
    half_inserted(tab, res, monkeypatch)
    for _ in range(5):
        tab.reopen()
        assert len(slice_jobs(app.root)) <= 1
    pump_until(app, lambda: tab.cached is res and not tab.running, timeout=60)
    assert tab.calls == 1 and tab.text == expected_text(tab, res)
    assert_read_only(app)


@pytest.mark.parametrize("tab", ["sbs", "charchg"], indirect=True)
def test_error_in_a_later_slice_then_retry_is_complete(tab, two, monkeypatch, capsys):  # noqa: F811
    """The failing insertion is checked to come from a later slice, not from the message handling."""
    app, res = tab.app, two[0]
    half_inserted(tab, res, monkeypatch)
    fail = tab.break_insert(monkeypatch, RuntimeError)
    pump_until(app, lambda: fail.fired, timeout=10)
    pump(app, 0.8)
    assert tab.text == tab.failed and slice_jobs(app.root) == [] and not tab.running and tab.cached is None
    assert capsys.readouterr().err.count("RuntimeError: boom") == 1
    assert_read_only(app)
    tab.reopen()
    pump_until(app, lambda: tab.cached is res and not tab.running, timeout=60)
    assert tab.text == expected_text(tab, res)


def test_retry_that_fails_again_does_not_loop_or_stick(tab, two, monkeypatch, capsys):  # noqa: F811
    app, res = tab.app, two[0]
    tab.start(res)
    owner, attr = (tab.widget, "insert") if tab.name == "stats" else (app, "_bulk_insert")
    real = getattr(owner, attr)

    def broken(*args):
        content = args[1] if tab.name == "stats" else (args[1][0][0] if args[1] else "")
        if content and content != "Calculating..." and not content.startswith(("Side by side failed",
                                                                              "Character changes failed")):
            raise tk.TclError("boom")
        return real(*args)

    monkeypatch.setattr(owner, attr, broken)
    tab.go.set()
    for attempt in (1, 2, 3):
        if attempt > 1:
            tab.reopen()
        pump_until(app, lambda: tab.calls == attempt and not tab.running, timeout=10)
        pump(app, 0.4)
        assert tab.calls == attempt and tab.cached is None
        assert capsys.readouterr().err.count("TclError: boom") == 1
        if tab.failed:
            assert tab.text == tab.failed
    assert len(polls(app.root)) == 1
    monkeypatch.setattr(owner, attr, real)
    tab.reopen()
    pump_until(app, lambda: tab.cached is res and not tab.running, timeout=10)
    assert "failed" not in tab.text and len(tab.text) > 100
    assert_read_only(app)


@pytest.mark.parametrize("tab", ["sbs"], indirect=True)
def test_error_in_the_long_line_note_allows_retry(tab, two, monkeypatch, capsys):  # noqa: F811
    """_set_sbs_note runs before the insertion, outside its try."""
    app, res = tab.app, two[0]
    tab.start(res)
    fired, real = [], app._set_sbs_note

    def broken(limited):
        if not fired:
            fired.append(1)
            raise tk.TclError("boom")
        real(limited)

    monkeypatch.setattr(app, "_set_sbs_note", broken)
    tab.go.set()
    pump_until(app, lambda: fired, timeout=10)
    pump(app)
    assert not tab.running and tab.cached is None
    assert "TclError: boom" in capsys.readouterr().err
    tab.reopen()
    pump_until(app, lambda: tab.cached is res and not tab.running, timeout=10)
    assert tab.calls == 2 and len(tab.text) > 100


@pytest.mark.parametrize("name", ["sbs", "charchg"])
def test_child_window_closed_between_slices(tk_root, dialogs, two, monkeypatch, capsys, name):  # noqa: F811
    top = tk.Toplevel(tk_root)
    top.geometry("1100x800+-3000+-3000")
    app = m.TextComparisonApp(top)
    app.parent_app = tk_root
    t = Tab(name, app, monkeypatch)
    half_inserted(t, two[0], monkeypatch)
    app._on_closing()
    parent = type("Parent", (), {"root": tk_root})
    pump(parent, 0.9)
    assert not top.winfo_exists() and tk_root.winfo_exists()
    assert slice_jobs(tk_root) == [] and polls(tk_root) == []
    assert capsys.readouterr().err == ""
