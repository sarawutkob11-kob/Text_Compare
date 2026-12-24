"""O2: Clear Results must return to the start screen (view key hidden, card full height)."""
import time


def _show(app, w=1100, h=900):
    app.root.geometry(f"{w}x{h}+-3000+-3000")
    app.root.deiconify()
    app.root.update()
    app.root.update_idletasks()


def _pump(app, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        app.root.update()
        if not app._busy and app._q.empty():
            app.root.update()
            return
        time.sleep(0.02)
    raise AssertionError("timeout waiting for compare to finish")


def test_clear_results_returns_to_start_screen(app, tmp_path):
    old = tmp_path / "old.txt"
    new = tmp_path / "new.txt"
    old.write_text("a\nb\nc\n", encoding="utf-8")
    new.write_text("a\nB\nc\n", encoding="utf-8")
    _show(app)
    initial_h = app.input_card.winfo_height()
    assert app._results_view_state() == ("hidden",)

    app.folder_mode.set(False)
    app.folder_scope.set("two")
    app.old_file_path.set(str(old))
    app.new_file_path.set(str(new))
    app.compare_btn.invoke()
    _pump(app)
    assert app._input_collapsed is True

    app._clear_results()
    app.root.update()
    app.root.update_idletasks()

    assert app._results_view_key == ("hidden",)
    assert not app.results_placeholder.winfo_ismapped()
    assert app.input_card.winfo_height() == initial_h
