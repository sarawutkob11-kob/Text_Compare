"""Dialog tests (T9: FolderResultDialog; T10 appends FilterConfigDialog classes below)."""
import os
import re
import tkinter as tk
from tkinter import ttk

import pytest

import text_compare_tool_new as m

BANNED_COLORS = ("#34495e", "#2c3e50", "#8e44ad")
# emoji / pictographs (em dash U+2014 and arrow U+2192 are allowed)
EMOJI_RE = re.compile("[\U0001F000-\U0001FFFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]")


# ---------------------------------------------------------------- helpers
def _base_options(old, new):
    return {
        "old_path": str(old), "new_path": str(new),
        "enc_mode": "auto", "enc_old": "utf-8", "enc_new": "utf-8", "enc_both": "utf-8",
        "ignore_ws": False, "ignore_case": False, "context": 3,
        "sort_on": False, "sort_mode": "line", "sort_order": "asc", "sort_col": 1,
        "sort_delim": ",",
        "filter_on": False, "filters": [], "filter_delim": ",", "filter_match": "all",
        "col_delim": ",",
    }


def _make_res(tmp_path, tag, old_lines, new_lines):
    d = tmp_path / tag
    d.mkdir()
    po, pn = d / f"{tag}_old.txt", d / f"{tag}_new.txt"
    po.write_text("\n".join(old_lines) + "\n", encoding="utf-8")
    pn.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    return m.compare_files(_base_options(po, pn), __import__("threading").Event())


class FakeApp:
    def __init__(self, root):
        self.root = root
        self.show_line_numbers = tk.BooleanVar(master=root, value=True)
        self.shown = []
        self.lifted = 0

    def _show_in_main(self, res):
        self.shown.append(res)


@pytest.fixture
def fres(tmp_path):
    base = [f"line {i}" for i in range(40)]
    new = list(base)
    new[2] = "line 2 CHANGED"
    new[30] = "line 30 CHANGED"          # far apart -> 2 blocks
    diff_res = _make_res(tmp_path, "d", base, new)
    diff_res2 = _make_res(tmp_path, "e", ["a", "b"], ["a", "c"])
    same_res = _make_res(tmp_path, "s", ["x", "y"], ["x", "y"])
    assert diff_res["stats"]["total"] == 2
    entries = [
        {"name": "alpha.txt", "status": "diff", "res": diff_res},
        {"name": "beta.txt", "status": "diff", "res": diff_res2},
        {"name": "gamma.txt", "status": "same", "res": same_res},
        {"name": "delta.txt", "status": "error", "error": "boom <failed>"},
        {"name": "eps.txt", "status": "only_old"},
        {"name": "zeta.txt", "status": "only_new"},
        {"name": "eta.txt", "status": "unpaired"},
    ]
    return {"entries": entries, "compared": 3, "single": False,
            "old_dir": "C:/fake/old", "new_dir": "C:/fake/new"}


@pytest.fixture
def dlg(tk_root, fres):
    app = FakeApp(tk_root)
    d = m.FolderResultDialog(app, fres)
    d.top.update_idletasks()
    try:
        yield d
    finally:
        try:
            d.top.destroy()
        except tk.TclError:
            pass


def walk(w):
    yield w
    for c in w.winfo_children():
        yield from walk(c)


def text_of(w):
    return w.get("1.0", "end-1c")


def select(d, idx):
    d.listbox.selection_clear(0, tk.END)
    d.listbox.selection_set(idx)
    d._on_select()


def row_index(d, name):
    return next(i for i, e in enumerate(d.shown) if e["name"] == name)


# ---------------------------------------------------------------- tests
class TestFolderResultDialogList:
    def test_all_rows_with_exact_text(self, dlg):
        rows = list(dlg.listbox.get(0, tk.END))
        assert rows == [
            "alpha.txt  (2)",
            "beta.txt  (1)",
            "gamma.txt  (0)",
            "delta.txt  (error)",
            "eps.txt  (only in original)",
            "zeta.txt  (only in new)",
            "eta.txt  (no pair)",
        ]
        assert len(dlg.shown) == 7

    def test_search_filters_case_insensitive(self, dlg):
        dlg.search_var.set("  ALP ")
        assert list(dlg.listbox.get(0, tk.END)) == ["alpha.txt  (2)"]
        dlg.search_var.set("zzz")
        assert dlg.listbox.size() == 0
        dlg.search_var.set("")
        assert dlg.listbox.size() == 7

    def test_search_matches_substring(self, dlg):
        dlg.search_var.set("eta")
        names = [e["name"] for e in dlg.shown]
        assert names == ["beta.txt", "zeta.txt", "eta.txt"]

    def test_row_colors_per_status(self, dlg):
        for i, e in enumerate(dlg.shown):
            assert dlg.listbox.itemcget(i, "fg").lower() == dlg.COLORS[e["status"]].lower()

    def test_initial_selection_is_first_diff(self, dlg):
        assert dlg.listbox.curselection() == (0,)
        assert dlg.title_var.get() == "alpha.txt"
        assert dlg.detail_var.get().startswith("2 changed")

    def test_initial_selection_when_no_diff_selects_first_row(self, tk_root):
        fres = {"entries": [{"name": "x.txt", "status": "only_old"},
                            {"name": "y.txt", "status": "only_new"}],
                "compared": 0, "single": False, "old_dir": "o", "new_dir": "n"}
        d = m.FolderResultDialog(FakeApp(tk_root), fres)
        try:
            assert d.listbox.curselection() == (0,)
            assert d.title_var.get() == "x.txt"
            assert "exists only in the original folder" in d.detail_var.get()
        finally:
            d.top.destroy()

    def test_empty_entries_no_crash(self, tk_root):
        d = m.FolderResultDialog(FakeApp(tk_root), {"entries": [], "compared": 0, "single": False,
                                                    "old_dir": "o", "new_dir": "n"})
        try:
            assert d.listbox.size() == 0
            d._open_in_main()
            d._step(1)
            assert d.app.shown == []
        finally:
            d.top.destroy()


class TestFolderResultDialogSelect:
    def test_diff_row_fills_both_panes(self, dlg):
        select(dlg, row_index(dlg, "alpha.txt"))
        lt, rt = text_of(dlg.left_text), text_of(dlg.right_text)
        assert "line 2" in lt and "line 2 CHANGED" not in lt
        assert "line 2 CHANGED" in rt
        assert "line 30 CHANGED" in rt
        assert dlg.title_var.get() == "alpha.txt"
        assert dlg.detail_var.get().startswith("2 changed")

    def test_second_diff_row_replaces_content(self, dlg):
        select(dlg, row_index(dlg, "beta.txt"))
        assert "line 30" not in text_of(dlg.right_text)
        assert dlg.title_var.get() == "beta.txt"
        assert dlg.detail_var.get().startswith("1 changed")
        assert "c" in text_of(dlg.right_text)

    def test_same_row_identical(self, dlg):
        select(dlg, row_index(dlg, "gamma.txt"))
        assert dlg.title_var.get() == "gamma.txt"
        assert dlg.detail_var.get() == "identical"
        assert dlg.blocks == []
        assert "x" in text_of(dlg.left_text)  # content still shown for identical file

    def test_error_row(self, dlg):
        select(dlg, row_index(dlg, "delta.txt"))
        assert dlg.title_var.get() == "delta.txt"
        assert dlg.detail_var.get() == "could not compare: boom <failed>"
        assert text_of(dlg.left_text) == "" and text_of(dlg.right_text) == ""
        assert dlg.blocks == []

    def test_unpaired_row(self, dlg):
        select(dlg, row_index(dlg, "eta.txt"))
        assert dlg.title_var.get() == "eta.txt"
        assert dlg.detail_var.get() == "no other file with the same name and a different date"
        assert text_of(dlg.left_text) == "" and text_of(dlg.right_text) == ""

    def test_only_old_row(self, dlg):
        select(dlg, row_index(dlg, "eps.txt"))
        assert dlg.title_var.get() == "eps.txt"
        assert dlg.detail_var.get() == "exists only in the original folder"
        assert text_of(dlg.left_text) == "" and text_of(dlg.right_text) == ""

    def test_only_new_row(self, dlg):
        select(dlg, row_index(dlg, "zeta.txt"))
        assert dlg.title_var.get() == "zeta.txt"
        assert dlg.detail_var.get() == "exists only in the new folder"
        assert text_of(dlg.left_text) == "" and text_of(dlg.right_text) == ""

    def test_selecting_non_diff_resets_texts(self, dlg):
        select(dlg, row_index(dlg, "alpha.txt"))
        assert text_of(dlg.left_text) != ""
        select(dlg, row_index(dlg, "eps.txt"))
        assert text_of(dlg.left_text) == ""
        assert text_of(dlg.left_gutter) == ""

    def test_panes_stay_read_only(self, dlg):
        select(dlg, row_index(dlg, "alpha.txt"))
        assert str(dlg.left_text.cget("state")) == "disabled"
        assert str(dlg.right_text.cget("state")) == "disabled"

    def test_line_numbers_always_in_gutter(self, dlg):
        # D2 (Folder mockup): the numbers live in left_gutter/right_gutter and always show,
        # whatever show_line_numbers says; the text panes hold no numbers
        dlg.app.show_line_numbers.set(False)
        select(dlg, row_index(dlg, "alpha.txt"))
        no_nums = text_of(dlg.left_text)
        gutter_off = text_of(dlg.left_gutter)
        dlg.app.show_line_numbers.set(True)
        select(dlg, row_index(dlg, "alpha.txt"))
        assert text_of(dlg.left_text) == no_nums
        assert text_of(dlg.left_gutter) == gutter_off
        assert gutter_off.split()[:3] == ["1", "2", "3"]
        assert no_nums.splitlines()[:2] == ["line 0", "line 1"]  # no number column inside the text

    def test_select_with_search_filtered_list_maps_correct_entry(self, dlg):
        dlg.search_var.set("beta")
        select(dlg, 0)
        assert dlg.title_var.get().startswith("beta.txt")


class TestFolderResultDialogOpen:
    def test_open_in_main_calls_show_in_main_with_res(self, dlg, fres):
        select(dlg, row_index(dlg, "alpha.txt"))
        dlg._open_in_main()
        assert dlg.app.shown == [fres["entries"][0]["res"]]

    def test_open_in_main_via_button(self, dlg, fres):
        btn = next(w for w in walk(dlg.top) if isinstance(w, ttk.Button)
                   and w.cget("text") == "Open in main window")
        select(dlg, row_index(dlg, "beta.txt"))
        btn.invoke()
        assert dlg.app.shown == [fres["entries"][1]["res"]]

    @pytest.mark.parametrize("name", ["delta.txt", "eps.txt", "zeta.txt", "eta.txt"])
    def test_rows_without_res_do_not_open(self, dlg, name):
        select(dlg, row_index(dlg, name))
        dlg._open_in_main()
        assert dlg.app.shown == []

    def test_no_selection_does_not_open(self, dlg):
        dlg.listbox.selection_clear(0, tk.END)
        dlg._open_in_main()
        assert dlg.app.shown == []

    def test_double_click_binding_opens(self, dlg, fres):
        select(dlg, row_index(dlg, "alpha.txt"))
        assert dlg.listbox.bind("<Double-Button-1>")  # binding exists
        dlg._open_in_main()
        assert dlg.app.shown == [fres["entries"][0]["res"]]


class TestFolderResultDialogNavigation:
    def test_next_wraps_around(self, dlg):
        select(dlg, row_index(dlg, "alpha.txt"))
        assert len(dlg.blocks) == 2
        assert dlg.block_idx == 0            # _on_select steps to first block
        dlg._step(1)
        assert dlg.block_idx == 1
        dlg._step(1)
        assert dlg.block_idx == 0

    def test_prev_wraps_around(self, dlg):
        select(dlg, row_index(dlg, "alpha.txt"))
        dlg._step(-1)
        assert dlg.block_idx == 1
        dlg._step(-1)
        assert dlg.block_idx == 0

    def test_current_diff_tag_moves(self, dlg):
        select(dlg, row_index(dlg, "alpha.txt"))
        first = dlg.left_text.tag_ranges("current_diff")
        dlg._step(1)
        second = dlg.left_text.tag_ranges("current_diff")
        assert first and second and first != second
        assert dlg.right_text.tag_ranges("current_diff")
        assert len(second) == 2  # exactly one range

    def test_buttons_drive_step(self, dlg):
        select(dlg, row_index(dlg, "alpha.txt"))
        btns = {w.cget("text"): w for w in walk(dlg.top) if isinstance(w, ttk.Button)}
        btns["Next \u2193"].invoke()
        assert dlg.block_idx == 1
        btns["\u2191 Previous"].invoke()
        assert dlg.block_idx == 0
        btns["\u2191 Previous"].invoke()
        assert dlg.block_idx == 1

    def test_step_without_blocks_is_noop(self, dlg):
        select(dlg, row_index(dlg, "eps.txt"))
        dlg._step(1)
        dlg._step(-1)
        assert dlg.block_idx == -1


class TestFolderResultDialogWidgetTree:
    def test_body_is_panedwindow_horizontal(self, dlg):
        panes = [w for w in walk(dlg.top) if isinstance(w, ttk.PanedWindow)]
        assert len(panes) >= 1
        body = panes[0]
        assert str(body.cget("orient")) == "horizontal"
        assert len(body.panes()) == 2
        assert body.master is dlg.top

    def test_list_and_texts_inside_paned_body(self, dlg):
        body = next(w for w in walk(dlg.top) if isinstance(w, ttk.PanedWindow))
        inside = set(walk(body))
        assert dlg.file_tree in inside
        assert dlg.left_text in inside and dlg.right_text in inside

    def test_no_dark_theme_colors_anywhere(self, dlg):
        for w in walk(dlg.top):
            for opt in w.keys():
                try:
                    val = str(w.cget(opt)).lower()
                except tk.TclError:
                    continue
                for bad in BANNED_COLORS:
                    assert bad not in val, f"{w} {opt}={val}"
        for bad in BANNED_COLORS:
            assert bad not in str(dlg.top.cget("background")).lower()

    def test_no_dark_colors_in_class_attrs(self):
        for v in [m.FolderResultDialog.LIST_BG, m.FolderResultDialog.HEAD_BG,
                  m.FolderResultDialog.ACCENT, *m.FolderResultDialog.COLORS.values()]:
            assert v.lower() not in BANNED_COLORS

    def test_class_color_constants(self):
        c = m.FolderResultDialog
        assert c.LIST_BG == m.COLOR_SURFACE and c.HEAD_BG == m.COLOR_SURFACE
        assert c.ACCENT == m.COLOR_ACCENT
        assert c.COLORS["diff"] == m.COLOR_CHANGED_FG
        assert c.COLORS["same"] == m.COLOR_ADDED_FG
        assert c.COLORS["error"] == m.COLOR_REMOVED_FG
        for k in ("only_old", "only_new", "unpaired"):
            assert c.COLORS[k] == m.COLOR_TEXT_SECONDARY
        assert set(c.COLORS) == set(c.SUFFIX) | {"diff"}

    def test_no_emoji_in_any_widget_text(self, dlg):
        for w in walk(dlg.top):
            for opt in ("text", "label"):
                if opt in w.keys():
                    assert not EMOJI_RE.search(str(w.cget(opt))), f"{w} {opt}"
        assert not EMOJI_RE.search(dlg.top.title())
        assert not EMOJI_RE.search(dlg.title_var.get())
        select(dlg, row_index(dlg, "alpha.txt"))
        assert not EMOJI_RE.search(dlg.detail_var.get())

    def test_preview_frames_are_plain_frames_before_selection(self, tk_root):
        d = m.FolderResultDialog(FakeApp(tk_root), {"entries": [], "compared": 0, "single": False,
                                                    "old_dir": "o", "new_dir": "n"})
        try:
            for fr in (d.left_frame, d.right_frame):  # no LabelFrame titles any more (Folder mockup)
                assert "text" not in fr.keys()
            assert d.title_var.get() == "" and d.detail_var.get() == ""
        finally:
            d.top.destroy()

    def test_no_arial_fonts(self, dlg):
        for w in walk(dlg.top):
            if "font" in w.keys():
                assert "arial" not in str(w.cget("font")).lower(), w

    def test_no_status_chips(self, dlg):
        """Only allowed buttons: Previous, Next, Open in main window. The chips are labels, not toggles."""
        buttons = [w for w in walk(dlg.top) if isinstance(w, (ttk.Button, tk.Button))]
        assert sorted(b.cget("text") for b in buttons) == ["Next \u2193", "Open in main window", "\u2191 Previous"]
        for w in walk(dlg.top):
            assert not isinstance(w, (ttk.Checkbutton, tk.Checkbutton, ttk.Radiobutton, tk.Radiobutton,
                                      ttk.Combobox, ttk.Menubutton, tk.Menubutton, ttk.Notebook))
        entries = [w for w in walk(dlg.top) if isinstance(w, ttk.Entry)]
        assert len(entries) == 1  # only the search box

    def test_summary_chips_and_header_labels(self, dlg):
        labels = [str(w.cget("text")) for w in walk(dlg.top) if isinstance(w, (ttk.Label, tk.Label))]
        # user decision: no status chips (AC-12/AC-68)
        chips = ["\u2260 2 different", "= 1 identical", "! 1 error", "1 only in original", "1 only in new"]
        for chip in chips:
            assert chip not in labels, (chip, labels)
        assert "Folder comparison results" in labels
        # the old one-line summary ("Compared: ... | Identical: ...") is gone (D2)
        assert not [t for t in labels if "Compared:" in t or "|" in t]
        assert "3 pairs compared" in labels
        assert "C:/fake/old \u2192 C:/fake/new" in labels

    def test_summary_single_mode(self, tk_root):
        fres = {"entries": [{"name": "a.txt", "status": "unpaired"}], "compared": 0, "single": True,
                "old_dir": "C:/fake/dir", "new_dir": "C:/fake/dir"}
        d = m.FolderResultDialog(FakeApp(tk_root), fres)
        try:
            labels = [str(w.cget("text")) for w in walk(d.top) if isinstance(w, (ttk.Label, tk.Label))]
            assert "1 without a pair" not in labels  # no chips
            assert "0 pairs compared" in labels
            assert "C:/fake/dir    (oldest date \u2192 newest date)" in labels
        finally:
            d.top.destroy()

    def test_header_uses_title_style(self, dlg):
        heads = [w for w in walk(dlg.top) if isinstance(w, ttk.Label)
                 and w.cget("text") == "Folder comparison results"]
        assert len(heads) == 1
        assert str(heads[0].cget("style")) == "Title.TLabel"
        assert dlg.top.title() == "Folder Comparison Results"

    def test_open_button_is_accent_style(self, dlg):
        btn = next(w for w in walk(dlg.top) if isinstance(w, ttk.Button)
                   and w.cget("text") == "Open in main window")
        assert str(btn.cget("style")) == "DlgAccent.TButton"

    def test_listbox_light_theme(self, dlg):
        assert dlg.listbox.cget("bg").lower() == m.COLOR_SURFACE.lower()
        assert dlg.listbox.cget("selectbackground").lower() == m.COLOR_SELECTED_ROW.lower()  # #EAF1FF (Folder mockup)

    def test_html_like_names_shown_literally(self, tk_root):
        fres = {"entries": [{"name": "<b>&x.txt", "status": "only_new"}], "compared": 0,
                "single": False, "old_dir": "o", "new_dir": "n"}
        d = m.FolderResultDialog(FakeApp(tk_root), fres)
        try:
            assert d.listbox.get(0) == "<b>&x.txt  (only in new)"
        finally:
            d.top.destroy()
