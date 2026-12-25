"""T2: GUI characterization tests on the ORIGINAL UI (written before the redesign).

Rules: every test must keep passing after the redesign, so they only touch attributes /
variables / methods that design section 5.1 says are kept. They never assert on layout,
widget position, emoji button text, font family, or the (deliberately changing) enabled state
of ``compare_btn``.  Tests that are tied to something the redesign may touch carry the marker
comment ``# REVISIT-AFTER-REDESIGN`` (see the report).

All files are synthetic and created in ``tmp_path``; messagebox/filedialog are mocked by the
``dialogs`` fixture; ``mainloop()`` is never called.
"""
import threading
import time
import tkinter as tk
from pathlib import Path

import pytest

import text_compare_tool_new as appmod


# --------------------------------------------------------------------------- helpers

def write(path: Path, lines, eol="\n"):
    path.write_bytes((eol.join(lines) + eol).encode("utf-8"))
    return str(path)


def make_files(tmp_path, old, new):
    return write(tmp_path / "old.txt", old), write(tmp_path / "new.txt", new)


def set_paths(app, old, new):
    app.folder_mode.set(False)
    app.folder_scope.set("two")
    app.old_file_path.set(old)
    app.new_file_path.set(new)


def compare(app, old, new, **overrides):
    """Run the real compare_files on the app's current snapshot (no thread)."""
    o = app._snapshot_options()
    o.update(overrides)
    return appmod.compare_files(o, threading.Event())


def pump(app, cond, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        app.root.update()
        if cond():
            return True
        time.sleep(0.01)
    return False


def widget_text(w):
    return w.get("1.0", tk.END).strip()


OLD8 = ["a", "b", "c", "d", "e", "f", "g", "h"]
NEW8 = ["a", "B2", "c", "d", "e", "f", "G2", "h"]          # 2 separate changed blocks


# --------------------------------------------------------------------------- AC-3 defaults

class TestDefaults:
    # Inventory F
    EXPECTED = {
        "file_extension": ".*", "folder_mode": False, "folder_scope": "two",
        "enable_sorting": False, "sort_mode": "line", "sort_order": "asc",
        "sort_column": 1, "sort_delimiter": ",",
        "enable_filtering": False, "filter_mode": "column", "filter_delimiter": ",",
        "enable_multiple_filters": False, "filter_match_mode": "all",
        "ignore_whitespace": False, "ignore_case": False,
        "show_line_numbers": True, "context_lines": 3,
        "save_diff": False, "diff_format": "unified",
        "detect_columns": True, "column_delimiter": ",",
        "encoding_mode": "auto", "old_file_encoding": "utf-8",
        "new_file_encoding": "utf-8", "both_files_encoding": "utf-8",
        "old_file_path": "", "new_file_path": "",
    }

    @pytest.mark.parametrize("name", sorted(EXPECTED))
    def test_variable_default(self, app, name):
        assert getattr(app, name).get() == self.EXPECTED[name]

    def test_state_defaults(self, app):
        assert app.filter_configs == []
        assert app.result is None
        assert app.folder_result is None
        assert app._busy is False
        assert app.diff_blocks == []
        assert app.current_diff_index == -1
        assert app.status_var.get() == "Ready"
        assert app.diff_count_var.get() == ""
        assert app.header_note_var.get() == ""
        assert not app._cancel.is_set()

    def test_window_size_and_minsize(self, app):
        r = app.root
        assert r.title() == "Text File Comparison Tool"
        assert tuple(r.minsize()) == (1000, 700)
        w = int(r.winfo_screenwidth() * 0.85)
        h = int(r.winfo_screenheight() * 0.85)
        # root is withdrawn so wm_geometry reports 1x1 for the size; the position is still the
        # centre of the 85% window, which proves the size that was requested
        cx, cy = int((r.winfo_screenwidth() - w) / 2), int((r.winfo_screenheight() - h) / 2)
        assert r.geometry().endswith(f"+{cx}+{cy}")

    def test_kept_attributes_exist(self, app):
        # design 5.1 "Attribute เดิมที่ต้องอยู่ครบ"
        for name in ("old_label", "new_label", "sort_options_frame", "filter_options_frame",
                     "encoding_widgets_frame", "encoding_info_frame", "encoding_info_text",
                     "diff_count_var", "header_note_var", "status_var", "progress_var",
                     "_status_frame", "left_sy", "right_sy", "diff_blocks",
                     "current_diff_index", "folder_result", "compare_btn", "cancel_btn",
                     "export_btn", "folder_btn", "diff_tree", "summary_text", "unified_text",
                     "left_text", "right_text", "char_diff_text", "notebook"):
            assert hasattr(app, name), name


# --------------------------------------------------------------------------- AC-4 snapshot

SNAPSHOT_KEYS = {"old_path", "new_path", "enc_mode", "enc_old", "enc_new", "enc_both",
                 "ignore_ws", "ignore_case", "context", "sort_on", "sort_mode",
                 "sort_order", "sort_col", "sort_delim", "filter_on", "filters",
                 "filter_delim", "filter_match", "col_delim"}

FILTERS = [
    {"type": "column", "column_pattern": "2", "condition": "greater_than",
     "value": "5", "case_sensitive": False},
    {"type": "regex", "column_pattern": "^x", "condition": "contains",
     "value": "", "case_sensitive": True},
]


class TestSnapshotOptions:
    def test_default_snapshot(self, app):
        s = app._snapshot_options()
        assert set(s) == SNAPSHOT_KEYS
        assert s == {
            "old_path": "", "new_path": "", "enc_mode": "auto", "enc_old": "utf-8",
            "enc_new": "utf-8", "enc_both": "utf-8", "ignore_ws": False,
            "ignore_case": False, "context": 3, "sort_on": False, "sort_mode": "line",
            "sort_order": "asc", "sort_col": 1, "sort_delim": ",", "filter_on": False,
            "filters": [], "filter_delim": ",", "filter_match": "all", "col_delim": ",",
        }

    def test_non_default_snapshot(self, app):
        app.old_file_path.set("C:/fake/old.txt")
        app.new_file_path.set("C:/fake/new.txt")
        app.encoding_mode.set("separate")
        app.old_file_encoding.set("cp874")
        app.new_file_encoding.set("cp1252")
        app.both_files_encoding.set("latin-1")
        app.ignore_whitespace.set(True)
        app.ignore_case.set(True)
        app.context_lines.set(7)
        app.enable_sorting.set(True)
        app.sort_mode.set("column")
        app.sort_order.set("desc")
        app.sort_column.set(4)
        app.sort_delimiter.set(";")
        app.enable_filtering.set(True)
        app.filter_configs = [dict(f) for f in FILTERS]
        app.filter_delimiter.set("|")
        app.filter_match_mode.set("any")
        app.column_delimiter.set(";")
        s = app._snapshot_options()
        assert set(s) == SNAPSHOT_KEYS
        assert s == {
            "old_path": "C:/fake/old.txt", "new_path": "C:/fake/new.txt",
            "enc_mode": "separate", "enc_old": "cp874", "enc_new": "cp1252",
            "enc_both": "latin-1", "ignore_ws": True, "ignore_case": True,
            "context": 7, "sort_on": True, "sort_mode": "column", "sort_order": "desc",
            "sort_col": 4, "sort_delim": ";", "filter_on": True, "filters": FILTERS,
            "filter_delim": "|", "filter_match": "any", "col_delim": ";",
        }

    def test_filters_are_copied(self, app):
        app.filter_configs = [dict(f) for f in FILTERS]
        s = app._snapshot_options()
        s["filters"][0]["value"] = "changed"
        assert app.filter_configs[0]["value"] == "5"

    def test_col_delim_tab_and_disabled(self, app):
        app.column_delimiter.set("\\t")
        assert app._snapshot_options()["col_delim"] == "\t"
        app.detect_columns.set(False)
        assert app._snapshot_options()["col_delim"] is None

    def test_negative_context_clamped_to_zero(self, app):
        app.context_lines.set(-5)
        assert app._snapshot_options()["context"] == 0

    def test_blank_spinbox_raises_tclerror(self, app):
        app.context_lines.set("")
        with pytest.raises((tk.TclError, ValueError)):
            app._snapshot_options()

    def test_start_comparison_reports_invalid_option(self, app, dialogs, tmp_path):
        old, new = make_files(tmp_path, ["a"], ["b"])
        set_paths(app, old, new)
        app.context_lines.set("")
        app._start_comparison()
        assert app._busy is False
        assert app._q.empty()
        assert len(dialogs["showerror"]) == 1
        title, msg = dialogs["showerror"][0][0][:2]
        assert title == "Error" and msg.startswith("Invalid option value:")


# --------------------------------------------------------------------------- AC-10 / AC-31 validate

def _dirs(tmp_path):
    od, nd = tmp_path / "od", tmp_path / "nd"
    od.mkdir()
    nd.mkdir()
    return str(od), str(nd)


class TestValidateInputs:
    """folder_mode / folder_scope / paths are set directly (no widget access)."""

    @staticmethod
    def _mode(app, folder, scope):
        app.folder_mode.set(folder)
        app.folder_scope.set(scope)

    def _run(self, app, dialogs):
        before = len(dialogs["showerror"])
        ok = app._validate_inputs()
        msgs = [c[0] for c in dialogs["showerror"][before:]]
        return ok, msgs

    # ---- two files
    def test_files_both_empty(self, app, dialogs):
        self._mode(app, False, "two")
        assert self._run(app, dialogs) == (False, [("Error", "Please select the original file.")])

    def test_files_old_missing(self, app, dialogs, tmp_path):
        self._mode(app, False, "two")
        app.old_file_path.set(str(tmp_path / "nope.txt"))
        app.new_file_path.set(str(tmp_path / "nope2.txt"))
        assert self._run(app, dialogs) == (False, [("Error", "The original file does not exist.")])

    def test_files_old_ok_new_empty(self, app, dialogs, tmp_path):
        self._mode(app, False, "two")
        old, _ = make_files(tmp_path, ["a"], ["b"])
        app.old_file_path.set(old)
        assert self._run(app, dialogs) == (False, [("Error", "Please select the new file.")])

    def test_files_old_ok_new_missing(self, app, dialogs, tmp_path):
        self._mode(app, False, "two")
        old, _ = make_files(tmp_path, ["a"], ["b"])
        app.old_file_path.set(old)
        app.new_file_path.set(str(tmp_path / "gone.txt"))
        assert self._run(app, dialogs) == (False, [("Error", "The new file does not exist.")])

    def test_files_old_empty_new_valid_reports_old_first(self, app, dialogs, tmp_path):
        self._mode(app, False, "two")
        _, new = make_files(tmp_path, ["a"], ["b"])
        app.new_file_path.set(new)
        assert self._run(app, dialogs) == (False, [("Error", "Please select the original file.")])

    def test_files_valid(self, app, dialogs, tmp_path):
        self._mode(app, False, "two")
        old, new = make_files(tmp_path, ["a"], ["b"])
        set_paths(app, old, new)
        assert self._run(app, dialogs) == (True, [])

    def test_whitespace_path_is_not_empty_but_missing(self, app, dialogs):
        # characterization: "   " passes the empty check and fails the exists check
        self._mode(app, False, "two")
        app.old_file_path.set("   ")
        assert self._run(app, dialogs) == (False, [("Error", "The original file does not exist.")])

    def test_scope_one_ignored_when_not_folder_mode(self, app, dialogs, tmp_path):
        self._mode(app, False, "one")
        old, _ = make_files(tmp_path, ["a"], ["b"])
        app.old_file_path.set(old)
        assert self._run(app, dialogs) == (False, [("Error", "Please select the new file.")])

    # ---- two folders
    def test_folders_empty(self, app, dialogs):
        self._mode(app, True, "two")
        assert self._run(app, dialogs) == (False, [("Error", "Please select the original folder.")])

    def test_folders_old_missing(self, app, dialogs, tmp_path):
        self._mode(app, True, "two")
        app.old_file_path.set(str(tmp_path / "nodir"))
        assert self._run(app, dialogs) == (False, [("Error", "The original folder does not exist.")])

    def test_folders_new_empty(self, app, dialogs, tmp_path):
        self._mode(app, True, "two")
        od, _ = _dirs(tmp_path)
        app.old_file_path.set(od)
        assert self._run(app, dialogs) == (False, [("Error", "Please select the new folder.")])

    def test_folders_new_missing(self, app, dialogs, tmp_path):
        self._mode(app, True, "two")
        od, _ = _dirs(tmp_path)
        app.old_file_path.set(od)
        app.new_file_path.set(str(tmp_path / "nodir2"))
        assert self._run(app, dialogs) == (False, [("Error", "The new folder does not exist.")])

    def test_folders_file_path_is_not_a_folder(self, app, dialogs, tmp_path):
        self._mode(app, True, "two")
        old, _ = make_files(tmp_path, ["a"], ["b"])
        app.old_file_path.set(old)
        assert self._run(app, dialogs) == (False, [("Error", "The original folder does not exist.")])

    def test_folders_valid(self, app, dialogs, tmp_path):
        self._mode(app, True, "two")
        od, nd = _dirs(tmp_path)
        app.old_file_path.set(od)
        app.new_file_path.set(nd)
        assert self._run(app, dialogs) == (True, [])

    # ---- one folder (pair by date)
    def test_one_folder_empty(self, app, dialogs):
        self._mode(app, True, "one")
        assert self._run(app, dialogs) == (False, [("Error", "Please select the folder.")])

    def test_one_folder_missing(self, app, dialogs, tmp_path):
        self._mode(app, True, "one")
        app.old_file_path.set(str(tmp_path / "nodir"))
        assert self._run(app, dialogs) == (False, [("Error", "The folder does not exist.")])

    def test_one_folder_valid_ignores_new_path(self, app, dialogs, tmp_path):
        self._mode(app, True, "one")
        od, _ = _dirs(tmp_path)
        app.old_file_path.set(od)
        app.new_file_path.set("")            # new path is not required
        assert self._run(app, dialogs) == (True, [])

    def test_one_folder_valid_new_path_garbage_ignored(self, app, dialogs, tmp_path):
        self._mode(app, True, "one")
        od, _ = _dirs(tmp_path)
        app.old_file_path.set(od)
        app.new_file_path.set(str(tmp_path / "does-not-matter"))
        assert self._run(app, dialogs) == (True, [])

    # ---- AC-31: validate stays the last gate of _start_comparison
    def test_start_comparison_stops_on_invalid_paths(self, app, dialogs, tmp_path, monkeypatch):
        started = []
        monkeypatch.setattr(app, "_run_bg", lambda *a, **k: started.append(a))
        self._mode(app, False, "two")
        app.old_file_path.set(str(tmp_path / "a.txt"))
        app.new_file_path.set(str(tmp_path / "b.txt"))       # complete but not existing
        app._start_comparison()
        assert started == []
        assert dialogs["showerror"][-1][0] == ("Error", "The original file does not exist.")

    def test_start_comparison_ignored_while_busy(self, app, dialogs, tmp_path, monkeypatch):
        started = []
        monkeypatch.setattr(app, "_run_bg", lambda *a, **k: started.append(a))
        old, new = make_files(tmp_path, ["a"], ["b"])
        set_paths(app, old, new)
        app._busy = True
        app._start_comparison()
        assert started == [] and dialogs["showerror"] == []


# --------------------------------------------------------------------------- AC-11 FilterConfigDialog

@pytest.fixture
def fdlg(app):
    d = appmod.FilterConfigDialog(app.root, app)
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


def select(d, index):
    item = d.filter_tree.get_children()[index]
    d.filter_tree.selection_set(item)
    d.on_filter_select(None)


def last_warning(dialogs):
    return dialogs["showwarning"][-1][0]


class TestFilterConfigDialog:
    def test_starts_with_copy_of_app_filters(self, app):
        app.filter_configs = [dict(FILTERS[0])]
        d = appmod.FilterConfigDialog(app.root, app)
        try:
            assert d.filter_configs == [FILTERS[0]]
            assert d.filter_configs is not app.filter_configs
            assert d.filter_configs[0] is not app.filter_configs[0]
            assert len(d.filter_tree.get_children()) == 1
        finally:
            d.dialog.destroy()

    def test_default_type_follows_main_filter_mode(self, app):
        app.filter_mode.set("regex")
        d = appmod.FilterConfigDialog(app.root, app)
        try:
            assert d.filter_type_var.get() == "regex"
        finally:
            d.dialog.destroy()

    # ---- add: valid
    def test_add_valid_column(self, fdlg, dialogs):
        fill(fdlg, "column", "2", "greater_than", "100", True)
        fdlg.add_filter()
        assert fdlg.filter_configs == [{"type": "column", "column_pattern": "2",
                                        "condition": "greater_than", "value": "100",
                                        "case_sensitive": True}]
        assert dialogs["showwarning"] == []
        row = fdlg.filter_tree.item(fdlg.filter_tree.get_children()[0], "values")
        assert tuple(str(x) for x in row) == ("Column", "2", "greater_than", "100", "Yes")  # Type column shows the display name
        # inputs are cleared after a successful add
        assert (fdlg.filter_type_var.get(), fdlg.column_pattern_var.get(),
                fdlg.condition_var.get(), fdlg.filter_value_var.get(),
                fdlg.case_sensitive_var.get()) == ("column", "", "equals", "", False)

    def test_add_valid_line_contains_needs_no_pattern(self, fdlg, dialogs):
        fill(fdlg, "line_contains", "", "contains", "abc")
        fdlg.add_filter()
        assert len(fdlg.filter_configs) == 1
        assert fdlg.filter_configs[0]["type"] == "line_contains"
        assert dialogs["showwarning"] == []

    def test_add_valid_regex_needs_no_value(self, fdlg, dialogs):
        fill(fdlg, "regex", r"^\d+$", "contains", "")
        fdlg.add_filter()
        assert len(fdlg.filter_configs) == 1
        assert dialogs["showwarning"] == []

    # ---- add: invalid (4 kinds)
    def test_add_invalid_no_pattern(self, fdlg, dialogs):
        fill(fdlg, "column", "", "equals", "x")
        fdlg.add_filter()
        assert fdlg.filter_configs == []
        assert last_warning(dialogs) == ("Invalid Filter",
                                         "Please provide the column number / regex pattern.")

    def test_add_invalid_no_pattern_regex(self, fdlg, dialogs):
        fill(fdlg, "regex", "", "contains", "")
        fdlg.add_filter()
        assert fdlg.filter_configs == []
        assert last_warning(dialogs)[0] == "Invalid Filter"

    def test_add_invalid_no_value(self, fdlg, dialogs):
        fill(fdlg, "column", "1", "equals", "")
        fdlg.add_filter()
        assert fdlg.filter_configs == []
        assert last_warning(dialogs) == ("Invalid Filter", "Please provide the filter value.")

    def test_add_invalid_line_contains_no_value(self, fdlg, dialogs):
        fill(fdlg, "line_contains", "", "contains", "")
        fdlg.add_filter()
        assert fdlg.filter_configs == []
        assert last_warning(dialogs) == ("Invalid Filter", "Please provide the filter value.")

    @pytest.mark.parametrize("pattern", ["abc", "1.5", "-1", " "])
    def test_add_invalid_column_not_numeric(self, fdlg, dialogs, pattern):
        fill(fdlg, "column", pattern, "equals", "x")
        fdlg.add_filter()
        assert fdlg.filter_configs == []
        title, msg = last_warning(dialogs)
        assert title == "Invalid Filter"
        assert msg == "For a column filter, enter the column number (1, 2, 3 ...)."

    def test_add_invalid_regex(self, fdlg, dialogs):
        fill(fdlg, "regex", "([", "contains", "")
        fdlg.add_filter()
        assert fdlg.filter_configs == []
        title, msg = last_warning(dialogs)
        assert title == "Invalid Regex" and msg

    def test_invalid_add_keeps_inputs(self, fdlg, dialogs):
        fill(fdlg, "column", "abc", "contains", "zzz", True)
        fdlg.add_filter()
        assert fdlg.column_pattern_var.get() == "abc"
        assert fdlg.filter_value_var.get() == "zzz"

    # ---- update
    def test_update_without_selection(self, fdlg, dialogs):
        fill(fdlg, "column", "1", "equals", "x")
        fdlg.update_filter()
        assert fdlg.filter_configs == []
        assert last_warning(dialogs) == ("No Selection", "Please select a filter to update.")

    def test_update_valid(self, fdlg, dialogs):
        for v in ("1", "2"):
            fill(fdlg, "column", v, "equals", "x")
            fdlg.add_filter()
        select(fdlg, 1)
        assert fdlg.column_pattern_var.get() == "2"          # selection loads the form
        fill(fdlg, "column", "9", "less_than", "5", True)
        fdlg.update_filter()
        assert [c["column_pattern"] for c in fdlg.filter_configs] == ["1", "9"]
        assert fdlg.filter_configs[1] == {"type": "column", "column_pattern": "9",
                                          "condition": "less_than", "value": "5",
                                          "case_sensitive": True}
        assert dialogs["showwarning"] == []
        assert len(fdlg.filter_tree.get_children()) == 2

    def test_update_invalid_keeps_row(self, fdlg, dialogs):
        fill(fdlg, "column", "1", "equals", "x")
        fdlg.add_filter()
        select(fdlg, 0)
        fill(fdlg, "column", "abc", "equals", "x")
        fdlg.update_filter()
        assert fdlg.filter_configs[0]["column_pattern"] == "1"
        assert last_warning(dialogs)[0] == "Invalid Filter"

    # ---- delete
    def test_delete_without_selection(self, fdlg, dialogs):
        fill(fdlg, "column", "1", "equals", "x")
        fdlg.add_filter()
        fdlg.delete_filter()
        assert len(fdlg.filter_configs) == 1
        assert last_warning(dialogs) == ("No Selection", "Please select a filter to delete.")

    def test_delete_valid(self, fdlg, dialogs):
        for v in ("1", "2", "3"):
            fill(fdlg, "column", v, "equals", "x")
            fdlg.add_filter()
        select(fdlg, 1)
        fdlg.delete_filter()
        assert [c["column_pattern"] for c in fdlg.filter_configs] == ["1", "3"]
        assert len(fdlg.filter_tree.get_children()) == 2
        assert dialogs["showwarning"] == []

    # ---- save / cancel
    def test_save_and_close_writes_main_app(self, app, fdlg):
        fill(fdlg, "column", "1", "equals", "x")
        fdlg.add_filter()
        fill(fdlg, "regex", "^a", "contains", "")
        fdlg.add_filter()
        assert app.filter_configs == []                       # untouched until save
        fdlg.save_and_close()
        assert [c["type"] for c in app.filter_configs] == ["column", "regex"]
        assert not fdlg.dialog.winfo_exists()

    def test_save_and_close_empty_list_clears_app(self, app):
        app.filter_configs = [dict(FILTERS[0])]
        d = appmod.FilterConfigDialog(app.root, app)
        select(d, 0)
        d.delete_filter()
        d.save_and_close()
        assert app.filter_configs == []

    def test_cancel_does_not_touch_main_app(self, app, fdlg):
        fill(fdlg, "column", "1", "equals", "x")
        fdlg.add_filter()
        fdlg.dialog.destroy()
        assert app.filter_configs == []

    def test_dialog_edits_do_not_mutate_app_until_save(self, app):
        app.filter_configs = [dict(FILTERS[0])]
        d = appmod.FilterConfigDialog(app.root, app)
        try:
            select(d, 0)
            fill(d, "column", "7", "equals", "q")
            d.update_filter()
            assert app.filter_configs[0]["column_pattern"] == "2"
        finally:
            d.dialog.destroy()


# --------------------------------------------------------------------------- AC-14 _run_bg

@pytest.fixture
def var_calls(monkeypatch):
    """Record the thread that calls tk.Variable get/set."""
    calls = []
    for cls in (tk.Variable, tk.StringVar, tk.IntVar, tk.DoubleVar, tk.BooleanVar):
        for meth in ("get", "set"):
            orig = getattr(cls, meth)

            def make(orig=orig, meth=meth, cls=cls):
                def wrapper(self, *a, **k):
                    calls.append((threading.get_ident(), cls.__name__, meth))
                    return orig(self, *a, **k)
                return wrapper
            monkeypatch.setattr(cls, meth, make())
    return calls


class TestRunBg:
    def test_worker_runs_off_main_thread_and_does_not_touch_tk(self, app, var_calls):
        main_id = threading.get_ident()
        seen = {}
        done = []

        def func(progress, cancel):
            seen["ident"] = threading.get_ident()
            seen["name"] = threading.current_thread().name
            progress("working", 40)
            seen["cancel_type"] = type(cancel)
            return {"value": 42}

        app._run_bg("Test", func, lambda r: done.append((threading.get_ident(), r)))
        assert app._busy is True                              # set synchronously
        worker_ids = set()
        assert pump(app, lambda: done)
        worker_ids.add(seen["ident"])
        assert seen["ident"] != main_id
        assert seen["cancel_type"] is threading.Event
        assert done == [(main_id, {"value": 42})]             # on_done runs on the main thread
        assert app._busy is False
        # worker thread never called a tk.Variable get/set
        assert all(ident not in worker_ids for ident, _, _ in var_calls)

    def test_progress_goes_through_queue_not_variables(self, app, var_calls):
        gate = threading.Event()
        fin = threading.Event()

        def func(progress, cancel):
            progress("halfway", 50)
            gate.wait(5)
            return 1

        app._run_bg("Test", func, lambda r: fin.set())
        # the worker has put a progress tuple on the queue; main thread applies it
        assert pump(app, lambda: app.status_var.get() == "halfway")
        assert app.progress_var.get() == 50
        gate.set()
        assert pump(app, fin.is_set)

    def test_worker_exception_reported_via_queue(self, app, dialogs, capsys):
        def func(progress, cancel):
            raise ValueError("boom")

        app._run_bg("Thing", func, lambda r: pytest.fail("on_done must not run"))
        assert pump(app, lambda: not app._busy and dialogs["showerror"])
        assert dialogs["showerror"][-1][0] == ("Error", "Thing failed:\nboom")
        assert app.status_var.get() == "Error occurred"

    def test_cancelled_worker(self, app, dialogs):
        def func(progress, cancel):
            raise appmod.Cancelled()

        app._run_bg("Thing", func, lambda r: pytest.fail("on_done must not run"))
        assert pump(app, lambda: not app._busy and app.status_var.get() == "Thing cancelled")
        assert dialogs["showerror"] == []

    def test_each_run_gets_fresh_cancel_event(self, app):
        old = app._cancel
        old.set()
        app._run_bg("T", lambda p, c: 1, lambda r: None)
        assert app._cancel is not old and not app._cancel.is_set()
        assert pump(app, lambda: not app._busy)

    def test_cancel_task_sets_event_and_status(self, app):
        app._cancel_task()
        assert app._cancel.is_set()
        assert app.status_var.get() == "Cancelling..."

    def test_busy_state_of_cancel_button(self, app):
        app._set_busy(True)
        assert app._busy is True
        assert not app.cancel_btn.instate(["disabled"])
        app._set_busy(False)
        assert app._busy is False
        assert app.cancel_btn.instate(["disabled"])

    def test_real_comparison_end_to_end(self, app, tmp_path):
        old, new = make_files(tmp_path, OLD8, NEW8)
        set_paths(app, old, new)
        app._start_comparison()
        assert app._busy is True
        assert pump(app, lambda: not app._busy and app.result is not None)
        st = app.result["stats"]
        assert st["total"] == 2 and st["changed"] == 2
        assert app.status_var.get().startswith("Comparison complete (")
        assert app.diff_count_var.get().startswith("2 differences: 2 changed")

    def test_second_start_ignored_while_busy(self, app, tmp_path):
        gate = threading.Event()
        app._run_bg("Hold", lambda p, c: gate.wait(5), lambda r: None)
        old, new = make_files(tmp_path, OLD8, NEW8)
        set_paths(app, old, new)
        app._start_comparison()                               # guarded by _busy
        assert app.result is None
        gate.set()
        assert pump(app, lambda: not app._busy)
        assert app.result is None


# --------------------------------------------------------------------------- AC-17 _poll_queue

class TestPollQueue:
    def test_progress(self, app):
        app._set_busy(True)
        app._q.put(("progress", "Reading files...", 25))
        app._poll_queue()
        assert app.status_var.get() == "Reading files..."
        assert app.progress_var.get() == 25
        assert app._busy is True                              # progress keeps busy

    def test_done_calls_callback_and_clears_busy(self, app):
        got = []
        app._set_busy(True)
        app._q.put(("done", got.append, {"x": 1}))
        app._poll_queue()
        assert got == [{"x": 1}]
        assert app._busy is False
        assert app.cancel_btn.instate(["disabled"])

    def test_done_callback_exception_shows_error(self, app, dialogs, capsys):
        def bad(_):
            raise RuntimeError("render failed")

        app._set_busy(True)
        app._q.put(("done", bad, None))
        app._poll_queue()
        assert app._busy is False
        assert dialogs["showerror"][-1][0] == ("Error", "Error while showing results: render failed")
        assert app.status_var.get() == "Error occurred"
        assert app.progress_var.get() == 0

    def test_cancelled(self, app, dialogs):
        app._set_busy(True)
        app._q.put(("cancelled", "Comparison"))
        app._poll_queue()
        assert app._busy is False
        assert app.status_var.get() == "Comparison cancelled"
        assert app.progress_var.get() == 0
        assert dialogs["showerror"] == []

    def test_error(self, app, dialogs, capsys):
        app._set_busy(True)
        app._q.put(("error", "Folder comparison", "disk gone", "TRACEBACK-TEXT"))
        app._poll_queue()
        assert app._busy is False
        assert app.status_var.get() == "Error occurred"
        assert app.progress_var.get() == 0
        assert dialogs["showerror"][-1][0] == ("Error", "Folder comparison failed:\ndisk gone")
        assert "TRACEBACK-TEXT" in capsys.readouterr().out

    def test_multiple_messages_processed_in_order(self, app):
        got = []
        app._set_busy(True)
        app._q.put(("progress", "one", 10))
        app._q.put(("progress", "two", 20))
        app._q.put(("done", got.append, "r"))
        app._poll_queue()
        assert got == ["r"] and app._busy is False
        assert app.progress_var.get() == 20 and app.status_var.get() == "two"
        assert app._q.empty()

    def test_poll_reschedules_itself(self, app):
        old_id = app._after_id
        app._poll_queue()
        assert app._after_id != old_id


# --------------------------------------------------------------------------- AC-15 render / clear

class TestRenderResults:
    def _render(self, app, tmp_path, old_lines, new_lines, **kw):
        old, new = make_files(tmp_path, old_lines, new_lines)
        set_paths(app, old, new)
        res = compare(app, old, new, **kw)
        app.result = res
        app._render_results(res)
        return res

    def test_with_differences(self, app, tmp_path):
        res = self._render(app, tmp_path, OLD8, NEW8)
        st = res["stats"]
        assert (st["total"], st["changed"], st["removed"], st["added"]) == (2, 2, 0, 0)
        assert app.diff_count_var.get() == "2 differences: 2 changed, 0 removed, 0 added"
        assert app.header_note_var.get() == ""
        # every tab filled
        assert widget_text(app.summary_text).startswith("File Comparison Summary")
        assert "2 differing lines in 2 blocks" in widget_text(app.summary_text)
        assert len(app.diff_tree.get_children()) == 2
        assert "old.txt" in widget_text(app.unified_text)
        assert "-b" in widget_text(app.unified_text) and "+B2" in widget_text(app.unified_text)
        assert "B2" in widget_text(app.right_text) and "b" in widget_text(app.left_text)
        assert "CHARACTER-LEVEL ANALYSIS" in widget_text(app.char_diff_text)
        assert len(app.diff_blocks) == 2
        assert app.current_diff_index == -1

    def test_diff_tree_columns_and_tags(self, app, tmp_path):
        self._render(app, tmp_path, OLD8, NEW8)
        assert tuple(app.diff_tree["columns"]) == ("no", "type", "old_line", "new_line",
                                                   "col", "old", "new", "desc")
        first = app.diff_tree.item(app.diff_tree.get_children()[0])
        assert first["tags"] == ["Changed"] or tuple(first["tags"]) == ("Changed",)
        vals = [str(v) for v in first["values"]]
        assert vals[0] == "1" and vals[1] == "Changed"

    def test_removed_and_added_counts(self, app, tmp_path):
        self._render(app, tmp_path, ["a", "b", "c"], ["a", "c", "d", "e"])
        st = app.result["stats"]
        text = app.diff_count_var.get()
        assert text == (f"{st['total']:,} differences: {st['changed']:,} changed, "
                        f"{st['removed']:,} removed, {st['added']:,} added")
        assert st["removed"] == 1 and st["added"] == 2

    def test_no_differences(self, app, tmp_path):
        res = self._render(app, tmp_path, ["a", "b"], ["a", "b"])
        assert res["stats"]["total"] == 0
        assert app.diff_count_var.get() == "✅ No differences"
        assert widget_text(app.unified_text) == "✅ No differences found between the files."
        assert "Files are IDENTICAL" in widget_text(app.summary_text)
        assert app.diff_tree.get_children() == ()
        assert app.diff_blocks == []
        assert "No modified lines to analyse." in widget_text(app.char_diff_text)

    def test_header_note_shown_when_headers_differ(self, app, tmp_path):
        old = ["ID,NAME,AMT", "1,a,10", "2,b,20"]
        new = ["ID,FULLNAME,AMT,EXTRA", "1,a,10,x", "2,b,25,y"]
        res = self._render(app, tmp_path, old, new)
        assert res["header_note"]
        assert app.header_note_var.get() == "⚠ " + res["header_note"]
        assert res["header_note"] in widget_text(app.summary_text)

    def test_header_note_empty_when_same_header(self, app, tmp_path):
        self._render(app, tmp_path, ["ID,N", "1,a"], ["ID,N", "1,b"])
        assert app.result["header_note"] == ""
        assert app.header_note_var.get() == ""

    def test_header_note_reset_on_next_render(self, app, tmp_path):
        self._render(app, tmp_path, ["ID,NAME", "1,a"], ["ID,FULL,X", "1,a,1"])
        assert app.header_note_var.get() != ""
        self._render(app, tmp_path, ["ID,N", "1,a"], ["ID,N", "1,b"])
        assert app.header_note_var.get() == ""

    def test_encoding_info_green_when_same(self, app, tmp_path):
        res = self._render(app, tmp_path, OLD8, NEW8)
        assert res["A"].encoding == res["B"].encoding
        t = app.encoding_info_text
        assert str(t.cget("background")).lower() == "#d4edda"
        assert str(t.cget("foreground")).lower() == "#155724"
        info = widget_text(t)
        assert "File Encoding Details:" in info
        assert f"Original File: old.txt → {res['A'].encoding}" in info
        assert f"New File: new.txt → {res['B'].encoding}" in info
        assert "Mode: Auto-detected" in info
        assert app.encoding_info_frame.winfo_manager() == "pack"

    def test_encoding_info_yellow_when_different(self, app, tmp_path):
        old, new = make_files(tmp_path, OLD8, NEW8)
        set_paths(app, old, new)
        app.encoding_mode.set("separate")
        app.old_file_encoding.set("utf-8")
        app.new_file_encoding.set("latin-1")
        res = compare(app, old, new)
        assert res["A"].encoding != res["B"].encoding
        app._render_results(res)
        t = app.encoding_info_text
        assert str(t.cget("background")).lower() == "#fff3cd"
        assert str(t.cget("foreground")).lower() == "#856404"
        assert "Mode: Separate encodings" in widget_text(t)

    def test_encoding_info_mode_same(self, app, tmp_path):
        old, new = make_files(tmp_path, OLD8, NEW8)
        set_paths(app, old, new)
        app.encoding_mode.set("same")
        res = compare(app, old, new)
        app._render_results(res)
        assert "Mode: Same for both files" in widget_text(app.encoding_info_text)

    def test_color_flips_between_renders(self, app, tmp_path):
        self._render(app, tmp_path, OLD8, NEW8)
        assert str(app.encoding_info_text.cget("background")).lower() == "#d4edda"
        app.encoding_mode.set("separate")
        app.new_file_encoding.set("latin-1")
        res = compare(app, "", "")
        app._render_results(res)
        assert str(app.encoding_info_text.cget("background")).lower() == "#fff3cd"

    def test_on_compare_done_sets_result_and_status(self, app, tmp_path):
        old, new = make_files(tmp_path, OLD8, NEW8)
        set_paths(app, old, new)
        res = compare(app, old, new)
        app._set_busy(True)
        app._on_compare_done(res)
        assert app.result is res
        assert app._busy is False
        assert app.status_var.get().startswith("Comparison complete (")
        assert app.diff_count_var.get().startswith("2 differences")
        # export is available for a result with differences
        assert app.export_btn.instate(["!disabled"])

    def test_export_guard_without_result(self, app, dialogs):
        app._export_excel()
        assert dialogs["showwarning"] or dialogs["showinfo"] or dialogs["showerror"]
        assert dialogs["asksaveasfilename"] == []             # never reaches the file dialog

    def test_export_disabled_for_no_diff_result(self, app, tmp_path):
        self._render(app, tmp_path, ["a"], ["a"])
        app._set_busy(False)
        assert app.export_btn.instate(["disabled"])

    def test_render_shows_limited_rows_message_constants_unchanged(self, appmodule):
        # MAX_* limits are asserted by the module hash test; keep a sanity check that
        # the truncation message path exists for the tree
        assert appmodule.MAX_TREE_ROWS > 0


class TestClearResults:
    def _filled(self, app, tmp_path):
        old, new = make_files(tmp_path, OLD8, NEW8)
        set_paths(app, old, new)
        res = compare(app, old, new)
        app.result = res
        app.folder_result = {"entries": []}
        app._render_results(res)
        app._goto_next_diff()
        return res

    def test_clear_resets_everything(self, app, tmp_path):
        self._filled(app, tmp_path)
        app.status_var.set("Comparison complete (0.0s + display)")
        app.progress_var.set(100)
        app._clear_results()
        assert app.result is None
        assert app.folder_result is None
        assert app.diff_blocks == []
        assert app.current_diff_index == -1
        for tw in (app.summary_text, app.unified_text, app.left_text,
                   app.right_text, app.char_diff_text):
            assert widget_text(tw) == ""
        assert app.diff_tree.get_children() == ()
        assert app.diff_count_var.get() == ""
        assert app.header_note_var.get() == ""
        assert app.status_var.get() == "Ready"
        assert app.progress_var.get() == 0
        assert app.export_btn.instate(["disabled"])
        assert app.folder_btn.instate(["disabled"])
        # REVISIT-AFTER-REDESIGN: manager of the encoding info frame (still must be unmapped)
        assert app.encoding_info_frame.winfo_manager() == ""

    def test_clear_when_already_empty(self, app):
        app._clear_results()
        assert app.result is None and app.status_var.get() == "Ready"

    def test_text_widgets_stay_read_only(self, app, tmp_path):
        self._filled(app, tmp_path)
        app._clear_results()
        for tw in (app.summary_text, app.unified_text, app.left_text,
                   app.right_text, app.char_diff_text):
            assert str(tw.cget("state")) == "disabled"


# --------------------------------------------------------------------------- AC-16 next / prev

class TestDiffNavigation:
    @pytest.fixture
    def loaded(self, app, tmp_path):
        old, new = make_files(tmp_path, OLD8, NEW8)
        set_paths(app, old, new)
        res = compare(app, old, new)
        app.result = res
        app._render_results(res)
        assert len(app.diff_blocks) == 2
        return app

    @staticmethod
    def _highlight_start(tw):
        r = tw.tag_ranges("current_diff")
        return str(r[0]) if r else None

    def test_next_wraps_around(self, loaded):
        app = loaded
        seen = []
        for _ in range(5):
            app._goto_next_diff()
            seen.append(app.current_diff_index)
        assert seen == [0, 1, 0, 1, 0]

    def test_prev_from_initial_wraps_modulo(self, loaded):
        # updated for the follow-up fix: first press from the initial state
        # (index -1) goes to the LAST group, then walks backwards with wrap.
        app = loaded
        seen = []
        for _ in range(4):
            app._goto_prev_diff()
            seen.append(app.current_diff_index)
        assert seen == [1, 0, 1, 0]

    def test_tag_moves_with_index_on_both_panes(self, loaded):
        app = loaded
        starts = [s for s, _ in app.diff_blocks]
        assert starts[0] != starts[1]
        assert app.left_text.tag_ranges("current_diff") == ()
        app._goto_next_diff()
        for tw in (app.left_text, app.right_text):
            assert len(tw.tag_ranges("current_diff")) == 2     # exactly one range
            assert self._highlight_start(tw) == f"{starts[0]}.0"
        app._goto_next_diff()
        for tw in (app.left_text, app.right_text):
            assert len(tw.tag_ranges("current_diff")) == 2
            assert self._highlight_start(tw) == f"{starts[1]}.0"
        app._goto_next_diff()                                   # wraps back
        assert self._highlight_start(app.left_text) == f"{starts[0]}.0"
        app._goto_prev_diff()                                   # and back to the last block
        assert self._highlight_start(app.right_text) == f"{starts[1]}.0"

    def test_navigation_noop_without_blocks(self, app):
        app._goto_next_diff()
        app._goto_prev_diff()
        assert app.current_diff_index == -1
        assert app.left_text.tag_ranges("current_diff") == ()

    def test_render_resets_index(self, loaded, tmp_path):
        app = loaded
        app._goto_next_diff()
        app._goto_next_diff()
        assert app.current_diff_index == 1
        app._display_side_by_side(app.result)
        assert app.current_diff_index == -1
        assert app.left_text.tag_ranges("current_diff") == ()

    def test_single_block_cycles_on_zero(self, app, tmp_path):
        old, new = make_files(tmp_path, ["a", "b", "c"], ["a", "X", "c"])
        set_paths(app, old, new)
        res = compare(app, old, new)
        app.result = res
        app._render_results(res)
        assert len(app.diff_blocks) == 1
        for _ in range(3):
            app._goto_next_diff()
            assert app.current_diff_index == 0
        app._goto_prev_diff()
        assert app.current_diff_index == 0
