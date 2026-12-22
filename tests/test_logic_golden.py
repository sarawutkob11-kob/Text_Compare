"""Golden / characterization tests for module-level compare logic (AC-1).

Golden file is generated from the ORIGINAL code with:
    UPDATE_GOLDEN=1 python -m pytest tests/test_logic_golden.py -q
All sample data is synthetic (fake account numbers).
"""
import json
import os
import threading
from pathlib import Path

import pytest

import text_compare_tool_new as appmod

GOLDEN = Path(__file__).parent / "golden" / "compare_golden.json"

THAI_OLD = ["รหัส,ชื่อ,ยอด", "9000000001,สมชาย,100", "9000000002,สมหญิง,200",
            "9000000003,มานี,300", "9000000004,ปิติ,400"]
THAI_NEW = ["รหัส,ชื่อ,ยอด", "9000000001,สมชาย,100", "9000000002,สมหญิง,250",
            "9000000004,ปิติ,400", "9000000005,ชูใจ,500"]

UTF8_OLD = ["ID,NAME,AMOUNT", "9000000001,Alice,100", "9000000002,Bob,200",
            "9000000003,Carol,30", "9000000004,Dave,400", "9000000005,Erin,500",
            "  9000000006,Frank,600  "]
UTF8_NEW = ["ID,NAME,AMOUNT", "9000000001,alice,100", "9000000002,Bob,200",
            "9000000003,Carol,300", "9000000005,Erin,500", "9000000006,Frank,600",
            "9000000007,Gina,700"]

HDR_OLD = ["ACCOUNT_NO,CCY,PROD,BALANCE", "9000000001,THB,SA,100.50",
           "9000000002,USD,CA,200", "9000000003,THB,FD,3000"]
HDR_NEW = ["ACCOUNT_NO,CURRENCY,PROD,BALANCE,STATUS", "9000000001,THB,SA,100.50,A",
           "9000000002,USD,CA,250,A", "9000000003,THB,FD,3000,C"]

SAME = ["a", "b", "", "c d", "9000000001"]

DIFF_OLD = ["line one", "line two", "line three", "line four", "line five", "line six"]
DIFF_NEW = ["line one", "line 2", "line three", "line five", "line six", "line seven"]


def _write(path, lines, encoding, eol="\n", bom=False, final_eol=True):
    text = eol.join(lines) + (eol if final_eol else "")
    data = text.encode(encoding)
    if bom:
        data = b"\xef\xbb\xbf" + data
    path.write_bytes(data)


# name -> (old_lines, new_lines, encoding, writer kwargs old, writer kwargs new)
SAMPLES = {
    "utf8": (UTF8_OLD, UTF8_NEW, "utf-8",
             {"eol": "\r\n", "bom": True}, {"eol": "\n", "final_eol": False}),
    "cp874_thai": (THAI_OLD, THAI_NEW, "cp874", {}, {"eol": "\r\n"}),
    "csv_headers": (HDR_OLD, HDR_NEW, "utf-8", {}, {}),
    "identical": (SAME, SAME, "utf-8", {}, {"eol": "\r\n"}),
    "different": (DIFF_OLD, DIFF_NEW, "utf-8", {}, {}),
}

FILTER_COL = {"type": "column", "column_pattern": "3", "condition": "greater_than",
              "value": "100", "case_sensitive": False}
FILTER_CONTAINS = {"type": "line_contains", "column_pattern": "", "condition": "contains",
                   "value": "line", "case_sensitive": False}
FILTER_REGEX = {"type": "regex", "column_pattern": r"^9000000\d+", "condition": "contains",
                "value": "", "case_sensitive": True}

OPTION_SETS = {
    "default": {},
    "ignore_ws_case": {"ignore_ws": True, "ignore_case": True},
    "sort_number_desc": {"sort_on": True, "sort_mode": "number", "sort_order": "desc"},
    "sort_alpha_asc": {"sort_on": True, "sort_mode": "alphabetical"},
    "sort_column2": {"sort_on": True, "sort_mode": "column", "sort_col": 3, "sort_order": "desc"},
    "filter_column": {"filter_on": True, "filters": [FILTER_COL]},
    "filter_contains": {"filter_on": True, "filters": [FILTER_CONTAINS]},
    "filter_two_any": {"filter_on": True, "filters": [FILTER_COL, FILTER_REGEX],
                       "filter_match": "any"},
    "filter_two_all_sorted": {"filter_on": True, "filters": [FILTER_COL, FILTER_REGEX],
                              "filter_match": "all", "sort_on": True, "sort_mode": "number"},
    "enc_same": {"enc_mode": "same"},
    "enc_separate": {"enc_mode": "separate"},
    "no_col_detect": {"col_delim": None},
}


def base_options(old, new):
    return {
        "old_path": str(old), "new_path": str(new),
        "enc_mode": "auto", "enc_old": "utf-8", "enc_new": "utf-8", "enc_both": "utf-8",
        "ignore_ws": False, "ignore_case": False, "context": 3,
        "sort_on": False, "sort_mode": "line", "sort_order": "asc", "sort_col": 1,
        "sort_delim": ",",
        "filter_on": False, "filters": [], "filter_delim": ",", "filter_match": "all",
        "col_delim": ",",
    }


def build_samples(tmp_path):
    out = {}
    for name, (old, new, enc, okw, nkw) in SAMPLES.items():
        d = tmp_path / name
        d.mkdir()
        po, pn = d / "old.txt", d / "new.txt"
        _write(po, old, enc, **okw)
        _write(pn, new, enc, **nkw)
        out[name] = (po, pn, enc)
    return out


def make_opts(sample, po, pn, enc, oname):
    o = base_options(po, pn)
    ov = dict(OPTION_SETS[oname])
    if ov.get("enc_mode") == "same":
        ov["enc_both"] = enc
    if ov.get("enc_mode") == "separate":
        ov["enc_old"] = enc
        ov["enc_new"] = enc
    if "filters" in ov:
        ov["filters"] = [dict(f) for f in ov["filters"]]
    o.update(ov)
    return o


def serialize(res):
    A, B = res["A"], res["B"]
    return {
        "stats": res["stats"],
        "ops": [list(op) for op in res["ops"]],
        "A": {"lines": list(A.lines), "nums": list(A.nums), "encoding": A.encoding,
              "total": A.total, "header": A.header},
        "B": {"lines": list(B.lines), "nums": list(B.nums), "encoding": B.encoding,
              "total": B.total, "header": B.header},
        "header_note": res["header_note"],
        "col_delim": res["opts"]["col_delim"],
    }


def run_all(tmp_path):
    samples = build_samples(tmp_path)
    results = {}
    for sname, (po, pn, enc) in samples.items():
        for oname in OPTION_SETS:
            o = make_opts(sname, po, pn, enc, oname)
            res = appmod.compare_files(o, threading.Event())
            results[f"{sname}::{oname}"] = serialize(res)
    return results


def _normalize(x):
    # JSON round trip so tuples/lists/ints compare the same way as the golden file
    return json.loads(json.dumps(x, ensure_ascii=False))


@pytest.fixture(scope="module")
def all_results(tmp_path_factory):
    return _normalize(run_all(tmp_path_factory.mktemp("golden")))


def test_regenerate_golden_if_requested(all_results):
    if os.environ.get("UPDATE_GOLDEN") != "1":
        pytest.skip("set UPDATE_GOLDEN=1 to regenerate")
    GOLDEN.parent.mkdir(exist_ok=True)
    GOLDEN.write_text(json.dumps(all_results, ensure_ascii=False, indent=1, sort_keys=True),
                      encoding="utf-8")


def _golden():
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def test_golden_keys_cover_all_scenarios(all_results):
    assert set(_golden()) == set(all_results)
    assert len(all_results) == len(SAMPLES) * len(OPTION_SETS)


_KEYS = [f"{s}::{o}" for s in SAMPLES for o in OPTION_SETS]


@pytest.mark.parametrize("key", _KEYS)
def test_compare_matches_golden(key, all_results):
    golden = _golden()[key]
    got = all_results[key]
    for field in ("stats", "ops", "A", "B", "header_note", "col_delim"):
        assert got[field] == golden[field], f"{key}: {field} differs from golden"


# ---- sanity checks independent of golden (guard against a corrupt golden file) ----
def test_golden_sanity_identical(all_results):
    r = all_results["identical::default"]
    assert r["stats"]["total"] == 0
    assert r["A"]["lines"] == r["B"]["lines"] == SAME


def test_golden_sanity_encodings(all_results):
    assert all_results["cp874_thai::default"]["A"]["encoding"] == "cp874"
    assert all_results["cp874_thai::default"]["A"]["lines"][1] == "9000000001,สมชาย,100"
    assert all_results["utf8::default"]["A"]["encoding"] == "utf-8-sig"
    assert all_results["utf8::default"]["A"]["lines"][0] == "ID,NAME,AMOUNT"  # BOM stripped


def test_golden_sanity_sorted_nums_are_original_line_numbers(all_results):
    r = all_results["different::sort_alpha_asc"]
    lines, nums = r["A"]["lines"], r["A"]["nums"]
    for ln, n in zip(lines, nums):
        assert DIFF_OLD[n - 1] == ln


def test_golden_sanity_header_note_present_for_header_mismatch(all_results):
    assert all_results["csv_headers::default"]["header_note"]
    assert not all_results["identical::default"]["header_note"]


def test_ops_cover_every_line_exactly_once(all_results):
    for key, r in all_results.items():
        na, nb = len(r["A"]["lines"]), len(r["B"]["lines"])
        ai = bi = 0
        for tag, i1, i2, j1, j2 in r["ops"]:
            assert (i1, j1) == (ai, bi), key
            ai, bi = i2, j2
        assert (ai, bi) == (na, nb), key
