"""X-Y7: an error while a worker's result is being shown must not stop _poll_queue, nor leave the tab marked as
running: later messages still arrive, opening the tab again retries, and the error is printed to stderr.

The error is injected into the widget insertion only once the worker is already calculating, so it hits the
handling of the result and not the earlier "Calculating..." text. All data is synthetic."""
import threading
import tkinter as tk

import pytest

import text_compare_tool_new as m
from test_sbs_long_lines import no_gc_in_workers, pump, pump_until, select, shown_app, two  # noqa: F401

ERRORS = [tk.TclError, RuntimeError]


class Tab:
    """One of the three tabs filled by a worker, with the calculation held until go is set."""

    def __init__(self, name, app, monkeypatch):
        self.name, self.app, self.go, self.calls = name, app, threading.Event(), 0
        self.flag = {"sbs": "_sbs", "charchg": "_charchg", "stats": "_stats"}[name]
        self.frame = {"sbs": app.sbs_frame, "charchg": app.char_frame, "stats": app.stats_frame}[name]
        self.other = app.char_frame if name == "stats" else app.stats_frame
        self.widget = {"sbs": app.left_text, "charchg": app.char_diff_text, "stats": app.stats_text}[name]
        self.failed = {"sbs": "Side by side failed: boom", "charchg": "Character changes failed: boom"}.get(name)
        owner, func = {"sbs": (m.TextComparisonApp, "build_side_by_side"), "charchg": (m, "char_change_segments"),
                       "stats": (m, "char_statistics_text")}[name]
        real = getattr(owner, func)

        def held(*args):
            self.calls += 1
            assert self.go.wait(60), "never released"
            return real(*args)

        monkeypatch.setattr(owner, func, staticmethod(held) if name == "sbs" else held)
        # only the tab under test goes through a worker
        monkeypatch.setattr(m, "sbs_run_inline", lambda res: name != "sbs")
        monkeypatch.setattr(m, "char_tab_run_inline", lambda res: name != "charchg")
        monkeypatch.setattr(m, "STATS_INLINE_PAIRS", 0 if name == "stats" else 10 ** 9)

    running = property(lambda self: getattr(self.app, self.flag + "_running"))
    cached = property(lambda self: getattr(self.app, self.flag + "_for"))
    text = property(lambda self: self.widget.get("1.0", "end-1c"))

    def start(self, res):
        self.app._on_compare_done(res)
        select(self.app, self.frame)
        pump_until(self.app, lambda: self.calls)
        assert self.running and self.text == "Calculating..."

    def break_insert(self, monkeypatch, error, nth=1, before=None):
        """Make the nth insertion of real content raise, once."""
        owner, attr = (self.widget, "insert") if self.name == "stats" else (self.app, "_bulk_insert")
        return FailOnce(monkeypatch, owner, attr, error, nth, before)

    def reopen(self):
        select(self.app, self.other)
        select(self.app, self.frame)


class FailOnce:
    def __init__(self, monkeypatch, owner, attr, error, nth=1, before=None):
        self.real, self.error, self.left, self.before = getattr(owner, attr), error, nth, before
        self.fired = False
        monkeypatch.setattr(owner, attr, self)

    def __call__(self, *args):
        if args[-1] and not self.fired:  # an empty insertion only clears the widget
            self.left -= 1
            if not self.left:
                self.fired = True
                if self.before:
                    self.before()
                raise self.error("boom")
        return self.real(*args)


def polls(root):
    """The pending _poll_queue timers."""
    ids = root.tk.splitlist(root.tk.call("after", "info"))
    return [j for j in ids if "_poll_queue" in str(root.tk.call("after", "info", j))]


@pytest.fixture(params=["sbs", "charchg", "stats"])
def tab(request, shown_app, monkeypatch):  # noqa: F811
    t = Tab(request.param, shown_app, monkeypatch)
    yield t
    t.go.set()


def fail_while_showing(tab, res, monkeypatch, error=tk.TclError, nth=1):
    tab.start(res)
    fail = tab.break_insert(monkeypatch, error, nth)
    tab.go.set()
    pump_until(tab.app, lambda: fail.fired, timeout=10)


@pytest.mark.parametrize("error", ERRORS)
def test_later_messages_still_arrive(tab, two, monkeypatch, error):  # noqa: F811
    app = tab.app
    fail_while_showing(tab, two[0], monkeypatch, error)
    app._q.put(("progress", "a later message", 42))
    pump_until(app, lambda: app.status_var.get() == "a later message", timeout=3)
    assert len(polls(app.root)) == 1  # one polling loop, not two


@pytest.mark.parametrize("error", ERRORS)
def test_tab_is_not_left_running_and_reopening_retries(tab, two, monkeypatch, error):  # noqa: F811
    app, res = tab.app, two[0]
    fail_while_showing(tab, res, monkeypatch, error)
    pump(app, 0.4)
    assert not tab.running and tab.cached is None
    assert tab.calls == 1  # no retry by itself
    tab.reopen()
    pump_until(app, lambda: tab.cached is res and not tab.running, timeout=10)
    assert tab.calls == 2 and "failed" not in tab.text and len(tab.text) > 100
    assert str(tab.widget.cget("state")) == "disabled"
    tab.reopen()
    pump(app)
    assert tab.calls == 2  # the success is cached


@pytest.mark.parametrize("error", ERRORS)
def test_error_is_printed_once(tab, two, monkeypatch, capsys, error):  # noqa: F811
    fail_while_showing(tab, two[0], monkeypatch, error)
    pump(tab.app)
    err = capsys.readouterr().err
    assert err.count("Traceback") == 1 and f"{error.__name__}: boom" in err


@pytest.mark.parametrize("tab", ["sbs", "charchg"], indirect=True)
@pytest.mark.parametrize("nth", [1, 4])
def test_partial_insertion_does_not_look_complete(tab, two, monkeypatch, capsys, nth):  # noqa: F811
    """nth=4: the error hits a later slice, which runs from its own timer and not from _poll_queue."""
    app, res = tab.app, two[0]
    monkeypatch.setattr(m, "CHAR_TAB_SLICE_SECONDS", 1e-9)
    if tab.name == "charchg":  # one slice is 400 pieces: repeat the content to get several slices
        held = m.char_change_segments
        monkeypatch.setattr(m, "char_change_segments", lambda *a: held(*a) * 10)
    fail_while_showing(tab, res, monkeypatch, nth=nth)
    pump(app)
    assert tab.text == tab.failed
    assert not tab.running and tab.cached is None and getattr(app, tab.flag + "_job") is None
    assert "TclError: boom" in capsys.readouterr().err
    for w in (app.left_text, app.right_text, app.char_diff_text):
        assert str(w.cget("state")) == "disabled" and "Text" in w.bindtags()
    assert app.right_text.get("1.0", "end-1c") == "" or tab.name != "sbs"
    tab.reopen()
    pump_until(app, lambda: tab.cached is res and not tab.running, timeout=10)
    assert "failed" not in tab.text


@pytest.mark.parametrize("error", ERRORS)
def test_error_in_progress_does_not_leave_the_app_busy(app, monkeypatch, capsys, error):
    got = []
    app._set_busy(True)
    fail = FailOnce(monkeypatch, app.progress_var, "set", error)
    app._q.put(("progress", "one", 10))
    app._q.put(("done", got.append, "result"))
    pump_until(app, lambda: fail.fired)
    pump(app)
    assert got == ["result"] and not app._busy
    assert f"{error.__name__}: boom" in capsys.readouterr().err


@pytest.mark.parametrize("child", [False, True])
@pytest.mark.parametrize("name", ["sbs", "charchg", "stats"])
def test_window_closed_while_showing(tk_root, dialogs, two, monkeypatch, capsys, name, child):  # noqa: F811
    top = tk.Toplevel(tk_root) if child else tk_root
    top.geometry("1100x800+-3000+-3000")
    top.deiconify()
    app = m.TextComparisonApp(top)
    if child:
        app.parent_app = tk_root
    tab = Tab(name, app, monkeypatch)
    tab.start(two[0])
    fail = tab.break_insert(monkeypatch, tk.TclError, before=app._on_closing)
    tab.go.set()
    pump_until(app if not child else type("Parent", (), {"root": tk_root}), lambda: fail.fired)
    if child:
        pump(type("Parent", (), {"root": tk_root}))
        assert not top.winfo_exists() and polls(tk_root) == []
    assert capsys.readouterr().err == ""
