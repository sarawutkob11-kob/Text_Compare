"""A closed dialog must be freed at once, on the main thread. If a reference cycle keeps it alive, a garbage
collection in any worker thread frees its tk variables there: "Variable.__del__ ... main thread is not in main
loop" on stderr. All data is synthetic."""
import gc
import sys
import threading
import weakref
from types import SimpleNamespace

import pytest

import text_compare_tool_new as m
from test_stats_worker import compare


@pytest.fixture
def unraisable(monkeypatch):
    """Errors raised in __del__ (as text: keeping the object itself would keep the variable alive)."""
    errors = []
    monkeypatch.setattr(sys, "unraisablehook", lambda u: errors.append(repr(u.exc_value)))
    return errors


@pytest.fixture
def manual_gc():
    """No automatic collection: one on the main thread would hide a cycle."""
    gc.collect()  # leftovers of earlier tests
    gc.disable()
    yield
    gc.enable()


def collect_in_worker():
    t = threading.Thread(target=gc.collect)
    t.start()
    t.join()


def folder_dialog(root, tmp_path):
    res = compare(tmp_path, ["a", "b", "c"], ["a", "B", "c"])
    d = m.FolderResultDialog(SimpleNamespace(root=root), {
        "entries": [{"name": "f.txt", "status": "diff", "res": res}, {"name": "g.txt", "status": "only_old"}],
        "compared": 1, "single": False, "old_dir": "C:/fake/old", "new_dir": "C:/fake/new"})
    root.update()
    return d


@pytest.mark.parametrize("close", ["window", "root"])
def test_closed_folder_window_is_not_left_to_the_gc(tk_root, tmp_path, manual_gc, unraisable, close):
    d = folder_dialog(tk_root, tmp_path)
    assert d.blocks  # the preview was shown
    (d.top if close == "window" else tk_root).destroy()
    ref = weakref.ref(d)
    del d
    alive = ref() is not None
    collect_in_worker()
    assert unraisable == []
    assert not alive


def test_folder_window_closed_while_its_preview_is_calculated(tk_root, tmp_path, manual_gc, unraisable, monkeypatch):
    started, release, threads = threading.Event(), threading.Event(), []
    real = m.folder_preview_worker

    def gated(*args):
        threads.append(threading.current_thread())
        started.set()
        release.wait(10)
        real(*args)

    monkeypatch.setattr(m, "folder_preview_worker", gated)
    monkeypatch.setattr(m, "sbs_run_inline", lambda res: False)
    d = folder_dialog(tk_root, tmp_path)
    try:
        assert started.wait(10) and d._preview_running
        d.top.destroy()
        ref = weakref.ref(d)
        del d
        alive = ref() is not None
        collect_in_worker()
    finally:
        release.set()
    threads[0].join(10)
    assert unraisable == []
    assert not alive


def test_closed_filter_window_is_not_left_to_the_gc(app, manual_gc, unraisable):
    d = m.FilterConfigDialog(app.root, app)
    app.root.update()
    d.dialog.destroy()
    ref = weakref.ref(d)
    del d
    alive = ref() is not None
    collect_in_worker()
    assert unraisable == []
    assert not alive
