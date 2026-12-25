# -*- coding: utf-8 -*-
"""Keywords of suite 06_visual_fidelity (T19, AC-69/AC-70): the app's real pixels against design §12.

``VisualFidelityKeywords`` is a mixin of ``TextCompareLibrary``; it needs ``self.root``, ``self.app``,
``self.workdir``, ``self._pump``, ``self._grab_png`` and ``self._frame_info`` from it.

How a check works: the screen is opened at the mockup size (logical px x ui scale), the client area is
captured with PrintWindow, and every check reads pixels of that capture at the widget's
``winfo_rootx/rooty`` position.  A failed check = the app does not match the design.

Widget references (``ref``):
    name                     attribute of the app            ``compare_btn``
    name.#i                  i-th child                      ``mode_frame.#0``
    grid:root:col            widget in grid row 0 / column   ``grid:options_panel:1``
    var:root:varname         label/widget whose textvariable is that app variable
    text:root:string         first descendant whose text is exactly string
    style:root:StyleName     first descendant with that ttk style
    cls:root:TClass[:state]  first descendant of a widget class (optionally in a ttk state)
"""
import os
import shutil
import time
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from robot.api import logger
from robot.api.deco import keyword

import text_compare_tool_new as appmod
import visual_compare as vc

# logical (CSS px at 96 dpi) window sizes of the mockups (design 12.5 / T19)
SCREEN_SIZES = {"start": (1200, 760), "options": (1200, 760), "results": (1200, 900),
                "folder": (1200, 820), "filters": (960, 680), "filters_nosel": (960, 680)}
MOCKUP_FILES = {"start": "B-Start.png", "options": "B-StartOptions.png", "results": "B-Results.png",
                "folder": "Folder.png", "filters": "Filters.png"}
# folder with the mockup PNGs; the MOCKUP_DIR robot variable overrides it
DEFAULT_MOCKUP_DIR = (os.environ.get("TEXTCOMPARE_MOCKUP_DIR")
                      or os.path.join(os.path.dirname(os.path.abspath(__file__)), "mockups"))
RULES = [{"type": "column", "column_pattern": "2", "condition": "equals", "value": "THB", "case_sensitive": False},
         {"type": "column", "column_pattern": "5", "condition": "greater_than", "value": "0", "case_sensitive": False}]


def _walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from _walk(child)


def _tol(value, default):
    return default if value in (None, "") else int(value)


class VisualFidelityKeywords:
    _vshot = None
    _vscreen = None
    _vscale = 1.0
    _vmockup_dir = DEFAULT_MOCKUP_DIR
    _vwin = None  # window the capture belongs to (root or a dialog's toplevel)
    _vobj = None  # object whose attributes the widget refs name (the app or a dialog)

    # ------------------------------------------------------------ plumbing
    def _px(self, logical):
        return max(1, int(round(float(logical) * self._vscale)))

    def _resolve(self, ref):
        app = self._vobj or self.app
        if ":" in ref:
            kind, root_ref, arg = (ref.split(":", 2) + [""])[:3]
            root = self._resolve(root_ref)
            if kind == "pane":
                return root.nametowidget(root.panes()[int(arg)])
            if kind == "grid":
                found = root.grid_slaves(row=0, column=int(arg))
                if found:
                    return found[0]
            else:
                for w in _walk(root):
                    if kind == "var":
                        try:
                            if str(w.cget("textvariable")) == str(getattr(app, arg)):
                                return w
                        except tk.TclError:
                            pass
                    elif kind == "has":
                        try:
                            if arg in str(w.cget("text")):
                                return w
                        except tk.TclError:
                            pass
                    elif kind == "text":
                        try:
                            if str(w.cget("text")) == arg:
                                return w
                        except tk.TclError:
                            pass
                    elif kind == "style":
                        try:
                            if str(w.cget("style")) == arg:
                                return w
                        except tk.TclError:
                            pass
                    elif kind == "cls":
                        cls, _, state = arg.partition(":")
                        if w.winfo_class() == cls:
                            if not state or (isinstance(w, ttk.Widget) and w.instate([state])):
                                return w
            raise AssertionError(f"widget '{ref}' not found")
        obj = app
        for part in ref.split("."):
            if part.startswith("#"):
                obj = obj.winfo_children()[int(part[1:])]
            else:
                if not hasattr(obj, part):
                    raise AssertionError(f"widget '{ref}': no attribute '{part}'")
                obj = getattr(obj, part)
        return obj

    def _box(self, ref, require_mapped=True):
        w = self._resolve(ref) if isinstance(ref, str) else ref
        self.root.update_idletasks()
        if require_mapped and not w.winfo_ismapped():
            raise AssertionError(f"'{ref}' is not on screen")
        win = self._vwin or self.root
        return (w.winfo_rootx() - win.winfo_rootx(), w.winfo_rooty() - win.winfo_rooty(),
                w.winfo_width(), w.winfo_height())

    def _need_shot(self):
        if self._vshot is None:
            raise AssertionError("open a screen first (เปิดจอเพื่อตรวจภาพ)")
        return self._vshot

    def _expect_colour(self, what, actual, expected, tol):
        if vc.dist(actual, vc.hex_rgb(expected)) > tol:
            raise AssertionError(f"{what}: expected {expected.upper()}, actual {vc.rgb_hex(actual)} "
                                 f"(screen {self._vscreen}, tolerance {tol})")

    # ----------------------------------------------------------- open a screen
    @keyword("ตั้งโฟลเดอร์ mockup")
    def set_mockup_dir(self, path):
        self._vmockup_dir = path

    @keyword("เปิดจอเพื่อตรวจภาพ")
    def open_screen_for_visual_check(self, screen):
        """Put the app in the state of a mockup (start/options/results), size it, capture the client area."""
        screen = str(screen).lower()
        if screen not in SCREEN_SIZES:
            raise AssertionError(f"unknown screen {screen!r}")
        app, root = self.app, self.root
        self._vscale = root.winfo_fpixels("1i") / 96.0
        self._vwin, self._vobj = root, None
        w, h = SCREEN_SIZES[screen]
        pw, ph = round(w * self._vscale), round(h * self._vscale)
        if screen in ("folder", "filters", "filters_nosel"):
            return self._open_dialog_screen(screen, pw, ph)
        root.geometry(f"{pw}x{ph}+20+20")  # after __init__ (it sets 85% of the screen)
        self._pump(400)
        app.ignore_whitespace.set(True)
        app.enable_filtering.set(True)
        app._on_filtering_toggle()
        app.filter_configs = [dict(r) for r in RULES]
        app._refresh_options_summary()
        if screen in ("start", "options"):
            app.old_file_path.set(r"D:\exports\loan_balance_20261101.csv")  # never opened (no Compare)
            if screen == "options":
                app.new_file_path.set(r"D:\exports\loan_balance_20261201.csv")
        else:
            old, new = self._make_results_files()
            app.filter_configs = []
            app.enable_filtering.set(False)
            app.old_file_path.set(old)
            app.new_file_path.set(new)
            app._start_comparison()
            end = time.time() + 30
            while app._last_run != "file" and time.time() < end:
                self._pump(100)
            if app._last_run != "file":
                raise AssertionError("the sample compare did not finish")
            app.notebook.select(1)
        self._pump(700)
        self._vscreen = screen
        self._capture(screen)

    def _open_dialog_screen(self, screen, pw, ph):
        app, root = self.app, self.root
        if screen == "folder":
            dlg = self._make_folder_dialog()
            dlg.top.state("normal")
            dlg.top.geometry(f"{pw}x{ph}+20+20")
            dlg.top.update()
            dlg._set_sash(round(421 * self._vscale))
            dlg.top.lift()
            self._vwin, self._vobj = dlg.top, dlg
        else:
            app.filter_configs = [dict(r) for r in RULES] + [
                {"type": "line_contains", "column_pattern": "", "condition": "not_contains", "value": "TEST",
                 "case_sensitive": True}]
            dlg = appmod.FilterConfigDialog(root, app)
            dlg.dialog.geometry(f"{pw}x{ph}+20+20")
            self._pump(300)
            rows = dlg.filter_tree.get_children()
            if screen == "filters":
                dlg.filter_tree.selection_set(rows[0])
            self._vwin, self._vobj = dlg.dialog, dlg
        self._vdialog = dlg
        self._pump(800)
        self._vscreen = screen
        self._capture(screen)

    def _make_folder_dialog(self):
        import threading

        d = os.path.join(self.workdir, "dlg")
        os.makedirs(d, exist_ok=True)
        old = [f"{1000000000 + i},THB,HL01,{i * 50000}.00,0.0125" for i in range(1, 16)]
        new = list(old)
        new[13] = new[13].replace("0.0125", "0.0150")
        new.insert(10, "1000000931,THB,HL02,640000.00,0.0118")
        del new[5]

        def result(tag, o, n):
            po, pn = os.path.join(d, tag + "_old.txt"), os.path.join(d, tag + "_new.txt")
            for path, lines in ((po, o), (pn, n)):
                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write("\n".join(lines) + "\n")
            return appmod.compare_files(self._file_options(po, pn), threading.Event())

        diff = result("loan", old, new)
        same = result("same", ["a", "b"], ["a", "b"])
        entries = [{"name": "loan_balance.csv", "status": "diff", "res": diff}]
        for name, st in (("collateral.csv", "diff"), ("credit_line.csv", "diff"), ("fx_rate.txt", "same"),
                         ("gl_mapping.csv", "same"), ("mitigant.csv", "error"), ("product_master.csv", "diff"),
                         ("old_extract.csv", "only_old"), ("new_segment.csv", "only_new")):
            e = {"name": name, "status": st}
            if st == "diff":
                e["res"] = diff
            elif st == "same":
                e["res"] = same
            elif st == "error":
                e["error"] = "could not be read"
            entries.append(e)
        fres = {"entries": entries, "compared": 12, "elapsed": 9.4, "single": False,
                "old_dir": r"D:\exports\2026-11", "new_dir": r"D:\exports\2026-12"}
        return appmod.FolderResultDialog(self.app, fres)

    @staticmethod
    def _file_options(old, new):
        """Default options dict for compare_files (same keys as the app builds)."""
        return {
            "old_path": str(old), "new_path": str(new),
            "enc_mode": "auto", "enc_old": "utf-8", "enc_new": "utf-8", "enc_both": "utf-8",
            "ignore_ws": False, "ignore_case": False, "context": 3,
            "sort_on": False, "sort_mode": "line", "sort_order": "asc", "sort_col": 1,
            "sort_delim": ",", "filter_on": False, "filters": [], "filter_delim": ",",
            "filter_match": "all", "col_delim": ",",
        }

    def _make_results_files(self):
        hdr = "V_ACCOUNT_NUMBER,V_CCY_CODE,V_PROD_CODE,N_INT_RATE_SPREAD,N_FLOAT_SPREAD"
        old = [hdr] + [f"10000000{i:02d},THB,HL01,0.0125,0.0020" for i in range(1, 300)]
        changed, removed, added_after = (14, 27, 102, 140, 171, 219, 240), (88, 203), (91, 158, 266)
        new = []
        for i, line in enumerate(old):  # i = line index in the file (0 is the header)
            if i in removed:
                continue
            new.append(line.replace("HL01", "HL02") if i in changed else line)
            if i in added_after:
                new.append(f"1000000{900 + i:03d},THB,HL02,0.0150,0.0025")
        a = os.path.join(self.workdir, "loan_balance_20261101.csv")
        b = os.path.join(self.workdir, "loan_balance_20261201.csv")
        for path, lines in ((a, old), (b, new)):
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write("\n".join(lines) + "\n")
        return a, b

    def _capture(self, name):
        self.root.update()
        win = self._vwin or self.root
        win.update()
        hwnd, fw, fh, left, top = self._frame_info(win)
        out_dir = self._visual_dir()
        raw = os.path.join(self.workdir, f"{name}_frame.png")
        self._grab_png(hwnd, fw, fh, raw)
        img = vc.decode_png(raw)
        ox, oy = win.winfo_rootx() - left, win.winfo_rooty() - top
        client = img.crop(ox, oy, win.winfo_width(), win.winfo_height())
        if client.w < 100 or client.h < 100:
            raise AssertionError(f"screen capture failed ({client.w}x{client.h})")
        self._vshot = client
        vc.encode_png(client, os.path.join(out_dir, f"{name}_app.png"))
        logger.info(f"{name}: captured {client.w}x{client.h} px, ui scale {self._vscale:.2f}")

    def _visual_dir(self):
        from robot.libraries.BuiltIn import BuiltIn

        d = os.path.join(BuiltIn().get_variable_value("${OUTPUT DIR}"), "visual")
        os.makedirs(d, exist_ok=True)
        return d

    # --------------------------------------------------------- whole image
    @keyword("ภาพรวมต้องตรงกับ mockup")
    def whole_image_should_match_mockup(self, max_bad_ratio=0.12):
        """Block-wise comparison with the mockup PNG (font rendering tolerated); saves the pair + html."""
        shot = self._need_shot()
        name = MOCKUP_FILES[self._vscreen]
        path = os.path.join(self._vmockup_dir, name)
        if not os.path.isfile(path):
            raise AssertionError(f"mockup image not found: {path}")
        mock = vc.decode_png(path)
        if self._vscreen in ("filters", "filters_nosel"):  # the mockup canvas is 1200x820, the dialog is 960x680 at its top-left
            mock = mock.crop(0, 0, 960, 680)
        res = vc.compare_images(shot, mock, self._vscale)
        if self._vscreen == "results":
            res = self._compare_results_regions(shot, mock, res)
        out = self._visual_dir()
        mock_copy = os.path.join(out, f"{self._vscreen}_mockup.png")
        vc.encode_png(mock, mock_copy)
        vc.encode_png(vc.diff_image(shot, mock, self._vscale), os.path.join(out, f"{self._vscreen}_diff.png"))
        note = (f"cells that differ: {res['bad']}/{res['total']} ({res['ratio']:.1%}), "
                f"limit {float(max_bad_ratio):.0%}; app {shot.w}x{shot.h}px scale {self._vscale:.2f}, "
                f"mockup {mock.w}x{mock.h}px")
        vc.write_pair_html(os.path.join(out, f"{self._vscreen}.html"), f"Visual pair: {self._vscreen}",
                           mock_copy, os.path.join(out, f"{self._vscreen}_app.png"), note)
        logger.info(note)
        if res["ratio"] > float(max_bad_ratio):
            sample = "; ".join(f"cell({c},{r}) app {a} mockup {m}" for c, r, a, m in res["bad_cells"][:6])
            raise AssertionError(f"whole image does not match the mockup: {note}. First cells: {sample}")

    def _compare_results_regions(self, shot, mock, whole):
        """Results screen: design D5 adds the Clear/Folder/Export buttons to the stats bar, so everything
        under it sits ~14 px lower than in the mockup.  Compare (1) the header + stats bar region and
        (2) the table area aligned on the Treeview heading (mockup y=177, scrollbar column cut off, section
        12.9); the strip between (tabs and toolbar) is covered by the token checks."""
        s = self._vscale
        top_app = self._tab_box(0)[1]
        top_mock = 98
        heading_app = self._box("diff_tree")[1]
        heading_mock = 177
        parts = []
        parts.append(vc.compare_images(shot.crop(0, 0, shot.w, top_app), mock.crop(0, 0, mock.w, top_mock), s))
        h = min((shot.h - heading_app) / s, mock.h - heading_mock) - 8
        w_logical = 1160
        parts.append(vc.compare_images(shot.crop(0, heading_app, round(w_logical * s), round(h * s)),
                                       mock.crop(0, heading_mock, w_logical, int(h)), s))
        bad = sum(p["bad"] for p in parts)
        total = sum(p["total"] for p in parts)
        cells = [c for p in parts for c in p["bad_cells"]]
        return {"ratio": bad / max(1, total), "bad": bad, "total": total, "cols": whole["cols"],
                "rows": whole["rows"], "bad_cells": cells}

    # --------------------------------------------------------- generic checks
    @keyword("พื้นของ widget ต้องเป็นสี")
    def fill_should_be(self, ref, expected, tol=3, inset=4):
        """The dominant colour of the widget's inner area (inset logical px from the edge, text ignored)."""
        shot = self._need_shot()
        x, y, w, h = self._box(ref)
        i = self._px(inset)
        colour, frac = vc.dominant(shot, (x + i, y + i, max(1, w - 2 * i), max(1, h - 2 * i)))
        self._expect_colour(f"fill of {ref}", colour, expected, _tol(tol, 3))

    @keyword("พื้นที่จุด")
    def pixel_at_should_be(self, x, y, expected, tol=3):
        """Pixel at logical (x, y) of the client area."""
        shot = self._need_shot()
        px = shot.px(self._px(x), self._px(y))
        self._expect_colour(f"pixel ({x},{y})", px, expected, _tol(tol, 3))

    @keyword("ขอบของ widget ต้องเป็นสี")
    def edge_should_be(self, ref, side, expected, tol=3, offset=0):
        """side l/r/t/b: the outermost pixel line (offset px inside) along the middle 50% of that side."""
        shot = self._need_shot()
        x, y, w, h = self._box(ref)
        o = int(offset)
        if side in ("l", "r"):
            xx = x + o if side == "l" else x + w - 1 - o
            box = (xx, y + h // 4, 1, max(1, h // 2))
        else:
            yy = y + o if side == "t" else y + h - 1 - o
            box = (x + w // 4, yy, max(1, w // 2), 1)
        colour, frac = vc.dominant(shot, box)
        if frac < 0.8:
            raise AssertionError(f"{side} edge of {ref}: not a single line colour (best {vc.rgb_hex(colour)}, "
                                 f"{frac:.0%} of pixels)")
        self._expect_colour(f"{side} edge of {ref}", colour, expected, _tol(tol, 3))

    @keyword("ขอบของ widget ต้องไม่มีเส้น")
    def edge_should_not_be(self, ref, side, not_expected, offset=0, tol=3):
        shot = self._need_shot()
        x, y, w, h = self._box(ref)
        o = int(offset)
        if side in ("l", "r"):
            px = shot.px(x + o if side == "l" else x + w - 1 - o, y + h // 2)
        else:
            px = shot.px(x + w // 2, y + o if side == "t" else y + h - 1 - o)
        if vc.dist(px, vc.hex_rgb(not_expected)) <= int(tol):
            raise AssertionError(f"{side} edge of {ref} is {vc.rgb_hex(px)} but should not be {not_expected.upper()}")

    @keyword("มุมของ widget ต้องโค้ง")
    def corner_should_be_rounded(self, ref, corner, border, radius=3):
        """The corner pixel must not be the border colour, and the border starts ~radius px along each edge."""
        shot = self._need_shot()
        x, y, w, h = self._box(ref)
        cx = x if "l" in corner else x + w - 1
        cy = y if "t" in corner else y + h - 1
        px = shot.px(cx, cy)
        if vc.dist(px, vc.hex_rgb(border)) <= 8:
            raise AssertionError(f"{corner} corner of {ref} is {vc.rgb_hex(px)} = the border colour {border.upper()}: "
                                 f"the corner is square, expected radius {radius}")
        r = self._px(radius)
        sx = cx + (r if "l" in corner else -r)
        sy = cy
        edge = shot.px(sx, sy)
        if vc.dist(edge, vc.hex_rgb(border)) > 40:
            raise AssertionError(f"{corner} corner of {ref}: {r}px along the edge is {vc.rgb_hex(edge)}, "
                                 f"expected about {border.upper()} (radius {radius})")

    @keyword("มุมของ widget ต้องเป็นสีพื้นหลังของ parent")
    def corner_should_show_parent(self, ref, corner, parent_bg, tol=10):
        """Corner pixel (outside the arc) must be the parent's background, not a square patch of the widget's own fill."""
        shot = self._need_shot()
        x, y, w, h = self._box(ref)
        cx = x if "l" in corner else x + w - 1
        cy = y if "t" in corner else y + h - 1
        self._expect_colour(f"{corner} corner of {ref} (outside arc = parent background)", shot.px(cx, cy),
                            parent_bg, _tol(tol, 10))

    @keyword("มุมของ widget ต้องเป็นมุมฉาก")
    def corner_should_be_square(self, ref, corner, border, tol=8):
        shot = self._need_shot()
        x, y, w, h = self._box(ref)
        cx = x if "l" in corner else x + w - 1
        cy = y if "t" in corner else y + h - 1
        self._expect_colour(f"{corner} corner of {ref} (square)", shot.px(cx, cy), border, _tol(tol, 8))

    @keyword("ข้อความของ widget ต้องเป็นสี")
    def text_colour_should_be(self, ref, expected, background=None, tol=40):
        """The 'ink' (pixel farthest from the background) of the widget's text area."""
        shot = self._need_shot()
        x, y, w, h = self._box(ref)
        i = self._px(3)
        box = (x + i, y + i, max(1, w - 2 * i), max(1, h - 2 * i))
        bg = vc.hex_rgb(background) if background else vc.dominant(shot, box)[0]
        ink = vc.farthest_from(shot, box, bg)
        self._expect_colour(f"text colour of {ref}", ink, expected, _tol(tol, 40))

    @keyword("ขนาด widget ต้องเป็น")
    def size_should_be(self, ref, width, height, tol=2):
        """Size in logical px (width/height '*' = do not check); tol in logical px."""
        _x, _y, w, h = self._box(ref)
        s = self._vscale
        bad = []
        for label, want, got in (("width", width, w / s), ("height", height, h / s)):
            if str(want) != "*" and abs(got - float(want)) > float(tol):
                bad.append(f"{label} expected {want}, actual {got:.1f}")
        if bad:
            raise AssertionError(f"size of {ref}: " + "; ".join(bad) + f" (logical px, scale {s:.2f})")

    @keyword("ความสูง widget ต้องไม่น้อยกว่า")
    def height_at_least(self, ref, height):
        _x, _y, _w, h = self._box(ref)
        if h < self._px(height) - 1:
            raise AssertionError(f"height of {ref} is {h / self._vscale:.1f}, expected at least {height}")

    @keyword("ความกว้าง widget ต้องไม่เกิน")
    def width_at_most(self, ref, width, tol=1):
        _x, _y, w, _h = self._box(ref)
        if w > self._px(width) + int(tol):
            raise AssertionError(f"width of {ref} is {w / self._vscale:.1f}, expected at most {width}")

    @keyword("widget ต้องอยู่กลางหน้าต่าง")
    def should_be_centred(self, ref, tol=2):
        x, _y, w, _h = self._box(ref)
        left, right = x, (self._vwin or self.root).winfo_width() - (x + w)
        if abs(left - right) > int(tol) + 1:
            raise AssertionError(f"{ref} is not centred: left margin {left}px, right margin {right}px")

    @keyword("ระยะแนวตั้งใต้ widget ต้องเป็น")
    def gap_below_should_be(self, upper, lower, gap, tol=2):
        """Distance (logical px) from the bottom of `upper` to the top of `lower`."""
        _x1, y1, _w1, h1 = self._box(upper)
        _x2, y2, _w2, _h2 = self._box(lower)
        got = (y2 - (y1 + h1)) / self._vscale
        if abs(got - float(gap)) > float(tol):
            raise AssertionError(f"gap between {upper} and {lower} is {got:.1f}, expected {gap}")

    @keyword("widget สองตัวต้องติดกัน")
    def should_touch(self, left, right, tol=1):
        x1, _y1, w1, _h1 = self._box(left)
        x2, _y2, _w2, _h2 = self._box(right)
        gap = x2 - (x1 + w1)
        if abs(gap) > int(tol):
            raise AssertionError(f"{left} and {right} are {gap}px apart, expected adjoining (<= {tol}px)")

    @keyword("widget สองตัวต้องกว้างเท่ากัน")
    def should_have_equal_width(self, a, b, tol=2):
        wa, wb = self._box(a)[2], self._box(b)[2]
        if abs(wa - wb) > int(tol):
            raise AssertionError(f"width of {a} is {wa}px but {b} is {wb}px")

    @keyword("widget ต้องอยู่ในแถวเดียวกัน")
    def should_share_row(self, a, b, tol=3):
        ya, yb = self._box(a)[1], self._box(b)[1]
        if abs(ya - yb) > int(tol):
            raise AssertionError(f"{a} (y={ya}) and {b} (y={yb}) are not side by side")

    @keyword("widget ต้องแสดงอยู่")
    def should_be_mapped(self, ref):
        if not self._resolve(ref).winfo_ismapped():
            raise AssertionError(f"{ref} is not shown")

    @keyword("widget ต้องไม่แสดง")
    def should_not_be_mapped(self, ref):
        if self._resolve(ref).winfo_ismapped():
            raise AssertionError(f"{ref} is shown but the design hides it here")

    @keyword("widget ต้องมีฟอนต์")
    def font_should_be(self, ref, family, size, weight="normal"):
        """family may be a prefix (e.g. 'Segoe UI Semibold'); size in pt; weight normal/bold."""
        w = self._resolve(ref)
        font = None
        try:
            font = w.cget("font")
        except tk.TclError:
            pass
        if not font:
            style = ttk.Style(self.root)
            font = style.lookup(str(w.cget("style")) or w.winfo_class(), "font")
        actual = tkfont.Font(root=self.root, font=font).actual()
        got = (actual["family"], abs(int(actual["size"])), actual["weight"])
        if "semibold" in family.lower():
            weight = got[2]  # Tk reports a Semibold family as weight "bold": the family name is the check
        if not (got[0].lower().startswith(family.lower()) and got[1] == int(size) and got[2] == weight):
            raise AssertionError(f"font of {ref}: expected {family} {size} {weight}, actual {got[0]} {got[1]} {got[2]}")

    @keyword("ตัวหนังสือ widget ต้องชิดซ้าย")
    def text_should_start_left(self, ref, max_offset=14):
        """First ink pixel of the text lies within max_offset logical px of the widget's left edge."""
        shot = self._need_shot()
        x, y, w, h = self._box(ref)
        i = self._px(3)
        box = (x + i, y + i, w - 2 * i, h - 2 * i)
        bg, _ = vc.dominant(shot, box)
        sub = shot.crop(*box)
        first = None
        for cx in range(sub.w):
            for cy in range(sub.h):
                if vc.dist(sub.px(cx, cy), bg) > 90:
                    first = cx
                    break
            if first is not None:
                break
        if first is None:
            raise AssertionError(f"no text found in {ref}")
        if first + i > self._px(max_offset):
            raise AssertionError(f"text of {ref} starts {(first + i) / self._vscale:.1f}px from the left edge: "
                                 f"not left aligned (limit {max_offset})")

    @keyword("เส้นประของ widget ต้องเป็นสี")
    def dashed_edge_should_be(self, ref, expected, on=3, off=2, tol=8):
        """Top edge row: alternating runs of the colour (dash `on`) and the background (`off`) logical px."""
        shot = self._need_shot()
        x, y, w, _h = self._box(ref)
        row = [shot.px(x + dx, y) for dx in range(self._px(20), w - self._px(20))]
        marks = [vc.dist(p, vc.hex_rgb(expected)) <= int(tol) for p in row]
        runs, cur, n = [], marks[0], 0
        for m in marks:
            if m == cur:
                n += 1
            else:
                runs.append((cur, n))
                cur, n = m, 1
        runs.append((cur, n))
        on_runs = [n for m, n in runs[1:-1] if m]
        off_runs = [n for m, n in runs[1:-1] if not m]
        if len(on_runs) < 10:
            raise AssertionError(f"top edge of {ref}: no dashed line of {expected.upper()} found "
                                 f"({len(on_runs)} dashes; first pixels {[vc.rgb_hex(p) for p in row[:6]]})")
        mean_on, mean_off = sum(on_runs) / len(on_runs), sum(off_runs) / max(1, len(off_runs))
        s = self._vscale
        if abs(mean_on - float(on) * s) > 1.5 * s or abs(mean_off - float(off) * s) > 1.5 * s:
            raise AssertionError(f"dash pattern of {ref}: expected {on}/{off} px (x{s:.2f}), "
                                 f"actual {mean_on:.1f}/{mean_off:.1f}")

    @keyword("คอลัมน์ของ options_panel ต้องกว้างเท่ากัน")
    def option_columns_equal(self, tol=2):
        panel = self._resolve("options_panel")
        widths = [panel.grid_bbox(column=c, row=0)[2] for c in range(3)]
        if max(widths) - min(widths) > int(tol):
            raise AssertionError(f"option columns are {widths}px wide: not equal")

    # ------------------------------------------------------------------ tabs / tree
    def _tab_box(self, index):
        nb = self._resolve("notebook")
        x0, y0, w, h = self._box("notebook")
        y = y0 + self._px(10)
        xs = [x for x in range(x0, x0 + w) if self._tab_at(nb, x - x0, y - y0) == index]
        if not xs:
            raise AssertionError(f"tab {index} not found in the notebook")
        x_lo, x_hi = min(xs), max(xs)
        ys = [yy for yy in range(y0, y0 + self._px(60)) if self._tab_at(nb, (x_lo + x_hi) // 2 - x0, yy - y0) == index]
        return x_lo, min(ys), x_hi - x_lo + 1, max(ys) - min(ys) + 1

    @staticmethod
    def _tab_at(nb, x, y):
        try:
            return nb.index(f"@{x},{y}")
        except tk.TclError:
            return None

    @keyword("จำนวนแท็บต้องเป็น")
    def tab_count_should_be(self, count, *names):
        nb = self._resolve("notebook")
        got = [nb.tab(i, "text") for i in range(nb.index("end"))]
        if len(got) != int(count) or (names and tuple(got) != tuple(names)):
            raise AssertionError(f"tabs are {got}, expected {count}: {list(names)}")

    @keyword("พื้นของแท็บต้องเป็นสี")
    def tab_fill_should_be(self, index, expected, tol=3):
        shot = self._need_shot()
        x, y, w, h = self._tab_box(int(index))
        px = shot.px(x + self._px(5), y + h // 2)
        self._expect_colour(f"fill of tab {index}", px, expected, _tol(tol, 3))

    @keyword("ขอบบนของแท็บต้องเป็นสี")
    def tab_top_edge_should_be(self, index, expected, tol=3):
        shot = self._need_shot()
        x, y, w, h = self._tab_box(int(index))
        px = shot.px(x + w // 2, y)
        self._expect_colour(f"top edge of tab {index}", px, expected, _tol(tol, 3))

    @keyword("มุมบนของแท็บต้องโค้ง")
    def tab_corner_should_be_rounded(self, index, border):
        shot = self._need_shot()
        x, y, w, h = self._tab_box(int(index))
        px = shot.px(x, y)
        if vc.dist(px, vc.hex_rgb(border)) <= 8:
            raise AssertionError(f"top-left corner of tab {index} is {vc.rgb_hex(px)} = border {border.upper()}: square")

    @keyword("ขนาดแท็บต้องเป็น")
    def tab_height_should_be(self, index, height, tol=2):
        _x, _y, w, h = self._tab_box(int(index))
        got = h / self._vscale
        if abs(got - float(height)) > float(tol):
            raise AssertionError(f"tab {index} is {got:.1f}px high, expected {height} (padding 7/8 + font)")

    @keyword("ช่องว่างระหว่างแท็บต้องเป็น")
    def tab_gap_should_be(self, gap, border="#C3C8D0", tol=1.5):
        """Between the right border of tab 0 and the left border of tab 1 (scan at mid height)."""
        shot = self._need_shot()
        a, b = self._tab_box(0), self._tab_box(1)
        y = a[1] + a[3] // 2
        xs = [x for x in range(a[0] + a[2] // 2, b[0] + b[2] // 2)
              if vc.dist(shot.px(x, y), vc.hex_rgb(border)) <= 6]
        runs = []
        for x in xs:
            if runs and x == runs[-1][1] + 1:
                runs[-1][1] = x
            else:
                runs.append([x, x])
        if len(runs) < 2:
            raise AssertionError(f"cannot find the borders of tab 0 and 1 (found {runs})")
        got = (runs[1][0] - runs[0][1] - 1) / self._vscale
        if abs(got - float(gap)) > float(tol):
            raise AssertionError(f"gap between tab 0 and 1 is {got:.1f}px, expected {gap}")

    def _heading_box(self, tree_ref="diff_tree"):
        x, y, w, h = self._box(tree_ref)
        tree = self._resolve(tree_ref)
        kids = tree.get_children()
        if not kids:
            raise AssertionError("diff_tree has no rows")
        bx, by, bw, bh = tree.bbox(kids[0])
        return x, y, w, by  # heading height = y of the first row

    @keyword("หัวตารางต้องมีสีพื้น")
    def heading_fill_should_be(self, expected, tol=3, tree="diff_tree"):
        shot = self._need_shot()
        x, y, w, hh = self._heading_box(tree)
        px = shot.px(x + self._px(2), y + self._px(2))
        self._expect_colour("Treeview heading fill", px, expected, _tol(tol, 3))

    @keyword("เส้นล่างหัวตารางต้องเป็นสี")
    def heading_bottom_should_be(self, expected, tol=3, tree="diff_tree"):
        shot = self._need_shot()
        x, y, w, hh = self._heading_box(tree)
        px = shot.px(x + self._px(30), y + hh - 1)
        self._expect_colour("Treeview heading bottom line", px, expected, _tol(tol, 3))

    @keyword("เส้นขวาหัวคอลัมน์ต้องเป็นสี")
    def heading_right_should_be(self, expected, tol=3, tree_ref="diff_tree"):
        shot = self._need_shot()
        tree = self._resolve(tree_ref)
        x, y, w, hh = self._heading_box(tree_ref)
        bx, _by, bw, _bh = tree.bbox(tree.get_children()[0], "#1")
        px = shot.px(x + bx + bw - 1, y + hh // 2)
        self._expect_colour("Treeview heading column separator", px, expected, _tol(tol, 3))

    @keyword("หัวคอลัมน์ต้องชิดซ้าย")
    def heading_text_should_be_left(self, column="#2", max_offset=14, tree_ref="diff_tree", bg_hex="#EEF0F3"):
        """First ink pixel of the heading text lies within max_offset logical px of the column's left edge."""
        shot = self._need_shot()
        tree = self._resolve(tree_ref)
        x, y, w, hh = self._heading_box(tree_ref)
        bx, _by, bw, _bh = tree.bbox(tree.get_children()[0], column)
        bg = vc.hex_rgb(bg_hex)
        first = None
        for cx in range(bx + 2, bx + bw - 2):
            if any(vc.dist(shot.px(x + cx, y + cy), bg) > 90 for cy in range(self._px(4), hh - self._px(4))):
                first = cx - bx
                break
        if first is None:
            raise AssertionError(f"no heading text in column {column}")
        if first > self._px(max_offset):
            raise AssertionError(f"heading text of column {column} starts {first / self._vscale:.1f}px from the "
                                 f"left edge: not left aligned (limit {max_offset}; anchor is "
                                 f"{str(tree.heading(column, 'anchor'))!r})")

    @keyword("หัวคอลัมน์ต้อง anchor ซ้าย")
    def heading_anchor_should_be_west(self, tree_ref="diff_tree"):
        tree = self._resolve(tree_ref)
        bad = [c for c in tree["columns"] if str(tree.heading(c, "anchor")) != "w"]
        if bad:
            raise AssertionError(f"headings not left aligned (anchor != w): {bad}")

    @keyword("สีพื้นแถวตารางต้องเป็น")
    def tree_row_fill_should_be(self, tag, expected, tol=3):
        """Fill of the first row carrying tag, read in an empty part of the last column."""
        shot = self._need_shot()
        tree = self._resolve("diff_tree")
        for item in tree.get_children():
            if tag in tree.item(item, "tags"):
                bx, by, bw, bh = tree.bbox(item, "#1")
                x0, y0, _w, _h = self._box("diff_tree")
                px = shot.px(x0 + bx + bw - self._px(2), y0 + by + bh // 2)
                self._expect_colour(f"row fill of tag {tag}", px, expected, _tol(tol, 3))
                return
        raise AssertionError(f"no row with tag {tag!r}")

    @keyword("ความกว้างคอลัมน์ตารางต้องเป็นสัดส่วน")
    def tree_column_proportions(self, *percents, tree_ref="diff_tree"):
        tree = self._resolve(tree_ref)
        cols = tree["columns"]
        total = sum(int(tree.column(c, "width")) for c in cols)
        got = [round(100 * int(tree.column(c, "width")) / total) for c in cols]
        want = [int(p) for p in percents]
        if len(got) != len(want) or any(abs(a - b) > 2 for a, b in zip(got, want)):
            raise AssertionError(f"column widths are {got}%, expected {want}%")

    @keyword("สถานะ progress ต้องเป็น")
    def progress_geometry_should_be(self, width, height, bar, tol=3):
        shot = self._need_shot()
        self.size_should_be("progress_bar", width, height, 2)
        x, y, w, h = self._box("progress_bar")
        self._expect_colour("progress bar", shot.px(x + 2, y + h // 2), bar, _tol(tol, 3))

    # ---------------------------------------------------------------- state
    @keyword("ตัวแปรของ widget ต้องเป็น")
    def widget_option_should_be(self, ref, option, expected):
        got = str(self._resolve(ref).cget(option))
        if got != expected:
            raise AssertionError(f"{ref} {option} is {got!r}, expected {expected!r}")

    @keyword("widget ต้องอยู่ใน state")
    def widget_state_should_be(self, ref, state):
        w = self._resolve(ref)
        if not w.instate([state]):
            raise AssertionError(f"{ref} state is {w.state()}, expected {state}")

    @keyword("style ของ widget ต้องกำหนดค่า")
    def style_value_should_be(self, style, option, expected, state=""):
        got = ttk.Style(self.root).lookup(style, option, [state] if state else None)
        if str(got).lower() != expected.lower():
            raise AssertionError(f"style {style} {option}{' ['+state+']' if state else ''} is {got!r}, "
                                 f"expected {expected!r}")

    @keyword("ระยะของ widget จากขอบของ widget ต้องเป็น")
    def offset_should_be(self, inner, outer, side, gap, tol=2):
        """Logical px between a side (l/r/t/b) of `inner` and the same side of `outer` (padding)."""
        xi, yi, wi, hi = self._box(inner)
        xo, yo, wo, ho = self._box(outer)
        got = {"l": xi - xo, "r": (xo + wo) - (xi + wi), "t": yi - yo, "b": (yo + ho) - (yi + hi)}[side] / self._vscale
        if abs(got - float(gap)) > float(tol):
            raise AssertionError(f"{side} offset of {inner} inside {outer} is {got:.1f}px, expected {gap}")

    @keyword("ระยะแนวนอนระหว่าง widget ต้องเป็น")
    def gap_between_should_be(self, left, right, gap, tol=2):
        x1, _y, w1, _h = self._box(left)
        x2, _y2, _w2, _h2 = self._box(right)
        got = (x2 - (x1 + w1)) / self._vscale
        if abs(got - float(gap)) > float(tol):
            raise AssertionError(f"gap between {left} and {right} is {got:.1f}px, expected {gap}")

    @keyword("สีของ tag ในตารางต้องเป็น")
    def tree_tag_option_should_be(self, ref, tag, option, expected):
        w = self._resolve(ref)
        got = str(w.tag_cget(tag, option) if hasattr(w, "tag_cget") else w.tag_configure(tag, option))
        if got.lower() != expected.lower():
            raise AssertionError(f"{ref} tag {tag} {option} is {got!r}, expected {expected!r}")

    @keyword("ฟอนต์ของ style ต้องเป็น")
    def style_font_should_be(self, style, family, size, weight="normal"):
        font = ttk.Style(self.root).lookup(style, "font")
        actual = tkfont.Font(root=self.root, font=font).actual()
        got = (actual["family"], abs(int(actual["size"])), actual["weight"])
        if "semibold" in family.lower():
            weight = got[2]
        if not (got[0].lower().startswith(family.lower()) and got[1] == int(size) and got[2] == weight):
            raise AssertionError(f"font of style {style}: expected {family} {size} {weight}, actual {got}")

    @keyword("ความสูงแถวตารางต้องเป็น")
    def tree_row_height_should_be(self, ref, height, tol=2):
        tree = self._resolve(ref)
        kids = tree.get_children()
        if len(kids) < 2:
            raise AssertionError(f"{ref} needs two rows")
        got = (tree.bbox(kids[1])[1] - tree.bbox(kids[0])[1]) / self._vscale
        if abs(got - float(height)) > float(tol):
            raise AssertionError(f"row height of {ref} is {got:.1f}px, expected {height}")

    @keyword("ความกว้างคอลัมน์ของตารางต้องเป็นสัดส่วน")
    def named_tree_column_proportions(self, ref, *percents):
        self.tree_column_proportions(*percents, tree_ref=ref)

    @keyword("widget ต้องไม่มีอยู่")
    def widget_should_not_exist(self, ref):
        try:
            self._resolve(ref)
        except AssertionError:
            return
        raise AssertionError(f"{ref} exists but the design has no such element")

    @keyword("พื้นที่ใน widget ที่สัดส่วน")
    def pixel_in_widget_should_be(self, ref, fx, fy, expected, tol=3):
        shot = self._need_shot()
        x, y, w, h = self._box(ref)
        px = shot.px(x + int(w * float(fx)), y + int(h * float(fy)))
        self._expect_colour(f"pixel of {ref} at ({fx},{fy})", px, expected, _tol(tol, 3))

    @keyword("สีพื้นแถวที่ n ของตารางต้องเป็น")
    def tree_nth_row_fill_should_be(self, ref, index, expected, tol=3):
        shot = self._need_shot()
        tree = self._resolve(ref)
        item = tree.get_children()[int(index)]
        bx, by, bw, bh = tree.bbox(item, tree["columns"][-1])
        x0, y0, _w, _h = self._box(ref)
        px = shot.px(x0 + bx + 4, y0 + by + bh - 4)
        self._expect_colour(f"fill of row {index} of {ref}", px, expected, _tol(tol, 3))

    @keyword("ค่าในตารางต้องเป็น")
    def tree_cell_should_be(self, ref, index, column, expected):
        tree = self._resolve(ref)
        got = str(tree.set(tree.get_children()[int(index)], column))
        if got != expected:
            raise AssertionError(f"{ref} row {index} column {column} is {got!r}, expected {expected!r}")

    @keyword("สีพื้นบรรทัดของ Text ที่มี tag ต้องเป็น")
    def text_tag_line_fill_should_be(self, ref, tag, expected, tol=3):
        shot = self._need_shot()
        text = self._resolve(ref)
        ranges = text.tag_ranges(tag)
        if not ranges:
            raise AssertionError(f"{ref} has no line with tag {tag}")
        bx, by, bw, bh = text.bbox(ranges[0])
        x0, y0, w, _h = self._box(ref)
        px = shot.px(x0 + bx + 2, y0 + by + 1)
        self._expect_colour(f"fill of the {tag} row in {ref}", px, expected, _tol(tol, 3))

    @keyword("ล้างการเลือกแถวแล้วถ่ายภาพใหม่")
    def clear_selection_and_recapture(self, ref):
        tree = self._resolve(ref)
        tree.selection_remove(*tree.selection())
        tree.event_generate("<<TreeviewSelect>>")
        self._pump(600)
        self._capture(self._vscreen + "_nosel")

    @keyword("เรียก apply_app_style ซ้ำแล้วถ่ายภาพใหม่")
    def restyle_and_recapture(self):
        """Call apply_app_style again on the same root (T19 re-check), then capture the screen again."""
        appmod.apply_app_style(self.root)
        self._pump(600)
        self._capture(self._vscreen + "_restyled")

    @keyword("ปิดจอที่ตรวจภาพ")
    def end_visual_check(self):
        self._vshot = None
