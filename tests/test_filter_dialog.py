"""T10: FilterConfigDialog grid form (AC-11, AC-24, AC-8, AC-23).

Behaviour/structure only (no font tuples).  No mainloop; messagebox mocked via ``dialogs``.
"""
import re
import tkinter as tk
from tkinter import ttk

import pytest

import text_compare_tool_new as m

EMOJI = re.compile("[\U0001F000-\U0001FFFF\u2600-\u27BF\u2B00-\u2BFF]")

LABELS = {
    "column": ("Column no. or regex", "Value"),
    "line_contains": ("Column / pattern (not used)", "Value"),
    "regex": ("Regex pattern", "Value (not used)"),
}


def walk(w):
    yield w
    for c in w.winfo_children():
        yield from walk(c)


@pytest.fixture
def fd(app):
    d = m.FilterConfigDialog(app.root, app)
    try:
        yield d
    finally:
        try:
            d.dialog.destroy()
        except tk.TclError:
            pass


def fill(d, type_="column", pattern="", cond="equals", value="", cs=False):
    d.filter_type_var.set(type_)
    d.column_pattern_var.set(pattern)
    d.condition_var.set(cond)
    d.filter_value_var.set(value)
    d.case_sensitive_var.set(cs)


def select(d, i):
    d.filter_tree.selection_set(d.filter_tree.get_children()[i])
    d.on_filter_select(None)


def state(b):
    return str(b.cget("state"))


def both_disabled(d):
    return state(d.update_btn) == "disabled" and state(d.delete_btn) == "disabled"


def both_enabled(d):
    return state(d.update_btn) == "normal" and state(d.delete_btn) == "normal"


class TestButtons:
    def test_initial(self, fd):
        assert both_disabled(fd)
        assert state(fd.add_btn) == "normal"

    def test_enabled_after_treeview_select_event(self, app, fd):
        fill(fd, "column", "1", "equals", "a")
        fd.add_filter()
        fd.dialog.update()
        fd.filter_tree.selection_set(fd.filter_tree.get_children()[0])
        fd.dialog.update()  # let <<TreeviewSelect>> fire for real
        assert both_enabled(fd)
        assert state(fd.add_btn) == "normal"

    def test_disabled_after_add(self, fd):
        fill(fd, "column", "1", "equals", "a")
        fd.add_filter()
        select(fd, 0)
        assert both_enabled(fd)
        fill(fd, "column", "2", "equals", "b")
        fd.add_filter()
        assert both_disabled(fd)

    def test_disabled_after_update(self, fd):
        fill(fd, "column", "1", "equals", "a")
        fd.add_filter()
        select(fd, 0)
        fd.column_pattern_var.set("3")
        fd.update_filter()
        assert both_disabled(fd)
        assert fd.filter_configs[0]["column_pattern"] == "3"

    def test_disabled_after_delete(self, fd):
        fill(fd, "column", "1", "equals", "a")
        fd.add_filter()
        select(fd, 0)
        fd.delete_filter()
        assert both_disabled(fd)
        assert fd.filter_configs == []

    def test_failed_update_keeps_enabled(self, fd, dialogs):
        fill(fd, "column", "1", "equals", "a")
        fd.add_filter()
        select(fd, 0)
        fd.filter_value_var.set("")  # invalid
        fd.update_filter()
        assert dialogs["showwarning"][-1][0][0] == "Invalid Filter"
        assert both_enabled(fd)

    def test_no_selection_warnings(self, fd, dialogs):
        fd.update_filter()
        assert dialogs["showwarning"][-1][0][0] == "No Selection"
        fd.delete_filter()
        assert len(dialogs["showwarning"]) == 2
        assert all(c[0][0] == "No Selection" for c in dialogs["showwarning"])


class TestLabels:
    @pytest.mark.parametrize("t", list(LABELS))
    def test_labels_per_type(self, fd, t):
        other = "regex" if t != "regex" else "column"
        fd.filter_type_var.set(other)
        fd.filter_type_var.set(t)
        assert str(fd.pattern_label.cget("text")) == LABELS[t][0]
        assert str(fd.value_label.cget("text")) == LABELS[t][1]

    @pytest.mark.parametrize("t", list(LABELS))
    def test_initial_type_from_filter_mode(self, app, t):
        app.filter_mode.set(t)
        d = m.FilterConfigDialog(app.root, app)
        try:
            assert d.filter_type_var.get() == t
            assert str(d.pattern_label.cget("text")) == LABELS[t][0]
            assert str(d.value_label.cget("text")) == LABELS[t][1]
        finally:
            d.dialog.destroy()

    def test_selecting_row_of_other_type_updates_labels(self, fd):
        fill(fd, "regex", "^a", "contains", "")
        fd.add_filter()
        fill(fd, "line_contains", "", "contains", "x")
        fd.add_filter()
        fill(fd, "column", "2", "equals", "y")
        fd.add_filter()
        for i, t in enumerate(("regex", "line_contains", "column", "regex")):
            select(fd, i % 3)
            t = ("regex", "line_contains", "column")[i % 3]
            assert fd.filter_type_var.get() == t
            assert str(fd.pattern_label.cget("text")) == LABELS[t][0]
            assert str(fd.value_label.cget("text")) == LABELS[t][1]

    def test_clear_inputs_resets_labels_to_column(self, fd):
        fd.filter_type_var.set("regex")
        fd.clear_inputs()
        assert str(fd.pattern_label.cget("text")) == LABELS["column"][0]


class TestStructure:
    def test_resizable_and_grab(self, fd):
        assert fd.dialog.resizable() == (True, True)
        assert fd.dialog.grab_current() is not None
        assert str(fd.dialog.grab_current()) == str(fd.dialog)

    def test_minsize(self, fd):
        assert tuple(fd.dialog.minsize()) == (640, 480)

    def test_title_and_header(self, fd):
        assert fd.dialog.title() == "Filter Configuration"
        texts = [str(w.cget("text")) for w in walk(fd.dialog) if isinstance(w, ttk.Label)]
        assert "Configure filters" in texts  # header text (C2); the window title stays "Filter Configuration"

    def test_expected_widgets(self, fd):
        labels = [str(w.cget("text")) for w in walk(fd.dialog) if isinstance(w, ttk.Label)]
        assert "Current filters" in labels and "Edit selected filter" in labels  # replace the old LabelFrames
        radios = [str(w.cget("text")) for w in walk(fd.dialog) if isinstance(w, ttk.Radiobutton)]
        assert radios == ["Column", "Line contains", "Regex"]
        buttons = [str(w.cget("text")) for w in walk(fd.dialog) if isinstance(w, ttk.Button)]
        for b in ("Add as new", "Update", "Delete", "Cancel", "Save & close"):
            assert b in buttons
        assert isinstance(fd.filter_tree, ttk.Treeview)

    def test_condition_combobox(self, fd):
        cbs = [w for w in walk(fd.dialog) if isinstance(w, ttk.Combobox)]
        assert len(cbs) == 1
        cb = cbs[0]
        assert len(cb.cget("values")) == 8
        assert str(cb.cget("state")) == "readonly"
        assert str(cb.cget("textvariable")) == str(fd.condition_var)

    def test_no_match_all_any(self, fd):
        for w in walk(fd.dialog):
            for opt in ("text",):
                try:
                    t = str(w.cget(opt))
                except tk.TclError:
                    continue
                assert "match all" not in t.lower() and "match any" not in t.lower()
                assert "match_all" not in t.lower()

    def test_no_arial_no_emoji(self, fd):
        for w in walk(fd.dialog):
            try:
                f = str(w.cget("font"))
                assert "arial" not in f.lower(), (w, f)
            except tk.TclError:
                pass
            try:
                t = str(w.cget("text"))
                assert not EMOJI.search(t), (w, t)
            except tk.TclError:
                pass
        for v in (fd.filter_tree,):
            for c in v["columns"]:
                assert not EMOJI.search(str(v.heading(c, "text")))

    def test_dialog_bg_matches_theme(self, fd):
        assert str(fd.dialog.cget("background")).lower() == m.COLOR_SURFACE.lower()  # white dialog (design 12.7)


class TestRuleFormat:
    def test_save_and_close_rule_dict(self, app, fd):
        fill(fd, "column", "2", "greater_than", "100", True)
        fd.add_filter()
        fill(fd, "line_contains", "", "contains", "abc")
        fd.add_filter()
        fill(fd, "regex", r"^\d+$", "equals", "")
        fd.add_filter()
        fd.save_and_close()
        assert app.filter_configs == [
            {"type": "column", "column_pattern": "2", "condition": "greater_than",
             "value": "100", "case_sensitive": True},
            {"type": "line_contains", "column_pattern": "", "condition": "contains",
             "value": "abc", "case_sensitive": False},
            {"type": "regex", "column_pattern": r"^\d+$", "condition": "equals",
             "value": "", "case_sensitive": False},
        ]
        assert all(set(r) == {"type", "column_pattern", "condition", "value", "case_sensitive"}
                   for r in app.filter_configs)
        with pytest.raises(tk.TclError):
            fd.dialog.winfo_exists() and fd.dialog.title()
            fd.dialog.state()

    def test_cancel_leaves_app_filters(self, app, fd):
        app.filter_configs = []
        fill(fd, "column", "1", "equals", "a")
        fd.add_filter()
        fd.dialog.destroy()
        assert app.filter_configs == []

    def test_invalid_rules_rejected(self, fd, dialogs):
        fill(fd, "column", "abc", "equals", "a")
        fd.add_filter()
        fill(fd, "regex", "(", "equals", "")
        fd.add_filter()
        assert fd.filter_configs == []
        assert [c[0][0] for c in dialogs["showwarning"]] == ["Invalid Filter", "Invalid Regex"]
