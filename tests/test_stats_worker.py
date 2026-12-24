"""Statistics tab off the main thread: char_statistics_text must match an independent full-line oracle,
and the tab must show "Calculating..." / drop stale worker results correctly."""
import difflib
import threading
import time

import pytest

import text_compare_tool_new as m


def oracle_text(res):
    """Independent oracle: full-line SequenceMatcher(autojunk=False). For lines under 200 characters this is
    exactly the original algorithm; the original (autojunk=True on the first 1,000 characters) was wrong for
    longer lines."""
    if not res:
        return None
    st = res["stats"]
    added = removed = ws = alnum = special = n = 0
    special_chars = set(r"""!@#$%^&*()_+[]{}|;':",.<>?`~-=/\\""")
    for typ, _, _, old, new in m.iter_diff_rows(res["A"], res["B"], res["ops"],
                                                res["opts"]["col_delim"], res["norm"]):
        if typ != "Changed":
            continue
        n += 1
        if n > m.MAX_STAT_PAIRS:
            break
        sm = difflib.SequenceMatcher(None, old, new, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            removed += i2 - i1
            added += j2 - j1
            for c in old[i1:i2] + new[j1:j2]:
                if c.isspace():
                    ws += 1
                elif c.isalnum():
                    alnum += 1
                elif c in special_chars:
                    special += 1
    lines = [f"Changed lines: {st['changed']:,}   Removed lines: {st['removed']:,}   Added lines: {st['added']:,}", "",
             f"Characters added: {added:,}", f"Characters removed: {removed:,}",
             f"  - whitespace: {ws:,}", f"  - alphanumeric: {alnum:,}", f"  - special: {special:,}"]
    if st["changed"] > m.MAX_STAT_PAIRS:
        lines.append(f"\n(analysed the first {m.MAX_STAT_PAIRS:,} changed lines)")
    return "\n".join(lines)


def opts(old, new, col_delim=None):
    return {
        "old_path": str(old), "new_path": str(new),
        "enc_mode": "auto", "enc_old": "utf-8", "enc_new": "utf-8", "enc_both": "utf-8",
        "ignore_ws": False, "ignore_case": False, "context": 3,
        "sort_on": False, "sort_mode": "line", "sort_order": "asc", "sort_col": 1, "sort_delim": ",",
        "filter_on": False, "filters": [], "filter_delim": ",", "filter_match": "all",
        "col_delim": col_delim,
    }


def compare(tmp_path, old_lines, new_lines, col_delim=None, encoding="utf-8"):
    po, pn = tmp_path / "old.txt", tmp_path / "new.txt"
    po.write_bytes(("\n".join(old_lines) + "\n").encode(encoding))
    pn.write_bytes(("\n".join(new_lines) + "\n").encode(encoding))
    return m.compare_files(opts(po, pn, col_delim), threading.Event())


def mixed_lines(n, changed_every=3):
    old, new = [], []
    for i in range(n):
        o = f"row {i}, value={i * 7}; tag=[a{i % 5}] path=/x/{i}"
        old.append(o)
        new.append(o.replace("value", "val ue").replace(";", "#") + "!" if i % changed_every == 0 else o)
    return old, new


SCENARIOS = {
    "mixed": lambda: mixed_lines(300),
    "long_lines": lambda: ([("ab c," * 70) + str(i) for i in range(20)],
                           [("ab-c;" * 70) + str(i) for i in range(20)]),
    "thai": lambda: ([f"สวัสดี ครับ {i}" for i in range(30)], [f"สวัสดี ค่ะ {i}!" for i in range(30)]),
    "removed_added_only": lambda: (["a", "b", "c", "d"], ["a", "x1", "x2", "x3", "b", "d"]),
    "identical": lambda: (["same", "lines"], ["same", "lines"]),
    "unequal_replace": lambda: (["a", "b", "c", "z"], ["a", "B1", "B2", "B3", "B4", "z"]),
}


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_matches_old_algorithm(name, tmp_path):
    old, new = SCENARIOS[name]()
    res = compare(tmp_path, old, new)
    assert m.char_statistics_text(res) == oracle_text(res)


def test_matches_old_algorithm_column_mode(tmp_path):
    old = ["id,name,amt"] + [f"{i},n{i},{i * 3}" for i in range(50)]
    new = ["id,name,amt"] + [f"{i},n{i},{i * 3 + (i % 4 == 0)}" for i in range(50)]
    res = compare(tmp_path, old, new, col_delim=",")
    assert m.char_statistics_text(res) == oracle_text(res)


def test_truncation_note_matches_old(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "MAX_STAT_PAIRS", 7)
    old, new = mixed_lines(100, changed_every=1)
    res = compare(tmp_path, old, new)
    text = m.char_statistics_text(res)
    assert text == oracle_text(res)
    assert "(analysed the first 7 changed lines)" in text
    assert m.stat_pair_count(res["ops"]) == 7


def test_empty_result_is_none():
    assert m.char_statistics_text(None) is None


def test_pre_set_cancel_stops_early(tmp_path):
    old, new = mixed_lines(2000, changed_every=1)
    res = compare(tmp_path, old, new)
    ev = threading.Event()
    ev.set()
    assert m.char_statistics_text(res, ev) is None
    assert m.char_statistics_text(res, threading.Event()) == oracle_text(res)


def test_stat_pair_count_counts_changed_pairs(tmp_path):
    old, new = mixed_lines(300)
    res = compare(tmp_path, old, new)
    changed = sum(1 for r in m.iter_diff_rows(res["A"], res["B"], res["ops"]) if r[0] == "Changed")
    assert m.stat_pair_count(res["ops"]) == changed == 100


# ---------------------------------------------------------------- GUI: async fill, caching, staleness

def wait_stats(app, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        app.root.update()
        if not app._stats_running:
            return
        time.sleep(0.02)
    raise AssertionError("statistics worker did not finish")


def stats_shown(app):
    return app.stats_text.get("1.0", "end-1c")


@pytest.fixture
def async_stats(monkeypatch):
    monkeypatch.setattr(m, "STATS_INLINE_PAIRS", 0)


def test_large_result_shows_calculating_then_final(app, tmp_path, async_stats, monkeypatch):
    calls = []
    real = m.char_statistics_text
    monkeypatch.setattr(m, "char_statistics_text", lambda res, cancel=None: calls.append(1) or real(res, cancel))
    old, new = mixed_lines(300)
    app.result = compare(tmp_path, old, new)
    app._fill_statistics_tab()
    assert stats_shown(app) == "Calculating..."
    assert app._stats_running
    app._fill_statistics_tab()  # re-entering the tab while running must not start a second worker
    app._on_tab_changed()
    wait_stats(app)
    assert len(calls) == 1
    assert stats_shown(app) == oracle_text(app.result)
    assert app._stats_for is app.result


def test_cached_result_shows_immediately(app, tmp_path, async_stats):
    old, new = mixed_lines(300)
    app.result = compare(tmp_path, old, new)
    app._fill_statistics_tab()
    wait_stats(app)
    final = stats_shown(app)
    app._set_stats_text("")
    app._stats_for = app.result
    app._fill_statistics_tab()  # cached: nothing changes, no "Calculating..."
    assert stats_shown(app) == ""
    assert not app._stats_running
    assert final == oracle_text(app.result)


def test_stale_worker_result_is_dropped(app, tmp_path, async_stats):
    old, new = mixed_lines(300)
    first = compare(tmp_path, old, new)
    app.result = first
    app._fill_statistics_tab()
    gen = app._stats_gen
    # a new compare result arrives before the first worker posts
    second = compare(tmp_path, ["p", "q"], ["p", "Q"])
    app.result = second
    app._reset_statistics_tab()
    app._on_stats_ready(gen, first, "STALE")
    assert stats_shown(app) != "STALE"
    assert app._stats_for is not first
    app._fill_statistics_tab()
    wait_stats(app)
    assert stats_shown(app) == oracle_text(second)


def test_clear_while_running_leaves_tab_empty(app, tmp_path, async_stats):
    old, new = mixed_lines(300)
    app.result = compare(tmp_path, old, new)
    app._fill_statistics_tab()
    app._clear_file_result()
    end = time.time() + 2
    while time.time() < end:
        app.root.update()
        time.sleep(0.02)
    assert stats_shown(app) == ""
    assert not app._stats_running


def test_closing_cancels_stats_worker(app, tmp_path, async_stats):
    old, new = mixed_lines(300)
    app.result = compare(tmp_path, old, new)
    app._fill_statistics_tab()
    ev = app._stats_cancel
    app._on_closing()
    assert ev.is_set()
