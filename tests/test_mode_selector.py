"""T5: header mode selector (3 modes), path rows, collapsed bar skeleton (AC-10)."""
import pytest

MODES = {
    "files": (False, "two"),
    "folders": (True, "two"),
    "one_folder": (True, "one"),
}
OLD_LABEL = {"files": "Original file", "folders": "Original folder", "one_folder": "Folder"}
NEW_LABEL = {"files": "New file", "folders": "New folder"}


def select_mode(app, mode):
    app.compare_mode.set(mode)
    app._on_mode_change()


def radios(app):
    return {str(w.cget("value")): w for w in app.mode_frame.winfo_children()
            if w.winfo_class() == "TRadiobutton"}


def test_initial_state(app):
    assert app.compare_mode.get() == "files"
    assert (app.folder_mode.get(), app.folder_scope.get()) == (False, "two")
    assert app._last_run is None
    assert app.old_label.cget("text") == "Original file"
    assert app.new_label.cget("text") == "New file"
    assert app._new_row.winfo_manager() == "pack"


def test_three_radio_buttons_with_expected_texts(app):
    rb = radios(app)
    assert set(rb) == set(MODES)
    assert rb["files"].cget("text") == "Two files"
    assert rb["folders"].cget("text") == "Two folders"
    assert rb["one_folder"].cget("text").startswith("One folder")
    assert "pair by date" in rb["one_folder"].cget("text")
    # segmented control: Left / Mid / Right segments (design 12.3)
    assert [str(rb[k].cget("style")) for k in ("files", "folders", "one_folder")] == [
        "Left.Mode.Toolbutton", "Mid.Mode.Toolbutton", "Right.Mode.Toolbutton"]


@pytest.mark.parametrize("mode", list(MODES))
def test_mode_sets_original_vars(app, mode):
    select_mode(app, mode)
    assert (app.folder_mode.get(), app.folder_scope.get()) == MODES[mode]
    assert app.compare_mode.get() == mode


@pytest.mark.parametrize("mode", list(MODES))
def test_radio_invoke_sets_vars(app, mode):
    radios(app)[mode].invoke()
    assert (app.folder_mode.get(), app.folder_scope.get()) == MODES[mode]
    assert app.compare_mode.get() == mode


@pytest.mark.parametrize("mode", list(MODES))
def test_labels_and_new_row_visibility(app, mode):
    select_mode(app, mode)
    assert app.old_label.cget("text") == OLD_LABEL[mode]
    if mode == "one_folder":
        assert app._new_row.winfo_manager() == ""
    else:
        assert app.new_label.cget("text") == NEW_LABEL[mode]
        assert app._new_row.winfo_manager() == "pack"


def test_new_row_comes_back_directly_after_old_row(app):
    select_mode(app, "folders")
    select_mode(app, "one_folder")
    select_mode(app, "folders")
    siblings = app._old_row.master.pack_slaves()
    assert siblings.index(app._new_row) == siblings.index(app._old_row) + 1


def test_old_checkbox_scope_frame_and_ext_frame_removed(app):
    assert not hasattr(app, "scope_frame")
    assert not hasattr(app, "_ext_frame")

    def texts(w):
        out = []
        for c in w.winfo_children():
            try:
                out.append(str(c.cget("text")))
            except Exception:
                pass
            out.extend(texts(c))
        return out

    all_text = texts(app.root)
    assert "Compare folders" not in " ".join(all_text)
    assert "File Selection" not in all_text


@pytest.mark.parametrize("var,value", [("folder_mode", True), ("folder_scope", "one")])
def test_direct_var_set_then_layout_syncs_buttons(app, var, value):
    getattr(app, var).set(value)
    if var == "folder_scope":
        app.folder_mode.set(True)
    app._update_folder_layout()
    expected = "one_folder" if app.folder_scope.get() == "one" else "folders"
    assert app.compare_mode.get() == expected


def test_direct_var_set_back_to_files(app):
    select_mode(app, "one_folder")
    app.folder_mode.set(False)
    app._update_folder_layout()
    assert app.compare_mode.get() == "files"


def test_files_to_folders_clears_paths(app):
    app.old_file_path.set("a.txt")
    app.new_file_path.set("b.txt")
    select_mode(app, "folders")
    assert app.old_file_path.get() == "" and app.new_file_path.get() == ""


def test_files_to_one_folder_clears_paths(app):
    app.old_file_path.set("a.txt")
    app.new_file_path.set("b.txt")
    select_mode(app, "one_folder")
    assert app.old_file_path.get() == "" and app.new_file_path.get() == ""


def test_folders_to_files_clears_paths(app):
    select_mode(app, "folders")
    app.old_file_path.set("dirA")
    app.new_file_path.set("dirB")
    select_mode(app, "files")
    assert app.old_file_path.get() == "" and app.new_file_path.get() == ""


def test_one_folder_to_files_clears_paths(app):
    select_mode(app, "one_folder")
    app.old_file_path.set("dirA")
    select_mode(app, "files")
    assert app.old_file_path.get() == "" and app.new_file_path.get() == ""


def test_two_to_one_keeps_paths(app):
    select_mode(app, "folders")
    app.old_file_path.set("dirA")
    app.new_file_path.set("dirB")
    select_mode(app, "one_folder")
    assert app.old_file_path.get() == "dirA"
    assert app.new_file_path.get() == "dirB"


def test_one_to_two_keeps_paths(app):
    select_mode(app, "one_folder")
    app.old_file_path.set("dirA")
    app.new_file_path.set("dirB")
    select_mode(app, "folders")
    assert app.old_file_path.get() == "dirA"
    assert app.new_file_path.get() == "dirB"


def test_reselecting_same_mode_keeps_paths(app):
    app.old_file_path.set("a.txt")
    app.new_file_path.set("b.txt")
    select_mode(app, "files")
    assert app.old_file_path.get() == "a.txt"
    assert app.new_file_path.get() == "b.txt"


def test_pick_single_folder_sets_one_folder_and_starts(app, dialogs, monkeypatch, tmp_path):
    started = []
    monkeypatch.setattr(app, "_start_comparison", lambda: started.append(1))
    dialogs["returns"]["askdirectory"] = str(tmp_path)
    app.old_file_path.set("stale.txt")
    app.new_file_path.set("stale2.txt")
    app._pick_single_folder()
    assert len(dialogs["askdirectory"]) == 1
    assert app.compare_mode.get() == "one_folder"
    assert (app.folder_mode.get(), app.folder_scope.get()) == MODES["one_folder"]
    assert app.old_file_path.get() == str(tmp_path)
    assert app.new_file_path.get() == ""
    assert app.old_label.cget("text") == "Folder"
    assert app._new_row.winfo_manager() == ""
    assert started == [1]


def test_pick_single_folder_cancel_changes_nothing(app, dialogs, monkeypatch):
    started = []
    monkeypatch.setattr(app, "_start_comparison", lambda: started.append(1))
    dialogs["returns"]["askdirectory"] = ""
    app._pick_single_folder()
    assert app.compare_mode.get() == "files"
    assert (app.folder_mode.get(), app.folder_scope.get()) == MODES["files"]
    assert started == []


def test_pick_single_folder_busy_guard(app, dialogs, monkeypatch):
    app._busy = True
    started = []
    monkeypatch.setattr(app, "_start_comparison", lambda: started.append(1))
    app._pick_single_folder()
    assert dialogs["askdirectory"] == []
    assert started == []


def test_single_folder_button_always_enabled(app):
    assert "disabled" not in app.single_folder_btn.state()
    for mode in MODES:
        select_mode(app, mode)
        assert "disabled" not in app.single_folder_btn.state()
    app._set_busy(True)
    assert "disabled" not in app.single_folder_btn.state()
    app._set_busy(False)
    assert "disabled" not in app.single_folder_btn.state()


def test_collapsed_bar_built_but_not_packed(app):
    assert app.collapsed_bar.winfo_manager() == ""
    assert not app.collapsed_bar.winfo_ismapped()
    for name in ("bar_files_var", "bar_enc_var", "bar_options_var", "bar_enc_label",
                 "change_btn", "compare_again_btn"):
        assert hasattr(app, name), name
    assert app.change_btn.master is app.collapsed_bar
    assert app.compare_again_btn.master is app.collapsed_bar
    assert app.collapsed_bar.master is app.header_bar
    assert callable(app._expand_input) and callable(app._compare_again)


def test_mode_frame_packed_in_header(app):
    assert app.mode_frame.winfo_manager() == "pack"
    assert app.mode_frame.master is app.header_bar


# --- _validate_inputs unchanged for each mode (AC-10) ---

def _validate(app, dialogs):
    before = len(dialogs["showerror"])
    ok = app._validate_inputs()
    return ok, [c[0] for c in dialogs["showerror"][before:]]


@pytest.mark.parametrize("mode", list(MODES))
def test_validate_empty_paths_rejected(app, dialogs, mode):
    select_mode(app, mode)
    ok, msgs = _validate(app, dialogs)
    assert not ok
    assert len(msgs) == 1 and "Please select" in msgs[0][1]


def test_validate_files_mode_ok(app, dialogs, tmp_path):
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("x\n", encoding="utf-8")
    b.write_text("y\n", encoding="utf-8")
    select_mode(app, "files")
    app.old_file_path.set(str(a))
    app.new_file_path.set(str(b))
    ok, msgs = _validate(app, dialogs)
    assert ok and msgs == []


def test_validate_two_folders_ok_and_one_folder_ok(app, dialogs, tmp_path):
    d1 = tmp_path / "d1"
    d2 = tmp_path / "d2"
    d1.mkdir()
    d2.mkdir()
    select_mode(app, "folders")
    app.old_file_path.set(str(d1))
    app.new_file_path.set(str(d2))
    ok, msgs = _validate(app, dialogs)
    assert ok and msgs == []
    select_mode(app, "one_folder")
    ok, msgs = _validate(app, dialogs)
    assert ok and msgs == []
