"""Shared fixtures. Tk-based fixtures skip when no display is available."""
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox

import pytest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import text_compare_tool_new as appmod  # noqa: E402


@pytest.fixture(scope="session")
def appmodule():
    return appmod


_NO_DISPLAY_MARKERS = ("no display name", "couldn't connect to display", "display not set")


def _make_tk_root(attempts=6, delay=0.5):
    """Create a Tk root. Creating/destroying hundreds of interpreters on Windows sporadically fails with
    "Can't find a usable init.tcl" (transient file-access failure while Tcl loads its library), so retry.
    Skip only when there is genuinely no display; any other persistent failure must fail the test."""
    last = None
    for _ in range(attempts):
        try:
            return tk.Tk()
        except tk.TclError as e:
            if any(m in str(e).lower() for m in _NO_DISPLAY_MARKERS):
                pytest.skip(f"no display available: {e}")
            last = e
            time.sleep(delay)
    raise last


@pytest.fixture
def make_tk_root():
    """Factory for tests that need a second Tk root (same retry/skip rules as tk_root)."""
    return _make_tk_root


@pytest.fixture
def tk_root():
    root = _make_tk_root()
    root.withdraw()
    try:
        yield root
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass


@pytest.fixture
def dialogs(monkeypatch):
    """Mock messagebox/filedialog; calls are recorded in the returned dict."""
    calls = {"showinfo": [], "showwarning": [], "showerror": [],
             "askyesno": [], "askopenfilename": [], "asksaveasfilename": [],
             "askdirectory": []}
    returns = {"askyesno": True, "askopenfilename": "", "asksaveasfilename": "",
               "askdirectory": ""}

    def make(name):
        def fake(*args, **kwargs):
            calls[name].append((args, kwargs))
            return returns.get(name)
        return fake

    for n in ("showinfo", "showwarning", "showerror", "askyesno"):
        monkeypatch.setattr(messagebox, n, make(n))
    for n in ("askopenfilename", "asksaveasfilename", "askdirectory"):
        monkeypatch.setattr(filedialog, n, make(n))
    calls["returns"] = returns
    return calls


@pytest.fixture
def app(tk_root, dialogs):
    a = appmod.TextComparisonApp(tk_root)
    try:
        yield a
    finally:
        try:
            tk_root.after_cancel(a._after_id)
        except Exception:
            pass
        # stop any worker thread politely
        try:
            a._cancel.set()
        except Exception:
            pass
        for t in threading.enumerate():
            if t is not threading.current_thread() and t.name.startswith("compare"):
                t.join(timeout=2)
