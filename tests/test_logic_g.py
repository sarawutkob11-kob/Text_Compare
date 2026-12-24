"""G1-G4: long-line character statistics, atomic "Save diff", Clear Results while busy, and column-mode
totals that match the Differences table. All data is synthetic."""
import random
import re
import threading
import time
import zipfile
from collections import Counter

import pytest

import text_compare_tool_new as m
from test_stats_worker import compare, opts, oracle_text


def pump_idle(app, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        app.root.update()
        if not app._busy and app._q.empty():
            return
        time.sleep(0.01)
    raise AssertionError("task did not finish")


# ------------------------------------------------------------------------------- G1 long lines

def digits(n, seed=1):
    r = random.Random(seed)
    return "".join(r.choice("0123456789,") for _ in range(n))


def one_changed(line, pos):
    return line[:pos] + "X" + line[pos + 1:]


LONG_CASES = {
    "500_middle": (digits(500), one_changed(digits(500), 250)),
    "1121_last": (digits(1121), one_changed(digits(1121), 1120)),
    "5000_last": (digits(5000), one_changed(digits(5000), 4999)),
}


@pytest.mark.parametrize("name", sorted(LONG_CASES))
def test_g1_one_char_change_counts_one(name, tmp_path):
    old, new = LONG_CASES[name]
    res = compare(tmp_path, ["h", old, "t"], ["h", new, "t"])
    text = m.char_statistics_text(res)
    assert "Characters added: 1\nCharacters removed: 1\n" in text
    assert "compared only in part" not in text
    if name != "5000_last":
        assert text == oracle_text(res)


def test_g1_several_edits_match_full_line_oracle(tmp_path):
    old = [digits(900, i) for i in range(5)]
    new = [one_changed(one_changed(s, 100), 700)[:400] + "abc" + one_changed(one_changed(s, 100), 700)[400:]
           for s in old]
    res = compare(tmp_path, old, new)
    assert m.char_statistics_text(res) == oracle_text(res)


def test_g1_char_changes_tab_agrees(app, tmp_path):
    for i, name in enumerate(sorted(LONG_CASES)):
        old, new = LONG_CASES[name]
        d = tmp_path / str(i)
        d.mkdir()
        app._update_character_diff_tab(compare(d, [old], [new]))
        text = app.char_diff_text.get("1.0", "end-1c")
        assert "+1 chars, -1 chars" in text
        assert ("first 2,000 characters" in text) == (len(old) > 2000)


def test_g1_partly_compared_lines_are_reported(tmp_path):
    old, new = "a" + digits(6000, 1) + "b", "c" + digits(6000, 2) + "d"
    rem, add, partial, _ = m.char_changes(old, new)
    assert partial and 0 < len(rem) <= m.STAT_MAX_MIDDLE and 0 < len(add) <= m.STAT_MAX_MIDDLE
    assert "changed lines compared only in part: 1; the character counts are approximate" in m.char_statistics_text(
        compare(tmp_path, [old], [new]))


def test_g1_repetitive_long_line_is_bounded_and_reported(tmp_path):
    # without the work limit one pair like this takes over 10 seconds
    old, new = "ab c," * 400 + "1", "ab-c;" * 400 + "1"
    rem, add, partial, work = m.char_changes(old, new)
    assert partial and len(rem) == len(add) >= 800
    assert work < m.STAT_PAIR_WORK + m.STAT_MAX_MIDDLE ** 2 + 1
    assert "approximate" in m.char_statistics_text(compare(tmp_path, [old], [new]))


def test_g1_short_lines_never_use_the_work_limit():
    assert m.char_changes("a" * 199, "b" * 199) == ("a" * 199, "b" * 199, False, 0)


def test_g1_long_insert_is_exact():
    base = digits(400)
    assert m.char_changes(base, base[:200] + "x" * 9000 + base[200:]) == ("", "x" * 9000, False, 0)


def test_g1_work_limit_reports_the_real_number(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "STAT_WORK_LIMIT", 1)
    res = compare(tmp_path, [digits(500, i) for i in range(4)], [digits(500, i + 9) for i in range(4)])
    assert "(analysed the first 1 changed lines)" in m.char_statistics_text(res)


def test_g1_cancel_inside_a_long_pair():
    class CancelLater:
        calls = 0

        def is_set(self):
            self.calls += 1
            return self.calls > 3

    with pytest.raises(m.Cancelled):
        m.char_changes(digits(1000, 1), digits(1000, 2), CancelLater())


def test_g1_long_lines_do_not_run_on_the_main_thread(tmp_path):
    (tmp_path / "s").mkdir()
    assert m.stats_run_inline(compare(tmp_path / "s", ["a", "b"], ["a", "c"]))
    assert not m.stats_run_inline(compare(tmp_path, [digits(500)], [one_changed(digits(500), 3)]))


# ------------------------------------------------------------------------------- G2 save diff

ORIGINAL = b"previous report, must survive\r\n"


def start_save(app, dialogs, tmp_path, fmt, target):
    app.result = compare(tmp_path, ["a", "<b>", "c", "\u0e01"], ["a", "<B>", "c", "\u0e01", "d"])
    app.diff_format.set(fmt)
    dialogs["returns"]["asksaveasfilename"] = str(target)
    app._save_diff_file()


def expected_file(app, fmt, tmp_path):
    res, ref = app.result, tmp_path / "reference"
    A, B, ops, o = res["A"], res["B"], res["ops"], res["opts"]
    if fmt == "html":
        m.write_html_report(str(ref), A, B, ops, "old vs new", o["context"])
        return ref.read_bytes()
    names = ("Original: old.txt", "New: new.txt")
    if fmt == "context":
        return "".join(m.iter_context(A, B, ops, o["context"], *names)).encode("utf-8")
    return "".join(t for _, t in m.iter_unified(A, B, ops, o["context"], *names)).encode("utf-8")


@pytest.mark.parametrize("fmt", ["unified", "context", "html"])
def test_g2_success_writes_same_content(app, dialogs, tmp_path, fmt):
    target = tmp_path / "report.out"
    target.write_bytes(ORIGINAL)
    start_save(app, dialogs, tmp_path, fmt, target)
    pump_idle(app)
    assert target.read_bytes() == expected_file(app, fmt, tmp_path)
    assert not list(tmp_path.glob("*.tmp"))
    assert dialogs["showinfo"][-1][0][0] == "Saved"


@pytest.mark.parametrize("outcome", ["cancel", "error"])
@pytest.mark.parametrize("fmt", ["unified", "context", "html"])
def test_g2_cancel_or_error_keeps_existing_file(app, dialogs, tmp_path, monkeypatch, fmt, outcome):
    target = tmp_path / "report.out"
    target.write_bytes(ORIGINAL)
    seen = []

    def stop():
        seen.append(list(tmp_path.glob("*.tmp")))
        if outcome == "error":
            raise ValueError("disk problem")
        app._cancel.set()

    if fmt == "html":
        real = m.write_html_report
        monkeypatch.setattr(m, "write_html_report", lambda *a, **k: (real(*a, **k), stop()))
    else:
        def lines(*a):
            yield ("file", "partial\n") if fmt == "unified" else "partial\n"
            stop()
        monkeypatch.setattr(m, "iter_unified" if fmt == "unified" else "iter_context", lines)
    start_save(app, dialogs, tmp_path, fmt, target)
    pump_idle(app)
    assert seen and seen[0]  # it really was part way through the .tmp file
    assert target.read_bytes() == ORIGINAL
    assert not list(tmp_path.glob("*.tmp"))
    assert not dialogs["showinfo"]
    assert bool(dialogs["showerror"]) == (outcome == "error")


def test_g2_html_cancelled_inside_the_writer(tmp_path):
    lines = [f"row {i}" for i in range(6000)]
    res = compare(tmp_path, lines, [s + "!" for s in lines])
    target = tmp_path / "r.html"
    target.write_bytes(ORIGINAL)
    ev = threading.Event()
    ev.set()
    with pytest.raises(m.Cancelled):
        m.write_then_replace(str(target), lambda tmp: m.write_html_report(
            tmp, res["A"], res["B"], res["ops"], "t", 3, cancel=ev), ev)
    assert target.read_bytes() == ORIGINAL
    assert not list(tmp_path.glob("*.tmp"))


def test_g2_locked_target_reports_and_keeps_file(tmp_path, monkeypatch):
    target = tmp_path / "r.txt"
    target.write_bytes(ORIGINAL)

    def locked(*a):
        raise PermissionError("locked")
    monkeypatch.setattr(m.os, "replace", locked)
    with pytest.raises(RuntimeError, match="Cannot write"):
        m.write_then_replace(str(target), lambda tmp: open(tmp, "w").close())
    assert target.read_bytes() == ORIGINAL
    assert not list(tmp_path.glob("*.tmp"))


# ------------------------------------------------------------------------------- G3 clear while busy

def test_g3_clear_is_blocked_while_busy(app, tmp_path):
    res = compare(tmp_path, ["a"], ["b"])
    app._on_compare_done(res)
    assert app.clear_btn.instate(["!disabled"])
    gate = threading.Event()
    app._run_bg("Comparison", lambda progress, cancel: gate.wait(10), lambda r: None)
    try:
        assert app.clear_btn.instate(["disabled"])
        app.clear_btn.invoke()
        app._clear_results()
        assert app.result is res and app._busy
        assert app.cancel_btn.instate(["!disabled"]) and app.cancel_btn.winfo_manager()
        assert app.status_var.get() != "Ready"
    finally:
        gate.set()
    pump_idle(app)
    assert app.clear_btn.instate(["!disabled"])
    app.clear_btn.invoke()
    assert app.result is None


@pytest.mark.parametrize("outcome", ["cancel", "error"])
def test_g3_clear_enabled_again_after_cancel_or_error(app, outcome):
    def work(progress, cancel):
        raise m.Cancelled() if outcome == "cancel" else ValueError("x")
    app._run_bg("Comparison", work, lambda r: None)
    assert app.clear_btn.instate(["disabled"])
    pump_idle(app)
    assert app.clear_btn.instate(["!disabled"])


# ------------------------------------------------------------------------------- G4 totals = table

def rows(prefix, n):
    return [f"{i},{prefix}{i},x,y" for i in range(n)]


def compare_app(tmp_path, old, new, delim=","):
    (tmp_path / "old.txt").write_text("\n".join(old) + "\n", encoding="utf-8")
    (tmp_path / "new.txt").write_text("\n".join(new) + "\n", encoding="utf-8")
    return m.compare_with_row_stats(opts(tmp_path / "old.txt", tmp_path / "new.txt", delim), threading.Event())


def totals(res):
    st = res["stats"]
    return st["changed"], st["removed"], st["added"], st["total"]


def table_totals(res):
    c = Counter(r[0] for r in m.iter_diff_rows(res["A"], res["B"], res["ops"], res["opts"]["col_delim"], res["norm"]))
    return c["Changed"], c["Removed"], c["Added"], sum(c.values())


@pytest.mark.parametrize("na,nb,want", [(3, 2, (2, 1, 0, 3)), (2, 3, (2, 0, 1, 3)), (3, 3, (3, 0, 0, 3))])
def test_g4_column_mode_blocks(tmp_path, na, nb, want):
    res = compare_app(tmp_path, ["id,n,p,q"] + rows("a", na) + ["end,,,"], ["id,n,p,q"] + rows("b", nb) + ["end,,,"])
    assert totals(res) == want == table_totals(res)
    assert res["stats"]["blocks"] == 1


def test_g4_equal_size_block_aligned_out_of_step(tmp_path):
    old = ["h,h,h,h", "1,1,1,1", "2,2,2,2", "end,,,"]
    new = ["h,h,h,h", "2,2,2,9", "7,7,7,7", "end,,,"]
    res = compare_app(tmp_path, old, new)
    assert totals(res) == table_totals(res) == (1, 1, 1, 3)


def test_g4_other_modes_unchanged(tmp_path):
    old, new = ["h"] + rows("a", 3) + ["z"], ["h"] + rows("b", 2) + ["z"]
    res = compare_app(tmp_path, old, new, delim=None)
    assert totals(res) == (0, 3, 2, 5) == table_totals(res)
    assert res["stats"] == m.count_changes(res["ops"])


def test_g4_random_files_match_table_and_line_counts(tmp_path):
    r = random.Random(7)
    for i in range(25):
        old = ["a,b,c"] + [f"{r.randrange(6)},{r.randrange(3)},{r.randrange(3)}" for _ in range(30)]
        new = [s if r.random() < .6 else f"{r.randrange(6)},{r.randrange(3)},{r.randrange(3)}"
               for s in old if r.random() < .9]
        res = compare_app(tmp_path, old, new)
        changed, removed, added, total = totals(res)
        assert (changed, removed, added, total) == table_totals(res)
        diff_ops = [op for op in res["ops"] if op[0] != "equal"]
        assert changed + removed == sum(op[2] - op[1] for op in diff_ops)
        assert changed + added == sum(op[4] - op[3] for op in diff_ops)


def test_g4_cancel(tmp_path):
    res = compare_app(tmp_path, rows("a", 3), rows("b", 2))
    ev = threading.Event()
    ev.set()
    with pytest.raises(m.Cancelled):
        m.displayed_stats(res, ev)


def test_g4_app_bar_table_tabs_and_excel_agree(app, dialogs, tmp_path):
    old, new = ["id,n,p,q"] + rows("a", 3) + ["end,,,"], ["id,n,p,q"] + rows("b", 2) + ["end,,,"]
    for name, lines in (("old.csv", old), ("new.csv", new)):
        (tmp_path / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
    app.old_file_path.set(str(tmp_path / "old.csv"))
    app.new_file_path.set(str(tmp_path / "new.csv"))
    app.detect_columns.set(True)
    app.column_delimiter.set(",")
    app._start_comparison()
    pump_idle(app)
    assert totals(app.result) == (2, 1, 0, 3)
    assert app.res_changed_var.get() == "~ 2 changed"
    assert app.diff_count_var.get() == "3 differences: 2 changed, 1 removed, 0 added"
    types = Counter((app.diff_tree.set(i, "type"), app.diff_tree.set(i, "old_line")) for i in app.diff_tree.get_children())
    assert Counter(t for t, _ in types) == {"Changed": 2, "Removed": 1}
    assert "Change 2" in app.char_diff_text.get("1.0", "end-1c")
    stats = m.char_statistics_text(app.result)
    assert "Changed lines: 2 " in stats and "Characters added: 2\n" in stats

    out = tmp_path / "out.xlsx"
    dialogs["returns"]["asksaveasfilename"] = str(out)
    app._export_excel()
    pump_idle(app)
    with zipfile.ZipFile(out) as z:
        summary = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
    for label, value in (("Changed lines", 2), ("Removed lines (only in original)", 1),
                         ("Added lines (only in new)", 0), ("Total differences", 3)):
        assert re.search(re.escape(label) + rf"</t></is></c><c r=\"B\d+\"><v>{value}</v>", summary), label
