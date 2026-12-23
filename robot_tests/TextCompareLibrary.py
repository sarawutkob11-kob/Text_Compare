# -*- coding: utf-8 -*-
"""Robot Framework keywords for Text Compare (text_compare_tool_new.py).

The keywords drive the real program through its own widgets, in the same
process, in an isolated temporary folder:

* every test gets a fresh temp folder (``%TEMP%/textcompare_robot_*``) that holds
  the fake sample files and every file the program exports; it is deleted when
  the test ends.  Real user files are never read;
* ``messagebox`` / ``filedialog`` are patched (answered by the test, calls are
  recorded) so no modal window can block the run;
* the Tk event loop is pumped with ``update()`` + a timeout, never an endless
  ``mainloop()``.

The program does not know this library (AC-44): nothing here is imported by
``text_compare_tool_new.py``.
"""
import html as _html
import os
import re
import shutil
import sys
import tempfile
import time
import tkinter as tk
import zipfile
from tkinter import filedialog, messagebox, ttk

from robot.api import logger
from robot.api.deco import keyword, library

try:  # sharp screenshots: real pixel coordinates on high-DPI screens
    import ctypes as _ctypes

    _ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

ROBOT_DIR = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.abspath(os.path.join(ROBOT_DIR, ".."))
for _p in (APP_DIR, ROBOT_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import text_compare_tool_new as appmod  # noqa: E402
import textcompare_sampledata as sample  # noqa: E402
from visual_keywords import VisualFidelityKeywords  # noqa: E402

# widgets/buttons/variables the keywords may name (kept as whitelists so a typo in a
# .robot file fails with a clear message instead of an AttributeError)
VISIBLE_PARTS = ("options_panel", "input_card", "collapsed_bar", "notebook",
                 "results_bar", "results_placeholder", "mode_frame", "_new_row")
BUTTONS = ("compare_btn", "cancel_btn", "export_btn", "export_tab_btn", "compare_again_btn",
           "change_btn", "folder_btn", "options_toggle_btn", "single_folder_btn")


def _grab_window_png(hwnd, width, height, path):
    """Capture one window (even if other windows cover it) to a PNG file.

    Uses Windows PrintWindow + GDI and writes the PNG with zlib (no PIL needed).
    """
    import ctypes
    import struct
    import zlib
    from ctypes import wintypes

    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
    screen_dc = user32.GetDC(0)
    mem_dc = gdi32.CreateCompatibleDC(screen_dc)
    bitmap = gdi32.CreateCompatibleBitmap(screen_dc, width, height)
    gdi32.SelectObject(mem_dc, bitmap)
    PW_RENDERFULLCONTENT = 2
    user32.PrintWindow(wintypes.HWND(hwnd), mem_dc, PW_RENDERFULLCONTENT)

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
            ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
            ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
            ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
            ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD),
        ]

    header = BITMAPINFOHEADER()
    header.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    header.biWidth, header.biHeight = width, -height  # top-down rows
    header.biPlanes, header.biBitCount = 1, 32
    buffer = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(mem_dc, bitmap, 0, height, buffer, ctypes.byref(header), 0)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(mem_dc)
    user32.ReleaseDC(0, screen_dc)

    bgra = buffer.raw
    rgb = bytearray(width * height * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = bgra[2::4], bgra[1::4], bgra[0::4]
    stride = width * 3
    raw = b"".join(b"\x00" + bytes(rgb[r * stride:(r + 1) * stride]) for r in range(height))

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def _window_handle_and_size(widget):
    """(hwnd, width, height) of a Tk toplevel incl. its title bar."""
    import ctypes
    from ctypes import wintypes

    rect = wintypes.RECT()
    hwnd = int(widget.wm_frame(), 16)
    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return hwnd, rect.right - rect.left, rect.bottom - rect.top


def _walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from _walk(child)


def _text_of(widget):
    try:
        return str(widget.cget("text"))
    except tk.TclError:
        return ""


def _truthy(value):
    return str(value).strip().lower() in ("true", "1", "yes", "on")


@library(scope="TEST", auto_keywords=False)
class TextCompareLibrary(VisualFidelityKeywords):
    def __init__(self):
        self.workdir = None
        self.root = None
        self.app = None
        self.messages = []  # (kind, title, message), also tk-error entries
        self.save_path = None
        self.save_dialog_names = []
        self.open_paths = []  # answers of askopenfilename, popped one by one
        self.dir_paths = []  # answers of askdirectory
        self.sample_old = self.sample_new = None
        self.sample_old_dir = self.sample_new_dir = None
        self.big_old = self.big_new = None
        self._patched = {}
        self._shot_no = 0

    # ------------------------------------------------------------ plumbing
    def _grab_png(self, hwnd, width, height, path):
        _grab_window_png(hwnd, width, height, path)

    def _frame_info(self, widget):
        """(hwnd, width, height, left, top) of the toplevel frame, in physical pixels."""
        import ctypes
        from ctypes import wintypes

        rect = wintypes.RECT()
        hwnd = int(widget.wm_frame(), 16)
        ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
        return hwnd, rect.right - rect.left, rect.bottom - rect.top, rect.left, rect.top

    def _patch(self, obj, name, value):
        self._patched.setdefault((obj, name), getattr(obj, name))
        setattr(obj, name, value)

    def _install_patches(self):
        def record(kind):
            def _f(title=None, message=None, **_kw):
                self.messages.append((kind, title, message))
                logger.info(f"[{kind}] {title}: {message}")
                return "ok"
            return _f

        def ask(kind):
            def _f(title=None, message=None, **_kw):
                self.messages.append((kind, title, message))
                logger.info(f"[{kind}] {title}: {message} -> test answers Yes")
                return True
            return _f

        for kind in ("showinfo", "showwarning", "showerror"):
            self._patch(messagebox, kind, record(kind))
        for kind in ("askyesno", "askokcancel"):
            self._patch(messagebox, kind, ask(kind))

        def save_dialog(**kw):
            self.save_dialog_names.append(kw.get("initialfile"))
            return self.save_path or ""

        def open_dialog(**_kw):
            return self.open_paths.pop(0) if self.open_paths else ""

        def dir_dialog(**_kw):
            return self.dir_paths.pop(0) if self.dir_paths else ""

        self._patch(filedialog, "asksaveasfilename", save_dialog)
        self._patch(filedialog, "askopenfilename", open_dialog)
        self._patch(filedialog, "askdirectory", dir_dialog)

        # FilterConfigDialog calls grab_set(); if another Tk program on this PC holds a
        # modal grab, Windows refuses it. Tests do not need real modality, so ignore that.
        original_grab_set = tk.Misc.grab_set

        def tolerant_grab_set(widget, *args, **kwargs):
            try:
                return original_grab_set(widget, *args, **kwargs)
            except tk.TclError as error:
                if "grab" not in str(error):
                    raise
                return None

        self._patch(tk.Misc, "grab_set", tolerant_grab_set)

    def _restore_patches(self):
        for (obj, name), value in self._patched.items():
            setattr(obj, name, value)
        self._patched.clear()

    def _make_root(self):
        last = None
        for _ in range(6):  # transient "init.tcl" failures happen on Windows
            try:
                return tk.Tk()
            except tk.TclError as error:
                last = error
                time.sleep(0.5)
        raise last

    def _on_tk_error(self, exc, val, tb):
        import traceback

        self.messages.append(("tk-error", type(val).__name__, str(val)))
        logger.warn("Tk callback error: " + "".join(traceback.format_exception(exc, val, tb)))

    def _pump(self, ms):
        """Run the Tk event loop for `ms` ms with update() (never an endless mainloop)."""
        end = time.time() + ms / 1000.0
        while time.time() < end:
            try:
                self.root.update()
            except tk.TclError:
                return
            time.sleep(0.02)

    def _toplevels(self):
        return [w for w in _walk(self.root) if isinstance(w, tk.Toplevel)]

    def _find_toplevel(self, title_part):
        for top in reversed(self._toplevels()):
            try:
                if top.winfo_exists() and title_part.lower() in str(top.title()).lower():
                    return top
            except tk.TclError:
                pass
        return None

    def _wait_for_toplevel(self, title_part, timeout=5.0):
        end = time.time() + timeout
        while time.time() < end:
            top = self._find_toplevel(title_part)
            if top is not None:
                return top
            self._pump(100)
        raise AssertionError(f"Window '{title_part}' did not open within {timeout} s")

    def _find_button(self, container, label):
        for w in _walk(container):
            if isinstance(w, (tk.Button, ttk.Button)) and label.lower() in _text_of(w).lower():
                return w
        raise AssertionError(f"Button '{label}' not found")

    def _after_dialog(self, predicate, action):
        """Schedule `action(dialog)` for a modal dialog that a button opens with wait_window()."""

        def attempt(tries=50):
            for top in reversed(self._toplevels()):
                try:
                    if top.winfo_exists() and predicate(top):
                        action(top)
                        return
                except tk.TclError:
                    pass
            if tries:
                self.root.after(100, lambda: attempt(tries - 1))
            else:
                self.messages.append(("tk-error", "dialog", "dialog never opened"))

        self.root.after(150, attempt)

    @staticmethod
    def _has_title(text_value):
        return lambda top: text_value.lower() in str(top.title()).lower()

    def _inside_workdir(self, path):
        base = os.path.normcase(os.path.realpath(self.workdir))
        real = os.path.normcase(os.path.realpath(path))
        return real == base or real.startswith(base + os.sep)

    def _need_app(self):
        if self.app is None:
            raise AssertionError("The program is not open (use the open-program keyword first)")

    def _part(self, name, allowed):
        if name not in allowed:
            raise AssertionError(f"Unknown name '{name}'; use one of {list(allowed)}")
        return getattr(self.app, name)

    # ---------------------------------------------------------- lifecycle
    @keyword("เปิดโปรแกรม")
    def open_app(self):
        """Create the temp folder, install patches, start the real app on a visible window."""
        self.workdir = tempfile.mkdtemp(prefix="textcompare_robot_")
        if not self._inside_workdir(self.workdir) or not self.workdir.startswith(tempfile.gettempdir()):
            raise AssertionError(f"workdir must be under the system temp folder: {self.workdir}")
        logger.info(f"Test folder: {self.workdir}")
        self._install_patches()
        self.root = self._make_root()
        self.root.geometry("1280x800+40+40")
        self.root.report_callback_exception = self._on_tk_error
        self.app = appmod.TextComparisonApp(self.root)
        self._pump(300)

    @keyword("ปิดโปรแกรม")
    def close_app(self):
        """Test teardown: screenshot first (pass or fail), stop timers, destroy, clean up."""
        errors = [m for m in self.messages if m[0] == "tk-error"]
        if self.root is not None:
            self.take_screenshot("หน้าจอตอนจบเทส")
        self._stop_app()
        self._restore_patches()
        if self.workdir:
            shutil.rmtree(self.workdir, ignore_errors=True)
        if errors:
            raise AssertionError(f"Program raised errors during the test: {errors}")

    def _stop_app(self):
        if self.root is None:
            return
        try:
            self.wait_until_idle(timeout=20)
        except Exception:
            pass
        try:
            self.app._cancel.set()
        except Exception:
            pass
        try:
            for after_id in self.root.tk.splitlist(self.root.tk.call("after", "info")):
                try:
                    self.root.tk.call("after", "cancel", str(after_id))
                except tk.TclError:
                    pass
        except tk.TclError:
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        self.root = None
        self.app = None

    @keyword("รอ ${seconds} วินาที")
    def wait_seconds(self, seconds):
        self._pump(float(seconds) * 1000)

    @keyword("รอจนเปรียบเทียบเสร็จ")
    def wait_until_idle(self, timeout=30):
        """Pump until the app is no longer busy, then 300 ms more so results render and collapse."""
        self._pump(200)
        end = time.time() + float(timeout)
        while self.app._busy:
            if time.time() > end:
                self.take_screenshot("ยังไม่เสร็จตาม timeout")
                raise AssertionError(f"The program is still busy after {timeout} s")
            self._pump(150)
        self._pump(300)

    # -------------------------------------------------------- screenshots
    @keyword("ถ่ายภาพหน้าจอ")
    def take_screenshot(self, title="ภาพหน้าจอ"):
        """Capture the main window and every open dialog into log.html (AC-54).

        Saved under ${OUTPUT DIR}/screenshots/. A failure only logs a warning.
        """
        from robot.libraries.BuiltIn import BuiltIn

        if self.root is None:
            return
        try:
            self._pump(250)
            windows = [self.root] + [
                t for t in self._toplevels() if t.winfo_exists() and t.winfo_ismapped()
            ]
            out_dir = BuiltIn().get_variable_value("${OUTPUT DIR}")
            test_name = BuiltIn().get_variable_value("${TEST NAME}") or "suite"
            short = re.sub(r"[^A-Za-z0-9_]+", "_", test_name).strip("_")[:60] or "test"
            shot_dir = os.path.join(out_dir, "screenshots")
            os.makedirs(shot_dir, exist_ok=True)

            parts = [f"<b>{_html.escape(title)}</b>"]
            for window in windows:
                self._shot_no += 1
                name = f"{short}_{self._shot_no}.png"
                hwnd, width, height = _window_handle_and_size(window)
                _grab_window_png(hwnd, width, height, os.path.join(shot_dir, name))
                label = "หน้าหลัก" if window is self.root else str(window.title())
                size = 900 if window is self.root else 640
                parts.append(
                    f'<div style="margin-top:6px;color:#555">หน้าต่าง: {_html.escape(label)}</div>'
                    f'<a href="screenshots/{name}"><img src="screenshots/{name}" '
                    f'width="{size}" style="border:1px solid #ccc"></a>'
                )
            logger.info("".join(parts), html=True)
        except Exception as error:
            logger.warn(f"Screenshot failed: {error}")

    # ------------------------------------------------------ sample files
    @keyword("สร้างไฟล์ตัวอย่างคู่ที่ต่างกัน")
    def make_sample_files(self):
        """Create old/new CSV in the temp folder; returns (old, new).

        Known diff: changed=3, removed=2, added=1 (total 6), see textcompare_sampledata.
        """
        self.sample_old, self.sample_new = sample.make_sample_pair(self.workdir)
        return self.sample_old, self.sample_new

    @keyword("สร้างโฟลเดอร์ตัวอย่าง")
    def make_sample_folders(self):
        """Create old/ and new/ (same, diff, only_old, only_new); returns (old_dir, new_dir)."""
        self.sample_old_dir, self.sample_new_dir = sample.make_sample_folders(self.workdir)
        return self.sample_old_dir, self.sample_new_dir

    @keyword("สร้างไฟล์ใหญ่สำหรับ Cancel")
    def make_big_files(self, lines=400000):
        """Create two big files (default 400,000 lines) so Compare is still busy when Cancel is pressed."""
        self.big_old, self.big_new = sample.make_big_pair(self.workdir, lines=int(lines))
        return self.big_old, self.big_new

    @keyword("ค่าที่คาดไว้ของไฟล์ตัวอย่าง")
    def expected_values(self):
        """Dict with changed/removed/added/total of the sample pair."""
        return {"changed": sample.EXPECTED_CHANGED, "removed": sample.EXPECTED_REMOVED,
                "added": sample.EXPECTED_ADDED, "total": sample.EXPECTED_TOTAL}

    # ---------------------------------------------------------- driving
    @keyword("เลือกโหมด")
    def select_mode(self, mode):
        """mode: files / folders / one_folder (same path as clicking the header radio)."""
        if mode not in ("files", "folders", "one_folder"):
            raise AssertionError(f"Unknown mode '{mode}'")
        self.app.compare_mode.set(mode)
        self.app._on_mode_change()
        self._pump(150)

    def _pick(self, row, value):
        queue = self.dir_paths if self.app.folder_mode.get() else self.open_paths
        queue.append(value)
        self._find_button(row, "Browse").invoke()  # goes through the real _browse
        self._pump(100)

    @keyword("เลือกไฟล์ Original")
    def select_original(self, path):
        """Pick the Original file/folder through its Browse button (dialog answered by the test)."""
        self._pick(self.app._old_row, path)

    @keyword("เลือกไฟล์ New")
    def select_new(self, path):
        self._pick(self.app._new_row, path)

    @keyword("กด Compare")
    def press_compare(self):
        """Invoke Compare; does nothing (like a real click) while the button is disabled."""
        self.app.compare_btn.invoke()
        self._pump(150)

    @keyword("กด Options")
    def press_options(self):
        self.app.options_toggle_btn.invoke()
        self._pump(150)

    @keyword("กด Change files & options")
    def press_change(self):
        self.app.change_btn.invoke()
        self._pump(150)

    @keyword("กด Compare again")
    def press_compare_again(self):
        self.app.compare_again_btn.invoke()
        self._pump(150)

    @keyword("กด Clear Results")
    def press_clear_results(self):
        self._find_button(self.app.results_bar, "Clear Results").invoke()
        self._pump(200)

    @keyword("กด Cancel")
    def press_cancel(self):
        self.app.cancel_btn.invoke()
        self._pump(100)

    @keyword("ตั้งไฟล์ที่จะบันทึกเป็น")
    def set_save_path(self, filename):
        """Answer for the next Save dialog: a file inside the temp folder. Returns the path."""
        self.save_path = os.path.join(self.workdir, os.path.basename(filename))
        if os.path.exists(self.save_path):
            os.remove(self.save_path)
        return self.save_path

    @keyword("กด Export Excel ไปที่")
    def export_excel_to(self, filename):
        """Set the save path in the temp folder, press the results-bar Export button, wait for the worker."""
        self.set_save_path(filename)
        self.app.export_btn.invoke()
        self.wait_until_idle(30)
        return self.save_path

    @keyword("ตั้งค่าตัวเลือก")
    def set_option(self, name, value):
        """Set a Tk variable of the app (e.g. ignore_whitespace True); the app's traces react."""
        var = getattr(self.app, name, None)
        if not isinstance(var, tk.Variable):
            raise AssertionError(f"'{name}' is not a Tk variable of the app")
        if isinstance(var, tk.BooleanVar):
            value = _truthy(value)
        elif isinstance(var, tk.IntVar):
            value = int(value)
        var.set(value)
        self._pump(150)

    @keyword("ตั้งค่าตัวเลือกคืนเป็นค่าเริ่มต้น")
    def reset_option(self, name, value):
        self.set_option(name, value)

    @keyword("กด Compare แล้ว Cancel ระหว่างรัน")
    def compare_then_cancel(self, timeout=30):
        """Press Compare, check the app is still busy, press Cancel, wait for it to go idle (AC-53)."""
        self.app.compare_btn.invoke()
        self._pump(300)
        if not self.app._busy:
            self.take_screenshot("เสร็จก่อนจะกด Cancel")
            raise AssertionError("ไฟล์เล็กเกินไป เพิ่ม lines (the compare finished before Cancel could be pressed)")
        # no screenshot here: it takes seconds and the run could finish before Cancel
        self.app.cancel_btn.invoke()
        self.wait_until_idle(timeout)

    # ----------------------------------------------------------- checks
    @keyword("ส่วนต้องมองเห็น")
    def part_should_be_visible(self, name):
        if not self._part(name, VISIBLE_PARTS).winfo_ismapped():
            raise AssertionError(f"'{name}' should be visible but is not mapped")

    @keyword("ส่วนต้องไม่มองเห็น")
    def part_should_be_hidden(self, name):
        if self._part(name, VISIBLE_PARTS).winfo_ismapped():
            raise AssertionError(f"'{name}' should be hidden but is mapped")

    @keyword("ปุ่มต้องกดได้")
    def button_should_be_enabled(self, name):
        if self._part(name, BUTTONS).instate(["disabled"]):
            raise AssertionError(f"Button '{name}' is disabled, expected enabled")

    @keyword("ปุ่มต้องกดไม่ได้")
    def button_should_be_disabled(self, name):
        if not self._part(name, BUTTONS).instate(["disabled"]):
            raise AssertionError(f"Button '{name}' is enabled, expected disabled")

    @keyword("ตัวแปรต้องเป็น")
    def var_should_be(self, name, expected):
        """Exact text of a Tk variable, e.g. status_var 'Ready' or old_file_path <path>."""
        var = getattr(self.app, name, None)
        if not isinstance(var, tk.Variable):
            raise AssertionError(f"'{name}' is not a Tk variable of the app")
        actual = str(var.get())
        if actual != str(expected):
            raise AssertionError(f"{name} is {actual!r}, expected {expected!r}")

    @keyword("ตัวแปรต้องมีข้อความ")
    def var_should_contain(self, name, *texts):
        var = getattr(self.app, name, None)
        if not isinstance(var, tk.Variable):
            raise AssertionError(f"'{name}' is not a Tk variable of the app")
        actual = str(var.get())
        for t in texts:
            if t not in actual:
                raise AssertionError(f"{name} is {actual!r}, which lacks {t!r}")

    @keyword("ปุ่ม Options ต้องมีข้อความ")
    def options_button_should_contain(self, *texts):
        actual = str(self.app.options_toggle_btn["text"])
        for t in texts:
            if t not in actual:
                raise AssertionError(f"Options button text is {actual!r}, which lacks {t!r}")

    @keyword("จำนวน Options ที่ active ต้องเป็น")
    def options_active_should_be(self, count):
        """Read N from options_badge ('N active', separate from the toggle text) and the collapsed bar var."""
        self._pump(100)
        badge = str(self.app.options_badge["text"])
        found = re.search(r"(\d+) active", badge)
        if not found or int(found.group(1)) != int(count):
            raise AssertionError(f"Options badge says {badge!r}, expected {count} active")
        bar = str(self.app.bar_options_var.get())
        if bar and bar != f"Options: {int(count)} active":
            raise AssertionError(f"bar_options_var is {bar!r}, expected 'Options: {count} active'")

    @keyword("แถบสรุปต้องเป็น")
    def results_bar_should_be(self, changed, removed, added):
        """res_changed_var / res_removed_var / res_added_var carry these counts."""
        checks = (("res_changed_var", f"~ {int(changed):,} changed"),
                  ("res_removed_var", f"\u2212 {int(removed):,} removed"),
                  ("res_added_var", f"+ {int(added):,} added"))
        for name, expected in checks:
            actual = str(getattr(self.app, name).get())
            if actual != expected:
                raise AssertionError(f"{name} is {actual!r}, expected {expected!r}")

    @keyword("แถบสรุปต้องตรงกับไฟล์ตัวอย่าง")
    def results_bar_should_match_sample(self):
        exp = self.expected_values()
        self.results_bar_should_be(exp["changed"], exp["removed"], exp["added"])
        total = str(self.app.res_total_var.get())
        if total != f"{exp['total']:,} differences":
            raise AssertionError(f"res_total_var is {total!r}, expected '{exp['total']} differences'")

    @keyword("จำนวนแถว Differences ต้องเป็น")
    def diff_rows_should_be(self, count):
        actual = len(self.app.diff_tree.get_children())
        if actual != int(count):
            raise AssertionError(f"diff_tree has {actual} rows, expected {count}")

    @keyword("จำนวนแถว Differences ต้องตรงกับไฟล์ตัวอย่าง")
    def diff_rows_should_match_sample(self):
        self.diff_rows_should_be(sample.EXPECTED_TOTAL)

    @keyword("แถบยุบต้องแสดงชื่อไฟล์")
    def collapsed_bar_should_show(self, old_name, new_name):
        actual = str(self.app.bar_files_var.get())
        for name in (old_name, new_name):
            if os.path.basename(name) not in actual:
                raise AssertionError(f"bar_files_var is {actual!r}, lacks {os.path.basename(name)!r}")

    @keyword("ข้อความ messagebox ล่าสุดต้องมี")
    def last_message_should_contain(self, *texts):
        shown = [m for m in self.messages if m[0] != "tk-error"]
        if not shown:
            raise AssertionError("No messagebox was shown")
        message = f"{shown[-1][1]}: {shown[-1][2]}"
        for t in texts:
            if t not in message:
                raise AssertionError(f"{t!r} not in last messagebox: {message}")

    @keyword("ต้องไม่มี messagebox ชนิด")
    def no_message_of_kind(self, kind="showerror"):
        found = [m for m in self.messages if m[0] == kind]
        if found:
            raise AssertionError(f"Unexpected {kind}: {found}")

    @keyword("จำนวน messagebox ที่เด้งขึ้น")
    def message_count(self):
        return len([m for m in self.messages if m[0] != "tk-error"])

    @keyword("ไฟล์ Excel ต้องเปิดด้วย zipfile ได้")
    def xlsx_should_be_valid(self, path=None):
        """The exported file exists inside the temp folder and is a zip with the xlsx structure."""
        path = path or self.save_path
        if not path or not os.path.exists(path):
            raise AssertionError(f"Excel file was not created: {path}")
        if not self._inside_workdir(path):
            raise AssertionError(f"Export was written outside the temp folder: {path}")
        try:
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
                bad = z.testzip()
        except zipfile.BadZipFile as error:
            raise AssertionError(f"{path} is not a valid zip: {error}")
        if bad:
            raise AssertionError(f"Corrupt member in xlsx: {bad}")
        for need in ("[Content_Types].xml", "xl/workbook.xml"):
            if need not in names:
                raise AssertionError(f"{need} missing from xlsx; has {names}")

    # ------------------------------------------------- folder result dialog
    def _folder_dialog(self):
        return self._wait_for_toplevel("Folder Comparison Results", timeout=5.0)

    def _folder_tree(self):
        """The dialog's file table is a ttk.Treeview with columns (name, status text, differences)."""
        for w in _walk(self._folder_dialog()):
            if isinstance(w, ttk.Treeview) and len(w["columns"]) == 3:
                return w
        raise AssertionError("FolderResultDialog has no file table (ttk.Treeview with 3 columns)")

    @keyword("หน้าต่างผลโฟลเดอร์ต้องเปิดอยู่")
    def folder_dialog_should_be_open(self):
        self._folder_dialog()

    @keyword("รายการในหน้าต่างผลโฟลเดอร์")
    def folder_list_items(self):
        tree = self._folder_tree()
        suffix = {"= Identical": "(0)", "! Error": "(error)", "Only in original": "(only in original)",
                  "Only in new": "(only in new)", "No pair": "(no pair)"}
        labels = []
        for iid in tree.get_children():
            name, status, diffs = (str(v) for v in tree.item(iid, "values"))
            if not status.endswith("Different") and status not in suffix:
                raise AssertionError(f"Unknown status text {status!r} in folder table row {name!r}")
            labels.append(f"{name}  ({diffs})" if status.endswith("Different") else f"{name}  {suffix[status]}")
        return labels

    @keyword("รายการในหน้าต่างผลโฟลเดอร์ต้องเป็น")
    def folder_list_should_be(self, *expected):
        """Compare as sets of label lines (order inside the dialog is not asserted)."""
        actual = self.folder_list_items()
        if sorted(actual) != sorted(expected):
            raise AssertionError(f"Folder list is {actual}, expected {list(expected)}")

    @keyword("รายการในหน้าต่างผลโฟลเดอร์ต้องตรงกับโฟลเดอร์ตัวอย่าง")
    def folder_list_should_match_sample(self):
        self.folder_list_should_be(*sample.expected_folder_labels())

    @keyword("เลือกแถวในหน้าต่างผลโฟลเดอร์")
    def select_folder_dialog_row(self, name):
        """Select the row `name` in the folder dialog and remember its 'Open in main window' button (T20)."""
        top = self._folder_dialog()
        tree = self._folder_tree()
        for iid in tree.get_children():
            if str(tree.item(iid, "values")[0]) == name:
                tree.selection_set(iid)
                self._pump(150)
                self._open_main_btn = self._find_button(top, "Open in main window")
                return
        raise AssertionError(f"No row named {name!r} in the folder dialog")

    @keyword("กด Open in main window ทันที")
    def press_open_in_main_now(self):
        """Press the remembered button at once (no pumping before), so a running task is still running.

        The program must be busy at the moment of the click; otherwise the test is invalid (too fast).
        """
        busy = self.app._busy
        self._open_main_btn.invoke()
        if not busy:
            raise AssertionError("The task had already finished before the click; use bigger files")
        # no pumping: a progress message from the worker would overwrite the hint in the status bar

    @keyword("กด Compare แล้วตรวจทันทีโดยไม่รอ")
    def press_compare_no_wait(self):
        """Invoke Compare without pumping the event loop, so the run is still in progress afterwards (T20)."""
        self.app.compare_btn.invoke()
        if not self.app._busy:
            raise AssertionError("Compare did not start a task (the program is not busy)")

    @keyword("โปรแกรมต้องกำลังทำงานอยู่")
    def app_should_be_busy(self):
        if not self.app._busy:
            raise AssertionError("The program should be busy but is idle (status: %r)" % self.app.status_var.get())

    @keyword("โปรแกรมต้องไม่ทำงานอยู่")
    def app_should_be_idle(self):
        if self.app._busy:
            raise AssertionError("The program should be idle but is busy")

    @keyword("แถบสรุปผลไฟล์ต้องว่าง")
    def file_results_bar_should_be_empty(self):
        """Results-bar numbers are empty, no result is stored and the diff table has no rows (T20)."""
        for name in ("res_total_var", "res_changed_var", "res_removed_var", "res_added_var", "res_time_var"):
            actual = str(getattr(self.app, name).get())
            if actual != "":
                raise AssertionError(f"{name} is {actual!r}, expected empty")
        if self.app.result is not None:
            raise AssertionError("app.result should be None")
        if self.app.diff_tree.get_children():
            raise AssertionError("diff_tree still has rows")

    @keyword("ปิดหน้าต่างผลโฟลเดอร์")
    def close_folder_dialog(self):
        top = self._find_toplevel("Folder Comparison Results")
        if top is not None:
            top.destroy()
        self._pump(100)

    @keyword("ปิดหน้าต่างย่อยทั้งหมด")
    def close_toplevels(self):
        for top in self._toplevels():
            try:
                top.destroy()
            except tk.TclError:
                pass
        self._pump(100)
