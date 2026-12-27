"""X-Y5: a failed Character changes calculation is shown but not cached, so opening the tab again retries it."""
import pytest

import text_compare_tool_new as m
from test_charchg_worker import (CALC, force_worker, gate, pump, pump_until, select, shown,  # noqa: F401
                                 shown_app, two, view, wait_done)

FAILED = "Character changes failed: boom"


class Flaky:
    """Replaces m.char_change_segments: raises while .failing, otherwise runs the real function."""

    def __init__(self, monkeypatch):
        self.real, self.failing, self.calls = m.char_change_segments, True, 0
        monkeypatch.setattr(m, "char_change_segments", self)

    def __call__(self, res, cancel=None):
        self.calls += 1
        if self.failing:
            raise RuntimeError("boom")
        return self.real(res, cancel)


@pytest.fixture
def failed(shown_app, two, force_worker, monkeypatch):  # noqa: F811
    """The app with the Character changes tab open on a failure that has settled."""
    flaky = Flaky(monkeypatch)
    shown_app._on_compare_done(two[0])
    select(shown_app, shown_app.char_frame)
    pump_until(shown_app, lambda: shown(shown_app) == FAILED and not shown_app._charchg_running)
    return shown_app, flaky, two[0]


def test_reopening_tab_retries_then_caches(failed):
    app, flaky, res = failed
    flaky.failing = False
    select(app, app.stats_frame)
    select(app, app.char_frame)
    wait_done(app, res)
    assert flaky.calls == 2
    done = view(app)
    app._update_character_diff_tab(res)  # the same text and colours as a direct calculation
    assert view(app) == done and "Change 1 " in done[0]
    calls = flaky.calls
    select(app, app.stats_frame)
    select(app, app.char_frame)
    pump(app)
    assert flaky.calls == calls and view(app) == done  # success is still cached


def test_repeated_failure_is_shown_again(failed):
    app, flaky, _ = failed
    select(app, app.stats_frame)
    select(app, app.char_frame)
    pump_until(app, lambda: flaky.calls == 2 and shown(app) == FAILED and not app._charchg_running)


def test_failure_does_not_retry_by_itself(failed):
    app, flaky, _ = failed
    pump(app, 0.8)
    assert flaky.calls == 1
    assert shown(app) == FAILED and not app._charchg_running
    assert str(app.char_diff_text.cget("state")) == "disabled"


def test_failure_arriving_while_another_tab_is_open(shown_app, two, gate):  # noqa: F811
    app, res, real = shown_app, two[0], gate.real

    def boom(_):
        raise RuntimeError("boom")

    gate.real = boom
    app._on_compare_done(res)
    select(app, app.char_frame)
    pump_until(app, lambda: len(gate.calls) == 1)
    select(app, app.stats_frame)
    gate.release(res)
    pump_until(app, lambda: shown(app) == FAILED)
    pump(app)
    assert len(gate.calls) == 1
    gate.real = real
    select(app, app.char_frame)
    wait_done(app, res)
    assert len(gate.calls) == 2 and "Change 1 " in shown(app)


def test_stale_failure_is_dropped(shown_app, two, gate):  # noqa: F811
    app, (first, second), real = shown_app, two, gate.real

    def fail_first(res):
        if res is first:
            raise RuntimeError("boom")
        return real(res)

    gate.real = fail_first
    app._on_compare_done(first)
    select(app, app.char_frame)
    pump_until(app, lambda: len(gate.calls) == 1)
    app._on_compare_done(second)
    pump_until(app, lambda: len(gate.calls) == 2)
    gate.release(first)
    pump(app, 0.5)
    assert shown(app) == CALC and app._charchg_running
    gate.release(second)
    wait_done(app, second)
    assert "Q!" in shown(app) and len(gate.calls) == 2


def test_clear_then_new_compare_after_failure(failed, two):
    app, flaky, _ = failed
    app._clear_results()
    pump(app, 0.5)
    assert flaky.calls == 1 and not app._charchg_running and app._charchg_for is None  # no retry on Clear
    flaky.failing = False
    app._on_compare_done(two[1])
    wait_done(app, two[1])
    assert flaky.calls == 2 and "Q!" in shown(app)
