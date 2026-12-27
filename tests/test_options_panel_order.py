"""X-Y9: the Options panel keeps its launch position (below the Compare bar) after being hidden and
shown again.  Real Tk off-screen, no mainloop."""
import pytest

from test_card_refit import geometry, open_app, set_paths
from test_min_window import make_res, pump

SHORT, TALL = "1000x700", "1000x1100"


def order(app):
    return [str(w) for w in app.input_card.pack_slaves()]


def expected_order(app):
    parts = [app._paths_frame, app.options_bar, app.compare_hint_label, app.options_panel]
    if not app.compare_hint_var.get():
        parts.remove(app.compare_hint_label)
    return [str(w) for w in parts]


def panel_shown(app):
    return app.options_panel.winfo_manager() == "pack"


def assert_launch_order(app):
    app.root.update_idletasks()
    assert panel_shown(app)
    assert order(app) == expected_order(app)
    assert app.options_panel.winfo_y() > app.options_bar.winfo_y()


def resize(app, size):
    app.root.geometry(f"{size}+-3000+-3000")
    pump(app, 0.5)


def show_result(app, res):
    app._on_compare_done(res)
    pump(app, 0.3)
    app._expand_input()
    pump(app, 0.3)


def clear(app):
    app._clear_results()
    pump(app, 0.6)


@pytest.mark.parametrize("filled", [False, True])
def test_launch_order(app, filled):
    open_app(app, SHORT)
    set_paths(app, filled)
    assert_launch_order(app)


def test_change_options_then_clear_restores_the_launch_layout(app, tmp_path):
    open_app(app, SHORT)
    set_paths(app, True)
    launch = geometry(app), order(app), app.options_panel.winfo_y()
    res = make_res(tmp_path)
    for _ in range(3):
        show_result(app, res)
        assert not panel_shown(app)             # really hidden, otherwise nothing is re-packed
        clear(app)
        assert_launch_order(app)
        assert (geometry(app), order(app), app.options_panel.winfo_y()) == launch


def test_resize_with_a_result_keeps_the_order(app, tmp_path):
    open_app(app, SHORT)
    set_paths(app, True)
    show_result(app, make_res(tmp_path))
    for _ in range(2):
        resize(app, SHORT)
        assert not panel_shown(app)
        resize(app, TALL)
        assert_launch_order(app)


def test_folder_result_then_clear_restores_the_order(app):
    open_app(app, SHORT)
    set_paths(app, True)
    app.folder_result = [object()]              # only its truthiness matters for the card layout
    app._apply_card_fill()
    pump(app, 0.3)
    assert not panel_shown(app)
    clear(app)
    assert_launch_order(app)


@pytest.mark.parametrize("filled_at_hide", [False, True])
def test_hint_toggled_while_hidden(app, tmp_path, filled_at_hide):
    open_app(app, SHORT)
    set_paths(app, True)
    show_result(app, make_res(tmp_path))
    set_paths(app, filled_at_hide)
    resize(app, TALL)
    resize(app, SHORT)
    assert not panel_shown(app)
    set_paths(app, not filled_at_hide)
    resize(app, TALL)
    assert_launch_order(app)
    set_paths(app, filled_at_hide)              # and toggled again with the panel shown
    assert_launch_order(app)
