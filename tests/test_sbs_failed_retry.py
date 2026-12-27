"""X-Y6: a failed Side by side calculation is shown but not cached, so opening the tab again retries it."""
import pytest

import text_compare_tool_new as m
from test_sbs_long_lines import (CALC, assert_read_only, force_worker, gate, left, no_gc_in_workers,  # noqa: F401
                                 pump, pump_until, right, select, shown_app, start, two, view, wait_done)

FAILED = "Side by side failed: boom"


class Flaky:
    """Replaces build_side_by_side: raises while .failing, otherwise runs the real function."""

    def __init__(self, monkeypatch):
        self.real, self.failing, self.calls = m.TextComparisonApp.build_side_by_side, True, []
        monkeypatch.setattr(m.TextComparisonApp, "build_side_by_side", staticmethod(self))

    def __call__(self, res, shownum, cancel=None, limited=None):
        self.calls.append(res)
        if self.failing:
            if limited is not None:
                limited.append((1, 1))  # a note collected before the failure must not be shown
            raise RuntimeError("boom")
        return self.real(res, shownum, cancel, limited)


def boom(res, shownum, cancel=None, limited=None):
    raise RuntimeError("boom")


def reopen(app):
    select(app, app.stats_frame)
    select(app, app.sbs_frame)


def failure_shown(app):
    return left(app) == FAILED and not app._sbs_running


@pytest.fixture
def failed(shown_app, two, force_worker, monkeypatch):  # noqa: F811
    """The app with the Side by side tab open on a failure that has settled."""
    flaky = Flaky(monkeypatch)
    shown_app._on_compare_done(two[0])
    select(shown_app, shown_app.sbs_frame)
    pump_until(shown_app, lambda: failure_shown(shown_app))
    return shown_app, flaky, two[0]


def test_reopening_tab_retries_then_caches(failed):
    app, flaky, res = failed
    flaky.failing = False
    reopen(app)
    wait_done(app, res)
    assert flaky.calls == [res, res]
    assert_read_only(app)
    done = view(app)
    L, R, blocks = flaky.real(res, app._sbs_show_nums)
    app._set_sbs_text(L, R)  # the same text, colours and groups as a direct calculation
    app.diff_blocks = blocks
    assert view(app) == done and len(blocks) > 1

    for step, block in ((app._goto_next_diff, blocks[0]), (app._goto_prev_diff, blocks[-1])):
        step()
        for w in (app.left_text, app.right_text):
            assert str(w.tag_ranges("current_diff")[0]) == f"{block[0]}.0"

    shown = view(app)
    reopen(app)
    pump(app)
    assert len(flaky.calls) == 2 and view(app) == shown  # success is still cached


def test_next_previous_difference_work_right_after_retry(failed):
    """X-Y6 (1): navigation on the state the retry itself produced, nothing re-set by the test."""
    app, flaky, res = failed
    flaky.failing = False
    reopen(app)
    wait_done(app, res)
    blocks = list(app.diff_blocks)
    assert len(blocks) > 1 and app.current_diff_index == -1
    for step, block in ((app._goto_next_diff, blocks[0]), (app._goto_prev_diff, blocks[-1])):
        step()
        for w in (app.left_text, app.right_text):
            assert str(w.tag_ranges("current_diff")[0]) == f"{block[0]}.0"


def test_repeated_failure_is_shown_again(failed):
    app, flaky, _ = failed
    reopen(app)
    pump_until(app, lambda: len(flaky.calls) == 2 and failure_shown(app))
    assert app._sbs_for is None


def test_failure_does_not_retry_by_itself(failed):
    app, flaky, _ = failed
    pump(app, 0.8)
    assert len(flaky.calls) == 1 and failure_shown(app)


def test_state_after_failure(failed):
    app = failed[0]
    assert right(app) == "" and app.diff_blocks == [] and app._sbs_for is None
    assert app.sbs_note_var.get() == "" and not app._sbs_note_label.winfo_ismapped()
    assert app._sbs_job is None
    assert_read_only(app)
    app._goto_next_diff()
    app._goto_prev_diff()
    assert app.current_diff_index == -1


def test_failure_arriving_while_another_tab_is_open(shown_app, two, gate):  # noqa: F811
    app, res, real = shown_app, two[0], gate.real
    gate.real = boom
    start(app, res, gate)
    select(app, app.stats_frame)
    gate.release(res)
    pump_until(app, lambda: failure_shown(app))
    pump(app)
    assert len(gate.calls) == 1
    gate.real = real
    gate.events[id(res)].clear()  # hold the retry
    select(app, app.sbs_frame)
    pump_until(app, lambda: len(gate.calls) == 2)
    reopen(app)
    pump(app)
    assert left(app) == CALC and len(gate.calls) == 2  # one worker at a time
    gate.release(res)
    wait_done(app, res)
    assert len(gate.calls) == 2 and "row" in left(app) and app.diff_blocks


def test_stale_failure_is_dropped_after_new_compare(shown_app, two, gate):  # noqa: F811
    app, (first, second), real = shown_app, two, gate.real
    gate.real = lambda res, *a: boom(res, *a) if res is first else real(res, *a)
    start(app, first, gate)
    app._on_compare_done(second)
    pump_until(app, lambda: second in gate.calls)
    gate.release(first)
    gate.threads[0].join(10)
    pump(app, 0.5)
    assert left(app) == CALC and app._sbs_running
    gate.release(second)
    wait_done(app, second)
    assert "Q!" in right(app) and all(c is second for c in gate.calls[1:])


def test_stale_failure_is_dropped_after_clear(shown_app, two, gate):  # noqa: F811
    app, res = shown_app, two[0]
    gate.real = boom
    start(app, res, gate)
    app._clear_results()
    gate.release(res)
    gate.threads[0].join(10)
    pump(app, 0.5)
    assert left(app) == right(app) == "" and not app._sbs_running and app._sbs_for is None
    assert len(gate.calls) == 1


def test_clear_then_new_compare_after_failure(failed, two):  # noqa: F811
    app, flaky, _ = failed
    app._clear_results()
    pump(app, 0.5)
    assert len(flaky.calls) == 1 and not app._sbs_running and left(app) == ""  # no retry on Clear
    flaky.failing = False
    app._on_compare_done(two[1])
    reopen(app)  # the results page was hidden by Clear: show the tab again
    wait_done(app, two[1])
    # the new result may be started more than once (known, harmless), but never the old one again
    assert all(c is two[1] for c in flaky.calls[1:]) and "Q!" in right(app)
