"""Shared fixtures. Tk-based fixtures skip when no display is available."""
import os
import sys
import threading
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


@pytest.fixture
def tk_root():
    try:
        root = tk.Tk()
    except tk.TclError as e:
        pytest.skip(f"no display available: {e}")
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
