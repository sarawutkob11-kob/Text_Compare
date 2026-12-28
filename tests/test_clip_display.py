"""X-PerfB: Column, Description and the header warning are cut at 300 characters on screen only (first 300 + the
marker). res["header_note"] and every export keep the full text.
S-Cut: the Old and New cells follow the same rule, counted after tabs are expanded to 4 spaces.
Synthetic data only."""
import html
import importlib.util
import re
import subprocess
import threading
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import text_compare_tool_new as m

REFERENCE_COMMIT = "cc3b5ab"  # before X-PerfA/B; do not move to HEAD
MARK = "\u2026 (cut)"
TOKEN = "ZZEND"  # sits past character 300 of every long text


@pytest.fixture(scope="module")
def before(tmp_path_factory):
    src = subprocess.run(["git", "show", REFERENCE_COMMIT + ":text_compare_tool_new.py"], capture_output=True,
                         cwd=str(Path(__file__).parent), check=True).stdout
    f = tmp_path_factory.mktemp("ref") / "tc_ref_clip.py"
    f.write_bytes(src)
    spec = importlib.util.spec_from_file_location("text_compare_ref_clip", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def compare(tmp_path, old, new, delim=","):
    po, pn = tmp_path / "old.csv", tmp_path / "new.csv"
    po.write_text("\n".join(old) + "\n", encoding="utf-8")
    pn.write_text("\n".join(new) + "\n", encoding="utf-8")
    return m.compare_files({
        "old_path": str(po), "new_path": str(pn), "enc_mode": "auto", "enc_old": "utf-8", "enc_new": "utf-8",
        "enc_both": "utf-8", "ignore_ws": False, "ignore_case": False, "context": 3, "sort_on": False,
        "sort_mode": "line", "sort_order": "asc", "sort_col": 1, "sort_delim": ",", "filter_on": False,
        "filters": [], "filter_delim": ",", "filter_match": "all", "col_delim": delim,
    }, threading.Event())


def shown(app, res):
    app._on_compare_done(res)
    app.root.update_idletasks()
    t = app.diff_tree
    rows = [tuple(map(str, t.tk.splitlist(t.tk.call(t._w, "item", i, "-values")))) for i in t.get_children()]
    return rows, app.header_note_var.get(), app.summary_text.get("1.0", "end-1c")


def screen(full):
    return full if len(full) <= 300 else full[:300] + MARK


def text_of(length, fill="x"):
    """A text of exactly `length` characters that ends with TOKEN, with Thai, brace and backslash in it."""
    head = "ก{\\" + fill * length
    return head[:length - len(TOKEN)] + TOKEN


@pytest.mark.parametrize("length", [299, 300, 301, 2000])
def test_x_perfb_column_boundary(app, tmp_path, length):
    name = text_of(length - len("2: "))
    res = compare(tmp_path, [f"V_ACCOUNT_NUMBER,{name}", "k,1"], [f"V_ACCOUNT_NUMBER,{name}", "k,2"])
    full = f"2: {name}"
    assert len(full) == length
    rows, _, _ = shown(app, res)
    assert [r[4] for r in rows] == [screen(full)]
    assert rows[0][4].endswith(MARK) is (length > 300)


@pytest.mark.parametrize("length", [299, 300, 301, 2000])
def test_x_perfb_description_boundary(app, tmp_path, length):
    key = text_of(length - len("V_ACCOUNT_NUMBER="))
    res = compare(tmp_path, ["V_ACCOUNT_NUMBER,v", f"{key},1"], ["V_ACCOUNT_NUMBER,v", f"{key},2"])
    full = f"V_ACCOUNT_NUMBER={key}"
    assert len(full) == length
    rows, _, _ = shown(app, res)
    assert [r[7] for r in rows] == [screen(full)]


@pytest.mark.parametrize("length", [299, 300, 301, 2000])
def test_x_perfb_header_warning_boundary_label_and_summary(app, tmp_path, length):
    prefix = "Header (first line) differs \u2014 col 2: 'v' \u2192 '"
    name = text_of(length - len(prefix) - 1)
    res = compare(tmp_path, ["id,v", "1,a"], [f"id,{name}", "1,b"])
    full = prefix + name + "'"
    assert res["header_note"] == full and len(full) == length
    _, label, summary = shown(app, res)
    assert label == "\u26a0 " + screen(full)
    assert [l for l in summary.split("\n") if l.startswith("\u26a0")] == ["\u26a0 " + screen(full)]
    assert res["header_note"] == full  # the result itself is not cut


@pytest.mark.parametrize("ch", ["{", "}", "\\", "ก", "\U0001F600"])
def test_x_perfb_special_character_at_the_cut(app, tmp_path, ch):
    name = "n" * (300 - len("2: ") - 1) + ch + "tail"  # ch is the 300th character of the label
    res = compare(tmp_path, [f"V_ACCOUNT_NUMBER,{name}", "k,1"], [f"V_ACCOUNT_NUMBER,{name}", "k,2"])
    rows, _, _ = shown(app, res)
    assert rows[0][4] == f"2: {name}"[:300] + MARK
    assert rows[0][4][299] == ch


@pytest.mark.parametrize("length", [299, 300, 301, 2000])
@pytest.mark.parametrize("side", ["old", "new"])
@pytest.mark.parametrize("delim", [",", None], ids=["columns", "lines"])
def test_s_cut_old_new_boundary(app, tmp_path, delim, side, length):
    long, short = text_of(length), "s"
    old, new = (long, short) if side == "old" else (short, long)
    head, key = (["V_ACCOUNT_NUMBER,v"], "k,") if delim else (["anchor one"], "")
    res = compare(tmp_path, head + [key + old, "z,z"], head + [key + new, "z,z"], delim)
    rows, _, _ = shown(app, res)
    assert [(r[1], r[5], r[6]) for r in rows] == [("Changed", screen(old), screen(new))]
    assert (rows[0][5 if side == "old" else 6].endswith(MARK)) is (length > 300)


@pytest.mark.parametrize("length", [299, 300, 301, 2000])
@pytest.mark.parametrize("typ", ["Removed", "Added"])
def test_s_cut_removed_and_added_lines(app, tmp_path, typ, length):
    long = text_of(length)
    with_line, without = ["same", long], ["same"]
    old, new = (with_line, without) if typ == "Removed" else (without, with_line)
    rows, _, _ = shown(app, compare(tmp_path, old, new, None))
    want = (screen(long), "") if typ == "Removed" else ("", screen(long))
    assert [(r[1], r[5], r[6]) for r in rows] == [(typ, *want)]


@pytest.mark.parametrize("raw,want", [
    ("x" * 296 + "\t", "x" * 296 + "    "),                       # 300 after expansion: not cut
    ("x" * 297 + "\t", "x" * 297 + "   " + MARK),                 # 301: cut inside the tab
    ("x" * 298 + "\ty", "x" * 298 + "  " + MARK),                 # 300 raw, 303 expanded
    ("\t" * 75, " " * 300),
    ("\t" * 76, " " * 300 + MARK),
    ("x" * 300 + "\t", "x" * 300 + MARK),
], ids=["fits", "one-over", "straddle", "75-tabs", "76-tabs", "tab-after-limit"])
def test_s_cut_length_is_counted_after_tab_expansion(app, tmp_path, raw, want):
    rows, _, _ = shown(app, compare(tmp_path, ["a", raw, "z"], ["a", "s", "z"], None))
    assert [(r[5], r[6]) for r in rows] == [(want, "s")]


@pytest.fixture
def filled(app, tmp_path):
    """A comparison whose column label, description, header warning, Old and New are all past 300, shown in the
    window."""
    name, key, renamed = text_of(400, "c"), text_of(400, "k"), text_of(400, "h")
    was, now = text_of(500, "o"), text_of(500, "w")
    old = [f"V_ACCOUNT_NUMBER,{name},v", f"{key},{was},2", "gone,1,2"]
    new = [f"V_ACCOUNT_NUMBER,{name},{renamed}", f"{key},{now},2", "gone,1,2", "added,3,4"]
    res = compare(tmp_path, old, new)
    note = res["header_note"]
    rows, label, _ = shown(app, res)
    assert label.endswith(MARK) and TOKEN not in label
    assert any(r[4].endswith(MARK) for r in rows) and any(r[7].endswith(MARK) for r in rows)
    assert any(r[5] == was[:300] + MARK and r[6] == now[:300] + MARK for r in rows)
    assert res["header_note"] == note and note.endswith(renamed + "'")
    return app, res, old, new, f"2: {name}", f"V_ACCOUNT_NUMBER={key}"


def save(app, dialogs, monkeypatch, path, fmt):
    monkeypatch.setattr(app, "_run_bg",
                        lambda label, work, done: done(work(lambda *a: None, threading.Event())))
    dialogs["returns"]["asksaveasfilename"] = str(path)
    if fmt == "xlsx":
        app._export_excel()
    else:
        app.diff_format.set(fmt)
        app._save_diff_file()
    assert path.exists() and not dialogs["showerror"]


def test_x_perfb_excel_export_keeps_full_text(filled, dialogs, monkeypatch, tmp_path):
    app, res, _, _, column, desc = filled
    path = tmp_path / "out.xlsx"
    save(app, dialogs, monkeypatch, path, "xlsx")
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    cells = []
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if n.endswith(".xml"):
                root = ET.fromstring(z.read(n))
                for tag in ("c", "si"):
                    cells += ["".join(t.text or "" for t in e.iter(ns + "t")) for e in root.iter(ns + tag)]
    assert column in cells and desc in cells and res["header_note"] in cells
    assert text_of(500, "o") in cells and text_of(500, "w") in cells
    assert not any(MARK in c for c in cells)


@pytest.mark.parametrize("fmt", ["unified", "context"])
def test_x_perfb_text_diff_keeps_full_lines(filled, dialogs, monkeypatch, tmp_path, fmt):
    app, _, old, new, _, _ = filled
    path = tmp_path / "out.txt"
    save(app, dialogs, monkeypatch, path, fmt)
    out = path.read_text(encoding="utf-8")
    body = [l[1:] if fmt == "unified" else l[2:] for l in out.split("\n")]
    for line in old + new:
        assert line in body
    assert MARK not in out


def test_x_perfb_html_report_same_as_before(before, filled, dialogs, monkeypatch, tmp_path):
    app, res, *_ = filled
    path, ref = tmp_path / "out.html", tmp_path / "ref.html"
    save(app, dialogs, monkeypatch, path, "html")
    o = res["opts"]
    before.write_html_report(str(ref), res["A"], res["B"], res["ops"], "old vs new", o["context"],
                             total=res["stats"]["total"])
    stamp = re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d(:\d\d)?")
    out = stamp.sub("", path.read_text(encoding="utf-8"))
    assert out == stamp.sub("", ref.read_text(encoding="utf-8"))
    plain = html.unescape(re.sub(r"<[^>]*>", "", out))
    assert plain.count(TOKEN) >= 4 and MARK not in out
    assert text_of(500, "o") in plain and text_of(500, "w") in plain
