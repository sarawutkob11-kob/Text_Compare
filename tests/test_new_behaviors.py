"""New behaviours. T7: Compare disabled until paths are complete + action button states.
(T8 classes are appended to this file later.)"""
import threading
import time

import pytest

pytestmark = pytest.mark.usefixtures("dialogs")


def disabled(btn):
    return "disabled" in btn.state()


def set_mode(app, mode):
    app.compare_mode.set(mode)
    app._on_mode_change()


def pump(app, root, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        root.update()
        if not app._busy:
            return
        time.sleep(0.02)
    raise AssertionError("worker did not finish")


class TestT7CompareState:
    # AC-29
    def test_fresh_app_compare_disabled_with_hint(self, app):
        assert disabled(app.compare_btn)
        assert app.compare_hint_var.get() != ""

    # AC-30 two files
    def test_files_mode_step_by_step(self, app):
        set_mode(app, "files")
        assert disabled(app.compare_btn)
        assert app.compare_hint_var.get() == "Choose the original file and the new file to enable Compare"
        app.old_file_path.set("a.txt")
        assert disabled(app.compare_btn)
        assert app.compare_hint_var.get() == "Choose the new file to enable Compare"
        app.new_file_path.set("b.txt")
        assert not disabled(app.compare_btn)
        assert app.compare_hint_var.get() == ""
        app.new_file_path.set("")
        assert disabled(app.compare_btn)
        assert app.compare_hint_var.get() == "Choose the new file to enable Compare"
        app.new_file_path.set("b.txt")
        app.old_file_path.set("")
        assert disabled(app.compare_btn)
        assert app.compare_hint_var.get() == "Choose the original file to enable Compare"

    @pytest.mark.parametrize("blank", ["   ", "\t", " \t "])
    def test_files_mode_whitespace_only_is_empty(self, app, blank):
        app.old_file_path.set("a.txt")
        app.new_file_path.set("b.txt")
        assert not disabled(app.compare_btn)
        app.new_file_path.set(blank)
        assert disabled(app.compare_btn)
        app.new_file_path.set("b.txt")
        app.old_file_path.set(blank)
        assert disabled(app.compare_btn)

    # AC-30 two folders
    def test_two_folders_mode(self, app):
        set_mode(app, "folders")
        assert disabled(app.compare_btn)
        assert app.compare_hint_var.get() == "Choose the original folder and the new folder to enable Compare"
        app.old_file_path.set("d1")
        assert disabled(app.compare_btn)
        assert app.compare_hint_var.get() == "Choose the new folder to enable Compare"
        app.new_file_path.set("   ")
        assert disabled(app.compare_btn)
        app.new_file_path.set("d2")
        assert not disabled(app.compare_btn)
        assert app.compare_hint_var.get() == ""
        app.old_file_path.set("  ")
        assert disabled(app.compare_btn)
        assert app.compare_hint_var.get() == "Choose the original folder to enable Compare"

    # AC-30 one folder
    def test_one_folder_mode_single_path_enough(self, app):
        set_mode(app, "one_folder")
        assert disabled(app.compare_btn)
        assert app.compare_hint_var.get() == "Choose a folder to enable Compare"
        app.old_file_path.set("   ")
        assert disabled(app.compare_btn)
        app.old_file_path.set("d1")
        assert not disabled(app.compare_btn)
        assert app.compare_hint_var.get() == ""
        app.old_file_path.set("")
        assert disabled(app.compare_btn)

    # AC-31: mode change recomputes
    def test_mode_change_recomputes(self, app):
        set_mode(app, "folders")
        app.old_file_path.set("d1")
        assert disabled(app.compare_btn)          # new folder missing
        set_mode(app, "one_folder")               # two<->one keeps the path
        assert app.old_file_path.get() == "d1"
        assert not disabled(app.compare_btn)
        assert app.compare_hint_var.get() == ""
        set_mode(app, "folders")
        assert disabled(app.compare_btn)
        assert app.compare_hint_var.get() == "Choose the new folder to enable Compare"

    def test_mode_change_files_to_folder_clears_and_disables(self, app):
        app.old_file_path.set("a.txt")
        app.new_file_path.set("b.txt")
        assert not disabled(app.compare_btn)
        set_mode(app, "folders")
        assert disabled(app.compare_btn)
        set_mode(app, "files")
        assert disabled(app.compare_btn)
        assert app.compare_hint_var.get() == "Choose the original file and the new file to enable Compare"

    # AC-31: enabled does not mean valid
    def test_complete_but_missing_paths_still_validated(self, app, dialogs, tmp_path):
        app.old_file_path.set(str(tmp_path / "nope_a.txt"))
        app.new_file_path.set(str(tmp_path / "nope_b.txt"))
        assert not disabled(app.compare_btn)
        assert app._validate_inputs() is False
        assert dialogs["showerror"][-1][0] == ("Error", "The original file does not exist.")
        app.compare_btn.invoke()
        assert len(dialogs["showerror"]) == 2
        assert dialogs["showerror"][-1][0] == ("Error", "The original file does not exist.")
        assert not app._busy

    def test_new_missing_message(self, app, dialogs, tmp_path):
        a = tmp_path / "a.txt"
        a.write_text("x\n")
        app.old_file_path.set(str(a))
        app.new_file_path.set(str(tmp_path / "missing.txt"))
        app._start_comparison()
        assert dialogs["showerror"][-1][0] == ("Error", "The new file does not exist.")

    def test_missing_folder_message(self, app, dialogs, tmp_path):
        set_mode(app, "folders")
        app.old_file_path.set(str(tmp_path / "x"))
        app.new_file_path.set(str(tmp_path / "y"))
        app._start_comparison()
        assert dialogs["showerror"][-1][0] == ("Error", "The original folder does not exist.")

    def test_missing_single_folder_message(self, app, dialogs, tmp_path):
        set_mode(app, "one_folder")
        app.old_file_path.set(str(tmp_path / "x"))
        app._start_comparison()
        assert dialogs["showerror"][-1][0] == ("Error", "The folder does not exist.")


class TestT7Busy:
    # AC-13
    def test_set_busy_toggles_compare_and_cancel(self, app):
        app.old_file_path.set("a.txt")
        app.new_file_path.set("b.txt")
        assert not disabled(app.compare_btn)
        app._set_busy(True)
        assert disabled(app.compare_btn)
        assert not disabled(app.cancel_btn)
        app._set_busy(False)
        assert not disabled(app.compare_btn)
        assert disabled(app.cancel_btn)

    def test_typing_while_busy_keeps_compare_disabled(self, app):
        app._set_busy(True)
        app.old_file_path.set("a.txt")
        app.new_file_path.set("b.txt")
        assert disabled(app.compare_btn)
        app.folder_scope.set("one")
        app.folder_mode.set(True)
        assert disabled(app.compare_btn)
        app._set_busy(False)
        assert not disabled(app.compare_btn)

    def test_not_busy_with_empty_paths_stays_disabled(self, app):
        app._set_busy(True)
        app._set_busy(False)
        assert disabled(app.compare_btn)
        assert app.compare_hint_var.get() != ""

    def test_compare_again_disabled_when_busy(self, app):
        app._set_busy(True)
        assert disabled(app.compare_again_btn)
        app._set_busy(False)
        assert not disabled(app.compare_again_btn)

    def test_single_folder_btn_always_enabled(self, app):
        assert not disabled(app.single_folder_btn)
        app._set_busy(True)
        assert not disabled(app.single_folder_btn)
        app._set_busy(False)
        assert not disabled(app.single_folder_btn)


class TestT7Export:
    @staticmethod
    def result(total):
        return {"stats": {"total": total}}

    def both(self, app):
        return disabled(app.export_btn), disabled(app.export_tab_btn)

    def test_none_result_disabled(self, app):
        app.result = None
        app._update_action_states()
        assert self.both(app) == (True, True)

    def test_zero_diff_disabled(self, app):
        app.result = self.result(0)
        app._update_action_states()
        assert self.both(app) == (True, True)

    def test_diff_enabled(self, app):
        app.result = self.result(3)
        app._update_action_states()
        assert self.both(app) == (False, False)

    def test_busy_disables_even_with_diff(self, app):
        app.result = self.result(3)
        app._set_busy(True)
        assert self.both(app) == (True, True)
        app._set_busy(False)
        assert self.both(app) == (False, False)

    def test_clear_results_disables(self, app):
        app.result = self.result(3)
        app._update_action_states()
        assert self.both(app) == (False, False)
        app._clear_results()
        assert app.result is None
        assert self.both(app) == (True, True)

    # AC-22
    def test_both_buttons_invoke_export_excel(self, app, dialogs):
        # With no result both buttons are disabled; invoke the bound Tcl command directly.
        app.result = None
        for b in (app.export_btn, app.export_tab_btn):
            n = len(dialogs["showinfo"])
            app.root.tk.call(b.cget("command"))
            assert len(dialogs["showinfo"]) == n + 1
            assert dialogs["showinfo"][-1][0] == ("Export", "Run a comparison first.")

    def test_export_excel_guard_direct(self, app, dialogs):
        app.result = None
        app._export_excel()
        assert dialogs["showinfo"][-1][0] == ("Export", "Run a comparison first.")
        assert dialogs["asksaveasfilename"] == []


class TestT7WorkerThread:
    def test_run_bg_real_buttons_follow_paths_and_traces_main_thread_only(self, app, tk_root, monkeypatch):
        threads = []
        orig = app._update_compare_state

        def spy():
            threads.append(threading.current_thread())
            return orig()

        monkeypatch.setattr(app, "_update_compare_state", spy)

        # paths complete
        app.old_file_path.set("a.txt")
        app.new_file_path.set("b.txt")
        app._run_bg("T", lambda p, c: 1, lambda r: None)
        assert disabled(app.compare_btn) and not disabled(app.cancel_btn)
        pump(app, tk_root)
        assert not disabled(app.compare_btn)
        assert disabled(app.cancel_btn)
        assert threads and all(t is threading.main_thread() for t in threads)

        # paths empty -> stays disabled after run
        app.old_file_path.set("")
        app._run_bg("T", lambda p, c: 1, lambda r: None)
        pump(app, tk_root)
        assert disabled(app.compare_btn)
        assert all(t is threading.main_thread() for t in threads)

    def test_run_bg_error_restores_buttons(self, app, tk_root, dialogs):
        app.old_file_path.set("a.txt")
        app.new_file_path.set("b.txt")

        def boom(p, c):
            raise RuntimeError("x")

        app._run_bg("T", boom, lambda r: None)
        pump(app, tk_root)
        assert not disabled(app.compare_btn)
        assert not disabled(app.compare_again_btn)
