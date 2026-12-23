"""T3: UI constants and module-level helpers (design.md section 3)."""
import tkinter as tk
from tkinter import ttk

import pytest

import text_compare_tool_new as m


# ---------- constants ----------
def test_constants_match_design():
    assert m.FONT_UI == ("Segoe UI", 10)
    assert m.FONT_UI_BOLD == ("Segoe UI", 10, "bold")
    assert m.FONT_UI_SMALL == ("Segoe UI", 9)
    assert m.FONT_SECTION == ("Segoe UI", 8, "bold")
    # design 12.1: Semibold family (falls back to "Segoe UI" + bold when the machine lacks it)
    assert m.FONT_TITLE in (("Segoe UI Semibold", 11), ("Segoe UI", 11, "bold"))
    assert m.FONT_DIALOG_TITLE in (("Segoe UI Semibold", 12), ("Segoe UI", 12, "bold"))
    assert m.FONT_MONO == ("Consolas", 10)
    assert m.FONT_MONO_BOLD == ("Consolas", 10, "bold")
    assert m.FONT_MONO_LARGE == ("Consolas", 11)
    assert m.COLOR_BG == "#F4F5F7"
    assert m.COLOR_SURFACE == "#FFFFFF"
    assert m.COLOR_BORDER == "#D9DDE3"
    assert m.COLOR_TEXT == "#1F2328"
    assert m.COLOR_MUTED == "#4B5563"
    assert m.COLOR_DISABLED == "#6B7280"
    assert m.COLOR_ACCENT == "#1D4ED8"
    assert m.COLOR_ACCENT_DARK == "#1E3A8A"
    assert m.COLOR_ACCENT_SOFT == "#DBEAFE"
    assert m.COLOR_ACCENT_DISABLED == "#93A8D8"
    assert (m.COLOR_CHANGED_BG, m.COLOR_CHANGED_FG) == ("#FEF6E4", "#92400E")
    assert (m.COLOR_REMOVED_BG, m.COLOR_REMOVED_FG) == ("#FCE8E8", "#B42318")
    assert (m.COLOR_ADDED_BG, m.COLOR_ADDED_FG) == ("#E6F6EA", "#166534")
    assert m.COLOR_WARN_FG == "#9A3412"
    assert m.COLOR_ENC_SAME == ("#D4EDDA", "#155724")
    assert m.COLOR_ENC_DIFF == ("#FFF3CD", "#856404")
    assert m.PAD == 8
    # design 12.1 new tokens
    assert m.FONT_UI_SEMIBOLD in (("Segoe UI Semibold", 10), ("Segoe UI", 10, "bold"))
    assert m.FONT_UI_SMALL_SEMIBOLD in (("Segoe UI Semibold", 9), ("Segoe UI", 9, "bold"))
    assert m.FONT_MONO_SMALL == ("Consolas", 9)
    assert m.FONT_FAMILY_UI_SEMIBOLD == "Segoe UI Semibold"
    for name, val in {"COLOR_CONTROL_BORDER": "#B8BEC7", "COLOR_DIVIDER": "#E5E7EB",
                      "COLOR_BORDER_STRONG": "#C3C8D0", "COLOR_TEXT_SECONDARY": "#374151",
                      "COLOR_DISABLED_BORDER": "#D1D5DB", "COLOR_ACCENT_TINT": "#EEF3FF",
                      "COLOR_TAB_BG": "#E9ECF0", "COLOR_HEADING_BG": "#EEF0F3",
                      "COLOR_DLG_BORDER": "#E1E4E8", "COLOR_DLG_CONTROL_BORDER": "#C9CED6",
                      "COLOR_DLG_HEADING_BG": "#F3F4F6", "COLOR_SELECTED_ROW": "#EAF1FF",
                      "COLOR_DLG_PANEL_BG": "#FAFBFC", "COLOR_DANGER_BORDER": "#E7A39C"}.items():
        assert getattr(m, name) == val, name


# ---------- rounded_png (pure) ----------
def _decode_png(data):
    import struct
    import zlib
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    i, idat = 8, b""
    while i < len(data):
        n = struct.unpack(">I", data[i:i + 4])[0]
        kind, body = data[i + 4:i + 8], data[i + 8:i + 8 + n]
        assert zlib.crc32(kind + body) == struct.unpack(">I", data[i + 8 + n:i + 12 + n])[0]
        if kind == b"IHDR":
            w, h = struct.unpack(">II", body[:8])
            assert body[8:10] == bytes((8, 6))
        elif kind == b"IDAT":
            idat += body
        i += 12 + n
    raw, stride = zlib.decompress(idat), w * 4 + 1
    return [[tuple(raw[y * stride + 1 + x * 4:y * stride + 5 + x * 4]) for x in range(w)] for y in range(h)]


def test_rounded_png_corner_alpha_and_colours():
    px = _decode_png(m.rounded_png(20, 20, 3, "#FFFFFF", "#B8BEC7"))
    assert (len(px), len(px[0])) == (20, 20)
    assert px[0][0][3] == 0                       # corner outside the arc is transparent
    assert px[0][10] == (184, 190, 199, 255)      # top edge = border colour
    assert px[10][10] == (255, 255, 255, 255)     # centre = fill
    assert 0 < px[1][1][3] < 255 or px[1][1][3] == 255  # arc pixels are partially covered
    assert any(0 < c[3] < 255 for row in px[:4] for c in row[:4])


def test_rounded_png_sides_and_square_corners():
    px = _decode_png(m.rounded_png(12, 12, 0, "#FFFFFF", "#112233", sides="b", corners=""))
    assert px[11][5][:3] == (0x11, 0x22, 0x33)
    assert px[0][5][:3] == (255, 255, 255)
    assert px[0][0] == (255, 255, 255, 255)


def test_rounded_png_dash_pattern_3_on_2_off():
    """Chromium dashed 1px border measured from the mockup: 3px dash, 2px gap (period 5)."""
    px = _decode_png(m.rounded_png(40, 12, 3, None, "#C3C8D0", dash=(3, 2)))
    top = ["x" if c[3] else "." for c in px[0]]
    run = "".join(top[3:3 + 20])
    assert run == "xxx..xxx..xxx..xxx.."
    assert px[6][20][3] == 0                      # transparent fill (fill=None)


def test_rounded_png_margin_right_is_transparent():
    px = _decode_png(m.rounded_png(20, 10, 0, "#FFFFFF", "#000000", margin_right=4))
    assert all(row[x][3] == 0 for row in px for x in range(16, 20))
    assert px[0][0][3] == 255


# ---------- paths_complete ----------
@pytest.mark.parametrize("fm,scope,old,new,exp", [
    (False, "two", "a", "b", True),
    (False, "two", "a", "", False),
    (False, "two", "", "b", False),
    (False, "two", "", "", False),
    (False, "one", "a", "", False),      # scope ignored when not folder mode
    (True, "two", "a", "b", True),
    (True, "two", "a", "", False),
    (True, "two", "", "b", False),
    (True, "one", "a", "", True),
    (True, "one", "", "b", False),
    (True, "one", "", "", False),
    # whitespace-only counts as empty
    (False, "two", "   ", "b", False),
    (False, "two", "a", " \t ", False),
    (False, "two", "  ", "  ", False),
    (True, "two", " ", "b", False),
    (True, "two", "a", "\t", False),
    (True, "one", "  \t", "", False),
    (True, "one", " a ", "  ", True),
])
def test_paths_complete(fm, scope, old, new, exp):
    assert m.paths_complete(fm, scope, old, new) is exp


# ---------- compare_hint ----------
def test_hint_files():
    assert m.compare_hint(False, "two", "", "b") == "Choose the original file to enable Compare"
    assert m.compare_hint(False, "two", "a", "") == "Choose the new file to enable Compare"
    assert m.compare_hint(False, "two", "", "") == \
        "Choose the original file and the new file to enable Compare"
    assert m.compare_hint(False, "two", " ", " ") == \
        "Choose the original file and the new file to enable Compare"


def test_hint_two_folders():
    assert m.compare_hint(True, "two", "", "b") == "Choose the original folder to enable Compare"
    assert m.compare_hint(True, "two", "a", "") == "Choose the new folder to enable Compare"
    assert m.compare_hint(True, "two", "", "") == \
        "Choose the original folder and the new folder to enable Compare"


def test_hint_one_folder():
    assert m.compare_hint(True, "one", "", "") == "Choose a folder to enable Compare"
    assert m.compare_hint(True, "one", "  ", "x") == "Choose a folder to enable Compare"


@pytest.mark.parametrize("args", [
    (False, "two", "a", "b"), (True, "two", "a", "b"),
    (True, "one", "a", ""), (True, "one", "a", "b"),
])
def test_hint_empty_when_complete(args):
    assert m.compare_hint(*args) == ""


@pytest.mark.parametrize("fm", [False, True])
@pytest.mark.parametrize("scope", ["two", "one"])
@pytest.mark.parametrize("old", ["", "  ", "a"])
@pytest.mark.parametrize("new", ["", "  ", "b"])
def test_hint_consistent_with_paths_complete(fm, scope, old, new):
    assert (m.compare_hint(fm, scope, old, new) == "") == m.paths_complete(fm, scope, old, new)


# ---------- delim_label ----------
@pytest.mark.parametrize("d,exp", [
    ("\t", "tab"), ("\\t", "tab"), (" ", "space"), (None, "off"),
    (",", ","), (";", ";"), ("|", "|"), ("", ""),
])
def test_delim_label(d, exp):
    assert m.delim_label(d) == exp


# ---------- summarize_options ----------
def default_state(**over):
    s = dict(ignore_ws=False, ignore_case=False, context=3, show_nums=True,
             col_delim=",", sort_on=False, sort_mode="line", sort_order="asc",
             sort_col=1, sort_delim=",", filter_on=False, filters=[],
             filter_match="all", filter_delim=",", enc_mode="auto",
             enc_old="utf-8", enc_new="utf-8", enc_both="utf-8",
             ext=".*", save_diff=False, diff_format="unified",
             filter_mode="column", enable_multiple_filters=False,
             folder_mode=False, folder_scope="two")
    s.update(over)
    return s


def test_summary_default():
    assert m.summarize_options(default_state()) == (0, [])


def test_summary_ignores_non_option_fields():
    st = default_state(folder_mode=True, folder_scope="one", filter_mode="regex",
                       enable_multiple_filters=True)
    assert m.summarize_options(st) == (0, [])


def test_summary_each_row():
    f = m.summarize_options
    assert f(default_state(ignore_ws=True)) == (1, ["Ignore whitespace"])
    assert f(default_state(ignore_case=True)) == (1, ["Ignore case"])
    assert f(default_state(context=0)) == (1, ["Context lines: 0"])
    assert f(default_state(context=5)) == (1, ["Context lines: 5"])
    assert f(default_state(show_nums=False)) == (1, ["Line numbers hidden"])
    assert f(default_state(col_delim=None)) == (1, ["Changed columns: off"])
    assert f(default_state(col_delim=";")) == (1, ["Changed columns (;)"])
    assert f(default_state(col_delim="\t")) == (1, ["Changed columns (tab)"])
    assert f(default_state(col_delim=" ")) == (1, ["Changed columns (space)"])
    assert f(default_state(save_diff=True, diff_format="html")) == (1, ["Save diff (html)"])
    assert f(default_state(ext=".txt")) == (1, ["Extension: .txt"])
    assert f(default_state(ext="  .*  ")) == (0, [])
    assert f(default_state(ext="")) == (1, ["Extension: "])


def test_summary_sort():
    f = m.summarize_options
    assert f(default_state(sort_on=True)) == (1, ["Sort: line asc"])
    assert f(default_state(sort_on=True, sort_mode="number", sort_order="desc")) == \
        (1, ["Sort: number desc"])
    assert f(default_state(sort_on=True, sort_mode="column", sort_order="asc",
                           sort_col=2, sort_delim=";")) == \
        (1, ["Sort: column asc, column 2 (;)"])
    assert f(default_state(sort_on=True, sort_mode="column", sort_order="desc",
                           sort_col=3, sort_delim="\t")) == \
        (1, ["Sort: column desc, column 3 (tab)"])


def test_summary_sort_suboptions_ignored_when_disabled():
    st = default_state(sort_on=False, sort_mode="column", sort_order="desc",
                       sort_col=4, sort_delim=";")
    assert m.summarize_options(st) == (0, [])


def test_summary_filter():
    f = m.summarize_options
    one = [{"c": 1}]
    two = [{"c": 1}, {"c": 2}]
    assert f(default_state(filter_on=True, filters=one)) == (1, ["Filter: 1 rule"])
    assert f(default_state(filter_on=True, filters=two)) == (1, ["Filter: 2 rules"])
    assert f(default_state(filter_on=True, filters=[])) == (1, ["Filter: 0 rules"])
    assert f(default_state(filter_on=True, filters=two, filter_match="any")) == \
        (1, ["Filter: 2 rules, match any"])
    assert f(default_state(filter_on=True, filters=one, filter_delim=";")) == \
        (1, ["Filter: 1 rule, delimiter ;"])
    assert f(default_state(filter_on=True, filters=two, filter_match="any",
                           filter_delim="\t")) == \
        (1, ["Filter: 2 rules, match any, delimiter tab"])


def test_summary_filter_suboptions_ignored_when_disabled():
    st = default_state(filter_on=False, filters=[{"c": 1}], filter_match="any",
                       filter_delim=";")
    assert m.summarize_options(st) == (0, [])


def test_summary_encoding():
    f = m.summarize_options
    assert f(default_state(enc_mode="same", enc_both="cp874")) == (1, ["Encoding: cp874"])
    assert f(default_state(enc_mode="separate", enc_old="cp874", enc_new="utf-8")) == \
        (1, ["Encoding: cp874 / utf-8"])
    # values ignored while auto
    assert f(default_state(enc_mode="auto", enc_old="cp874", enc_both="latin-1")) == (0, [])


def test_summary_order_and_count():
    st = default_state(
        ignore_ws=True, ignore_case=True, context=1, show_nums=False,
        col_delim=None, sort_on=True, sort_mode="number", sort_order="desc",
        filter_on=True, filters=[{"c": 1}], enc_mode="same", enc_both="cp874",
        save_diff=True, diff_format="html", ext=".csv")
    n, parts = m.summarize_options(st)
    assert n == 10 == len(parts)
    assert parts == [
        "Ignore whitespace", "Ignore case", "Context lines: 1",
        "Line numbers hidden", "Changed columns: off", "Sort: number desc",
        "Filter: 1 rule", "Encoding: cp874", "Save diff (html)", "Extension: .csv"]


# ---------- apply_app_style ----------
def test_apply_app_style(tk_root):
    style = m.apply_app_style(tk_root)
    assert isinstance(style, ttk.Style)
    assert style.theme_use() == "clam"
    assert str(tk_root.cget("background")).lower() == m.COLOR_BG.lower()

    def bg(name):
        return str(style.lookup(name, "background")).lower()

    def fg(name):
        return str(style.lookup(name, "foreground")).lower()

    for n in ("TFrame", "TLabel", "TCheckbutton", "TRadiobutton", "TLabelframe"):
        assert bg(n) == m.COLOR_BG.lower(), n
    for n in ("Card.TLabel", "Card.TCheckbutton", "Card.TRadiobutton"):
        assert bg(n) == m.COLOR_SURFACE.lower(), n
    assert bg("Card.TFrame") == m.COLOR_BG.lower()  # corners show the grey root (image fills the rest)

    # buttons are image elements now (design 12.2): the per-state fill lives in the PNG (checked by Robot suite 06);
    # here: the element exists for every state and the text colours are right
    assert fg("Accent.TButton") == "#ffffff"
    assert str(style.lookup("Accent.TButton", "foreground", ["disabled"])).lower() == "#ffffff"
    assert any(n.startswith("tc.Accent.TButton") for n in style.element_names())
    for seg in ("Left", "Mid", "Right"):
        name = f"{seg}.Mode.Toolbutton"
        assert str(style.lookup(name, "foreground", ["selected"])).lower() == "#ffffff", name
        assert style.layout(name), name
        assert any(n.startswith(f"tc.{name}") for n in style.element_names()), name

    assert fg("Section.TLabel") == m.COLOR_MUTED.lower()
    assert fg("Muted.TLabel") == m.COLOR_MUTED.lower()
    assert fg("Warn.TLabel") == m.COLOR_WARN_FG.lower()
    assert fg("Changed.TLabel") == m.COLOR_CHANGED_FG.lower()
    assert fg("Removed.TLabel") == m.COLOR_REMOVED_FG.lower()
    assert fg("Added.TLabel") == m.COLOR_ADDED_FG.lower()
    for n in ("Section.TLabel", "Muted.TLabel", "Title.TLabel", "Changed.TLabel",
              "Removed.TLabel", "Added.TLabel"):
        assert style.lookup(n, "font"), n

    from tkinter import font as tkfont
    sc = m.ui_scale(tk_root)
    expected = tkfont.Font(root=tk_root, font=m.FONT_UI_SMALL).metrics("linespace") + round(10 * sc) + round(1 * sc)
    assert int(style.lookup("Treeview", "rowheight")) == expected  # design 12.5: linespace + 10 + 1
    assert style.lookup("Treeview.Heading", "font")


def test_apply_app_style_fonts(tk_root):
    from tkinter import font as tkfont
    m.apply_app_style(tk_root)
    for name in ("TkDefaultFont", "TkTextFont", "TkHeadingFont", "TkMenuFont"):
        f = tkfont.nametofont(name, root=tk_root)
        assert f.actual("family") == "Segoe UI" or f.cget("family") == "Segoe UI", name
        assert f.cget("size") == 10, name
    fixed = tkfont.nametofont("TkFixedFont", root=tk_root)
    assert fixed.cget("family") == "Consolas"
    assert fixed.cget("size") == 10


def test_apply_app_style_idempotent_and_multiple_roots(tk_root, make_tk_root):
    m.apply_app_style(tk_root)
    m.apply_app_style(tk_root)
    r2 = make_tk_root()
    r2.withdraw()
    try:
        s2 = m.apply_app_style(r2)
        assert s2.theme_use() == "clam"
        assert str(r2.cget("background")).lower() == m.COLOR_BG.lower()
    finally:
        r2.destroy()


# ---------- apply_app_style: repeat call + corner background ----------
def _layout_names(layout):
    out = []
    for name, opts in layout:
        out.append(name)
        out.extend(_layout_names(opts.get("children", [])))
    return out


def test_apply_app_style_twice_keeps_child_layouts(tk_root):
    m.apply_app_style(tk_root)
    style = m.apply_app_style(tk_root)
    for sname, key in (("Accent.TButton", "tc.Accent.TButton"), ("Outline.TButton", "tc.Outline.TButton"),
                       ("Dlg.TButton", "tc.Dlg.TButton"), ("Toggle.TButton", "tc.Toggle.TButton"),
                       ("Path.TEntry", "tc.Path.TEntry"), ("Dlg.TEntry", "tc.Dlg.TEntry"),
                       ("Dlg.Treeview.Heading", "tc.Dlg.Treeview.Heading"),
                       ("TNotebook", "tc.nbclient")):
        names = _layout_names(style.layout(sname))
        assert key in names, (sname, names)
        assert "tc.TButton" not in names or sname == "TButton", sname


def test_card_frame_corners_show_parent_background(tk_root):
    style = m.apply_app_style(tk_root)
    # the transparent corner pixels show the style background: Card sits on the grey root
    assert str(style.lookup("Card.TFrame", "background")).lower() == m.COLOR_BG.lower()
