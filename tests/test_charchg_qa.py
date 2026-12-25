"""QA additions for the Character changes worker: more golden cases (golden/char_tab_qa.json made with the
code of commit a2915ea), empty / single line / no difference files, big column block, cancel latency,
a new compare while the result is being inserted in slices. All data is synthetic."""
import json
import threading
import time
from pathlib import Path

import pytest

import text_compare_tool_new as m
from test_charchg_worker import (CALC, CASES, force_worker, gate, mid_insert, pump, pump_until, rnd, select,  # noqa: F401
                                 shown, shown_app, two, view, view_hash, wait_done)
from test_stats_worker import compare, mixed_lines, opts, wait_stats

GOLDEN = Path(__file__).parent / "golden" / "char_tab_qa.json"


def col_block(ncols, n=398):
    h = "h" + ",c" * ncols
    old = [h] + [",".join(f"o{i}_{k}" for k in range(ncols)) for i in range(n)] + ["end"]
    new = [h] + [",".join(f"n{i}_{k}" if k % 2 else f"o{i}_{k}" for k in range(ncols)) for i in range(n)] + ["end"]
    return old, new, ","


def mixed_long_short():
    o, n = [], []
    for i in range(12):
        a = rnd(40 + i, i)
        o.append(a)
        n.append(a[:10] + "Q" + a[11:] if i % 2 else rnd(3000, i) if i % 3 == 0 else a + "zz")
    o += [rnd(3000, 77), "tail"]
    n += ["short", "tail"]
    return o, n, None


QA = {  # name: (old lines, new lines, column delimiter)
    "file_1k": lambda: (*mixed_lines(1000), None),
    "mixed_long_short": mixed_long_short,
    "col_block_4": lambda: col_block(4),
    "col_block_20": lambda: col_block(20),
    "single_line": lambda: (["abc def"], ["abd def"], None),
    "no_diff": lambda: ([f"l{i}" for i in range(50)], [f"l{i}" for i in range(50)], None),
    "empty_vs_text": lambda: ([], ["a", "b", "c"], None),
    "text_vs_empty": lambda: (["a", "b"], [], None),
    "both_empty": lambda: ([], [], None),
}


def make(tmp_path, name):
    old, new, col = QA[name]()
    if name in ("empty_vs_text", "text_vs_empty", "both_empty"):  # truly empty files (no newline at all)
        po, pn = tmp_path / "old.txt", tmp_path / "new.txt"
        po.write_bytes(("\n".join(old) + ("\n" if old else "")).encode())
        pn.write_bytes(("\n".join(new) + ("\n" if new else "")).encode())
        return m.compare_files(opts(po, pn, col), threading.Event())
    return compare(tmp_path, old, new, col)


@pytest.mark.parametrize("path", ["inline_method", "worker", "open_tab"])
@pytest.mark.parametrize("name", sorted(QA))
def test_same_as_a2915ea(shown_app, tmp_path, name, path):
    app = shown_app
    res = make(tmp_path, name)
    if name.startswith("col_block"):
        assert not m.char_tab_run_inline(res)  # these must really be worker jobs
    gold = json.loads(GOLDEN.read_text(encoding="utf-8"))[name]
    if path == "inline_method":
        app._update_character_diff_tab(res)
    elif path == "worker":
        app.result = res
        app._reset_character_tab()
        app._fill_character_tab()
        wait_done(app, res)
    else:
        app._on_compare_done(res)
        select(app, app.char_frame)
        wait_done(app, res)
    assert view_hash(app) == gold


def test_empty_and_no_difference_texts(shown_app, tmp_path):
    app = shown_app
    for name, text in (("no_diff", "No modified lines to analyse."), ("both_empty", "No modified lines to analyse."),
                       ("empty_vs_text", "No modified lines to analyse (0 removed / 3 added lines only).")):
        res = make(tmp_path, name)
        assert m.char_tab_run_inline(res)
        app._on_compare_done(res)
        assert shown(app).startswith("🔤 CHARACTER-LEVEL ANALYSIS") and text in shown(app), name


def test_column_block_is_a_worker_job_and_cancel_is_prompt(tmp_path):
    """400 x 400 lines in one replaced block with 60 columns: _align_block now checks cancel too, so the whole job can be cancelled."""
    res = compare(tmp_path, *col_block(60)[:2], ",")
    assert not m.char_tab_run_inline(res)
    ev, out = threading.Event(), {}

    def run():
        out["r"] = m.char_change_segments(res, ev)
        out["t"] = time.perf_counter()

    th = threading.Thread(target=run)
    th.start()
    time.sleep(0.05)
    t0 = time.perf_counter()
    ev.set()
    th.join(30)
    assert not th.is_alive() and out["r"] is None
    assert out["t"] - t0 < 5  # the alignment and the matching both stop early on cancel


def test_new_compare_while_slices_are_inserted(mid_insert, two, tmp_path):
    app = mid_insert
    old_res = app.result
    new_res = two[1]
    errs = []
    app.root.report_callback_exception = lambda *a: errs.append(a)
    app._on_compare_done(new_res)  # the slice timer of the old result must be cancelled
    assert app._charchg_job is None or app._charchg_for is not old_res
    pump(app, 1.0)
    wait_done(app, new_res)
    assert "Q!" in shown(app) and "Change 2 " not in shown(app) and errs == []


def test_statistics_and_character_tab_together_on_a_normal_file(shown_app, tmp_path, force_worker):
    app = shown_app
    res = compare(tmp_path, *mixed_lines(400))
    app._on_compare_done(res)
    select(app, app.stats_frame)
    select(app, app.char_frame)
    wait_done(app, res)
    wait_stats(app)
    stats = app.stats_text.get("1.0", "end-1c")
    assert "Characters added" in stats and "Change 1 " in shown(app)
    assert view_hash(app) == view_hash_of_inline(app, res)


def view_hash_of_inline(app, res):
    app._update_character_diff_tab(res)
    return view_hash(app)


def test_clear_results_during_a_real_column_block_calculation(shown_app, tmp_path):
    """No fake gate: Clear Results while the real worker is in a big replaced column block; the worker must end
    soon (the alignment checks cancel too, so this is quick) and nothing may be written afterwards."""
    app, errs = shown_app, []
    app.root.report_callback_exception = lambda *a: errs.append(a)
    res = compare(tmp_path, *col_block(60)[:2], ",")
    app._on_compare_done(res)
    before = set(threading.enumerate())
    select(app, app.char_frame)
    pump_until(app, lambda: app._charchg_running)
    pump(app, 0.1)
    workers = [t for t in threading.enumerate() if t not in before]
    assert workers and all(t.is_alive() for t in workers)  # the real worker is still busy
    t0 = time.perf_counter()
    app._clear_results()
    pump_until(app, lambda: not any(t.is_alive() for t in workers), timeout=10)
    assert time.perf_counter() - t0 < 5
    pump(app, 0.3)
    assert shown(app) == "" and app._charchg_for is None and not app._charchg_running and errs == []
