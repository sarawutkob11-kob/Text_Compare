"""T11 / AC-23: font / colour / emoji sweep over the real widget trees (main window, dialogs)."""
import re
import subprocess
import threading
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import ttk

import pytest

import text_compare_tool_new as m

ROOT = Path(m.__file__).resolve().parent
EMOJI_RE = re.compile("[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F]")
BANNED_COLORS = ("#34495e", "#2c3e50", "#8e44ad")


# ------------------------------------------------------------------ helpers
def walk(w):
    yield w
    for c in w.winfo_children():
        yield from walk(c)


def _opts(old, new, delim=""):
    return {
        "old_path": str(old), "new_path": str(new),
        "enc_mode": "auto", "enc_old": "utf-8", "enc_new": "utf-8", "enc_both": "utf-8",
        "ignore_ws": False, "ignore_case": False, "context": 3,
        "sort_on": False, "sort_mode": "line", "sort_order": "asc", "sort_col": 1,
        "sort_delim": ",", "filter_on": False, "filters": [], "filter_delim": ",",
        "filter_match": "all", "col_delim": delim,
    }


def make_res(tmp_path, tag, old, new, delim=""):
    d = tmp_path / tag
    d.mkdir()
    po, pn = d / "old.txt", d / "new.txt"
    po.write_text("\n".join(old) + "\n", encoding="utf-8")
    pn.write_text("\n".join(new) + "\n", encoding="utf-8")
    return m.compare_files(_opts(po, pn, delim), threading.Event())


def font_families(w):
    """Every font family reachable from a widget: cget('font'), tag fonts, ttk style fonts."""
    root = w.winfo_toplevel()
    specs = []
    try:
        specs.append(w.cget("font"))
    except tk.TclError:
        pass
    if isinstance(w, tk.Text):
        for t in w.tag_names():
            f = w.tag_cget(t, "font")
            if f:
                specs.append(f)
    if isinstance(w, ttk.Treeview):
        for t in ("Changed", "Removed", "Added"):
            f = w.tag_configure(t, "font")
            if f:
                specs.append(f)
    if isinstance(w, ttk.Widget):
        st = ttk.Style(root)
        for name in {w.winfo_class(), w.cget("style") if "style" in w.keys() else ""}:
            if name:
                f = st.lookup(name, "font")
                if f:
                    specs.append(f)
    out = []
    for s in specs:
        s = str(s)
        if not s.strip():
            continue  # '' = widget inherits its style; Font(font='') would resolve to Tk's own fallback
        out.append(s)
        try:
            out.append(tkfont.Font(root=root, font=s).actual("family"))
        except tk.TclError:
            pass
    return out


def assert_no_arial(top, label):
    bad = []
    for w in walk(top):
        for fam in font_families(w):
            if "arial" in fam.lower():
                bad.append((str(w), fam))
    assert not bad, f"{label}: Arial found: {bad}"
    st = ttk.Style(top.winfo_toplevel())
    for name in (".", "TButton", "TLabel", "TLabelframe.Label", "TNotebook.Tab", "Treeview", "Treeview.Heading",
                 "TCheckbutton", "TRadiobutton", "TEntry", "TCombobox", "Title.TLabel", "Card.TFrame",
                 "Mode.Toolbutton", "Accent.TButton", "Muted.TLabel", "Warn.TLabel"):
        f = str(st.lookup(name, "font"))
        assert "arial" not in f.lower(), (label, name, f)
    for fname in tkfont.names(top.winfo_toplevel()):
        fam = tkfont.nametofont(fname, root=top.winfo_toplevel()).actual("family")
        assert fam.lower() != "arial", (label, fname)


def label_texts(top):
    """(path, text) of every UI label-ish string: widget text option, notebook tabs, toplevel titles."""
    out = []
    for w in walk(top):
        if isinstance(w, tk.Text):
            continue
        if isinstance(w, tk.Toplevel) or w is w.winfo_toplevel():
            out.append((str(w) + ":title", w.title()))
        try:
            t = w.cget("text")
            if t:
                out.append((str(w), str(t)))
        except tk.TclError:
            pass
        if isinstance(w, ttk.Notebook):
            for tab in w.tabs():
                out.append((str(tab) + ":tab", w.tab(tab, "text")))
        if isinstance(w, ttk.Treeview):
            for c in w["columns"]:
                out.append((str(w) + ":" + c, str(w.heading(c, "text"))))
    return out


def assert_no_emoji(top, label, allow=()):
    bad = [(p, t) for p, t in label_texts(top) if EMOJI_RE.search(t) and t not in allow]
    assert not bad, f"{label}: emoji in UI text: {bad}"


def assert_no_dark_colours(top, label):
    for w in walk(top):
        for opt in ("background", "foreground", "bg", "fg", "selectbackground", "selectforeground"):
            try:
                v = str(w.cget(opt)).lower()
            except tk.TclError:
                continue
            assert v not in BANNED_COLORS, (label, str(w), opt, v)


def dialog_tops(app, kind):
    tops = []
    before = {str(w) for w in app.root.winfo_children()}
    return tops, before


# ------------------------------------------------------------------ main window
@pytest.fixture
def loaded_app(app, tmp_path):
    """App with a real comparison rendered (CSV, header differs, character-level changes)."""
    res = make_res(tmp_path, "c", ["id,name,v", "1,alice,10", "2,bob,20", "3,carol,30"],
                   ["id,nome,v", "1,alice,10", "2,bobby,21", "3,carol,30", "4,dan,40"], delim=",")
    app._on_compare_done(res)
    app.root.update_idletasks()
    return app, res


def test_main_window_idle_collapsed_and_expanded(app):
    app.root.update_idletasks()
    assert_no_arial(app.root, "idle")
    assert_no_emoji(app.root, "idle")
    assert_no_dark_colours(app.root, "idle")
    app._set_options_expanded(True)
    app.root.update_idletasks()
    assert_no_arial(app.root, "idle-expanded")
    assert_no_emoji(app.root, "idle-expanded")
    # allowed arrows still used by the toggle button
    assert app.options_toggle_btn.cget("text").startswith("\u25be")


def test_main_window_after_compare_collapsed(loaded_app):
    app, _ = loaded_app
    assert app._input_collapsed
    assert_no_arial(app.root, "after-compare-collapsed")
    # allowed data strings live in Text widgets / StringVars, which label_texts skips or are checked below
    assert_no_emoji(app.root, "after-compare-collapsed", allow=(app.diff_count_var.get(), app.header_note_var.get()))


def test_main_window_after_compare_expanded(loaded_app):
    app, _ = loaded_app
    app._expand_input()
    app._set_options_expanded(True)
    app.root.update_idletasks()
    assert_no_arial(app.root, "after-compare-expanded")
    assert_no_emoji(app.root, "after-compare-expanded",
                    allow=(app.diff_count_var.get(), app.header_note_var.get()))
    assert_no_dark_colours(app.root, "after-compare-expanded")


def test_no_diff_result_states_also_clean(app, tmp_path):
    res = make_res(tmp_path, "same", ["a", "b"], ["a", "b"])
    app._on_compare_done(res)
    app.root.update_idletasks()
    assert_no_arial(app.root, "no-diff")
    assert_no_emoji(app.root, "no-diff", allow=(app.diff_count_var.get(),))


def test_notebook_tabs_and_button_text_exact_no_emoji(loaded_app):
    app, _ = loaded_app
    tabs = [app.notebook.tab(t, "text") for t in app.notebook.tabs()]
    assert tabs == ["Summary", "Differences", "Unified diff", "Side by side", "Character changes", "Statistics"]
    for w in walk(app.root):
        if isinstance(w, (ttk.Button, tk.Button, ttk.Radiobutton, ttk.Checkbutton, ttk.LabelFrame, tk.LabelFrame)):
            assert not EMOJI_RE.search(str(w.cget("text"))), (str(w), w.cget("text"))


def test_root_window_title_no_emoji(app):
    assert not EMOJI_RE.search(app.root.title())


# ------------------------------------------------------------------ fonts / colours of changed widgets
def test_encoding_info_text_style_and_colours(loaded_app):
    app, res = loaded_app
    t = app.encoding_info_text
    fam = tkfont.Font(root=app.root, font=t.cget("font")).actual()
    assert fam["family"] == m.FONT_FAMILY_UI and fam["size"] == 9
    # same encoding -> green pair applied by _update_encoding_info_display
    assert res["A"].encoding == res["B"].encoding
    assert str(t.cget("background")).lower() == m.COLOR_ENC_SAME[0].lower()
    assert str(t.cget("foreground")).lower() == m.COLOR_ENC_SAME[1].lower()


def test_encoding_info_different_encodings_use_diff_colours(app, tmp_path):
    d = tmp_path / "e"
    d.mkdir()
    po, pn = d / "o.txt", d / "n.txt"
    po.write_bytes("caf\xe9 a\n".encode("latin-1"))
    pn.write_bytes("café b\n".encode("utf-8"))
    o = _opts(po, pn)
    o["enc_mode"] = "separate"
    o["enc_old"], o["enc_new"] = "latin-1", "utf-8"
    res = m.compare_files(o, threading.Event())
    assert res["A"].encoding != res["B"].encoding
    app._on_compare_done(res)
    t = app.encoding_info_text
    assert str(t.cget("background")).lower() == m.COLOR_ENC_DIFF[0].lower()
    assert str(t.cget("foreground")).lower() == m.COLOR_ENC_DIFF[1].lower()


def test_encoding_info_initial_colours_are_theme(app):
    t = app.encoding_info_text
    assert str(t.cget("background")).lower() == m.COLOR_BG.lower()
    assert str(t.cget("foreground")).lower() == m.COLOR_MUTED.lower()


@pytest.mark.parametrize("name", ["unified_text", "left_text", "right_text", "char_diff_text"])
def test_diff_text_widgets_surface_background(app, name):
    assert str(getattr(app, name).cget("background")).lower() == m.COLOR_SURFACE.lower()


@pytest.mark.parametrize("name", ["unified_text", "left_text", "right_text", "char_diff_text"])
def test_diff_text_widgets_mono_font(app, name):
    fam = tkfont.Font(root=app.root, font=getattr(app, name).cget("font")).actual("family")
    assert fam == m.FONT_FAMILY_MONO


# ------------------------------------------------------------------ data text preserved (design §4)
def test_data_text_header_note_and_diff_count(loaded_app):
    app, res = loaded_app
    assert res["header_note"]
    assert app.header_note_var.get() == "\u26a0 " + res["header_note"]
    assert app.diff_count_var.get().endswith("added") or "differences" in app.diff_count_var.get()


def test_data_text_no_differences(app, tmp_path):
    res = make_res(tmp_path, "same", ["a", "b"], ["a", "b"])
    app._on_compare_done(res)
    assert app.diff_count_var.get() == "\u2705 No differences"
    assert app.unified_text.get("1.0", "end-1c") == "\u2705 No differences found between the files."


def test_data_text_encoding_info(loaded_app):
    app, res = loaded_app
    txt = app.encoding_info_text.get("1.0", "end-1c")
    assert txt.startswith("\U0001F4C4 File Encoding Details:\n")
    assert "Original File: old.txt \u2192 " in txt and "New File: new.txt \u2192 " in txt
    assert "Mode: Auto-detected" in txt


def test_data_text_summary_has_header_warning(loaded_app):
    app, res = loaded_app
    assert "\u26a0 " + res["header_note"] in app.summary_text.get("1.0", "end-1c")


def test_data_text_character_tab(loaded_app):
    app, _ = loaded_app
    txt = app.char_diff_text.get("1.0", "end-1c")
    assert txt.startswith("\U0001F524 CHARACTER-LEVEL ANALYSIS\n" + "=" * 50)
    for token in ("\U0001F4CD Change ", "\u274c Original: ", "\u2705 New:      ", "\U0001F4CA +"):
        assert token in txt, token


def test_data_text_present_in_source():
    src = (ROOT / "text_compare_tool_new.py").read_text(encoding="utf-8")
    for s in ('"\u26a0 " + res["header_note"]', '"\u2705 No differences"', "\U0001F4C4 File Encoding Details:",
              "\U0001F524 CHARACTER-LEVEL ANALYSIS", "\U0001F4CD Change", "\u274c Original: ", "\U0001F4CA +"):
        assert s in src, s


# ------------------------------------------------------------------ diff tag colours unchanged vs HEAD
def _tag_specs(source):
    body = source.split("def configure_diff_tags(tw):", 1)[1].split("def _configure_text_tags", 1)[0]
    specs = {}
    for mt in re.finditer(r'tw\.tag_configure\("(\w+)"(.*)\)', body):
        kv = dict(re.findall(r'(background|foreground)="(#[0-9A-Fa-f]{6})"', mt.group(2)))
        specs[mt.group(1)] = {k: v.lower() for k, v in kv.items()}
    return specs


def test_diff_tag_colours_equal_to_baseline_commit(app):
    base_src = subprocess.run(["git", "show", "HEAD:text_compare_tool_new.py"], cwd=ROOT, capture_output=True,
                              text=True, encoding="utf-8", check=True).stdout
    base = _tag_specs(base_src)
    cur = _tag_specs((ROOT / "text_compare_tool_new.py").read_text(encoding="utf-8"))
    assert len(base) >= 10
    assert cur == base
    for name in ("unified_text", "left_text", "right_text", "char_diff_text"):
        tw = getattr(app, name)
        for tag, kv in base.items():
            for opt, val in kv.items():
                assert str(tw.tag_cget(tag, opt)).lower() == val, (name, tag, opt)


def test_diff_tag_bold_fonts_consolas_bold(app):
    for tag in ("file_header", "hunk_header"):
        f = tkfont.Font(root=app.root, font=app.unified_text.tag_cget(tag, "font")).actual()
        assert f["family"] == "Consolas" and f["weight"] == "bold" and f["size"] == 10


# ------------------------------------------------------------------ dialogs
def test_folder_result_dialog_clean(tk_root, tmp_path):
    class FakeApp:
        def __init__(self, root):
            self.root = root
            self.show_line_numbers = tk.BooleanVar(master=root, value=True)

        def _show_in_main(self, res):
            pass

    r1 = make_res(tmp_path, "d", [f"l{i}" for i in range(10)], [f"l{i}" if i != 3 else "X" for i in range(10)])
    r2 = make_res(tmp_path, "s", ["a"], ["a"])
    fres = {"entries": [{"name": "a.txt", "status": "diff", "res": r1}, {"name": "b.txt", "status": "same", "res": r2},
                        {"name": "c.txt", "status": "error", "error": "boom"},
                        {"name": "d.txt", "status": "only_old"}],
            "compared": 2, "single": False, "old_dir": "C:/fake/old", "new_dir": "C:/fake/new"}
    d = m.FolderResultDialog(FakeApp(tk_root), fres)
    try:
        d.top.update_idletasks()
        assert_no_arial(d.top, "folder-dialog")
        assert_no_emoji(d.top, "folder-dialog")
        assert_no_dark_colours(d.top, "folder-dialog")
        assert str(d.listbox.cget("selectforeground")).lower() == m.COLOR_TEXT.lower()  # #EAF1FF row, dark text
        texts = [w for w in walk(d.top) if isinstance(w, tk.Text)]
        assert texts
        for tw in texts:
            want = "#f6f7f9" if tw in (d.left_gutter, d.right_gutter) else m.COLOR_SURFACE.lower()
            assert str(tw.cget("background")).lower() == want
        # after selecting a row too
        d.listbox.selection_set(0)
        d._on_select()
        d.top.update_idletasks()
        assert_no_arial(d.top, "folder-dialog-selected")
        assert_no_emoji(d.top, "folder-dialog-selected")
    finally:
        d.top.destroy()


def test_filter_config_dialog_clean(app):
    d = m.FilterConfigDialog(app.root, app)
    try:
        d.dialog.update_idletasks()
        assert_no_arial(d.dialog, "filter-dialog")
        assert_no_emoji(d.dialog, "filter-dialog")
        assert_no_dark_colours(d.dialog, "filter-dialog")
    finally:
        d.dialog.destroy()


def test_find_dialog_clean(loaded_app):
    app, _ = loaded_app
    before = set(app.root.winfo_children())
    app._show_find_dialog()
    new = [w for w in app.root.winfo_children() if w not in before and isinstance(w, tk.Toplevel)]
    assert len(new) == 1
    d = new[0]
    try:
        d.update_idletasks()
        assert d.title() == "Find in Diff"
        assert_no_arial(d, "find-dialog")
        assert_no_emoji(d, "find-dialog")
        btns = [str(w.cget("text")) for w in walk(d) if isinstance(w, ttk.Button)]
        assert btns == ["Find", "Close"]
    finally:
        d.destroy()


def test_statistics_button_opens_tab_without_messagebox_and_no_emoji(loaded_app, dialogs):
    # AC-63 (D1): with a result the Statistics button selects tab 6 (no messagebox) and fills stats_text
    app, _ = loaded_app
    app._show_char_statistics()
    app.root.update()
    assert dialogs["showinfo"] == []
    assert app.notebook.select() == str(app.stats_frame)
    shown = app.stats_text.get("1.0", "end-1c")
    assert "Characters added:" in shown
    assert shown == app._char_statistics_text()
    assert not EMOJI_RE.search(shown)


def test_statistics_button_without_result_keeps_messagebox(app, dialogs):
    app._show_char_statistics()
    assert len(dialogs["showinfo"]) == 1
    args, _kw = dialogs["showinfo"][0]
    assert args[0] == "Character Statistics"
    assert not EMOJI_RE.search(args[0])


def test_no_arial_literal_in_gui_source():
    src = (ROOT / "text_compare_tool_new.py").read_text(encoding="utf-8")
    gui = src[src.index("class TextComparisonApp"):]
    assert "Arial" not in gui
    assert '"Consolas"' not in gui.replace("FONT_FAMILY_MONO", "")  # no literal font families in GUI classes
    assert '"Segoe UI"' not in gui
