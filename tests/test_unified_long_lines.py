"""X-Unified: the Unified diff tab cuts lines longer than UNIFIED_LINE_CHARS and says so; exports keep full lines."""
import threading

import text_compare_tool_new as m
from test_ui_sweep import make_res

CAP = m.UNIFIED_LINE_CHARS


def test_short_line_unchanged():
    for text in ("+abc\n", "-" + "x" * CAP + "\n", " \n", "+" + "y" * CAP):
        assert m.limit_unified_line(text) == text


def test_long_line_cut_with_message():
    out = m.limit_unified_line("+" + "x" * (CAP + 123) + "\n")
    assert out == "+" + "x" * CAP + " … [+123 chars hidden]\n"


def test_normal_file_displays_exactly_iter_unified(app, tmp_path):
    old = ["line %d %s" % (i, "a" * (i % 300)) for i in range(60)]
    new = list(old)
    new[5] = "changed " + "b" * 400
    del new[20]
    new.insert(40, "added")
    res = make_res(tmp_path, "n", old, new)
    app._display_unified_diff(res)
    o = res["opts"]
    expect = "".join(t for _, t in m.iter_unified(
        res["A"], res["B"], res["ops"], o["context"],
        f"Original: {m.os.path.basename(o['old_path'])}", f"New: {m.os.path.basename(o['new_path'])}"))
    assert app.unified_text.get("1.0", "end-1c") == expect


def test_long_lines_cut_in_widget_but_full_in_iter_unified(app, tmp_path):
    n = CAP + 500
    res = make_res(tmp_path, "l", ["same", "p" * n, "tail"], ["same", "q" * n, "tail"])
    app._display_unified_diff(res)
    shown = app.unified_text.get("1.0", "end").split("\n")
    cut = [ln for ln in shown if ln[:1] in "+-" and "chars hidden" in ln]
    assert len(cut) == 2
    assert all(ln.endswith("… [+500 chars hidden]") for ln in cut)
    assert max(len(ln) for ln in shown) < CAP + 60
    o = res["opts"]
    full = [t for _, t in m.iter_unified(res["A"], res["B"], res["ops"], o["context"], "a", "b")]
    assert "-" + "p" * n + "\n" in full and "+" + "q" * n + "\n" in full
