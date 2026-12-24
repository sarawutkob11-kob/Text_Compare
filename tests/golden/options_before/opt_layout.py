"""Capture layout numbers for each Options state (no screenshots, no mainloop)."""
import sys, os, time, tempfile, threading, json
sys.path.insert(0, os.environ.get("MODDIR") or os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
import tkinter as tk
import text_compare_tool_new as m

GEOM = sys.argv[1] if len(sys.argv) > 1 else "1200x800+40+40"
OUT = sys.argv[2] if len(sys.argv) > 2 else None
tmp = tempfile.mkdtemp()


def mk(n=2000):
    a = [f"line {i} some text value {i*7}" for i in range(n)]
    b = list(a)
    for i in range(0, n, 50):
        b[i] = b[i] + " changed"
    pa, pb = os.path.join(tmp, "a.txt"), os.path.join(tmp, "b.txt")
    open(pa, "w").write("\n".join(a)); open(pb, "w").write("\n".join(b))
    return pa, pb


def settle(root):
    for _ in range(3):
        root.update()
    time.sleep(0.25)
    for _ in range(3):
        root.update()


def snap(app, label):
    d = {}
    for name in ("input_card", "options_panel", "results_area", "results_placeholder", "notebook",
                 "options_bar", "compare_btn", "header_bar", "_status_frame"):
        w = getattr(app, name)
        d[name] = dict(mapped=w.winfo_ismapped(), x=w.winfo_rootx(), y=w.winfo_rooty(),
                       w=w.winfo_width(), h=w.winfo_height())
        if w.winfo_manager() == "pack":
            d[name]["pack"] = {k: str(v) for k, v in w.pack_info().items() if k != "in"}
    d["input_card"]["padding"] = str(app.input_card.cget("padding"))
    return label, d


def open_options(app):
    """Old module (frozen copy): the panel starts closed, open it. New module: it is always open."""
    if hasattr(app, "_options_expanded") and not app._options_expanded:
        app._toggle_options()


root = tk.Tk()
root.geometry(GEOM)
app = m.TextComparisonApp(root)
settle(root)
res = []
open_options(app); settle(root); res.append(snap(app, "idle_open"))
# resize while open (fill_window must follow the window height)
root.geometry("1200x700"); settle(root); res.append(snap(app, "idle_open_resized"))
root.geometry(GEOM); settle(root)
pa, pb = mk()
app.old_file_path.set(pa); app.new_file_path.set(pb)
r = m.compare_files(app._snapshot_options(), threading.Event())
app._on_compare_done(r); settle(root); res.append(snap(app, "result_collapsed_input"))
app._expand_input(); open_options(app); settle(root); res.append(snap(app, "result_open"))
# folder-result path (placeholder with folder text)
app.result = None
app.folder_result = {"dummy": 1}
app._refresh_results_view(); settle(root); res.append(snap(app, "folder_open"))
app._collapse_input(); settle(root); res.append(snap(app, "folder_open_collapsed"))
app._expand_input(); settle(root); res.append(snap(app, "folder_open_expanded"))
# back to no result
app.folder_result = None
app._refresh_results_view(); settle(root); res.append(snap(app, "none_again_open"))
root.geometry("1100x430"); settle(root); res.append(snap(app, "none_open_short"))
root.destroy()
txt = json.dumps(res, indent=1, sort_keys=True)
if OUT:
    open(OUT, "w").write(txt)
else:
    print(txt)

