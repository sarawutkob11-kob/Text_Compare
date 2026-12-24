"""Smallest allowed window (root.minsize) in every state: nothing important may be clipped, and closing right
after a resize must leave no Tk error or pending after job.  Real Tk, off-screen, no mainloop, synthetic files."""
import threading
import time

import pytest

import text_compare_tool_new as m

NB_MIN_USABLE = 150     # px: a notebook (tab strip + a few rows) smaller than this is not usable


def pump(app, seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        app.root.update()
        time.sleep(0.01)


def make_res(tmp_path):
    po, pn = tmp_path / "o.txt", tmp_path / "n.txt"
    po.write_text("\n".join(f"line {i}" for i in range(30)) + "\n", encoding="utf-8")
    pn.write_text("\n".join(f"line {i}" + (" x" if i % 7 == 0 else "") for i in range(30)) + "\n", encoding="utf-8")
    o = {"old_path": str(po), "new_path": str(pn), "enc_mode": "auto", "enc_old": "utf-8", "enc_new": "utf-8",
         "enc_both": "utf-8", "ignore_ws": False, "ignore_case": False, "context": 3, "sort_on": False,
         "sort_mode": "line", "sort_order": "asc", "sort_col": 1, "sort_delim": ",", "filter_on": False,
         "filters": [], "filter_delim": ",", "filter_match": "all", "col_delim": None}
    return m.compare_files(o, threading.Event())


def at_min(app):
    root = app.root
    root.deiconify()
    w, h = root.minsize()
    root.geometry(f"{w}x{h}+-3000+-3000")
    pump(app)
    return w, h


def fully_inside(app, w, name):
    root = app.root
    assert w.winfo_ismapped(), f"{name} not mapped"
    x = w.winfo_rootx() - root.winfo_rootx()
    y = w.winfo_rooty() - root.winfo_rooty()
    assert x >= 0 and y >= 0, f"{name} starts outside the window"
    assert x + w.winfo_width() <= root.winfo_width() + 1, f"{name} right edge clipped"
    assert y + w.winfo_height() <= root.winfo_height() + 1, f"{name} bottom clipped"
    assert w.winfo_height() >= w.winfo_reqheight() - 1, (
        f"{name} squeezed: h={w.winfo_height()} req={w.winfo_reqheight()}")
    assert w.winfo_width() >= w.winfo_reqwidth() - 1, (
        f"{name} narrowed: w={w.winfo_width()} req={w.winfo_reqwidth()}")


def check_fixed_chrome(app):
    fully_inside(app, app._status_frame, "status bar")
    fully_inside(app, app.header_bar, "header")


def test_min_idle(app):
    at_min(app)
    check_fixed_chrome(app)
    fully_inside(app, app.compare_btn, "Compare")
    assert app.options_panel.winfo_ismapped()


def test_min_idle_card_every_option_widget_inside(app):
    at_min(app)
    bottom = app.root.winfo_rooty() + app.root.winfo_height()
    for w in _walk(app.options_panel):
        if w.winfo_ismapped() and w.winfo_class() in ("TCheckbutton", "TRadiobutton", "TCombobox", "TSpinbox", "TButton"):
            assert w.winfo_rooty() + w.winfo_height() <= bottom + 1, f"{w} below the window at the minimum size"


def _walk(w):
    yield w
    for c in w.winfo_children():
        yield from _walk(c)


def test_min_file_result_input_collapsed(app, tmp_path):
    app._on_compare_done(make_res(tmp_path))
    at_min(app)
    assert app._input_collapsed
    check_fixed_chrome(app)
    fully_inside(app, app.compare_again_btn, "Compare again")
    fully_inside(app, app.change_btn, "Change files & options")
    assert app.notebook.winfo_height() >= 200


def test_min_folder_result_input_collapsed(app):
    app._last_run = "folder"
    app.folder_result = {"entries": [], "compared": 0, "single": False, "old_dir": "a", "new_dir": "b"}
    app._refresh_results_view()
    app._collapse_input()
    at_min(app)
    check_fixed_chrome(app)
    fully_inside(app, app.compare_again_btn, "Compare again")
    fully_inside(app, app.change_btn, "Change files & options")


def test_min_folder_result_card_shown(app):
    app.folder_result = {"entries": [], "compared": 0, "single": False}
    app._refresh_results_view()
    at_min(app)
    check_fixed_chrome(app)
    fully_inside(app, app.compare_btn, "Compare")
    fully_inside(app, app.folder_btn, "Folder Results") if app.folder_btn.winfo_ismapped() else None


def test_min_file_result_after_change_files_and_options(app, tmp_path):
    """BUG (reported): Compare -> 'Change files & options' at the minimum size leaves the notebook ~12 px high."""
    app._on_compare_done(make_res(tmp_path))
    app._expand_input()
    at_min(app)
    check_fixed_chrome(app)
    fully_inside(app, app.compare_btn, "Compare")
    assert app.notebook.winfo_height() >= NB_MIN_USABLE, (
        f"results notebook is only {app.notebook.winfo_height()} px high at minsize {app.root.minsize()}")


def test_min_change_files_then_compare_again_restores_room(app, tmp_path):
    app._on_compare_done(make_res(tmp_path))
    at_min(app)
    h_collapsed = app.notebook.winfo_height()
    app._expand_input()
    pump(app)
    app._collapse_input()
    pump(app)
    assert abs(app.notebook.winfo_height() - h_collapsed) <= 2


@pytest.mark.parametrize("state", ["idle", "file", "folder", "file_expanded"])
def test_close_right_after_resize_leaves_no_error_or_job(tk_root, dialogs, tmp_path, state):
    errors = []
    tk_root.report_callback_exception = lambda *a: errors.append(a)
    app = m.TextComparisonApp(tk_root)
    tk_root.deiconify()
    tk_root.update()
    if state.startswith("file"):
        app._on_compare_done(make_res(tmp_path))
        if state == "file_expanded":
            app._expand_input()
    elif state == "folder":
        app.folder_result = {"entries": [], "compared": 0, "single": False}
        app._refresh_results_view()
    tk_root.geometry("1000x700+-3000+-3000")
    tk_root.update()
    tk_root.geometry("1200x900+-3000+-3000")     # schedules debounce / idle fit, do NOT pump
    app._on_closing()
    assert errors == []
    for _ in range(3):
        try:
            tk_root.update()
        except Exception:
            break
    assert errors == []
    assert not getattr(app, "_root_cfg_job", None) and not getattr(app, "_card_fit_job", None)
