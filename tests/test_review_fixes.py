"""T20: review fixes - _show_in_main while busy, and clearing the old file result on a folder run."""
import time

import pytest

import text_compare_tool_new as m

BUSY_HINT = "A task is running"


def show(app, w=1000, h=700):
    app.root.geometry(f"{w}x{h}+-3000+-3000")
    app.root.deiconify()
    app.root.update()


def pump(app, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        app.root.update()
        if not app._busy and app._q.empty():
            app.root.update()
            return
        time.sleep(0.02)
    raise AssertionError("timeout waiting for _busy to become False")


def mk(path, text):
    path.write_bytes(text.encode("utf-8"))
    return str(path)


def wait_until_cancelled(progress, cancel):
    while not cancel.is_set():
        time.sleep(0.01)
    raise m.Cancelled()


class FakeDlg:
    def __init__(self, app, fres):
        pass


@pytest.fixture
def shown(app):
    show(app)
    return app


@pytest.fixture
def compared(shown, tmp_path):
    shown.folder_mode.set(False)
    shown.folder_scope.set("two")
    shown.old_file_path.set(mk(tmp_path / "old.txt", "a\nb\nc\n"))
    shown.new_file_path.set(mk(tmp_path / "new.txt", "a\nB\nc\n"))
    shown.compare_btn.invoke()
    pump(shown)
    assert shown.result["stats"]["total"] > 0
    return shown


def other_result(app, tmp_path):
    o = dict(app._snapshot_options(), old_path=mk(tmp_path / "p.txt", "1\n2\n"),
             new_path=mk(tmp_path / "q.txt", "1\n3\n"))
    return m.compare_files(o, m.threading.Event())


def set_folders(app, tmp_path):
    da, db = tmp_path / "dirA", tmp_path / "dirB"
    da.mkdir()
    db.mkdir()
    mk(da / "f.txt", "a\nb\n")
    mk(db / "f.txt", "a\nb\n")
    app.compare_mode.set("folders")
    app._on_mode_change()
    app.old_file_path.set(str(da))
    app.new_file_path.set(str(db))


def assert_file_result_cleared(app):
    assert app.result is None
    for v in (app.res_total_var, app.res_changed_var, app.res_removed_var, app.res_added_var,
              app.res_time_var):
        assert v.get() == ""
    assert not app.diff_tree.get_children()
    assert app.stats_text.get("1.0", "end-1c") == ""
    assert app.export_btn.instate(["disabled"])
    assert app.export_tab_btn.instate(["disabled"])


# ---- 1) _show_in_main while a task is running ----
def test_show_in_main_while_busy_keeps_task_running(compared, tmp_path):
    app = compared
    old = app.result
    res = other_result(app, tmp_path)
    app._run_bg("Test task", wait_until_cancelled, lambda r: None)
    app.root.update()
    ev = app._cancel
    try:
        app._show_in_main(res)
        assert app._busy is True
        assert app.cancel_btn.instate(["!disabled"])
        assert app.compare_btn.instate(["disabled"])
        assert app.compare_again_btn.instate(["disabled"])
        assert app.result is old
        assert app._cancel is ev
        assert BUSY_HINT in app.status_var.get()
        assert "Cancel" in app.status_var.get()
    finally:
        app._cancel_task()
        pump(app)


def test_cancel_still_works_after_blocked_show_in_main(compared, tmp_path):
    app = compared
    res = other_result(app, tmp_path)
    app._run_bg("Test task", wait_until_cancelled, lambda r: None)
    ev = app._cancel
    app._show_in_main(res)
    app.cancel_btn.invoke()
    assert ev.is_set()
    pump(app)
    assert not app._busy
    assert app.status_var.get() == "Test task cancelled"
    assert app.cancel_btn.instate(["disabled"])


def test_open_in_main_from_dialog_while_busy(compared, tmp_path):
    app = compared
    old = app.result
    fres = {"old_dir": str(tmp_path), "new_dir": str(tmp_path), "single": False, "compared": 1,
            "elapsed": 0.0, "entries": [{"name": "p.txt", "status": "diff",
                                         "res": other_result(app, tmp_path)}]}
    dlg = m.FolderResultDialog(app, fres)
    app.root.update()
    try:
        dlg.listbox.selection_set(0)
        app._run_bg("Test task", wait_until_cancelled, lambda r: None)
        dlg._open_in_main()
        assert app._busy is True
        assert app.result is old
        assert BUSY_HINT in app.status_var.get()
    finally:
        app._cancel_task()
        pump(app)
        dlg.top.destroy()


def test_show_in_main_when_idle_unchanged(compared, tmp_path):
    app = compared
    assert app._input_collapsed is True
    res = other_result(app, tmp_path)
    app._show_in_main(res)
    app.root.update()
    assert app.result is res
    assert app._busy is False
    assert app.cancel_btn.instate(["disabled"])
    assert app.status_var.get() == "Showing p.txt"
    assert app._last_run == "file"
    assert app._input_collapsed is True
    assert app.bar_files_var.get() == "p.txt \u2192 q.txt"
    assert app.export_btn.instate(["!disabled"])


# ---- 2) starting a folder run clears the old file result ----
def test_folder_run_clears_old_file_result(compared, tmp_path, monkeypatch):
    app = compared
    assert app.export_btn.instate(["!disabled"])
    monkeypatch.setattr(m, "FolderResultDialog", FakeDlg)
    set_folders(app, tmp_path)
    app.compare_btn.invoke()
    assert app._busy
    assert_file_result_cleared(app)
    assert not app.notebook.winfo_ismapped()
    pump(app)
    app.root.update()
    assert app._last_run == "folder"
    assert app.folder_result is not None
    assert_file_result_cleared(app)
    assert not app.notebook.winfo_ismapped()


def test_folder_run_then_open_file_enables_export(compared, tmp_path, monkeypatch):
    app = compared
    monkeypatch.setattr(m, "FolderResultDialog", FakeDlg)
    set_folders(app, tmp_path)
    app.compare_btn.invoke()
    pump(app)
    res = other_result(app, tmp_path)
    app._show_in_main(res)
    app.root.update()
    assert app.result is res
    assert app.res_total_var.get() != ""
    assert app.export_btn.instate(["!disabled"])
    assert app.notebook.winfo_ismapped()
