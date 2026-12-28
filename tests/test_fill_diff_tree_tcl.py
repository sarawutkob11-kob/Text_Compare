"""X-PerfA: _fill_diff_tree inserts with a direct Tcl call instead of tree.insert. On a real Treeview every
value, tag and the row order must read back exactly as before. Reference: the module at commit cc3b5ab (last one
with tree.insert, read with git show) and the expected strings built here. Synthetic data only.
X-PerfB: the only allowed difference from the reference is the on-screen cut of Column, Description and the header
warning, applied here by cut300 (deliberately not the app's _clip).
S-Cut: Old and New are cut the same way, counted after tab expansion (cell). The reference module gets cell as its
_oneline, so it cuts from the full text."""
import importlib.util
import subprocess
from pathlib import Path
from tkinter import ttk
from types import SimpleNamespace

import pytest

import text_compare_tool_new as m

REFERENCE_COMMIT = "cc3b5ab"  # last commit before X-PerfA; do not move to HEAD
COLS = ("#", "type", "old_line", "new_line", "column", "old", "new", "desc")

SPECIALS = [
    "", " ", "   ", " lead", "trail ", "{", "}", "{}", "}{", "{a", "a}", "a{b c}d", "\\", "a\\", "a\\\\", "\\n",
    "\\{", '"', '"q', 'a"b', '"a b"', "#", "#x y", "$x", "[cmd]", "[exit]", ";", "a;b", "-values", "-tags",
    "a\tb", "\t", "a\x00b", "\x00", "a\x0bb", "\x0c", "\x1c\x1d\x1e\x1f", "\x85", "\xa0", "\u2028",
    "ภาษาไทย ก ข", "\U0001F600 x", "\U00020000{", "007", "1e5", "1.0", "-3", "0x1F", " 5 ", "a\nb", "a\r\nb",
    "{\n", "a\\\nb", "x" * 299 + "{", "x" * 299 + "\\", "{" * 400, "\\" * 301, "a b" * 200, "\ufeff", "\x7f\x01",
    "é", "  { \\ \" $ [ ] ; # }  ",
]


@pytest.fixture(scope="module")
def before(tmp_path_factory):
    src = subprocess.run(["git", "show", REFERENCE_COMMIT + ":text_compare_tool_new.py"], capture_output=True,
                         cwd=str(Path(__file__).parent), check=True).stdout
    f = tmp_path_factory.mktemp("ref") / "tc_ref_insert.py"
    f.write_bytes(src)
    spec = importlib.util.spec_from_file_location("text_compare_ref_tcl", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Var:
    v = ""

    def set(self, v):
        self.v = v


def cut300(s):
    """The X-PerfB rule, restated by hand."""
    return s[:300] + "\u2026 (cut)" if isinstance(s, str) and len(s) > 300 else s


def cell(s):
    """The S-Cut rule for Old/New, restated by hand: expand tabs in the whole text, then cut."""
    return cut300(s.replace("\t", "    "))


def plain300(s):
    """Old/New before S-Cut (cc3b5ab): cut at 300 without a marker."""
    return s.replace("\t", "    ")[:300]


def cut_values(values):
    v = list(values)
    v[4], v[7] = cut300(v[4]), cut300(v[7])
    return tuple(v)


def make_res(old, new, delim):
    o = {"col_delim": delim, "ignore_ws": False, "ignore_case": False, "filter_on": False, "filters": [],
         "sort_on": False}
    A, B = m.prepare_side(old, o), m.prepare_side(new, o)
    norm = m.make_norm(o)
    ops = m.compute_opcodes(A.keys, B.keys)
    res = {"A": A, "B": B, "ops": ops, "opts": o, "norm": norm,
           "header_note": m.header_notice(A, B, delim, norm), "stats": m.count_changes(ops)}
    res["stats"] = m.displayed_stats(res)
    return res


def special_lines(delim):
    d = delim or ","
    hdr = d.join(["V_ACCOUNT_NUMBER", "{h", "h\\", "[cmd] $x", "ก h"])
    old = [hdr] + [d.join([f"k{i}", s, s, "c", "same"]) for i, s in enumerate(SPECIALS)] + SPECIALS
    new = ([hdr + d + "extra {"]
           + [d.join([f"k{i}", s + "z", SPECIALS[-1 - i], s, "same"]) for i, s in enumerate(SPECIALS)]
           + [s + "q" for s in SPECIALS] + ["added {"] + SPECIALS[::-1])
    # a one-for-one replaced line between unique anchors: "Changed" even without a delimiter
    return old + ["anchor one", "chg { old \\", "anchor two"], new + ["anchor one", "chg } new [x]", "anchor two"]


def expected_rows(res, limit, cut=cut300, line=cell):
    rows = []
    it = m.iter_column_diff_rows(res["A"], res["B"], res["ops"], res["opts"]["col_delim"], res["norm"],
                                 plans=res.get("align_plans"))
    for n, (typ, onum, nnum, col, otext, ntext, desc, _a, _b) in enumerate(it, 1):
        if n > limit:
            break
        rows.append(((str(n), typ, "" if onum is None else str(onum), "" if nnum is None else str(nnum), cut(col),
                      line(otext), line(ntext), cut(desc)), (typ,)))
    return rows


def raw_rows(tree):
    """What Tcl holds, without tree.item()'s str -> int conversion."""
    call, split = tree.tk.call, tree.tk.splitlist
    return [(tuple(map(str, split(call(tree._w, "item", i, "-values")))),
             tuple(map(str, split(call(tree._w, "item", i, "-tags"))))) for i in tree.get_children()]


def item_view(tree, values=tuple):
    """What code using the public API sees, types included."""
    return [(repr(values(tree.item(i, "values"))), repr(tree.item(i, "tags")), repr(tree.item(i, "text")))
            for i in tree.get_children()]


def reference_target(before, root, line=cell):
    return SimpleNamespace(diff_tree=ttk.Treeview(root, columns=COLS, show="headings"), header_note_var=Var(),
                           diff_count_var=Var(), _oneline=line)


def fill_both(before, app, ref, res, clipped=True):
    before.TextComparisonApp._fill_diff_tree(ref, res)
    app._fill_diff_tree(res)
    got = raw_rows(app.diff_tree)
    cut = cut_values if clipped else tuple
    assert got == [(cut(v), t) for v, t in raw_rows(ref.diff_tree)]
    assert item_view(app.diff_tree) == item_view(ref.diff_tree, cut)
    assert app.diff_count_var.get() == ref.diff_count_var.v
    note = ref.header_note_var.v
    if clipped and note:
        note = "\u26a0 " + cut300(note[2:])
    assert app.header_note_var.get() == note
    return got


@pytest.mark.parametrize("delim", [None, ",", "|", "\t"])
@pytest.mark.parametrize("clipped", [True, False], ids=["shipped", "clip-off"])
def test_special_characters_read_back_unchanged(before, app, tk_root, monkeypatch, delim, clipped):
    line = cell
    if not clipped:  # pure X-PerfA equivalence: every character, no X-PerfB or S-Cut marker
        line = before.TextComparisonApp._oneline
        monkeypatch.setattr(m, "_clip", lambda s, n=300: s)
        monkeypatch.setattr(m.TextComparisonApp, "_oneline", staticmethod(line))
    res = make_res(*special_lines(delim), delim)
    got = fill_both(before, app, reference_target(before, tk_root, line), res, clipped)
    want = expected_rows(res, m.MAX_TREE_ROWS, cut300 if clipped else str, cell if clipped else plain300)
    assert got == want
    for col in (5, 6):  # S-Cut is really exercised on both sides
        assert any(v[col].endswith("\u2026 (cut)") for v, _ in got) is clipped
    if delim:  # a long first field reaches Description, so the cut really is exercised
        assert any(v[7].endswith("(cut)") for v, _ in got) is clipped
        assert any(len(v[7]) > 307 for v, _ in got) is not clipped
    assert {t for _, (t,) in got} == {"Changed", "Added", "Removed"}
    assert any(v[2] == "" for v, _ in got) and any(v[3] == "" for v, _ in got)


@pytest.mark.parametrize("old,new", [(SPECIALS, []), ([], SPECIALS)])
def test_one_side_only_has_empty_line_numbers(before, app, tk_root, old, new):
    res = make_res(old, new, None)
    got = fill_both(before, app, reference_target(before, tk_root), res)
    assert got == expected_rows(res, m.MAX_TREE_ROWS)
    empty = 3 if old else 2
    assert got and all(v[empty] == "" for v, _ in got)


def test_refill_replaces_rows_and_no_differences_empties(before, app, tk_root):
    ref = reference_target(before, tk_root)
    first = make_res(*special_lines(","), ",")
    second = make_res(["a b", "{"], ["a c", "}"], None)
    same = make_res(["a"], ["a"], None)
    assert len(fill_both(before, app, ref, first)) > 2
    assert fill_both(before, app, ref, second) == expected_rows(second, m.MAX_TREE_ROWS)
    assert fill_both(before, app, ref, same) == []
    assert "No differences" in app.diff_count_var.get()


def test_truncation_keeps_first_rows_in_order(before, app, tk_root, monkeypatch):
    monkeypatch.setattr(m, "MAX_TREE_ROWS", 7)
    monkeypatch.setattr(before, "MAX_TREE_ROWS", 7)
    res = make_res([f"o{i}" for i in range(30)], [f"n{i}" for i in range(30)], None)
    got = fill_both(before, app, reference_target(before, tk_root), res)
    assert got == expected_rows(res, 7)
    assert [v[0] for v, _ in got] == [str(i) for i in range(1, 8)]
    assert "showing first 7 rows" in app.diff_count_var.get()


def test_rows_keep_their_colour_tags(app):
    res = make_res(["h", "same", "old {", "gone"], ["h", "same", "new }", "gone2", "plus"], None)
    res2 = make_res(["a", "b", "c"], ["a", "B2", "c"], None)
    colours = {"Added": m.COLOR_ADDED_BG, "Removed": m.COLOR_REMOVED_BG, "Changed": m.COLOR_CHANGED_BG}
    seen = set()
    for r in (res, res2):
        app._fill_diff_tree(r)
        for values, tags in raw_rows(app.diff_tree):
            assert tags == (values[1],)
            assert str(app.diff_tree.tag_configure(tags[0], "background")) == colours[tags[0]]
            assert str(app.diff_tree.tag_configure(tags[0], "foreground")) == m.COLOR_TEXT
            seen.add(tags[0])
    assert seen == set(colours)
