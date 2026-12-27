"""Risk cases for the Statistics tab worker: re-compare while calculating, tab switching, closing the window,
"Show in main" from the folder dialog, worker failure, and equality with the original algorithm.

The worker is replaced by a gated wrapper around the real function so each test decides when it finishes."""
import threading
import time
import tkinter as tk

import pytest

import text_compare_tool_new as m
from test_stats_worker import compare, mixed_lines, oracle_text, stats_shown, wait_stats


@pytest.fixture
def async_stats(monkeypatch):
    monkeypatch.setattr(m, "STATS_INLINE_PAIRS", 0)


_GATES = []


@pytest.fixture(autouse=True)
def _release_gates():
    """A failing test must not leave a worker blocked on its gate for the rest of the suite."""
    yield
    for g in _GATES:
        g.release_all()
    _GATES.clear()


class Gate:
    """Replaces m.char_statistics_text: every call blocks until release(res) (or release_all)."""

    def __init__(self, monkeypatch, honour_cancel=False):
        self.real = m.char_statistics_text
        self.events = {}
        self.calls = []
        self.honour_cancel = honour_cancel
        self.lock = threading.Lock()
        monkeypatch.setattr(m, "char_statistics_text", self)
        _GATES.append(self)

    def _ev(self, res):
        with self.lock:
            return self.events.setdefault(id(res), threading.Event())

    def __call__(self, res, cancel=None):
        self.calls.append(res)
        assert self._ev(res).wait(120), "gate never released"
        return self.real(res, cancel if self.honour_cancel else None)

    def release(self, res):
        self._ev(res).set()

    def release_all(self):
        with self.lock:
            for e in self.events.values():
                e.set()
        for r in self.calls:
            self._ev(r).set()


@pytest.fixture
def shown_app(app):
    """The app on screen (off-screen position) so notebook tab changes emit <<NotebookTabChanged>>."""
    app.root.geometry("1100x800+-3000+-3000")
    app.root.deiconify()
    app.root.update()
    return app


def pump(app, seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        app.root.update()
        time.sleep(0.01)


def pump_until(app, cond, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        app.root.update()
        if cond():
            return
        time.sleep(0.01)
    raise AssertionError("condition not reached")


APP_CALLBACKS = ("_poll_queue", "_on_tab_changed", "_fit_card_fill_pady", "_on_root_resized",
                 "_schedule_placeholder_image", "_sync_", "_apply_")


def pump_root(root, seconds):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.01)


def other_tab(app):
    return next(t for t in app.notebook.tabs() if t != str(app.stats_frame))


def select_stats(app):
    app.notebook.select(app.stats_frame)
    app.root.update()


# ---------------------------------------------------------------- (a) re-compare while "Calculating..."
@pytest.mark.parametrize("honour_cancel", [False, True])
def test_a_new_compare_while_calculating_discards_old_result(shown_app, tmp_path, async_stats, monkeypatch,
                                                             honour_cancel):
    app = shown_app
    gate = Gate(monkeypatch, honour_cancel)
    first = compare(tmp_path, *mixed_lines(300))
    sub = tmp_path / "second"
    sub.mkdir()
    second = compare(sub, ["p", "q", "r"] * 40, ["p", "Q!", "r"] * 40)
    assert oracle_text(first) != oracle_text(second)

    app._on_compare_done(first)
    select_stats(app)
    pump_until(app, lambda: stats_shown(app) == "Calculating..." and app._stats_running)
    assert len(gate.calls) == 1

    app._on_compare_done(second)           # user presses Compare again while the old worker is blocked
    assert not app._stats_running or app._stats_for is None
    pump_until(app, lambda: len(gate.calls) == 2)  # the selected tab refills for the new result
    assert gate.calls[1] is second
    assert stats_shown(app) == "Calculating..."

    gate.release(first)                    # stale worker finishes first: its text must never show
    pump(app, 0.5)
    assert stats_shown(app) == "Calculating..."
    assert app._stats_for is not first
    gate.release(second)
    wait_stats(app)
    assert stats_shown(app) == oracle_text(second)
    assert app._stats_for is second


def test_a_stale_worker_cannot_overwrite_after_new_result_is_final(shown_app, tmp_path, async_stats, monkeypatch):
    app = shown_app
    gate = Gate(monkeypatch)
    first = compare(tmp_path, *mixed_lines(300))
    sub = tmp_path / "second"
    sub.mkdir()
    second = compare(sub, ["a", "b"] * 30, ["a", "c"] * 30)
    app._on_compare_done(first)
    select_stats(app)
    pump_until(app, lambda: len(gate.calls) == 1)
    app._on_compare_done(second)
    pump_until(app, lambda: len(gate.calls) == 2)
    gate.release(second)
    wait_stats(app)
    final = stats_shown(app)
    assert final == oracle_text(second)
    gate.release(first)                    # old worker posts after the new result is already shown
    pump(app, 0.5)
    assert stats_shown(app) == final
    assert app._stats_for is second


# ---------------------------------------------------------------- (b) tab switching while calculating
def test_b_switching_tabs_away_and_back_does_not_start_second_worker(shown_app, tmp_path, async_stats, monkeypatch):
    app = shown_app
    gate = Gate(monkeypatch)
    res = compare(tmp_path, *mixed_lines(300))
    app._on_compare_done(res)
    select_stats(app)
    pump_until(app, lambda: len(gate.calls) == 1)
    for _ in range(4):
        app.notebook.select(other_tab(app))
        app.root.update()
        select_stats(app)
        assert stats_shown(app) == "Calculating..."
    pump(app, 0.2)
    assert len(gate.calls) == 1
    gate.release_all()
    wait_stats(app)
    assert stats_shown(app) == oracle_text(res)
    assert len(gate.calls) == 1
    # back on the finished tab: cached, no new worker
    app.notebook.select(other_tab(app))
    select_stats(app)
    pump(app, 0.2)
    assert len(gate.calls) == 1
    assert stats_shown(app) == oracle_text(res)


def test_b_text_not_cleared_to_empty_when_leaving_tab(shown_app, tmp_path, async_stats, monkeypatch):
    app = shown_app
    gate = Gate(monkeypatch)
    res = compare(tmp_path, *mixed_lines(300))
    app._on_compare_done(res)
    select_stats(app)
    pump_until(app, lambda: len(gate.calls) == 1)
    app.notebook.select(other_tab(app))
    gate.release_all()
    pump_until(app, lambda: app._stats_for is res)     # result lands while another tab is shown
    assert stats_shown(app) == oracle_text(res)


# ---------------------------------------------------------------- (c) closing the window while calculating
def _thread_errors(monkeypatch, *roots):
    """Collect worker-thread exceptions and Tk callback exceptions (which Tk only prints)."""
    errs = []
    monkeypatch.setattr(threading, "excepthook", lambda a: errs.append(a))
    for r in roots:
        r.report_callback_exception = lambda *a: errs.append(a)
    return errs


@pytest.mark.parametrize("honour_cancel", [False, True])
def test_c_close_while_calculating_no_error_no_stuck_thread(shown_app, tmp_path, async_stats, monkeypatch,
                                                            honour_cancel):
    app = shown_app
    errs = _thread_errors(monkeypatch, app.root)
    gate = Gate(monkeypatch, honour_cancel)
    res = compare(tmp_path, *mixed_lines(600, changed_every=1))
    before = {t for t in threading.enumerate()}
    app._on_compare_done(res)
    select_stats(app)
    pump_until(app, lambda: len(gate.calls) == 1)
    workers = [t for t in threading.enumerate() if t not in before and t is not threading.current_thread()]
    assert workers
    cancel_ev = app._stats_cancel
    app._on_closing()
    assert cancel_ev.is_set()
    with pytest.raises(tk.TclError):
        app.root.winfo_exists()
    gate.release_all()
    for t in workers:
        t.join(10)
        assert not t.is_alive(), "statistics worker still running after close"
    assert errs == []


def test_c_close_with_parent_app_child_window(tk_root, dialogs, tmp_path, async_stats, monkeypatch):
    errs = _thread_errors(monkeypatch, tk_root)
    gate = Gate(monkeypatch)
    tk_root.geometry("300x200+-3000+-3000")
    child = tk.Toplevel(tk_root)
    child.geometry("1100x800+-3000+-3000")
    app = m.TextComparisonApp(child)
    app.parent_app = tk_root
    tk_root.withdraw()
    res = compare(tmp_path, *mixed_lines(300))
    before = set(threading.enumerate())
    app._on_compare_done(res)
    select_stats(app)
    pump_until(app, lambda: len(gate.calls) == 1)
    workers = [t for t in threading.enumerate() if t not in before]
    app._on_closing()
    assert tk_root.state() == "normal"           # parent shown again
    assert not child.winfo_exists()              # the parent interpreter lives on: 0, not TclError
    gate.release_all()
    for t in workers:
        t.join(10)
        assert not t.is_alive()
    pump_root(tk_root, 0.6)                       # timers left behind by the child would fire here
    leftovers = [tk_root.tk.call("after", "info", j) for j in tk_root.tk.splitlist(tk_root.tk.call("after", "info"))]
    assert not [x for x in leftovers if any(k in str(x) for k in APP_CALLBACKS)], leftovers
    assert errs == []


def test_c_close_with_stub_parent_app(shown_app, tmp_path, async_stats, monkeypatch):
    class Parent:
        shown = 0

        def deiconify(self):
            Parent.shown += 1

    app = shown_app
    gate = Gate(monkeypatch)
    app.parent_app = Parent()
    res = compare(tmp_path, *mixed_lines(300))
    app._on_compare_done(res)
    select_stats(app)
    pump_until(app, lambda: len(gate.calls) == 1)
    app._on_closing()
    assert Parent.shown == 1
    gate.release_all()


def test_c_close_when_parent_deiconify_raises_still_destroys(shown_app, tmp_path, async_stats, monkeypatch):
    class Parent:
        def deiconify(self):
            raise tk.TclError("parent already gone")

    app = shown_app
    app.parent_app = Parent()
    app._on_closing()
    with pytest.raises(tk.TclError):
        app.root.winfo_exists()


def test_c_posted_result_after_close_is_harmless(shown_app, tmp_path, async_stats, monkeypatch):
    """The worker may still put its message in the queue after the window is gone: nothing polls it."""
    app = shown_app
    gate = Gate(monkeypatch)
    res = compare(tmp_path, *mixed_lines(300))
    app._on_compare_done(res)
    select_stats(app)
    pump_until(app, lambda: len(gate.calls) == 1)
    app._on_closing()
    gate.release_all()
    end = time.time() + 5
    while time.time() < end and app._q.empty():
        time.sleep(0.02)
    # a late poll (e.g. a timer that was already running) must not raise anything other than the handled TclError
    app._poll_queue()


# ---------------------------------------------------------------- (d) "Show in main" while calculating
def test_d_show_in_main_from_folder_dialog_while_calculating(shown_app, tmp_path, async_stats, monkeypatch):
    app = shown_app
    gate = Gate(monkeypatch)
    first = compare(tmp_path, *mixed_lines(300))
    sub = tmp_path / "second"
    sub.mkdir()
    picked = compare(sub, ["k1", "k2", "k3"] * 30, ["k1", "K2?", "k3"] * 30)
    assert oracle_text(first) != oracle_text(picked)
    fres = {"entries": [{"name": "pick.txt", "status": "diff", "res": picked}], "compared": 1, "single": False,
            "old_dir": "C:/fake/old", "new_dir": "C:/fake/new"}

    app._on_compare_done(first)
    select_stats(app)
    pump_until(app, lambda: len(gate.calls) == 1)
    assert stats_shown(app) == "Calculating..."

    d = m.FolderResultDialog(app, fres)
    try:
        d.top.update()
        d.listbox.selection_clear(0, tk.END)
        d.listbox.selection_set(0)
        d._on_select()
        d._open_in_main()
    finally:
        try:
            d.top.destroy()
        except tk.TclError:
            pass
    assert app.result is picked
    gate.release(first)                      # the old worker must not leak its text into the new result
    pump(app, 0.4)
    assert stats_shown(app) != oracle_text(first)
    pump_until(app, lambda: len(gate.calls) == 2)
    gate.release(picked)
    wait_stats(app)
    assert stats_shown(app) == oracle_text(picked)
    assert app._stats_for is picked


def test_d_show_in_main_when_busy_keeps_running_stats(shown_app, tmp_path, async_stats, monkeypatch):
    app = shown_app
    gate = Gate(monkeypatch)
    first = compare(tmp_path, *mixed_lines(300))
    other = compare(tmp_path, ["a"], ["b"])
    app._on_compare_done(first)
    select_stats(app)
    pump_until(app, lambda: len(gate.calls) == 1)
    app._busy = True
    app._show_in_main(other)                 # refused while a task is running: stats untouched
    assert app.result is first
    assert app._stats_running
    app._busy = False
    gate.release_all()
    wait_stats(app)
    assert stats_shown(app) == oracle_text(first)


# ---------------------------------------------------------------- (e) worker raises
def test_e_worker_exception_shows_failure_text(shown_app, tmp_path, async_stats, monkeypatch, capsys):
    app = shown_app

    def boom(res, cancel=None):
        raise ValueError("bad <thing>")

    monkeypatch.setattr(m, "char_statistics_text", boom)
    res = compare(tmp_path, *mixed_lines(300))
    app._on_compare_done(res)
    select_stats(app)
    pump_until(app, lambda: not app._stats_running)
    assert stats_shown(app) == "Statistics failed: bad <thing>"
    assert not app._stats_running
    assert app._stats_for is not res   # X-Y1: a failure is shown but not cached (was: `is res`)
    assert "ValueError" in capsys.readouterr().err   # traceback logged


def test_e_next_result_recovers_after_failure(shown_app, tmp_path, async_stats, monkeypatch):
    app = shown_app
    real = m.char_statistics_text
    monkeypatch.setattr(m, "char_statistics_text", lambda res, cancel=None: (_ for _ in ()).throw(RuntimeError("x")))
    first = compare(tmp_path, *mixed_lines(300))
    app._on_compare_done(first)
    select_stats(app)
    pump_until(app, lambda: stats_shown(app).startswith("Statistics failed"))
    monkeypatch.setattr(m, "char_statistics_text", real)
    sub = tmp_path / "second"
    sub.mkdir()
    second = compare(sub, *mixed_lines(120))
    app._on_compare_done(second)
    pump_until(app, lambda: stats_shown(app) == oracle_text(second))


def test_e_inline_exception_does_not_leave_calculating(shown_app, tmp_path, monkeypatch):
    """Small results run on the main thread: an exception there propagates (nothing is left 'Calculating...')."""
    app = shown_app
    res = compare(tmp_path, ["a", "b"], ["a", "c"])
    app.result = res
    monkeypatch.setattr(m, "char_statistics_text", lambda r, cancel=None: (_ for _ in ()).throw(RuntimeError("x")))
    with pytest.raises(RuntimeError):
        app._fill_statistics_tab()
    assert not app._stats_running
    assert stats_shown(app) != "Calculating..."


# ---------------------------------------------------------------- (f) identical to the original algorithm
def _scenarios():
    return {
        "inline_small": lambda: ([f"l{i} a,b" for i in range(10)], [f"l{i} a;b!" for i in range(10)]),
        "inline_at_limit": lambda: mixed_lines(150, changed_every=3),          # exactly 50 changed pairs
        "async_just_over_limit": lambda: mixed_lines(153, changed_every=3),    # 51 changed pairs
        "async_large": lambda: mixed_lines(900, changed_every=2),
        "thai_async": lambda: ([f"สวัสดี {i} ครับ" for i in range(80)], [f"สวัสดี {i} ค่ะ!" for i in range(80)]),
        "removed_only": lambda: ([f"x{i}" for i in range(80)], ["x0"]),
        "whitespace_changes": lambda: ([f"a b {i}" for i in range(80)], [f"a\tb  {i}" for i in range(80)]),
    }


@pytest.mark.parametrize("name", sorted(_scenarios()))
def test_f_tab_text_equals_original_algorithm(shown_app, tmp_path, name):
    app = shown_app
    old, new = _scenarios()[name]()
    res = compare(tmp_path, old, new)
    app._on_compare_done(res)
    select_stats(app)
    pump_until(app, lambda: stats_shown(app) not in ("", "Calculating..."))
    wait_stats(app)
    assert stats_shown(app) == oracle_text(res)
    assert app._stats_for is res


def test_f_inline_threshold_boundary(shown_app, tmp_path):
    app = shown_app
    at = compare(tmp_path, *mixed_lines(150, changed_every=3))
    assert m.stat_pair_count(at["ops"]) == m.STATS_INLINE_PAIRS == 50
    app.result = at
    app._fill_statistics_tab()
    assert not app._stats_running                       # inline: final text at once, never "Calculating..."
    assert stats_shown(app) == oracle_text(at)
    sub = tmp_path / "over"
    sub.mkdir()
    over = compare(sub, *mixed_lines(153, changed_every=3))
    assert m.stat_pair_count(over["ops"]) == 51
    app.result = over
    app._stats_for = None
    app._fill_statistics_tab()
    assert app._stats_running and stats_shown(app) == "Calculating..."
    wait_stats(app)
    assert stats_shown(app) == oracle_text(over)


def test_f_repeat_runs_are_deterministic(shown_app, tmp_path, async_stats):
    app = shown_app
    res = compare(tmp_path, *mixed_lines(400, changed_every=2))
    app.result = res
    outs = set()
    for _ in range(4):
        app._stats_for = None
        app._fill_statistics_tab()
        wait_stats(app)
        outs.add(stats_shown(app))
    assert outs == {oracle_text(res)}
