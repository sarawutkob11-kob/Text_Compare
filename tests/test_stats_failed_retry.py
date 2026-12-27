"""X-Y1: a failed Statistics calculation is shown but not cached, so opening the tab again retries it."""
import pytest

import text_compare_tool_new as m
from test_stats_worker import compare, mixed_lines, oracle_text, stats_shown, wait_stats
from test_stats_worker_risks import (Gate, _release_gates, async_stats, other_tab, pump, pump_until,  # noqa: F401
                                     select_stats, shown_app)

FAILED = "Statistics failed: boom"


class Flaky:
    """Replaces m.char_statistics_text: raises while .failing, otherwise runs the real function."""

    def __init__(self, monkeypatch):
        self.real, self.failing, self.calls = m.char_statistics_text, True, 0
        monkeypatch.setattr(m, "char_statistics_text", self)

    def __call__(self, res, cancel=None):
        self.calls += 1
        if self.failing:
            raise RuntimeError("boom")
        return self.real(res, cancel)


@pytest.fixture
def failed(shown_app, tmp_path, async_stats, monkeypatch):  # noqa: F811
    """The app with the Statistics tab open on a failure that has settled."""
    flaky = Flaky(monkeypatch)
    res = compare(tmp_path, *mixed_lines(300))
    shown_app._on_compare_done(res)
    select_stats(shown_app)
    pump_until(shown_app, lambda: stats_shown(shown_app) == FAILED)
    pump(shown_app, 0.4)
    wait_stats(shown_app)
    return shown_app, flaky, res


def test_reopening_tab_retries_then_caches(failed):
    app, flaky, res = failed
    assert stats_shown(app) == FAILED
    flaky.failing = False
    app.notebook.select(other_tab(app))
    app.root.update()
    select_stats(app)
    pump_until(app, lambda: stats_shown(app) == oracle_text(res))
    assert app._stats_for is res
    calls = flaky.calls
    app.notebook.select(other_tab(app))
    app.root.update()
    select_stats(app)
    pump(app)
    assert flaky.calls == calls  # success is still cached


def test_menu_command_retries_while_tab_is_open(failed):
    app, flaky, res = failed
    flaky.failing = False
    app._show_char_statistics()
    pump_until(app, lambda: stats_shown(app) == oracle_text(res))


def test_failure_does_not_retry_by_itself(failed):
    app, flaky, _ = failed
    calls = flaky.calls
    pump(app, 0.8)
    assert flaky.calls == calls
    assert stats_shown(app) == FAILED and not app._stats_running


def test_stale_failure_is_dropped(shown_app, tmp_path, async_stats, monkeypatch):  # noqa: F811
    app = shown_app
    first = compare(tmp_path, *mixed_lines(300))
    sub = tmp_path / "second"
    sub.mkdir()
    second = compare(sub, *mixed_lines(120))
    gate = Gate(monkeypatch)
    real = gate.real

    def fail_first(res, cancel=None):
        if res is first:
            raise RuntimeError("boom")
        return real(res, cancel)

    gate.real = fail_first
    app._on_compare_done(first)
    select_stats(app)
    pump_until(app, lambda: len(gate.calls) == 1)
    app._on_compare_done(second)
    pump_until(app, lambda: len(gate.calls) == 2)
    gate.release(first)
    pump(app, 0.5)
    assert stats_shown(app) == "Calculating..." and app._stats_running
    gate.release(second)
    wait_stats(app)
    assert stats_shown(app) == oracle_text(second)
    assert app._stats_for is second


def test_inline_failure_is_retried(app, tmp_path, monkeypatch):
    flaky = Flaky(monkeypatch)
    res = app.result = compare(tmp_path, ["a", "b"], ["a", "c"])
    with pytest.raises(RuntimeError):
        app._fill_statistics_tab()
    flaky.failing = False
    app._fill_statistics_tab()
    assert stats_shown(app) == oracle_text(res)
    assert app._stats_for is res
