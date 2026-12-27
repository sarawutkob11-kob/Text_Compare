"""X-Y9 (QA): the panel order through real flows: a folder comparison run by the Compare button, then the
"Change files & options" and "Clear Results" buttons.  Real Tk off-screen, no mainloop.
FolderResultDialog is faked: the real one opens a maximised window on the screen."""
import pytest

import text_compare_tool_new as m
from test_auto_collapse import pump as wait_done
from test_card_refit import geometry, open_app, set_paths
from test_min_window import pump
from test_options_panel_order import SHORT, TALL, assert_launch_order, order, panel_shown, resize


@pytest.fixture
def results(monkeypatch):
    opened = []
    monkeypatch.setattr(m, "FolderResultDialog", lambda app, fres: opened.append(fres))
    return opened


def make_dirs(tmp_path):
    for name, text in (("old", "a\nb\nc\n"), ("new", "a\nB\nc\n")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "data.txt").write_text(text, encoding="utf-8")
    return str(tmp_path / "old"), str(tmp_path / "new")


def open_folder_mode(app, tmp_path):
    open_app(app, SHORT)
    app.compare_mode.set("folders")
    app._on_mode_change()                   # clears both paths, so the paths are set afterwards
    old, new = make_dirs(tmp_path)
    app.old_file_path.set(old)
    app.new_file_path.set(new)
    pump(app, 0.3)


def launch_state(app):
    assert_launch_order(app)
    return geometry(app), order(app), app.options_panel.winfo_y()


def run_compare(app):
    app.compare_btn.invoke()
    wait_done(app)
    pump(app, 0.3)
    assert app._input_collapsed


def change_files(app):
    app.change_btn.invoke()
    pump(app, 0.3)


def clear_results(app):
    app.clear_btn.invoke()
    pump(app, 0.6)


def assert_visual_order(app, hint):
    """By position on screen, not only by pack order."""
    assert_launch_order(app)
    tops = [app._paths_frame, app.options_bar, app.options_panel]
    if hint:
        tops.insert(2, app.compare_hint_label)
    assert bool(app.compare_hint_var.get()) is hint
    ys = [w.winfo_rooty() for w in tops]
    assert ys == sorted(ys) and len(set(ys)) == len(ys)
    for above, below in zip(tops, tops[1:]):
        assert above.winfo_rooty() + above.winfo_height() <= below.winfo_rooty()


def test_folder_compare_change_files_then_clear(app, dialogs, results, tmp_path):
    open_folder_mode(app, tmp_path)
    launch = launch_state(app)
    for n in (1, 2, 3):
        run_compare(app)
        assert len(results) == n and results[-1]["compared"] == 1
        change_files(app)
        assert not panel_shown(app)         # really hidden, otherwise nothing is re-packed
        clear_results(app)
        assert_visual_order(app, hint=False)
        assert launch_state(app) == launch
    assert dialogs["showerror"] == []


def test_folder_result_resize_keeps_the_order(app, dialogs, results, tmp_path):
    open_folder_mode(app, tmp_path)
    run_compare(app)
    change_files(app)
    for _ in range(3):
        resize(app, SHORT)
        assert not panel_shown(app)
        resize(app, TALL)
        assert_visual_order(app, hint=False)
    assert dialogs["showerror"] == []


def test_resize_while_collapsed_then_change_files(app, dialogs, results, tmp_path):
    open_folder_mode(app, tmp_path)
    run_compare(app)
    change_files(app)
    assert not panel_shown(app)             # hidden once
    run_compare(app)                        # collapses again with the panel still unpacked
    resize(app, TALL)
    change_files(app)
    assert_visual_order(app, hint=False)
    assert dialogs["showerror"] == []


@pytest.mark.parametrize("empty_at_clear", [True, False])
def test_hint_toggled_while_hidden_then_clear_button(app, dialogs, results, tmp_path, empty_at_clear):
    open_folder_mode(app, tmp_path)
    old, new = app.old_file_path.get(), app.new_file_path.get()
    run_compare(app)
    change_files(app)
    if not empty_at_clear:
        set_paths(app, False)               # the hint appears, then goes away, both with the panel hidden
    assert not panel_shown(app)
    app.old_file_path.set("" if empty_at_clear else old)
    app.new_file_path.set("" if empty_at_clear else new)
    pump(app, 0.3)
    assert not panel_shown(app)
    clear_results(app)
    assert_visual_order(app, hint=empty_at_clear)
    assert dialogs["showerror"] == []


def test_mode_switch_while_hidden_then_clear(app, dialogs, results, tmp_path):
    open_folder_mode(app, tmp_path)
    run_compare(app)
    change_files(app)
    assert not panel_shown(app)
    app.compare_mode.set("files")
    app._on_mode_change()
    pump(app, 0.3)
    clear_results(app)
    assert_visual_order(app, hint=True)
    assert dialogs["showerror"] == []
