"""T6: grouped Options panel, toggle button and "N active" summary.

Checked against docs/spec.md (AC-7, 8, 9, 20, 21, 27, 28) and docs/design.md sections 3.3, 4, 5.4,
not against the implementation.  Nothing here calls mainloop(); files are synthetic and live in
``tmp_path``; messagebox/filedialog are mocked by ``dialogs``.  The Compare button state and the
compare hint text belong to T7 and are deliberately not asserted here.
"""
import os
import tkinter as tk
from tkinter import ttk

import pytest

import text_compare_tool_new as m

ARROW_COLLAPSED = "\u25b8"
ARROW_EXPANDED = "\u25be"
DOT = "\u00b7"


# --------------------------------------------------------------------------- helpers

def walk(w):
    yield w
    for c in w.winfo_children():
        yield from walk(c)


def show_offscreen(app, w=1200, h=800):
    root = app.root
    root.geometry(f"{w}x{h}+-3000+-3000")
    root.deiconify()
    root.update()


def expand(app):
    app.options_toggle_btn.invoke()
    app.root.update()


def find(app, cls, pred=lambda w: True, root=None):
    return [w for w in walk(root or app.root) if isinstance(w, cls) and pred(w)]


def texts(root, cls=(ttk.Label, ttk.Button, ttk.Checkbutton, ttk.Radiobutton)):
    return [str(w.cget("text")) for w in walk(root) if isinstance(w, cls) and str(w.cget("text"))]


def combos_in(frame):
    return [w for w in walk(frame) if isinstance(w, ttk.Combobox)]


def is_disabled(w):
    return w.instate(["disabled"])


def summary(app):
    return app.options_summary_var.get()


def n_active(app):
    """N parsed from the toggle button text 'x Options . N active'."""
    return int(str(app.options_badge.cget("text")).split()[0])


def set_filters(app, rules):
    app.filter_configs = [dict(r) for r in rules]
    app._refresh_options_summary()


# --------------------------------------------------------------------------- AC-20 initial state

class TestInitialCollapsed:
    def test_options_flag_false_and_panel_not_mapped(self, app):
        show_offscreen(app)
        assert app._options_expanded is False
        assert not app.options_panel.winfo_ismapped()

    def test_no_option_widget_is_mapped_initially(self, app):
        show_offscreen(app)
        mapped = [w for w in walk(app.options_panel) if w.winfo_ismapped()]
        assert mapped == []

    def test_initial_toggle_text_and_summary(self, app):
        t = str(app.options_toggle_btn.cget("text"))
        assert t == f"{ARROW_COLLAPSED} Options"
        assert summary(app) == "All options at default"
        assert app.bar_options_var.get() == "Options: 0 active"

    def test_state_none_free_default_is_zero_active(self, app):
        n, parts = m.summarize_options(app._options_state())
        assert (n, parts) == (0, [])

    def test_only_allowlisted_widgets_mapped_in_input_card(self, app):
        """design section 4: mode selector, path rows, options_bar, hint, placeholder, status bar."""
        show_offscreen(app)
        allowed_roots = [app._paths_frame, app._old_row, app._new_row, app.options_bar, app.compare_hint_label]
        for w in walk(app.input_card):
            if w is app.input_card:
                continue
            if w.winfo_ismapped():
                assert any(w is r or str(w).startswith(str(r) + ".") for r in allowed_roots), str(w)

    def test_hidden_parts_not_mapped(self, app):
        show_offscreen(app)
        assert app.header_bar.winfo_ismapped()
        assert app.mode_frame.winfo_ismapped()
        assert app.options_toggle_btn.winfo_ismapped()
        assert app.options_summary_label.winfo_ismapped()
        assert app.compare_btn.winfo_ismapped()
        assert app._old_row.winfo_ismapped() and app._new_row.winfo_ismapped()
        assert app.results_placeholder.winfo_ismapped()
        for w in (app.options_panel, app.collapsed_bar, app.results_bar, app.notebook):
            assert not w.winfo_ismapped()

    def test_compare_button_is_right_of_toggle_and_in_options_bar(self, app):
        show_offscreen(app)
        assert app.compare_btn.master is app.options_bar
        assert app.options_toggle_btn.master is app.options_bar
        assert app.compare_btn.winfo_rootx() > app.options_toggle_btn.winfo_rootx()
        bar_right = app.options_bar.winfo_rootx() + app.options_bar.winfo_width()
        assert app.compare_btn.winfo_rootx() + app.compare_btn.winfo_width() <= bar_right + 1

    def test_compare_button_text_and_style(self, app):
        assert str(app.compare_btn.cget("text")) == "Compare"
        assert str(app.compare_btn.cget("style")) == "Accent.TButton"


# --------------------------------------------------------------------------- AC-7 / AC-28 toggle

class TestToggle:
    def test_invoke_expands_then_collapses(self, app):
        show_offscreen(app)
        app.options_toggle_btn.invoke()
        app.root.update()
        assert app._options_expanded is True
        assert app.options_panel.winfo_ismapped()
        assert str(app.options_toggle_btn.cget("text")).startswith(ARROW_EXPANDED)
        app.options_toggle_btn.invoke()
        app.root.update()
        assert app._options_expanded is False
        assert not app.options_panel.winfo_ismapped()
        assert str(app.options_toggle_btn.cget("text")).startswith(ARROW_COLLAPSED)

    def test_toggle_handler_alternates_three_times(self, app):
        show_offscreen(app)
        seen = []
        for _ in range(3):
            app._toggle_options()
            app.root.update()
            seen.append(app.options_panel.winfo_ismapped())
        assert seen == [True, False, True]

    def test_set_options_expanded_explicit(self, app):
        show_offscreen(app)
        app._set_options_expanded(True)
        app.root.update()
        assert app.options_panel.winfo_ismapped()
        app._set_options_expanded(True)  # idempotent
        app.root.update()
        assert app.options_panel.winfo_ismapped()
        app._set_options_expanded(False)
        app.root.update()
        assert not app.options_panel.winfo_ismapped()

    def test_panel_sits_below_hint_when_expanded(self, app):
        show_offscreen(app)
        expand(app)
        assert app.options_panel.winfo_rooty() >= app.compare_hint_label.winfo_rooty() + app.compare_hint_label.winfo_height() - 1
        assert app.options_panel.master is app.input_card

    def test_compare_button_stays_above_panel_when_expanded(self, app):
        show_offscreen(app)
        expand(app)
        assert app.compare_btn.winfo_ismapped()
        assert app.compare_btn.winfo_rooty() + app.compare_btn.winfo_height() <= app.options_panel.winfo_rooty() + 1

    def test_all_option_widgets_mapped_after_expand(self, app):
        show_offscreen(app)
        expand(app)
        labels = {"COMPARE", "COLUMNS", "SORT BEFORE COMPARE", "FILTER BEFORE COMPARE", "ENCODING", "OUTPUT"}
        shown = {str(w.cget("text")): w.winfo_ismapped() for w in find(app, ttk.Label, root=app.options_panel)}
        for lab in labels:
            assert shown.get(lab), lab
        for w in (app._compare_group, app.sort_options_frame, app.filter_options_frame, app.encoding_widgets_frame):
            assert w.winfo_ismapped()
        assert any(w.winfo_ismapped() for w in find(app, ttk.Spinbox, root=app.options_panel))

    def test_values_not_reset_by_collapse_expand_cycle(self, app):
        app.ignore_whitespace.set(True)
        app.ignore_case.set(True)
        app.show_line_numbers.set(False)
        app.context_lines.set(7)
        app.detect_columns.set(True)
        app.column_delimiter.set(";")
        app.enable_sorting.set(True)
        app._on_sorting_toggle()
        app.sort_mode.set("column")
        app.sort_order.set("desc")
        app.sort_column.set(4)
        app.sort_delimiter.set("|")
        app.enable_filtering.set(True)
        app._on_filtering_toggle()
        app.filter_mode.set("regex")
        app.filter_match_mode.set("any")
        app.filter_delimiter.set(";")
        app.enable_multiple_filters.set(True)
        app.encoding_mode.set("separate")
        app.old_file_encoding.set("cp874")
        app.new_file_encoding.set("cp1252")
        app.save_diff.set(True)
        app.diff_format.set("html")
        app.file_extension.set(".csv")
        set_filters(app, [{"type": "contains", "pattern": "x"}])
        before = (app._options_state(), summary(app), n_active(app), app.enable_multiple_filters.get())
        show_offscreen(app)
        for _ in range(2):
            expand(app)
            app._toggle_options()
            app.root.update()
        after = (app._options_state(), summary(app), n_active(app), app.enable_multiple_filters.get())
        assert after == before
        assert app.context_lines.get() == 7 and app.sort_column.get() == 4
        assert app.old_file_encoding.get() == "cp874" and app.new_file_encoding.get() == "cp1252"

    def test_collapsing_does_not_destroy_widgets(self, app):
        show_offscreen(app)
        n_before = len(list(walk(app.options_panel)))
        expand(app)
        app._toggle_options()
        app.root.update()
        assert len(list(walk(app.options_panel))) == n_before


# --------------------------------------------------------------------------- AC-27 always starts collapsed

class TestAlwaysStartsCollapsed:
    def test_new_instance_collapsed_after_previous_expanded(self, app, make_tk_root, dialogs, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        before = sorted(os.listdir(tmp_path))
        show_offscreen(app)
        expand(app)
        assert app._options_expanded
        root2 = make_tk_root()
        root2.withdraw()
        try:
            app2 = m.TextComparisonApp(root2)
            try:
                assert app2._options_expanded is False
                root2.geometry("1200x800+-3000+-3000")
                root2.deiconify()
                root2.update()
                assert not app2.options_panel.winfo_ismapped()
                assert str(app2.options_toggle_btn.cget("text")).startswith(ARROW_COLLAPSED)
            finally:
                try:
                    root2.after_cancel(app2._after_id)
                except Exception:
                    pass
        finally:
            root2.destroy()
        assert sorted(os.listdir(tmp_path)) == before
        assert os.getcwd() == str(tmp_path)

    def test_creating_and_toggling_writes_no_files(self, app, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        before = sorted(os.listdir(tmp_path))
        show_offscreen(app)
        for _ in range(3):
            app._toggle_options()
            app.root.update()
        assert sorted(os.listdir(tmp_path)) == before

    def test_no_open_for_write_during_construction_and_toggle(self, tk_root, dialogs, tmp_path, monkeypatch):
        import builtins
        writes = []
        real_open = builtins.open

        def spy(file, mode="r", *a, **k):
            if any(c in mode for c in "wax+"):
                writes.append(file)
            return real_open(file, mode, *a, **k)

        monkeypatch.setattr(builtins, "open", spy)
        a = m.TextComparisonApp(tk_root)
        try:
            a._toggle_options()
            a._toggle_options()
        finally:
            tk_root.after_cancel(a._after_id)
        assert writes == []


# --------------------------------------------------------------------------- AC-8 Sort / Filter sub-options

class TestSortFilterEnable:
    def _leaf_controls(self, frame):
        return [w for w in walk(frame) if isinstance(w, (ttk.Radiobutton, ttk.Checkbutton, ttk.Button,
                                                         ttk.Spinbox, ttk.Combobox))]

    def test_sort_disabled_by_default(self, app):
        ctrls = self._leaf_controls(app.sort_options_frame)
        assert ctrls and all(is_disabled(w) for w in ctrls)

    def test_filter_disabled_by_default(self, app):
        ctrls = self._leaf_controls(app.filter_options_frame)
        assert ctrls and all(is_disabled(w) for w in ctrls)

    def test_sort_checkbox_enables_and_disables(self, app):
        show_offscreen(app)
        expand(app)
        cb = [w for w in find(app, ttk.Checkbutton, root=app.options_panel)
              if str(w.cget("text")) == "Enable sorting"][0]
        cb.invoke()
        assert app.enable_sorting.get() is True
        assert all(not is_disabled(w) for w in self._leaf_controls(app.sort_options_frame))
        cb.invoke()
        assert app.enable_sorting.get() is False
        assert all(is_disabled(w) for w in self._leaf_controls(app.sort_options_frame))

    def test_filter_checkbox_enables_and_disables(self, app):
        show_offscreen(app)
        expand(app)
        cb = [w for w in find(app, ttk.Checkbutton, root=app.options_panel)
              if str(w.cget("text")) == "Enable filtering"][0]
        cb.invoke()
        assert app.enable_filtering.get() is True
        assert all(not is_disabled(w) for w in self._leaf_controls(app.filter_options_frame))
        cb.invoke()
        assert all(is_disabled(w) for w in self._leaf_controls(app.filter_options_frame))

    def test_sort_and_filter_independent(self, app):
        app.enable_sorting.set(True)
        app._on_sorting_toggle()
        assert all(not is_disabled(w) for w in self._leaf_controls(app.sort_options_frame))
        assert all(is_disabled(w) for w in self._leaf_controls(app.filter_options_frame))

    def test_labels_use_disabled_then_text_color(self, app):
        lbls = [w for w in walk(app.sort_options_frame) if isinstance(w, ttk.Label)]
        assert lbls
        assert all(str(w.cget("foreground")) == m.COLOR_DISABLED for w in lbls)
        app.enable_sorting.set(True)
        app._on_sorting_toggle()
        assert all(str(w.cget("foreground")) == m.COLOR_TEXT for w in lbls)
        app.enable_sorting.set(False)
        app._on_sorting_toggle()
        assert all(str(w.cget("foreground")) == m.COLOR_DISABLED for w in lbls)

    def test_filter_labels_follow_enable(self, app):
        lbls = [w for w in walk(app.filter_options_frame) if isinstance(w, ttk.Label)]
        assert lbls
        app.enable_filtering.set(True)
        app._on_filtering_toggle()
        assert all(str(w.cget("foreground")) == m.COLOR_TEXT for w in lbls)

    def test_sort_widgets_present(self, app):
        t = texts(app.sort_options_frame)
        for s in ("Sort by", "Column no.", "Delimiter", "Ascending", "Descending"):
            assert s in t, s
        (cb,) = [c for c in combos_in(app.sort_options_frame) if str(c.cget("textvariable")) == str(app._sort_mode_display)]
        assert list(cb.cget("values")) == ["Line", "Number", "Alphabetical", "Column"]  # were 4 radios

    def test_sort_radios_bound_to_original_variables(self, app):
        app.enable_sorting.set(True)
        app._on_sorting_toggle()
        radios = {str(w.cget("text")): w for w in find(app, ttk.Radiobutton, root=app.sort_options_frame)}
        (cb,) = [c for c in combos_in(app.sort_options_frame) if str(c.cget("textvariable")) == str(app._sort_mode_display)]
        app._sort_mode_display.set("Alphabetical")
        cb.event_generate("<<ComboboxSelected>>")
        radios["Descending"].invoke()
        assert app.sort_mode.get() == "alphabetical"
        assert app.sort_order.get() == "desc"

    def test_sort_spinbox_and_delimiter_bound(self, app):
        spin = find(app, ttk.Spinbox, root=app.sort_options_frame)[0]
        assert str(spin.cget("textvariable")) == str(app.sort_column)
        assert int(float(spin.cget("from"))) == 1 and int(float(spin.cget("to"))) == 50
        combo = [c for c in combos_in(app.sort_options_frame)
                 if str(c.cget("textvariable")) == str(app.sort_delimiter)][0]
        assert list(combo.cget("values")) == [",", ";", "\t", "|", " "]

    def test_filter_mode_multiple_and_match_widgets_still_present(self, app):
        t = texts(app.filter_options_frame)
        for s in ("Filter by:", "Column", "Contains", "Regex", "Multiple filters", "Match", "All", "Any",
                  "Delimiter", "Configure filters…"):
            assert s in t, s

    def test_multiple_filters_bound(self, app):
        cb = [w for w in find(app, ttk.Checkbutton, root=app.filter_options_frame)
              if str(w.cget("text")) == "Multiple filters"][0]
        assert str(cb.cget("variable")) == str(app.enable_multiple_filters)

    def test_filter_by_radios_bound_to_filter_mode(self, app):
        app.enable_filtering.set(True)
        app._on_filtering_toggle()
        radios = {str(w.cget("text")): w for w in find(app, ttk.Radiobutton, root=app.filter_options_frame)}
        radios["Regex"].invoke()
        assert app.filter_mode.get() == "regex"
        radios["Contains"].invoke()
        assert app.filter_mode.get() == "line_contains"
        radios["Column"].invoke()
        assert app.filter_mode.get() == "column"

    def test_match_all_any_in_main_panel_bound_to_filter_match_mode(self, app):
        app.enable_filtering.set(True)
        app._on_filtering_toggle()
        radios = {str(w.cget("text")): w for w in find(app, ttk.Radiobutton, root=app.filter_options_frame)}
        radios["Any"].invoke()
        assert app.filter_match_mode.get() == "any"
        radios["All"].invoke()
        assert app.filter_match_mode.get() == "all"

    def test_match_not_in_filter_config_dialog(self, app):
        dlg = m.FilterConfigDialog(app.root, app)
        try:
            t = texts(dlg.dialog)
            assert "Match" not in t
            assert "Any" not in t
        finally:
            dlg.dialog.destroy()


# --------------------------------------------------------------------------- AC-9 encoding

class TestEncoding:
    def _enc_radios(self, app):
        return {str(w.cget("text")): w for w in find(app, ttk.Radiobutton, root=app.options_panel)
                if str(w.cget("text")) in ("Auto-detect", "Same for both", "Separate per file")}

    def test_three_mode_radios_exist(self, app):
        assert set(self._enc_radios(app)) == {"Auto-detect", "Same for both", "Separate per file"}

    def test_auto_has_zero_comboboxes(self, app):
        assert len(combos_in(app.encoding_widgets_frame)) == 0

    def test_same_has_one_combobox_bound_to_both(self, app):
        self._enc_radios(app)["Same for both"].invoke()
        assert app.encoding_mode.get() == "same"
        cbs = combos_in(app.encoding_widgets_frame)
        assert len(cbs) == 1
        assert str(cbs[0].cget("textvariable")) == str(app.both_files_encoding)

    def test_separate_has_two_comboboxes_bound_to_old_new(self, app):
        self._enc_radios(app)["Separate per file"].invoke()
        assert app.encoding_mode.get() == "separate"
        cbs = combos_in(app.encoding_widgets_frame)
        assert [str(c.cget("textvariable")) for c in cbs] == [str(app.old_file_encoding), str(app.new_file_encoding)]

    def test_cycle_back_to_auto(self, app):
        r = self._enc_radios(app)
        r["Separate per file"].invoke()
        r["Auto-detect"].invoke()
        assert len(combos_in(app.encoding_widgets_frame)) == 0
        r["Same for both"].invoke()
        assert len(combos_in(app.encoding_widgets_frame)) == 1

    def test_encoding_list_has_13_entries(self, app):
        self._enc_radios(app)["Same for both"].invoke()
        vals = list(combos_in(app.encoding_widgets_frame)[0].cget("values"))
        assert len(vals) == 13
        for e in ("utf-8", "utf-8-sig", "cp874", "tis-620", "latin-1", "cp1252", "utf-16", "utf-32"):
            assert e in vals

    def test_encoding_labels_have_no_emoji(self, app):
        for mode in ("auto", "same", "separate"):
            app.encoding_mode.set(mode)
            app._create_encoding_widgets()
            for t in texts(app.encoding_widgets_frame):
                assert all(ord(c) < 0x2600 for c in t), t

    def test_encoding_combobox_value_not_reset_when_switching(self, app):
        app.both_files_encoding.set("cp874")
        app.old_file_encoding.set("cp1252")
        r = self._enc_radios(app)
        r["Same for both"].invoke()
        r["Separate per file"].invoke()
        r["Same for both"].invoke()
        assert app.both_files_encoding.get() == "cp874"
        assert app.old_file_encoding.get() == "cp1252"


# --------------------------------------------------------------------------- AC-21 N + summary

class TestSummaryCounts:
    def test_default_is_zero_and_default_text(self, app):
        assert n_active(app) == 0
        assert summary(app) == "All options at default"

    @pytest.mark.parametrize("setter,expected_part", [
        (lambda a: a.ignore_whitespace.set(True), "Ignore whitespace"),
        (lambda a: a.ignore_case.set(True), "Ignore case"),
        (lambda a: a.context_lines.set(5), "Context lines: 5"),
        (lambda a: a.show_line_numbers.set(False), "Line numbers hidden"),
        (lambda a: a.detect_columns.set(False), "Changed columns: off"),
        (lambda a: a.column_delimiter.set(";"), "Changed columns (;)"),
        (lambda a: a.column_delimiter.set("\t"), "Changed columns (tab)"),
        (lambda a: a.encoding_mode.set("same"), "Encoding: utf-8"),
        (lambda a: a.save_diff.set(True), "Save diff (unified)"),
        (lambda a: a.file_extension.set(".txt"), "Extension: .txt"),
    ])
    def test_single_change_gives_n1_and_part(self, app, setter, expected_part):
        setter(app)
        assert n_active(app) == 1
        assert summary(app) == expected_part
        assert app.bar_options_var.get() == "Options: 1 active"

    def test_each_group_updates_without_manual_refresh(self, app):
        app.ignore_whitespace.set(True)
        assert n_active(app) == 1
        app.ignore_case.set(True)
        assert n_active(app) == 2
        app.context_lines.set(0)
        assert n_active(app) == 3
        assert summary(app) == "Ignore whitespace \u00b7 Ignore case \u00b7 Context lines: 0"

    def test_restoring_defaults_returns_to_zero(self, app):
        app.ignore_whitespace.set(True)
        app.ignore_case.set(True)
        app.context_lines.set(9)
        app.show_line_numbers.set(False)
        app.detect_columns.set(False)
        app.enable_sorting.set(True)
        app.enable_filtering.set(True)
        app.encoding_mode.set("separate")
        app.save_diff.set(True)
        app.file_extension.set(".log")
        assert n_active(app) == 10
        app.ignore_whitespace.set(False)
        app.ignore_case.set(False)
        app.context_lines.set(3)
        app.show_line_numbers.set(True)
        app.detect_columns.set(True)
        app.enable_sorting.set(False)
        app.enable_filtering.set(False)
        app.encoding_mode.set("auto")
        app.save_diff.set(False)
        app.file_extension.set(".*")
        assert n_active(app) == 0
        assert summary(app) == "All options at default"
        assert app.bar_options_var.get() == "Options: 0 active"

    def test_sort_number_desc_example(self, app):
        app.enable_sorting.set(True)
        app.sort_mode.set("number")
        app.sort_order.set("desc")
        assert n_active(app) == 1
        assert summary(app) == "Sort: number desc"
        app.sort_mode.set("column")
        app.sort_column.set(3)
        app.sort_delimiter.set("|")
        assert summary(app) == "Sort: column desc, column 3 (|)"

    def test_sub_options_do_not_count_when_enable_off(self, app):
        app.sort_mode.set("number")
        app.sort_order.set("desc")
        app.filter_match_mode.set("any")
        app.filter_delimiter.set(";")
        app.filter_mode.set("regex")
        app.enable_multiple_filters.set(True)
        assert n_active(app) == 0
        assert summary(app) == "All options at default"

    def test_filter_mode_and_multiple_do_not_count_when_enabled(self, app):
        app.enable_filtering.set(True)
        app.filter_mode.set("regex")
        app.enable_multiple_filters.set(True)
        assert n_active(app) == 1
        assert summary(app) == "Filter: 0 rules"

    def test_folder_mode_not_counted(self, app):
        app.compare_mode.set("folders")
        app._on_mode_change()
        assert n_active(app) == 0
        app.compare_mode.set("one_folder")
        app._on_mode_change()
        assert n_active(app) == 0

    def test_switching_between_all_encoding_modes(self, app):
        app.encoding_mode.set("same")
        app.both_files_encoding.set("cp874")
        assert summary(app) == "Encoding: cp874"
        app.encoding_mode.set("separate")
        app.old_file_encoding.set("cp874")
        app.new_file_encoding.set("cp1252")
        assert summary(app) == "Encoding: cp874 / cp1252"
        app.encoding_mode.set("auto")
        assert n_active(app) == 0

    def test_extension_whitespace_only_difference_is_default(self, app):
        app.file_extension.set(" .* ")
        assert n_active(app) == 0

    def test_toggle_text_arrow_follows_state_with_count(self, app):
        app.ignore_case.set(True)
        assert str(app.options_toggle_btn.cget("text")) == f"{ARROW_COLLAPSED} Options"
        app._toggle_options()
        assert str(app.options_toggle_btn.cget("text")) == f"{ARROW_EXPANDED} Options"
        app.ignore_case.set(False)
        assert str(app.options_toggle_btn.cget("text")) == f"{ARROW_EXPANDED} Options"

    def test_widget_click_updates_summary_when_expanded(self, app):
        show_offscreen(app)
        expand(app)
        cb = [w for w in find(app, ttk.Checkbutton, root=app.options_panel)
              if str(w.cget("text")) == "Ignore whitespace"][0]
        cb.invoke()
        assert app.ignore_whitespace.get() is True
        assert n_active(app) == 1 and summary(app) == "Ignore whitespace"
        cb.invoke()
        assert n_active(app) == 0

    def test_summary_matches_summarize_options_of_current_variables(self, app):
        app.ignore_whitespace.set(True)
        app.enable_sorting.set(True)
        app.sort_mode.set("alphabetical")
        app.save_diff.set(True)
        app.diff_format.set("html")
        n, parts = m.summarize_options(app._options_state())
        assert n_active(app) == n == 3
        assert summary(app) == " \u00b7 ".join(parts)
        assert "Save diff (html)" in parts

    def test_options_state_has_design_keys(self, app):
        st = app._options_state()
        for k in ("ext", "show_nums", "save_diff", "diff_format", "ignore_ws", "ignore_case", "context",
                  "sort_on", "filter_on", "filters", "enc_mode", "col_delim"):
            assert k in st, k
        assert st["ext"] == ".*" and st["show_nums"] is True and st["save_diff"] is False
        assert st["diff_format"] == "unified"


class TestFilterRulesSummary:
    def test_two_rules_via_direct_assignment_and_refresh(self, app):
        app.enable_filtering.set(True)
        set_filters(app, [{"type": "a"}, {"type": "b"}])
        assert summary(app) == "Filter: 2 rules"
        assert n_active(app) == 1
        assert app.filter_count_var.get() == "2 rule(s) configured"

    def test_one_rule_singular(self, app):
        app.enable_filtering.set(True)
        set_filters(app, [{"type": "a"}])
        assert summary(app) == "Filter: 1 rule"

    def test_match_any_and_delimiter_suffix(self, app):
        app.enable_filtering.set(True)
        app.filter_match_mode.set("any")
        app.filter_delimiter.set("|")
        set_filters(app, [{"type": "a"}, {"type": "b"}])
        assert summary(app) == "Filter: 2 rules, match any, delimiter |"

    def test_rules_ignored_when_filter_disabled(self, app):
        set_filters(app, [{"type": "a"}, {"type": "b"}])
        assert n_active(app) == 0
        assert app.filter_count_var.get() == "2 rule(s) configured"

    def test_filter_count_label_widget_bound(self, app):
        lbl = [w for w in find(app, ttk.Label, root=app.filter_options_frame)
               if str(w.cget("textvariable")) == str(app.filter_count_var)]
        assert len(lbl) == 1
        assert app.filter_count_var.get() == "0 rule(s) configured"

    def test_two_rules_through_real_dialog_path(self, app, monkeypatch):
        """_show_filter_config_dialog -> dialog fills filter_configs -> save_and_close -> summary refreshes on its own."""
        app.enable_filtering.set(True)
        assert summary(app) == "Filter: 0 rules"
        rules = [
            dict(type="column", column_pattern="1", condition="equals", value="A", case_sensitive=False),
            dict(type="column", column_pattern="2", condition="equals", value="B", case_sensitive=False),
        ]
        captured = {}
        real_dialog_cls = m.FilterConfigDialog

        def fake_wait_window(win):
            # find the dialog the app just created
            dlg = captured["dlg"]
            dlg.filter_configs = [dict(r) for r in rules]
            dlg.save_and_close()

        class Spy(real_dialog_cls):
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                captured["dlg"] = self

        monkeypatch.setattr(m, "FilterConfigDialog", Spy)
        monkeypatch.setattr(app.root, "wait_window", fake_wait_window)
        app._show_filter_config_dialog()
        assert len(app.filter_configs) == 2
        assert summary(app) == "Filter: 2 rules"
        assert n_active(app) == 1
        assert app.filter_count_var.get() == "2 rule(s) configured"

    def test_dialog_path_back_to_zero_rules(self, app, monkeypatch):
        app.enable_filtering.set(True)
        set_filters(app, [dict(type="column", column_pattern="1", condition="equals", value=v, case_sensitive=False)
                          for v in ("A", "B")])
        captured = {}
        real = m.FilterConfigDialog

        class Spy(real):
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                captured["dlg"] = self

        def fake_wait_window(win):
            captured["dlg"].filter_configs = []
            captured["dlg"].save_and_close()

        monkeypatch.setattr(m, "FilterConfigDialog", Spy)
        monkeypatch.setattr(app.root, "wait_window", fake_wait_window)
        app._show_filter_config_dialog()
        assert summary(app) == "Filter: 0 rules"
        app.enable_filtering.set(False)
        assert n_active(app) == 0 and summary(app) == "All options at default"

    def test_configure_filters_button_calls_dialog_handler(self, app, monkeypatch):
        called = []

        def fake_wait_window(win):  # never block the test on a modal dialog
            called.append(win)
            win.destroy()

        monkeypatch.setattr(app.root, "wait_window", fake_wait_window)
        btn = [w for w in find(app, ttk.Button, root=app.filter_options_frame)
               if str(w.cget("text")) == "Configure filters…"][0]
        app.enable_filtering.set(True)
        app._on_filtering_toggle()
        btn.invoke()
        assert len(called) == 1  # button opens the FilterConfigDialog


# --------------------------------------------------------------------------- empty spinbox

class TestSpinboxEmpty:
    def test_empty_context_spinbox_no_exception_and_summary_kept(self, app):
        errors = []
        app.root.report_callback_exception = lambda *a: errors.append(a)
        app.context_lines.set(5)
        assert summary(app) == "Context lines: 5"
        before_text = str(app.options_toggle_btn.cget("text"))
        app.root.setvar(str(app.context_lines), "")
        app.root.update()
        assert errors == []
        assert app._options_state() is None
        assert summary(app) == "Context lines: 5"
        assert str(app.options_toggle_btn.cget("text")) == before_text

    def test_empty_sort_column_spinbox_keeps_summary(self, app):
        errors = []
        app.root.report_callback_exception = lambda *a: errors.append(a)
        app.enable_sorting.set(True)
        app.sort_mode.set("column")
        before = summary(app)
        app.root.setvar(str(app.sort_column), "")
        app.root.update()
        assert errors == []
        assert app._options_state() is None
        assert summary(app) == before

    def test_recovers_after_valid_value_typed(self, app):
        app.root.report_callback_exception = lambda *a: None
        app.root.setvar(str(app.context_lines), "")
        app.root.setvar(str(app.context_lines), "6")
        app.root.update()
        assert summary(app) == "Context lines: 6"
        assert n_active(app) == 1

    def test_refresh_called_directly_with_empty_spinbox_is_safe(self, app):
        app.root.report_callback_exception = lambda *a: None
        app.root.setvar(str(app.context_lines), "")
        app._refresh_options_summary()  # must not raise
        assert app.filter_count_var.get() == "0 rule(s) configured"


# --------------------------------------------------------------------------- File extension in the panel

class TestFileExtension:
    def test_extension_combobox_in_compare_group_bound(self, app):
        cbs = [c for c in combos_in(app._compare_group) if str(c.cget("textvariable")) == str(app.file_extension)]
        assert len(cbs) == 1
        vals = list(cbs[0].cget("values"))
        assert vals[0] == ".*" and ".txt" in vals and ".csv" in vals
        assert any("(Use .* for all files)" == t for t in texts(app._compare_group))

    def test_extension_label_present(self, app):
        assert "File extension:" in texts(app._compare_group)

    def test_extension_set_through_widget_filters_folder_mode(self, app, tmp_path, dialogs, monkeypatch):
        old = tmp_path / "o"
        new = tmp_path / "n"
        old.mkdir()
        new.mkdir()
        for d, extra in ((old, "1"), (new, "2")):
            (d / "a.txt").write_text("x\n" + extra + "\n")
            (d / "b.csv").write_text("x\n" + extra + "\n")
        app.compare_mode.set("folders")
        app._on_mode_change()
        app.old_file_path.set(str(old))
        app.new_file_path.set(str(new))
        cb = [c for c in combos_in(app._compare_group) if str(c.cget("textvariable")) == str(app.file_extension)][0]
        cb.set(".txt")
        cb.event_generate("<<ComboboxSelected>>")
        app.file_extension.set(cb.get())
        assert n_active(app) == 1 and summary(app) == "Extension: .txt"
        captured = {}
        monkeypatch.setattr(app, "_run_bg", lambda name, fn, done: captured.update(fn=fn))
        app._start_comparison()
        assert "fn" in captured, dialogs["showerror"]
        res = captured["fn"](lambda *a, **k: None, __import__("threading").Event())
        names = sorted(e["name"] for e in res["entries"])
        assert names == ["a.txt"]

    def test_default_extension_includes_all(self, app, tmp_path, dialogs, monkeypatch):
        old = tmp_path / "o"
        new = tmp_path / "n"
        old.mkdir()
        new.mkdir()
        for d, extra in ((old, "1"), (new, "2")):
            (d / "a.txt").write_text("x\n" + extra + "\n")
            (d / "b.csv").write_text("x\n" + extra + "\n")
        app.compare_mode.set("folders")
        app._on_mode_change()
        app.old_file_path.set(str(old))
        app.new_file_path.set(str(new))
        captured = {}
        monkeypatch.setattr(app, "_run_bg", lambda name, fn, done: captured.update(fn=fn))
        app._start_comparison()
        res = captured["fn"](lambda *a, **k: None, __import__("threading").Event())
        assert sorted(e["name"] for e in res["entries"]) == ["a.txt", "b.csv"]


# --------------------------------------------------------------------------- remaining widgets

class TestWidgetsAndBindings:
    def test_compare_group_checkbuttons_bound(self, app):
        bound = {str(w.cget("text")): str(w.cget("variable"))
                 for w in find(app, ttk.Checkbutton, root=app._compare_group)}
        assert bound["Ignore whitespace"] == str(app.ignore_whitespace)
        assert bound["Ignore case"] == str(app.ignore_case)
        assert bound["Show line numbers"] == str(app.show_line_numbers)
        assert bound["Show changed columns"] == str(app.detect_columns)

    def test_context_spinbox_range_and_variable(self, app):
        sp = find(app, ttk.Spinbox, root=app._compare_group)[0]
        assert str(sp.cget("textvariable")) == str(app.context_lines)
        assert int(float(sp.cget("from"))) == 0 and int(float(sp.cget("to"))) == 10

    def test_column_delimiter_combobox_bound(self, app):
        cbs = [c for c in combos_in(app._compare_group) if str(c.cget("textvariable")) == str(app.column_delimiter)]
        assert len(cbs) == 1
        assert list(cbs[0].cget("values")) == [",", ";", "\t", "|", " ", ":", "~"]

    def test_output_group_widgets(self, app):
        t = texts(app.options_panel)
        assert "OUTPUT" in t and "Save diff to file" in t and "Diff format:" not in t  # label removed (design)
        fmt = [c for c in combos_in(app.options_panel) if str(c.cget("textvariable")) == str(app.diff_format)]
        assert len(fmt) == 1
        assert list(fmt[0].cget("values")) == ["unified", "context", "html"]
        assert str(fmt[0].cget("state")) == "readonly"
        sd = [w for w in find(app, ttk.Checkbutton, root=app.options_panel) if str(w.cget("text")) == "Save diff to file"][0]
        assert str(sd.cget("variable")) == str(app.save_diff)

    def test_section_headings_present_and_ordered_in_columns(self, app):
        show_offscreen(app)
        expand(app)
        pos = {str(w.cget("text")): w.winfo_rootx()
               for w in find(app, ttk.Label, root=app.options_panel)
               if str(w.cget("text")) in ("COMPARE", "SORT BEFORE COMPARE", "FILTER BEFORE COMPARE")}
        assert set(pos) == {"COMPARE", "SORT BEFORE COMPARE", "FILTER BEFORE COMPARE"}
        assert pos["COMPARE"] < pos["SORT BEFORE COMPARE"] < pos["FILTER BEFORE COMPARE"]

    def test_encoding_and_output_row_below_three_columns(self, app):
        show_offscreen(app)
        expand(app)
        lab = {str(w.cget("text")): w for w in find(app, ttk.Label, root=app.options_panel)}
        top = max(lab[k].winfo_rooty() for k in ("COMPARE", "SORT BEFORE COMPARE", "FILTER BEFORE COMPARE"))
        assert lab["ENCODING"].winfo_rooty() > top
        assert lab["OUTPUT"].winfo_rooty() > top

    def test_no_emoji_in_options_labels(self, app):
        for t in texts(app.options_panel) + [str(app.options_toggle_btn.cget("text"))]:
            for c in t:
                o = ord(c)
                assert not (o >= 0x1F000 or 0x2700 <= o <= 0x27BF or 0x2B00 <= o <= 0x2BFF), (t, hex(o))

    def test_no_arial_fonts_in_panel(self, app):
        for w in walk(app.options_panel):
            try:
                f = str(w.cget("font"))
            except tk.TclError:
                continue
            assert "Arial" not in f

    def test_no_hardcoded_literal_colors_in_panel_labels(self, app):
        # section labels must use the shared style (not a literal font tuple)
        for w in find(app, ttk.Label, root=app.options_panel):
            if str(w.cget("text")) in ("COMPARE", "COLUMNS", "ENCODING", "OUTPUT"):
                assert str(w.cget("style")) == "Section.TLabel"

    def test_original_attribute_names_kept(self, app):
        for a in ("sort_options_frame", "filter_options_frame", "encoding_widgets_frame", "filter_count_var",
                  "options_panel", "options_bar", "options_toggle_btn", "options_summary_var",
                  "options_summary_label", "compare_hint_var", "compare_hint_label", "compare_btn"):
            assert hasattr(app, a), a


# --------------------------------------------------------------------------- bottom rule (was a Separator)

def _bottom_row(app):
    """The Encoding/Output row: an OptBottom.TFrame whose top border replaces the old ttk.Separator."""
    rows = [w for w in walk(app.options_panel) if isinstance(w, ttk.Frame) and str(w.cget("style")) == "OptBottom.TFrame"]
    assert len(rows) == 1
    return rows[0]


class TestSeparator:
    def test_no_ttk_separator_any_more(self, app):
        expand(app)
        assert find(app, ttk.Separator, root=app.options_panel) == []

    def test_bottom_row_does_not_overlap_columns(self, app):
        show_offscreen(app, 1200, 900)
        expand(app)
        row = _bottom_row(app)
        lab = {str(w.cget("text")): w for w in find(app, ttk.Label, root=app.options_panel)}
        row_top = row.winfo_rooty()
        assert lab["ENCODING"].winfo_rooty() >= row_top
        assert lab["OUTPUT"].winfo_rooty() >= row_top
        for k in ("COMPARE", "SORT BEFORE COMPARE", "FILTER BEFORE COMPARE"):
            col_group = lab[k].master
            assert col_group.winfo_rooty() + col_group.winfo_height() <= row_top + 1

    def test_bottom_row_spans_panel_width_and_is_mapped(self, app):
        show_offscreen(app, 1200, 900)
        expand(app)
        row = _bottom_row(app)
        assert row.winfo_ismapped()
        assert row.winfo_height() >= 1
        assert abs(row.winfo_width() - (app.options_panel.winfo_width() - 2 * round(app._px(1)))) <= 2

    def test_bottom_row_children_stay_inside_it(self, app):
        show_offscreen(app, 1200, 900)
        expand(app)
        row = _bottom_row(app)
        top, bot = row.winfo_rooty(), row.winfo_rooty() + row.winfo_height()
        for w in walk(row):
            if w is row or not w.winfo_ismapped():
                continue
            assert w.winfo_rooty() >= top and w.winfo_rooty() + w.winfo_height() <= bot + 1, f"{w} leaves the row"



# --------------------------------------------------------------------------- AC-18 / AC-19 geometry

class TestGeometry:
    def _window(self, app, w, h):
        app.root.geometry(f"{w}x{h}+-3000+-3000")
        app.root.deiconify()
        app.root.update()
        app.root.update_idletasks()

    def _inside(self, app, widget):
        root_bottom = app.root.winfo_rooty() + app.root.winfo_height()
        return widget.winfo_ismapped() and widget.winfo_rooty() + widget.winfo_height() <= root_bottom + 1

    @pytest.mark.parametrize("size", [(1000, 700), (1161, 652)])
    @pytest.mark.parametrize("expanded", [False, True])
    def test_compare_cancel_status_inside_window(self, app, size, expanded):
        self._window(app, *size)
        if expanded:
            expand(app)
            app.root.update()
        assert self._inside(app, app.compare_btn)
        assert self._inside(app, app._status_frame)

    def test_notebook_has_room_when_collapsed_at_1000x700(self, app, tmp_path):
        old = tmp_path / "o.txt"
        new = tmp_path / "n.txt"
        old.write_text("a\nb\nc\n")
        new.write_text("a\nB\nc\n")
        import threading
        app.old_file_path.set(str(old))
        app.new_file_path.set(str(new))
        res = m.compare_files(app._snapshot_options(), threading.Event())
        app.result = res
        app._render_results(res)
        self._window(app, 1000, 700)
        assert app.notebook.winfo_ismapped()
        collapsed_h = app.notebook.winfo_height()
        assert collapsed_h >= 200  # usable when Options is collapsed (AC-18/19)
        expand(app)
        assert app._status_frame.winfo_ismapped()
        assert app.notebook.winfo_height() < collapsed_h  # panel takes space from the results, not the other way
        assert self._inside(app, app.compare_btn)

    def test_input_card_not_clipped_horizontally_when_expanded(self, app):
        self._window(app, 1000, 700)
        expand(app)
        right_edge = app.root.winfo_rootx() + app.root.winfo_width()
        for w in walk(app.options_panel):
            if w.winfo_ismapped() and isinstance(w, (ttk.Checkbutton, ttk.Radiobutton, ttk.Button, ttk.Combobox)):
                assert w.winfo_rootx() + w.winfo_width() <= right_edge + 1, str(w)
