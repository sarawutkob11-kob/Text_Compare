"""Final QA round: read-only Save diff target, folder column totals vs table, Compare again + Clear/Cancel,
options panel lifecycle edge cases, OUTPUT row in every encoding mode, window not mapped, close mid-work.
Real Tk off-screen, no mainloop, synthetic data in tmp_path only."""
import os
import stat
import threading
import time
import tkinter as tk
from collections import Counter

import pytest

import text_compare_tool_new as m
from test_logic_g import ORIGINAL, pump_idle, start_save, rows
from test_min_window import at_min, make_res, pump
from test_layout_l import _inside_panel


# ------------------------------------------------------------------ (a) read-only / locked Save diff target

@pytest.mark.parametrize("fmt", ["unified", "context", "html"])
def test_save_diff_to_read_only_target_keeps_file_and_reports(app, dialogs, tmp_path, fmt):
    target = tmp_path / "report.out"
    target.write_bytes(ORIGINAL)
    os.chmod(target, stat.S_IREAD)
    try:
        start_save(app, dialogs, tmp_path, fmt, target)
        pump_idle(app)
        assert target.read_bytes() == ORIGINAL
        assert not list(tmp_path.glob("*.tmp"))
        assert dialogs["showerror"], "the user must be told the save failed"
        assert not dialogs["showinfo"]
    finally:
        os.chmod(target, stat.S_IWRITE | stat.S_IREAD)


@pytest.mark.parametrize("fmt", ["unified", "context", "html"])
def test_save_diff_user_cancel_dialog_writes_nothing(app, dialogs, tmp_path, fmt):
    start_save(app, dialogs, tmp_path, fmt, "")      # the file dialog returns "" when the user cancels
    pump_idle(app)
    assert not list(tmp_path.glob("*.out")) and not list(tmp_path.glob("*.tmp"))
    assert not dialogs["showerror"]


# ------------------------------------------------------------------ (b) folder column mode totals

def _csv(path, lines):
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.mark.parametrize("na,nb", [(3, 2), (2, 3), (3, 3)])
def test_folder_column_mode_dialog_matches_main_table(app, dialogs, tmp_path, monkeypatch, na, nb):
    od, nd = tmp_path / "o", tmp_path / "n"
    od.mkdir()
    nd.mkdir()
    _csv(od / "a.csv", ["id,n,p,q"] + rows("a", na) + ["end,,,"])
    _csv(nd / "a.csv", ["id,n,p,q"] + rows("b", nb) + ["end,,,"])
    _csv(od / "same.csv", ["h,h", "1,1"])
    _csv(nd / "same.csv", ["h,h", "1,1"])
    monkeypatch.setattr(m.TextComparisonApp, "_show_folder_results", lambda self: None)
    app.folder_mode.set(True)
    app.folder_scope.set("two")
    app.old_file_path.set(str(od))
    app.new_file_path.set(str(nd))
    app.file_extension.set(".csv")
    app.detect_columns.set(True)
    app.column_delimiter.set(",")
    app._start_comparison()
    pump_idle(app)
    entry = next(e for e in app.folder_result["entries"] if e["name"] == "a.csv")
    assert entry["status"] == "diff"
    d = m.FolderResultDialog(app, app.folder_result)
    try:
        d.top.update()
        idx = [e["name"] for e in app.folder_result["entries"]].index("a.csv")
        d.listbox.selection_clear(0, tk.END)
        d.listbox.selection_set(idx)
        d._on_select()
        detail = d.detail_var.get()
        d._open_in_main()
    finally:
        d.top.destroy()
    app.root.update()
    c = Counter(app.diff_tree.set(i, "type") for i in app.diff_tree.get_children())
    assert detail == f"{c['Changed']:,} changed \u00b7 {c['Removed']:,} removed \u00b7 {c['Added']:,} added"
    assert app.diff_count_var.get() == (f"{sum(c.values())} differences: {c['Changed']} changed, "
                                        f"{c['Removed']} removed, {c['Added']} added")
    assert app.res_changed_var.get() == f"~ {c['Changed']} changed"
    assert entry["res"]["stats"]["total"] == sum(c.values())


# ------------------------------------------------------------------ (c) Compare again, Clear, Cancel

def _two_files(tmp_path, n=40):
    po, pn = tmp_path / "o.txt", tmp_path / "n.txt"
    po.write_text("\n".join(f"line {i}" for i in range(n)) + "\n", encoding="utf-8")
    pn.write_text("\n".join(f"line {i}" + (" x" if i % 5 == 0 else "") for i in range(n)) + "\n", encoding="utf-8")
    return po, pn


def _gate_compare(monkeypatch):
    gate = threading.Event()
    real = m.compare_with_row_stats

    def slow(o, cancel, progress=None):
        while not gate.is_set() and not cancel.is_set():
            time.sleep(0.01)
        if cancel.is_set():
            raise m.Cancelled()
        return real(o, cancel, progress)
    monkeypatch.setattr(m, "compare_with_row_stats", slow)
    return gate


def test_compare_again_blocks_clear_and_cancel_restores(app, tmp_path, monkeypatch):
    po, pn = _two_files(tmp_path)
    app.old_file_path.set(str(po))
    app.new_file_path.set(str(pn))
    app._on_compare_done(m.compare_with_row_stats(app._snapshot_options(), threading.Event()))
    first = app.result
    gate = _gate_compare(monkeypatch)
    app._compare_again()
    app.root.update()
    assert app._busy
    assert "disabled" in app.clear_btn.state() and "disabled" in app.compare_again_btn.state()
    app.clear_btn.invoke()                        # a disabled ttk button ignores invoke
    app._clear_results()                          # and the handler itself refuses while busy
    assert app.result is first and app.diff_tree.get_children()
    app._compare_again()                          # no second run while busy
    assert threading.active_count() < 50
    app._cancel_task()
    pump_idle(app)
    assert app.result is first                    # cancelled run keeps the previous result
    assert "disabled" not in app.clear_btn.state()
    assert app.status_var.get().endswith("cancelled")
    app._clear_results()
    assert app.result is None
    gate.set()


def test_compare_again_then_finish_replaces_result(app, tmp_path, monkeypatch):
    po, pn = _two_files(tmp_path)
    app.old_file_path.set(str(po))
    app.new_file_path.set(str(pn))
    app._on_compare_done(m.compare_with_row_stats(app._snapshot_options(), threading.Event()))
    first = app.result
    app._compare_again()
    pump_idle(app)
    assert app.result is not first and app.result["stats"] == first["stats"]


# ------------------------------------------------------------------ (d) panel lifecycle

def test_panel_returns_after_clear_in_file_and_folder_mode(app, tmp_path):
    app.root.deiconify()
    for kind in ("file", "folder", "file"):
        if kind == "file":
            app._on_compare_done(make_res(tmp_path))
        else:
            app._on_folder_done({"entries": [], "compared": 0, "single": False, "old_dir": "a", "new_dir": "b",
                                 "elapsed": 0.1})
        at_min(app)
        assert not app.options_panel.winfo_ismapped()
        app._clear_results()
        pump(app)
        assert app.options_panel.winfo_ismapped(), kind
        assert not app.results_placeholder.winfo_ismapped()


def test_collapse_expand_compare_cycle_keeps_layout(app, tmp_path):
    app.root.deiconify()
    app.root.geometry("1100x760+-3000+-3000")
    pump(app)
    heights = []
    for _ in range(3):
        app._on_compare_done(make_res(tmp_path))
        pump(app)
        heights.append(app.notebook.winfo_height())
        app._expand_input()
        pump(app)
        assert app.compare_btn.winfo_ismapped()
    assert max(heights) - min(heights) <= 2
    assert app.options_panel.winfo_manager() in ("pack", "")


def test_on_compare_done_twice_in_a_row(app, tmp_path):
    errors = []
    app.root.report_callback_exception = lambda *a: errors.append(a)
    app.root.deiconify()
    app.root.geometry("1100x760+-3000+-3000")
    res = make_res(tmp_path)
    app._on_compare_done(res)
    app._on_compare_done(res)
    pump(app)
    assert not errors
    assert app.notebook.winfo_ismapped() and app.notebook.winfo_height() > 150
    assert len(app.diff_tree.get_children()) == len(
        [1 for r in m.iter_diff_rows(res["A"], res["B"], res["ops"], None, res["norm"])])
    assert app._input_collapsed


# ------------------------------------------------------------------ (e) no oscillation in "Change files & options"

@pytest.mark.parametrize("h", [640, 700, 745, 760, 790, 820, 900])
def test_change_files_panel_state_is_stable_at_any_height(app, tmp_path, h):
    app._on_compare_done(make_res(tmp_path))
    app._expand_input()
    app.root.deiconify()
    app.root.geometry(f"1100x{h}+-3000+-3000")
    pump(app, 0.3)
    seen = []
    for _ in range(8):
        pump(app, 0.12)
        seen.append(app.options_panel.winfo_ismapped())
    assert len(set(seen)) == 1, seen
    assert app.compare_btn.winfo_ismapped()
    # a repeated identical-size configure must not flip it either
    for _ in range(3):
        app.root.geometry(f"1100x{h}+-3000+-3000")
        pump(app, 0.12)
        assert app.options_panel.winfo_ismapped() == seen[0]


def test_one_pixel_jitter_around_the_threshold_settles(app, tmp_path):
    app._on_compare_done(make_res(tmp_path))
    app._expand_input()
    app.root.deiconify()
    app.MIN_NOTEBOOK_WITH_OPTIONS = 120
    flips = 0
    last = None
    for h in list(range(840, 900, 3)) + list(range(900, 840, -3)):
        app.root.geometry(f"1100x{h}+-3000+-3000")
        pump(app, 0.1)
        cur = app.options_panel.winfo_ismapped()
        flips += last is not None and cur != last
        last = cur
    assert flips <= 2          # shown -> hidden on the way down, hidden -> shown on the way up, nothing more


# ------------------------------------------------------------------ (f) OUTPUT row at ~1000 px

@pytest.mark.parametrize("mode", ["auto", "same", "separate"])
@pytest.mark.parametrize("size", ["1000x700", "1010x760"])
def test_output_row_at_1000_every_mode(app, mode, size):
    app.encoding_mode.set(mode)
    for _ in range(2):                    # switching back and forth must not leave stale widgets
        app._create_encoding_widgets()
    app.root.deiconify()
    app.root.geometry(f"{size}+-3000+-3000")
    pump(app)
    assert not _inside_panel(app, app._out_group)
    assert not _inside_panel(app, app._enc_group)


def test_switching_encoding_modes_keeps_output_row_inside(app):
    app.root.deiconify()
    app.root.geometry("1000x700+-3000+-3000")
    pump(app)
    for mode in ("auto", "same", "separate", "auto", "separate", "same"):
        app.encoding_mode.set(mode)
        app._create_encoding_widgets()
        pump(app, 0.15)
        assert not _inside_panel(app, app._out_group), mode


# ------------------------------------------------------------------ (g) window not mapped / deiconify later

def test_resize_while_withdrawn_then_deiconify_layout_recovers(app, tmp_path):
    app.root.withdraw()
    app._on_compare_done(make_res(tmp_path))
    app._expand_input()
    app.root.geometry("1000x640+-3000+-3000")
    for _ in range(3):
        app.root.update()
    app.root.deiconify()
    pump(app, 0.5)
    first = app.options_panel.winfo_ismapped()
    app.root.geometry("1000x960+-3000+-3000")
    pump(app, 0.5)
    assert app.options_panel.winfo_ismapped()           # the next Configure fixes any wrong early decision
    app.root.geometry("1000x640+-3000+-3000")
    pump(app, 0.5)
    assert not app.options_panel.winfo_ismapped()
    assert app.compare_btn.winfo_ismapped() and app.notebook.winfo_height() >= 150
    assert first in (True, False)


def test_options_fit_check_while_unmapped_does_not_raise(app, tmp_path):
    app.root.withdraw()
    app._on_compare_done(make_res(tmp_path))
    app._expand_input()
    for _ in range(3):
        app._apply_card_fill()
        app._on_root_resized()
    app.root.deiconify()
    pump(app, 0.4)
    assert app.compare_btn.winfo_ismapped()


# ------------------------------------------------------------------ (i) close mid-work

def test_close_while_comparing_no_error_no_jobs(tk_root, dialogs, tmp_path, monkeypatch):
    errors = []
    tk_root.report_callback_exception = lambda *a: errors.append(a)
    app = m.TextComparisonApp(tk_root)
    tk_root.deiconify()
    po, pn = _two_files(tmp_path)
    app.old_file_path.set(str(po))
    app.new_file_path.set(str(pn))
    gate = _gate_compare(monkeypatch)
    app._start_comparison()
    tk_root.update()
    assert app._busy
    tk_root.geometry("1000x700+-3000+-3000")
    tk_root.update()
    tk_root.geometry("1200x900+-3000+-3000")
    app._on_closing()
    gate.set()
    for _ in range(3):
        try:
            tk_root.update()
        except tk.TclError:
            break
    assert errors == []
    end = time.time() + 5
    while time.time() < end and any(t.name != "MainThread" and t.is_alive() and t is not threading.current_thread()
                                    and t.daemon and "runner" in repr(t) for t in threading.enumerate()):
        time.sleep(0.05)
    assert not getattr(app, "_root_cfg_job", None) and not getattr(app, "_card_fit_job", None)
