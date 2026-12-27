"""X-Y2: the start card refits itself when its content grows or shrinks, and lists at most 5 rule lines.
Real Tk off-screen, no mainloop.  The tests never call the fit themselves: that would hide the bug."""
import tkinter as tk

import pytest

from text_compare_tool_new import TextComparisonApp
from test_min_window import make_res, pump


def rules(n):
    return [{"type": "column", "column_pattern": str(i + 1), "condition": "equals", "value": "x"}
            for i in range(n)]


def open_app(app, size="1000x700"):
    if app._px(100) != 100:
        pytest.skip("sizes were measured at 96 dpi")
    app.root.deiconify()
    app.root.geometry(f"{size}+-3000+-3000")
    pump(app, 0.6)


def set_rules(app, n):
    app.filter_configs = rules(n)
    app._refresh_options_summary()      # what closing the filter dialog does
    pump(app, 0.3)


def set_paths(app, filled):
    app.old_file_path.set("dummy_old.txt" if filled else "")
    app.new_file_path.set("dummy_new.txt" if filled else "")
    pump(app, 0.3)


def set_encoding(app, mode):
    app.encoding_mode.set(mode)
    app._create_encoding_widgets()
    pump(app, 0.3)


def rule_lines(app):
    return [str(w.cget("text")) for w in app._filter_rules_label.winfo_children()]


def geometry(app):
    app.root.update_idletasks()
    card = app.input_card
    return (card.winfo_y(), card.winfo_height(), card.winfo_reqheight(), str(card.pack_info()["pady"]),
            app.options_panel.winfo_height(), app._opt_bottom.winfo_rooty())


def assert_card_fits(app):
    app.root.update_idletasks()
    card = app.input_card
    limit = app._status_frame.winfo_rooty()
    assert card.winfo_height() >= card.winfo_reqheight(), "card squeezed"
    assert card.winfo_rooty() + card.winfo_height() <= limit, "card below the status bar"
    for w in (app.compare_btn, app._opt_bottom, app._enc_group, app._out_group):
        assert w.winfo_ismapped()
        assert w.winfo_height() >= w.winfo_reqheight(), f"{w} squeezed"
        assert w.winfo_rooty() + w.winfo_height() <= card.winfo_rooty() + card.winfo_height(), f"{w} cut off"


def count_fits(app, monkeypatch):
    calls = []
    real = app._fit_card_fill_pady

    def counting():
        calls.append(1)
        real()

    monkeypatch.setattr(app, "_fit_card_fill_pady", counting)
    return calls


@pytest.mark.parametrize("n, expected", [(1, 1), (4, 4), (5, 5), (6, 5), (7, 5), (40, 5)])
def test_at_most_five_rule_lines_and_says_how_many_are_hidden(app, n, expected):
    set_rules(app, n)
    lines = rule_lines(app)
    assert len(lines) == expected
    assert app.filter_rules_var.get() == "\n".join(lines)
    if n > 5:
        assert lines[:4] == [app._rule_text(c) for c in app.filter_configs[:4]]
        assert lines[4] == f"\u2026 {n - 4} more"
    else:
        assert lines == [app._rule_text(c) for c in app.filter_configs]


@pytest.mark.parametrize("filled", [False, True])
def test_seven_rules_fit_without_a_resize_and_zero_restores(app, filled):
    open_app(app)
    set_paths(app, filled)
    start = geometry(app)
    for _ in range(2):
        set_rules(app, 7)
        assert_card_fits(app)
        set_rules(app, 0)
        assert geometry(app) == start


def test_hint_appearing_and_disappearing_refits(app):
    open_app(app)
    set_rules(app, 7)
    set_paths(app, True)
    filled = geometry(app)
    set_paths(app, False)
    assert app.compare_hint_var.get()
    assert_card_fits(app)
    empty = geometry(app)
    set_paths(app, True)
    assert geometry(app) == filled
    set_paths(app, False)
    assert geometry(app) == empty


def test_encoding_change_refits(app):
    open_app(app)
    set_paths(app, True)
    start = geometry(app)
    set_encoding(app, "separate")
    assert_card_fits(app)
    set_encoding(app, "auto")
    assert geometry(app) == start


def test_seven_rules_fit_after_encoding_round_trip(app):
    open_app(app)
    set_rules(app, 7)
    start = geometry(app)
    set_encoding(app, "separate")
    set_encoding(app, "auto")
    assert geometry(app) == start
    assert_card_fits(app)


def test_no_refit_when_nothing_changes_height(app, monkeypatch):
    open_app(app)
    set_rules(app, 6)
    set_paths(app, True)
    calls = count_fits(app, monkeypatch)
    set_rules(app, 7)                       # still 5 lines
    app.old_file_path.set("another.txt")    # hint stays hidden
    for var in (app.ignore_case, app.ignore_whitespace, app.enable_filtering, app.save_diff):
        var.set(not var.get())
        pump(app, 0.1)
    for tab in app.notebook.tabs():
        app.notebook.select(tab)
    pump(app, 0.3)
    assert calls == []


def test_typing_while_the_hint_stays_does_not_refit(app, monkeypatch):
    open_app(app)
    calls = count_fits(app, monkeypatch)
    for text in ("a", "ab", "abc"):
        app.old_file_path.set(text)         # the other path is still empty
        pump(app, 0.1)
    assert calls == []


@pytest.mark.parametrize("n", [0, 7])
def test_change_options_then_clear_uses_the_new_rule_count(app, tmp_path, n):
    open_app(app)
    set_paths(app, True)
    set_rules(app, n)
    expected = geometry(app)
    set_rules(app, 7 - n)
    app._on_compare_done(make_res(tmp_path))
    pump(app, 0.3)
    app._expand_input()
    pump(app, 0.3)
    set_rules(app, n)
    app._clear_results()
    pump(app, 0.6)
    assert geometry(app) == expected
    assert_card_fits(app)


@pytest.mark.parametrize("change", ["rules", "hint"])
def test_close_right_after_a_change_leaves_no_error_or_job(tk_root, dialogs, change):
    errors = []
    tk_root.report_callback_exception = lambda *a: errors.append(a)
    app = TextComparisonApp(tk_root)
    open_app(app)
    if change == "hint":
        set_paths(app, True)
    assert app._card_fit_job is None
    if change == "rules":
        app.filter_configs = rules(7)
        app._refresh_options_summary()
    else:
        app.old_file_path.set("")
    assert app._card_fit_job is not None        # a refit is really pending
    app._on_closing()                           # the real window close handler, without pumping first
    for _ in range(3):
        try:
            tk_root.update()
        except tk.TclError:
            break                               # destroyed: nothing can run any more
    assert app._card_fit_job is None
    assert errors == []
