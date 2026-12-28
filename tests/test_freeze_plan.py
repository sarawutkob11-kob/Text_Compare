"""X-Freeze: the Differences table reuses the alignment plans the worker made (displayed_stats) instead of
aligning every replaced block again on the main thread. Synthetic data only."""
import importlib.util
import random
import threading
from pathlib import Path

import pytest

import text_compare_tool_new as m

GOLDEN = Path(__file__).parent / "golden" / "options_before" / "text_compare_tool_new.py"


@pytest.fixture(scope="module")
def before():
    spec = importlib.util.spec_from_file_location("text_compare_before_freeze", GOLDEN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Var:
    def __init__(self):
        self.v = ""

    def set(self, v):
        self.v = v


class Tree:
    """Stands in for ttk.Treeview. _fill_diff_tree calls Tcl directly (tree.tk.call(tree._w, "insert", ...));
    insert() stays for the older reference modules these tests compare against. A real Treeview is covered in
    test_fill_diff_tree_tcl.py."""
    _w = ".fake_tree"

    def __init__(self):
        self.rows = []
        self.tk = self

    def get_children(self):
        return []

    def call(self, w, cmd, parent, where, values_opt, values, tags_opt, tags):
        assert (w, cmd, parent, where, values_opt, tags_opt) == (self._w, "insert", "", "end", "-values", "-tags")
        assert type(values) is tuple and len(values) == 8 and type(tags) is tuple
        assert all(type(v) is str for v in values), values  # no conversion here: the app must pass str
        self.rows.append((values, tags))

    def insert(self, parent, where, values=(), tags=()):
        self.rows.append((tuple(map(str, values)), tuple(tags)))  # as ttk does with the old code's ints


class FakeApp:
    _oneline = staticmethod(m.TextComparisonApp._oneline)

    def __init__(self):
        self.diff_tree, self.header_note_var, self.diff_count_var = Tree(), Var(), Var()


def make_lines(rnd, rows, cols, ragged):
    out = ["|".join(f"H{c}" for c in range(cols))]
    for r in range(rows):
        n = cols + (rnd.randint(-2, 2) if ragged else 0)
        out.append("|".join(rnd.choice(["a", "b", "A ", " b", "c d", str(r)]) for _ in range(max(n, 1))))
    return out


def build(rnd, ws, case, ragged):
    old = make_lines(rnd, 40, 6, ragged)
    new = [x for x in old if rnd.random() > 0.2]
    new = [("|".join(c + rnd.choice(["", "", "x", " "]) for c in x.split("|")) if rnd.random() < 0.5 else x)
           for x in new]
    new += make_lines(rnd, 5, 6, ragged)[1:]
    o = {"col_delim": "|", "ignore_ws": ws, "ignore_case": case, "filter_on": False, "filters": [], "sort_on": False}
    A, B = m.prepare_side(old, o), m.prepare_side(new, o)
    return o, A, B


def result(rnd, ws, case, ragged):
    o, A, B = build(rnd, ws, case, ragged)
    norm = m.make_norm(o)
    # opcodes: blocks of replaced lines in the middle, so several replace blocks exist
    n = min(len(A.lines), len(B.lines))
    ops, i = [], 0
    while i < n:
        k = min(rnd.randint(1, 8), n - i)
        ops.append((rnd.choice(["equal", "replace", "replace"]), i, i + k, i, i + k))
        i += k
    if len(A.lines) > n:
        ops.append(("delete", n, len(A.lines), n, n))
    if len(B.lines) > n:
        ops.append(("insert", n, n, n, len(B.lines)))
    res = {"A": A, "B": B, "ops": ops, "opts": o, "norm": norm, "header_note": "",
           "stats": m.count_changes(ops)}
    return res


def table(res):
    app = FakeApp()
    m.TextComparisonApp._fill_diff_tree(app, res)
    return app.diff_tree.rows, app.diff_count_var.v


CASES = [(ws, case, ragged, seed) for ws in (False, True) for case in (False, True)
         for ragged in (False, True) for seed in range(3)]


@pytest.mark.parametrize("ws,case,ragged,seed", CASES)
def test_table_same_with_and_without_plans(before, ws, case, ragged, seed):
    res = result(random.Random(seed), ws, case, ragged)
    res["stats"] = m.displayed_stats(res)
    assert res["align_plans"], "worker keeps plans of the replaced blocks"
    with_plans = table(res)
    plain = dict(res)
    plain.pop("align_plans")
    assert table(plain) == with_plans
    old_rows = list(before.iter_column_diff_rows(res["A"], res["B"], res["ops"], "|", res["norm"]))
    new_rows = list(m.iter_column_diff_rows(res["A"], res["B"], res["ops"], "|", res["norm"],
                                            plans=res["align_plans"]))
    assert old_rows == new_rows


def test_fill_diff_tree_does_not_align_again(monkeypatch):
    res = result(random.Random(5), False, False, False)
    res["stats"] = m.displayed_stats(res)
    calls = []
    real = m._align_block
    monkeypatch.setattr(m, "_align_block", lambda *a, **k: calls.append(1) or real(*a, **k))
    table(res)
    assert calls == []
    res.pop("align_plans")
    table(res)
    assert calls, "without plans the blocks are aligned as before"


def test_no_column_mode_no_plans():
    res = result(random.Random(1), False, False, False)
    res["opts"] = dict(res["opts"], col_delim=None)
    m.displayed_stats(res)
    assert "align_plans" not in res


def test_other_callers_unchanged_by_plans(before):
    res = result(random.Random(7), True, True, True)
    res["stats"] = m.displayed_stats(res)
    plain = {k: v for k, v in res.items() if k != "align_plans"}
    assert m.char_statistics_text(res) == m.char_statistics_text(plain)
    assert m.char_change_segments(res) == m.char_change_segments(plain)
    assert list(m.iter_changed_pairs(res)) == list(m.iter_changed_pairs(plain))


def test_cancel_still_stops_displayed_stats():
    res = result(random.Random(2), False, False, False)
    ev = threading.Event()
    ev.set()
    with pytest.raises(m.Cancelled):
        m.displayed_stats(res, ev)
