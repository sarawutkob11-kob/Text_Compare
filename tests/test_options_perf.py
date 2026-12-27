"""P-Options: the Options button must lay out exactly as before the speed-up (fewer redraws, same result).

(g) compares widget geometry with a frozen copy of the pre-change module (tests/golden/options_before) by
    running the same scripted sequence against both in subprocesses; (h)-(j) check the new debounce / idle
    fit / skip-repack logic in-process. Real Tk windows are used (placed off-screen); no mainloop, no
    screenshots, no dialogs."""
import json
import os
import subprocess
import sys
import threading
import time
import types
import tkinter as tk
from pathlib import Path

import pytest

import text_compare_tool_new as m

HERE = Path(__file__).resolve().parent
GOLDEN = HERE / "golden" / "options_before"
APP_DIR = HERE.parent


# ---------------------------------------------------------------- (g) before/after geometry
def _run_script(script, moddir, out, *args):
    env = dict(os.environ, MODDIR=str(moddir), TEMP=str(out.parent), TMP=str(out.parent))
    return subprocess.Popen([sys.executable, str(GOLDEN / script), *args, str(out)], env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def _finish(proc):
    out, err = proc.communicate(timeout=600)
    assert proc.returncode == 0, err[-2000:]


def _visible_only(snapshots):
    """Geometry of an unmapped widget is meaningless (stale value from the last time it was laid out)."""
    cleaned = []
    for label, d in snapshots:
        c = {}
        for k, v in d.items():
            if isinstance(v, dict) and "mapped" in v and not v["mapped"]:
                # keep the pack options / padding (they decide the layout once the window grows); drop only
                # x/y/w/h, which for an unmapped widget are stale values from its last layout
                c[k] = {kk: vv for kk, vv in v.items() if kk not in ("x", "y", "w", "h")}
            else:
                c[k] = v
        cleaned.append((label, c))
    return cleaned


# options panel hidden when a result leaves < MIN_NOTEBOOK_WITH_OPTIONS (as at these sizes) changes these steps on purpose; the none_* steps also
# differ because the frozen module re-packed the panel below the Compare bar after Clear Results (a bug)
_L1_CHANGED = {
    "result_collapsed_input": {"options_panel"},
    "result_open": {"input_card", "notebook", "options_panel", "results_area"},
    "folder_open": {"input_card", "options_panel", "results_area", "results_placeholder"},
    "folder_open_collapsed": {"options_panel"},
    "folder_open_expanded": {"input_card", "options_panel", "results_area", "results_placeholder"},
    "none_again_open": {"compare_btn", "options_bar", "options_panel"},
    "none_open_short": {"compare_btn", "options_bar", "options_panel"},
}


def _compare(before, after):
    assert [l for l, _ in before] == [l for l, _ in after]
    for (label, b), (_, a) in zip(before, after):
        skip = _L1_CHANGED.get(label, set())
        b = {k: v for k, v in b.items() if k not in skip}
        a = {k: v for k, v in a.items() if k not in skip}
        assert a == b, f"layout differs from the pre-change module at step '{label}'"


def test_g_options_layout_matches_old_open_state(tmp_path):
    jobs = {}
    for tag, moddir in (("before", GOLDEN), ("after", APP_DIR)):
        out = tmp_path / f"layout_{tag}.json"
        jobs[tag] = (_run_script("opt_layout.py", moddir, out, "1200x800+-3000+-3000"), out)
    for p, _ in jobs.values():
        _finish(p)
    before = _visible_only(json.loads(jobs["before"][1].read_text()))
    after = _visible_only(json.loads(jobs["after"][1].read_text()))
    assert len(before) >= 8                     # every state in the script was captured
    labels = {l for l, _ in before}
    assert {"idle_open", "result_open", "folder_open", "none_open_short"} <= labels
    _compare(before, after)


def test_g_options_layout_short_windows_matches_old_open_state(tmp_path):
    jobs = {}
    for tag, moddir in (("before", GOLDEN), ("after", APP_DIR)):
        out = tmp_path / f"short_{tag}.json"
        jobs[tag] = (_run_script("opt_short.py", moddir, out), out)
    for p, _ in jobs.values():
        _finish(p)
    before = _visible_only(json.loads(jobs["before"][1].read_text()))
    after = _visible_only(json.loads(jobs["after"][1].read_text()))
    assert len(before) == 13
    _compare(before, after)


# ---------------------------------------------------------------- helpers for in-process tests
def pump(app, seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        app.root.update()
        time.sleep(0.01)


@pytest.fixture
def shown(app):
    app.root.minsize(1, 1)
    app.root.geometry("1100x900+-3000+-3000")
    app.root.deiconify()
    pump(app)
    return app


def pady_of(w):
    v = w.pack_info()["pady"]
    if isinstance(v, (tuple, list)):
        t = tuple(int(str(x)) for x in v)
        return t if len(t) == 2 else (t[0], t[0])
    return (int(str(v)), int(str(v)))


def expected_gaps(app):
    px = app._px
    spare = app.root.winfo_height() - app.header_bar.winfo_reqheight() \
        - app._status_frame.winfo_reqheight() - app.input_card.winfo_reqheight()
    top = px(28) if spare >= px(28) else max(0, spare)
    bottom = max(0, min(px(28), spare - top))
    return top, bottom


def make_res(tmp_path):
    po, pn = tmp_path / "o.txt", tmp_path / "n.txt"
    po.write_text("\n".join(f"line {i}" for i in range(30)) + "\n", encoding="utf-8")
    pn.write_text("\n".join(f"line {i}" + (" x" if i % 7 == 0 else "") for i in range(30)) + "\n", encoding="utf-8")
    o = {"old_path": str(po), "new_path": str(pn), "enc_mode": "auto", "enc_old": "utf-8", "enc_new": "utf-8",
         "enc_both": "utf-8", "ignore_ws": False, "ignore_case": False, "context": 3, "sort_on": False,
         "sort_mode": "line", "sort_order": "asc", "sort_col": 1, "sort_delim": ",", "filter_on": False,
         "filters": [], "filter_delim": ",", "filter_match": "all", "col_delim": None}
    return m.compare_files(o, threading.Event())


# ---------------------------------------------------------------- repeated refreshes: stable geometry
def _geom(app):
    out = {}
    for n in ("input_card", "options_panel", "results_area", "results_placeholder", "notebook"):
        w = getattr(app, n)
        out[n] = (w.winfo_ismapped(), w.winfo_y(), w.winfo_height(), w.winfo_width()) if w.winfo_ismapped() \
            else (False,)
    return out


def _settled_geom(app, quiet=6, slice_s=0.05, limit=30.0):
    """Pump until the geometry has been identical for `quiet` consecutive slices (debounce / idle callbacks
    done), however slow the machine is. Not tied to a fixed wall-clock: only the generous `limit` bounds it, and
    a layout that keeps changing (never settles) raises instead of passing."""
    end = time.time() + limit
    last, same = None, 0
    while time.time() < end:
        pump(app, slice_s)
        g = _geom(app)
        same = same + 1 if g == last else 0
        last = g
        if same >= quiet:
            return g
    raise AssertionError(f"layout never settled within {limit}s (still changing): {last}")


def _refresh_cycle(app, n=4):
    """The old Options toggle re-ran these two; with the panel always shown they must be no-ops for layout."""
    first = _settled_geom(app)
    for _ in range(n):
        app._refresh_results_view()
        app._apply_card_fill()
        assert _settled_geom(app) == first
    return first


def test_g_repeated_refresh_is_stable_without_result(shown):
    geom = _refresh_cycle(shown)
    assert geom["options_panel"][0]                          # panel always visible
    assert geom["results_placeholder"] == (False,)           # B-StartOptions: no placeholder while idle


def test_g_repeated_refresh_is_stable_with_file_result(shown, tmp_path):
    shown._on_compare_done(make_res(tmp_path))
    shown._expand_input()
    geom = _refresh_cycle(shown)
    assert geom["notebook"][0] and not geom["options_panel"][0]   # window too short: panel hidden
    assert shown.input_card.pack_info()["fill"] == "x"
    assert pady_of(shown.input_card) == (shown._px(8), 0)      # compact top gap (result + card visible)


def test_g_repeated_refresh_is_stable_with_folder_result(shown):
    shown.folder_result = {"entries": [], "compared": 0, "single": False}
    shown._refresh_results_view()
    geom = _refresh_cycle(shown)
    assert geom["results_placeholder"][0] and not geom["options_panel"][0]
    assert "Folder results are shown" in shown.results_placeholder.cget("text")


def test_g_idle_card_fills_window_and_result_restores_compact_card(shown, tmp_path):
    px = shown._px
    pump(shown)
    assert shown.input_card.pack_info()["fill"] == "both"
    assert str(shown.input_card.pack_info()["expand"]) in ("1", "True")
    assert pady_of(shown.input_card) == (px(28), px(28))
    shown._on_compare_done(make_res(tmp_path))
    shown._expand_input()
    pump(shown)
    info = shown.input_card.pack_info()
    assert info["fill"] == "x" and str(info["expand"]) in ("0", "False")
    assert pady_of(shown.input_card) == (px(8), 0)


# ---------------------------------------------------------------- (h) resize
def test_h_gaps_follow_height_after_debounce(shown):
    app = shown
    pump(app)
    for h in (900, 800, 700, 660, 640, 620, 560, 800, 900):
        app.root.geometry(f"1100x{h}")
        pump(app, 0.35)                        # > the 50 ms debounce plus an idle pass
        assert app.root.winfo_height() == h
        assert pady_of(app.input_card) == expected_gaps(app), f"gaps wrong at height {h}"
        assert app._card_fill_pady == expected_gaps(app)


def test_h_short_window_takes_bottom_gap_first(shown):
    app = shown
    pump(app)
    fixed = app.header_bar.winfo_reqheight() + app._status_frame.winfo_reqheight() + app.input_card.winfo_reqheight()
    px = app._px
    app.root.geometry(f"1100x{fixed + px(40)}")
    pump(app, 0.4)
    assert pady_of(app.input_card) == (px(28), px(12))
    app.root.geometry(f"1100x{fixed + px(10)}")
    pump(app, 0.4)
    assert pady_of(app.input_card) == (px(10), 0)
    app.root.geometry(f"1100x{max(fixed - px(30), 300)}")
    pump(app, 0.4)
    assert pady_of(app.input_card) == (0, 0)


def test_h_resize_burst_is_debounced(shown, monkeypatch):
    app = shown
    pump(app)
    calls = []
    real = app._on_root_resized
    monkeypatch.setattr(app, "_on_root_resized", lambda: (calls.append(1), real())[1])
    jobs = []
    for h in range(890, 800, -10):             # a drag: Configure events back to back, timer never due
        app._on_root_configure(types.SimpleNamespace(widget=app.root, height=h))
        jobs.append(app._root_cfg_job)
        assert len([j for j in _pending(app) if j in jobs]) == 1   # earlier timers were replaced
    assert calls == []
    app.root.geometry("1100x800")
    pump(app, 0.5)
    assert len(calls) >= 1
    assert pady_of(app.input_card) == expected_gaps(app)


def test_h_width_only_resize_does_not_schedule_refit(shown, monkeypatch):
    app = shown
    pump(app)
    app.root.geometry("1050x900")              # the first Configure may schedule one refit: prime it
    pump(app, 0.4)
    calls = []
    monkeypatch.setattr(app, "_on_root_resized", lambda: calls.append(1))
    for w in (1000, 950, 1100):
        app.root.geometry(f"{w}x900")
        pump(app, 0.15)
    assert calls == []


def test_h_resize_to_short_window_then_back_uses_new_height(shown):
    app = shown
    app.root.geometry("1100x640")
    pump(app, 0.4)
    assert pady_of(app.input_card) == expected_gaps(app)
    assert pady_of(app.input_card)[1] < app._px(28)
    app.root.geometry("1100x900")
    pump(app, 0.4)
    assert pady_of(app.input_card) == (app._px(28), app._px(28))


def test_h_resize_with_result_does_not_fill_window(shown, tmp_path):
    app = shown
    app._on_compare_done(make_res(tmp_path))
    app._expand_input()
    pump(app)
    for h in (900, 700, 850):
        app.root.geometry(f"1100x{h}")
        pump(app, 0.3)
        assert app.input_card.pack_info()["fill"] == "x"
        assert pady_of(app.input_card) == (app._px(8), 0)


# ---------------------------------------------------------------- (i) closing right after a layout change / resize
def _pending(app):
    return set(app.root.tk.splitlist(app.root.tk.call("after", "info")))


def test_i_apply_card_fill_schedules_one_idle_fit_and_close_cancels_it(shown):
    app = shown
    errors = []
    app.root.report_callback_exception = lambda *a: errors.append(a)
    app._apply_card_fill()                     # no pump: the idle fit is still pending
    job = app._card_fit_job
    assert job and job in _pending(app)
    app._apply_card_fill()
    app._apply_card_fill()
    assert app._card_fit_job in _pending(app)
    assert len([j for j in _pending(app) if j == app._card_fit_job]) == 1
    app._on_closing()
    assert getattr(app, "_card_fit_job", None) is None and getattr(app, "_root_cfg_job", None) is None
    with pytest.raises(tk.TclError):
        app.root.winfo_exists()
    assert errors == []


def test_i_resize_then_close_cancels_debounce(shown):
    app = shown
    errors = []
    app.root.report_callback_exception = lambda *a: errors.append(a)
    pump(app)
    app.root.geometry("1100x700")
    app.root.update()
    # a Configure for a new height: the refit timer is pending (sent directly so a slow update() cannot fire it)
    app._on_root_configure(types.SimpleNamespace(widget=app.root, height=app.root.winfo_height() + 7))
    job = getattr(app, "_root_cfg_job", None)
    assert job and job in _pending(app)
    pend_before = _pending(app)
    app._cancel_layout_jobs()
    assert job not in _pending(app)
    assert getattr(app, "_card_fit_job", None) is None
    assert _pending(app) <= pend_before
    app._on_closing()
    assert errors == []


def test_i_late_callbacks_after_destroy_do_not_raise(shown):
    app = shown
    pump(app)
    app.root.geometry("1100x650")
    app.root.update()
    app.root.destroy()                         # window gone without going through _on_closing
    app._fit_card_fill_pady()
    app._on_root_resized()
    app._cancel_layout_jobs()                  # after_cancel on a dead interpreter must be swallowed


def test_i_close_immediately_after_layout_change(shown):
    app = shown
    errors = []
    app.root.report_callback_exception = lambda *a: errors.append(a)
    app._apply_card_fill()
    app.root.geometry("1100x700")
    app.root.update()
    app._on_closing()
    assert errors == []


def test_i_cancel_layout_jobs_is_idempotent(shown):
    app = shown
    app._apply_card_fill()
    app._cancel_layout_jobs()
    app._cancel_layout_jobs()
    pump(app, 0.2)
    assert app._card_fit_job is None


# ---------------------------------------------------------------- (j) folder result placeholder
def _ph_pady(app):
    return pady_of(app.results_placeholder)[0]


def test_j_folder_placeholder_gap_follows_collapse_state(shown):
    app = shown
    px = app._px
    app.folder_result = {"entries": [], "compared": 0, "single": False}
    app._refresh_results_view()                # as _on_folder_done: refresh, then collapse
    assert _ph_pady(app) == px(20)
    app._collapse_input()
    app._refresh_results_view()                # the next refresh re-packs with the collapsed gap
    pump(app)
    assert app.results_placeholder.winfo_manager() == "pack"
    assert _ph_pady(app) == px(40)
    app._expand_input()
    app._refresh_results_view()
    assert _ph_pady(app) == px(20)
    assert app.input_card.winfo_manager() == "pack"


def test_j_unchanged_state_skips_repack(shown, monkeypatch):
    app = shown
    app.folder_result = {"entries": [], "compared": 0, "single": False}
    app._refresh_results_view()
    app._collapse_input()
    app._refresh_results_view()
    calls = []
    for name in ("pack", "pack_forget"):
        real = getattr(app.results_placeholder, name)
        monkeypatch.setattr(app.results_placeholder, name, lambda *a, _r=real, _n=name, **k: (calls.append(_n), _r(*a, **k))[1])
    real_nb = app.notebook.pack_forget
    monkeypatch.setattr(app.notebook, "pack_forget", lambda: (calls.append("nb"), real_nb())[1])
    for _ in range(4):
        app._refresh_results_view()            # state stays ("placeholder", True, True)
        pump(app, 0.1)
    assert calls == []
    assert app.results_placeholder.winfo_manager() == "pack"


def test_j_placeholder_text_changes_when_folder_result_cleared(shown):
    app = shown
    app.folder_result = {"entries": [], "compared": 0, "single": False}
    app._refresh_results_view()
    assert "Folder results are shown" in app.results_placeholder.cget("text")
    app.folder_result = None
    app._refresh_results_view()
    assert app.results_placeholder.cget("text") == "Results will fill this window after you press Compare."
    pump(app)                                  # idle: placeholder hidden (B-StartOptions)
    assert app.results_placeholder.winfo_manager() == ""
    app.folder_result = {"entries": [], "compared": 0, "single": False}
    app._refresh_results_view()                # folder result: placeholder returns with new text
    assert app.results_placeholder.winfo_manager() == "pack"
    assert "Folder results are shown" in app.results_placeholder.cget("text")
    app.folder_result = None
    app._refresh_results_view()
    assert app.results_placeholder.winfo_manager() == ""
    app._collapse_input()                      # card hidden and nothing to show: the placeholder text returns
    app._refresh_results_view()
    pump(app)
    assert app.results_placeholder.cget("text") == "Results will fill this window after you press Compare."
    assert app.results_placeholder.winfo_manager() == "pack"


def test_j_result_then_clear_returns_to_idle_layout(shown, tmp_path):
    app = shown
    app._on_compare_done(make_res(tmp_path))
    assert app.notebook.winfo_manager() == "pack"
    app._clear_file_result()
    app._refresh_results_view()
    assert app.notebook.winfo_manager() == ""
    assert app.results_placeholder.winfo_manager() == "pack"   # input card is collapsed: placeholder shown
    app._expand_input()
    app._refresh_results_view()
    pump(app)
    assert app.notebook.winfo_manager() == ""
    assert app.results_placeholder.winfo_manager() == ""       # idle with the card shown: card fills the window


@pytest.mark.parametrize("module_dir", ["after", "before"])
def test_i_no_app_callbacks_left_after_closing_child_window(tk_root, dialogs, tmp_path, monkeypatch, module_dir):
    """A child window shares the parent's Tcl interpreter, so timers it leaves behind really fire. Run the same
    sequence on the current module and on the frozen pre-change copy to tell a regression from an old bug."""
    if module_dir == "before":
        import importlib.util
        spec = importlib.util.spec_from_file_location("tc_before", GOLDEN / "text_compare_tool_new.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    else:
        mod = m
    errs = []
    tk_root.report_callback_exception = lambda *a: errs.append(a)
    child = tk.Toplevel(tk_root)
    child.geometry("1100x900+-3000+-3000")
    app = mod.TextComparisonApp(child)
    app.parent_app = tk_root
    tk_root.withdraw()
    child.update()
    child.geometry("1100x700")
    child.update()
    app._apply_card_fill()                     # closing right after a resize and a refit: timers pending
    app._on_closing()
    end = time.time() + 0.7
    while time.time() < end:
        tk_root.update()
        time.sleep(0.01)
    info = tk_root.tk.splitlist(tk_root.tk.call("after", "info"))
    left = [str(tk_root.tk.call("after", "info", j)) for j in info]
    mine = [x for x in left if any(k in x for k in ("_fit_card_fill_pady", "_on_root_resized", "_poll_queue",
                                                    "_schedule_placeholder_image", "_on_tab_changed"))]
    assert errs == []
    assert mine == []
