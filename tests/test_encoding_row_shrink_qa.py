"""X-Y12 (QA): mixed/rapid encoding mode switches, switching with filter rules shown, no extra relayout,
and the encoding actually used to read files after switching.  Real Tk off-screen, no mainloop."""
import threading

import pytest
from tkinter import ttk

import text_compare_tool_new as m
from test_encoding_row_shrink import SIZES, _layout, _open, _switch, _walk
from test_min_window import pump


def _radios(app):
    return {str(w.cget("value")): w for w in _walk(app._enc_group) if isinstance(w, ttk.Radiobutton)}


def _combos(app):
    return [w for w in _walk(app.encoding_widgets_frame) if isinstance(w, ttk.Combobox)]


@pytest.mark.parametrize("path", [("separate", "same", "auto"), ("same", "separate", "auto"),
                                  ("auto",), ("auto", "auto", "separate", "auto", "auto")])
@pytest.mark.parametrize("size", SIZES)
def test_x_y12_mixed_transitions_end_in_the_start_layout(app, size, path):
    _open(app, size)
    start = _layout(app)
    radios = _radios(app)
    for _ in range(2):
        for mode in path:
            radios[mode].invoke()
            pump(app, 0.2)
        assert _layout(app) == start


@pytest.mark.parametrize("size", SIZES)
def test_x_y12_rapid_switching_without_idle_between(app, size):
    _open(app, size)
    start = _layout(app)
    _switch(app, "separate")
    separate = _layout(app)
    _switch(app, "auto")
    radios = _radios(app)
    for mode in ("separate", "same", "auto", "separate", "auto"):
        radios[mode].invoke()
    pump(app)
    assert _layout(app) == start
    for mode in ("auto", "same", "auto", "separate"):
        radios[mode].invoke()
    pump(app)
    assert _layout(app) == separate
    combos = _combos(app)
    assert len(combos) == 2
    for combo in combos:
        assert combo.winfo_ismapped() and combo.winfo_width() >= combo.winfo_reqwidth()


def _requested(app):
    """Layout without actual heights: the card not growing/shrinking by itself is X-Y2, not this task."""
    data = _layout(app)
    del data["panel"]
    data["out"] = data["out"][:2]
    return data


@pytest.mark.parametrize("other", ["separate", "same"])
@pytest.mark.parametrize("size", SIZES)
def test_x_y12_with_seven_filter_rules(app, size, other):
    _open(app, size)
    app.enable_filtering.set(True)
    app._on_filtering_toggle()
    app.filter_configs[:] = [{"type": "line_contains", "condition": "contains", "value": f"v{i}"}
                             for i in range(7)]
    app._refresh_options_summary()
    pump(app)
    start, start_full = _requested(app), _layout(app)
    for _ in range(3):
        _switch(app, other)
        assert _requested(app)["row_width"] > start["row_width"]
        _switch(app, "auto")
        assert _requested(app) == start
    print("actual before/after", size, other, start_full["panel"], _layout(app)["panel"])


def test_x_y12_options_and_tabs_do_not_regrid_output_after_back_to_auto(app, monkeypatch):
    _open(app, "1000x700")
    _switch(app, "separate")
    _switch(app, "auto")
    settled = _layout(app)
    calls = []
    real_grid = app._out_group.grid
    monkeypatch.setattr(app._out_group, "grid", lambda *a, **k: (calls.append(k), real_grid(*a, **k)))
    for var in (app.ignore_case, app.ignore_whitespace, app.save_diff, app.enable_sorting, app.enable_filtering):
        for _ in range(2):
            var.set(not var.get())
            pump(app, 0.1)
    for tab in app.notebook.tabs():
        app.notebook.select(tab)
        pump(app, 0.1)
    assert calls == []
    assert _layout(app) == settled


THAI = "สวัสดีชาวโลก"


def _read(app, tmp_path, old_enc, new_enc):
    old, new = tmp_path / "old.txt", tmp_path / "new.txt"
    old.write_bytes((THAI + "\n").encode(old_enc))
    new.write_bytes((THAI + "\n").encode(new_enc))
    app.old_file_path.set(str(old))
    app.new_file_path.set(str(new))
    res = m.compare_files(app._snapshot_options(), threading.Event())
    return res["A"], res["B"]


def _choose(app, both="utf-8", old="utf-8", new="utf-8"):
    app.both_files_encoding.set(both)
    app.old_file_encoding.set(old)
    app.new_file_encoding.set(new)


def test_x_y12_auto_after_separate_ignores_the_separate_choices(app, tmp_path):
    _choose(app, both="latin-1", old="latin-1", new="latin-1")
    radios = _radios(app)
    radios["separate"].invoke()
    radios["auto"].invoke()
    a, b = _read(app, tmp_path, "utf-8", "utf-8")
    assert (a.lines, b.lines) == ([THAI], [THAI])


def test_x_y12_same_after_switching_uses_the_both_value(app, tmp_path):
    _choose(app, both="cp874", old="latin-1", new="latin-1")
    radios = _radios(app)
    for mode in ("separate", "auto", "same"):
        radios[mode].invoke()
    a, b = _read(app, tmp_path, "cp874", "cp874")
    assert (a.lines, b.lines) == ([THAI], [THAI])
    assert (a.encoding, b.encoding) == ("cp874", "cp874")


def test_x_y12_separate_values_survive_the_round_trip(app, tmp_path):
    radios = _radios(app)
    radios["separate"].invoke()
    for combo, value in zip(_combos(app), ("cp874", "utf-8")):
        combo.set(value)
    radios["auto"].invoke()
    radios["separate"].invoke()
    assert [c.get() for c in _combos(app)] == ["cp874", "utf-8"]
    a, b = _read(app, tmp_path, "cp874", "utf-8")
    assert (a.lines, b.lines) == ([THAI], [THAI])
    assert (a.encoding, b.encoding) == ("cp874", "utf-8")
