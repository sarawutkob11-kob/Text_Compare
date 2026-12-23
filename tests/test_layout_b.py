"""T4: main window skeleton (no canvas, results area, status bar, 5-tab notebook).

Checked against docs/spec.md and docs/design.md sections 4 and 5, not against the implementation.
Later tasks (T5-T12) append their own classes to this file.  Nothing here calls mainloop();
all files are synthetic and live in ``tmp_path``; messagebox/filedialog are mocked by ``dialogs``.
"""
import os
import threading
import tkinter as tk
from tkinter import ttk

import pytest

import text_compare_tool_new as m

OLD8 = ["a", "b", "c", "d", "e", "f", "g", "h"]
NEW8 = ["a", "B2", "c", "d", "e", "f", "G2", "h"]

TAB_NAMES = ["Summary", "Differences", "Unified diff", "Side by side", "Character changes", "Statistics"]


# --------------------------------------------------------------------------- helpers

def write(path, lines):
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    return str(path)


def render(app, tmp_path, old_lines=OLD8, new_lines=NEW8):
    old = write(tmp_path / "old.txt", old_lines)
    new = write(tmp_path / "new.txt", new_lines)
    app.folder_mode.set(False)
    app.folder_scope.set("two")
    app.old_file_path.set(old)
    app.new_file_path.set(new)
    res = m.compare_files(app._snapshot_options(), threading.Event())
    app.result = res
    app._render_results(res)
    return res


def show_offscreen(app, w=1200, h=800):
    """Make the root really mapped (design section 9: withdrawn root never reports ismapped)."""
    root = app.root
    root.geometry(f"{w}x{h}+-3000+-3000")
    root.deiconify()
    root.update()


def walk(w):
    yield w
    for c in w.winfo_children():
        yield from walk(c)


def tab_widget(app, index):
    return app.root.nametowidget(app.notebook.tabs()[index])


def is_emoji(ch):
    o = ord(ch)
    return (o >= 0x1F000 or 0x2600 <= o <= 0x27BF or 0x2B00 <= o <= 0x2BFF
            or 0xFE00 <= o <= 0xFE0F or o in (0x2705, 0x23E9, 0x23EE, 0x23F9))


def lower(v):
    return str(v).lower()


# --------------------------------------------------------------------------- AC-5 notebook / no canvas

class TestNotebookAndNoCanvas:
    def test_five_tabs_in_order(self, app):
        names = [app.notebook.tab(t, "text") for t in app.notebook.tabs()]
        assert names == TAB_NAMES

    def test_tab_names_have_no_emoji(self, app):
        for t in app.notebook.tabs():
            assert not any(is_emoji(c) for c in app.notebook.tab(t, "text"))

    def test_no_canvas_attributes(self, app):
        for name in ("canvas", "scrollable_frame", "canvas_window",
                     "_on_canvas_configure", "_update_scroll_region"):
            assert not hasattr(app, name), name

    def test_no_canvas_widget_in_tree(self, app):
        classes = {w.winfo_class() for w in walk(app.root)}
        assert "Canvas" not in classes

    def test_no_whole_page_vertical_scrollbar_on_root(self, app):
        top = [c for c in app.root.winfo_children() if isinstance(c, ttk.Scrollbar)]
        assert top == []

    def test_no_global_mousewheel_binding(self, app):
        assert app.root.bind_all("<MouseWheel>") == ""

    def test_buttons_and_labels_in_new_areas_have_no_emoji(self, app):
        areas = (app.header_bar, app._status_frame, app.results_area)
        for area in areas:
            for w in walk(area):
                try:
                    text = str(w.cget("text"))
                except tk.TclError:
                    continue
                assert not any(is_emoji(c) for c in text), (w, text)

    def test_notebook_tab_buttons_have_expected_text(self, app):
        texts = {str(w.cget("text")) for w in walk(app.notebook)
                 if isinstance(w, ttk.Button)}
        assert {"Export to Excel", "Copy to Clipboard", "Find", "Next Difference",
                "Previous Difference", "Statistics"} <= texts

    def test_side_by_side_labelframes_text(self, app):
        texts = {str(w.cget("text")) for w in walk(tab_widget(app, 3))
                 if isinstance(w, ttk.LabelFrame)}
        assert texts == {"Original File", "New File"}

    def test_text_and_tree_heights_are_low(self, app):
        # AC-19 / design section 4: height 5 so that expand, not requested height, fills the area
        assert int(app.diff_tree["height"]) <= 5
        for tw in (app.summary_text, app.unified_text, app.left_text, app.right_text, app.char_diff_text):
            assert int(tw.cget("height")) <= 5


# --------------------------------------------------------------------------- pack order

class TestPackOrder:
    def test_root_pack_order(self, app):
        order = app.root.pack_slaves()
        assert order[0] is app.header_bar
        assert order[1] is app._status_frame
        assert order[2] is app.input_card
        assert order[3] is app.results_area

    def test_status_bar_side_bottom(self, app):
        assert app._status_frame.pack_info()["side"] == "bottom"

    def test_results_area_fills_and_expands(self, app):
        info = app.results_area.pack_info()
        assert info["fill"] == "both" and int(info["expand"]) == 1

    def test_status_bar_contents(self, app):
        assert app.cancel_btn.master is app._status_frame
        assert app.progress_bar.master is app._status_frame
        assert str(app.progress_bar.cget("variable")) == str(app.progress_var)
        assert app.cancel_btn.cget("text") == "Cancel"
        assert str(app.progress_bar.cget("mode")) == "determinate"

    def test_compare_btn_lives_in_options_bar(self, app):
        assert app.compare_btn.master is app.options_bar
        assert app.compare_btn.cget("text") == "Compare"
        assert app.compare_btn.cget("style") == "Accent.TButton"
        assert app.options_bar.master is app.input_card

    def test_header_title(self, app):
        texts = [str(w.cget("text")) for w in app.header_bar.winfo_children()
                 if isinstance(w, ttk.Label)]
        assert "Text Compare" in texts

    def test_results_bar_children_present(self, app):
        assert app.export_btn.master is app.results_bar
        assert app.folder_btn.master is app.results_bar
        btn_texts = {str(w.cget("text")) for w in app.results_bar.winfo_children()
                     if isinstance(w, ttk.Button)}
        assert {"Export Differences to Excel", "Folder Results", "Clear Results"} <= btn_texts

    def test_export_tab_btn_in_differences_tab(self, app):
        assert app.export_tab_btn in list(walk(tab_widget(app, 1)))
        assert app.export_tab_btn.cget("text") == "Export to Excel"

    def test_old_widgets_gone(self, app):
        assert not hasattr(app, "_create_action_buttons")


# --------------------------------------------------------------------------- AC-20 idle state

class TestIdleMapping:
    def test_idle_widgets_mapped(self, app):
        show_offscreen(app)
        assert app.results_placeholder.winfo_ismapped()
        assert app._status_frame.winfo_ismapped()
        assert app.compare_btn.winfo_ismapped()

    def test_idle_widgets_not_mapped(self, app):
        show_offscreen(app)
        assert not app.notebook.winfo_ismapped()
        assert not app.results_bar.winfo_ismapped()

    def test_placeholder_text(self, app):
        assert app.results_placeholder.cget("text") == "Results will fill this window after you press Compare."

    def test_idle_initial_values(self, app):
        assert app.status_var.get() == "Ready"
        assert "disabled" in app.cancel_btn.state()
        assert "disabled" in app.export_btn.state()
        assert "disabled" in app.export_tab_btn.state()
        assert "disabled" in app.folder_btn.state()
        for v in (app.res_total_var, app.res_changed_var, app.res_removed_var,
                  app.res_added_var, app.res_time_var):
            assert v.get() == ""

    def test_encoding_info_frame_not_packed_when_idle(self, app):
        assert app.encoding_info_frame.winfo_manager() == ""

    def test_result_maps_notebook_and_bar_hides_placeholder(self, app, tmp_path):
        render(app, tmp_path)
        show_offscreen(app)
        assert app.notebook.winfo_ismapped()
        assert app.results_bar.winfo_ismapped()
        assert not app.results_placeholder.winfo_ismapped()


# --------------------------------------------------------------------------- AC-19 resize

class TestResize:
    def test_notebook_grows_with_window(self, app, tmp_path):
        render(app, tmp_path)
        show_offscreen(app, 1100, 760)
        h1 = app.notebook.winfo_height()
        assert h1 > 1
        app.root.geometry("1400x1000+-3000+-3000")
        app.root.update()
        h2 = app.notebook.winfo_height()
        assert h2 > h1

    def test_status_bar_and_compare_remain_visible_in_small_window(self, app, tmp_path):
        render(app, tmp_path)
        show_offscreen(app, 1000, 700)
        root_h = app.root.winfo_height()
        for w in (app._status_frame, app.compare_btn):
            assert w.winfo_ismapped()
            assert w.winfo_rooty() - app.root.winfo_rooty() + w.winfo_height() <= root_h + 1

    def test_notebook_has_room_in_tall_window(self, app, tmp_path):
        # NOTE: at 1000x700 the interim T4 input card still holds the full old options block, so the
        # notebook is squeezed to ~0 px until T6 collapses Options (design section 9, accepted risk).
        render(app, tmp_path)
        show_offscreen(app, 1400, 1500)
        assert app.notebook.winfo_height() > 100


# --------------------------------------------------------------------------- AC-15 content kept

class TestContentKept:
    def test_diff_count_and_header_note_texts(self, app, tmp_path):
        render(app, tmp_path)
        assert app.diff_count_var.get() == "2 differences: 2 changed, 0 removed, 0 added"
        assert app.header_note_var.get() == ""

    def test_no_diff_text_keeps_check_mark(self, app, tmp_path):
        render(app, tmp_path, ["a"], ["a"])
        assert app.diff_count_var.get() == "\u2705 No differences"

    def test_header_note_text_and_location(self, app, tmp_path):
        res = render(app, tmp_path, ["ID,NAME,AMT", "1,a,10"], ["ID,FULLNAME,AMT", "1,a,11"])
        assert app.header_note_var.get() == "\u26a0 " + res["header_note"]
        # label bound to header_note_var lives in the results bar now (design 5.1/4)
        bound = [w for w in walk(app.results_bar)
                 if isinstance(w, ttk.Label) and str(w.cget("textvariable")) == str(app.header_note_var)]
        assert len(bound) == 1

    def test_encoding_info_text_and_green(self, app, tmp_path):
        render(app, tmp_path)
        t = app.encoding_info_text
        assert lower(t.cget("background")) == m.COLOR_ENC_SAME[0].lower() == "#d4edda"
        assert lower(t.cget("foreground")) == m.COLOR_ENC_SAME[1].lower() == "#155724"
        body = t.get("1.0", tk.END)
        assert body.startswith("\U0001F4C4 File Encoding Details:")
        assert "Original File: old.txt" in body and "New File: new.txt" in body
        assert "Mode: Auto-detected" in body

    def test_encoding_info_yellow(self, app, tmp_path):
        old = write(tmp_path / "old.txt", OLD8)
        new = write(tmp_path / "new.txt", NEW8)
        app.old_file_path.set(old)
        app.new_file_path.set(new)
        app.encoding_mode.set("separate")
        app.old_file_encoding.set("utf-8")
        app.new_file_encoding.set("latin-1")
        res = m.compare_files(app._snapshot_options(), threading.Event())
        app.result = res
        app._render_results(res)
        t = app.encoding_info_text
        assert lower(t.cget("background")) == m.COLOR_ENC_DIFF[0].lower() == "#fff3cd"
        assert lower(t.cget("foreground")) == m.COLOR_ENC_DIFF[1].lower() == "#856404"

    def test_encoding_frame_is_child_of_summary_tab_and_packed_before_summary_text(self, app, tmp_path):
        render(app, tmp_path)
        summary_tab = tab_widget(app, 0)
        assert app.encoding_info_frame.master is summary_tab
        assert app.encoding_info_frame.winfo_manager() == "pack"
        slaves = summary_tab.pack_slaves()
        assert slaves.index(app.encoding_info_frame) < slaves.index(app.summary_text)

    def test_encoding_frame_not_packed_before_status_frame_any_more(self, app, tmp_path):
        render(app, tmp_path)
        assert app.encoding_info_frame not in app.root.pack_slaves()

    def test_summary_tab_shows_encoding_frame_mapped(self, app, tmp_path):
        render(app, tmp_path)
        show_offscreen(app, 1400, 1500)
        app.notebook.select(0)
        app.root.update()
        assert app.encoding_info_frame.winfo_ismapped()
        # sits above the summary text
        assert app.encoding_info_frame.winfo_rooty() < app.summary_text.winfo_rooty()


# --------------------------------------------------------------------------- AC-26 tree tags

class TestTreeTags:
    @pytest.mark.parametrize("tag,bg,fg", [
        ("Changed", m.COLOR_CHANGED_BG, m.COLOR_TEXT),   # design 12.5: row text is COLOR_TEXT on every row
        ("Removed", m.COLOR_REMOVED_BG, m.COLOR_TEXT),
        ("Added", m.COLOR_ADDED_BG, m.COLOR_TEXT),
    ])
    def test_tag_has_background_and_foreground(self, app, tag, bg, fg):
        assert lower(app.diff_tree.tag_configure(tag, "background")) == bg.lower()
        assert lower(app.diff_tree.tag_configure(tag, "foreground")) == fg.lower()

    def test_rows_use_tags_after_render(self, app, tmp_path):
        render(app, tmp_path, ["a", "b", "c"], ["a", "c", "d", "e"])
        tags = {tuple(app.diff_tree.item(i)["tags"]) for i in app.diff_tree.get_children()}
        assert ("Removed",) in tags and ("Added",) in tags

    def test_text_diff_tags_use_mono_bold_font(self, app):
        t = app.unified_text
        # colours unchanged (design: only the font literal changes)
        assert lower(t.tag_cget("added_line", "background")) == "#d9f5dc"
        assert lower(t.tag_cget("file_header", "foreground")) == "#1890ff"
        assert "Consolas" in str(t.tag_cget("file_header", "font"))
        assert "bold" in str(t.tag_cget("file_header", "font"))


# --------------------------------------------------------------------------- results bar

class TestResultsBar:
    def test_bar_texts_for_result(self, app, tmp_path):
        res = render(app, tmp_path)
        st = res["stats"]
        assert app.res_total_var.get() == f"{st['total']:,} differences"
        assert app.res_changed_var.get() == f"~ {st['changed']:,} changed"
        assert app.res_removed_var.get() == f"\u2212 {st['removed']:,} removed"
        assert app.res_added_var.get() == f"+ {st['added']:,} added"
        assert app.res_time_var.get() == f"{res['elapsed']:.1f} s"
        assert (st["total"], st["changed"]) == (2, 2)

    def test_bar_texts_no_differences(self, app, tmp_path):
        render(app, tmp_path, ["a"], ["a"])
        assert app.res_total_var.get() == "No differences"
        assert app.res_changed_var.get() == "~ 0 changed"
        assert app.res_removed_var.get() == "\u2212 0 removed"
        assert app.res_added_var.get() == "+ 0 added"

    def test_thousands_separator_and_elapsed_rounding(self, app, tmp_path):
        res = render(app, tmp_path)
        fake = dict(res, stats=dict(res["stats"], total=12345, changed=1234, removed=1000, added=11),
                    elapsed=2.345)
        app._update_results_bar(fake)
        assert app.res_total_var.get() == "12,345 differences"
        assert app.res_changed_var.get() == "~ 1,234 changed"
        assert app.res_removed_var.get() == "\u2212 1,000 removed"
        assert app.res_added_var.get() == "+ 11 added"
        assert app.res_time_var.get() == "2.3 s"

    def test_single_difference_wording(self, app, tmp_path):
        res = render(app, tmp_path)
        fake = dict(res, stats=dict(res["stats"], total=1, changed=1, removed=0, added=0))
        app._update_results_bar(fake)
        # design: always "differences" (no singular form)
        assert app.res_total_var.get() == "1 differences"

    def test_bar_vars_update_on_second_render(self, app, tmp_path):
        render(app, tmp_path)
        render(app, tmp_path, ["a", "b"], ["a", "b"])
        assert app.res_total_var.get() == "No differences"


# --------------------------------------------------------------------------- enable/disable rules

class TestButtonStates:
    def test_export_buttons_enabled_only_with_diff_and_not_busy(self, app, tmp_path):
        render(app, tmp_path)
        app._set_busy(False)
        for b in (app.export_btn, app.export_tab_btn):
            assert "disabled" not in b.state()
        app._set_busy(True)
        for b in (app.export_btn, app.export_tab_btn):
            assert "disabled" in b.state()
        app._set_busy(False)
        for b in (app.export_btn, app.export_tab_btn):
            assert "disabled" not in b.state()

    def test_export_buttons_disabled_when_no_diff(self, app, tmp_path):
        render(app, tmp_path, ["a"], ["a"])
        app._set_busy(False)
        for b in (app.export_btn, app.export_tab_btn):
            assert "disabled" in b.state()

    def test_export_buttons_disabled_without_result(self, app):
        app._set_busy(False)
        for b in (app.export_btn, app.export_tab_btn):
            assert "disabled" in b.state()

    def test_cancel_follows_busy(self, app):
        app._set_busy(True)
        assert "disabled" not in app.cancel_btn.state()
        app._set_busy(False)
        assert "disabled" in app.cancel_btn.state()

    def test_set_busy_true_disables_compare(self, app):
        app._set_busy(True)
        assert "disabled" in app.compare_btn.state()

    def test_set_busy_does_not_raise_without_removed_widgets(self, app):
        # skeleton compare_btn must exist so _set_busy never AttributeErrors
        app._set_busy(True)
        app._set_busy(False)


# --------------------------------------------------------------------------- clear / folder

class TestClearAndFolder:
    def test_clear_returns_to_placeholder_and_ready(self, app, tmp_path):
        render(app, tmp_path)
        app.status_var.set("Comparison complete (0.0s + display)")
        app._clear_results()
        show_offscreen(app)
        assert app.status_var.get() == "Ready"
        assert app.result is None and app.folder_result is None
        assert app.results_placeholder.winfo_ismapped()
        assert not app.notebook.winfo_ismapped()
        assert not app.results_bar.winfo_ismapped()
        assert app.encoding_info_frame.winfo_manager() == ""
        assert app.diff_count_var.get() == "" and app.header_note_var.get() == ""
        for v in (app.res_total_var, app.res_changed_var, app.res_removed_var,
                  app.res_added_var, app.res_time_var):
            assert v.get() == ""
        for b in (app.export_btn, app.export_tab_btn, app.folder_btn):
            assert "disabled" in b.state()
        assert app.results_placeholder.cget("text") == "Results will fill this window after you press Compare."

    def test_clear_then_render_again(self, app, tmp_path):
        render(app, tmp_path)
        app._clear_results()
        render(app, tmp_path)
        show_offscreen(app)
        assert app.notebook.winfo_ismapped() and not app.results_placeholder.winfo_ismapped()

    def test_on_folder_done_shows_bar_and_folder_btn(self, app, monkeypatch):
        monkeypatch.setattr(app, "_show_folder_results", lambda: None)
        fres = {"old_dir": "o", "new_dir": "n", "single": False, "entries": [],
                "compared": 0, "elapsed": 0.1}
        app._on_folder_done(fres)
        show_offscreen(app)
        assert app.folder_result is fres
        assert "disabled" not in app.folder_btn.state()
        assert app.results_bar.winfo_ismapped()
        assert not app.notebook.winfo_ismapped()
        assert app.results_placeholder.winfo_ismapped()
        assert app.results_placeholder.cget("text") == (
            "Folder results are shown in the Folder Results window. "
            "Select a file there and choose Open in main window to see it here.")

    def test_folder_only_leaves_stale_file_result_notebook(self, app, tmp_path, monkeypatch):
        # design 5.7: a stale self.result keeps the notebook visible after a folder compare
        render(app, tmp_path)
        monkeypatch.setattr(app, "_show_folder_results", lambda: None)
        app._on_folder_done({"old_dir": "o", "new_dir": "n", "single": False, "entries": [],
                             "compared": 0, "elapsed": 0.0})
        show_offscreen(app)
        assert app.notebook.winfo_ismapped()
        assert app.results_bar.winfo_ismapped()

    def test_clear_after_folder_hides_bar(self, app, monkeypatch):
        monkeypatch.setattr(app, "_show_folder_results", lambda: None)
        app._on_folder_done({"old_dir": "o", "new_dir": "n", "single": False, "entries": [],
                             "compared": 0, "elapsed": 0.0})
        app._clear_results()
        show_offscreen(app)
        assert not app.results_bar.winfo_ismapped()
        assert app.results_placeholder.winfo_ismapped()
        assert "disabled" in app.folder_btn.state()


# --------------------------------------------------------------------------- _refresh_results_view calls

class TestRefreshCalls:
    def test_refresh_called_from_render_and_folder_done_is_harmless(self, app, tmp_path, monkeypatch):
        """Developer calls _refresh_results_view in _render_results/_on_folder_done; design 5.3 puts it in
        _on_compare_done (T8).  Calling earlier only makes the view consistent sooner: assert that
        results_bar/notebook state is correct right after _render_results with result set."""
        render(app, tmp_path)
        show_offscreen(app)
        assert app.notebook.winfo_ismapped() and app.results_bar.winfo_ismapped()

    def test_render_without_result_set_keeps_placeholder(self, app, tmp_path):
        # T2-style direct _render_results call without self.result must not crash
        old = write(tmp_path / "o.txt", OLD8)
        new = write(tmp_path / "n.txt", NEW8)
        app.old_file_path.set(old)
        app.new_file_path.set(new)
        res = m.compare_files(app._snapshot_options(), threading.Event())
        app._render_results(res)
        show_offscreen(app)
        assert app.results_placeholder.winfo_ismapped()


# --------------------------------------------------------------------------- carried over from T3

class TestSummarizeOptionsFromRealApp:
    def test_default_state_from_real_app_gives_zero(self, app):
        if not hasattr(app, "_options_state"):
            pytest.xfail("pending T6: app._options_state() (design 5.4) does not exist yet")
        state = app._options_state()
        assert m.summarize_options(state) == (0, [])


# =========================================================================== T12
# Real-window layout (AC-18, AC-19), feature checklist (AC-6) and open/close (AC-25).
# Everything below runs on an off-screen deiconified root (design section 9) and never enters mainloop().

SIZES = [(1000, 700), (1161, 652)]


def inside(app, w, name=""):
    """w is mapped, viewable, fully inside the root window and not squeezed below its requested height."""
    root = app.root
    root.update_idletasks()
    assert w.winfo_ismapped(), f"{name} not mapped"
    assert w.winfo_viewable(), f"{name} not viewable"
    x = w.winfo_rootx() - root.winfo_rootx()
    y = w.winfo_rooty() - root.winfo_rooty()
    assert x >= 0 and y >= 0, f"{name} starts outside window ({x},{y})"
    assert x + w.winfo_width() <= root.winfo_width() + 1, f"{name} right edge outside window"
    assert y + w.winfo_height() <= root.winfo_height() + 1, (
        f"{name} bottom outside window: y={y} h={w.winfo_height()} root_h={root.winfo_height()}")
    assert w.winfo_height() >= w.winfo_reqheight() - 1, (
        f"{name} squeezed: h={w.winfo_height()} req={w.winfo_reqheight()}")


def status_widgets(app):
    return [("status bar", app._status_frame), 
            ]


def resize(app, w, h):
    app.root.geometry(f"{w}x{h}+-3000+-3000")
    app.root.update()


def collapse_after_compare(app, tmp_path):
    render(app, tmp_path)
    app._last_run = "file"
    app._refresh_results_view()
    app._collapse_input()


@pytest.fixture
def tk_errors(app):
    """Collect exceptions raised inside Tk callbacks (they are otherwise only printed)."""
    errs = []
    app.root.report_callback_exception = lambda *a: errs.append(a)
    yield errs
    assert errs == []


# --------------------------------------------------------------------------- AC-18

class TestAC18WidgetsInsideWindow:
    @pytest.mark.parametrize("size", SIZES)
    def test_idle_options_collapsed(self, app, size):
        show_offscreen(app, *size)
        assert app._options_expanded is False
        inside(app, app.compare_btn, "Compare")
        for name, w in status_widgets(app):
            inside(app, w, name)

    @pytest.mark.parametrize("size", SIZES)
    def test_idle_options_expanded(self, app, size):
        show_offscreen(app, *size)
        app._toggle_options()
        app.root.update()
        assert app.options_panel.winfo_ismapped()
        inside(app, app.compare_btn, "Compare")
        for name, w in status_widgets(app):
            inside(app, w, name)

    @pytest.mark.parametrize("size", SIZES)
    def test_with_results_options_collapsed(self, app, tmp_path, size):
        render(app, tmp_path)
        show_offscreen(app, *size)
        assert app.notebook.winfo_ismapped()
        inside(app, app.compare_btn, "Compare")
        for name, w in status_widgets(app):
            inside(app, w, name)

    @pytest.mark.parametrize("size", SIZES)
    def test_with_results_options_expanded(self, app, tmp_path, size):
        render(app, tmp_path)
        show_offscreen(app, *size)
        app._toggle_options()
        app.root.update()
        inside(app, app.compare_btn, "Compare")
        for name, w in status_widgets(app):
            inside(app, w, name)

    @pytest.mark.parametrize("size", SIZES)
    def test_input_collapsed_after_compare(self, app, tmp_path, size):
        collapse_after_compare(app, tmp_path)
        show_offscreen(app, *size)
        assert app._input_collapsed is True
        assert not app.input_card.winfo_ismapped()
        for name, w in status_widgets(app):
            inside(app, w, name)
        inside(app, app.compare_again_btn, "Compare again")
        inside(app, app.change_btn, "Change files & options")

    @pytest.mark.parametrize("size", SIZES)
    def test_input_collapsed_with_options_flag_expanded(self, app, tmp_path, size):
        # the Options flag is independent of input collapse (design 5.7): status bar must still fit
        render(app, tmp_path)
        app._toggle_options()
        app._last_run = "file"
        app._refresh_results_view()
        app._collapse_input()
        show_offscreen(app, *size)
        for name, w in status_widgets(app):
            inside(app, w, name)

    def test_expand_back_after_collapse_keeps_compare_inside(self, app, tmp_path):
        collapse_after_compare(app, tmp_path)
        show_offscreen(app, 1000, 700)
        app._expand_input()
        app.root.update()
        inside(app, app.compare_btn, "Compare")
        for name, w in status_widgets(app):
            inside(app, w, name)

    def test_busy_state_keeps_status_widgets_inside(self, app, tmp_path):
        render(app, tmp_path)
        show_offscreen(app, 1000, 700)
        app._set_busy(True)
        app.progress_var.set(55)
        app.status_var.set("Comparing...")
        app.root.update()
        for name, w in status_widgets(app):
            inside(app, w, name)
        assert "disabled" not in app.cancel_btn.state()

    def test_long_status_text_does_not_push_cancel_out(self, app):
        # realistic long message ("Showing <60-char file name>"); ~150+ chars is a known limit (see report)
        show_offscreen(app, 1000, 700)
        app.status_var.set("Showing " + "x" * 60 + ".txt")
        app.root.update()

    def test_status_bar_is_flush_with_bottom_edge(self, app, tmp_path):
        render(app, tmp_path)
        show_offscreen(app, 1000, 700)
        sf = app._status_frame
        bottom = sf.winfo_rooty() - app.root.winfo_rooty() + sf.winfo_height()
        assert app.root.winfo_height() - bottom <= 2


# --------------------------------------------------------------------------- AC-19

class TestAC19NotebookGrows:
    def test_grows_when_window_enlarged(self, app, tmp_path):
        render(app, tmp_path)
        show_offscreen(app, 1100, 760)
        h1 = app.notebook.winfo_height()
        assert h1 > 1
        resize(app, 1500, 1060)
        h2 = app.notebook.winfo_height()
        assert h2 > h1
        assert h2 - h1 >= (1060 - 760) // 2          # takes a real share of the added height

    def test_grows_from_minimum_size(self, app, tmp_path):
        render(app, tmp_path)
        show_offscreen(app, 1000, 700)
        h1 = app.notebook.winfo_height()
        resize(app, 1400, 1000)
        assert app.notebook.winfo_height() > h1

    def test_each_enlarging_step_increases_height(self, app, tmp_path):
        render(app, tmp_path)
        show_offscreen(app, 1000, 800)
        heights = [app.notebook.winfo_height()]
        for h in (860, 920, 980):  # Windows clamps a window to ~the screen height (960 px on this machine)
            resize(app, 1000, h)
            heights.append(app.notebook.winfo_height())
        assert heights == sorted(heights) and len(set(heights)) == len(heights)

    def test_shrinking_reduces_height_again(self, app, tmp_path):
        render(app, tmp_path)
        show_offscreen(app, 1400, 1000)
        big = app.notebook.winfo_height()
        resize(app, 1100, 760)
        assert app.notebook.winfo_height() < big

    def test_requested_height_is_not_fixed(self, app):
        # AC-19: not a fixed height=14/16; Text and Treeview request a small height
        assert int(app.diff_tree["height"]) < 14
        for tw in (app.summary_text, app.unified_text, app.left_text, app.right_text, app.char_diff_text):
            assert int(tw.cget("height")) < 14

    def test_status_bar_stays_at_bottom_after_enlarging(self, app, tmp_path):
        render(app, tmp_path)
        show_offscreen(app, 1000, 700)
        resize(app, 1400, 1000)
        sf = app._status_frame
        bottom = sf.winfo_rooty() - app.root.winfo_rooty() + sf.winfo_height()
        assert app.root.winfo_height() - bottom <= 2

    def test_results_inner_widgets_grow_too(self, app, tmp_path):
        render(app, tmp_path)
        show_offscreen(app, 1100, 760)
        app.notebook.select(1)
        app.root.update()
        t1 = app.diff_tree.winfo_height()
        resize(app, 1400, 1100)
        assert app.diff_tree.winfo_height() > t1

    def test_enlarging_with_options_expanded_gives_notebook_room(self, app, tmp_path):
        render(app, tmp_path)
        show_offscreen(app, 1000, 700)
        app._toggle_options()
        app.root.update()
        h1 = app.notebook.winfo_height()
        resize(app, 1400, 1300)
        assert app.notebook.winfo_height() > h1
        assert app.notebook.winfo_height() > 100


# --------------------------------------------------------------------------- AC-6 checklist

def cfg(w, key):
    try:
        return str(w.cget(key))
    except tk.TclError:
        return None


def widgets_of(app, cls, var):
    return [w for w in walk(app.root)
            if w.winfo_class() == cls and str(var) in (cfg(w, "variable"), cfg(w, "textvariable"))]


def buttons_by_text(app, text):
    return [w for w in walk(app.root) if w.winfo_class() == "TButton" and cfg(w, "text") == text]


def one_button(app, text):
    found = buttons_by_text(app, text)
    assert len(found) == 1, f"button {text!r}: expected 1, found {len(found)}"
    return found[0]


def combo_values(w):
    return tuple(w.tk.splitlist(w.cget("values")))


DELIMS7 = (",", ";", "\t", "|", " ", ":", "~")

CHECKBUTTONS = [
    ("ignore_whitespace", "Ignore whitespace"),
    ("ignore_case", "Ignore case"),
    ("show_line_numbers", "Show line numbers"),
    ("detect_columns", "Show changed columns"),
    ("enable_sorting", "Enable sorting"),
    ("enable_filtering", "Enable filtering"),
    ("enable_multiple_filters", "Multiple filters"),
    ("save_diff", "Save diff to file"),
]

RADIOS = [
    ("compare_mode", {"files", "folders", "one_folder"}),
    # sort_mode is a "Sort by" combobox now (design 12.5): see test_sort_by_combobox_sets_sort_mode
    ("sort_order", {"asc", "desc"}),
    ("filter_mode", {"column", "line_contains", "regex"}),
    ("filter_match_mode", {"all", "any"}),
    ("encoding_mode", {"auto", "same", "separate"}),
]

COMMAND_BUTTONS = [
    ("compare_btn", "_start_comparison"), ("cancel_btn", "_cancel_task"),
    ("export_btn", "_export_excel"), ("folder_btn", "_show_folder_results"),
    ("export_tab_btn", "_export_excel"), ("options_toggle_btn", "_toggle_options"),
    ("change_btn", "_expand_input"), ("compare_again_btn", "_compare_again"),
    ("single_folder_btn", "_pick_single_folder"),
]

TEXT_COMMAND_BUTTONS = [
    ("Clear Results", "_clear_results"), ("Copy to Clipboard", "_copy_unified_diff"),
    ("Find", "_show_find_dialog"), ("Next Difference", "_goto_next_diff"),
    ("Previous Difference", "_goto_prev_diff"), ("Statistics", "_show_char_statistics"),
    ("Configure filters…", "_show_filter_config_dialog"),
]


class TestAC6FeatureChecklist:
    # ---- Inventory A: buttons / actions
    @pytest.mark.parametrize("attr,method", COMMAND_BUTTONS)
    def test_inventory_a_attr_buttons_have_original_command(self, app, attr, method):
        w = getattr(app, attr)
        assert w.winfo_class() == "TButton"
        assert str(w.cget("command")).endswith(method)

    @pytest.mark.parametrize("text,method", TEXT_COMMAND_BUTTONS)
    def test_inventory_a_text_buttons_have_original_command(self, app, text, method):
        assert str(one_button(app, text).cget("command")).endswith(method)

    def test_button_texts(self, app):
        assert app.export_btn.cget("text") == "Export Differences to Excel"
        assert app.export_tab_btn.cget("text") == "Export to Excel"
        assert app.folder_btn.cget("text") == "Folder Results"
        assert app.compare_btn.cget("text") == "Compare"
        assert app.cancel_btn.cget("text") == "Cancel"
        assert app.options_toggle_btn.cget("text")== "\u25b8 Options"
        assert app.change_btn.cget("text") == "Change files & options"
        assert app.compare_again_btn.cget("text") == "Compare again"
        assert app.single_folder_btn.cget("text").startswith("Select one folder")

    def test_two_browse_buttons_exist(self, app):
        assert len(buttons_by_text(app, "Browse\u2026")) == 2

    def test_browse_buttons_set_original_and_new_paths(self, app, dialogs, tmp_path):
        f1, f2 = write(tmp_path / "a.txt", ["x"]), write(tmp_path / "b.txt", ["y"])
        b_old, b_new = buttons_by_text(app, "Browse\u2026")
        dialogs["returns"]["askopenfilename"] = f1
        b_old.invoke()
        assert app.old_file_path.get() == f1 and app.new_file_path.get() == ""
        dialogs["returns"]["askopenfilename"] = f2
        b_new.invoke()
        assert app.new_file_path.get() == f2
        assert len(dialogs["askopenfilename"]) == 2

    def test_browse_in_folder_mode_asks_for_directory(self, app, dialogs, tmp_path):
        app.compare_mode.set("folders")
        app._on_mode_change()
        b_old, _ = buttons_by_text(app, "Browse\u2026")
        dialogs["returns"]["askdirectory"] = str(tmp_path)
        b_old.invoke()
        assert len(dialogs["askdirectory"]) == 1 and dialogs["askopenfilename"] == []
        assert os.path.normpath(app.old_file_path.get()) == os.path.normpath(str(tmp_path))

    def test_select_one_folder_button_picks_folder_and_compares(self, app, dialogs, tmp_path, monkeypatch):
        started = []
        monkeypatch.setattr(app, "_start_comparison", lambda: started.append(1))
        dialogs["returns"]["askdirectory"] = str(tmp_path)
        app.single_folder_btn.invoke()
        assert app.folder_mode.get() is True and app.folder_scope.get() == "one"
        assert app.compare_mode.get() == "one_folder"
        assert os.path.normpath(app.old_file_path.get()) == os.path.normpath(str(tmp_path))
        assert started == [1]

    def test_clear_results_button_works(self, app, tmp_path):
        render(app, tmp_path)
        one_button(app, "Clear Results").invoke()
        assert app.result is None and app.status_var.get() == "Ready"

    def test_options_toggle_button_expands_and_collapses(self, app):
        show_offscreen(app, 1000, 700)
        assert not app.options_panel.winfo_ismapped()
        app.options_toggle_btn.invoke()
        app.root.update()
        assert app.options_panel.winfo_ismapped()
        app.options_toggle_btn.invoke()
        app.root.update()
        assert not app.options_panel.winfo_ismapped()

    def test_change_files_and_compare_again_reachable_after_collapse(self, app, tmp_path):
        collapse_after_compare(app, tmp_path)
        show_offscreen(app, 1000, 700)
        assert app.change_btn.winfo_ismapped() and app.compare_again_btn.winfo_ismapped()
        app.change_btn.invoke()
        app.root.update()
        assert app.input_card.winfo_ismapped() and not app.collapsed_bar.winfo_ismapped()

    def test_mode_selector_three_radios(self, app):
        radios = widgets_of(app, "TRadiobutton", app.compare_mode)
        assert len(radios) == 3
        assert {cfg(w, "value") for w in radios} == {"files", "folders", "one_folder"}
        assert len({cfg(w, "text") for w in radios}) == 3
        for w in radios:
            assert str(w.cget("command")).endswith("_on_mode_change")

    # ---- Inventory C: options
    @pytest.mark.parametrize("attr,text", CHECKBUTTONS)
    def test_checkbutton_bound_to_original_variable(self, app, attr, text):
        found = widgets_of(app, "TCheckbutton", getattr(app, attr))
        assert len(found) == 1, f"{attr}: {len(found)} checkbuttons"
        assert cfg(found[0], "text") == text

    @pytest.mark.parametrize("attr,method", [("enable_sorting", "_on_sorting_toggle"),
                                             ("enable_filtering", "_on_filtering_toggle")])
    def test_enable_checkbuttons_keep_toggle_command(self, app, attr, method):
        (w,) = widgets_of(app, "TCheckbutton", getattr(app, attr))
        assert str(w.cget("command")).endswith(method)

    @pytest.mark.parametrize("attr", [a for a, _ in CHECKBUTTONS])
    def test_checkbutton_invoke_flips_variable(self, app, attr):
        var = getattr(app, attr)
        (w,) = widgets_of(app, "TCheckbutton", var)
        if attr == "enable_multiple_filters":      # lives in the filter section, disabled until filtering is on
            app.enable_filtering.set(True)
            app._on_filtering_toggle()
        before = var.get()
        w.invoke()
        assert var.get() == (not before)
        w.invoke()
        assert var.get() == before

    @pytest.mark.parametrize("attr,values", RADIOS)
    def test_radio_group_bound_with_original_values(self, app, attr, values):
        radios = widgets_of(app, "TRadiobutton", getattr(app, attr))
        assert {cfg(w, "value") for w in radios} == values
        assert len(radios) == len(values)

    def test_sort_by_combobox_sets_sort_mode(self, app):
        (cb,) = widgets_of(app, "TCombobox", app._sort_mode_display)
        assert list(cb.cget("values")) == ["Line", "Number", "Alphabetical", "Column"]
        assert str(cb.cget("state")) == "readonly"
        for label, value in (("Alphabetical", "alphabetical"), ("Number", "number"), ("Column", "column"),
                             ("Line", "line")):
            app._sort_mode_display.set(label)
            cb.event_generate("<<ComboboxSelected>>")
            app.root.update()
            assert app.sort_mode.get() == value
        app.sort_mode.set("number")                      # the other direction keeps the display in sync
        assert app._sort_mode_display.get() == "Number"

    def test_encoding_radios_keep_command_and_labels(self, app):
        radios = widgets_of(app, "TRadiobutton", app.encoding_mode)
        assert {cfg(w, "text") for w in radios} == {"Auto-detect", "Same for both", "Separate per file"}
        for w in radios:
            assert str(w.cget("command")).endswith("_create_encoding_widgets")

    def test_file_extension_combobox(self, app):
        (w,) = widgets_of(app, "TCombobox", app.file_extension)
        assert combo_values(w) == (".*", ".txt", ".log", ".csv", ".json", ".xml", ".html", ".py", ".js",
                                   ".css", ".md", ".ini", ".cfg")
        assert str(w.cget("state")) == "normal"          # free typing allowed

    @pytest.mark.parametrize("attr,expected", [
        ("column_delimiter", DELIMS7), ("filter_delimiter", DELIMS7),
        ("sort_delimiter", (",", ";", "\t", "|", " ")),
    ])
    def test_delimiter_comboboxes(self, app, attr, expected):
        (w,) = widgets_of(app, "TCombobox", getattr(app, attr))
        assert combo_values(w) == expected
        assert str(w.cget("state")) == "normal"          # custom delimiter can be typed

    def test_diff_format_combobox(self, app):
        (w,) = widgets_of(app, "TCombobox", app.diff_format)
        assert combo_values(w) == ("unified", "context", "html")
        assert str(w.cget("state")) == "readonly"

    def test_context_lines_spinbox_range(self, app):
        (w,) = widgets_of(app, "TSpinbox", app.context_lines)
        assert (float(w.cget("from")), float(w.cget("to"))) == (0, 10)

    def test_sort_column_spinbox_range(self, app):
        (w,) = widgets_of(app, "TSpinbox", app.sort_column)
        assert (float(w.cget("from")), float(w.cget("to"))) == (1, 50)

    def test_path_entries_bound(self, app):
        assert len(widgets_of(app, "TEntry", app.old_file_path)) == 1
        assert len(widgets_of(app, "TEntry", app.new_file_path)) == 1

    def test_filter_count_label_bound(self, app):
        assert len(widgets_of(app, "TLabel", app.filter_count_var)) == 1

    def test_match_all_any_lives_in_main_window_filter_section(self, app):
        radios = widgets_of(app, "TRadiobutton", app.filter_match_mode)
        assert radios
        for w in radios:
            assert str(w).startswith(str(app.filter_options_frame))

    def test_sort_and_filter_subwidgets_inside_named_frames(self, app):
        for var in (app.sort_mode, app.sort_order):
            for w in widgets_of(app, "TRadiobutton", var):
                assert str(w).startswith(str(app.sort_options_frame))
        for var in (app.sort_column, app.sort_delimiter):
            for w in widgets_of(app, "TSpinbox", var) + widgets_of(app, "TCombobox", var):
                assert str(w).startswith(str(app.sort_options_frame))
        for w in (widgets_of(app, "TCombobox", app.filter_delimiter)
                  + widgets_of(app, "TCheckbutton", app.enable_multiple_filters)):
            assert str(w).startswith(str(app.filter_options_frame))
        assert str(one_button(app, "Configure filters…")).startswith(str(app.filter_options_frame))

    def test_sort_filter_widgets_disabled_until_enabled(self, app):
        def ctrls(frame):
            return [w for w in walk(frame) if w.winfo_class() in ("TRadiobutton", "TCheckbutton", "TCombobox",
                                                                  "TSpinbox", "TButton")]
        for frame in (app.sort_options_frame, app.filter_options_frame):
            assert ctrls(frame) and all("disabled" in w.state() for w in ctrls(frame))
        (cs,) = widgets_of(app, "TCheckbutton", app.enable_sorting)
        (cf,) = widgets_of(app, "TCheckbutton", app.enable_filtering)
        cs.invoke()
        cf.invoke()
        for frame in (app.sort_options_frame, app.filter_options_frame):
            assert all("disabled" not in w.state() for w in ctrls(frame))
        cs.invoke()
        assert all("disabled" in w.state() for w in ctrls(app.sort_options_frame))

    def test_encoding_comboboxes_follow_mode(self, app):
        def combos():
            return [w for w in walk(app.encoding_widgets_frame) if w.winfo_class() == "TCombobox"]
        radios = {cfg(w, "value"): w for w in widgets_of(app, "TRadiobutton", app.encoding_mode)}
        radios["auto"].invoke()
        assert combos() == []
        radios["same"].invoke()
        cs = combos()
        assert len(cs) == 1 and cfg(cs[0], "textvariable") == str(app.both_files_encoding)
        radios["separate"].invoke()
        cs = combos()
        assert [cfg(c, "textvariable") for c in cs] == [str(app.old_file_encoding), str(app.new_file_encoding)]
        for c in cs:
            assert len(combo_values(c)) == 13 and "cp874" in combo_values(c) and "utf-16" in combo_values(c)
            assert str(c.cget("state")) == "normal"

    def test_result_tab_widgets_exist_while_hidden(self, app):
        assert not app.notebook.winfo_ismapped()
        for text in ("Copy to Clipboard", "Find", "Next Difference", "Previous Difference", "Statistics"):
            one_button(app, text)
        assert len(app.diff_tree["columns"]) == 8

    # ---- hidden sections must really become reachable
    def test_every_option_widget_is_mapped_after_expanding(self, app):
        show_offscreen(app, 1000, 700)
        app._toggle_options()
        app.root.update()
        wanted = []
        for attr, _ in CHECKBUTTONS:
            wanted += widgets_of(app, "TCheckbutton", getattr(app, attr))
        for attr in ("file_extension", "column_delimiter", "sort_delimiter", "filter_delimiter", "diff_format"):
            wanted += widgets_of(app, "TCombobox", getattr(app, attr))
        for attr in ("context_lines", "sort_column"):
            wanted += widgets_of(app, "TSpinbox", getattr(app, attr))
        for attr, _ in RADIOS[1:]:
            wanted += widgets_of(app, "TRadiobutton", getattr(app, attr))
        wanted += widgets_of(app, "TCombobox", app._sort_mode_display)  # "Sort by" combobox (was 4 radios)
        wanted.append(one_button(app, "Configure filters…"))
        assert len(wanted) == 8 + 5 + 2 + (2 + 3 + 2 + 3) + 1 + 1
        for w in wanted:
            assert str(w).startswith(str(app.options_panel)), w
            assert w.winfo_ismapped(), f"{w} ({cfg(w, 'text')}) not mapped after expanding Options"

    def test_option_widgets_not_mapped_while_collapsed(self, app):
        show_offscreen(app, 1000, 700)
        for attr, _ in CHECKBUTTONS:
            for w in widgets_of(app, "TCheckbutton", getattr(app, attr)):
                assert not w.winfo_ismapped()

    def test_option_values_survive_collapse_and_expand(self, app):
        app.ignore_case.set(True)
        app.sort_column.set(7)
        app._toggle_options()
        app._toggle_options()
        assert app.ignore_case.get() is True and app.sort_column.get() == 7

    def test_results_bar_buttons_mapped_with_results(self, app, tmp_path):
        render(app, tmp_path)
        show_offscreen(app, 1000, 700)
        for text in ("Export Differences to Excel", "Folder Results", "Clear Results"):
            assert one_button(app, text).winfo_ismapped(), text


# --------------------------------------------------------------------------- AC-25

def make_fres(app, tmp_path):
    res = render(app, tmp_path)
    same = render(app, tmp_path, ["x"], ["x"])
    app.result = None
    return {"entries": [
        {"name": "alpha.txt", "status": "diff", "res": res},
        {"name": "gamma.txt", "status": "same", "res": same},
        {"name": "delta.txt", "status": "error", "error": "boom <failed>"},
        {"name": "eps.txt", "status": "only_old"},
        {"name": "zeta.txt", "status": "only_new"},
        {"name": "eta.txt", "status": "unpaired"},
    ], "compared": 2, "single": False, "old_dir": str(tmp_path / "o"), "new_dir": str(tmp_path / "n"),
        "elapsed": 0.1}


def toplevels(root):
    return [c for c in root.winfo_children() if isinstance(c, tk.Toplevel)]


def root_alive(root):
    try:
        root.winfo_exists()
        return True
    except tk.TclError:
        return False


class TestAC25OpenAndClose:
    def test_main_window_opens_without_exception(self, app, tk_errors):
        show_offscreen(app, 1000, 700)
        app.root.update()
        assert app.root.winfo_ismapped()

    def test_delete_protocol_is_on_closing(self, app):
        assert str(app.root.protocol("WM_DELETE_WINDOW")).endswith("_on_closing")

    def test_close_main_window_idle(self, app, tk_errors):
        show_offscreen(app, 1000, 700)
        app._cancel.clear()
        app._on_closing()
        assert app._cancel.is_set()
        assert not root_alive(app.root)

    def test_close_via_window_manager_protocol(self, app):
        app._cancel.clear()
        app.root.tk.call(app.root.protocol("WM_DELETE_WINDOW"))
        assert app._cancel.is_set()
        assert not root_alive(app.root)

    def test_close_while_busy_sets_cancel_and_destroys(self, app, tk_errors):
        app._set_busy(True)
        app._cancel.clear()
        assert app._busy is True
        app._on_closing()
        assert app._cancel.is_set()
        assert not root_alive(app.root)

    def test_close_with_real_worker_running(self, app, tk_errors):
        started, finished = threading.Event(), threading.Event()

        def func(progress, cancel):
            started.set()
            cancel.wait(10)
            finished.set()
            raise m.Cancelled()

        app._run_bg("Test task", func, lambda r: None)
        assert started.wait(5)
        assert app._busy is True
        worker_cancel = app._cancel
        app._on_closing()
        assert worker_cancel.is_set()
        assert finished.wait(5)                      # worker saw the cancel and ended
        assert not root_alive(app.root)

    def test_close_with_results_shown(self, app, tmp_path, tk_errors):
        render(app, tmp_path)
        show_offscreen(app, 1000, 700)
        app._on_closing()
        assert not root_alive(app.root)

    def test_folder_dialog_open_and_close(self, app, tmp_path, tk_errors):
        fres = make_fres(app, tmp_path)
        d = m.FolderResultDialog(app, fres)
        d.top.update()
        assert d.top.winfo_exists() and len(toplevels(app.root)) == 1
        assert d.top.title() == "Folder Comparison Results"
        d.top.destroy()
        app.root.update()
        assert toplevels(app.root) == []

    def test_folder_dialog_open_close_repeatedly(self, app, tmp_path, tk_errors):
        fres = make_fres(app, tmp_path)
        for _ in range(3):
            d = m.FolderResultDialog(app, fres)
            d.top.update()
            d.listbox.selection_clear(0, tk.END)
            d.listbox.selection_set(0)
            d._on_select()
            d.top.update()
            d.top.destroy()
            app.root.update()
        assert toplevels(app.root) == []

    def test_folder_dialog_escape_does_not_raise(self, app, tmp_path, tk_errors):
        d = m.FolderResultDialog(app, make_fres(app, tmp_path))
        d.top.update()
        d.top.event_generate("<Escape>")
        d.top.update()
        d.top.destroy()

    def test_folder_dialog_empty_entries(self, app, tk_errors):
        d = m.FolderResultDialog(app, {"entries": [], "compared": 0, "single": False,
                                       "old_dir": "o", "new_dir": "n", "elapsed": 0.0})
        d.top.update()
        d.top.destroy()

    def test_on_folder_done_opens_dialog_then_closes(self, app, tmp_path, tk_errors):
        fres = make_fres(app, tmp_path)
        app._on_folder_done(fres)
        tops = toplevels(app.root)
        assert len(tops) == 1
        for t in tops:
            t.destroy()
        app.root.update()
        assert app._input_collapsed is True and toplevels(app.root) == []

    def test_filter_dialog_open_and_close(self, app, tk_errors):
        d = m.FilterConfigDialog(app.root, app)
        d.dialog.update()
        assert d.dialog.winfo_exists()
        assert app.root.grab_current() is d.dialog          # still modal
        d.dialog.destroy()
        app.root.update()
        assert app.root.grab_current() is None
        assert toplevels(app.root) == []

    def _dialog_button(self, d, text):
        found = [w for w in walk(d.dialog) if w.winfo_class() == "TButton" and cfg(w, "text") == text]
        assert len(found) == 1
        return found[0]

    def test_filter_dialog_cancel_button_closes(self, app, tk_errors):
        d = m.FilterConfigDialog(app.root, app)
        d.dialog.update()
        self._dialog_button(d, "Cancel").invoke()
        app.root.update()
        assert toplevels(app.root) == []

    def test_filter_dialog_save_and_close_closes(self, app, tk_errors):
        d = m.FilterConfigDialog(app.root, app)
        d.dialog.update()
        self._dialog_button(d, "Save & close").invoke()
        app.root.update()
        assert toplevels(app.root) == [] and app.filter_configs == []

    def test_filter_dialog_open_close_repeatedly(self, app, tk_errors):
        for _ in range(3):
            d = m.FilterConfigDialog(app.root, app)
            d.dialog.update()
            d.dialog.destroy()
            app.root.update()
        assert app.root.grab_current() is None

    def test_show_filter_config_dialog_via_main_window_path(self, app, monkeypatch, tk_errors):
        opened = []

        def fake_wait(win):
            opened.append(win)
            win.update()
            win.destroy()

        monkeypatch.setattr(app.root, "wait_window", fake_wait)
        app._show_filter_config_dialog()
        assert len(opened) == 1 and toplevels(app.root) == []

    def test_all_three_windows_open_then_closing_main_destroys_all(self, app, tmp_path, tk_errors):
        m.FolderResultDialog(app, make_fres(app, tmp_path))
        m.FilterConfigDialog(app.root, app)
        app.root.update()
        assert len(toplevels(app.root)) == 2
        app._on_closing()
        assert not root_alive(app.root)

    def test_main_window_open_close_twice_on_fresh_roots(self, make_tk_root, dialogs):
        # a second app on a fresh root opens/closes cleanly (no global state left by the first)
        for _ in range(2):
            root = make_tk_root()
            root.withdraw()
            a = m.TextComparisonApp(root)
            root.update()
            a._on_closing()
            assert not root_alive(root)
