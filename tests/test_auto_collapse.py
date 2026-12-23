"""T8: auto-collapse of the input card after a successful compare (AC-32..AC-35, Q12)."""
import time

import pytest

import text_compare_tool_new as m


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


def mk(path, text, enc="utf-8"):
    path.write_bytes(text.encode(enc))
    return str(path)


def set_files(app, old, new):
    app.folder_mode.set(False)
    app.folder_scope.set("two")
    app.old_file_path.set(old)
    app.new_file_path.set(new)


def compare(app):
    app.compare_btn.invoke()
    pump(app)


@pytest.fixture
def shown(app):
    show(app)
    return app


@pytest.fixture
def files(tmp_path):
    return (mk(tmp_path / "old.txt", "a\nb\nc\n"), mk(tmp_path / "new.txt", "a\nB\nc\n"))


def assert_collapsed(app):
    assert app._input_collapsed is True
    assert not app.input_card.winfo_ismapped()
    assert not app.mode_frame.winfo_ismapped()
    assert app.collapsed_bar.winfo_ismapped()
    assert app.notebook.winfo_ismapped()


def assert_expanded(app):
    assert app._input_collapsed is False
    assert app.input_card.winfo_ismapped()
    assert app.mode_frame.winfo_ismapped()
    assert not app.collapsed_bar.winfo_ismapped()


def test_initial_state_expanded(shown):
    assert_expanded(shown)


def test_success_collapses(shown, files):
    set_files(shown, *files)
    compare(shown)
    assert_collapsed(shown)
    assert shown.bar_files_var.get() == "old.txt \u2192 new.txt"
    assert shown.bar_enc_var.get() == "utf-8-sig / utf-8-sig"
    assert shown.bar_options_var.get() == "Options: 0 active"
    assert shown.bar_enc_label.winfo_ismapped()
    assert shown.change_btn.winfo_ismapped() and shown.compare_again_btn.winfo_ismapped()
    assert shown._last_run == "file"


def test_success_no_diff_collapses(shown, tmp_path):
    a = mk(tmp_path / "x.txt", "same\n")
    b = mk(tmp_path / "y.txt", "same\n")
    set_files(shown, a, b)
    compare(shown)
    assert shown.result["stats"]["total"] == 0
    assert_collapsed(shown)
    assert shown.bar_files_var.get() == "x.txt \u2192 y.txt"


def test_options_count_in_bar(shown, files):
    shown.ignore_case.set(True)
    shown.ignore_whitespace.set(True)
    set_files(shown, *files)
    n, _ = m.summarize_options(shown._options_state())
    compare(shown)
    assert n >= 2
    assert shown.bar_options_var.get() == f"Options: {n} active"


def test_encoding_differs_colour(shown, tmp_path):
    a = mk(tmp_path / "th.txt", "\u0e2a\u0e27\u0e31\u0e2a\u0e14\u0e35\n\u0e17\u0e14\u0e2a\u0e2d\u0e1a\n", "cp874")
    b = mk(tmp_path / "u8.txt", "\u0e2a\u0e27\u0e31\u0e2a\u0e14\u0e35\n\u0e17\u0e14\u0e2a\u0e2d\u0e1a\n", "utf-8")
    set_files(shown, a, b)
    compare(shown)
    A, B = shown.result["A"], shown.result["B"]
    assert A.encoding != B.encoding
    assert shown.bar_enc_var.get() == f"{A.encoding} / {B.encoding}"


# ---- no collapse on failure ----
def test_no_collapse_on_cancel(shown, files, monkeypatch):
    def slow(o, cancel, progress=None):
        while not cancel.is_set():
            time.sleep(0.01)
        raise m.Cancelled()
    monkeypatch.setattr(m, "compare_files", slow)
    set_files(shown, *files)
    shown.compare_btn.invoke()
    shown.root.update()
    assert shown._busy
    shown._cancel_task()
    pump(shown)
    assert_expanded(shown)
    assert shown._last_run is None


def test_no_collapse_on_error(shown, files, monkeypatch, dialogs):
    def boom(o, cancel, progress=None):
        raise ValueError("boom")
    monkeypatch.setattr(m, "compare_files", boom)
    set_files(shown, *files)
    compare(shown)
    assert_expanded(shown)
    assert dialogs["showerror"]


def test_no_collapse_on_validate_fail(shown, tmp_path, dialogs):
    set_files(shown, str(tmp_path / "nope1.txt"), str(tmp_path / "nope2.txt"))
    compare(shown)
    assert_expanded(shown)
    assert dialogs["showerror"]
    shown.old_file_path.set("")
    compare(shown)
    assert_expanded(shown)


def test_compare_again_failure_keeps_collapsed_and_result(shown, files, monkeypatch, dialogs):
    set_files(shown, *files)
    compare(shown)
    old_result = shown.result
    assert_collapsed(shown)

    def boom(o, cancel, progress=None):
        raise ValueError("boom")
    monkeypatch.setattr(m, "compare_files", boom)
    shown.compare_again_btn.invoke()
    pump(shown)
    assert_collapsed(shown)
    assert shown.result is old_result
    assert shown.notebook.winfo_ismapped()
    assert dialogs["showerror"]


# ---- Excel export ----
@pytest.mark.parametrize("collapsed", [True, False])
def test_excel_export_keeps_state(shown, files, tmp_path, dialogs, collapsed):
    set_files(shown, *files)
    compare(shown)
    assert shown.result["stats"]["total"] > 0
    if not collapsed:
        shown._expand_input()
        shown.root.update()
    out = tmp_path / "out.xlsx"
    dialogs["returns"]["asksaveasfilename"] = str(out)
    shown._export_excel()
    pump(shown)
    assert out.exists() and out.stat().st_size > 0
    if collapsed:
        assert_collapsed(shown)
    else:
        assert_expanded(shown)
        assert shown.notebook.winfo_ismapped()


# ---- change / compare again ----
def test_change_button_expands_keeps_state(shown, files):
    set_files(shown, *files)
    shown.ignore_whitespace.set(True)
    compare(shown)
    res = shown.result
    shown.change_btn.invoke()
    shown.root.update()
    assert_expanded(shown)
    assert shown.old_file_path.get() == files[0]
    assert shown.new_file_path.get() == files[1]
    assert shown.ignore_whitespace.get() is True
    assert shown.result is res
    assert shown.notebook.winfo_ismapped()
    assert shown.diff_tree.get_children()


def test_compare_again_uses_current_options_and_recollapses(shown, tmp_path):
    a = mk(tmp_path / "a.txt", "Hello\nworld\n")
    b = mk(tmp_path / "b.txt", "hello\nworld\n")
    set_files(shown, a, b)
    compare(shown)
    assert shown.result["stats"]["total"] > 0
    shown.change_btn.invoke()
    shown.root.update()
    shown.ignore_case.set(True)
    shown.compare_again_btn.state(["!disabled"])  # not mapped while expanded, but callable
    shown._compare_again()
    pump(shown)
    assert shown.result["stats"]["total"] == 0
    assert_collapsed(shown)
    assert shown.bar_options_var.get() == "Options: 1 active"


def test_compare_again_button_from_collapsed(shown, tmp_path):
    a = mk(tmp_path / "a.txt", "one\n")
    b = mk(tmp_path / "b.txt", "two\n")
    set_files(shown, a, b)
    compare(shown)
    first = shown.result
    shown.compare_again_btn.invoke()
    pump(shown)
    assert shown.result is not first
    assert_collapsed(shown)


def test_compare_again_while_busy_starts_nothing(shown, files, monkeypatch):
    calls = []

    def slow(o, cancel, progress=None):
        calls.append(1)
        while not cancel.is_set():
            time.sleep(0.01)
        raise m.Cancelled()
    set_files(shown, *files)
    compare(shown)
    monkeypatch.setattr(m, "compare_files", slow)
    shown.compare_again_btn.invoke()
    shown.root.update()
    assert shown._busy
    assert shown.compare_again_btn.instate(["disabled"])
    shown._compare_again()
    shown.compare_again_btn.invoke()
    shown.root.update()
    time.sleep(0.2)
    shown.root.update()
    assert len(calls) == 1
    shown._cancel_task()
    pump(shown)
    assert not shown._busy
    assert_collapsed(shown)
    assert not shown.compare_again_btn.instate(["disabled"])


def test_show_in_main_while_collapsed(shown, files, tmp_path):
    set_files(shown, *files)
    compare(shown)
    o = dict(shown._snapshot_options(), old_path=mk(tmp_path / "p.txt", "1\n2\n"),
             new_path=mk(tmp_path / "q.txt", "1\n3\n"))
    res = m.compare_files(o, m.threading.Event())
    shown._show_in_main(res)
    shown.root.update()
    assert_collapsed(shown)
    assert shown.bar_files_var.get() == "p.txt \u2192 q.txt"


# ---- clear ----
def test_clear_results_expands(shown, files):
    set_files(shown, *files)
    compare(shown)
    assert_collapsed(shown)
    shown._clear_results()
    shown.root.update()
    assert_expanded(shown)
    assert not shown.notebook.winfo_ismapped()
    assert not shown.collapsed_bar.winfo_ismapped()
    assert shown._last_run is None
    assert shown.result is None


# ---- folder mode ----
class FakeDlg:
    created = []

    def __init__(self, app, fres):
        FakeDlg.created.append(fres)


def make_dirs(tmp_path):
    da, db = tmp_path / "dirA", tmp_path / "dirB"
    da.mkdir()
    db.mkdir()
    mk(da / "f.txt", "a\nb\n")
    mk(db / "f.txt", "a\nc\n")
    return da, db


def test_folder_mode_collapse(shown, tmp_path, monkeypatch):
    monkeypatch.setattr(m, "FolderResultDialog", FakeDlg)
    da, db = make_dirs(tmp_path)
    shown.compare_mode.set("folders")
    shown._on_mode_change()
    shown.old_file_path.set(str(da))
    shown.new_file_path.set(str(db))
    compare(shown)
    assert shown._last_run == "folder"
    assert shown._input_collapsed is True
    assert not shown.input_card.winfo_ismapped()
    assert shown.collapsed_bar.winfo_ismapped()
    assert shown.bar_files_var.get() == "dirA \u2192 dirB"
    assert not shown.bar_enc_label.winfo_ismapped()
    assert shown.bar_enc_var.get() == ""


def test_one_folder_mode_collapse(shown, tmp_path, monkeypatch):
    monkeypatch.setattr(m, "FolderResultDialog", FakeDlg)
    d = tmp_path / "datedir"
    d.mkdir()
    mk(d / "rep_20240101.txt", "a\n")
    mk(d / "rep_20240201.txt", "b\n")
    shown.compare_mode.set("one_folder")
    shown._on_mode_change()
    shown.old_file_path.set(str(d))
    compare(shown)
    assert shown._last_run == "folder"
    assert shown._input_collapsed is True
    assert shown.bar_files_var.get() == "datedir (pair by date)"
    assert not shown.bar_enc_label.winfo_ismapped()


def test_file_then_folder_shows_folder_names(shown, files, tmp_path, monkeypatch):
    monkeypatch.setattr(m, "FolderResultDialog", FakeDlg)
    set_files(shown, *files)
    compare(shown)
    assert shown.bar_files_var.get() == "old.txt \u2192 new.txt"
    shown._expand_input()
    shown.root.update()
    da, db = make_dirs(tmp_path)
    shown.compare_mode.set("folders")
    shown._on_mode_change()
    shown.old_file_path.set(str(da))
    shown.new_file_path.set(str(db))
    compare(shown)
    assert shown._last_run == "folder"
    assert shown.result is None  # T20: starting a folder run clears the old file result
    assert shown.bar_files_var.get() == "dirA \u2192 dirB"
    assert not shown.bar_enc_label.winfo_ismapped()
    assert shown.collapsed_bar.winfo_ismapped()


# ---- layout ----
def test_long_names_buttons_inside_window(shown, tmp_path):
    long = "x" * 96 + ".txt"
    a = mk(tmp_path / ("o" + long), "a\n")
    b = mk(tmp_path / ("n" + long), "b\n")
    set_files(shown, a, b)
    compare(shown)
    shown.root.update()
    assert_collapsed(shown)
    rx, rw = shown.root.winfo_rootx(), shown.root.winfo_width()
    assert rw >= 1000
    for btn in (shown.change_btn, shown.compare_again_btn):
        assert btn.winfo_ismapped()
        assert btn.winfo_rootx() >= rx
        assert btn.winfo_rootx() + btn.winfo_width() <= rx + rw
        assert btn.winfo_width() > 20
