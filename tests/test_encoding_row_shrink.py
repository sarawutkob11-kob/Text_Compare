"""X-Y12: going back to Auto-detect must give the encoding row its original size again.
Real Tk off-screen, no mainloop.  Card height is compared by reqheight (the actual height does not show it)."""
from tkinter import ttk

import pytest

from test_min_window import pump

SIZES = ["1000x700", "1600x900"]


def _open(app, size):
    app.root.deiconify()
    app.root.geometry(f"{size}+-3000+-3000")
    pump(app)


def _switch(app, mode):
    app.encoding_mode.set(mode)
    app._create_encoding_widgets()
    pump(app, 0.2)


def _layout(app):
    app.root.update_idletasks()
    out = app._out_group
    return {
        "row_width": app.encoding_widgets_frame.winfo_reqwidth(),
        "row_height": app.encoding_widgets_frame.winfo_reqheight(),
        "group_width": app._enc_group.winfo_reqwidth(),
        "out": (int(out.grid_info()["row"]), out.winfo_x(), out.winfo_y()),
        "panel_req": app.options_panel.winfo_reqheight(),
        "panel": app.options_panel.winfo_height(),
        "card_req": app.input_card.winfo_reqheight(),
    }


@pytest.mark.parametrize("other", ["separate", "same"])
@pytest.mark.parametrize("size", SIZES)
def test_back_to_auto_restores_layout_every_time(app, size, other):
    _open(app, size)
    start = _layout(app)
    seen_other = []
    for _ in range(3):
        _switch(app, other)
        seen_other.append(_layout(app))
        _switch(app, "auto")
        assert _layout(app) == start
    assert seen_other[0]["row_width"] > start["row_width"]
    assert seen_other == [seen_other[0]] * 3


def _walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from _walk(child)


@pytest.mark.parametrize("size", SIZES)
def test_radio_clicks_restore_layout_and_comboboxes_stay_visible(app, size):
    _open(app, size)
    start = _layout(app)
    radios = {str(w.cget("value")): w for w in _walk(app._enc_group) if isinstance(w, ttk.Radiobutton)}
    for mode in ("separate", "same", "auto", "separate"):
        radios[mode].invoke()
        pump(app, 0.2)
        if mode == "auto":
            assert _layout(app) == start
    combos = [w for w in _walk(app.encoding_widgets_frame) if isinstance(w, ttk.Combobox)]
    assert len(combos) == 2
    for combo in combos:
        assert combo.winfo_ismapped() and combo.winfo_width() >= combo.winfo_reqwidth()


def test_options_and_tabs_do_not_relayout_after_back_to_auto(app, monkeypatch):
    _open(app, "1000x700")
    _switch(app, "separate")
    _switch(app, "auto")
    settled = _layout(app)
    calls = []
    monkeypatch.setattr(app, "_schedule_output_row_layout", lambda: calls.append("schedule"))
    for var in (app.ignore_case, app.ignore_whitespace, app.save_diff):
        var.set(not var.get())
    for tab in app.notebook.tabs():
        app.notebook.select(tab)
    pump(app)
    assert calls == []
    assert _layout(app) == settled
