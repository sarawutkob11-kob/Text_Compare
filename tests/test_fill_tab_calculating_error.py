"""S-Y10: an error while "Calculating..." is put in a lazily filled tab (criteria (1)-(5); (6), the
unchanged normal path, is covered by the retry at the end and by the existing tab tests)."""
import tkinter as tk

import pytest

import text_compare_tool_new as m
from test_sbs_long_lines import (no_gc_in_workers, pump, pump_until, select, shown_app)  # noqa: F401
from test_stats_worker import compare

# case: frame, panes, running flag, cache attribute, failed prefix
TABS = {
    "sbs": ("sbs_frame", ["left_text", "right_text"], "_sbs_running", "_sbs_for", "Side by side failed: "),
    "sbs-right-pane": ("sbs_frame", ["left_text", "right_text"], "_sbs_running", "_sbs_for",
                       "Side by side failed: "),
    "character": ("char_frame", ["char_diff_text"], "_charchg_running", "_charchg_for",
                  "Character changes failed: "),
    "statistics": ("stats_frame", ["stats_text"], "_stats_running", "_stats_for", "Statistics failed: "),
}


@pytest.mark.parametrize("message_fails", [False, True], ids=["message-shown", "message-fails-too"])
@pytest.mark.parametrize("error", [tk.TclError, RuntimeError])
@pytest.mark.parametrize("tab", list(TABS))
def test_s_y10_calculating_error(shown_app, tmp_path, monkeypatch, tab, error, message_fails):
    app = shown_app
    frame_name, panes, flag, cache, failed = TABS[tab]
    frame = getattr(app, frame_name)
    for name in ("sbs_run_inline", "char_tab_run_inline", "stats_run_inline"):
        monkeypatch.setattr(m, name, lambda res: False)
    errors, workers, broken = [], [], [False]
    monkeypatch.setattr(app.root.nametowidget("."), "report_callback_exception",
                        lambda *a: errors.append(a))
    real_thread = m.threading.Thread

    def counting_thread(*args, **kwargs):
        if "_fill_" in getattr(kwargs.get("target"), "__qualname__", ""):
            workers.append(1)
        return real_thread(*args, **kwargs)

    monkeypatch.setattr(m.threading, "Thread", counting_thread)

    def check(text):
        if broken[0] and text == "Calculating...":
            raise error("calculating")
        if broken[0] and message_fails and text.startswith(failed):
            raise error("message")

    real_bulk, real_insert = app._bulk_insert, app.stats_text.insert

    def bulk(widget, segs):
        if tab == "sbs-right-pane":
            if widget is app.right_text and not segs:  # the left pane is already written
                check(app.left_text.get("1.0", "end-1c"))
        elif segs and any(widget is getattr(app, p) for p in panes):
            check(segs[0][0])
        return real_bulk(widget, segs)

    def insert(index, text, *args):
        if tab == "statistics":
            check(text)
        return real_insert(index, text, *args)

    monkeypatch.setattr(app, "_bulk_insert", bulk)
    monkeypatch.setattr(app.stats_text, "insert", insert)

    res = compare(tmp_path, ["a", "b one", "c"], ["a", "b two", "c"])
    app._set_busy(True)
    app._q.put(("done", app._on_compare_done, res))
    pump_until(app, lambda: not app._busy)
    lazy = {str(app.sbs_frame), str(app.char_frame), str(app.stats_frame)}
    other = next(t for t in app.notebook.tabs() if t not in lazy)
    select(app, other)
    pump(app)

    def open_tab():
        select(app, other)
        errors.clear()
        workers.clear()
        select(app, frame)  # a real tab switch: <<NotebookTabChanged>>
        pump(app)

    def assert_read_only():
        for name in panes:
            widget = getattr(app, name)
            assert str(widget.cget("state")) == "disabled", name
            if tab.startswith("sbs"):
                assert "Text" in widget.bindtags(), name

    broken[0] = True
    for _ in range(2):  # the second opening tries again: the failure is not cached
        open_tab()
        assert not getattr(app, flag)  # (1)
        assert not workers  # (1)
        assert getattr(app, cache) is None  # (4)
        expected = ["calculating", "message"] if message_fails else ["calculating"]
        assert [str(e[1]) for e in errors] == expected  # (3), (5)
        assert all(e[0] is error for e in errors)  # (3): TclError is not swallowed silently
        if not message_fails:  # (2)
            assert getattr(app, panes[0]).get("1.0", "end-1c") == failed + "calculating"
        assert_read_only()  # (2), (5)

    broken[0] = False
    open_tab()  # (4), (6)
    pump_until(app, lambda: getattr(app, cache) is app.result and not getattr(app, flag))
    assert len(workers) == 1
    assert not errors
    for name in panes:
        text = getattr(app, name).get("1.0", "end-1c")
        assert text and "failed" not in text and "Calculating" not in text, name
    assert_read_only()
