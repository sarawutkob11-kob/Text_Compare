"""Extra risk cases for the Side by side tab (long lines, worker, slices). Synthetic data only.
Fixtures and helpers come from test_sbs_long_lines."""
import threading
import time

import pytest

import text_compare_tool_new as m
from test_sbs_long_lines import (CALC, assert_read_only, force_worker, gate, left, many_edits, mid_insert, pump,  # noqa: F401
                                 pump_until, right, rnd, select, shown_app, start, two, view, wait_done,
                                 no_gc_in_workers)  # noqa: F401
from test_stats_worker import compare, mixed_lines, opts


def test_previous_and_next_difference_after_the_fill(shown_app, tmp_path, gate):
    app = shown_app
    res = compare(tmp_path, *mixed_lines(90))
    start(app, res, gate)
    app._goto_prev_diff()  # nothing yet while calculating
    app._goto_next_diff()
    assert app.current_diff_index == -1
    gate.release_all()
    wait_done(app, res)
    blocks = app.diff_blocks
    assert len(blocks) > 20
    app._goto_next_diff()
    assert app.current_diff_index == 0
    for w in (app.left_text, app.right_text):
        assert str(w.tag_ranges("current_diff")[0]) == f"{blocks[0][0]}.0"
    app._goto_prev_diff()
    assert app.current_diff_index == len(blocks) - 1  # Previous wraps from the first to the last
    for w in (app.left_text, app.right_text):
        assert str(w.tag_ranges("current_diff")[0]) == f"{blocks[-1][0]}.0"
    for _ in range(len(blocks)):
        app._goto_next_diff()
    assert app.current_diff_index == len(blocks) - 1  # a full cycle returns to the same block
    # block row numbers must be valid rows of the filled text
    rows = left(app).count("\n") + 1
    assert all(1 <= a <= b <= rows for a, b in blocks)


def test_next_difference_during_slices_is_a_noop(mid_insert):
    app = mid_insert
    app._goto_next_diff()
    app._goto_prev_diff()
    assert app.current_diff_index == -1 and not app.left_text.tag_ranges("current_diff")


@pytest.mark.parametrize("ncols", [200, 500])
def test_wide_csv_in_column_mode_with_sort_and_filter(shown_app, tmp_path, ncols):
    app = shown_app

    def row(i, tweak=False):
        cells = [str(i)] + [f"c{j}" for j in range(1, ncols)]
        if tweak:
            cells[ncols // 2] = "ZZ"
            cells[ncols - 2] = "QQ"
        return ",".join(cells)

    old = [row(i) for i in (5, 3, 9, 1, 7, 8)]
    new = [row(i, tweak=i in (3, 7)) for i in (5, 3, 9, 1, 7, 2)]
    po, pn = tmp_path / "o.csv", tmp_path / "n.csv"
    po.write_text("\n".join(old) + "\n", encoding="utf-8")
    pn.write_text("\n".join(new) + "\n", encoding="utf-8")
    o = dict(opts(po, pn, ","), sort_on=True, sort_mode="column", sort_col=1, sort_delim=",", filter_on=True,
             filters=[{"type": "column", "column_pattern": "1", "condition": "greater_than", "value": "2",
                       "case_sensitive": True}], filter_delim=",")
    res = m.compare_files(o, threading.Event())
    assert res["A"].lines and res["B"].lines
    assert not m.sbs_run_inline(res) or ncols < 200  # wide rows are not inserted on the main thread
    app._on_compare_done(res)
    select(app, app.sbs_frame)
    wait_done(app, res)
    assert app.diff_blocks
    assert "ZZ" in right(app) and "ZZ" not in left(app)
    # row numbers shown are the original file lines, whatever the sorted order is
    for w, lines in ((app.left_text, old), (app.right_text, new)):
        shown = 0
        for line in w.get("1.0", "end-1c").splitlines():
            head, _, text = line.partition(": ")
            if head.strip().isdigit():
                shown += 1
                assert 1 <= int(head) <= len(lines)
                assert lines[int(head) - 1] == text
        assert shown >= 1
    assert_read_only(app)


def test_note_wraps_at_1000px_and_stays_inside_the_window(shown_app, tmp_path):
    app = shown_app
    app.root.geometry("1000x700+-3000+-3000")
    app.root.update()
    old = ["id,text"] + [f"{i},{rnd(1500, i).replace(',', ';')}" for i in range(9)]
    new = ["id,text"] + [many_edits(s, 100) for s in old[1:]]
    res = compare(tmp_path, old, new, ",")
    app._on_compare_done(res)
    select(app, app.sbs_frame)
    wait_done(app, res)
    pump(app, 0.2)
    lab = app._sbs_note_label
    assert lab.winfo_ismapped()
    assert lab.winfo_rootx() >= app.root.winfo_rootx()
    assert lab.winfo_rootx() + lab.winfo_width() <= app.root.winfo_rootx() + app.root.winfo_width() + 2
    assert lab.winfo_height() > 0
    # the text frames are still visible under the note
    assert app.left_text.winfo_ismapped() and app.left_text.winfo_height() > 50
    assert lab.winfo_rooty() + lab.winfo_height() <= app.left_text.winfo_rooty()


def test_compare_again_while_inserting_keeps_note_of_new_result(mid_insert, tmp_path, monkeypatch):
    app = mid_insert
    small = compare(tmp_path, ["a"], ["b"])
    monkeypatch.setattr(m, "sbs_run_inline", lambda res: True)
    app._on_compare_done(small)
    pump(app, 0.9)
    assert app.sbs_note_var.get() == ""
    assert not app._sbs_note_label.winfo_ismapped()
    assert right(app).strip().endswith("b") and not app._sbs_running and app._sbs_job is None


def test_clear_results_while_calculating_then_new_result(shown_app, two, gate):
    app, (first, second) = shown_app, two
    start(app, first, gate)
    app._clear_results()
    assert left(app) == right(app) == "" and gate.cancels[0].is_set()
    app._on_compare_done(second)
    select(app, app.stats_frame)  # the results page was hidden by Clear: show the tab again
    select(app, app.sbs_frame)
    pump_until(app, lambda: len(gate.calls) >= 2)
    pump(app, 0.2)
    # the new result may be started more than once, but only the last worker is still wanted
    assert all(c is second for c in gate.calls[1:])
    assert not gate.cancels[-1].is_set()
    gate.release_all()
    wait_done(app, second)
    assert "Q!" in right(app) and "row" not in left(app)


def test_worker_exception_clears_note_and_blocks(shown_app, tmp_path, force_worker, monkeypatch, dialogs, capsys):
    app = shown_app
    res = compare(tmp_path, *mixed_lines(30))
    monkeypatch.setattr(m.TextComparisonApp, "build_side_by_side",
                        staticmethod(lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))))
    app._on_compare_done(res)
    select(app, app.sbs_frame)
    # a failure is not cached (X-Y6): wait for the message, not for _sbs_for
    pump_until(app, lambda: left(app).startswith("Side by side failed") and not app._sbs_running)
    assert app._sbs_for is None
    assert left(app) == "Side by side failed: boom"
    assert app.diff_blocks == [] and app.sbs_note_var.get() == ""
    app._goto_next_diff()
    assert app.current_diff_index == -1
    assert dialogs["showerror"] == []
    assert_read_only(app)


def test_short_lines_are_shown_at_once_without_worker_or_note(shown_app, tmp_path, monkeypatch):
    app = shown_app
    started = []
    real = threading.Thread.start
    monkeypatch.setattr(threading.Thread, "start", lambda self: started.append(self.name) or real(self))
    res = compare(tmp_path, *mixed_lines(40))
    app._on_compare_done(res)
    # the compare itself may use threads in other paths; the Side by side tab must not need the queue
    assert app._sbs_for is res and not app._sbs_running
    assert "row 0" in left(app) and app.diff_blocks
    assert app.sbs_note_var.get() == ""
    assert CALC not in left(app)
    select(app, app.sbs_frame)
    pump(app, 0.1)
    assert app._sbs_for is res
