"""X-Y2 (QA): nothing inside the start card is clipped, across rule count / paths / encoding, in the
state where results and the Options panel are showing, and in either order of changes.
Real Tk off-screen at 1000x700, never resized after start; the fit is only ever triggered by the app."""
import pytest

from test_card_refit import open_app, set_encoding, set_paths, set_rules, geometry
from test_min_window import make_res, pump


def spare(app):
    app.root.update_idletasks()
    return (app.root.winfo_height() - app.header_bar.winfo_reqheight()
            - app._status_frame.winfo_reqheight() - app.input_card.winfo_reqheight())


def clipped(app):
    """Every mapped widget inside the card that is shorter than it asks for, or runs past an ancestor."""
    app.root.update_idletasks()
    card = app.input_card
    bad = []

    def walk(w, limit):
        for c in w.winfo_children():
            if not c.winfo_ismapped() or c.winfo_toplevel() is not app.root:
                continue
            bottom = c.winfo_rooty() + c.winfo_height()
            short = c.winfo_reqheight() - c.winfo_height() if c.winfo_manager() != "place" else 0
            over = bottom - limit
            if short > 0 or over > 0:
                bad.append((str(c).split(".")[-1], short, over))
            walk(c, min(limit, bottom))

    walk(card, min(card.winfo_rooty() + card.winfo_height(), app._status_frame.winfo_rooty()))
    return bad


# "same" or "separate" encoding + empty paths + 4 or more lines of rules: the card is short of the window
# (2 px at 4 lines, 25 px at 5). The user accepted that for both modes (2026-12-25), so these cells
# are not asserted here.
CELLS = [(enc, filled, n)
         for enc in ("auto", "same", "separate") for filled in (False, True) for n in (0, 4, 5, 6, 7, 40)
         if not (enc != "auto" and not filled and n >= 4)]


@pytest.mark.parametrize("enc, filled, n", CELLS)
def test_xy2_nothing_in_the_card_is_clipped(app, enc, filled, n):
    open_app(app)
    set_encoding(app, enc)
    set_paths(app, filled)
    set_rules(app, n)
    assert clipped(app) == []
    assert app.input_card.winfo_height() >= app.input_card.winfo_reqheight()
    assert spare(app) >= 0
    if n:
        assert len(app._filter_rules_label.winfo_children()) == min(n, 5)
        assert all(w.winfo_ismapped() for w in app._filter_rules_label.winfo_children())


# at 1000x700 the app hides the Options panel once there are results; at 1100x900 with both paths
# filled it stays on screen (with empty paths it is hidden there too, same as before X-Y2)
@pytest.mark.parametrize("filled, size, panel_shown", [(False, "1000x700", False), (True, "1000x700", False),
                                                       (True, "1100x900", True)])
def test_xy2_rules_changed_while_results_are_showing(app, tmp_path, filled, size, panel_shown):
    open_app(app, size)
    set_paths(app, filled)
    app._on_compare_done(make_res(tmp_path))
    pump(app, 0.3)
    app._expand_input()
    pump(app, 0.3)
    assert app.input_card.winfo_ismapped()
    assert bool(app.options_panel.winfo_ismapped()) == panel_shown
    before = geometry(app)
    before_bad = clipped(app)
    set_rules(app, 7)
    assert bool(app.options_panel.winfo_ismapped()) == panel_shown
    during = clipped(app)
    set_rules(app, 0)
    assert geometry(app) == before
    assert before_bad == []
    assert during == []


@pytest.mark.parametrize("filled, enc", [(False, "same"), (True, "same"), (True, "separate"), (False, "separate")])
def test_xy2_order_of_rules_and_encoding_gives_the_same_layout(app, filled, enc):
    open_app(app)
    set_paths(app, filled)
    set_rules(app, 7)
    set_encoding(app, enc)
    first = geometry(app), clipped(app)
    set_encoding(app, "auto")
    set_rules(app, 0)
    set_encoding(app, enc)
    set_rules(app, 7)
    assert (geometry(app), clipped(app)) == first


@pytest.mark.parametrize("n", [5, 7])
def test_xy2_many_changes_in_one_event_turn(app, n):
    open_app(app)
    set_paths(app, True)
    start = geometry(app)
    for count in (n, 0, n, 1, n):
        app.filter_configs = [{"type": "column", "column_pattern": "1", "condition": "equals",
                               "value": "x"}] * count
        app._refresh_options_summary()          # no pump in between
    pump(app, 0.3)
    assert clipped(app) == []
    set_rules(app, 0)
    assert geometry(app) == start
