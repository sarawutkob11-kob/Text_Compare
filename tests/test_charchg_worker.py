"""Character changes tab off the main thread: same text and colours as before (golden file made with commit
a2915ea, plus an independent oracle), and stale / repeated / cancelled / failing calculations handled.

The worker tests replace the calculation by a gated wrapper, so each test decides when it finishes.
All data is synthetic."""
import difflib
import hashlib
import json
import random
import threading
import time
import tkinter as tk
from pathlib import Path

import pytest

import text_compare_tool_new as m
from test_stats_worker import compare, mixed_lines, wait_stats

GOLDEN = Path(__file__).parent / "golden" / "char_tab.json"
TAGS = ("added_char", "removed_char", "line_number", "hunk_header", "added_line", "removed_line")
CALC = "Calculating..."


def rnd(n, seed):
    return "".join(random.Random(seed).choices("0123456789,abcdef ", k=n))


def edited(line, *positions):
    out = list(line)
    for p in positions:
        out[p] = "X"
    return "".join(out)


CASES = {  # name: (old lines, new lines, column delimiter)
    "short": lambda: (*mixed_lines(60), None),
    "over_300_pairs": lambda: (*mixed_lines(320, changed_every=1), None),
    "thai": lambda: ([f"สวัสดี ครับ {i}" for i in range(9)], [f"สวัสดี ค่ะ {i}!" for i in range(9)], None),
    "identical": lambda: (["a", "b"], ["a", "b"], None),
    "removed_added_only": lambda: (["a", "b", "c", "d"], ["a", "x1", "x2", "x3", "b", "d"], None),
    "columns": lambda: (["id,n,p,q", "1,a,b,c", "2,a,b,c", "3,a,b,c", "end,,,"],
                        ["id,n,p,q", "1,a,b,X", "3,a,b,Y", "end,,,"], ","),
    "length_199_200": lambda: ([rnd(199, 1), "k", rnd(200, 2)], [rnd(199, 3), "k", rnd(200, 4)], None),
    "long_edits": lambda: ([rnd(20000, 5), "k", rnd(900, 6)],
                           [edited(rnd(20000, 5), 3, 1500, 19000), "k", "ZZ" + edited(rnd(900, 6), 400)], None),
    "long_insert": lambda: ([rnd(3000, 7)], [rnd(3000, 7)[:900] + "y" * 700 + rnd(3000, 7)[900:]], None),
    "long_different": lambda: (["a" + rnd(6000, 8) + "b"], ["c" + rnd(5000, 9) + "d"], None),
    "long_repetitive": lambda: (["ab c," * 400 + "1"], ["ab-c;" * 400 + "1"], None),
}
SMALL = {"short", "thai", "identical", "removed_added_only", "columns"}


def view(app):
    """What the tab shows: its text and the ranges of every colour."""
    w = app.char_diff_text
    return w.get("1.0", "end-1c"), {t: [str(i) for i in w.tag_ranges(t)] for t in TAGS}


def view_hash(app):
    return hashlib.sha256(json.dumps(view(app), ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def shown(app):
    return app.char_diff_text.get("1.0", "end-1c")


def pump(app, seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        app.root.update()
        time.sleep(0.01)


def pump_until(app, cond, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        app.root.update()
        if cond():
            return
        time.sleep(0.01)
    raise AssertionError("condition not reached")


def select(app, frame):
    app.notebook.select(frame)
    app.root.update()


def wait_done(app, res):
    pump_until(app, lambda: app._charchg_for is res and not app._charchg_running)


@pytest.fixture
def force_worker(monkeypatch):
    monkeypatch.setattr(m, "char_tab_run_inline", lambda res: False)


@pytest.fixture
def shown_app(app):
    app.root.geometry("1100x800+-3000+-3000")
    app.root.deiconify()
    app.root.update()
    return app


@pytest.fixture
def two(tmp_path):
    """Two results whose tabs differ."""
    (tmp_path / "2").mkdir()
    return compare(tmp_path, *mixed_lines(90)), compare(tmp_path / "2", ["p", "q", "r"], ["p", "Q!", "r"])


@pytest.fixture
def gate(monkeypatch, force_worker):
    g = Gate(monkeypatch)
    yield g
    g.release_all()


class Gate:
    """Replaces m.char_change_segments: every call blocks until release(res). cancel is recorded, not obeyed."""

    def __init__(self, monkeypatch):
        self.real = m.char_change_segments
        self.calls, self.cancels, self.threads, self.events = [], [], [], {}
        self.open = False
        monkeypatch.setattr(m, "char_change_segments", self)

    def __call__(self, res, cancel=None):
        ev = self.events.setdefault(id(res), threading.Event())
        self.cancels.append(cancel)
        self.threads.append(threading.current_thread())
        self.calls.append(res)
        assert self.open or ev.wait(60), "gate never released"
        return self.real(res)

    def release(self, res):
        self.events[id(res)].set()

    def release_all(self):
        self.open = True
        for e in list(self.events.values()):
            e.set()


# ---------------------------------------------------------------------------------- same output as before

@pytest.mark.parametrize("worker", [False, True])
@pytest.mark.parametrize("name", sorted(CASES))
def test_tab_is_identical_to_the_old_code(app, tmp_path, name, worker):
    old, new, col = CASES[name]()
    res = compare(tmp_path, old, new, col)
    if worker:
        app.result = res
        app._fill_character_tab()
        assert shown(app) == CALC
        wait_done(app, res)
    else:
        app._update_character_diff_tab(res)
    assert view_hash(app) == json.loads(GOLDEN.read_text(encoding="utf-8"))[name]


def oracle_pair(old, new):
    """Independent oracle for equally long lines: the shading compares position by position; the counts come
    from a plain full-line SequenceMatcher."""
    assert len(old) == len(new)
    blocks = difflib.SequenceMatcher(None, old, new, autojunk=False).get_matching_blocks()
    changed = len(old) - sum(b.size for b in blocks)
    return [i for i in range(len(old)) if old[i] != new[i]], changed


@pytest.mark.parametrize("length", [30, 150, 600])
def test_worker_result_matches_independent_oracle(app, tmp_path, length):
    old = [rnd(length, i) for i in range(8)]
    new = [edited(s, 2, 9 + i, length - 3) for i, s in enumerate(old)]
    res = compare(tmp_path, old, new)
    app.result = res
    app._fill_character_tab()
    wait_done(app, res)
    w, line = app.char_diff_text, 4
    for n, (a, b) in enumerate(zip(old, new), 1):
        diff, changed = oracle_pair(a, b)
        assert w.get(f"{line}.0", f"{line}.end") == f"📍 Change {n}  (old line {n} → new line {n})"
        for row, prefix, text, tag in ((line + 1, "❌ Original: ", a, "removed_char"),
                                       (line + 2, "✅ New:      ", b, "added_char")):
            assert w.get(f"{row}.0", f"{row}.end") == prefix + text
            assert [i for i in range(length) if tag in w.tag_names(f"{row}.{len(prefix) + i}")] == diff
        assert w.get(f"{line + 3}.0", f"{line + 3}.end") == f"📊 +{changed} chars, -{changed} chars"
        line += 6


def test_many_pieces_are_inserted_in_slices(app, tmp_path, monkeypatch):
    res = compare(tmp_path, [rnd(1900, i) for i in range(6)], [rnd(1900, i + 50) for i in range(6)])
    app._update_character_diff_tab(res)
    expected = view(app)
    monkeypatch.setattr(m, "CHAR_TAB_SLICE_SECONDS", 1e-9)
    slices, real = [], app._insert_character_slice
    monkeypatch.setattr(app, "_insert_character_slice", lambda *a: slices.append(a[2]) or real(*a))
    app.result = res
    app._reset_character_tab()
    app._fill_character_tab()
    wait_done(app, res)
    assert len(slices) > 3
    assert view(app) == expected
    assert str(app.char_diff_text.cget("state")) == "disabled"


# ---------------------------------------------------------------------------------- inline or worker

@pytest.mark.parametrize("name", sorted(CASES))
def test_small_results_show_at_once_large_ones_wait_for_the_tab(shown_app, tmp_path, name):
    app = shown_app
    old, new, col = CASES[name]()
    res = compare(tmp_path, old, new, col)
    assert m.char_tab_run_inline(res) == (name in SMALL)
    app._on_compare_done(res)
    if name in SMALL:
        assert "CHARACTER-LEVEL ANALYSIS" in shown(app) and app._charchg_for is res
    else:
        pump(app, 0.2)
        assert shown(app) == "" and not app._charchg_running  # nothing is calculated before the tab is opened
        select(app, app.char_frame)
        wait_done(app, res)
    assert view_hash(app) == json.loads(GOLDEN.read_text(encoding="utf-8"))[name]


def test_inline_limits(tmp_path, monkeypatch):
    res = compare(tmp_path, ["k", "abcd", "k2"], ["k", "abXYZ", "k2"])
    monkeypatch.setattr(m, "CHAR_TAB_INLINE_WORK", 20)
    assert m.char_tab_run_inline(res)
    monkeypatch.setattr(m, "CHAR_TAB_INLINE_WORK", 19)
    assert not m.char_tab_run_inline(res)
    monkeypatch.undo()
    many = compare(tmp_path, ["k"] + [f"r{i}" for i in range(m.CHAR_TAB_INLINE_ROWS + 1)], ["k"])
    assert not m.char_tab_run_inline(many)


def test_statistics_and_character_tab_agree_on_long_lines(shown_app, tmp_path):
    app = shown_app
    old, new, _ = CASES["long_different"]()
    res = compare(tmp_path, old, new)
    app._on_compare_done(res)
    select(app, app.stats_frame)
    select(app, app.char_frame)  # both workers at the same time
    wait_done(app, res)
    wait_stats(app)
    stats = app.stats_text.get("1.0", "end-1c")
    added = int(stats.split("Characters added: ")[1].split("\n")[0].replace(",", ""))
    removed = int(stats.split("Characters removed: ")[1].split("\n")[0].replace(",", ""))
    assert f"📊 +{added} chars, -{removed} chars  (long line compared only in part: counts are approximate)" in shown(app)
    assert "compared only in part: 1; the character counts are approximate" in stats


# ---------------------------------------------------------------------------------- stale, repeated, cached

def test_new_compare_while_calculating_discards_the_old_result(shown_app, two, gate):
    app, (first, second) = shown_app, two
    app._on_compare_done(first)
    select(app, app.char_frame)
    pump_until(app, lambda: len(gate.calls) == 1)
    assert shown(app) == CALC
    assert not app._busy  # does not lock the buttons
    app._on_compare_done(second)
    assert gate.cancels[0].is_set()
    pump_until(app, lambda: len(gate.calls) == 2)  # the open tab is refilled for the new result
    assert gate.calls[1] is second and not gate.cancels[1].is_set()
    gate.release(first)
    pump(app, 0.4)
    assert shown(app) == CALC
    gate.release(second)
    wait_done(app, second)
    assert "Change 1 " in shown(app) and "Q!" in shown(app) and "Change 2 " not in shown(app)


def test_old_worker_finishing_last_does_not_overwrite(shown_app, two, gate):
    app, (first, second) = shown_app, two
    app._on_compare_done(first)
    select(app, app.char_frame)
    pump_until(app, lambda: len(gate.calls) == 1)
    app._on_compare_done(second)
    pump_until(app, lambda: len(gate.calls) == 2)
    gate.release(second)
    wait_done(app, second)
    final = view(app)
    gate.release(first)
    pump(app, 0.4)
    assert view(app) == final and app._charchg_for is second


def test_switching_tabs_does_not_start_again_and_result_is_cached(shown_app, two, gate):
    app, (res, _) = shown_app, two
    app._on_compare_done(res)
    select(app, app.char_frame)
    for _ in range(3):
        select(app, app.stats_frame)
        select(app, app.char_frame)
        assert shown(app) == CALC
    pump(app, 0.2)
    assert len(gate.calls) == 1
    select(app, app.stats_frame)
    gate.release_all()
    wait_done(app, res)  # arrives while another tab is shown
    final = view(app)
    select(app, app.char_frame)
    assert view(app) == final and not app._charchg_running
    pump(app, 0.2)
    assert len(gate.calls) == 1


def test_show_in_main_from_folder_dialog_while_calculating(shown_app, two, gate):
    app, (first, picked) = shown_app, two
    app._on_compare_done(first)
    select(app, app.char_frame)
    pump_until(app, lambda: len(gate.calls) == 1)
    d = m.FolderResultDialog(app, {"entries": [{"name": "pick.txt", "status": "diff", "res": picked}],
                                   "compared": 1, "single": False, "old_dir": "C:/fake/old", "new_dir": "C:/fake/new"})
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
    gate.release_all()
    wait_done(app, picked)
    pump(app, 0.3)
    assert "Q!" in shown(app) and "value" not in shown(app)


# ---------------------------------------------------------------------------------- clear, close, cancel, error

def test_clear_results_while_calculating(shown_app, two, gate):
    app, (res, _) = shown_app, two
    app._on_compare_done(res)
    select(app, app.char_frame)
    pump_until(app, lambda: len(gate.calls) == 1)
    app._clear_results()
    assert gate.cancels[0].is_set()
    gate.release_all()
    pump(app, 0.4)
    assert shown(app) == "" and not app._charchg_running and app._charchg_for is None
    assert len(gate.calls) == 1


@pytest.fixture
def mid_insert(shown_app, two, force_worker, monkeypatch):
    """App stopped between two slices of a finished calculation."""
    app, (res, _) = shown_app, two
    monkeypatch.setattr(m, "CHAR_TAB_SLICE_SECONDS", 1e-9)
    real_after = app.root.after
    monkeypatch.setattr(app.root, "after", lambda ms, f=None, *a: real_after(ms if ms != 5 else 600, f, *a))
    app._on_compare_done(res)
    select(app, app.char_frame)
    pump_until(app, lambda: app._charchg_job)
    assert app._charchg_running and shown(app) not in ("", CALC)
    return app


def test_clear_results_between_slices(mid_insert):
    app = mid_insert
    app._clear_results()
    pump(app, 0.9)
    assert shown(app) == "" and app._charchg_job is None and not app._charchg_running


def test_close_between_slices(mid_insert):
    app, errs = mid_insert, []
    app.root.report_callback_exception = lambda *a: errs.append(a)
    app._on_closing()
    assert app._charchg_job is None and errs == []


@pytest.mark.parametrize("child", [False, True])
def test_close_while_calculating(tk_root, dialogs, two, gate, monkeypatch, child):
    errs = []
    monkeypatch.setattr(threading, "excepthook", lambda a: errs.append(a))
    tk_root.report_callback_exception = lambda *a: errs.append(a)
    top = tk.Toplevel(tk_root) if child else tk_root
    top.geometry("1100x800+-3000+-3000")
    top.deiconify()
    app = m.TextComparisonApp(top)
    if child:
        app.parent_app = tk_root
    app._on_compare_done(two[0])
    select(app, app.char_frame)
    pump_until(app, lambda: len(gate.calls) == 1)
    app._on_closing()
    assert gate.cancels[0].is_set()
    gate.release_all()
    gate.threads[0].join(10)
    assert not gate.threads[0].is_alive()
    if child:
        assert not top.winfo_exists() and tk_root.state() == "normal"
        end = time.time() + 0.5
        while time.time() < end:  # timers left behind by the closed window would fire here
            tk_root.update()
            time.sleep(0.01)
        jobs = [str(tk_root.tk.call("after", "info", j)) for j in tk_root.tk.splitlist(tk_root.tk.call("after", "info"))]
        assert not [j for j in jobs if "_poll_queue" in j or "_insert_character_slice" in j]
    app._poll_queue()  # a late poll must not raise either
    assert errs == []


def test_cancel_stops_the_calculation_early(tmp_path):
    old, new, _ = CASES["long_different"]()
    res = compare(tmp_path, old, new)
    ev = threading.Event()
    ev.set()
    assert m.char_change_segments(res, ev) is None

    class CancelLater:
        calls = 0

        def is_set(self):
            self.calls += 1
            return self.calls > 3  # inside the first long pair

    later = CancelLater()
    assert m.char_change_segments(res, later) is None
    assert later.calls == 4


def test_worker_exception_shows_in_the_tab_and_next_result_recovers(shown_app, two, force_worker, monkeypatch,
                                                                    dialogs, capsys):
    app, (first, second) = shown_app, two
    real = m.char_change_segments

    def boom(res, cancel=None):
        raise ValueError("bad <thing>")

    monkeypatch.setattr(m, "char_change_segments", boom)
    app._on_compare_done(first)
    select(app, app.char_frame)
    # X-Y5: a failure is shown but not cached (_charchg_for stays unset so reopening retries)
    pump_until(app, lambda: shown(app) == "Character changes failed: bad <thing>" and not app._charchg_running)
    assert app._charchg_for is None
    assert "ValueError" in capsys.readouterr().err
    assert dialogs["showerror"] == []
    monkeypatch.setattr(m, "char_change_segments", real)
    app._on_compare_done(second)
    wait_done(app, second)
    assert "Q!" in shown(app)


def test_opening_the_tab_without_a_result_shows_nothing(shown_app, gate):
    select(shown_app, shown_app.char_frame)
    pump(shown_app, 0.1)
    assert shown(shown_app) == "" and gate.calls == []
