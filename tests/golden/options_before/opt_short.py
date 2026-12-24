"""Short-window check: resize while Options is closed, then toggle open (deferred pady fit path)."""
import sys, os, time, json
sys.path.insert(0, os.environ.get("MODDIR") or os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
import tkinter as tk
import text_compare_tool_new as m


def settle(root):
    for _ in range(3):
        root.update()
    time.sleep(0.25)
    for _ in range(3):
        root.update()


def snap(app, label):
    d = {"root_h": app.root.winfo_height()}
    for name in ("input_card", "options_panel", "results_area", "compare_btn", "_status_frame"):
        w = app.root.nametowidget(str(getattr(app, name)))
        d[name] = dict(mapped=w.winfo_ismapped(), y=w.winfo_rooty(), h=w.winfo_height(), w=w.winfo_width())
    d["pady"] = str(app.input_card.pack_info().get("pady"))
    return label, d


def open_options(app):
    if hasattr(app, "_options_expanded") and not app._options_expanded:
        app._toggle_options()


root = tk.Tk()
app = m.TextComparisonApp(root)
root.minsize(1, 1)
root.geometry("1100x900+40+40")
settle(root)
open_options(app)
res = []
for h in (900, 760, 700, 690, 670, 655, 620, 560, 900, 655):
    root.geometry(f"1100x{h}"); settle(root)
    res.append(snap(app, f"open_at_{h}"))
for h in (690, 640, 800):
    root.geometry(f"1100x{h}"); settle(root)
    res.append(snap(app, f"resize_open_to_{h}"))
root.destroy()
open(sys.argv[1], "w").write(json.dumps(res, sort_keys=True))
