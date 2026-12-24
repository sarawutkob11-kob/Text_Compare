"""L group: options panel hidden while a result is shown (Change files & options), folder placeholder gap,
OUTPUT row never clipped.  Real Tk off-screen, no mainloop, synthetic files."""
import pytest

from test_min_window import at_min, make_res, pump


def _inside_panel(app, group):
    panel = app.options_panel
    pw = panel.winfo_width()
    px0 = panel.winfo_rootx()
    bad = []
    for w in group.winfo_children():
        right = w.winfo_rootx() - px0 + w.winfo_width()
        if not w.winfo_ismapped() or right > pw:
            bad.append((str(w), right, pw))
    return bad


@pytest.mark.parametrize("mode", ["same", "separate"])
@pytest.mark.parametrize("size", ["1000x700", "1305x816", "1540x900"])
def test_output_row_inside_panel(app, mode, size):
    app.encoding_mode.set(mode)
    app._create_encoding_widgets()
    app.root.deiconify()
    app.root.geometry(f"{size}+-3000+-3000")
    pump(app)
    assert not _inside_panel(app, app._out_group)
    for f in app._enc_group.winfo_children():
        if f is not app.encoding_widgets_frame:
            continue
        for sub in f.winfo_children():
            right = sub.winfo_rootx() - app.options_panel.winfo_rootx() + sub.winfo_width()
            assert right <= app.options_panel.winfo_width()


def test_min_change_files_hides_options_panel_keeps_compare(app, tmp_path):
    app._on_compare_done(make_res(tmp_path))
    app._expand_input()
    at_min(app)
    assert not app.options_panel.winfo_ismapped()
    assert app.compare_btn.winfo_ismapped()
    assert app.notebook.winfo_height() >= 150


def test_clear_results_restores_options_panel(app, tmp_path):
    app._on_compare_done(make_res(tmp_path))
    app._expand_input()
    app._clear_results()
    app.root.deiconify()
    pump(app)
    assert app.options_panel.winfo_ismapped()


def test_folder_done_placeholder_gap_is_collapsed_gap(app, dialogs):
    app._on_folder_done({"entries": [], "compared": 0, "single": False, "old_dir": "a", "new_dir": "b",
                         "elapsed": 0.1})
    pump(app)
    assert app._input_collapsed
    assert int(app.results_placeholder.pack_info()["pady"][0]) == app._px(40) or \
        str(app.results_placeholder.pack_info()["pady"]) in (str(app._px(40)), f"({app._px(40)}, 0)")


# ---- panel stays editable while the window is tall enough (MIN_NOTEBOOK_WITH_OPTIONS)
def _size(app, w, h):
    app.root.deiconify()
    app.root.geometry(f"{w}x{h}+-3000+-3000")
    pump(app)


def _tall(app):
    """Tallest window the screen allows; skip when even that cannot fit panel + the minimum notebook."""
    _size(app, 1100, 1300)
    return app.root.winfo_height()


def test_tall_window_with_file_result_shows_panel(app, tmp_path):
    app._on_compare_done(make_res(tmp_path))
    app._expand_input()
    if _tall(app) < 930:
        pytest.skip("screen too short to hold the options panel plus the minimum notebook")
    assert app.options_panel.winfo_ismapped()
    assert app.notebook.winfo_height() >= app._px(app.MIN_NOTEBOOK_WITH_OPTIONS) - app._px(24)


def test_tall_window_with_folder_result_shows_panel(app):
    app.folder_result = {"entries": [], "compared": 0, "single": False}
    app._refresh_results_view()
    if _tall(app) < 930:
        pytest.skip("screen too short")
    assert app.options_panel.winfo_ismapped()      # same rule as the file result (placeholder instead of notebook)


@pytest.mark.parametrize("size", [(1000, 700), (1305, 816)])
def test_file_result_normal_sizes_hide_panel_notebook_usable(app, tmp_path, size):
    app._on_compare_done(make_res(tmp_path))
    app._expand_input()
    _size(app, *size)
    assert not app.options_panel.winfo_ismapped()
    assert app.notebook.winfo_height() >= 150


def test_resize_small_large_small_toggles_panel_and_settles(app, tmp_path):
    """(d) Change files & options: panel follows the window height both ways and does not flip on its own."""
    app._on_compare_done(make_res(tmp_path))
    app._expand_input()
    app.MIN_NOTEBOOK_WITH_OPTIONS = 120      # reachable on any screen; same code path as the real value
    for _ in range(2):
        _size(app, 1100, 700)
        assert not app.options_panel.winfo_ismapped()
        _size(app, 1100, 900)
        assert app.options_panel.winfo_ismapped()
        assert app.notebook.winfo_height() >= app._px(120) - app._px(24)
        states = []
        for _ in range(5):
            pump(app, 0.15)
            states.append(app.options_panel.winfo_ismapped())
        assert states == [True] * 5
    _size(app, 1100, 700)
    assert not app.options_panel.winfo_ismapped()
    assert app.notebook.winfo_height() >= 150


def test_panel_decision_is_state_independent(app, tmp_path):
    """Calling the fit check with the panel shown or hidden gives the same answer (no oscillation)."""
    app._on_compare_done(make_res(tmp_path))
    app._expand_input()
    app.MIN_NOTEBOOK_WITH_OPTIONS = 120
    _size(app, 1100, 900)
    for _ in range(4):
        shown_answer = app._options_panel_fits()
        app._show_options_panel(False)
        app.root.update_idletasks()
        hidden_answer = app._options_panel_fits()
        assert shown_answer and hidden_answer
        app._show_options_panel(True)
        app.root.update_idletasks()


def test_clear_results_restores_panel_even_when_tall(app, tmp_path):
    app._on_compare_done(make_res(tmp_path))
    app._expand_input()
    _size(app, 1000, 700)
    assert not app.options_panel.winfo_ismapped()
    app._clear_results()
    pump(app)
    assert app.options_panel.winfo_ismapped()


_SWITCH_ORDERS = [
    ("auto", "same"), ("auto", "separate"), ("same", "separate"), ("separate", "same"),
    ("same", "auto"), ("separate", "auto"),
]


@pytest.mark.parametrize("first,second", _SWITCH_ORDERS)
@pytest.mark.parametrize("size", ["1000x700", "1305x816", "1540x900"])
def test_switching_encoding_mode_while_open_keeps_output_inside(app, first, second, size):
    app.root.deiconify()
    app.root.geometry(f"{size}+-3000+-3000")
    app.encoding_mode.set(first)
    app._create_encoding_widgets()
    pump(app)
    app.encoding_mode.set(second)
    app._create_encoding_widgets()
    pump(app, 0.2)
    assert not _inside_panel(app, app._out_group)
    assert not _inside_panel(app, app._enc_group)
    assert _wrap_matches_fit(app)


def _wrap_matches_fit(app):
    """OUTPUT is on its own line exactly when ENCODING + OUTPUT do not fit the panel width."""
    px = app._px
    need = app._enc_group.winfo_reqwidth() + app._out_group.winfo_reqwidth() + px(28) + 2 * px(16)
    wrapped = int(app._out_group.grid_info()["row"]) == 1
    return wrapped == (need > app.options_panel.winfo_width() - 2 * px(1))


@pytest.mark.parametrize("mode", ["auto", "same", "separate"])
def test_wide_window_output_placement_matches_fit_after_switch(app, mode):
    app.root.deiconify()
    app.root.geometry("1540x900+-3000+-3000")
    pump(app)
    app.encoding_mode.set(mode)
    app._create_encoding_widgets()
    pump(app, 0.2)
    assert _wrap_matches_fit(app)
    if mode == "auto":
        assert int(app._out_group.grid_info()["row"]) == 0


def test_output_row_job_cancelled_on_close(app):
    app._create_encoding_widgets()
    assert app._out_row_job
    app._cancel_layout_jobs()
    assert app._out_row_job is None
