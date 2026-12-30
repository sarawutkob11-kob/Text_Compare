import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox
import os
import re
import bisect
import codecs
import difflib
import html
import queue
import threading
import time
import traceback
import zipfile
import zlib
import base64
from itertools import islice
from pathlib import Path

MAX_TREE_ROWS = 20000
MAX_UNIFIED_LINES = 30000
MAX_SBS_BLOCKS = 3000
FULL_VIEW_LIMIT = 20000
CHAR_DIFF_MAX_LINE = 400
MAX_CHAR_PAIRS_SBS = 20000
MAX_SBS_ROWS = 20000
MAX_CHAR_TAB = 300
MAX_STAT_PAIRS = 50000
EXCEL_ROWS_PER_SHEET = 1_000_000

AUTO_ENCODINGS = ["utf-8-sig", "cp874", "cp1252", "latin-1"]


class Cancelled(Exception):
    pass


def resolve_delim(d):
    return "\t" if d == "\\t" else d


def split_lines(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def read_text_lines(path, o, which):
    raw = Path(path).read_bytes()
    mode = o["enc_mode"]
    if mode == "auto":
        if raw.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
            cands = ["utf-32"]
        elif raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            cands = ["utf-16"]
        else:
            cands = AUTO_ENCODINGS
    elif mode == "same":
        cands = [o["enc_both"]]
    else:
        cands = [o["enc_old"] if which == "old" else o["enc_new"]]

    last = None
    for enc in cands:
        try:
            text = raw.decode(enc)
        except (UnicodeDecodeError, LookupError) as e:
            last = e
            continue
        return split_lines(text), enc
    raise ValueError(
        f"Could not read {os.path.basename(path)} with: {', '.join(cands)}\n{last}\n"
        "Try 'Auto-detect' or choose another encoding."
    )


class Side:
    __slots__ = ("lines", "nums", "keys", "encoding", "total", "header")


_NUM_RE = re.compile(r"-?\d+\.?\d*")
_DATE_RE = re.compile(r"(?<!\d)(?:19|20)\d{6}(?!\d)")


def _first_number(line):
    m = _NUM_RE.search(line)
    if m:
        s = m.group()
        try:
            return float(s) if "." in s else int(s)
        except ValueError:
            pass
    return float("inf")


def _to_number(s):
    try:
        return int(s)
    except ValueError:
        pass
    try:
        f = float(s)
        return None if f != f else f
    except ValueError:
        return None


def _column_key(delim, ci):
    def key(line):
        parts = line.split(delim)
        if ci < len(parts):
            v = parts[ci].strip()
            n = _to_number(v)
            if n is not None:
                return (0, n, "")
            return (1, 0, v.lower())
        return (2, 0, "")
    return key


def build_sort_key(o):
    mode = o["sort_mode"]
    if mode == "number":
        return _first_number
    if mode == "alphabetical":
        return lambda s: s.lower().strip()
    if mode == "column":
        return _column_key(resolve_delim(o["sort_delim"]), max(0, o["sort_col"] - 1))
    return make_norm(o) or (lambda s: s)


def _eval_condition(value, cond, fv):
    try:
        if cond == "equals":
            return value == fv
        if cond == "not_equals":
            return value != fv
        if cond == "contains":
            return fv in value
        if cond == "not_contains":
            return fv not in value
        if cond == "starts_with":
            return value.startswith(fv)
        if cond == "ends_with":
            return value.endswith(fv)
        if cond in ("greater_than", "less_than"):
            a, b = _to_number(value.strip()), _to_number(fv.strip())
            if a is not None and b is not None:
                return a > b if cond == "greater_than" else a < b
            return value > fv if cond == "greater_than" else value < fv
    except Exception:
        pass
    return True


def _make_single_filter(cfg, delim):
    ftype, cond = cfg["type"], cfg["condition"]
    cs = cfg["case_sensitive"]
    val = cfg["value"] if cs else cfg["value"].lower()

    if ftype == "regex":
        try:
            rx = re.compile(cfg["column_pattern"], 0 if cs else re.IGNORECASE)
        except re.error:
            return lambda line: True
        if cond == "equals":
            return lambda line: rx.fullmatch(line) is not None
        return lambda line: rx.search(line) is not None

    if ftype == "column":
        try:
            ci = int(cfg["column_pattern"]) - 1
        except ValueError:
            return lambda line: True

        def col_filter(line):
            parts = line.split(delim)
            if ci < 0 or ci >= len(parts):
                return False
            cell = parts[ci].strip()
            if not cs:
                cell = cell.lower()
            return _eval_condition(cell, cond, val)
        return col_filter

    def contains_filter(line):
        return _eval_condition(line if cs else line.lower(), cond, val)
    return contains_filter


def build_filter_predicate(o):
    delim = resolve_delim(o["filter_delim"])
    preds = [_make_single_filter(c, delim) for c in o["filters"]]
    if o["filter_match"] == "all":
        return lambda line: all(p(line) for p in preds)
    return lambda line: any(p(line) for p in preds)


def make_norm(o):
    ws, cs = o["ignore_ws"], o["ignore_case"]
    if ws and cs:
        return lambda s: s.strip().lower()
    if ws:
        return str.strip
    if cs:
        return str.lower
    return None


def prepare_side(lines, o):
    side = Side()
    side.total = len(lines)
    side.header = lines[0] if lines else ""
    idx = None
    if o["filter_on"] and o["filters"]:
        pred = build_filter_predicate(o)
        idx = [i for i, l in enumerate(lines) if pred(l)]
    if o["sort_on"]:
        if idx is None:
            idx = list(range(len(lines)))
        key = build_sort_key(o)
        idx.sort(key=lambda i: key(lines[i]), reverse=(o["sort_order"] == "desc"))
    if idx is None:
        side.lines = lines
        side.nums = range(1, len(lines) + 1)
    else:
        side.lines = [lines[i] for i in idx]
        side.nums = [i + 1 for i in idx]
    norm = make_norm(o)
    side.keys = side.lines if norm is None else [norm(l) for l in side.lines]
    return side


def _lis(pairs):
    tails, tails_idx = [], []
    prev = [-1] * len(pairs)
    for k, (_, bi) in enumerate(pairs):
        pos = bisect.bisect_left(tails, bi)
        if pos == len(tails):
            tails.append(bi)
            tails_idx.append(k)
        else:
            tails[pos] = bi
            tails_idx[pos] = k
        prev[k] = tails_idx[pos - 1] if pos > 0 else -1
    res = []
    k = tails_idx[-1] if tails_idx else -1
    while k != -1:
        res.append(pairs[k])
        k = prev[k]
    res.reverse()
    return res


def _fallback(a, b, alo, ahi, blo, bhi, out):
    big = (ahi - alo) > 5000 or (bhi - blo) > 5000
    sm = difflib.SequenceMatcher(None, a[alo:ahi], b[blo:bhi], autojunk=big)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        out.append((tag, alo + i1, alo + i2, blo + j1, blo + j2))


# patience diff: anchor on lines unique to both sides, recurse on the gaps, difflib only as fallback
def _diff_range(a, b, alo, ahi, blo, bhi, out, cancel, depth):
    if cancel is not None and cancel.is_set():
        raise Cancelled()

    i0, j0 = alo, blo
    while alo < ahi and blo < bhi and a[alo] == b[blo]:
        alo += 1
        blo += 1
    if alo > i0:
        out.append(("equal", i0, alo, j0, blo))

    ah, bh = ahi, bhi
    while alo < ahi and blo < bhi and a[ahi - 1] == b[bhi - 1]:
        ahi -= 1
        bhi -= 1

    if alo == ahi and blo == bhi:
        pass
    elif alo == ahi:
        out.append(("insert", alo, alo, blo, bhi))
    elif blo == bhi:
        out.append(("delete", alo, ahi, blo, blo))
    else:
        anchors = []
        if depth < 400:
            pos_a = {}
            for i in range(alo, ahi):
                x = a[i]
                pos_a[x] = -1 if x in pos_a else i
            pos_b = {}
            for j in range(blo, bhi):
                x = b[j]
                pos_b[x] = -1 if x in pos_b else j
            pairs = []
            for x, i in pos_a.items():
                if i >= 0:
                    j = pos_b.get(x, -1)
                    if j >= 0:
                        pairs.append((i, j))
            if pairs:
                anchors = _lis(pairs)
        if not anchors:
            _fallback(a, b, alo, ahi, blo, bhi, out)
        else:
            pa, pb = alo, blo
            for ai, bi in anchors:
                if ai > pa or bi > pb:
                    _diff_range(a, b, pa, ai, pb, bi, out, cancel, depth + 1)
                out.append(("equal", ai, ai + 1, bi, bi + 1))
                pa, pb = ai + 1, bi + 1
            if ahi > pa or bhi > pb:
                _diff_range(a, b, pa, ahi, pb, bhi, out, cancel, depth + 1)

    if ah > ahi:
        out.append(("equal", ahi, ah, bhi, bh))


def merge_opcodes(ops):
    res = []
    for tag, i1, i2, j1, j2 in ops:
        if i1 == i2 and j1 == j2:
            continue
        if tag == "equal":
            if res and res[-1][0] == "equal" and res[-1][2] == i1:
                p = res[-1]
                res[-1] = ("equal", p[1], i2, p[3], j2)
            else:
                res.append((tag, i1, i2, j1, j2))
        else:
            if res and res[-1][0] != "equal":
                _, pi1, _, pj1, _ = res.pop()
                i1, j1 = pi1, pj1
            t = "replace" if (i2 > i1 and j2 > j1) else ("delete" if i2 > i1 else "insert")
            res.append((t, i1, i2, j1, j2))
    return res


def compute_opcodes(a, b, cancel=None):
    out = []
    _diff_range(a, b, 0, len(a), 0, len(b), out, cancel, 0)
    return merge_opcodes(out)


def count_changes(ops):
    changed = removed = added = blocks = 0
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            continue
        blocks += 1
        if tag == "replace" and i2 - i1 == j2 - j1:
            changed += i2 - i1
        else:
            removed += i2 - i1
            added += j2 - j1
    return {"changed": changed, "removed": removed, "added": added,
            "blocks": blocks, "total": changed + removed + added}


def diff_columns(old, new, delim, norm):
    if not delim:
        return []
    a, b = old.split(delim), new.split(delim)
    out = []
    for c in range(max(len(a), len(b))):
        x = a[c] if c < len(a) else ""
        y = b[c] if c < len(b) else ""
        if (norm(x) if norm else x) != (norm(y) if norm else y):
            out.append((c + 1, x.strip(), y.strip()))
    return out


def detect_delim(header, current):
    if not current or current in header:
        return current
    best = max("|\t;,~", key=header.count)
    return best if header.count(best) else current


def header_notice(A, B, delim, norm):
    if not delim:
        return ""
    cols = diff_columns(A.header, B.header, delim, norm)
    if not cols:
        return ""
    parts = [f"col {c}: '{x}' → '{y}'" for c, x, y in cols[:5]]
    more = f" (+{len(cols) - 5} more)" if len(cols) > 5 else ""
    return "Header (first line) differs — " + "; ".join(parts) + more


def _header_pair(A, B, delim):
    if not delim:
        return None
    return ([c.strip() for c in A.header.split(delim)], [c.strip() for c in B.header.split(delim)])


# display only: Column / Description cells and the header warning; exports keep the full text
def _clip(s, n=300):
    return s if len(s) <= n else s[:n] + "… (cut)"


def _col_label(headers, c):
    if not headers:
        return str(c)
    ha, hb = headers
    x = ha[c - 1] if c <= len(ha) else ""
    y = hb[c - 1] if c <= len(hb) else ""
    if not x and not y:
        return str(c)
    return f"{c}: {x if x == y else f'{x} → {y}'}"


ALIGN_MAX_CELLS = 160000


# monotone alignment of a replaced block: pairs as many lines as possible, preferring those sharing columns
def _align_block(al, bl, delim, norm, cancel=None):
    na, nb = len(al), len(bl)
    if na * nb > ALIGN_MAX_CELLS:
        return None
    fix = (lambda s: norm(s)) if norm else (lambda s: s)

    def cells(x):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        return [fix(c) for c in x.split(delim)]

    sa = [cells(x) for x in al]
    sb = [cells(x) for x in bl]

    def sim(x, y):
        n = max(len(x), len(y))
        return sum(1 for p, q in zip(x, y) if p == q) / n if n else 0.0

    best = [[0.0] * (nb + 1) for _ in range(na + 1)]
    pair = [[None] * (nb + 1) for _ in range(na + 1)]
    for i in range(na - 1, -1, -1):
        for j in range(nb - 1, -1, -1):
            # per pair, not per row: with a single line on one side a row is the whole job
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            s = sim(sa[i], sb[j]) + 0.01
            b = max(best[i + 1][j], best[i][j + 1])
            if s + best[i + 1][j + 1] >= b:
                best[i][j] = s + best[i + 1][j + 1]
                pair[i][j] = True
            else:
                best[i][j] = b
    out = []
    i = j = 0
    while i < na and j < nb:
        if pair[i][j]:
            out.append((i, j))
            i += 1
            j += 1
        elif best[i + 1][j] >= best[i][j + 1]:
            out.append((i, None))
            i += 1
        else:
            out.append((None, j))
            j += 1
    out += [(k, None) for k in range(i, na)] + [(None, k) for k in range(j, nb)]
    return out


# plans: {(i1, i2, j1, j2): _align_block result} of replaced blocks already aligned (skips doing it again)
def iter_diff_rows(A, B, ops, col_delim=None, norm=None, cancel=None, plans=None):
    al, bl, an, bn = A.lines, B.lines, A.nums, B.nums
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            continue
        if tag == "replace" and col_delim:
            key = (i1, i2, j1, j2)
            plan = plans[key] if plans is not None and key in plans else _align_block(
                al[i1:i2], bl[j1:j2], col_delim, norm, cancel)
            if plan is not None:
                for i, j in plan:
                    if i is not None and j is not None:
                        yield ("Changed", an[i1 + i], bn[j1 + j], al[i1 + i], bl[j1 + j])
                    elif i is not None:
                        yield ("Removed", an[i1 + i], None, al[i1 + i], "")
                    else:
                        yield ("Added", None, bn[j1 + j], "", bl[j1 + j])
                continue
        if tag == "replace" and i2 - i1 == j2 - j1:
            for k in range(i2 - i1):
                yield ("Changed", an[i1 + k], bn[j1 + k], al[i1 + k], bl[j1 + k])
        else:
            for i in range(i1, i2):
                yield ("Removed", an[i], None, al[i], "")
            for j in range(j1, j2):
                yield ("Added", None, bn[j], "", bl[j])


def _line_label(onum, nnum):
    if onum is None:
        return f"{nnum} (new)"
    if nnum is None:
        return f"{onum} (old)"
    return str(onum) if onum == nnum else f"{onum} (old) / {nnum} (new)"


def _value_segs(old, new):
    if not old or not new or len(old) > CHAR_DIFF_MAX_LINE or len(new) > CHAR_DIFF_MAX_LINE:
        return None, None
    ls, rs = char_segments(old, new)
    return ([(t, g.endswith("_char")) for t, g in ls],
            [(t, g.endswith("_char")) for t, g in rs])


# columns that identify the account / contract / line and its main characteristics (RAMC_R3 *.DAT headers)
KEY_COLUMNS = (
    "V_ACCOUNT_NUMBER", "V_XX_ACCOUNT_NUMBER", "V_CONTRACT_CODE", "V_OLD_CONTRACT_CODE",
    "V_CREDIT_LINE_CODE", "V_MITIGANT_CODE", "ACCT_IDENTIFIER_NUM",
    "V_CCY_CODE", "V_PROD_CODE", "V_INSTRUMENT_TYPE_CD",
    "N_XX_SPREAD", "N_XX_FLOAT_SPREAD", "N_FLOAT_SPREAD", "N_INT_RATE_SPREAD",
)


def _key_map(header_parts):
    pos = {}
    for i, h in enumerate(header_parts):
        pos.setdefault(h, i)
    return {k: pos[k] for k in KEY_COLUMNS if k in pos}


def _key_text(old, new, delim, kmaps):
    ka, kb = kmaps
    if not ka and not kb:
        return ""
    pa = old.split(delim) if old else []
    pb = new.split(delim) if new else []
    out = []
    for name in KEY_COLUMNS:
        ia, ib = ka.get(name), kb.get(name)
        x = pa[ia].strip() if ia is not None and ia < len(pa) else ""
        y = pb[ib].strip() if ib is not None and ib < len(pb) else ""
        val = x if x == y else (f"{x} → {y}" if x and y else x or y)
        if val:
            out.append(f"{name}={val}")
    return "; ".join(out)


# one row per differing column of a changed line; other rows keep the whole line
def iter_column_diff_rows(A, B, ops, col_delim=None, norm=None, with_segs=False, cancel=None, plans=None):
    headers = _header_pair(A, B, col_delim)
    kmaps = (_key_map(headers[0]), _key_map(headers[1])) if headers else ({}, {})
    for typ, onum, nnum, old, new in iter_diff_rows(A, B, ops, col_delim, norm, cancel, plans):
        label = _line_label(onum, nnum)
        cols = diff_columns(old, new, col_delim, norm) if typ == "Changed" else []
        keys = _key_text(old, new, col_delim, kmaps) if headers else ""
        if cols:
            for c, x, y in cols:
                osegs, nsegs = _value_segs(x, y) if with_segs else (None, None)
                name = _col_label(headers, c)
                yield (typ, onum, nnum, name, x, y, keys or f"Column {name} of line {label} differs", osegs, nsegs)
        else:
            desc = keys or {"Changed": f"Line {label} differs",
                            "Removed": f"Line {label} only in original",
                            "Added": f"Line {label} only in new"}[typ]
            yield (typ, onum, nnum, "", old, new, desc, None, None)


def group_opcodes(codes, n):
    codes = list(codes)
    if not codes:
        codes = [("equal", 0, 1, 0, 1)]
    if codes[0][0] == "equal":
        tag, i1, i2, j1, j2 = codes[0]
        codes[0] = tag, max(i1, i2 - n), i2, max(j1, j2 - n), j2
    if codes[-1][0] == "equal":
        tag, i1, i2, j1, j2 = codes[-1]
        codes[-1] = tag, i1, min(i2, i1 + n), j1, min(j2, j1 + n)
    nn = n + n
    group = []
    for tag, i1, i2, j1, j2 in codes:
        if tag == "equal" and i2 - i1 > nn:
            group.append((tag, i1, min(i2, i1 + n), j1, min(j2, j1 + n)))
            yield group
            group = []
            i1, j1 = max(i1, i2 - n), max(j1, j2 - n)
        group.append((tag, i1, i2, j1, j2))
    if group and not (len(group) == 1 and group[0][0] == "equal"):
        yield group


def _urange(start, stop):
    beginning = start + 1
    length = stop - start
    if length == 1:
        return str(beginning)
    if not length:
        beginning -= 1
    return f"{beginning},{length}"


def iter_unified(A, B, ops, n, fromfile, tofile):
    started = False
    for group in group_opcodes(ops, n):
        if not started:
            started = True
            yield ("file", f"--- {fromfile}\n")
            yield ("file", f"+++ {tofile}\n")
        first, last = group[0], group[-1]
        yield ("hunk", f"@@ -{_urange(first[1], last[2])} +{_urange(first[3], last[4])} @@\n")
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                for k in range(i1, i2):
                    yield (" ", " " + A.lines[k] + "\n")
                continue
            if tag in ("replace", "delete"):
                for k in range(i1, i2):
                    yield ("-", "-" + A.lines[k] + "\n")
            if tag in ("replace", "insert"):
                for k in range(j1, j2):
                    yield ("+", "+" + B.lines[k] + "\n")


# trims the common prefix/suffix, then compares by position (equal length) or difflib (small gap), so long lines stay fast
def char_segments(old, new):
    p = len(os.path.commonprefix((old, new)))
    s = len(os.path.commonprefix((old[p:][::-1], new[p:][::-1])))
    mo, mn = old[p:len(old) - s], new[p:len(new) - s]
    ls, rs = [], []

    def eq(lt, rt):
        if lt:
            ls.append((lt, "removed_line"))
            rs.append((rt, "added_line"))

    def diff(lt, rt):
        if lt:
            ls.append((lt, "removed_char"))
        if rt:
            rs.append((rt, "added_char"))

    eq(old[:p], new[:p])
    if len(mo) == len(mn):
        i, n = 0, len(mo)
        while i < n:
            same = mo[i] == mn[i]
            j = i + 1
            while j < n and (mo[j] == mn[j]) == same:
                j += 1
            (eq if same else diff)(mo[i:j], mn[i:j])
            i = j
    elif len(mo) <= CHAR_DIFF_MAX_LINE and len(mn) <= CHAR_DIFF_MAX_LINE:
        sm = difflib.SequenceMatcher(None, mo, mn, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            (eq if tag == "equal" else diff)(mo[i1:i2], mn[j1:j2])
    else:
        diff(mo, mn)
    eq(old[len(old) - s:], new[len(new) - s:])
    return ls, rs


def _crange(start, stop):
    beginning = start + 1
    length = stop - start
    if not length:
        beginning -= 1
    if length <= 1:
        return str(beginning)
    return f"{beginning},{beginning + length - 1}"


def iter_context(A, B, ops, n, fromfile, tofile):
    prefix = {"insert": "+ ", "delete": "- ", "replace": "! ", "equal": "  "}
    started = False
    for group in group_opcodes(ops, n):
        if not started:
            started = True
            yield f"*** {fromfile}\n"
            yield f"--- {tofile}\n"
        first, last = group[0], group[-1]
        yield "***************\n"
        yield f"*** {_crange(first[1], last[2])} ****\n"
        if any(tag in ("replace", "delete") for tag, _, _, _, _ in group):
            for tag, i1, i2, _, _ in group:
                if tag != "insert":
                    for k in range(i1, i2):
                        yield prefix[tag] + A.lines[k] + "\n"
        yield f"--- {_crange(first[3], last[4])} ----\n"
        if any(tag in ("replace", "insert") for tag, _, _, _, _ in group):
            for tag, _, _, j1, j2 in group:
                if tag != "delete":
                    for k in range(j1, j2):
                        yield prefix[tag] + B.lines[k] + "\n"


# .xlsx is a zip of XML files, written by hand so no extra package is needed
_XML_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]")
_COLS = "ABCDEFGHIJ"
_X_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
_XML_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def _xs(v):
    v = _XML_BAD.sub("", v)
    if len(v) > 32000:
        v = v[:32000] + "…"
    return v.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class _XlsxSheet:
    def __init__(self, zf, index, widths, freeze=False):
        self.f = zf.open(f"xl/worksheets/sheet{index}.xml", "w", force_zip64=True)
        self.row = 0
        self.buf = []
        self.ncols = len(widths)
        pane = ('<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
                if freeze else "")
        cols = "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>'
                       for i, w in enumerate(widths))
        self._w(f'{_XML_HEAD}<worksheet xmlns="{_X_NS}"><sheetViews>'
                f'<sheetView workbookViewId="0">{pane}</sheetView></sheetViews>'
                f'<cols>{cols}</cols><sheetData>')

    def _w(self, s):
        self.f.write(s.encode("utf-8"))

    # a list value is rich text: [(text, highlighted), ...]
    def add(self, values, style=0, cell_styles=None):
        self.row += 1
        r = self.row
        parts = [f'<row r="{r}">']
        for i, v in enumerate(values):
            if v is None or v == "":
                continue
            ref = f"{_COLS[i]}{r}"
            cs = (cell_styles or {}).get(i, style)
            st = f' s="{cs}"' if cs else ""
            if isinstance(v, list):
                runs = "".join(
                    ('<r><rPr><b/><color rgb="FFC00000"/></rPr>' if hl else '<r>')
                    + f'<t xml:space="preserve">{_xs(t)}</t></r>' for t, hl in v)
                parts.append(f'<c r="{ref}" t="inlineStr"{st}><is>{runs}</is></c>')
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                parts.append(f'<c r="{ref}"{st}><v>{v}</v></c>')
            else:
                # inline strings, so text is never treated as a formula
                parts.append(f'<c r="{ref}" t="inlineStr"{st}><is>'
                             f'<t xml:space="preserve">{_xs(str(v))}</t></is></c>')
        parts.append("</row>")
        self.buf.append("".join(parts))
        if len(self.buf) >= 500:
            self.flush()

    def flush(self):
        if self.buf:
            self._w("".join(self.buf))
            self.buf = []

    def close(self, autofilter=False):
        self.flush()
        tail = "</sheetData>"
        if autofilter and self.row > 1:
            tail += f'<autoFilter ref="A1:{_COLS[self.ncols - 1]}{self.row}"/>'
        self._w(tail + "</worksheet>")
        self.f.close()


_XLSX_STYLES = (
    f'{_XML_HEAD}<styleSheet xmlns="{_X_NS}">'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
    '<fills count="8"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FF305496"/><bgColor indexed="64"/></patternFill></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FFE6FFE6"/><bgColor indexed="64"/></patternFill></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FFFFE6E6"/><bgColor indexed="64"/></patternFill></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FFFEF9E7"/><bgColor indexed="64"/></patternFill></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FFFFC7CE"/><bgColor indexed="64"/></patternFill></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FFC6EFCE"/><bgColor indexed="64"/></patternFill></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="7">'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
    '<xf numFmtId="0" fontId="0" fillId="3" borderId="0" xfId="0" applyFill="1"/>'
    '<xf numFmtId="0" fontId="0" fillId="4" borderId="0" xfId="0" applyFill="1"/>'
    '<xf numFmtId="0" fontId="0" fillId="5" borderId="0" xfId="0" applyFill="1"/>'
    '<xf numFmtId="0" fontId="0" fillId="6" borderId="0" xfId="0" applyFill="1"/>'
    '<xf numFmtId="0" fontId="0" fillId="7" borderId="0" xfId="0" applyFill="1"/>'
    '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    '</styleSheet>'
)
_TYPE_STYLE = {"Added": 2, "Removed": 3, "Changed": 4}


def export_diff_to_excel(path, meta_rows, rows_iter, total, progress=None, cancel=None):
    tmp = path + ".tmp"
    names = ["Summary"]
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
            s0 = _XlsxSheet(zf, 1, [34, 90])
            for label, value in meta_rows:
                s0.add([label, value])
            s0.close()

            headers = ["#", "Type", "Old line", "New line", "Column", "Old value", "New value", "Description"]
            widths = [10, 10, 10, 10, 26, 50, 50, 90]

            def new_sheet():
                names.append("Differences" if len(names) == 1 else f"Differences {len(names)}")
                sh = _XlsxSheet(zf, len(names), widths, freeze=True)
                sh.add(headers, style=1)
                return sh

            sh = new_sheet()
            in_sheet = 0
            try:
                for n, (typ, onum, nnum, col, otext, ntext, desc, osegs, nsegs) in enumerate(rows_iter, 1):
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    if in_sheet >= EXCEL_ROWS_PER_SHEET:
                        sh.close(autofilter=True)
                        sh = new_sheet()
                        in_sheet = 0
                    sh.add([n, typ, onum, nnum, col, osegs or otext, nsegs or ntext, desc],
                           style=_TYPE_STYLE.get(typ, 0),
                           cell_styles={5: 5, 6: 6} if typ == "Changed" else None)
                    in_sheet += 1
                    if progress is not None and n % 5000 == 0:
                        progress(f"Writing Excel... {n:,} rows", 10 + 80 * min(1.0, n / max(total, 1)))
            except BaseException:
                if not sh.f.closed:
                    sh.f.close()
                raise
            sh.close(autofilter=True)

            if progress is not None:
                progress("Saving Excel file...", 95)
            count = len(names)
            ct = (f'{_XML_HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                  '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                  '<Default Extension="xml" ContentType="application/xml"/>'
                  '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                  '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>')
            for i in range(1, count + 1):
                ct += (f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
                       'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
            zf.writestr("[Content_Types].xml", ct + "</Types>")
            zf.writestr("_rels/.rels",
                        f'{_XML_HEAD}<Relationships xmlns="{_PKG_REL}"><Relationship Id="rId1" '
                        f'Type="{_R_NS}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
            sheets = "".join(f'<sheet name="{nm}" sheetId="{i}" r:id="rId{i}"/>' for i, nm in enumerate(names, 1))
            zf.writestr("xl/workbook.xml",
                        f'{_XML_HEAD}<workbook xmlns="{_X_NS}" xmlns:r="{_R_NS}"><sheets>{sheets}</sheets></workbook>')
            rels = "".join(f'<Relationship Id="rId{i}" Type="{_R_NS}/worksheet" Target="worksheets/sheet{i}.xml"/>'
                           for i in range(1, count + 1))
            rels += f'<Relationship Id="rId{count + 1}" Type="{_R_NS}/styles" Target="styles.xml"/>'
            zf.writestr("xl/_rels/workbook.xml.rels",
                        f'{_XML_HEAD}<Relationships xmlns="{_PKG_REL}">{rels}</Relationships>')
            zf.writestr("xl/styles.xml", _XLSX_STYLES)
        try:
            os.replace(tmp, path)
        except PermissionError:
            raise RuntimeError(f"Cannot write {path}\nIf it is open in Excel, close it and try again.")
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
    return count - 1


def write_html_report(path, A, B, ops, title, context, progress=None, cancel=None, total=0):
    css = ("body{font-family:Segoe UI,Arial,sans-serif;font-size:13px}"
           "table{border-collapse:collapse;width:100%;table-layout:fixed}"
           "td,th{border:1px solid #ddd;padding:1px 6px;vertical-align:top;font-family:Consolas,monospace;"
           "white-space:pre-wrap;word-break:break-all}th{background:#305496;color:#fff}"
           "td.n{width:60px;color:#888;text-align:right;background:#f6f6f6}"
           ".add{background:#e6ffe6}.del{background:#ffe6e6}.sep{background:#e6f7ff;color:#1890ff;text-align:center}"
           ".ca{background:#90ee90}.cd{background:#ffb6c1}")
    esc = html.escape
    written = [0]

    def row(f, onum, otext, nnum, ntext, lc="", rc=""):
        f.write(f"<tr><td class='n'>{'' if onum is None else onum}</td><td class='{lc}'>{otext}</td>"
                f"<td class='n'>{'' if nnum is None else nnum}</td><td class='{rc}'>{ntext}</td></tr>")
        written[0] += 1
        if written[0] % 5000 == 0:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            if progress is not None:
                progress(f"Writing HTML... {written[0]:,} rows", 10 + 80 * min(1.0, written[0] / max(total * 2, 1)))

    def eq(f, i, j):
        row(f, A.nums[i], esc(A.lines[i]), B.nums[j], esc(B.lines[j]))

    with open(path, "w", encoding="utf-8") as f:
        f.write(f"<!doctype html><meta charset='utf-8'><title>{esc(title)}</title><style>{css}</style>"
                f"<h2>{esc(title)}</h2><table><tr><th style='width:60px'>#</th><th>Original</th>"
                "<th style='width:60px'>#</th><th>New</th></tr>")
        last = len(ops) - 1
        char_pairs = 0
        for idx, (tag, i1, i2, j1, j2) in enumerate(ops):
            if tag == "equal":
                cnt = i2 - i1
                if context <= 0 or cnt <= 2 * context + 1:
                    for k in range(cnt):
                        eq(f, i1 + k, j1 + k)
                else:
                    head = 0 if idx == 0 else context
                    tail = 0 if idx == last else context
                    for k in range(head):
                        eq(f, i1 + k, j1 + k)
                    f.write(f"<tr><td colspan='4' class='sep'>⋯ {cnt - head - tail:,} identical lines ⋯</td></tr>")
                    for k in range(cnt - tail, cnt):
                        eq(f, i1 + k, j1 + k)
                continue
            na, nb = i2 - i1, j2 - j1
            if tag == "replace" and na == nb:
                for k in range(na):
                    old, new = A.lines[i1 + k], B.lines[j1 + k]
                    if char_pairs < 20000 and len(old) <= CHAR_DIFF_MAX_LINE and len(new) <= CHAR_DIFF_MAX_LINE:
                        char_pairs += 1
                        ls, rs = char_segments(old, new)
                        oh = "".join(f"<span class='cd'>{esc(t)}</span>" if g == "removed_char" else esc(t) for t, g in ls)
                        nh = "".join(f"<span class='ca'>{esc(t)}</span>" if g == "added_char" else esc(t) for t, g in rs)
                    else:
                        oh, nh = esc(old), esc(new)
                    row(f, A.nums[i1 + k], oh, B.nums[j1 + k], nh, "del", "add")
            else:
                for k in range(max(na, nb)):
                    if k < na and k < nb:
                        row(f, A.nums[i1 + k], esc(A.lines[i1 + k]), B.nums[j1 + k], esc(B.lines[j1 + k]), "del", "add")
                    elif k < na:
                        row(f, A.nums[i1 + k], esc(A.lines[i1 + k]), None, "", "del", "")
                    else:
                        row(f, None, "", B.nums[j1 + k], esc(B.lines[j1 + k]), "", "add")
        f.write("</table>")


def compare_files(o, cancel, progress=None):
    t0 = time.time()
    if progress:
        progress("Reading files...", 5)
    a_raw, enc_a = read_text_lines(o["old_path"], o, "old")
    b_raw, enc_b = read_text_lines(o["new_path"], o, "new")
    if cancel.is_set():
        raise Cancelled()
    o["col_delim"] = detect_delim(a_raw[0] if a_raw else "", o["col_delim"])
    if progress:
        progress("Filtering / sorting...", 25)
    A = prepare_side(a_raw, o)
    B = prepare_side(b_raw, o)
    A.encoding, B.encoding = enc_a, enc_b
    if cancel.is_set():
        raise Cancelled()
    if progress:
        progress("Comparing...", 40)
    ops = compute_opcodes(A.keys, B.keys, cancel)
    stats = count_changes(ops)
    norm = make_norm(o)
    return {"A": A, "B": B, "ops": ops, "stats": stats, "opts": o, "norm": norm,
            "header_note": header_notice(A, B, o["col_delim"], norm),
            "elapsed": time.time() - t0}


# ---- UI constants & helpers (no Tk unless noted) ----
FONT_FAMILY_UI = "Segoe UI"
FONT_FAMILY_UI_SEMIBOLD = "Segoe UI Semibold"
FONT_FAMILY_MONO = "Consolas"
FONT_UI = (FONT_FAMILY_UI, 10)
FONT_UI_BOLD = (FONT_FAMILY_UI, 10, "bold")
FONT_UI_SEMIBOLD = (FONT_FAMILY_UI_SEMIBOLD, 10)
FONT_UI_SMALL = (FONT_FAMILY_UI, 9)
FONT_UI_SMALL_SEMIBOLD = (FONT_FAMILY_UI_SEMIBOLD, 9)
FONT_SECTION = (FONT_FAMILY_UI, 8, "bold")
FONT_TITLE = (FONT_FAMILY_UI_SEMIBOLD, 11)
FONT_DIALOG_TITLE = (FONT_FAMILY_UI_SEMIBOLD, 12)
FONT_MONO = (FONT_FAMILY_MONO, 10)
FONT_MONO_SMALL = (FONT_FAMILY_MONO, 9)
FONT_MONO_BOLD = (FONT_FAMILY_MONO, 10, "bold")
FONT_MONO_LARGE = (FONT_FAMILY_MONO, 11)

COLOR_BG = "#F4F5F7"
COLOR_SURFACE = "#FFFFFF"
COLOR_BORDER = "#D9DDE3"
COLOR_CONTROL_BORDER = "#B8BEC7"
COLOR_DIVIDER = "#E5E7EB"
COLOR_BORDER_STRONG = "#C3C8D0"
COLOR_TEXT = "#1F2328"
COLOR_MUTED = "#4B5563"
COLOR_TEXT_SECONDARY = "#374151"
COLOR_DISABLED = "#6B7280"
COLOR_DISABLED_BORDER = "#D1D5DB"
COLOR_ACCENT = "#1D4ED8"
COLOR_ACCENT_DARK = "#1E3A8A"
COLOR_ACCENT_SOFT = "#DBEAFE"
COLOR_ACCENT_TINT = "#EEF3FF"
COLOR_ACCENT_DISABLED = "#93A8D8"
COLOR_TAB_BG = "#E9ECF0"
COLOR_HEADING_BG = "#EEF0F3"
COLOR_CHANGED_BG, COLOR_CHANGED_FG = "#FEF6E4", "#92400E"
COLOR_REMOVED_BG, COLOR_REMOVED_FG = "#FCE8E8", "#B42318"
COLOR_ADDED_BG, COLOR_ADDED_FG = "#E6F6EA", "#166534"
COLOR_WARN_FG = "#9A3412"
COLOR_DLG_BORDER = "#E1E4E8"
COLOR_DLG_CONTROL_BORDER = "#C9CED6"
COLOR_DLG_HEADING_BG = "#F3F4F6"
COLOR_SELECTED_ROW = "#EAF1FF"
COLOR_DLG_PANEL_BG = "#FAFBFC"
COLOR_DANGER_BORDER = "#E7A39C"
COLOR_ENC_SAME = ("#D4EDDA", "#155724")
COLOR_ENC_DIFF = ("#FFF3CD", "#856404")
PAD = 8


def ui_scale(root):
    """Display scale vs 96 dpi (touches Tk)."""
    return root.winfo_fpixels("1i") / 96


def rounded_png(width, height, radius, fill, border=None, sides="tlbr", corners="tl tr br bl",
                dash=None, border_width=1, shape="rect", mark=None, mark_color="#FFFFFF",
                margin_right=0):
    """Pure (no Tk). RGBA PNG via zlib; edges anti-aliased by 4x4 supersampling (partial alpha).

    border: one colour for `sides`, or a dict {side letter: colour}. dash=(on, off) dashes the
    straight edges. shape="circle" and mark="check"/"dot" draw checkbox/radio indicators
    (13px design size). margin_right adds transparent columns on the right."""
    key = (width, height, radius, fill, tuple(sorted(border.items())) if isinstance(border, dict) else border,
           sides, corners, dash, border_width, shape, mark, mark_color, margin_right)
    cache = rounded_png.__dict__.setdefault("cache", {})  # pure function: reuse across roots/dialogs
    if key in cache:
        return cache[key]

    def render():
        def rgb(hexcolor):
            hexcolor = hexcolor.lstrip("#")
            return tuple(int(hexcolor[i:i + 2], 16) for i in (0, 2, 4))

        if isinstance(border, dict):
            bcol = {k: rgb(v) for k, v in border.items()}
        elif border:
            bcol = {k: rgb(border) for k in sides}
        else:
            bcol = {}
        fcol = rgb(fill) if fill else None
        mcol = rgb(mark_color)
        cset = set(corners.split())
        w, h, bw = width - margin_right, height, border_width
        rad = {c: (radius if c in cset else 0) for c in ("tl", "tr", "br", "bl")}
        ss = 4
        sc = w / 13.0
        tick = ((2.8 * sc, 6.2 * sc), (5.2 * sc, 9.0 * sc), (9.6 * sc, 2.6 * sc))

        def inside(x, y, inset):
            if shape == "circle":
                r = min(w, h) / 2 - inset
                return (x - w / 2) ** 2 + (y - h / 2) ** 2 <= r * r
            if x < inset or x > w - inset or y < inset or y > h - inset:
                return False
            for c, near_x, near_y in (("tl", 1, 1), ("tr", 0, 1), ("br", 0, 0), ("bl", 1, 0)):
                r = rad[c]
                if not r:
                    continue
                cx = r if near_x else w - r
                cy = r if near_y else h - r
                if (x < r if near_x else x > w - r) and (y < r if near_y else y > h - r):
                    return (x - cx) ** 2 + (y - cy) ** 2 <= max(r - inset, 0) ** 2
            return True

        def seg_dist(x, y, a, b):
            dx, dy = b[0] - a[0], b[1] - a[1]
            t = ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy)
            t = max(0.0, min(1.0, t))
            return ((x - a[0] - t * dx) ** 2 + (y - a[1] - t * dy) ** 2) ** 0.5

        def on_mark(x, y):
            if mark == "dot":
                return (x - w / 2) ** 2 + (y - h / 2) ** 2 <= (4 * sc) ** 2
            if mark == "check":
                return min(seg_dist(x, y, tick[0], tick[1]), seg_dist(x, y, tick[1], tick[2])) <= 0.85 * sc
            return False

        def band_color(x, y):
            if shape == "circle":
                return next(iter(bcol.values()), None)
            d = {"l": x, "r": w - x, "t": y, "b": h - y}
            side = min(d, key=d.get)
            if side not in bcol:
                return fcol
            if dash:
                u = (x if side in "tb" else y) - radius
                span = (w if side in "tb" else h) - 2 * radius
                if 0 <= u < span and int(u) % (dash[0] + dash[1]) >= dash[0]:
                    return fcol
            return bcol[side]

        m = radius + bw + 1
        fill_px = bytes(fcol) + b"\xff" if fcol else b"\0\0\0\0"

        def pixel(pxl, py):
            r_sum = g_sum = b_sum = cnt = 0
            for i in range(ss):
                for j in range(ss):
                    x, y = pxl + (i + .5) / ss, py + (j + .5) / ss
                    if not inside(x, y, 0):
                        continue
                    if mark and on_mark(x, y):
                        c = mcol
                    elif bcol and not inside(x, y, bw):
                        c = band_color(x, y)
                    else:
                        c = fcol
                    if c is not None:
                        r_sum += c[0]
                        g_sum += c[1]
                        b_sum += c[2]
                        cnt += 1
            if cnt:
                return bytes((r_sum // cnt, g_sum // cnt, b_sum // cnt, cnt * 255 // (ss * ss)))
            return b"\0\0\0\0"

        # Plain rectangles: away from the corners a pixel depends only on its distance band and the
        # dash phase along the edge, so edge pixels are rendered once per (row|column, phase) and
        # the fill interior is written as one repeated block (same bytes as per-pixel rendering).
        fast = shape == "rect" and not mark and m * 2 <= w and m * 2 <= h
        period = (dash[0] + dash[1]) if dash else 1
        raw = bytearray()
        if fast:
            tail = b"\0\0\0\0" * (width - w)
            hcache = {}   # (py, phase) -> pixel for columns m <= x < w - m
            vcache = {}   # (px, phase) -> pixel for rows m <= y < h - m
            mid_w = w - 2 * m
            for py in range(height):
                raw.append(0)
                if m <= py < h - m:
                    ph = (py - radius) % period if dash else 0
                    for pxl in range(m):
                        k = (pxl, ph)
                        if k not in vcache:
                            vcache[k] = pixel(pxl, py)
                        raw += vcache[k]
                    raw += fill_px * mid_w
                    for pxl in range(w - m, w):
                        k = (pxl, ph)
                        if k not in vcache:
                            vcache[k] = pixel(pxl, py)
                        raw += vcache[k]
                else:
                    for pxl in range(w):
                        if m <= pxl < w - m:
                            k = (py, (pxl - radius) % period if dash else 0)
                            if k not in hcache:
                                hcache[k] = pixel(pxl, py)
                            raw += hcache[k]
                        else:
                            raw += pixel(pxl, py)
                raw += tail
        else:
            for py in range(height):
                raw.append(0)
                for pxl in range(width):
                    if pxl >= w:
                        raw += b"\0\0\0\0"
                    elif shape == "rect" and not mark and m <= pxl < w - m and m <= py < h - m:
                        raw += fill_px
                    else:
                        raw += pixel(pxl, py)

        def chunk(kind, data):
            body = kind + data
            return len(data).to_bytes(4, "big") + body + zlib.crc32(body).to_bytes(4, "big")

        ihdr = width.to_bytes(4, "big") + height.to_bytes(4, "big") + bytes((8, 6, 0, 0, 0))
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))

    if len(cache) >= 256:  # resizing the window must not grow the cache without bound
        cache.pop(next(iter(cache)))
    cache[key] = render()
    return cache[key]


def paths_complete(folder_mode, folder_scope, old_path, new_path):
    single = folder_mode and folder_scope == "one"
    return bool(old_path.strip()) and (single or bool(new_path.strip()))


def compare_hint(folder_mode, folder_scope, old_path, new_path):
    if paths_complete(folder_mode, folder_scope, old_path, new_path):
        return ""
    if folder_mode and folder_scope == "one":
        return "Choose a folder to enable Compare"
    kind = "folder" if folder_mode else "file"
    old_empty, new_empty = not old_path.strip(), not new_path.strip()
    if old_empty and new_empty:
        return f"Choose the original {kind} and the new {kind} to enable Compare"
    if old_empty:
        return f"Choose the original {kind} to enable Compare"
    return f"Choose the new {kind} to enable Compare"


def delim_label(d):
    if d in ("\t", "\\t"):
        return "tab"
    if d == " ":
        return "space"
    if d is None:
        return "off"
    return d


def summarize_options(state):
    parts = []
    if state["ignore_ws"]:
        parts.append("Ignore whitespace")
    if state["ignore_case"]:
        parts.append("Ignore case")
    if state["context"] != 3:
        parts.append(f"Context lines: {state['context']}")
    if not state["show_nums"]:
        parts.append("Line numbers hidden")
    cd = state["col_delim"]
    if cd is None:
        parts.append("Changed columns: off")
    elif cd != ",":
        parts.append(f"Changed columns ({delim_label(cd)})")
    if state["sort_on"]:
        txt = f"Sort: {state['sort_mode']} {state['sort_order']}"
        if state["sort_mode"] == "column":
            txt += f", column {state['sort_col']} ({delim_label(state['sort_delim'])})"
        parts.append(txt)
    if state["filter_on"]:
        n = len(state["filters"])
        txt = f"Filter: {n} {'rule' if n == 1 else 'rules'}"
        if state["filter_match"] == "any":
            txt += ", match any"
        if state["filter_delim"] != ",":
            txt += f", delimiter {delim_label(state['filter_delim'])}"
        parts.append(txt)
    if state["enc_mode"] != "auto":
        if state["enc_mode"] == "same":
            parts.append(f"Encoding: {state['enc_both']}")
        else:
            parts.append(f"Encoding: {state['enc_old']} / {state['enc_new']}")
    if state["save_diff"]:
        parts.append(f"Save diff ({state['diff_format']})")
    if state["ext"].strip() != ".*":
        parts.append(f"Extension: {state['ext']}")
    return len(parts), parts


def apply_app_style(root):
    """Apply the shared ttk theme/fonts/rounded image elements to root (touches Tk)."""
    global FONT_UI_SEMIBOLD, FONT_UI_SMALL_SEMIBOLD, FONT_TITLE, FONT_DIALOG_TITLE
    style = ttk.Style(root)
    style.theme_use("clam")
    for name in ("TkDefaultFont", "TkTextFont", "TkHeadingFont", "TkMenuFont"):
        tkfont.nametofont(name, root=root).configure(family=FONT_FAMILY_UI, size=10)
    tkfont.nametofont("TkFixedFont", root=root).configure(family=FONT_FAMILY_MONO, size=10)
    root.configure(background=COLOR_BG)
    if FONT_FAMILY_UI_SEMIBOLD not in tkfont.families(root):
        FONT_UI_SEMIBOLD = (FONT_FAMILY_UI, 10, "bold")
        FONT_UI_SMALL_SEMIBOLD = (FONT_FAMILY_UI, 9, "bold")
        FONT_TITLE = (FONT_FAMILY_UI, 11, "bold")
        FONT_DIALOG_TITLE = (FONT_FAMILY_UI, 12, "bold")

    scale = ui_scale(root)
    images = getattr(root, "_tc_images", None)
    if images is None:  # a second call on the same root must keep the images the elements already use
        images = root._tc_images = []
    taken = set(style.element_names())
    white, white_txt = COLOR_SURFACE, "#FFFFFF"

    def px(v):
        return round(v * scale)

    def swap(layout, old, new):
        out = []
        for name, opts in layout:
            opts = dict(opts)
            if "children" in opts:
                opts["children"] = swap(opts["children"], old, new)
            if name == old:
                opts.pop("border", None)
            out.append((new if name == old else name, opts))
        return out

    def image(*args, **kw):
        img = tk.PhotoImage(master=root, data=base64.b64encode(rounded_png(*args, **kw)))
        images.append(img)
        return img

    def element(name, states, radius, fill, border=None, sides="tlbr",
                corners="tl tr br bl", gap=0, **kw):
        """Nine-slice image element. states: [(statespec, fill, border), ...] in priority order."""
        if name in taken:
            return
        taken.add(name)
        b = px(radius) + px(1)
        # wide centre tile: ttk tiles the centre/edges with one blit per tile, so a 2px centre makes
        # large frames (card, tab client) need ~10^5 alpha blits per redraw (tens of seconds).
        # 16px was still ~850 ms per full-window redraw (every tab switch / resize); 128px is ~120 ms.
        # Centre and edge strips are uniform, so the drawn pixels are identical.
        size = 2 * b + 128
        bside = sides if not isinstance(border, dict) else "".join(border)
        pad = tuple(px(1) if (border and c in bside) else 0 for c in "ltrb")

        def make(f, bd):
            return image(size + gap, size, px(radius), f, bd, sides, corners,
                         border_width=px(1), margin_right=gap, **kw)
        base = make(fill, border)
        specs = [(*st.split(), make(f, bd)) for st, f, bd in states]
        # width/height keep the minimum size of the old 2b+2 image (the bigger tile must not grow widgets)
        style.element_create(name, "image", base, *specs, border=(b, b, b + gap, b),
                             padding=pad, sticky="nsew", width=2 * b + 2 + gap, height=2 * b + 2)

    # original (unswapped) layouts live on root: a second call must not swap an already-swapped layout
    originals = getattr(root, "_tc_layouts", None)
    if originals is None:
        originals = root._tc_layouts = {}

    def restyle(sname, base, old, key, radius, fill, border=None, states=(), **kw):
        element(key, states, radius, fill, border, **kw)
        originals.setdefault(base, style.layout(base))
        style.layout(sname, swap(originals[base], old, key))

    def indicator(key, base, old, circle):
        if key in taken:
            return
        taken.add(key)
        size, gap = px(13), px(10)

        def make(checked, disabled):
            edge = "#D1D1D1" if disabled else ("#0075FF" if checked else "#767676")
            fill = ("#0075FF" if not disabled else "#D1D1D1") if (checked and not circle) else white
            mark_c = "#0075FF" if not disabled else "#D1D1D1"
            return image(size + gap, size, px(2), fill, edge, shape="circle" if circle else "rect",
                         border_width=px(1), margin_right=gap,
                         mark=("dot" if circle else "check") if checked else None,
                         mark_color=mark_c if circle else white_txt)
        style.element_create(key, "image", make(False, False),
                             ("disabled", "selected", make(True, True)), ("disabled", make(False, True)),
                             ("selected", make(True, False)), sticky="")
        style.layout(base, swap(style.layout(base), old, key))

    def btn(sname, fill, border, dis_border, radius=3, fg=COLOR_TEXT, dis_fg=COLOR_DISABLED,
            font=FONT_UI, pad=(12, 5), active=None, dis_fill=None, base="TButton", old="Button.border",
            sides="tlbr", corners="tl tr br bl", sel=None):
        sts = [("disabled", dis_fill or fill, dis_border)]
        if active:
            sts += [("pressed", active, active), ("active", active, active)]
        if sel:
            sts = [sts[0], ("selected", sel, sel)]
        restyle(sname, base, old, "tc." + sname, radius, fill, border, sts, sides=sides, corners=corners)
        # background shows through the transparent corner pixels of the image: every button sits on a
        # white surface, so it must be white (not the button fill, which made Accent corners square)
        style.configure(sname, background=white, foreground=fg, font=font, padding=(px(pad[0]), px(pad[1])),
                        anchor="center", width=0)
        style.map(sname, foreground=[("disabled", dis_fg)],
                  background=[("disabled", white), ("pressed", white), ("active", white), ("selected", white)])

    style.configure("TFrame", background=COLOR_BG)
    for s in ("TLabel", "TCheckbutton", "TRadiobutton", "TLabelframe", "TLabelframe.Label"):
        style.configure(s, background=COLOR_BG, foreground=COLOR_TEXT)
    for s in ("Card.TLabel", "Card.TCheckbutton", "Card.TRadiobutton"):
        style.configure(s, background=COLOR_SURFACE, foreground=COLOR_TEXT)
    style.map("TCheckbutton", foreground=[("disabled", COLOR_DISABLED)],
              background=[("disabled", COLOR_BG), ("active", COLOR_BG)])
    style.map("TRadiobutton", foreground=[("disabled", COLOR_DISABLED)],
              background=[("disabled", COLOR_BG), ("active", COLOR_BG)])
    style.map("Card.TCheckbutton", foreground=[("disabled", COLOR_DISABLED)],
              background=[("disabled", COLOR_SURFACE), ("active", COLOR_SURFACE)])
    style.map("Card.TRadiobutton", foreground=[("disabled", COLOR_DISABLED)],
              background=[("disabled", COLOR_SURFACE), ("active", COLOR_SURFACE)])
    indicator("tc.check", "TCheckbutton", "Checkbutton.indicator", False)
    indicator("tc.radio", "TRadiobutton", "Radiobutton.indicator", True)

    # frames: (style, radius, fill, border colour or {side: colour})
    for sname, r, fill, bd in (
            ("Card.TFrame", 3, white, COLOR_BORDER),
            ("HeaderBar.TFrame", 0, white, {"b": COLOR_BORDER}),
            ("ResultsBar.TFrame", 0, white, {"b": COLOR_BORDER}),
            ("StatusBar.TFrame", 0, white, {"t": COLOR_BORDER}),
            ("OptionsRule.TFrame", 0, white, {"t": COLOR_DIVIDER}),
            ("TabBar.TFrame", 0, white, {"b": COLOR_DIVIDER}),
            ("OptBottom.TFrame", 0, white, {"t": COLOR_DIVIDER}),
            ("OptCol.TFrame", 0, white, {"r": COLOR_DIVIDER}),
            ("OptionsPanel.TFrame", 3, white, COLOR_DIVIDER),
            ("DlgHead.TFrame", 0, white, {"b": COLOR_DLG_BORDER}),
            ("DlgFooter.TFrame", 0, white, {"t": COLOR_DLG_BORDER}),
            ("DlgSection.TFrame", 8, white, COLOR_DLG_BORDER),
            ("DlgSecMid.TFrame", 0, white, {"l": COLOR_DLG_BORDER, "r": COLOR_DLG_BORDER}),
            ("DlgPanel.TFrame", 8, COLOR_DLG_PANEL_BG, COLOR_DLG_BORDER)):
        restyle(sname, "TFrame", "Frame.border", "tc." + sname, r, fill, bd)
        # DlgPanel sits on the white Filters dialog: its transparent corners must show white
        # (Card sits on the grey root, so its corners show COLOR_BG; OptionsPanel sits inside the white card)
        style.configure(sname, background=white if sname == "DlgPanel.TFrame" else
                        COLOR_BG if sname == "Card.TFrame" else fill)
    # rounded dialog sections are built from three frames (top, middle, bottom) so that no child
    # covers the corner arcs: sides colour = COLOR_DLG_BORDER everywhere
    edge = lambda sides: {c: COLOR_DLG_BORDER for c in sides}
    # top cap in the table-heading colour: a short strip, so only its top edge is a nine-slice border
    cap_b = px(8) + px(1)
    # caps are short strips (about one corner high): a 9-slice with only the top (or bottom) slice
    # so the strip is not squeezed below the sum of its slices (that cut the bottom arcs off)
    for cname, cfill, csides, ccorners, cborder in (
            ("DlgSecTopHead.TFrame", COLOR_DLG_HEADING_BG, "tlr", "tl tr", (cap_b, cap_b, cap_b, 0)),
            ("DlgSecBot.TFrame", white, "blr", "bl br", (cap_b, 0, cap_b, cap_b)),
            ("DlgSecBotW.TFrame", white, "blr", "bl br", (cap_b, 0, cap_b, cap_b))):
        if "tc." + cname not in taken:
            cap_img = image(2 * cap_b + 16, cap_b + 4, px(8), cfill, edge(csides), corners=ccorners,
                            border_width=px(1))
            style.element_create("tc." + cname, "image", cap_img, border=cborder, padding=(0, 0, 0, 0),
                                 sticky="nsew")
            taken.add("tc." + cname)
    # background = what shows in the transparent corners = the colour of the surface the section sits on
    # (Folder: grey pane; Filters: white dialog; the "W" bottom is the Filters one)
    for sname, fill, bd, cn, corner_bg in (
            ("DlgSecTop.TFrame", white, edge("tlrb"), "tl tr", COLOR_BG),
            ("DlgSecTopHead.TFrame", COLOR_DLG_HEADING_BG, edge("tlr"), "tl tr", white),
            ("DlgSecBot.TFrame", white, edge("blr"), "bl br", COLOR_BG),
            ("DlgSecBotW.TFrame", white, edge("blr"), "bl br", white)):
        restyle(sname, "TFrame", "Frame.border", "tc." + sname, 8, fill, bd, corners=cn)
        style.configure(sname, background=corner_bg)

    # buttons
    btn("TButton", white, COLOR_CONTROL_BORDER, COLOR_DISABLED_BORDER)
    btn("Accent.TButton", COLOR_ACCENT, COLOR_ACCENT, COLOR_ACCENT_DISABLED, fg=white_txt,
        dis_fg=white_txt, font=FONT_UI_SEMIBOLD, active=COLOR_ACCENT_DARK, dis_fill=COLOR_ACCENT_DISABLED)
    btn("Outline.TButton", white, COLOR_ACCENT, COLOR_DISABLED_BORDER, fg=COLOR_ACCENT, font=FONT_UI_SEMIBOLD)
    btn("Toggle.TButton", white, COLOR_CONTROL_BORDER, COLOR_DISABLED_BORDER, pad=(14, 8))
    btn("ToggleOn.TButton", COLOR_ACCENT_TINT, COLOR_ACCENT, COLOR_DISABLED_BORDER, fg=COLOR_ACCENT_DARK,
        pad=(14, 7))
    btn("Dlg.TButton", white, COLOR_DLG_CONTROL_BORDER, COLOR_DISABLED_BORDER, radius=6)
    btn("DlgAccent.TButton", COLOR_ACCENT, COLOR_ACCENT, COLOR_ACCENT_DISABLED, radius=6, fg=white_txt,
        dis_fg=white_txt, font=FONT_UI_SEMIBOLD, active=COLOR_ACCENT_DARK, dis_fill=COLOR_ACCENT_DISABLED)
    btn("DlgOutline.TButton", white, COLOR_ACCENT, COLOR_DISABLED_BORDER, radius=6, fg=COLOR_ACCENT)
    btn("DlgDanger.TButton", white, COLOR_DANGER_BORDER, COLOR_DISABLED_BORDER, radius=6, fg=COLOR_REMOVED_FG)
    # segmented control (shared edge = right border of the left button)
    for sname, sd, cn in (("Left.Mode.Toolbutton", "tlbr", "tl bl"), ("Mid.Mode.Toolbutton", "tbr", ""),
                          ("Right.Mode.Toolbutton", "tbr", "tr br")):
        btn(sname, white, COLOR_CONTROL_BORDER, COLOR_DISABLED_BORDER, pad=(14, 6), base="Toolbutton",
            old="Toolbutton.border", sides=sd, corners=cn, sel=COLOR_ACCENT)
        style.map(sname, foreground=[("disabled", COLOR_DISABLED), ("selected", white_txt)])

    style.configure("Mode.Toolbutton", background=COLOR_SURFACE, foreground=COLOR_TEXT, padding=(10, 4))
    style.map("Mode.Toolbutton",
              background=[("selected", COLOR_ACCENT), ("active", COLOR_ACCENT_SOFT)],
              foreground=[("selected", "#FFFFFF")])

    # entry / combobox / spinbox fields
    def field(sname, base, old, radius, border, pad, focus=COLOR_ACCENT):
        restyle(sname, base, old, "tc." + sname, radius, white, border,
                [("disabled", white, COLOR_DISABLED_BORDER), ("focus", white, focus)])
        if base == "TCombobox":  # arrow must sit inside the rounded field
            style.layout(sname, [("tc." + sname, {"sticky": "nswe", "children": [
                ("Combobox.downarrow", {"side": "right", "sticky": "ns"}),
                ("Combobox.padding", {"sticky": "nswe", "children": [
                    ("Combobox.textarea", {"sticky": "nswe"})]})]})])
        style.configure(sname, padding=(px(pad[0]), px(pad[1])), fieldbackground=white,
                        foreground=COLOR_TEXT, background=white, arrowcolor=COLOR_TEXT,
                        bordercolor=white, lightcolor=white, darkcolor=white, insertcolor=COLOR_TEXT)
        style.map(sname, foreground=[("disabled", COLOR_DISABLED)], fieldbackground=[("disabled", white)])
    field("TEntry", "TEntry", "Entry.field", 3, COLOR_CONTROL_BORDER, (6, 3))
    field("Path.TEntry", "TEntry", "Entry.field", 3, COLOR_CONTROL_BORDER, (10, 8))
    field("PathCompact.TEntry", "TEntry", "Entry.field", 3, COLOR_CONTROL_BORDER, (9, 7))
    field("Dlg.TEntry", "TEntry", "Entry.field", 6, COLOR_DLG_CONTROL_BORDER, (9, 7))
    field("TCombobox", "TCombobox", "Combobox.field", 3, COLOR_CONTROL_BORDER, (6, 3))
    field("Dlg.TCombobox", "TCombobox", "Combobox.field", 6, COLOR_DLG_CONTROL_BORDER, (8, 6))
    field("TSpinbox", "TSpinbox", "Spinbox.field", 3, COLOR_CONTROL_BORDER, (6, 3))
    style.map("TCombobox", fieldbackground=[("readonly", white), ("disabled", white)],
              foreground=[("readonly", COLOR_TEXT), ("disabled", COLOR_DISABLED)])
    style.map("Dlg.TCombobox", fieldbackground=[("readonly", white), ("disabled", white)],
              foreground=[("readonly", COLOR_TEXT), ("disabled", COLOR_DISABLED)])

    # labels
    restyle("Badge.TLabel", "TLabel", "Label.border", "tc.badge", 3, COLOR_ACCENT_SOFT)
    style.configure("Badge.TLabel", background=COLOR_SURFACE, foreground=COLOR_ACCENT_DARK, font=FONT_UI_SMALL,
                    padding=(px(7), px(1)))
    style.configure("Placeholder.TLabel", foreground=COLOR_MUTED, font=FONT_UI, padding=px(28), anchor="center")
    style.configure("FieldLabel.TLabel", foreground=COLOR_TEXT, font=FONT_UI_SEMIBOLD)
    style.configure("Secondary.TLabel", foreground=COLOR_TEXT_SECONDARY, font=FONT_UI_SMALL)
    style.configure("Total.TLabel", foreground=COLOR_TEXT, font=FONT_UI_SEMIBOLD)
    style.configure("Section.TLabel", font=FONT_SECTION, foreground=COLOR_MUTED)
    style.configure("Muted.TLabel", font=FONT_UI_SMALL, foreground=COLOR_MUTED)
    style.configure("Title.TLabel", font=FONT_TITLE)
    style.configure("Warn.TLabel", foreground=COLOR_WARN_FG, font=FONT_UI_SMALL)
    style.configure("Changed.TLabel", foreground=COLOR_CHANGED_FG, font=FONT_UI_SEMIBOLD)
    style.configure("Removed.TLabel", foreground=COLOR_REMOVED_FG, font=FONT_UI_SEMIBOLD)
    style.configure("Added.TLabel", foreground=COLOR_ADDED_FG, font=FONT_UI_SEMIBOLD)

    # notebook (tab gap = transparent right column of the tab image)
    restyle("TNotebook", "TNotebook", "Notebook.client", "tc.nbclient", 0, white,
            COLOR_BORDER_STRONG)
    style.layout("TNotebook.Tab", swap(style.layout("TNotebook.Tab"), "Notebook.tab", "tc.nbtab"))
    element("tc.nbtab", [("selected", white, COLOR_BORDER_STRONG)], 3, COLOR_TAB_BG, COLOR_BORDER_STRONG,
            sides="tlr", corners="tl tr", gap=px(2))
    style.configure("TNotebook", background=COLOR_BG, borderwidth=0, tabmargins=(0, 0, 0, 0))
    style.configure("TNotebook.Tab", padding=(px(14), px(7)), font=FONT_UI, foreground=COLOR_TEXT,
                    background=COLOR_BG)
    style.map("TNotebook.Tab", padding=[("selected", (px(14), px(8)))],
              font=[("selected", FONT_UI_SEMIBOLD)], expand=[("selected", (0, 0, 0, px(1)))])

    # treeview
    lsp = tkfont.Font(root=root, font=FONT_UI_SMALL).metrics("linespace")
    for sname, rowh, sel_bg, sel_fg in (("Treeview", 10, COLOR_ACCENT, white_txt),
                                        ("Dlg.Treeview", 14, COLOR_SELECTED_ROW, COLOR_TEXT)):
        style.configure(sname, rowheight=lsp + px(rowh + 1), font=FONT_UI_SMALL, background=white,
                        fieldbackground=white, foreground=COLOR_TEXT, borderwidth=0, bordercolor=white,
                        lightcolor=white, darkcolor=white)
        style.map(sname, background=[("selected", sel_bg)], foreground=[("selected", sel_fg)])
    # no 1px field ring: the Filters table sits flush inside its rounded frame
    style.layout("Dlg.Treeview", [("Treeview.padding", {"sticky": "nswe", "children": [
        ("Treeview.treearea", {"sticky": "nswe"})]})])
    for sname, fill, bd, fg, pad, font in (
            ("Treeview.Heading", COLOR_HEADING_BG, {"b": COLOR_BORDER_STRONG, "r": COLOR_BORDER},
             COLOR_TEXT, (8, 6), FONT_UI_SMALL_SEMIBOLD),
            ("Dlg.Treeview.Heading", COLOR_DLG_HEADING_BG, {"b": COLOR_DISABLED_BORDER},
             COLOR_TEXT_SECONDARY, (10, 7), FONT_UI_SMALL_SEMIBOLD)):
        restyle(sname, "Treeview.Heading", "Treeheading.cell", "tc." + sname, 0, fill, bd)
        style.configure(sname, background=fill, foreground=fg, font=font, padding=(px(pad[0]), px(pad[1])),
                        borderwidth=0, relief="flat", bordercolor=fill, lightcolor=fill, darkcolor=fill)
        style.map(sname, background=[], foreground=[])

    # progress / scrollbar / flat borders on widgets without images
    style.configure("Horizontal.TProgressbar", troughcolor=COLOR_DIVIDER, background=COLOR_ACCENT,
                    bordercolor=COLOR_DIVIDER, lightcolor=COLOR_ACCENT, darkcolor=COLOR_ACCENT,
                    borderwidth=0, thickness=px(6))
    for s in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
        style.configure(s, background=COLOR_BORDER_STRONG, troughcolor=COLOR_BG, bordercolor=COLOR_BG,
                        lightcolor=COLOR_BORDER_STRONG, darkcolor=COLOR_BORDER_STRONG,
                        arrowcolor=COLOR_MUTED, relief="flat", borderwidth=0)
    style.configure("TLabelframe", bordercolor=COLOR_BORDER, lightcolor=COLOR_BG, darkcolor=COLOR_BG)
    for s in ("TPanedwindow", "Sash"):
        style.configure(s, background=COLOR_BG, bordercolor=COLOR_BG, lightcolor=COLOR_BG, darkcolor=COLOR_BG)
    style.configure("Sash", sashthickness=px(16), gripcount=0)

    # dialogs (Folder results / Filters): plain white and panel-coloured surfaces
    style.configure("Plain.TFrame", background=white)
    style.configure("DlgPanelIn.TFrame", background=COLOR_DLG_PANEL_BG)
    for s, bg in (("DlgPanel", COLOR_DLG_PANEL_BG),):
        style.configure(s + ".TLabel", background=bg, foreground=COLOR_TEXT_SECONDARY, font=FONT_UI)
        for kind in ("Radiobutton", "Checkbutton"):
            style.configure(f"{s}.T{kind}", background=bg, foreground=COLOR_TEXT, font=FONT_UI)
            style.map(f"{s}.T{kind}", foreground=[("disabled", COLOR_DISABLED)],
                      background=[("disabled", bg), ("active", bg)])
    style.configure("DlgPanel.Title.TLabel", background=COLOR_DLG_PANEL_BG, foreground=COLOR_TEXT,
                    font=FONT_UI_SEMIBOLD)
    style.configure("Dlg.TLabelframe", background=white, bordercolor=white, lightcolor=white, darkcolor=white)
    style.configure("Dlg.TLabelframe.Label", background=white, foreground=COLOR_MUTED, font=FONT_UI_SMALL)
    return style


class TextComparisonApp:
    # px (unscaled) the results area must keep for the notebook before the options panel is hidden
    MIN_NOTEBOOK_WITH_OPTIONS = 200

    def __init__(self, root):
        self.root = root
        self.root.title("Text File Comparison Tool")

        # Make the window responsive
        screen_width = root.winfo_screenwidth()
        screen_height = root.winfo_screenheight()
        window_width = int(screen_width * 0.85)
        window_height = int(screen_height * 0.85)
        center_x = int((screen_width - window_width) / 2)
        center_y = int((screen_height - window_height) / 2)
        self.root.geometry(f"{window_width}x{window_height}+{center_x}+{center_y}")
        self.root.minsize(1000, 700)

        # Variables to store file paths
        self.old_file_path = tk.StringVar()
        self.new_file_path = tk.StringVar()
        self.file_extension = tk.StringVar(value=".*")
        self.folder_mode = tk.BooleanVar(value=False)
        self.folder_scope = tk.StringVar(value="two")
        self.folder_result = None
        self.compare_mode = tk.StringVar(value="files")  # files, folders, one_folder (mirror of folder_mode/scope)
        self._last_run = None  # None, "file", "folder"
        self._input_collapsed = False  # input card collapses only after a successful compare

        # Sorting options
        self.enable_sorting = tk.BooleanVar(value=False)
        self.sort_mode = tk.StringVar(value="line")  # line, number, alphabetical, custom
        self.sort_order = tk.StringVar(value="asc")  # asc, desc
        self.sort_column = tk.IntVar(value=1)  # for CSV-like data
        self.sort_delimiter = tk.StringVar(value=",")  # delimiter for column sorting

        # NEW: Filtering options
        self.enable_filtering = tk.BooleanVar(value=False)
        self.filter_mode = tk.StringVar(value="column")  # column, line_contains, regex
        self.filter_delimiter = tk.StringVar(value=",")  # delimiter for column filtering
        self.enable_multiple_filters = tk.BooleanVar(value=False)
        self.filter_match_mode = tk.StringVar(value="all")  # all, any
        # Store filter configurations
        self.filter_configs = []

        # Comparison options
        self.ignore_whitespace = tk.BooleanVar(value=False)
        self.ignore_case = tk.BooleanVar(value=False)
        self.show_line_numbers = tk.BooleanVar(value=True)
        self.context_lines = tk.IntVar(value=3)

        # Output options
        self.save_diff = tk.BooleanVar(value=False)
        self.diff_format = tk.StringVar(value="unified")  # unified, context, html

        self.detect_columns = tk.BooleanVar(value=True)
        self.column_delimiter = tk.StringVar(value=",")

        # Encoding options
        self.encoding_mode = tk.StringVar(value="auto")  # auto, same, separate
        self.old_file_encoding = tk.StringVar(value="utf-8")
        self.new_file_encoding = tk.StringVar(value="utf-8")
        self.both_files_encoding = tk.StringVar(value="utf-8")

        self.result = None
        self.diff_blocks = []
        self.current_diff_index = -1
        self._q = queue.Queue()
        self._cancel = threading.Event()
        self._busy = False
        self._syncing = False

        apply_app_style(self.root)
        self._scale = ui_scale(self.root)
        self._card_padx = None
        self._ph_job = None
        self._ph_key = None
        self._ph_image = None
        self._stats_for = None
        self._stats_gen = 0
        self._stats_running = False
        self._stats_cancel = threading.Event()
        # same scheme for the Character changes tab; _charchg_job is the pending "insert the next slice" timer
        self._charchg_for = None
        self._charchg_gen = 0
        self._charchg_running = False
        self._charchg_cancel = threading.Event()
        self._charchg_job = None
        # and for the Side by side tab; _sbs_show_nums is "Show line numbers" at the time of the compare
        self._sbs_for = None
        self._sbs_gen = 0
        self._sbs_running = False
        self._sbs_cancel = threading.Event()
        self._sbs_job = None
        self._sbs_show_nums = True
        self._create_ui()
        # Add proper window close protocol
        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)
        self._after_id = self.root.after(100, self._poll_queue)

    def _on_closing(self):
        self._cancel.set()
        self._stats_cancel.set()
        self._stop_charchg_worker()
        self._stop_sbs_worker()
        self._cancel_layout_jobs()
        try:
            self.root.after_cancel(self._after_id)
        except Exception:
            pass
        try:
            if hasattr(self, "parent_app") and self.parent_app:
                self.parent_app.deiconify()  # Show the parent window
        except Exception:
            pass  # Ignore errors when showing parent
        finally:
            self.root.destroy()

    def _px(self, v):
        return round(v * self._scale)

    def _init_local_styles(self):
        # borderless white surfaces for frames/labels nested inside a Card (Card.TFrame has a border)
        st = ttk.Style(self.root)
        st.configure("Surface.TFrame", background=COLOR_SURFACE)
        st.configure("Surface.TLabelframe", background=COLOR_SURFACE)
        st.configure("Surface.TLabelframe.Label", background=COLOR_SURFACE, foreground=COLOR_TEXT)
        # the dashed image is the whole widget: no border/padding elements around it
        st.layout("Placeholder.TLabel", [("Label.label", {"sticky": "nswe"})])
        # checkbox/radio rows in the cards are text-high (mockup label rows), spacing comes from the 9px gaps
        for s in ("Card.TCheckbutton", "Card.TRadiobutton"):
            st.configure(s, padding=0)
        # B-Results progress: 6px rail #E5E7EB, bar #1D4ED8. clam's trough/bar add 2px bevels and ignore
        # thickness, so use the flat default-theme elements (they honour thickness/borderwidth)
        names = st.element_names()
        # names must end in .trough/.pbar: the progressbar widget finds its parts by those suffixes
        for key, elem in (("tc.Flat.trough", "Horizontal.Progressbar.trough"), ("tc.Flat.pbar", "Horizontal.Progressbar.pbar")):
            if key not in names:
                st.element_create(key, "from", "default", elem)
        st.layout("Horizontal.TProgressbar", [("tc.Flat.trough", {"sticky": "nswe", "children": [
            ("tc.Flat.pbar", {"side": "left", "sticky": "ns"})]})])
        st.configure("Horizontal.TProgressbar", troughrelief="flat", pbarrelief="flat", borderwidth=0,
                     thickness=self._px(6), troughcolor=COLOR_DIVIDER, background=COLOR_ACCENT)

    def _create_ui(self):
        # pack order matters: header, status bar (BOTTOM), input card, results area
        self._init_local_styles()
        self._create_header_bar(self.root)
        self._create_status_bar(self.root)

        self.input_card = ttk.Frame(self.root, style="Card.TFrame", padding=self._px(24))
        self.input_card.pack(side=tk.TOP, fill=tk.X, padx=self._px(20), pady=(self._px(40), 0))
        self._create_file_selection(self.input_card)
        self._create_options_bar(self.input_card)
        self._create_options_section(self.input_card)

        self.results_area = ttk.Frame(self.root)
        self.results_area.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self._create_results_section(self.results_area)
        self._refresh_results_view()
        self._register_options_traces()
        self._refresh_options_summary()
        self._register_path_traces()
        self._update_action_states()
        self._apply_input_layout()
        self.root.bind("<Configure>", self._on_root_configure, add="+")

    def _register_path_traces(self):
        # traces run on the main thread only (workers never set Tk variables); the busy check
        # lives in _update_compare_state so typing a path during a run keeps Compare disabled
        for var in (self.old_file_path, self.new_file_path, self.folder_mode, self.folder_scope):
            var.trace_add("write", lambda *_: self._update_compare_state())

    def _on_root_configure(self, event):
        if event.widget is self.root:
            self._recenter()
            if event.height != getattr(self, "_last_root_h", None):
                self._last_root_h = event.height
                # a window drag sends a burst of events: refit the card once the burst settles
                job = getattr(self, "_root_cfg_job", None)
                if job:
                    self.root.after_cancel(job)
                self._root_cfg_job = self.root.after(50, self._on_root_resized)

    def _on_root_resized(self):
        self._root_cfg_job = None
        try:
            self._apply_card_fill()
        except tk.TclError:
            pass  # window closed before the timer fired

    def _recenter(self):
        """Centre the input card (max width 1040, as in the mockup)."""
        width = self.root.winfo_width()
        maxw = self._px(1040)
        pad = max(self._px(20), (width - maxw) // 2)
        if pad == self._card_padx:
            return
        self._card_padx = pad
        for w in (self.input_card, self.results_placeholder):
            if w.winfo_manager() == "pack":
                w.pack_configure(padx=pad)

    def _apply_card_fill(self):
        # B-StartOptions: with no result the card fills the window and there is no placeholder
        if self.input_card.winfo_manager() != "pack":
            return
        has_result = bool(self.result or self.folder_result)
        px = self._px
        if not has_result:
            # the gaps need the card's new reqheight, which is only known after a layout pass: use the
            # last fitted gaps now and correct them once Tk is idle (no forced layout inside the handler)
            self.input_card.configure(padding=(px(24), px(22)))
            pady = getattr(self, "_card_fill_pady", None) or (px(28), px(28))
            self.input_card.pack_configure(fill=tk.BOTH, expand=True, pady=pady)
            self.results_area.pack_configure(expand=False)
            self._show_options_panel(True)
            self._schedule_card_fill_fit()
        else:
            # result + visible card (Change files & options): compact top gap so the results keep some room
            self.input_card.pack_configure(fill=tk.X, expand=False, pady=(px(8), 0))
            self.input_card.configure(padding=(px(24), px(16)))
            self.results_area.pack_configure(expand=True)
            # the options panel stays editable while the results area keeps MIN_NOTEBOOK_WITH_OPTIONS px
            self._show_options_panel(self._options_panel_fits())

    def _options_panel_fits(self):
        """True when the results would still get MIN_NOTEBOOK_WITH_OPTIONS px with the options panel shown.

        The room is taken from the results area plus the panel's own height when the panel is currently
        shown, so the answer is the same in both states (no show/hide flip-flop on resize)."""
        px = self._px
        self.root.update_idletasks()
        shown = self.options_panel.winfo_manager() == "pack"
        extra = (getattr(self, "_opt_panel_h", None) or px(260)) + px(16)
        if shown:
            self._opt_panel_h = self.options_panel.winfo_reqheight()
            extra = self._opt_panel_h + px(16)
        room = self.results_area.winfo_height() - self.results_bar.winfo_reqheight() - px(24)
        room -= 0 if shown else extra
        # hysteresis: a shown panel stays until the room is clearly (8 px) below the minimum
        return room >= px(self.MIN_NOTEBOOK_WITH_OPTIONS) - (px(8) if shown else 0)

    def _show_options_panel(self, show):
        shown = self.options_panel.winfo_manager() == "pack"
        if show and not shown:
            # appended last, as at launch: below the Compare bar and its hint
            self.options_panel.pack(fill=tk.X, pady=(self._px(16), 0))
        elif not show and shown:
            self.options_panel.pack_forget()

    def _schedule_card_fill_fit(self):
        job = getattr(self, "_card_fit_job", None)
        if job:
            self.root.after_cancel(job)
        self._card_fit_job = self.root.after_idle(self._fit_card_fill_pady)

    def _fit_card_fill_pady(self):
        """B-StartOptions gaps: 28 above and below as in the mockup; on short windows the bottom gap goes first."""
        self._card_fit_job = None
        try:
            if self.input_card.winfo_manager() != "pack" or self.result or self.folder_result:
                return
            # runs after the handler's changes, so this is the single layout pass for the new state
            self.input_card.update_idletasks()
            px = self._px
            if self.options_panel.winfo_manager() == "pack":
                self._opt_panel_h = self.options_panel.winfo_reqheight()  # remembered for _options_panel_fits
            spare = self.root.winfo_height() - self.header_bar.winfo_reqheight() \
                - self._status_frame.winfo_reqheight() - self.input_card.winfo_reqheight()
            top = px(28) if spare >= px(28) else max(0, spare)
            bottom = max(0, min(px(28), spare - top))
            if (top, bottom) != getattr(self, "_card_fill_pady", None):
                self._card_fill_pady = (top, bottom)
                self.input_card.pack_configure(pady=(top, bottom))
        except tk.TclError:
            pass  # window closed before the idle callback ran

    def _cancel_layout_jobs(self):
        for name in ("_card_fit_job", "_root_cfg_job", "_out_row_job"):
            job = getattr(self, name, None)
            if job:
                try:
                    self.root.after_cancel(job)
                except tk.TclError:
                    pass
                setattr(self, name, None)

    def _create_header_bar(self, parent):
        px = self._px
        self.header_bar = ttk.Frame(parent, style="HeaderBar.TFrame", padding=(px(20), px(10)))
        self.header_bar.pack(side=tk.TOP, fill=tk.X)
        self._title_label = ttk.Label(self.header_bar, text="Text Compare", style="Title.TLabel",
                                      background=COLOR_SURFACE)
        self._title_label.pack(side=tk.LEFT, padx=(0, px(16)))

        self.mode_frame = ttk.Frame(self.header_bar, style="Surface.TFrame")
        self.mode_frame.pack(side=tk.LEFT)
        for text, value, pos in (("Two files", "files", "Left"), ("Two folders", "folders", "Mid"),
                                 ("One folder \u00b7 pair by date", "one_folder", "Right")):
            ttk.Radiobutton(self.mode_frame, text=text, value=value, variable=self.compare_mode,
                            style=f"{pos}.Mode.Toolbutton", command=self._on_mode_change).pack(side=tk.LEFT)
        self.single_folder_btn = ttk.Button(self.mode_frame, text="Select one folder and compare...",
                                            command=self._pick_single_folder, padding=(px(14), px(6)))
        self.single_folder_btn.pack(side=tk.LEFT, padx=(px(16), 0))

        # collapsed bar: built here but packed only while the input card is collapsed (_collapse_input)
        self.bar_files_var = tk.StringVar()
        self.bar_enc_var = tk.StringVar()
        self.bar_options_var = tk.StringVar()
        self.collapsed_bar = ttk.Frame(self.header_bar, style="Surface.TFrame")
        # buttons are packed first so long file names get clipped instead of the buttons
        self.compare_again_btn = ttk.Button(self.collapsed_bar, text="Compare again", style="Accent.TButton",
                                            command=self._compare_again, padding=(px(16), px(6)))
        self.compare_again_btn.pack(side=tk.RIGHT)
        self.change_btn = ttk.Button(self.collapsed_bar, text="Change files & options",
                                     command=self._expand_input, padding=(px(12), px(6)))
        self.change_btn.pack(side=tk.RIGHT, padx=(0, px(14)))
        ttk.Label(self.collapsed_bar, text="|", style="Card.TLabel",
                  foreground=COLOR_CONTROL_BORDER).pack(side=tk.LEFT, padx=(0, px(14)))
        self._bar_files_label = ttk.Label(self.collapsed_bar, textvariable=self.bar_files_var,
                                          style="Card.TLabel", font=FONT_MONO_SMALL)
        self._bar_files_label.pack(side=tk.LEFT, padx=(0, px(14)))
        self.bar_enc_label = tk.Label(self.collapsed_bar, textvariable=self.bar_enc_var, font=FONT_UI_SMALL,
                                      background=COLOR_SURFACE, foreground=COLOR_MUTED, padx=0, borderwidth=0)
        self.bar_enc_label.pack(side=tk.LEFT)
        self._bar_enc_sep = tk.Label(self.collapsed_bar, text=" \u00b7 ", font=FONT_UI_SMALL,
                                     background=COLOR_SURFACE, foreground=COLOR_MUTED, padx=0, borderwidth=0)
        self._bar_enc_sep.pack(side=tk.LEFT)
        ttk.Label(self.collapsed_bar, textvariable=self.bar_options_var, style="Muted.TLabel",
                  background=COLOR_SURFACE).pack(side=tk.LEFT)

    def _collapse_input(self):
        # only called at the end of _on_compare_done / _on_folder_done (successful runs only)
        self._input_collapsed = True
        self.input_card.pack_forget()
        self.mode_frame.pack_forget()
        self.header_bar.configure(padding=(self._px(20), self._px(9)))
        self._title_label.pack_configure(padx=(0, self._px(14)))
        self._refresh_collapsed_bar()
        self.collapsed_bar.pack(side=tk.LEFT, fill=tk.X, expand=True)

    def _expand_input(self):
        # path/option variables and the current result are left untouched
        self._input_collapsed = False
        self.collapsed_bar.pack_forget()
        self.header_bar.configure(padding=(self._px(20), self._px(10)))
        self._title_label.pack_configure(padx=(0, self._px(16)))
        self.mode_frame.pack(side=tk.LEFT)
        self.input_card.pack(side=tk.TOP, fill=tk.X, padx=self._card_padx or self._px(20),
                             pady=(self._px(40), 0), before=self.results_area)
        self._apply_card_fill()
        self._card_padx = None
        self._recenter()

    def _refresh_collapsed_bar(self):
        # decide by _last_run: after a folder run self.result may still hold an older file result
        files, enc = "", ""
        if self._last_run == "file" and self.result:
            A, B, o = self.result["A"], self.result["B"], self.result["opts"]
            files = f"{os.path.basename(o['old_path'])} \u2192 {os.path.basename(o['new_path'])}"
            enc = f"{A.encoding} / {B.encoding}"
        elif self._last_run == "folder" and self.folder_result:
            fres = self.folder_result
            dir_name = lambda key: os.path.basename(os.path.normpath(fres[key])) if fres.get(key) else ""  # noqa: E731
            if fres.get("single"):
                files = f"{dir_name('old_dir')} (pair by date)"
            else:
                files = f"{dir_name('old_dir')} \u2192 {dir_name('new_dir')}"
        self.bar_files_var.set(files)
        self.bar_enc_var.set(enc)
        if enc:
            self.bar_enc_label.pack(side=tk.LEFT, after=self._bar_files_label)
            self._bar_enc_sep.pack(side=tk.LEFT, after=self.bar_enc_label)
        else:
            self.bar_enc_label.pack_forget()
            self._bar_enc_sep.pack_forget()
        self._refresh_options_summary()

    def _compare_again(self):
        # re-runs the normal Compare handler with the current values (fresh _snapshot_options);
        # _start_comparison already ignores the call while busy, so runs never overlap
        self._start_comparison()

    def _create_options_bar(self, parent):
        # Compare button on a ruled bar; enable/disable and hint text come from _update_compare_state
        px = self._px
        self.compare_hint_var = tk.StringVar(value="")
        self.options_bar = ttk.Frame(parent, style="OptionsRule.TFrame", padding=(0, px(14), 0, 0))
        self.options_bar.pack(fill=tk.X, pady=(px(16), 0))
        self.compare_btn = ttk.Button(self.options_bar, text="Compare", style="Accent.TButton",
                                      command=self._start_comparison, padding=(px(28), px(9)))
        self.compare_btn.pack(side=tk.RIGHT, ipady=0)
        self.compare_hint_label = ttk.Label(parent, textvariable=self.compare_hint_var, style="Muted.TLabel",
                                            background=COLOR_SURFACE, anchor=tk.E)
        self.compare_hint_label.pack(fill=tk.X, pady=(px(8), 0))

    def _path_row(self, parent, var, title):
        # label row (field label + optional muted suffix) above an entry row (entry + Browse 8 apart)
        px = self._px
        row = ttk.Frame(parent, style="Surface.TFrame")
        head = ttk.Frame(row, style="Surface.TFrame")
        head.pack(fill=tk.X, pady=(0, px(6)))
        label = ttk.Label(head, text="", style="FieldLabel.TLabel", background=COLOR_SURFACE)
        label.pack(side=tk.LEFT)
        suffix = ttk.Label(head, text="(old)", style="Card.TLabel", foreground=COLOR_MUTED, font=FONT_UI)
        line = ttk.Frame(row, style="Surface.TFrame")
        line.pack(fill=tk.X)
        browse = ttk.Button(line, text="Browse\u2026", command=lambda: self._browse(var, title))
        browse.pack(side=tk.RIGHT, padx=(px(8), 0))
        entry = ttk.Entry(line, textvariable=var, style="Path.TEntry", font=FONT_MONO)
        entry.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)  # stretches to the Browse height (flex stretch)
        return row, label, suffix, entry, browse

    def _create_file_selection(self, parent):
        self._paths_frame = ttk.Frame(parent, style="Surface.TFrame")
        self._paths_frame.pack(fill=tk.X)
        (self._old_row, self.old_label, self._old_suffix, self._old_entry,
         self._old_browse) = self._path_row(self._paths_frame, self.old_file_path, "Select Original File")
        (self._new_row, self.new_label, self._new_suffix, self._new_entry,
         self._new_browse) = self._path_row(self._paths_frame, self.new_file_path, "Select New File")
        # placeholder is an overlay label: the path variable itself is never written
        self._new_placeholder = ttk.Label(self._new_row, text="Choose the new version of the file\u2026",
                                          style="Card.TLabel", foreground=COLOR_MUTED, font=FONT_MONO)
        self._new_placeholder.bind("<Button-1>", lambda e: self._new_entry.focus_set())
        self._set_path_labels()
        self._pack_path_rows()

    def _set_path_labels(self):
        folder = self.folder_mode.get()
        single = self._single_folder()
        self.old_label.config(text=("Folder" if single else "Original folder") if folder else "Original file")
        self.new_label.config(text="New folder" if folder else "New file")
        if single:
            self._old_suffix.pack_forget()
        else:
            self._old_suffix.pack(side=tk.LEFT, after=self.old_label)

    def _pack_path_rows(self):
        # side by side, equal width, 16 apart
        px = self._px
        self._old_row.pack_forget()
        self._new_row.pack_forget()
        self._old_row.pack(side=tk.LEFT, fill=tk.X, expand=True)
        if not self._single_folder():
            self._new_row.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(px(16), 0), after=self._old_row)
        self._refresh_path_placeholder()

    def _refresh_path_placeholder(self):
        show = not self.folder_mode.get() and not self.new_file_path.get()
        if show:
            x = self._px(9) + self._px(1)
            self._new_placeholder.configure(font=FONT_MONO_SMALL)
            self._new_placeholder.place(in_=self._new_entry, x=x, rely=.5, anchor="w")
        else:
            self._new_placeholder.place_forget()

    def _apply_input_layout(self):
        """Compact B-StartOptions card: side-by-side compact path rows, centred, filled by _apply_card_fill."""
        px = self._px
        self.input_card.configure(padding=(px(24), px(22)))
        for e in (self._old_entry, self._new_entry):
            e.configure(style="PathCompact.TEntry", font=FONT_MONO_SMALL)
        for b in (self._old_browse, self._new_browse):
            b.configure(padding=(px(12), px(7)))
        self._pack_path_rows()
        self._apply_card_fill()
        self._card_padx = None
        self._recenter()

    def _single_folder(self):
        return self.folder_mode.get() and self.folder_scope.get() == "one"

    def _pick_single_folder(self):
        if self._busy:
            return
        p = filedialog.askdirectory(title="Select folder (files with the same name, different dates)")
        if not p:
            return
        self.folder_mode.set(True)
        self.folder_scope.set("one")
        self.new_file_path.set("")
        self.old_file_path.set(os.path.normpath(p))
        self._update_folder_layout()
        self._start_comparison()

    def _on_folder_mode_toggle(self):
        self.old_file_path.set("")
        self.new_file_path.set("")
        self._update_folder_layout()

    def _update_folder_layout(self):
        self._set_path_labels()
        self._pack_path_rows()
        self._sync_mode_var()

    def _on_mode_change(self):
        mode = self.compare_mode.get()
        folder = mode != "files"
        scope = "one" if mode == "one_folder" else "two"
        if folder != self.folder_mode.get():
            self.folder_mode.set(folder)
            self.folder_scope.set(scope)
            self._on_folder_mode_toggle()  # clears both paths, then _update_folder_layout()
        else:
            self.folder_scope.set(scope)  # switching two <-> one keeps the paths
            self._update_folder_layout()

    def _sync_mode_var(self):
        self.compare_mode.set("files" if not self.folder_mode.get()
                              else ("one_folder" if self.folder_scope.get() == "one" else "folders"))

    def _browse(self, var, title):
        if self.folder_mode.get():
            p = filedialog.askdirectory(title=title.replace("File", "Folder"))
            if p:
                var.set(os.path.normpath(p))
            return
        file_types = [("All files", "*.*")]
        ext = self.file_extension.get()
        if ext and ext != ".*":
            file_types.insert(0, (f"{ext.upper()} files", f"*{ext}"))
        p = filedialog.askopenfilename(title=title, filetypes=file_types)
        if p:
            var.set(p)

    def _section_label(self, parent, text):
        return ttk.Label(parent, text=text, style="Section.TLabel", background=COLOR_SURFACE)

    def _opt_row(self, parent, gap, indent=0):
        # one inline row (label + control 8 apart) inside an options column
        row = ttk.Frame(parent, style="Surface.TFrame")
        row.pack(fill=tk.X, pady=(self._px(gap), 0), padx=(self._px(indent), 0))
        return row

    def _opt_label(self, parent, text, **kw):
        lbl = ttk.Label(parent, text=text, style="Card.TLabel", **kw)
        lbl.pack(side=tk.LEFT, padx=(0, self._px(8)))
        return lbl

    def _opt_check(self, parent, text, var, gap=9, **kw):
        cb = ttk.Checkbutton(parent, text=text, variable=var, style="Card.TCheckbutton", **kw)
        cb.pack(anchor=tk.W, pady=(self._px(gap), 0))
        return cb

    def _opt_radio(self, parent, text, var, value, **kw):
        rb = ttk.Radiobutton(parent, text=text, variable=var, value=value, style="Card.TRadiobutton", **kw)
        rb.pack(side=tk.LEFT, padx=(0, self._px(8)))
        return rb

    def _create_options_section(self, parent):
        px = self._px
        self.filter_count_var = tk.StringVar(value="0 rule(s) configured")
        self.filter_rules_var = tk.StringVar(value="")
        # always visible; 3 equal columns + Encoding/Output row (B-StartOptions)
        self.options_panel = ttk.Frame(parent, style="OptionsPanel.TFrame", padding=px(1))  # keeps the 1px border visible
        self.options_panel.pack(fill=tk.X, pady=(px(16), 0))
        panel = self.options_panel
        for c in range(3):
            panel.grid_columnconfigure(c, weight=1, uniform="optcols")
        col_pad = (px(16), px(14))
        delims = [",", ";", "\t", "|", " ", ":", "~"]

        # ---- column 0: Compare + Columns ----
        self._compare_group = ttk.Frame(panel, style="OptCol.TFrame", padding=col_pad)
        self._compare_group.grid(row=0, column=0, sticky="nsew")
        cg = self._compare_group
        self._section_label(cg, "COMPARE").pack(anchor=tk.W)
        for text, var in (("Ignore whitespace", self.ignore_whitespace), ("Ignore case", self.ignore_case),
                          ("Show line numbers", self.show_line_numbers)):
            self._opt_check(cg, text, var)
        ctx_row = self._opt_row(cg, 9)
        self._opt_label(ctx_row, "Context lines")
        ttk.Spinbox(ctx_row, from_=0, to=10, textvariable=self.context_lines, width=4).pack(side=tk.LEFT)
        ext_row = self._opt_row(cg, 9)
        self._opt_label(ext_row, "File extension:")
        ttk.Combobox(
            ext_row, textvariable=self.file_extension,
            values=[".*", ".txt", ".log", ".csv", ".json", ".xml", ".html", ".py", ".js", ".css", ".md", ".ini", ".cfg"],
            width=6, state="normal",
        ).pack(side=tk.LEFT, padx=(0, px(8)))
        ttk.Label(ext_row, text="(Use .* for all files)", style="Muted.TLabel",
                  background=COLOR_SURFACE).pack(side=tk.LEFT)

        self._section_label(cg, "COLUMNS").pack(anchor=tk.W, pady=(px(9 + 8), 0))
        self._opt_check(cg, "Show changed columns", self.detect_columns)
        col_row = self._opt_row(cg, 9, indent=24)
        self._opt_label(col_row, "Delimiter")
        ttk.Combobox(col_row, textvariable=self.column_delimiter, values=delims, width=6,
                     state="normal").pack(side=tk.LEFT)

        # ---- column 1: Sort ----
        sort_group = ttk.Frame(panel, style="OptCol.TFrame", padding=col_pad)
        sort_group.grid(row=0, column=1, sticky="nsew")
        self._section_label(sort_group, "SORT BEFORE COMPARE").pack(anchor=tk.W)
        self._opt_check(sort_group, "Enable sorting", self.enable_sorting, command=self._on_sorting_toggle)
        self.sort_options_frame = ttk.Frame(sort_group, style="Surface.TFrame")
        self.sort_options_frame.pack(fill=tk.X, padx=(px(24), 0))
        sf = self.sort_options_frame
        labels = {"line": "Line", "number": "Number", "alphabetical": "Alphabetical", "column": "Column"}
        values = {v: k for k, v in labels.items()}
        self._sort_mode_display = tk.StringVar(value=labels.get(self.sort_mode.get(), self.sort_mode.get()))
        self.sort_mode.trace_add("write", lambda *_: self._sort_mode_display.set(
            labels.get(self.sort_mode.get(), self.sort_mode.get())))
        mode_row = self._opt_row(sf, 9)
        self._opt_label(mode_row, "Sort by")
        mode_cb = ttk.Combobox(mode_row, textvariable=self._sort_mode_display, values=list(labels.values()),
                               width=11, state="readonly")
        mode_cb.pack(side=tk.LEFT)
        mode_cb.bind("<<ComboboxSelected>>",
                     lambda e: self.sort_mode.set(values.get(self._sort_mode_display.get(), "line")))
        col_no_row = self._opt_row(sf, 7)
        self._opt_label(col_no_row, "Column no.")
        ttk.Spinbox(col_no_row, from_=1, to=50, textvariable=self.sort_column, width=4).pack(side=tk.LEFT)
        sort_delim_row = self._opt_row(sf, 7)
        self._opt_label(sort_delim_row, "Delimiter")
        ttk.Combobox(sort_delim_row, textvariable=self.sort_delimiter, values=[",", ";", "\t", "|", " "],
                     width=6, state="normal").pack(side=tk.LEFT)
        order_row = self._opt_row(sf, 7)
        self._opt_radio(order_row, "Ascending", self.sort_order, "asc")
        self._opt_radio(order_row, "Descending", self.sort_order, "desc")

        # ---- column 2: Filter ----
        filter_group = ttk.Frame(panel, style="Surface.TFrame", padding=col_pad)
        filter_group.grid(row=0, column=2, sticky="nsew")
        self._section_label(filter_group, "FILTER BEFORE COMPARE").pack(anchor=tk.W)
        self._opt_check(filter_group, "Enable filtering", self.enable_filtering, command=self._on_filtering_toggle)
        self.filter_options_frame = ttk.Frame(filter_group, style="Surface.TFrame")
        self.filter_options_frame.pack(fill=tk.X, padx=(px(24), 0))
        ff = self.filter_options_frame
        self._filter_rules_label = ttk.Frame(ff, style="Surface.TFrame")  # one Mono 9 label per rule, 5 apart
        self._filter_count_label = ttk.Label(ff, textvariable=self.filter_count_var, style="Card.TLabel",
                                             font=FONT_UI_SMALL)
        self._filter_rules_anchor = ttk.Frame(ff, style="Surface.TFrame", height=1)
        self._filter_rules_anchor.pack(fill=tk.X)
        mode_row = self._opt_row(ff, 5)
        self._opt_label(mode_row, "Filter by:")
        for text, val in (("Column", "column"), ("Contains", "line_contains"), ("Regex", "regex")):
            self._opt_radio(mode_row, text, self.filter_mode, val).pack_configure(padx=(0, px(4)))
        multi_row = self._opt_row(ff, 5)
        ttk.Checkbutton(multi_row, text="Multiple filters", variable=self.enable_multiple_filters,
                        style="Card.TCheckbutton").pack(side=tk.LEFT)
        match_row = self._opt_row(ff, 5 + 3)
        self._opt_label(match_row, "Match")
        self._opt_radio(match_row, "All", self.filter_match_mode, "all")
        self._opt_radio(match_row, "Any", self.filter_match_mode, "any")
        filter_delim_row = self._opt_row(ff, 5)
        self._opt_label(filter_delim_row, "Delimiter")
        ttk.Combobox(filter_delim_row, textvariable=self.filter_delimiter, values=delims, width=6,
                     state="normal").pack(side=tk.LEFT)
        ttk.Button(ff, text="Configure filters\u2026", command=self._show_filter_config_dialog,
                   padding=(px(12), px(5))).pack(anchor=tk.W, pady=(px(5 + 3), 0))

        self._set_enabled(self.sort_options_frame, False)
        self._set_enabled(self.filter_options_frame, False)

        # ---- bottom row: Encoding + Output inline, 28 apart ----
        bottom = ttk.Frame(panel, style="OptBottom.TFrame", padding=(px(16), px(12)))
        bottom.grid(row=1, column=0, columnspan=3, sticky="ew")
        self._opt_bottom = bottom
        enc_group = ttk.Frame(bottom, style="Surface.TFrame")
        enc_group.grid(row=0, column=0, sticky=tk.W)
        self._section_label(enc_group, "ENCODING").pack(side=tk.LEFT, padx=(0, px(8)))
        for text, val in (("Auto-detect", "auto"), ("Same for both", "same"), ("Separate per file", "separate")):
            self._opt_radio(enc_group, text, self.encoding_mode, val, command=self._create_encoding_widgets)
        self.encoding_widgets_frame = ttk.Frame(enc_group, style="Surface.TFrame")
        self.encoding_widgets_frame.pack(side=tk.LEFT)
        self._create_encoding_widgets()

        self._enc_group = enc_group
        out_group = ttk.Frame(bottom, style="Surface.TFrame")
        self._out_group = out_group
        self._section_label(out_group, "OUTPUT").pack(side=tk.LEFT, padx=(0, px(8)))
        ttk.Checkbutton(out_group, text="Save diff to file", variable=self.save_diff,
                        style="Card.TCheckbutton").pack(side=tk.LEFT, padx=(0, px(8)))
        ttk.Combobox(out_group, textvariable=self.diff_format, values=["unified", "context", "html"],
                     width=8, state="readonly").pack(side=tk.LEFT)
        self._out_wrapped = None
        self._layout_output_row()
        panel.bind("<Configure>", lambda e: self._layout_output_row() if e.widget is panel else None, add="+")

    def _layout_output_row(self):
        """OUTPUT sits beside ENCODING when both fit, otherwise on its own line below (never clipped)."""
        px = self._px
        bottom = self._opt_bottom
        need = self._enc_group.winfo_reqwidth() + self._out_group.winfo_reqwidth() + px(28) + 2 * px(16)
        avail = self.options_panel.winfo_width()
        wrap = avail > 1 and need > avail - 2 * px(1)
        if wrap == self._out_wrapped:
            return
        self._out_wrapped = wrap
        if wrap:
            self._out_group.grid(row=1, column=0, sticky=tk.W, pady=(px(8), 0), padx=0)
        else:
            self._out_group.grid(row=0, column=1, sticky=tk.W, pady=0, padx=(px(28 - 8), 0))
        self._schedule_card_fill_fit()

    @staticmethod
    def _rule_text(c):
        kind = c.get("type", "")
        pat, cond, val = c.get("column_pattern", ""), c.get("condition", ""), c.get("value", "")
        if kind == "column":
            return f"Column {pat} {cond} {val}"
        if kind == "line_contains":
            return f"Line {cond} {val}"
        if kind == "regex":
            return f"Regex {pat}"
        return str(kind)

    def _refresh_filter_rules(self):
        # rule list in Mono 9 (B-StartOptions), 5 lines at most; the count label is shown only when there are no rules
        lines = [self._rule_text(c) for c in self.filter_configs]
        if len(lines) > 5:
            lines[4:] = [f"\u2026 {len(lines) - 4} more"]
        self.filter_rules_var.set("\n".join(lines))
        for w in self._filter_rules_label.winfo_children():
            w.destroy()
        enabled = self.enable_filtering.get()
        for n, text in enumerate(lines):
            ttk.Label(self._filter_rules_label, text=text, style="Card.TLabel", font=FONT_MONO_SMALL,
                      foreground=COLOR_TEXT if enabled else COLOR_DISABLED).pack(
                anchor=tk.W, pady=(self._px(5) if n else 0, 0))
        shown, hidden = ((self._filter_rules_label, self._filter_count_label) if lines
                         else (self._filter_count_label, self._filter_rules_label))
        hidden.pack_forget()
        shown.pack(anchor=tk.W, pady=(self._px(5), 0), after=self._filter_rules_anchor)
        if len(lines) != getattr(self, "_filter_rule_rows", None):
            self._filter_rule_rows = len(lines)
            self._schedule_card_fill_fit()

    def _options_state(self):
        try:
            return dict(self._snapshot_options(), ext=self.file_extension.get(),
                        show_nums=self.show_line_numbers.get(), save_diff=self.save_diff.get(),
                        diff_format=self.diff_format.get())
        except (tk.TclError, ValueError):
            return None  # a Spinbox is mid-edit (e.g. empty); keep the previous summary

    def _refresh_options_summary(self):
        self.filter_count_var.set(f"{len(self.filter_configs)} rule(s) configured")
        self._refresh_filter_rules()
        state = self._options_state()
        if state is None:
            return
        n, _parts = summarize_options(state)
        self.bar_options_var.set(f"Options: {n} active")

    def _register_options_traces(self):
        for var in (self.file_extension, self.ignore_whitespace, self.ignore_case, self.show_line_numbers,
                    self.context_lines, self.save_diff, self.diff_format, self.detect_columns,
                    self.column_delimiter, self.enable_sorting, self.sort_mode, self.sort_order,
                    self.sort_column, self.sort_delimiter, self.enable_filtering, self.filter_delimiter,
                    self.filter_match_mode, self.encoding_mode, self.old_file_encoding,
                    self.new_file_encoding, self.both_files_encoding):
            var.trace_add("write", lambda *_: self._refresh_options_summary())

    def _set_enabled(self, container, enabled):
        for w in container.winfo_children():
            if isinstance(w, (ttk.Frame, ttk.LabelFrame)):
                self._set_enabled(w, enabled)
            elif isinstance(w, ttk.Label):
                w.configure(foreground=COLOR_TEXT if enabled else COLOR_DISABLED)
            elif isinstance(w, (ttk.Radiobutton, ttk.Checkbutton, ttk.Button, ttk.Spinbox, ttk.Combobox)):
                w.state(["!disabled"] if enabled else ["disabled"])

    def _on_sorting_toggle(self):
        self._set_enabled(self.sort_options_frame, self.enable_sorting.get())

    def _on_filtering_toggle(self):
        self._set_enabled(self.filter_options_frame, self.enable_filtering.get())

    def _create_encoding_widgets(self):
        for w in self.encoding_widgets_frame.winfo_children():
            w.destroy()
        self._schedule_output_row_layout()
        options = ["utf-8", "utf-8-sig", "cp874", "tis-620", "latin-1", "cp1252", "iso-8859-1",
                   "ascii", "utf-16", "utf-32", "cp437", "cp850", "iso-8859-15"]
        mode = self.encoding_mode.get()
        if mode == "auto":
            # B-StartOptions shows only the radio row for auto-detect. An emptied frame keeps
            # its last size, so request a new (tiny) one explicitly
            self.encoding_widgets_frame.configure(width=2, height=2)
            self.encoding_widgets_frame.configure(width=1, height=1)
            return
        pairs = ([("Encoding for both files:", self.both_files_encoding)] if mode == "same" else
                 [("Original file encoding:", self.old_file_encoding),
                  ("New file encoding:", self.new_file_encoding)])
        for label, var in pairs:
            f = ttk.Frame(self.encoding_widgets_frame, style="Surface.TFrame")
            f.pack(side=tk.LEFT, padx=(self._px(8), 0))
            self._opt_label(f, label)
            ttk.Combobox(f, textvariable=var, values=options, width=10, state="normal").pack(side=tk.LEFT)

    def _schedule_output_row_layout(self):
        """Encoding row width changed: decide OUTPUT placement again once Tk has recomputed the sizes."""
        if not getattr(self, "_out_group", None) or getattr(self, "_out_row_job", None):
            return
        self._out_row_job = self.root.after_idle(self._relayout_output_row_idle)

    def _relayout_output_row_idle(self):
        self._out_row_job = None
        try:
            self.root.update_idletasks()  # reqwidth of the freshly built/destroyed widgets is stale until flushed
        except tk.TclError:
            return  # window closed
        self._out_wrapped = None
        self._layout_output_row()

    def _show_filter_config_dialog(self):
        """Show filter configuration dialog"""
        dialog = FilterConfigDialog(self.root, self)
        self.root.wait_window(dialog.dialog)
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return  # main window closed while the dialog was open
        self._refresh_options_summary()

    def _tab_frame(self, text):
        frame = ttk.Frame(self.notebook, style="Surface.TFrame")
        self.notebook.add(frame, text=text)
        return frame

    def _tab_toolbar(self, parent):
        bar = ttk.Frame(parent, style="TabBar.TFrame", padding=(self._px(10), self._px(8)))
        bar.pack(fill=tk.X)
        return bar

    def _tab_button(self, parent, text, command, side=tk.LEFT, **kw):
        btn = ttk.Button(parent, text=text, command=command, padding=(self._px(12), self._px(5)), **kw)
        btn.pack(side=side, padx=(0, self._px(8)) if side == tk.LEFT else (self._px(8), 0))
        return btn

    def _text_opts(self):
        # Text widgets inside the white tab client: no border, 10/8 inner padding
        return dict(borderwidth=0, highlightthickness=0, padx=self._px(10), pady=self._px(8),
                    background=COLOR_SURFACE, foreground=COLOR_TEXT)

    def _create_results_section(self, parent):
        # results bar (shown only when there is a result), placeholder, and the 6-tab notebook
        px = self._px
        self.results_bar = ttk.Frame(parent, style="ResultsBar.TFrame", padding=(px(20), px(8)))
        self.res_total_var = tk.StringVar(value="")
        self.res_changed_var = tk.StringVar(value="")
        self.res_removed_var = tk.StringVar(value="")
        self.res_added_var = tk.StringVar(value="")
        self.res_time_var = tk.StringVar(value="")
        self.header_note_var = tk.StringVar(value="")
        rb = self.results_bar
        # D5 buttons are packed RIGHT first so the counters are clipped before the buttons
        self.export_btn = ttk.Button(rb, text="Export Differences to Excel", style="Outline.TButton",
                                     command=self._export_excel, state="disabled", padding=(px(12), px(5)))
        self.export_btn.pack(side=tk.RIGHT, padx=(px(8), 0))
        self.folder_btn = ttk.Button(rb, text="Folder Results", command=self._show_folder_results,
                                     state="disabled", padding=(px(12), px(5)))
        self.folder_btn.pack(side=tk.RIGHT, padx=(px(8), 0))
        self.clear_btn = ttk.Button(rb, text="Clear Results", command=self._clear_results,
                                    padding=(px(12), px(5)))
        self.clear_btn.pack(side=tk.RIGHT, padx=(px(8), 0))
        ttk.Label(rb, textvariable=self.header_note_var, style="Warn.TLabel",
                  background=COLOR_SURFACE).pack(side=tk.RIGHT, padx=(px(18), px(10)))
        ttk.Label(rb, textvariable=self.res_total_var, style="Total.TLabel",
                  background=COLOR_SURFACE).pack(side=tk.LEFT, padx=(0, px(18)))
        for var, style in ((self.res_changed_var, "Changed.TLabel"), (self.res_removed_var, "Removed.TLabel"),
                           (self.res_added_var, "Added.TLabel")):
            ttk.Label(rb, textvariable=var, style=style, background=COLOR_SURFACE).pack(side=tk.LEFT, padx=(0, px(18)))
        ttk.Label(rb, textvariable=self.res_time_var, style="Muted.TLabel",
                  background=COLOR_SURFACE).pack(side=tk.LEFT)

        # dashed placeholder: image rebuilt (debounced) at the allocated size, no Canvas, no 9-slice
        self.results_placeholder = ttk.Label(parent, text="", style="Placeholder.TLabel", compound="center",
                                             justify=tk.CENTER)
        self.results_placeholder.bind("<Configure>", self._schedule_placeholder_image)

        self.notebook = ttk.Notebook(parent, padding=px(1))  # tab panes inset 1px so the client border shows

        # Summary tab (encoding info sits on top of it once a result exists)
        summary_frame = self._tab_frame("Summary")
        self.summary_text = tk.Text(summary_frame, height=5, wrap=tk.WORD, **self._text_opts())
        s = ttk.Scrollbar(summary_frame, orient=tk.VERTICAL, command=self.summary_text.yview)
        self.summary_text.configure(yscrollcommand=s.set)
        self.summary_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        s.pack(side=tk.RIGHT, fill=tk.Y)
        self._create_encoding_info_section(summary_frame)

        diff_frame = self._tab_frame("Differences")
        tb = self._tab_toolbar(diff_frame)
        self.export_tab_btn = self._tab_button(tb, "Export to Excel", self._export_excel, style="Outline.TButton",
                                               state="disabled")
        self.diff_count_var = tk.StringVar(value="")
        ttk.Label(tb, textvariable=self.diff_count_var, style="Secondary.TLabel",
                  background=COLOR_SURFACE).pack(side=tk.LEFT)

        tree_frame = ttk.Frame(diff_frame, style="Surface.TFrame")
        tree_frame.pack(fill=tk.BOTH, expand=True)
        cols = ("no", "type", "old_line", "new_line", "col", "old", "new", "desc")
        self.diff_tree = ttk.Treeview(tree_frame, columns=cols, show="headings", height=5)
        for c, title, w in (("no", "#", 60), ("type", "Type", 70), ("old_line", "Old line", 70),
                            ("new_line", "New line", 70), ("col", "Column", 150), ("old", "Old value", 280),
                            ("new", "New value", 280), ("desc", "Description", 520)):
            self.diff_tree.heading(c, text=title, anchor=tk.W)
            self.diff_tree.column(c, width=w, minwidth=50, stretch=False, anchor=tk.W)
        self._tree_width = None
        self.diff_tree.bind("<Configure>", self._fit_tree_columns)
        self.diff_tree.tag_configure("Added", background=COLOR_ADDED_BG, foreground=COLOR_TEXT)
        self.diff_tree.tag_configure("Removed", background=COLOR_REMOVED_BG, foreground=COLOR_TEXT)
        self.diff_tree.tag_configure("Changed", background=COLOR_CHANGED_BG, foreground=COLOR_TEXT)
        ty = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.diff_tree.yview)
        tx = ttk.Scrollbar(tree_frame, orient=tk.HORIZONTAL, command=self.diff_tree.xview)
        self.diff_tree.configure(yscrollcommand=ty.set, xscrollcommand=tx.set)
        self.diff_tree.grid(row=0, column=0, sticky="nsew")
        ty.grid(row=0, column=1, sticky="ns")
        tx.grid(row=1, column=0, sticky="ew")
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

        # Unified diff tab with character-level highlighting
        unified_frame = self._tab_frame("Unified diff")
        ut = self._tab_toolbar(unified_frame)
        self._tab_button(ut, "Copy to Clipboard", self._copy_unified_diff)
        self._tab_button(ut, "Find", self._show_find_dialog)
        utf = ttk.Frame(unified_frame, style="Surface.TFrame")
        utf.pack(fill=tk.BOTH, expand=True)
        self.unified_text = tk.Text(utf, font=FONT_MONO, wrap=tk.NONE, height=5, **self._text_opts())
        uy = ttk.Scrollbar(utf, orient=tk.VERTICAL, command=self.unified_text.yview)
        ux = ttk.Scrollbar(utf, orient=tk.HORIZONTAL, command=self.unified_text.xview)
        self.unified_text.configure(yscrollcommand=uy.set, xscrollcommand=ux.set)
        self.unified_text.grid(row=0, column=0, sticky="nsew")
        uy.grid(row=0, column=1, sticky="ns")
        ux.grid(row=1, column=0, sticky="ew")
        utf.grid_rowconfigure(0, weight=1)
        utf.grid_columnconfigure(0, weight=1)

        # filled at once for small results, else when the tab is first opened (see _fill_side_by_side_tab)
        sbs_frame = self.sbs_frame = self._tab_frame("Side by side")
        sbt = self._tab_toolbar(sbs_frame)
        self._tab_button(sbt, "Next Difference", self._goto_next_diff)
        self._tab_button(sbt, "Previous Difference", self._goto_prev_diff)
        content = self._sbs_content = ttk.Frame(sbs_frame, style="Surface.TFrame", padding=(px(10), px(8)))
        content.pack(fill=tk.BOTH, expand=True)
        # shown above the panes only when some lines are not coloured in full (_set_sbs_note)
        self.sbs_note_var = tk.StringVar(value="")
        self._sbs_note_label = ttk.Label(sbs_frame, textvariable=self.sbs_note_var, style="Warn.TLabel",
                                         background=COLOR_SURFACE)
        self._sbs_note_label.bind("<Configure>", lambda e: e.widget.configure(wraplength=e.width))

        left_frame = ttk.LabelFrame(content, text="Original File", style="Surface.TLabelframe")
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 2))
        self.left_text = tk.Text(left_frame, font=FONT_MONO, wrap=tk.NONE, width=20, height=5, **self._text_opts())
        self.left_sy = ttk.Scrollbar(left_frame, orient=tk.VERTICAL, command=self._scroll_both)
        lx = ttk.Scrollbar(left_frame, orient=tk.HORIZONTAL, command=self._scroll_both_x)
        self.left_text.configure(
            yscrollcommand=lambda f, l: self._yscroll_cb(self.left_sy, self.right_text, f, l),
            xscrollcommand=lambda f, l: self._xscroll_cb(lx, self.right_text, f, l))
        self.left_text.grid(row=0, column=0, sticky="nsew")
        self.left_sy.grid(row=0, column=1, sticky="ns")
        lx.grid(row=1, column=0, sticky="ew")
        left_frame.grid_rowconfigure(0, weight=1)
        left_frame.grid_columnconfigure(0, weight=1)

        right_frame = ttk.LabelFrame(content, text="New File", style="Surface.TLabelframe")
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(2, 0))
        self.right_text = tk.Text(right_frame, font=FONT_MONO, wrap=tk.NONE, width=20, height=5, **self._text_opts())
        self.right_sy = ttk.Scrollbar(right_frame, orient=tk.VERTICAL, command=self._scroll_both)
        rx = ttk.Scrollbar(right_frame, orient=tk.HORIZONTAL, command=self._scroll_both_x)
        self.right_text.configure(
            yscrollcommand=lambda f, l: self._yscroll_cb(self.right_sy, self.left_text, f, l),
            xscrollcommand=lambda f, l: self._xscroll_cb(rx, self.left_text, f, l))
        for tw in (self.left_text, self.right_text):
            tw.bind("<MouseWheel>", self._sync_mousewheel)
            tw.bind("<Shift-MouseWheel>", self._sync_mousewheel)
        self.right_text.grid(row=0, column=0, sticky="nsew")
        self.right_sy.grid(row=0, column=1, sticky="ns")
        rx.grid(row=1, column=0, sticky="ew")
        right_frame.grid_rowconfigure(0, weight=1)
        right_frame.grid_columnconfigure(0, weight=1)

        # filled at once for small results, else when the tab is first opened (see _fill_character_tab)
        char_frame = self.char_frame = self._tab_frame("Character changes")
        ct = self._tab_toolbar(char_frame)
        ttk.Label(ct, text="Character-level analysis of modified lines:", style="Card.TLabel").pack(side=tk.LEFT)
        self._tab_button(ct, "Statistics", self._show_char_statistics, side=tk.RIGHT)
        self.char_diff_text = tk.Text(char_frame, font=FONT_MONO_LARGE, wrap=tk.WORD, height=5, **self._text_opts())
        cs = ttk.Scrollbar(char_frame, orient=tk.VERTICAL, command=self.char_diff_text.yview)
        self.char_diff_text.configure(yscrollcommand=cs.set)
        self.char_diff_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        cs.pack(side=tk.RIGHT, fill=tk.Y)

        # Statistics tab (D1): filled lazily when the tab is opened (see _fill_statistics_tab)
        self.stats_frame = self._tab_frame("Statistics")
        self.stats_text = tk.Text(self.stats_frame, height=5, font=FONT_UI, wrap=tk.WORD, **self._text_opts())
        self.stats_text.configure(state=tk.DISABLED)
        self.stats_text.pack(fill=tk.BOTH, expand=True)
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        self._configure_text_tags()

    def _fit_tree_columns(self, event):
        # column widths follow the mockup <th> percentages (5/8/7/7/16/15/15/27)
        width = event.width
        if width < 100 or width == self._tree_width:
            return
        self._tree_width = width
        for c, pct in zip(self.diff_tree["columns"], (5, 8, 7, 7, 16, 15, 15, 27)):
            self.diff_tree.column(c, width=max(50, width * pct // 100))

    def _schedule_placeholder_image(self, event=None):
        if self._ph_job:
            self.root.after_cancel(self._ph_job)
        self._ph_job = self.root.after(120, self._rebuild_placeholder_image)

    def _rebuild_placeholder_image(self):
        self._ph_job = None
        ph = self.results_placeholder
        try:
            if not ph.winfo_ismapped():
                return
            width = ph.winfo_width()
        except tk.TclError:
            return
        if width < 60:
            return
        pad = self._px(28)
        font = tkfont.Font(root=self.root, font=FONT_UI)
        inner = width - 2 * pad
        lines = max(1, -(-font.measure(ph.cget("text")) // max(inner, 1)))
        height = lines * font.metrics("linespace") + 2 * pad
        if (width, height) == self._ph_key:
            return
        self._ph_key = (width, height)
        png = rounded_png(width, height, self._px(3), None, COLOR_BORDER_STRONG, dash=(3, 2),
                          border_width=self._px(1))
        self._ph_image = tk.PhotoImage(master=self.root, data=base64.b64encode(png))
        ph.configure(image=self._ph_image, padding=0, wraplength=inner)

    def _results_view_state(self):
        """Everything _refresh_results_view's pack arrangement depends on, per branch."""
        if self.result:
            return ("result",)
        if not self._input_collapsed and not self.folder_result:
            return ("hidden",)
        # placeholder: its text follows folder_result, its top pady follows _input_collapsed
        return ("placeholder", bool(self.folder_result), bool(self._input_collapsed))

    def _refresh_results_view(self):
        """Show results bar / notebook / placeholder according to self.result and self.folder_result."""
        key = self._results_view_state()
        if key == getattr(self, "_results_view_key", None):
            # same arrangement as last time: skip the forget/re-pack (each one costs a layout + redraw)
            self._apply_card_fill()
            return
        self._results_view_key = key
        for w in (self.results_bar, self.results_placeholder, self.notebook):
            w.pack_forget()
        px = self._px
        if self.result or self.folder_result:
            self.results_bar.pack(fill=tk.X)
        if self.result:
            self.notebook.pack(fill=tk.BOTH, expand=True, padx=px(20), pady=px(12))
            self._apply_card_fill()
            return
        if self.folder_result:
            text = ("Folder results are shown in the Folder Results window. "
                    "Select a file there and choose Open in main window to see it here.")
        else:
            text = "Results will fill this window after you press Compare."
        self.results_placeholder.configure(text=text)
        self._apply_card_fill()
        if key == ("hidden",):
            # B-StartOptions: the card takes the space, no placeholder. An emptied frame keeps
            # its last size, so request a new (tiny) one explicitly
            self.results_area.configure(height=2)
            self.results_area.configure(height=1)
            return
        self.results_placeholder.pack(fill=tk.X, padx=self._card_padx or px(20),
                                      pady=(px(20), 0) if not self._input_collapsed else (px(40), 0))
        self._ph_key = None
        self._schedule_placeholder_image()

    def _update_results_bar(self, res):
        st = res["stats"]
        self.res_total_var.set(f"{st['total']:,} differences" if st["total"] else "No differences")
        self.res_changed_var.set(f"~ {st['changed']:,} changed")
        self.res_removed_var.set(f"\u2212 {st['removed']:,} removed")
        self.res_added_var.set(f"+ {st['added']:,} added")
        self.res_time_var.set(f"{res['elapsed']:.1f} s")

    @staticmethod
    def configure_diff_tags(tw):
        tw.tag_configure("added_line", background="#D9F5DC", foreground="#000000")
        tw.tag_configure("removed_line", background="#FADBDD", foreground="#000000")
        tw.tag_configure("filler_line", background="#ECECEC", foreground="#000000")
        tw.tag_configure("added_char", background="#57D26B", foreground="#000000")
        tw.tag_configure("removed_char", background="#FF8C96", foreground="#000000")
        tw.tag_configure("line_number", foreground="#8C8C8C")
        tw.tag_configure("file_header", background="#F0F0F0", foreground="#1890FF", font=FONT_MONO_BOLD)
        tw.tag_configure("hunk_header", background="#E6F7FF", foreground="#1890FF", font=FONT_MONO_BOLD)
        tw.tag_configure("current_diff", background="#FFD700", foreground="#8B4513")
        # keep the character-level highlights visible on top of the current-block highlight
        tw.tag_lower("current_diff", "added_char")
        tw.tag_configure("search_match", background="#FFFF00", foreground="#000000")

    def _configure_text_tags(self):
        for tw in (self.unified_text, self.left_text, self.right_text, self.char_diff_text):
            self.configure_diff_tags(tw)
        self.unified_text.tag_raise("search_match")

    def _create_encoding_info_section(self, parent):
        self.encoding_info_frame = ttk.LabelFrame(parent, text="File Encoding Information", padding="5",
                                                  style="Surface.TLabelframe")
        self.encoding_info_text = tk.Text(self.encoding_info_frame, height=4, wrap=tk.WORD, background=COLOR_BG,
                                          foreground=COLOR_MUTED, font=FONT_UI_SMALL, state=tk.DISABLED)
        self.encoding_info_text.pack(fill=tk.X, pady=5)

    def _create_status_bar(self, parent):
        px = self._px
        self.status_var = tk.StringVar(value="Ready")
        status_frame = ttk.Frame(parent, style="StatusBar.TFrame", padding=(px(20), px(7)))
        status_frame.pack(side=tk.BOTTOM, fill=tk.X)
        self._status_frame = status_frame
        self.progress_var = tk.DoubleVar()
        # RIGHT side (packed before the label): Cancel (rightmost), percentage, progress bar 180x6
        self.cancel_btn = ttk.Button(status_frame, text="Cancel", command=self._cancel_task, state="disabled",
                                     padding=(px(12), px(5)))
        self.cancel_btn.pack(side=tk.RIGHT, padx=(px(14), 0))
        self._progress_pct_label = ttk.Label(status_frame, text="0%", style="Secondary.TLabel",
                                             background=COLOR_SURFACE)
        self._progress_pct_label.pack(side=tk.RIGHT, padx=(px(14), 0))
        self.progress_bar = ttk.Progressbar(status_frame, orient=tk.HORIZONTAL, length=px(180), mode="determinate",
                                            variable=self.progress_var)
        self.progress_bar.pack(side=tk.RIGHT)
        self._status_label = ttk.Label(status_frame, textvariable=self.status_var, style="Secondary.TLabel",
                                       background=COLOR_SURFACE)
        self._status_label.pack(side=tk.LEFT)
        self.progress_var.trace_add("write", lambda *_: self._refresh_progress_pct())
        self._show_status_extras(cancel=False, progress=False)

    def _refresh_progress_pct(self):
        try:
            self._progress_pct_label.configure(text=f"{int(self.progress_var.get())}%")
        except (tk.TclError, ValueError):
            pass

    def _show_status_extras(self, cancel, progress):
        """D5: idle/cleared shows neither, busy shows both, finished keeps only progress + %."""
        px = self._px
        for w in (self.cancel_btn, self._progress_pct_label, self.progress_bar):
            w.pack_forget()
        if cancel:
            self.cancel_btn.pack(side=tk.RIGHT, padx=(px(14), 0), before=self._status_label)
        if progress:
            self._progress_pct_label.pack(side=tk.RIGHT, padx=(px(14), 0), before=self._status_label)
            self.progress_bar.pack(side=tk.RIGHT, before=self._status_label)
        self._status_frame.configure(padding=(px(20), px(6 if progress else 7)))

    def _scroll_both(self, *args):
        self.left_text.yview(*args)
        self.right_text.yview(*args)

    def _scroll_both_x(self, *args):
        self.left_text.xview(*args)
        self.right_text.xview(*args)

    def _xscroll_cb(self, scrollbar, other, first, last):
        scrollbar.set(first, last)
        if not self._syncing:
            self._syncing = True
            try:
                other.xview_moveto(first)
            finally:
                self._syncing = False

    def _sync_mousewheel(self, event):
        step = int(-event.delta / 120)
        if event.state & 0x0001:
            self._scroll_both_x("scroll", step, "units")
        else:
            self._scroll_both("scroll", step, "units")
        return "break"

    def _yscroll_cb(self, scrollbar, other, first, last):
        scrollbar.set(first, last)
        if not self._syncing:
            self._syncing = True
            try:
                other.yview_moveto(first)
            finally:
                self._syncing = False

    def _status(self, msg, pct=None):
        self.status_var.set(msg)
        if pct is not None:
            self.progress_var.set(pct)

    def _set_busy(self, busy):
        self._busy = busy
        self.cancel_btn.state(["!disabled"] if busy else ["disabled"])
        self._show_status_extras(cancel=busy, progress=True)
        self._update_action_states()

    def _path_args(self):
        return (self.folder_mode.get(), self.folder_scope.get(),
                self.old_file_path.get(), self.new_file_path.get())

    # Compare is enabled only when the paths for the current mode are filled in and nothing is running;
    # _validate_inputs still checks that the paths exist
    def _update_compare_state(self):
        args = self._path_args()
        ok = paths_complete(*args) and not self._busy
        self.compare_btn.state(["!disabled"] if ok else ["disabled"])
        hint = compare_hint(*args)
        self.compare_hint_var.set(hint)
        hint_toggled = bool(hint) != (self.compare_hint_label.winfo_manager() == "pack")
        if hint:
            self.compare_hint_label.pack(fill=tk.X, pady=(self._px(8), 0), after=self.options_bar)
        else:
            self.compare_hint_label.pack_forget()
        if hint_toggled:
            self._schedule_card_fill_fit()
        self._refresh_path_placeholder()

    def _update_action_states(self):
        self._update_compare_state()
        for b in (self.compare_again_btn, self.clear_btn):
            b.state(["disabled"] if self._busy else ["!disabled"])
        has_diff = bool(self.result and self.result["stats"]["total"] > 0)
        for b in (self.export_btn, self.export_tab_btn):
            b.state(["!disabled"] if (has_diff and not self._busy) else ["disabled"])

    # func runs in a worker thread and must not touch Tk; results come back through the queue
    def _run_bg(self, label, func, on_done):
        self._cancel = threading.Event()
        cancel = self._cancel
        self._set_busy(True)

        def progress(msg, pct):
            self._q.put(("progress", msg, pct))

        def runner():
            try:
                res = func(progress, cancel)
                self._q.put(("done", on_done, res))
            except Cancelled:
                self._q.put(("cancelled", label))
            except Exception as e:
                self._q.put(("error", label, str(e), traceback.format_exc()))

        threading.Thread(target=runner, daemon=True).start()

    def _cancel_task(self):
        self._cancel.set()
        self._status("Cancelling...")

    def _poll_queue(self):
        while True:
            try:
                msg = self._q.get_nowait()
            except queue.Empty:
                break
            try:
                self._handle_message(msg)
            except Exception as e:
                if not self._window_exists():
                    return  # closed while the message was handled
                # report it as Tk does and go on: later messages must still arrive
                self.root.nametowidget(".").report_callback_exception(type(e), e, e.__traceback__)
        self._after_id = self.root.after(100, self._poll_queue)

    def _window_exists(self):
        try:
            return bool(self.root.winfo_exists())
        except tk.TclError:  # the whole application is gone
            return False

    def _handle_message(self, msg):
        kind = msg[0]
        if kind == "progress":
            self._status(msg[1], msg[2])
        elif kind == "stats":
            self._on_stats_ready(*msg[1:])
        elif kind == "charchg":
            self._on_charchg_ready(*msg[1:])
        elif kind == "sbs":
            self._on_sbs_ready(*msg[1:])
        elif kind == "done":
            self._set_busy(False)
            try:
                msg[1](msg[2])
            except Exception as e:
                traceback.print_exc()
                messagebox.showerror("Error", f"Error while showing results: {e}")
                self._status("Error occurred", 0)
        elif kind == "cancelled":
            self._set_busy(False)
            self._status(f"{msg[1]} cancelled", 0)
        elif kind == "error":
            self._set_busy(False)
            print(msg[3])
            self._status("Error occurred", 0)
            messagebox.showerror("Error", f"{msg[1]} failed:\n{msg[2]}")

    def _snapshot_options(self):
        return {
            "old_path": self.old_file_path.get(), "new_path": self.new_file_path.get(),
            "enc_mode": self.encoding_mode.get(), "enc_old": self.old_file_encoding.get(),
            "enc_new": self.new_file_encoding.get(), "enc_both": self.both_files_encoding.get(),
            "ignore_ws": self.ignore_whitespace.get(), "ignore_case": self.ignore_case.get(),
            "context": max(0, int(self.context_lines.get())),
            "sort_on": self.enable_sorting.get(), "sort_mode": self.sort_mode.get(),
            "sort_order": self.sort_order.get(), "sort_col": int(self.sort_column.get()),
            "sort_delim": self.sort_delimiter.get(),
            "filter_on": self.enable_filtering.get(), "filters": [dict(c) for c in self.filter_configs],
            "filter_delim": self.filter_delimiter.get(), "filter_match": self.filter_match_mode.get(),
            "col_delim": resolve_delim(self.column_delimiter.get()) if self.detect_columns.get() else None,
        }

    def _validate_inputs(self):
        folder = self.folder_mode.get()
        kind = "folder" if folder else "file"
        exists = os.path.isdir if folder else os.path.exists
        checks = [(self.old_file_path, "" if self._single_folder() else "original ")]
        if not self._single_folder():
            checks.append((self.new_file_path, "new "))
        for var, name in checks:
            if not var.get():
                messagebox.showerror("Error", f"Please select the {name}{kind}.")
                return False
            if not exists(var.get()):
                messagebox.showerror("Error", f"The {name}{kind} does not exist.")
                return False
        return True

    def _start_comparison(self):
        if self._busy or not self._validate_inputs():
            return
        try:
            o = self._snapshot_options()
        except (tk.TclError, ValueError) as e:
            messagebox.showerror("Error", f"Invalid option value: {e}")
            return
        self._status("Starting...", 0)
        if self.folder_mode.get():
            self._start_folder_comparison(o)
            return

        def work(progress, cancel):
            res = compare_with_row_stats(o, cancel, progress)
            # built here so the window does not freeze for it; _fill_diff_tree takes it out of res again
            res["tree_rows"] = list(islice(iter_tree_rows(res, cancel), MAX_TREE_ROWS + 1))
            return res

        self._run_bg("Comparison", work, self._on_compare_done)

    def _start_folder_comparison(self, o):
        ext = self.file_extension.get().strip().lower()
        old_dir, new_dir = o["old_path"], o["new_path"]
        single = self._single_folder()

        def listing(d):
            return {n.lower(): n for n in os.listdir(d)
                    if os.path.isfile(os.path.join(d, n))
                    and (not ext or ext == ".*" or n.lower().endswith(ext))}

        def pair_by_date(files):
            # same name apart from the date: oldest date is the original, newest is the new file
            groups = {}
            for n in files.values():
                groups.setdefault(_DATE_RE.sub("#", n), []).append((_DATE_RE.findall(n), n))
            jobs, rest = [], []
            for key in sorted(groups):
                g = sorted(groups[key])
                if "#" not in key or len(g) < 2:
                    rest += [n for _, n in g]
                    continue
                (d1, a), (d2, b) = g[0], g[-1]
                jobs.append((key.replace("#", f"[{d1[0]} → {d2[0]}]"), a, b))
            return jobs, rest

        def work(progress, cancel):
            t0 = time.time()
            if single:
                jobs, rest = pair_by_date(listing(old_dir))
                extra = [{"name": n, "status": "unpaired"} for n in rest]
                msg = "No pairs of files with the same name and different dates were found in the folder."
            else:
                olds, news = listing(old_dir), listing(new_dir)
                jobs = [(olds[k], olds[k], news[k]) for k in sorted(set(olds) & set(news))]
                extra = [{"name": olds[k], "status": "only_old"} for k in sorted(set(olds) - set(news))]
                extra += [{"name": news[k], "status": "only_new"} for k in sorted(set(news) - set(olds))]
                msg = "No files with the same name were found in both folders."
            if not jobs:
                raise ValueError(msg)
            entries = []
            for n, (label, a, b) in enumerate(jobs, 1):
                if cancel.is_set():
                    raise Cancelled()
                progress(f"Comparing {n}/{len(jobs)}: {label}", 5 + 90 * (n - 1) / len(jobs))
                e = {"name": label}
                try:
                    r = compare_with_row_stats(
                        dict(o, old_path=os.path.join(old_dir, a),
                             new_path=os.path.join(old_dir if single else new_dir, b)), cancel)
                    e["res"] = r
                    e["status"] = "same" if r["stats"]["total"] == 0 else "diff"
                except Cancelled:
                    raise
                except Exception as ex:
                    e["status"], e["error"] = "error", str(ex)
                entries.append(e)
            return {"old_dir": old_dir, "new_dir": old_dir if single else new_dir, "single": single,
                    "entries": entries + extra, "compared": len(jobs), "elapsed": time.time() - t0}

        # the old file result must not show (or export) under the folder names
        self._clear_file_result()
        self._refresh_results_view()
        self._run_bg("Folder comparison", work, self._on_folder_done)

    def _on_folder_done(self, fres):
        self.folder_result = fres
        self.folder_btn.state(["!disabled"])
        self._status(f"Folder comparison complete: {fres['compared']} files ({fres['elapsed']:.1f}s)", 100)
        self._show_folder_results()
        self._last_run = "folder"
        self._collapse_input()  # first: the view key depends on _input_collapsed
        self._refresh_results_view()

    def _show_folder_results(self):
        if self.folder_result:
            FolderResultDialog(self, self.folder_result)

    def _show_in_main(self, res):
        if self._busy:  # keep the running task (and its Cancel) intact
            self._status("A task is running. Wait for it to finish or press Cancel first.")
            return
        self.result = res
        self._render_results(res)
        self._set_busy(False)
        self._status(f"Showing {os.path.basename(res['opts']['old_path'])}", 100)
        self._last_run = "file"  # collapsed/expanded state is left as it is
        self._refresh_results_view()
        self._refresh_collapsed_bar()

    def _on_compare_done(self, res):
        self.result = res
        if res["opts"]["col_delim"] and res["opts"]["col_delim"] != resolve_delim(self.column_delimiter.get()):
            self.column_delimiter.set(res["opts"]["col_delim"])
        self._status("Rendering results...", 70)
        self.root.update_idletasks()
        self._render_results(res)
        self._set_busy(False)
        self._status(f"Comparison complete ({res['elapsed']:.1f}s + display)", 100)
        self._last_run = "file"
        self._refresh_results_view()
        self._collapse_input()
        if self.save_diff.get() and res["stats"]["total"] > 0:
            self._save_diff_file()

    @staticmethod
    def _bulk_insert(widget, segments, chunk=400):
        for i in range(0, len(segments), chunk):
            args = []
            for text, tag in segments[i:i + chunk]:
                args.append(text)
                args.append(tag if tag else "")
            widget.insert(tk.END, *args)

    def _render_results(self, res):
        self._generate_summary(res)
        self.root.update_idletasks()
        self._fill_diff_tree(res)
        self._display_unified_diff(res)
        self.root.update_idletasks()
        self._display_side_by_side(res)
        self._reset_character_tab(res)
        self._update_encoding_info_display(res)
        self._update_results_bar(res)
        self._reset_statistics_tab()
        self._refresh_results_view()

    def _generate_summary(self, res):
        A, B, st, o = res["A"], res["B"], res["stats"], res["opts"]
        L = ["File Comparison Summary", "=" * 50, ""]
        for title, side, path in (("Original File", A, o["old_path"]), ("New File", B, o["new_path"])):
            L += [f"{title}: {os.path.basename(path)}",
                  f"  - Path: {path}",
                  f"  - Lines read: {side.total:,}" + (f"  (after filter/sort: {len(side.lines):,})"
                                                       if len(side.lines) != side.total else ""),
                  f"  - Size: {self._get_file_size(path)}",
                  f"  - Encoding: {side.encoding}", ""]
        if o["sort_on"]:
            L += ["Sorting applied:", f"  - Mode: {o['sort_mode']}  Order: {o['sort_order']}"
                  + (f"  Column: {o['sort_col']}  Delimiter: {o['sort_delim']!r}" if o["sort_mode"] == "column" else ""), ""]
        if o["filter_on"] and o["filters"]:
            L += [f"Filters applied: {len(o['filters'])} (match {o['filter_match']})", ""]
        L += ["Result:",
              "  - " + ("Files are IDENTICAL (with the selected options)" if st["total"] == 0 else f"{st['total']:,} differing lines in {st['blocks']:,} blocks"),
              f"  - Changed lines (same position, different content): {st['changed']:,}",
              f"  - Only in original (removed): {st['removed']:,}",
              f"  - Only in new (added): {st['added']:,}",
              f"  - Net change: {len(B.lines) - len(A.lines):,} lines",
              f"  - Compare time: {res['elapsed']:.2f}s", ""]
        if res["header_note"]:
            L += ["⚠ " + _clip(res["header_note"]), ""]
        if st["total"] > MAX_TREE_ROWS:
            L += [f"Note: tabs show only the first {MAX_TREE_ROWS:,} differences. "
                  "Use 'Export Differences to Excel' to get all of them.", ""]
        L += ["Options used:",
              f"  - Ignore whitespace: {'Yes' if o['ignore_ws'] else 'No'}",
              f"  - Ignore case: {'Yes' if o['ignore_case'] else 'No'}",
              f"  - Context lines: {o['context']}",
              f"  - Encoding mode: {o['enc_mode']}"]
        self.summary_text.config(state=tk.NORMAL)
        self.summary_text.delete("1.0", tk.END)
        self.summary_text.insert("1.0", "\n".join(L))
        self.summary_text.config(state=tk.DISABLED)

    @staticmethod
    def _get_file_size(path):
        try:
            size = os.path.getsize(path)
        except OSError as e:
            return f"Error: {e}"
        if size < 1024:
            return f"{size} bytes"
        if size < 1024 * 1024:
            return f"{size / 1024:.1f} KB"
        return f"{size / (1024 * 1024):.1f} MB"

    def _update_encoding_info_display(self, res):
        A, B, o = res["A"], res["B"], res["opts"]
        mode_text = {"auto": "Auto-detected", "same": "Same for both files",
                     "separate": "Separate encodings"}.get(o["enc_mode"], o["enc_mode"])
        info = (f"📄 File Encoding Details:\n"
                f"Original File: {os.path.basename(o['old_path'])} → {A.encoding}\n"
                f"New File: {os.path.basename(o['new_path'])} → {B.encoding}\n"
                f"Mode: {mode_text}")
        self.encoding_info_frame.pack(fill=tk.X, before=self.summary_text)
        self.encoding_info_text.config(state=tk.NORMAL)
        self.encoding_info_text.delete("1.0", tk.END)
        self.encoding_info_text.insert("1.0", info)
        if A.encoding == B.encoding:
            # Same encoding - green background
            self.encoding_info_text.config(background=COLOR_ENC_SAME[0], foreground=COLOR_ENC_SAME[1])
        else:
            # Different encodings - yellow background
            self.encoding_info_text.config(background=COLOR_ENC_DIFF[0], foreground=COLOR_ENC_DIFF[1])
        self.encoding_info_text.config(state=tk.DISABLED)

    @staticmethod
    def _oneline(s, n=300):
        # n + 1 characters are enough to know it was cut; a very long line is not expanded in full
        return _clip(s[:n + 1].replace("\t", "    "), n)

    def _fill_diff_tree(self, res):
        tree = self.diff_tree
        kids = tree.get_children()
        if kids:
            tree.delete(*kids)
        st = res["stats"]
        shown = 0
        truncated = False
        # taken out of res: up to MAX_TREE_ROWS rows of text must not stay in memory next to the table
        rows = res.pop("tree_rows", None)
        if rows is None:  # a file of a folder comparison
            rows = iter_tree_rows(res)
        # Tcl called directly: tree.insert formats every value in Python, most of its time on 20,000 rows.
        # Every value must already be a str (see iter_tree_rows).
        call, w = tree.tk.call, tree._w
        for n, values in enumerate(rows, 1):
            if n > MAX_TREE_ROWS:
                truncated = True
                break
            call(w, "insert", "", "end", "-values", values, "-tags", (values[1],))
            shown = n
        self.header_note_var.set("⚠ " + _clip(res["header_note"]) if res["header_note"] else "")
        if st["total"] == 0:
            self.diff_count_var.set("✅ No differences")
        else:
            extra = f"  (showing first {shown:,} rows — export to Excel for all)" if truncated else ""
            self.diff_count_var.set(
                f"{st['total']:,} differences: {st['changed']:,} changed, {st['removed']:,} removed, {st['added']:,} added{extra}")

    def _display_unified_diff(self, res):
        w = self.unified_text
        w.config(state=tk.NORMAL)
        w.delete("1.0", tk.END)
        A, B, o = res["A"], res["B"], res["opts"]
        if res["stats"]["total"] == 0:
            w.insert(tk.END, "✅ No differences found between the files.")
            w.config(state=tk.DISABLED)
            return
        tag_for = {"file": "file_header", "hunk": "hunk_header", "+": "added_line", "-": "removed_line", " ": ""}
        char_tag = {"+": "added_char", "-": "removed_char"}
        segs = []
        count = 0
        for kind, text in iter_unified(A, B, res["ops"], o["context"],
                                       f"Original: {os.path.basename(o['old_path'])}",
                                       f"New: {os.path.basename(o['new_path'])}"):
            if count >= MAX_UNIFIED_LINES:
                segs.append((f"\n… output truncated after {MAX_UNIFIED_LINES:,} lines — "
                             "use 'Save diff to file' or Excel export for the full result …\n", "hunk_header"))
                break
            if kind in (" ", "+", "-"):
                text = limit_unified_line(text)
            if kind in char_tag:
                segs.append((text[0], char_tag[kind]))
                segs.append((text[1:], tag_for[kind]))
            else:
                segs.append((text, tag_for[kind]))
            count += 1
        self._bulk_insert(w, segs)
        w.config(state=tk.DISABLED)

    @staticmethod
    def build_side_by_side(res, shownum, cancel=None, limited=None):
        """(left pieces, right pieces, [(first row, last row) of each difference]).

        cancel: a threading.Event; raises Cancelled when it is set part way through. limited: a list; when
        given, long lines get at most SBS_LINE_PIECES coloured pieces (limit_char_pieces) and the (old, new)
        line numbers of the lines cut this way are added to it."""
        A, B, ops, o = res["A"], res["B"], res["ops"], res["opts"]
        show_all = (len(A.lines) + len(B.lines)) <= FULL_VIEW_LIMIT
        ctx = o["context"]
        L, R = [], []
        rows = [0]
        blocks = []

        def num(n):
            if not shownum:
                return []
            return [(f"{n:>7}: " if n is not None else " " * 9, "line_number")]

        line_tags = ("removed_line", "added_line", "filler_line")

        def add_row(lseg, rseg):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            # tag the newline too so the highlight spans the full row width
            L.extend(lseg)
            L.append(("\n", lseg[-1][1] if lseg and lseg[-1][1] in line_tags else ""))
            R.extend(rseg)
            R.append(("\n", rseg[-1][1] if rseg and rseg[-1][1] in line_tags else ""))
            rows[0] += 1

        def equal_row(i, j):
            add_row(num(A.nums[i]) + [(A.lines[i], "")], num(B.nums[j]) + [(B.lines[j], "")])

        char_pairs = 0
        shown_blocks = 0
        truncated = False
        last_idx = len(ops) - 1
        for idx, (tag, i1, i2, j1, j2) in enumerate(ops):
            if tag == "equal":
                cnt = i2 - i1
                if show_all or cnt <= 2 * ctx + 1:
                    for k in range(cnt):
                        equal_row(i1 + k, j1 + k)
                else:
                    head = 0 if idx == 0 else ctx
                    tail = 0 if idx == last_idx else ctx
                    for k in range(head):
                        equal_row(i1 + k, j1 + k)
                    msg = f"⋯ {cnt - head - tail:,} identical lines ⋯"
                    add_row([(msg, "hunk_header")], [(msg, "hunk_header")])
                    for k in range(cnt - tail, cnt):
                        equal_row(i1 + k, j1 + k)
                continue

            if shown_blocks >= MAX_SBS_BLOCKS:
                truncated = True
                break
            shown_blocks += 1
            start_row = rows[0] + 1
            na, nb = i2 - i1, j2 - j1
            for k in range(max(na, nb)):
                if rows[0] >= MAX_SBS_ROWS:
                    truncated = True
                    break
                if k < na and k < nb:
                    old, new = A.lines[i1 + k], B.lines[j1 + k]
                    if tag == "replace" and char_pairs < MAX_CHAR_PAIRS_SBS:
                        ls, rs = char_segments(old, new)
                        char_pairs += 1
                        if limited is not None and max(len(old), len(new)) >= STAT_LONG_LINE:
                            ls, rs, cut = limit_char_pieces(ls, rs)
                            if cut:
                                limited.append((A.nums[i1 + k], B.nums[j1 + k]))
                    else:
                        ls, rs = [(old, "removed_line")], [(new, "added_line")]
                    lseg = num(A.nums[i1 + k]) + ls
                    rseg = num(B.nums[j1 + k]) + rs
                elif k < na:
                    lseg = num(A.nums[i1 + k]) + [(A.lines[i1 + k], "removed_line")]
                    rseg = num(None) + [(" ", "filler_line")]
                else:
                    lseg = num(None) + [(" ", "filler_line")]
                    rseg = num(B.nums[j1 + k]) + [(B.lines[j1 + k], "added_line")]
                add_row(lseg, rseg)
            blocks.append((start_row, rows[0]))
            if truncated:
                break

        if truncated:
            msg = (f"… view limited to {MAX_SBS_BLOCKS:,} blocks / {MAX_SBS_ROWS:,} rows "
                   "— export to Excel for the rest …")
            add_row([(msg, "hunk_header")], [(msg, "hunk_header")])
        return L, R, blocks

    def _display_side_by_side(self, res=None):
        """Drop what the tab shows (and any running calculation); fill it right away when res is cheap."""
        self._stop_sbs_worker()
        self._sbs_for = None
        self._sbs_show_nums = self.show_line_numbers.get()
        self._set_sbs_note([])
        if res is not None and sbs_paired_lines(res["ops"]) <= SBS_INLINE_PAIRS and sbs_run_inline(res):
            try:
                L, R, blocks = self.build_side_by_side(res, self._sbs_show_nums)
                self._set_sbs_text(L, R)
            except Exception as e:
                # shown but not cached, so opening the tab retries; report it as Tk does and go on: the
                # caller must still show the rest of the result
                self._set_sbs_text([(f"Side by side failed: {e}", "")], [])
                self.root.nametowidget(".").report_callback_exception(type(e), e, e.__traceback__)
                return
            self.diff_blocks = blocks
            self._sbs_for = res
        else:
            # a selected tab is refilled by the idle _on_tab_changed that _reset_statistics_tab schedules
            self._set_sbs_text([], [])

    def _set_sbs_text(self, L, R):
        self.diff_blocks = []
        self.current_diff_index = -1
        try:
            self._sbs_writable(True)
            for widget, segs in ((self.left_text, L), (self.right_text, R)):
                widget.delete("1.0", tk.END)
                self._bulk_insert(widget, segs)
        finally:
            self._sbs_writable(False)

    def _sbs_writable(self, on, bindings=True):
        """Allow or stop inserting. While a result is inserted slice by slice the panes stay writable, as
        every change of state makes Tk lay out the whole visible text again; bindings=False then keeps the
        keyboard from editing them."""
        for w in (self.left_text, self.right_text):
            w.config(state=tk.NORMAL if on else tk.DISABLED)
            w.bindtags((str(w),) + (("Text",) if bindings else ()) + (str(w.winfo_toplevel()), "all"))

    def _set_sbs_note(self, limited):
        self.sbs_note_var.set(limited_lines_note(limited))
        if limited:
            self._sbs_note_label.pack(fill=tk.X, padx=self._px(10), pady=(self._px(8), 0),
                                      before=self._sbs_content)
        else:
            self._sbs_note_label.pack_forget()

    def _stop_sbs_worker(self):
        """Drop any running calculation or insertion: its result is ignored and the worker stops early."""
        self._sbs_cancel.set()
        self._sbs_cancel = threading.Event()
        self._sbs_gen += 1
        self._sbs_running = False
        if self._sbs_job:
            self.root.after_cancel(self._sbs_job)
            self._sbs_job = None

    def _report_fill_error(self, error, show_failed):
        """Report as Tk does (not by raising: _on_tab_changed swallows TclError), then show the failure.
        The message goes through the same widget, so it can fail too."""
        report = self.root.nametowidget(".").report_callback_exception
        report(type(error), error, error.__traceback__)
        try:
            show_failed()
        except Exception as e:
            report(type(e), e, e.__traceback__)

    def _fill_side_by_side_tab(self):
        # long lines or many changed line pairs: same scheme as _fill_character_tab, "sbs" queue message
        res = self.result
        if res is None or self._sbs_for is res or self._sbs_running:
            return
        gen, cancel, shownum = self._sbs_gen, self._sbs_cancel, self._sbs_show_nums
        try:
            self._set_sbs_text([("Calculating...", "")], [])
        except Exception as e:  # not started and not cached, so opening the tab again retries
            self._report_fill_error(e, lambda: self._set_sbs_text([(f"Side by side failed: {e}", "")], []))
            return
        self._sbs_running = True

        def worker():
            limited, ok = [], True
            try:
                L, R, blocks = self.build_side_by_side(res, shownum, cancel, limited)
                L, R = split_long_pieces(L), split_long_pieces(R)
            except Cancelled:
                return
            except Exception as e:
                traceback.print_exc()
                L, R, blocks, limited, ok = [(f"Side by side failed: {e}", "")], [], [], [], False
            self._q.put(("sbs", gen, res, L, R, blocks, limited, ok))

        threading.Thread(target=worker, daemon=True).start()

    def _on_sbs_ready(self, gen, res, L, R, blocks, limited, ok=True):
        if gen != self._sbs_gen:
            return  # a newer result (or a clear) replaced the one this worker analysed
        self._sbs_running = False  # first: an error below must not keep the tab from being filled again
        self._set_sbs_note(limited)
        if not ok:  # a failure is shown but not cached, so opening the tab again retries
            self._set_sbs_text(L, R)
            return
        self._insert_sbs_slice(res, L, R, blocks, 0)

    def _insert_sbs_slice(self, res, L, R, blocks, pos):
        """Insert L[pos:] and R[pos:] a slice at a time: Tk is slow with many coloured pieces."""
        self._sbs_job = None
        self._sbs_running = False  # set again below while more slices are waiting
        try:
            if pos == 0:
                self._set_sbs_text([], [])
                self._sbs_writable(True, bindings=False)
            end = time.perf_counter() + CHAR_TAB_SLICE_SECONDS
            while True:  # at least one step, however late this runs
                self._bulk_insert(self.left_text, L[pos:pos + 100])
                self._bulk_insert(self.right_text, R[pos:pos + 100])
                pos += 100
                if pos >= max(len(L), len(R)) or time.perf_counter() >= end:
                    break
            if pos < max(len(L), len(R)):
                self._sbs_job = self.root.after(5, self._insert_sbs_slice, res, L, R, blocks, pos)
                self._sbs_running = True
                return
            self._sbs_writable(False)
        except Exception as e:  # a partly filled tab would look like a complete result
            self._set_sbs_note([])
            self._set_sbs_text([(f"Side by side failed: {e}", "")], [])
            raise
        self.diff_blocks = blocks  # only now: Next Difference needs all the rows
        self._sbs_for = res

    def _update_character_diff_tab(self, res):
        """Compute and show the tab at once, on the main thread (small results only, see char_tab_run_inline)."""
        self._set_character_text(char_change_segments(res))

    def _set_character_text(self, segs):
        w = self.char_diff_text
        w.config(state=tk.NORMAL)
        try:
            w.delete("1.0", tk.END)
            self._bulk_insert(w, segs)
        finally:
            w.config(state=tk.DISABLED)

    def _reset_character_tab(self, res=None):
        """Drop what the tab shows (and any running calculation); fill it right away when res is small."""
        self._stop_charchg_worker()
        self._charchg_for = None
        if res is not None and char_tab_run_inline(res):
            try:
                self._update_character_diff_tab(res)
            except Exception as e:
                # as in _display_side_by_side: shown but not cached, reported, and the caller goes on
                self._set_character_text([(f"Character changes failed: {e}", "")])
                self.root.nametowidget(".").report_callback_exception(type(e), e, e.__traceback__)
                return
            self._charchg_for = res
        else:
            # a selected tab is refilled by the idle _on_tab_changed that _reset_statistics_tab schedules
            self._set_character_text([])

    def _stop_charchg_worker(self):
        """Drop any running calculation or insertion: its result is ignored and the worker stops early."""
        self._charchg_cancel.set()
        self._charchg_cancel = threading.Event()
        self._charchg_gen += 1
        self._charchg_running = False
        if self._charchg_job:
            self.root.after_cancel(self._charchg_job)
            self._charchg_job = None

    def _fill_character_tab(self):
        # large results: computed in a worker when the tab is first shown, cached per result; they arrive
        # as a "charchg" queue message tagged with _charchg_gen
        res = self.result
        if res is None or self._charchg_for is res or self._charchg_running:
            return
        gen, cancel = self._charchg_gen, self._charchg_cancel
        try:
            self._set_character_text([("Calculating...", "")])
        except Exception as e:  # as in _fill_side_by_side_tab
            self._report_fill_error(e, lambda: self._set_character_text([(f"Character changes failed: {e}", "")]))
            return
        self._charchg_running = True

        def worker():
            ok = True
            try:
                segs = char_change_segments(res, cancel)
            except Exception as e:
                traceback.print_exc()
                segs, ok = [(f"Character changes failed: {e}", "")], False
            if segs is not None:
                self._q.put(("charchg", gen, res, segs, ok))

        threading.Thread(target=worker, daemon=True).start()

    def _on_charchg_ready(self, gen, res, segs, ok=True):
        if gen != self._charchg_gen:
            return  # a newer result (or a clear) replaced the one this worker analysed
        self._charchg_running = False  # first: an error below must not keep the tab from being filled again
        if not ok:  # a failure is shown but not cached, so opening the tab again retries
            self._set_character_text(segs)
            return
        self._insert_character_slice(res, segs, 0)

    def _insert_character_slice(self, res, segs, pos):
        """Insert segs[pos:] a slice at a time: very different long lines give over 100,000 coloured pieces."""
        self._charchg_job = None
        self._charchg_running = False  # set again below while more slices are waiting
        w = self.char_diff_text
        try:
            if pos == 0:
                self._set_character_text([])
            end = time.perf_counter() + CHAR_TAB_SLICE_SECONDS
            w.config(state=tk.NORMAL)
            while True:  # at least one step, however late this runs
                self._bulk_insert(w, segs[pos:pos + 400])
                pos += 400
                if pos >= len(segs) or time.perf_counter() >= end:
                    break
            w.config(state=tk.DISABLED)
            if pos < len(segs):
                self._charchg_job = self.root.after(5, self._insert_character_slice, res, segs, pos)
                self._charchg_running = True
                return
        except Exception as e:  # a partly filled tab would look like a complete result
            self._set_character_text([(f"Character changes failed: {e}", "")])
            raise
        self._charchg_for = res

    def _goto_next_diff(self):
        if not self.diff_blocks:
            return
        self.current_diff_index = (self.current_diff_index + 1) % len(self.diff_blocks)
        self._highlight_current_diff()

    def _goto_prev_diff(self):
        if not self.diff_blocks:
            return
        if self.current_diff_index < 0:  # nothing selected yet: Previous goes to the last group
            self.current_diff_index = len(self.diff_blocks) - 1
        else:
            self.current_diff_index = (self.current_diff_index - 1) % len(self.diff_blocks)
        self._highlight_current_diff()

    def _highlight_current_diff(self):
        start, end = self.diff_blocks[self.current_diff_index]
        for tw in (self.left_text, self.right_text):
            tw.tag_remove("current_diff", "1.0", tk.END)
            tw.tag_add("current_diff", f"{start}.0", f"{end}.end")
            tw.see(f"{start}.0")

    def _copy_unified_diff(self):
        text = self.unified_text.get("1.0", tk.END).strip()
        if text:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            messagebox.showinfo("Copied", "Unified diff copied to clipboard (displayed part).")
        else:
            messagebox.showwarning("Copy to Clipboard", "No diff content to copy.")

    def _show_find_dialog(self):
        d = tk.Toplevel(self.root)
        d.title("Find in Diff")
        ttk.Label(d, text="Find what:").pack(side=tk.LEFT, padx=(10, 2), pady=10)
        entry = ttk.Entry(d, width=30)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))
        entry.focus_set()
        go = lambda *_: self._search_in_widget(self.unified_text, entry.get())
        entry.bind("<Return>", go)
        ttk.Button(d, text="Find", command=go).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(d, text="Close", command=d.destroy).pack(side=tk.LEFT, padx=(0, 10))
        d.transient(self.root)

    @staticmethod
    def _search_in_widget(widget, term):
        widget.tag_remove("search_match", "1.0", tk.END)
        if not term:
            return
        start = "1.0"
        count = tk.IntVar()
        while True:
            start = widget.search(term, start, stopindex=tk.END, count=count)
            if not start:
                break
            end = f"{start}+{count.get()}c"
            widget.tag_add("search_match", start, end)
            start = end
        ranges = widget.tag_ranges("search_match")
        if ranges:
            widget.see(ranges[0])

    def _show_char_statistics(self):
        if not self.result:
            messagebox.showinfo("Character Statistics", "Run a comparison first.")
            return
        self.notebook.select(self.stats_frame)
        self._fill_statistics_tab()

    def _on_tab_changed(self, event=None):
        try:
            tab = self.notebook.select()
            if tab == str(self.stats_frame):
                self._fill_statistics_tab()
            elif tab == str(self.char_frame):
                self._fill_character_tab()
            elif tab == str(self.sbs_frame):
                self._fill_side_by_side_tab()
        except tk.TclError:
            pass

    def _fill_statistics_tab(self):
        # lazy: computed only when the tab is shown, cached per result; large results run in a worker
        # thread (char_statistics_text) and arrive as a "stats" queue message tagged with _stats_gen
        if self._stats_for is self.result or self._stats_running:
            return
        res = self.result
        if res is None or stats_run_inline(res):
            self._set_stats_text(char_statistics_text(res) or "")
            self._stats_for = res  # only after success: a failure is retried when the tab is opened again
            return
        gen, cancel = self._stats_gen, self._stats_cancel
        try:
            self._set_stats_text("Calculating...")
        except Exception as e:  # as in _fill_side_by_side_tab
            self._report_fill_error(e, lambda: self._set_stats_text(f"Statistics failed: {e}"))
            return
        self._stats_running = True

        def worker():
            ok = True
            try:
                text = char_statistics_text(res, cancel)
            except Exception as e:
                traceback.print_exc()
                text, ok = f"Statistics failed: {e}", False
            if text is not None:
                self._q.put(("stats", gen, res, text, ok))

        threading.Thread(target=worker, daemon=True).start()

    def _on_stats_ready(self, gen, res, text, ok=True):
        if gen != self._stats_gen:
            return  # a newer result (or a clear) replaced the one this worker analysed
        self._stats_running = False
        self._set_stats_text(text)
        if ok:  # only once shown; a failure is not cached, so opening the tab again retries
            self._stats_for = res

    def _set_stats_text(self, text):
        self.stats_text.config(state=tk.NORMAL)
        try:
            self.stats_text.delete("1.0", tk.END)
            if text:
                self.stats_text.insert("1.0", text)
        finally:
            self.stats_text.config(state=tk.DISABLED)

    def _reset_statistics_tab(self):
        self._stop_stats_worker()
        self._stats_for = None
        self._set_stats_text("")
        # a selected tab gets no <<NotebookTabChanged>> for a new result, so refill it once idle
        self.root.after_idle(self._on_tab_changed)

    def _stop_stats_worker(self):
        """Drop any running statistics calculation: its result is ignored and the worker stops early."""
        self._stats_cancel.set()
        self._stats_cancel = threading.Event()
        self._stats_gen += 1
        self._stats_running = False

    def _char_statistics_text(self):
        return char_statistics_text(self.result)

    def _export_excel(self):
        if not self.result:
            messagebox.showinfo("Export", "Run a comparison first.")
            return
        if self._busy:
            return
        res = self.result
        st = res["stats"]
        if st["total"] == 0:
            messagebox.showinfo("Export", "There are no differences to export.")
            return
        old_name = Path(res["opts"]["old_path"]).stem
        new_name = Path(res["opts"]["new_path"]).stem
        path = filedialog.asksaveasfilename(
            title="Export differences to Excel", defaultextension=".xlsx",
            filetypes=[("Excel workbook", "*.xlsx")], initialfile=f"diff_{old_name}_vs_{new_name}.xlsx")
        if not path:
            return
        A, B, o = res["A"], res["B"], res["opts"]
        meta = [("Original file", o["old_path"]), ("New file", o["new_path"]),
                ("Original encoding", A.encoding), ("New encoding", B.encoding),
                ("Lines (original)", f"{A.total:,}"), ("Lines (new)", f"{B.total:,}"),
                ("Changed lines", st["changed"]), ("Removed lines (only in original)", st["removed"]),
                ("Added lines (only in new)", st["added"]), ("Total differences", st["total"]),
                ("Ignore whitespace", "Yes" if o["ignore_ws"] else "No"),
                ("Ignore case", "Yes" if o["ignore_case"] else "No"),
                ("Filter applied", "Yes" if (o["filter_on"] and o["filters"]) else "No"),
                ("Sort applied", o["sort_mode"] if o["sort_on"] else "No"),
                ("Header (first line)", res["header_note"] or ("Same" if o["col_delim"] else "Not checked")),
                ("Generated", time.strftime("%Y-%m-%d %H:%M:%S"))]

        def work(progress, cancel):
            progress("Writing Excel...", 10)
            rows = iter_column_diff_rows(A, B, res["ops"], o["col_delim"], res["norm"], with_segs=True,
                                         cancel=cancel)
            sheets = export_diff_to_excel(path, meta, rows, st["total"], progress, cancel)
            return path, sheets

        def done(r):
            self._status("Export complete", 100)
            messagebox.showinfo("Exported", f"{st['total']:,} differences saved to:\n{r[0]}"
                                + (f"\n({r[1]} Differences sheets)" if r[1] > 1 else ""))

        self._run_bg("Excel export", work, done)

    def _save_diff_file(self):
        res = self.result
        if not res or self._busy:
            return
        o = res["opts"]
        old_name, new_name = Path(o["old_path"]).stem, Path(o["new_path"]).stem
        fmt = self.diff_format.get()
        if fmt == "html":
            path = filedialog.asksaveasfilename(
                title="Save Diff Report", defaultextension=".html",
                filetypes=[("HTML files", "*.html"), ("All files", "*.*")],
                initialfile=f"diff_{old_name}_vs_{new_name}.html")
        else:
            path = filedialog.asksaveasfilename(
                title="Save Diff Report", defaultextension=".txt",
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
                initialfile=f"diff_{old_name}_vs_{new_name}.txt")
        if not path:
            return
        A, B, ops, total = res["A"], res["B"], res["ops"], res["stats"]["total"]

        def write(tmp, progress, cancel):
            if fmt == "html":
                write_html_report(tmp, A, B, ops, f"{old_name} vs {new_name}", o["context"],
                                  progress, cancel, total)
            else:
                fromfile = f"Original: {os.path.basename(o['old_path'])}"
                tofile = f"New: {os.path.basename(o['new_path'])}"
                if fmt == "context":
                    lines_iter = iter_context(A, B, ops, o["context"], fromfile, tofile)
                else:
                    lines_iter = (text for _, text in iter_unified(A, B, ops, o["context"], fromfile, tofile))
                with open(tmp, "w", encoding="utf-8", newline="") as f:
                    for n, text in enumerate(lines_iter):
                        f.write(text)
                        if n % 20000 == 0 and cancel.is_set():
                            raise Cancelled()

        def work(progress, cancel):
            progress("Saving diff...", 10)
            write_then_replace(path, lambda tmp: write(tmp, progress, cancel), cancel)
            return path

        self._run_bg("Save diff", work,
                     lambda p: (self._status("Diff saved", 100), messagebox.showinfo("Saved", f"Diff report saved to:\n{p}")))

    def _clear_results(self):
        if self._busy:  # the running task would lose its Cancel button and bring its result back later
            return
        self.folder_result = None
        self.folder_btn.state(["disabled"])
        self._clear_file_result()
        self.status_var.set("Ready")
        self.progress_var.set(0)
        self._show_status_extras(cancel=False, progress=False)
        self._last_run = None
        self._expand_input()  # first: the view key depends on _input_collapsed
        self._refresh_results_view()

    def _clear_file_result(self):
        """Empty the file-pair result (tabs, results bar, stats) and disable Export."""
        self.result = None
        for tw in (self.summary_text, self.unified_text):
            tw.config(state=tk.NORMAL)
            tw.delete("1.0", tk.END)
            tw.config(state=tk.DISABLED)
        kids = self.diff_tree.get_children()
        if kids:
            self.diff_tree.delete(*kids)
        self.diff_count_var.set("")
        self.header_note_var.set("")
        self.encoding_info_frame.pack_forget()
        self._update_action_states()
        for v in (self.res_total_var, self.res_changed_var, self.res_removed_var, self.res_added_var,
                  self.res_time_var):
            v.set("")
        self._display_side_by_side()
        self._reset_character_tab()
        self._reset_statistics_tab()


def dialog_section(parent, scale, head_pad=None, head_style="DlgSecTop.TFrame"):
    """Rounded white section (Folder/Filters dialogs): returns (container, head, body).

    Built from top / middle / bottom frames so no child covers the corner arcs. head is None when
    head_pad is None (the top is then a bare rounded cap)."""
    px = lambda v: round(v * scale)
    box = ttk.Frame(parent)
    if head_pad is None:
        head = ttk.Frame(box, style=head_style, height=px(8) + px(1))
    else:
        one = px(1)
        head = ttk.Frame(box, style=head_style, padding=(px(head_pad[0]) + one, px(head_pad[1]) + one))
    head.pack(fill=tk.X)
    body = ttk.Frame(box, style="DlgSecMid.TFrame", padding=(px(1), 0))
    body.pack(fill=tk.BOTH, expand=True)
    bot_style = "DlgSecBotW.TFrame" if head_style == "DlgSecTopHead.TFrame" else "DlgSecBot.TFrame"
    ttk.Frame(box, style=bot_style, height=px(8) + px(1)).pack(fill=tk.X)
    return box, (head if head_pad is not None else None), body


class FolderResultDialog:
    LIST_BG = COLOR_SURFACE
    HEAD_BG = COLOR_SURFACE
    ACCENT = COLOR_ACCENT
    COLORS = {"diff": COLOR_CHANGED_FG, "same": COLOR_ADDED_FG, "error": COLOR_REMOVED_FG,
              "only_old": COLOR_TEXT_SECONDARY, "only_new": COLOR_TEXT_SECONDARY,
              "unpaired": COLOR_TEXT_SECONDARY}
    SUFFIX = {"same": "(0)", "error": "(error)", "only_old": "(only in original)", "only_new": "(only in new)",
              "unpaired": "(no pair)"}
    STATUS_TEXT = {"diff": "\u2260 Different", "same": "= Identical", "error": "! Error",
                   "only_old": "Only in original", "only_new": "Only in new", "unpaired": "No pair"}
    # preview row colours: (row background, gutter background)
    ROW = {"changed_line": ("#FFF7E8", "#FFEFCF"), "removed_line": ("#FDECEC", "#F9D7D3"),
           "added_line": ("#E7F5EC", "#CDEBD6"), "filler_line": ("#F6F7F9", "#F6F7F9"),
           "hunk_header": ("#F6F7F9", "#F6F7F9")}

    class FileList:
        """Listbox-compatible view of the file table (curselection / selection_set / get ...)."""

        def __init__(self, dialog, tree):
            self.d, self.tree = dialog, tree

        def curselection(self):
            return tuple(sorted(int(i) for i in self.tree.selection()))

        def selection_set(self, i):
            self.tree.selection_set(str(i))

        def selection_clear(self, first=0, last=None):
            self.tree.selection_set(())

        def see(self, i):
            self.tree.see(str(i))

        def size(self):
            return len(self.d.shown)

        def get(self, first, last=None):
            labels = [self.d._label(e) for e in self.d.shown]
            if last is None:
                return labels[first]
            return tuple(labels[first:None if last == tk.END else last + 1])

        def itemcget(self, i, option):
            return FolderResultDialog.COLORS[self.d.shown[i]["status"]] if option in ("fg", "foreground") else ""

        def cget(self, option):
            return {"bg": COLOR_SURFACE, "background": COLOR_SURFACE, "fg": COLOR_TEXT, "foreground": COLOR_TEXT,
                    "selectbackground": COLOR_SELECTED_ROW, "selectforeground": COLOR_TEXT}.get(option, "")

        def bind(self, sequence=None, func=None, add=None):
            return self.tree.bind("<<TreeviewSelect>>" if sequence == "<<ListboxSelect>>" else sequence, func, add)

    def __init__(self, app, fres):
        self.app = app
        self.entries = fres["entries"]
        self.shown = []
        top = self.top = tk.Toplevel(app.root)
        top.title("Folder Comparison Results")
        sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
        top.geometry(f"{min(1600, sw - 40)}x{min(860, sh - 120)}+20+20")
        top.minsize(900, 500)
        # No transient(): a transient Toplevel has no maximize/minimize buttons on Windows
        try:
            top.state("zoomed")
        except tk.TclError:
            top.attributes("-zoomed", True)
        top.bind("<F11>", lambda e: top.attributes("-fullscreen", not top.attributes("-fullscreen")))
        top.bind("<Escape>", lambda e: top.attributes("-fullscreen", False))
        top.lift()
        top.focus_force()

        top.configure(background=COLOR_BG)
        sc = self._scale = ui_scale(top)
        px = self._px = lambda v: round(v * sc)

        single = bool(fres.get("single"))
        where = (f"{fres['old_dir']}    (oldest date \u2192 newest date)" if single
                 else f"{fres['old_dir']} \u2192 {fres['new_dir']}")
        done = f"{fres['compared']} pairs compared"
        if fres.get("elapsed") is not None:
            done += f" in {fres['elapsed']:.1f} s"

        head = ttk.Frame(top, style="DlgHead.TFrame", padding=(px(20), px(12)))
        head.pack(fill=tk.X)
        ttk.Label(head, text="Folder comparison results", style="Title.TLabel",
                  background=COLOR_SURFACE).pack(side=tk.LEFT)
        ttk.Label(head, text=where, style="Muted.TLabel", font=FONT_MONO_SMALL,
                  background=COLOR_SURFACE).pack(side=tk.LEFT, padx=(px(14), 0))
        ttk.Label(head, text=done, style="Secondary.TLabel", background=COLOR_SURFACE).pack(side=tk.RIGHT)

        body = ttk.PanedWindow(top, orient=tk.HORIZONTAL)
        body.pack(fill=tk.BOTH, expand=True, padx=px(20), pady=px(16))
        self._body = body

        left, lhead, lbody = dialog_section(body, sc, (12, 10))
        body.add(left, weight=1)
        ttk.Label(lhead, text="Files", font=FONT_UI_SEMIBOLD, style="Card.TLabel").pack(side=tk.LEFT)
        ttk.Label(lhead, text=f" ({len(self.entries)})", style="Muted.TLabel", background=COLOR_SURFACE).pack(
            side=tk.LEFT, padx=(0, px(12)))
        self.search_var = tk.StringVar()
        search_trace = self.search_var.trace_add("write", lambda *_: self._refresh_list())
        top.bind("<Destroy>", lambda e: e.widget is top and self.search_var.trace_remove("write", search_trace),
                 add="+")
        # the mockup has no search box; it is kept (right side of the "Files" header)
        ttk.Entry(lhead, textvariable=self.search_var, style="Dlg.TEntry", font=FONT_MONO_SMALL, width=14).pack(
            side=tk.RIGHT)
        lf = ttk.Frame(lbody, style="Plain.TFrame")
        lf.pack(fill=tk.BOTH, expand=True)
        lf.grid_rowconfigure(0, weight=1)
        lf.grid_columnconfigure(0, weight=1)
        self.file_tree = ttk.Treeview(lf, columns=("File", "Status", "Diffs"), show="headings",
                                      selectmode="browse", style="Dlg.Treeview")
        for col, share in (("File", 62), ("Status", 22), ("Diffs", 16)):
            self.file_tree.heading(col, text=col, anchor="w")
            self.file_tree.column(col, width=px(100), minwidth=px(50), anchor="e" if col == "Diffs" else "w")
        for status, color in self.COLORS.items():
            self.file_tree.tag_configure(status, foreground=color)
        ls = ttk.Scrollbar(lf, orient=tk.VERTICAL, command=self.file_tree.yview)
        self.file_tree.configure(yscrollcommand=self._auto_hide(ls, 0, 1, "ns"))
        self.file_tree.grid(row=0, column=0, sticky="nsew")
        self.file_tree.bind("<Configure>", self._resize_columns)
        self.listbox = self.FileList(self, self.file_tree)
        # break the cycle dialog <-> listbox on close: the garbage collector may run in a worker thread, and the
        # tk variables of this dialog must not be freed there
        top.bind("<Destroy>", lambda e: e.widget is top and setattr(self.listbox, "d", None), add="+")
        self._handled = ()
        self.file_tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.file_tree.bind("<Double-Button-1>", self._on_double_click)

        right, title, rbody = dialog_section(body, sc, (12, 8))
        body.add(right, weight=3)
        self.title_var = tk.StringVar()
        self.detail_var = tk.StringVar()
        ttk.Label(title, textvariable=self.title_var, font=FONT_MONO_BOLD, style="Card.TLabel").pack(side=tk.LEFT)
        ttk.Label(title, textvariable=self.detail_var, style="Muted.TLabel", background=COLOR_SURFACE).pack(
            side=tk.LEFT, padx=(px(8), 0))
        ttk.Button(title, text="Open in main window", style="DlgAccent.TButton", padding=(px(12), px(6)),
                   command=self._open_in_main).pack(side=tk.RIGHT, padx=(px(8), 0))
        ttk.Button(title, text="Next \u2193", style="Dlg.TButton", padding=(px(10), px(6)),
                   command=lambda: self._step(1)).pack(side=tk.RIGHT, padx=(px(8), 0))
        ttk.Button(title, text="\u2191 Previous", style="Dlg.TButton", padding=(px(10), px(6)),
                   command=lambda: self._step(-1)).pack(side=tk.RIGHT)

        self.blocks = []
        self.block_idx = -1
        self._syncing = False
        # preview calculated in a worker (_start_preview): _preview_gen tags the messages in _preview_q
        self._preview_q = queue.Queue()
        self._preview_gen = 0
        self._preview_running = False
        self._preview_cancel = threading.Event()
        self._preview_job = None
        self._preview_heavy = False  # the panes hold so much that deleting it all at once freezes the window
        top.bind("<Destroy>", lambda e: e.widget is top and self._stop_preview(), add="+")
        panes = self._panes = ttk.Frame(rbody, style="Plain.TFrame")
        panes.pack(fill=tk.BOTH, expand=True)
        # shown above the panes only when some lines are not coloured in full (_set_note)
        self._note_label = ttk.Label(rbody, style="Warn.TLabel", background=COLOR_SURFACE)
        self._note_label.bind("<Configure>", lambda e: e.widget.configure(wraplength=e.width))
        panes.grid_rowconfigure(0, weight=1)
        extra = max(0, px(22) - tkfont.Font(root=top, font=FONT_MONO_SMALL).metrics("linespace"))
        spacing = {"spacing1": extra // 2, "spacing3": extra - extra // 2}
        frames, texts, gutters, vbars, hbars = [], [], [], [], []
        for i in range(2):
            panes.grid_columnconfigure(i * 2, weight=1, uniform="p")
            fr = ttk.Frame(panes, style="Plain.TFrame")
            fr.grid(row=0, column=i * 2, sticky="nsew")
            if i:  # 1px divider between the two panes
                tk.Frame(panes, width=1, background=COLOR_DLG_BORDER).grid(row=0, column=1, sticky="ns")
            fr.grid_rowconfigure(0, weight=1)
            fr.grid_columnconfigure(2, weight=1)
            gw = tk.Text(fr, font=FONT_MONO_SMALL, width=6, wrap=tk.NONE, background="#F6F7F9",
                         foreground=COLOR_DISABLED, state=tk.DISABLED, height=8, borderwidth=0,
                         highlightthickness=0, padx=0, pady=px(4), cursor="arrow", takefocus=0, **spacing)
            tk.Frame(fr, width=1, background=COLOR_DIVIDER).grid(row=0, column=1, sticky="ns")
            tw = tk.Text(fr, font=FONT_MONO_SMALL, wrap=tk.NONE, background=COLOR_SURFACE, foreground=COLOR_TEXT,
                         state=tk.DISABLED, width=20, height=8, borderwidth=0, highlightthickness=0,
                         padx=px(8), pady=px(4), **spacing)
            sy = ttk.Scrollbar(fr, orient=tk.VERTICAL, command=self._scroll_both)
            sx = ttk.Scrollbar(fr, orient=tk.HORIZONTAL, command=self._scroll_both_x)
            gw.grid(row=0, column=0, sticky="ns")
            tw.grid(row=0, column=2, sticky="nsew")
            self._configure_preview_tags(tw, gw)
            for w in (tw, gw):
                w.bind("<MouseWheel>", self._wheel)
                w.bind("<Shift-MouseWheel>", self._wheel)
            frames.append(fr)
            texts.append(tw)
            gutters.append(gw)
            vbars.append((sy, fr))
            hbars.append((sx, fr))
        self.left_frame, self.right_frame = frames
        self.left_text, self.right_text = texts
        self.left_gutter, self.right_gutter = gutters
        self._gutters = gutters
        for i in (0, 1):
            other = texts[1 - i]
            sy, fr = vbars[i]
            sx, _ = hbars[i]
            hide_y, hide_x = self._auto_hide(sy, 0, 3, "ns"), self._auto_hide(sx, 1, 2, "ew")
            texts[i].configure(
                yscrollcommand=lambda f, l, sb=hide_y, ot=other: self._sync(sb, ot, "y", f, l),
                xscrollcommand=lambda f, l, sb=hide_x, ot=other: self._sync(sb, ot, "x", f, l))
        self._clear_texts()
        top.after_idle(lambda: self._set_sash(px(421)))

        self._refresh_list()
        if self.shown:
            first = next((i for i, e in enumerate(self.shown) if e["status"] == "diff"), 0)
            self.listbox.selection_set(first)
            self.listbox.see(first)
            self._on_select()

    # ------------------------------------------------------------------ widgets
    @staticmethod
    def _auto_hide(bar, row, column, sticky):
        """Grid the scrollbar and return a scroll callback that shows it only when content overflows."""
        bar.grid(row=row, column=column, sticky=sticky)
        bar.grid_remove()

        def callback(first, last):
            bar.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                bar.grid_remove()
            else:
                bar.grid()
        return callback

    def _resize_columns(self, event):
        for col, share in (("File", 62), ("Status", 22), ("Diffs", 16)):
            self.file_tree.column(col, width=max(self._px(50), event.width * share // 100))

    def _configure_preview_tags(self, tw, gw):
        """Preview colours local to this dialog (configure_diff_tags is used by the main window)."""
        for tag, (row_bg, gutter_bg) in self.ROW.items():
            tw.tag_configure(tag, background=row_bg, foreground=COLOR_TEXT)
            gw.tag_configure(tag, background=gutter_bg, foreground=COLOR_DISABLED)
        tw.tag_configure("hunk_header", foreground=COLOR_DISABLED)
        tw.tag_configure("removed_char", background="#F9C9C4", foreground=COLOR_TEXT)
        tw.tag_configure("added_char", background="#BFE5CB", foreground=COLOR_TEXT)
        tw.tag_configure("current_diff")  # the mockup shows no current-block marker
        tw.tag_raise("removed_char")
        tw.tag_raise("added_char")

    def _set_sash(self, x):
        try:
            self._body.sashpos(0, x)
        except tk.TclError:
            pass

    def _scroll_both(self, *args):
        self.left_text.yview(*args)
        self.right_text.yview(*args)

    def _scroll_both_x(self, *args):
        self.left_text.xview(*args)
        self.right_text.xview(*args)

    def _sync(self, scrollbar, other, axis, first, last):
        (scrollbar if callable(scrollbar) else scrollbar.set)(first, last)
        if not self._syncing:
            self._syncing = True
            try:
                (other.yview_moveto if axis == "y" else other.xview_moveto)(first)
                if axis == "y":
                    for g in self._gutters:
                        g.yview_moveto(first)
            finally:
                self._syncing = False

    def _wheel(self, event):
        step = int(-event.delta / 120)
        if event.state & 0x0001:
            self._scroll_both_x("scroll", step, "units")
        else:
            self._scroll_both("scroll", step, "units")
        return "break"

    def _set_text(self, tw, segs):
        tw.config(state=tk.NORMAL)
        tw.delete("1.0", tk.END)
        TextComparisonApp._bulk_insert(tw, segs)
        tw.config(state=tk.DISABLED)

    def _clear_texts(self):
        self.blocks = []
        self.block_idx = -1
        self._writable(True)
        for tw in (self.left_text, self.right_text, *self._gutters):
            tw.delete("1.0", tk.END)
        self._writable(False)

    def _writable(self, on, bindings=True):
        """Allow or stop inserting; bindings=False keeps the keyboard from editing panes left writable between
        two slices (see TextComparisonApp._sbs_writable)."""
        for tw in (self.left_text, self.right_text, *self._gutters):
            tw.config(state=tk.NORMAL if on else tk.DISABLED)
            tw.bindtags((str(tw),) + (("Text",) if bindings else ()) + (str(self.top), "all"))

    def _set_note(self, limited):
        self._note_label.configure(text=limited_lines_note(limited))
        if limited:
            self._note_label.pack(fill=tk.X, padx=self._px(12), pady=self._px(6), before=self._panes)
        else:
            self._note_label.pack_forget()

    @staticmethod
    def _split_rows(segs):
        rows, cur = [], []
        for text, tag in segs:
            if text == "\n":
                rows.append(cur)
                cur = []
            else:
                cur.append((text, tag))
        return rows

    @classmethod
    def _preview_segments(cls, L, R):
        """Turn build_side_by_side output into content segments + gutter segments per pane."""
        out = ([], [], [], [])  # left content, right content, left gutter, right gutter
        lines = ("removed_line", "added_line", "filler_line")
        for lrow, rrow in zip(cls._split_rows(L), cls._split_rows(R)):
            sides = []
            for row in (lrow, rrow):
                num = row[0][0].strip().rstrip(":") if row and row[0][1] == "line_number" else ""
                sides.append((num, [seg for seg in row if seg[1] != "line_number"]))
            (lnum, lsegs), (rnum, rsegs) = sides
            ltags, rtags = {t for _, t in lsegs}, {t for _, t in rsegs}
            kind = None
            if "hunk_header" in ltags:
                kind = "hunk_header"
                lk = rk = "hunk_header"
            elif ltags == {"filler_line"}:
                lk, rk = "filler_line", "added_line"
                rsegs = [("+ ", "added_line")] + rsegs
            elif rtags == {"filler_line"}:
                lk, rk = "removed_line", "filler_line"
                lsegs = [("\u2212 ", "removed_line")] + lsegs
            elif ltags & set(lines) and rtags & set(lines) or ltags & {"removed_char"} or rtags & {"added_char"}:
                lk = rk = "changed_line"
                lsegs = [(t, "changed_line" if g == "removed_line" else g) for t, g in lsegs]
                rsegs = [(t, "changed_line" if g == "added_line" else g) for t, g in rsegs]
            else:
                lk = rk = ""
            for idx, (segs, num, kk) in enumerate(((lsegs, lnum, lk), (rsegs, rnum, rk))):
                out[idx].extend(segs + [("\n", kk)])
                out[idx + 2].extend([(num.rjust(5) + " ", kk if kk else ""), ("\n", kk if kk else "")])
        return out

    # ------------------------------------------------------------------ list
    def _step(self, delta):
        if not self.blocks:
            return
        self.block_idx = (self.block_idx + delta) % len(self.blocks)
        start, end = self.blocks[self.block_idx]
        for tw in (self.left_text, self.right_text):
            tw.tag_remove("current_diff", "1.0", tk.END)
            tw.tag_add("current_diff", f"{start}.0", f"{end}.end")
            tw.see(f"{start}.0")

    def _label(self, e):
        if e["status"] == "diff":
            return f"{e['name']}  ({e['res']['stats']['total']:,})"
        return f"{e['name']}  {self.SUFFIX[e['status']]}"

    def _refresh_list(self):
        term = self.search_var.get().strip().lower()
        self.shown = [e for e in self.entries if term in e["name"].lower()]
        self.file_tree.delete(*self.file_tree.get_children())
        for i, e in enumerate(self.shown):
            diffs = f"{e['res']['stats']['total']:,}" if e["status"] in ("diff", "same") else ""
            self.file_tree.insert("", "end", iid=str(i), tags=(e["status"],),
                                  values=(e["name"], self.STATUS_TEXT[e["status"]], diffs))

    def _current(self):
        sel = self.listbox.curselection()
        return self.shown[sel[0]] if sel else None

    def _on_tree_select(self, event=None):
        if self.listbox.curselection() != self._handled:  # programmatic selection was already handled
            self._on_select()

    def _on_double_click(self, event):
        if self.file_tree.identify_region(event.x, event.y) == "cell":
            self._open_in_main()

    def _on_select(self):
        e = self._current()
        self._handled = self.listbox.curselection()
        self._stop_preview()
        if self._preview_heavy:  # delete one pane now, the rest after the window had a turn
            self._preview_heavy = False
            self.blocks = []
            self._writable(True)
            self.left_text.delete("1.0", tk.END)
            self._writable(False)
            self._preview_running = True
            self._preview_job = self.top.after(10, self._on_select)  # cancelled by another selection
            return
        self._clear_texts()
        self._set_note([])
        self.detail_var.set("")
        if not e:
            self.title_var.set("")
            return
        st = e["status"]
        self.title_var.set(e["name"])
        if st == "error":
            self.detail_var.set(f"could not compare: {e['error']}")
            return
        if st == "unpaired":
            self.detail_var.set("no other file with the same name and a different date")
            return
        if st in ("only_old", "only_new"):
            self.detail_var.set(f"exists only in the {'original' if st == 'only_old' else 'new'} folder")
            return
        res = e["res"]
        stats = res["stats"]
        inline = not preview_has_many_rows(res) and sbs_run_inline(res)
        if inline:
            L, R, blocks = TextComparisonApp.build_side_by_side(res, True)
            # known only once built (cheap): many coloured pieces make Tk slow even with few rows
            inline = not preview_has_many_pieces(L, R)
        if inline:
            self.blocks = blocks
            lc, rc, lg, rg = self._preview_segments(L, R)
            for tw, segs in ((self.left_text, lc), (self.right_text, rc), (self.left_gutter, lg),
                             (self.right_gutter, rg)):
                self._set_text(tw, segs)
        self.detail_var.set(
            f"{stats['changed']:,} changed \u00b7 {stats['removed']:,} removed \u00b7 {stats['added']:,} added"
            if stats["total"] else "identical")
        if inline:
            self._step(1)
        else:
            self._start_preview(res)

    def _stop_preview(self):
        """Drop any running calculation or insertion: its result is ignored and the worker stops early. Also
        runs while the window is being destroyed, so it must not touch the other widgets."""
        self._preview_cancel.set()
        self._preview_cancel = threading.Event()
        self._preview_gen += 1
        self._preview_running = False
        if self._preview_job:
            self.top.after_cancel(self._preview_job)
            self._preview_job = None

    def _start_preview(self, res):
        # long lines, many rows or many pieces: same scheme as TextComparisonApp._fill_side_by_side_tab, with a queue of its own
        self._preview_running = True
        self._set_text(self.left_text, [("Calculating...", "")])
        # the worker gets no reference to the dialog: its tk variables must not be freed in that thread
        threading.Thread(target=folder_preview_worker, daemon=True,
                         args=(res, self._preview_gen, self._preview_cancel, self._preview_q)).start()
        self._preview_job = self.top.after(20, self._poll_preview)

    def _poll_preview(self):
        self._preview_job = None
        try:
            gen, batches, blocks, limited = self._preview_q.get_nowait()
            while gen != self._preview_gen:  # another file was selected since that worker started
                gen, batches, blocks, limited = self._preview_q.get_nowait()
        except queue.Empty:
            self._preview_job = self.top.after(20, self._poll_preview)
            return
        self._set_note(limited)
        self._clear_texts()
        self._preview_heavy = len(batches) >= PREVIEW_HEAVY_BATCHES
        self._writable(True, bindings=False)
        self._insert_preview_slice(batches, blocks, 0)

    def _insert_preview_slice(self, batches, blocks, pos):
        """Insert batches[pos:] a slice at a time: Tk is slow with many coloured pieces."""
        self._preview_job = None
        end = time.perf_counter() + CHAR_TAB_SLICE_SECONDS
        while pos < len(batches):  # at least one step, however late this runs
            for tw, segs in zip((self.left_text, self.right_text, *self._gutters), batches[pos]):
                TextComparisonApp._bulk_insert(tw, segs)
            pos += 1
            if time.perf_counter() >= end:
                break
        if pos < len(batches):
            self._preview_job = self.top.after(5, self._insert_preview_slice, batches, blocks, pos)
            return
        self._writable(False)
        self.blocks = blocks  # only now: Next / Previous need all the rows
        self._preview_running = False
        self._step(1)

    def _open_in_main(self):
        e = self._current()
        if not e or "res" not in e:
            return
        self.app._show_in_main(e["res"])
        self.app.root.lift()


class FilterConfigDialog:
    def __init__(self, parent, main_app):
        self.parent = parent
        self.main_app = main_app
        self.filter_configs = [dict(c) for c in main_app.filter_configs]

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("Filter Configuration")
        sc = self._scale = ui_scale(self.dialog)
        sw, sh = self.dialog.winfo_screenwidth(), self.dialog.winfo_screenheight()
        self.dialog.geometry(f"{min(round(960 * sc), sw - 40)}x{min(round(680 * sc), sh - 120)}")
        self.dialog.minsize(640, 480)
        self.dialog.resizable(True, True)
        self.dialog.configure(background=COLOR_SURFACE)
        self.dialog.transient(parent)
        self.dialog.grab_set()
        self.create_dialog_ui()

    def _px(self, v):
        return round(v * self._scale)

    def create_dialog_ui(self):
        d = self.dialog
        px = self._px
        d.columnconfigure(0, weight=1)
        d.rowconfigure(3, weight=1)

        # Header
        head = ttk.Frame(d, style="DlgHead.TFrame", padding=(px(22), px(16)))
        head.grid(row=0, column=0, sticky="ew")
        ttk.Label(head, text="Configure filters", font=FONT_DIALOG_TITLE, style="Card.TLabel").pack(anchor=tk.W)
        ttk.Label(head, text="Lines that do not match are removed before the comparison runs.",
                  style="Muted.TLabel", background=COLOR_SURFACE).pack(anchor=tk.W, pady=(px(2), 0))

        # Filter list frame
        list_frame = ttk.Frame(d, style="Plain.TFrame", padding=(px(22), px(16)))
        list_frame.grid(row=1, column=0, sticky="ew")
        list_frame.columnconfigure(0, weight=1)
        ttk.Label(list_frame, text="Current filters", font=FONT_UI_SEMIBOLD, style="Card.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, px(8)))
        outer, _, box = dialog_section(list_frame, self._scale, None, "DlgSecTopHead.TFrame")
        outer.grid(row=1, column=0, sticky="ew")
        box.columnconfigure(0, weight=1)
        columns = ("Type", "Column/Pattern", "Condition", "Value", "Case Sensitive")
        headings = ("Type", "Column / Pattern", "Condition", "Value", "Case sensitive")
        self._col_share = (16, 24, 18, 26, 16)
        self.filter_tree = ttk.Treeview(box, columns=columns, show="headings", height=3, style="Dlg.Treeview")
        for col, text, share in zip(columns, headings, self._col_share):
            self.filter_tree.heading(col, text=text, anchor="w")
            self.filter_tree.column(col, width=px(120), minwidth=px(60), anchor="w")
        v = ttk.Scrollbar(box, orient=tk.VERTICAL, command=self.filter_tree.yview)

        def on_yscroll(first, last):
            v.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                v.grid_remove()
            else:
                v.grid(row=0, column=1, sticky="ns")
        self.filter_tree.configure(yscrollcommand=on_yscroll)
        self.filter_tree.grid(row=0, column=0, sticky="ew")
        self.filter_tree.bind("<Configure>", self._resize_columns)

        # Add/Edit form
        cf = ttk.Frame(d, style="DlgPanel.TFrame", padding=px(16))
        cf.grid(row=2, column=0, sticky="ew", padx=px(22))
        cf.columnconfigure(0, weight=1)
        ttk.Label(cf, text="Edit selected filter", style="DlgPanel.Title.TLabel").grid(row=0, column=0, sticky="w")

        type_row = ttk.Frame(cf, style="DlgPanelIn.TFrame")
        type_row.grid(row=1, column=0, sticky="w", pady=(px(14), 0))
        type_row.columnconfigure(0, minsize=px(120))
        ttk.Label(type_row, text="Filter type", style="DlgPanel.TLabel").grid(row=0, column=0, sticky="w")
        self.filter_type_var = tk.StringVar(value=self.main_app.filter_mode.get())
        for i, (text, val) in enumerate((("Column", "column"), ("Line contains", "line_contains"),
                                         ("Regex", "regex"))):
            ttk.Radiobutton(type_row, text=text, variable=self.filter_type_var, value=val,
                            style="DlgPanel.TRadiobutton").grid(row=0, column=i + 1, sticky="w",
                                                                 padx=(0 if i == 0 else px(18), 0))

        fields = ttk.Frame(cf, style="DlgPanelIn.TFrame")
        fields.grid(row=2, column=0, sticky="ew", pady=(px(14), 0))
        for c in range(3):
            fields.columnconfigure(c, weight=1, uniform="f")
        self.pattern_label = ttk.Label(fields, text="Column no. or regex", style="DlgPanel.TLabel")
        self.pattern_label.grid(row=0, column=0, sticky="w", pady=(0, px(4)))
        self.column_pattern_var = tk.StringVar()
        ttk.Entry(fields, textvariable=self.column_pattern_var, style="Dlg.TEntry", font=FONT_MONO_SMALL).grid(
            row=1, column=0, sticky="ew", padx=(0, px(14)))
        ttk.Label(fields, text="Condition", style="DlgPanel.TLabel").grid(row=0, column=1, sticky="w",
                                                                         pady=(0, px(4)))
        self.condition_var = tk.StringVar(value="equals")
        ttk.Combobox(fields, textvariable=self.condition_var, style="Dlg.TCombobox", width=1,
                     values=["equals", "not_equals", "contains", "not_contains", "starts_with", "ends_with",
                             "greater_than", "less_than"], state="readonly").grid(
            row=1, column=1, sticky="ew", padx=(0, px(14)))
        self.value_label = ttk.Label(fields, text="Value", style="DlgPanel.TLabel")
        self.value_label.grid(row=0, column=2, sticky="w", pady=(0, px(4)))
        self.filter_value_var = tk.StringVar()
        ttk.Entry(fields, textvariable=self.filter_value_var, style="Dlg.TEntry", font=FONT_MONO_SMALL).grid(
            row=1, column=2, sticky="ew")

        btns = ttk.Frame(cf, style="DlgPanelIn.TFrame")
        btns.grid(row=3, column=0, sticky="ew", pady=(px(14), 0))
        self.case_sensitive_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(btns, text="Case sensitive", variable=self.case_sensitive_var,
                        style="DlgPanel.TCheckbutton").pack(side=tk.LEFT)
        pad = (px(14), px(7))
        self.delete_btn = ttk.Button(btns, text="Delete", style="DlgDanger.TButton", padding=pad,
                                     command=self.delete_filter, state=tk.DISABLED)
        self.delete_btn.pack(side=tk.RIGHT)
        self.update_btn = ttk.Button(btns, text="Update", style="DlgOutline.TButton", padding=pad,
                                     command=self.update_filter, state=tk.DISABLED)
        self.update_btn.pack(side=tk.RIGHT, padx=(0, px(8)))
        self.add_btn = ttk.Button(btns, text="Add as new", style="Dlg.TButton", padding=pad,
                                  command=self.add_filter)
        self.add_btn.pack(side=tk.RIGHT, padx=(0, px(8)))

        dbf = ttk.Frame(d, style="DlgFooter.TFrame", padding=(px(22), px(14)))
        dbf.grid(row=4, column=0, sticky="ew")
        ttk.Button(dbf, text="Save & close", style="DlgAccent.TButton", padding=(px(18), px(8)),
                   command=self.save_and_close).pack(side=tk.RIGHT, padx=(px(8), 0))
        ttk.Button(dbf, text="Cancel", style="Dlg.TButton", padding=(px(16), px(8)),
                   command=self.dialog.destroy).pack(side=tk.RIGHT)

        type_trace = self.filter_type_var.trace_add("write", lambda *_: self._on_type_change())
        d.bind("<Destroy>", lambda e: e.widget is d and self.filter_type_var.trace_remove("write", type_trace),
               add="+")
        self._on_type_change()
        self.filter_tree.bind("<<TreeviewSelect>>", self.on_filter_select)
        self.refresh_filter_list()

    def _resize_columns(self, event):
        """Column widths follow the mockup shares (16/24/18/26/16 %)."""
        for col, share in zip(self.filter_tree["columns"], self._col_share):
            self.filter_tree.column(col, width=max(self._px(60), event.width * share // 100))

    def _on_type_change(self):
        t = self.filter_type_var.get()
        pattern, value = {
            "column": ("Column no. or regex", "Value"),
            "line_contains": ("Column / pattern (not used)", "Value"),
            "regex": ("Regex pattern", "Value (not used)"),
        }.get(t, ("Column no. or regex", "Value"))
        self.pattern_label.configure(text=pattern)
        self.value_label.configure(text=value)

    def _current_config(self):
        cfg = {
            "type": self.filter_type_var.get(),
            "column_pattern": self.column_pattern_var.get(),
            "condition": self.condition_var.get(),
            "value": self.filter_value_var.get(),
            "case_sensitive": self.case_sensitive_var.get(),
        }
        needs_value = cfg["type"] != "regex"
        if not cfg["column_pattern"] and cfg["type"] != "line_contains":
            messagebox.showwarning("Invalid Filter", "Please provide the column number / regex pattern.")
            return None
        if needs_value and not cfg["value"]:
            messagebox.showwarning("Invalid Filter", "Please provide the filter value.")
            return None
        if cfg["type"] == "column" and not cfg["column_pattern"].strip().isdigit():
            messagebox.showwarning("Invalid Filter", "For a column filter, enter the column number (1, 2, 3 ...).")
            return None
        if cfg["type"] == "regex":
            try:
                re.compile(cfg["column_pattern"])
            except re.error as e:
                messagebox.showwarning("Invalid Regex", str(e))
                return None
        return cfg

    def add_filter(self):
        cfg = self._current_config()
        if cfg:
            self.filter_configs.append(cfg)
            self.refresh_filter_list()
            self.clear_inputs()

    def update_filter(self):
        sel = self.filter_tree.selection()
        if not sel:
            messagebox.showwarning("No Selection", "Please select a filter to update.")
            return
        cfg = self._current_config()
        if cfg:
            self.filter_configs[self.filter_tree.index(sel[0])] = cfg
            self.refresh_filter_list()
            self.clear_inputs()

    def delete_filter(self):
        """Delete selected filter"""
        sel = self.filter_tree.selection()
        if not sel:
            messagebox.showwarning("No Selection", "Please select a filter to delete.")
            return
        del self.filter_configs[self.filter_tree.index(sel[0])]
        self.refresh_filter_list()
        self.clear_inputs()

    def on_filter_select(self, event):
        sel = self.filter_tree.selection()
        if sel:
            c = self.filter_configs[self.filter_tree.index(sel[0])]
            self.filter_type_var.set(c["type"])
            self.column_pattern_var.set(c["column_pattern"])
            self.condition_var.set(c["condition"])
            self.filter_value_var.set(c["value"])
            self.case_sensitive_var.set(c["case_sensitive"])
            self.update_btn.configure(state=tk.NORMAL)
            self.delete_btn.configure(state=tk.NORMAL)

    def refresh_filter_list(self):
        self.update_btn.configure(state=tk.DISABLED)
        self.delete_btn.configure(state=tk.DISABLED)
        for item in self.filter_tree.get_children():
            self.filter_tree.delete(item)
        for c in self.filter_configs:
            shown_type = {"column": "Column", "line_contains": "Line contains", "regex": "Regex"}.get(c["type"], c["type"])
            self.filter_tree.insert("", "end", values=(shown_type, c["column_pattern"], c["condition"],
                                                       c["value"], "Yes" if c["case_sensitive"] else "No"))

    def clear_inputs(self):
        """Clear input fields"""
        self.filter_type_var.set("column")
        self.column_pattern_var.set("")
        self.condition_var.set("equals")
        self.filter_value_var.set("")
        self.case_sensitive_var.set(False)

    def save_and_close(self):
        """Save configuration and close dialog"""
        self.main_app.filter_configs = self.filter_configs
        self.dialog.destroy()


# Statistics tab logic (no Tk; runs in a worker thread for large results). Kept after the GUI classes so
# the module-level logic above TextComparisonApp stays byte-identical (tests/test_module_unchanged.py).
STAT_SPECIAL_CHARS = frozenset(r"""!@#$%^&*()_+[]{}|;':",.<>?`~-=/\\""")
STATS_INLINE_PAIRS = 50  # at most this many changed pairs: compute on the main thread (no "Calculating...")


def stat_pair_count(ops):
    """Changed pairs the Statistics tab will analyse (iter_diff_rows without col_delim), capped at MAX_STAT_PAIRS."""
    n = sum(i2 - i1 for tag, i1, i2, j1, j2 in ops if tag == "replace" and i2 - i1 == j2 - j1)
    return min(n, MAX_STAT_PAIRS)


STAT_LONG_LINE = 200  # from this length on the common start/end is trimmed before matching
STAT_MAX_MIDDLE = 2000  # characters compared per side of what is left of a long line
# matching work (old x new characters searched, about 30 ns each); repetitive long lines need far more than others
STAT_PAIR_WORK = 20_000_000  # per long line pair, about 0.6 second
STAT_WORK_LIMIT = 1_000_000_000  # for the whole Statistics tab, about 30 seconds


def stats_run_inline(res):
    """True when the Statistics tab is cheap enough for the main thread: few pairs, short lines."""
    al, bl, col = res["A"].lines, res["B"].lines, res["opts"]["col_delim"]
    pairs = cells = 0
    for tag, i1, i2, j1, j2 in res["ops"]:
        if tag != "replace" or (not col and i2 - i1 != j2 - j1):
            continue
        pairs += min(i2 - i1, j2 - j1)
        cells += (i2 - i1) * (j2 - j1)
        if pairs > STATS_INLINE_PAIRS or (col and cells > STATS_INLINE_PAIRS ** 2):
            return False
        if any(len(s) >= STAT_LONG_LINE for s in islice(al, i1, i2)) or \
                any(len(s) >= STAT_LONG_LINE for s in islice(bl, j1, j2)):
            return False
    return True


def iter_changed_pairs(res, cancel=None):
    """The "Changed" rows of the Differences table, one per line pair. Raises Cancelled once cancel is set
    while a block is being aligned (column detection)."""
    rows = iter_diff_rows(res["A"], res["B"], res["ops"], res["opts"]["col_delim"], res["norm"], cancel)
    return (r for r in rows if r[0] == "Changed")


class _BoundedMatcher(difflib.SequenceMatcher):
    """Checks cancel between the matching steps (one pair of long lines can take over 0.1 second) and stops
    looking for matches once STAT_PAIR_WORK is used up: what is left then counts as changed."""
    cancel = None
    work = 0
    gave_up = False

    def find_longest_match(self, alo, ahi, blo, bhi):
        if self.cancel is not None and self.cancel.is_set():
            raise Cancelled()
        if self.work > STAT_PAIR_WORK:
            self.gave_up = True
            return difflib.Match(alo, blo, 0)
        self.work += (ahi - alo) * (bhi - blo)
        return super().find_longest_match(alo, ahi, blo, bhi)


def char_changes(old, new, cancel=None):
    """(removed characters, added characters, partial, work) of a changed line pair.

    partial: the counts are approximate, as the line was too long (only the first STAT_MAX_MIDDLE characters
    after the common start were compared) or needed too much work. work: matching work done (0 for short lines)."""
    partial = False
    long_line = max(len(old), len(new)) >= STAT_LONG_LINE
    if long_line:
        p = len(os.path.commonprefix((old, new)))
        s = len(os.path.commonprefix((old[p:][::-1], new[p:][::-1])))
        old, new = old[p:len(old) - s], new[p:len(new) - s]
        if not old or not new:
            return old, new, False, 0
        partial = max(len(old), len(new)) > STAT_MAX_MIDDLE
        old, new = old[:STAT_MAX_MIDDLE], new[:STAT_MAX_MIDDLE]
    sm = _BoundedMatcher(None, old, new, autojunk=False)
    sm.cancel = cancel
    ops = [op for op in sm.get_opcodes() if op[0] != "equal"]
    return ("".join(old[i1:i2] for _, i1, i2, _, _ in ops), "".join(new[j1:j2] for _, _, _, j1, j2 in ops),
            partial or sm.gave_up, sm.work if long_line else 0)


def displayed_stats(res, cancel=None):
    """res["stats"] recounted from the rows the Differences table shows.

    With column detection a replaced block is aligned line by line (_align_block), so count_changes, which
    only sees the block sizes, can disagree with the table. Other modes always agree with count_changes."""
    o = res["opts"]
    if not o["col_delim"]:
        return res["stats"]
    n = {"Changed": 0, "Removed": 0, "Added": 0}
    plans = res["align_plans"] = {}  # kept for the Differences table, which would align the blocks again
    for op in res["ops"]:
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        tag, i1, i2, j1, j2 = op
        if tag == "delete":
            n["Removed"] += i2 - i1
        elif tag == "insert":
            n["Added"] += j2 - j1
        elif tag == "replace":
            al, bl = res["A"].lines, res["B"].lines
            plans[op[1:]] = _align_block(al[i1:i2], bl[j1:j2], o["col_delim"], res["norm"], cancel)
            for row in iter_diff_rows(res["A"], res["B"], [op], o["col_delim"], res["norm"], cancel, plans):
                n[row[0]] += 1
    return dict(res["stats"], changed=n["Changed"], removed=n["Removed"], added=n["Added"], total=sum(n.values()))


def compare_with_row_stats(o, cancel, progress=None):
    """compare_files with totals that match the Differences table (used for every compare in the app)."""
    res = compare_files(o, cancel, progress)
    t0 = time.time()
    if progress is not None:
        progress("Counting differences...", 60)
    res["stats"] = displayed_stats(res, cancel)
    res["elapsed"] += time.time() - t0
    return res


def iter_tree_rows(res, cancel=None):
    """Cell texts of the Differences table, row by row. No Tk: safe to run in a worker thread."""
    line = TextComparisonApp._oneline
    for n, (typ, onum, nnum, col, otext, ntext, desc, _a, _b) in enumerate(
            iter_column_diff_rows(res["A"], res["B"], res["ops"], res["opts"]["col_delim"], res["norm"],
                                  cancel=cancel, plans=res.get("align_plans")), 1):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        yield (str(n), typ, "" if onum is None else str(onum), "" if nnum is None else str(nnum),
               _clip(col), line(otext), line(ntext), _clip(desc))


def write_then_replace(path, write, cancel=None):
    """Call write(tmp) on a file next to path, then swap it in: a cancel or an error leaves path untouched."""
    tmp = path + ".tmp"
    try:
        write(tmp)
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        try:
            os.replace(tmp, path)
        except PermissionError:
            raise RuntimeError(f"Cannot write {path}\nIf it is open in another program, close it and try again.")
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def char_statistics_text(res, cancel=None):
    """Text of the Statistics tab for a compare result. No Tk: safe to run in a worker thread.

    Returns None when res is empty or cancel (a threading.Event) is set part way through."""
    if not res:
        return None
    st = res["stats"]
    added = removed = ws = alnum = special = n = partial_lines = work = 0
    try:
        for _, _, _, old, new in iter_changed_pairs(res, cancel):
            if n >= MAX_STAT_PAIRS or work > STAT_WORK_LIMIT:
                break
            if cancel is not None and cancel.is_set():
                return None
            rem, add, partial, pair_work = char_changes(old, new, cancel)
            n += 1
            partial_lines += partial
            work += pair_work
            removed += len(rem)
            added += len(add)
            for c in rem + add:
                if c.isspace():
                    ws += 1
                elif c.isalnum():
                    alnum += 1
                elif c in STAT_SPECIAL_CHARS:
                    special += 1
    except Cancelled:
        return None
    lines = [f"Changed lines: {st['changed']:,}   Removed lines: {st['removed']:,}   Added lines: {st['added']:,}", "",
             f"Characters added: {added:,}", f"Characters removed: {removed:,}",
             f"  - whitespace: {ws:,}", f"  - alphanumeric: {alnum:,}", f"  - special: {special:,}"]
    if st["changed"] > n:
        lines.append(f"\n(analysed the first {n:,} changed lines)")
    if partial_lines:
        lines.append(f"\n(very long changed lines compared only in part: {partial_lines:,}; "
                     "the character counts are approximate)")
    return "\n".join(lines)


# Character changes tab: largest matching work (old x new characters, summed over the pairs shown) done on the
# main thread. Results above it, or with a long line, are computed in a worker when the tab is opened.
CHAR_TAB_INLINE_WORK = 200_000  # about 20-50 ms, 0.1 second for repetitive lines
CHAR_TAB_INLINE_ROWS = 5000  # differing lines to walk through to find the changed pairs
CHAR_TAB_SLICE_SECONDS = 0.03  # inserting a worker result blocks the event loop about this long at a time


def char_tab_run_inline(res):
    """True when the Character changes tab is cheap enough to fill on the main thread."""
    al, bl, col = res["A"].lines, res["B"].lines, res["opts"]["col_delim"]
    pairs = rows = work = 0
    for tag, i1, i2, j1, j2 in res["ops"]:
        if tag == "equal":
            continue
        rows += i2 - i1 + j2 - j1
        if rows > CHAR_TAB_INLINE_ROWS:
            return False
        if tag != "replace" or (not col and i2 - i1 != j2 - j1):
            continue
        old, new = [len(s) for s in al[i1:i2]], [len(s) for s in bl[j1:j2]]
        if not col:
            old, new = old[:MAX_CHAR_TAB - pairs], new[:MAX_CHAR_TAB - pairs]
            pairs += len(old)
        if max(old + new) >= STAT_LONG_LINE:
            return False
        # column mode compares every line with every other to pair them (_align_block), empty ones too
        work += sum(x + 1 for x in old) * sum(y + 1 for y in new) if col else sum(x * y for x, y in zip(old, new))
        if work > CHAR_TAB_INLINE_WORK:
            return False
        if pairs >= MAX_CHAR_TAB:
            break
    return True


def char_change_segments(res, cancel=None):
    """(text, tag) pieces of the Character changes tab. No Tk: safe to run in a worker thread.

    Returns None when cancel (a threading.Event) is set part way through."""
    st = res["stats"]
    segs = [("🔤 CHARACTER-LEVEL ANALYSIS\n" + "=" * 50 + "\n\n", "")]
    try:
        pairs = list(islice(iter_changed_pairs(res, cancel), MAX_CHAR_TAB))
    except Cancelled:
        return None
    if not pairs:
        segs.append(("No modified lines to analyse"
                     + (f" ({st['removed']:,} removed / {st['added']:,} added lines only)." if st["total"] else "."), ""))
    for n, (_, onum, nnum, old, new) in enumerate(pairs, 1):
        if cancel is not None and cancel.is_set():
            return None
        try:
            rem, add, partial, _ = char_changes(old, new, cancel)  # same counting as the Statistics tab
        except Cancelled:
            return None
        ls, rs = char_segments(old[:2000], new[:2000])
        segs.append((f"📍 Change {n}  (old line {onum} → new line {nnum})\n", "line_number"))
        segs.append(("❌ Original: ", ""))
        segs += [(t, "" if g == "removed_line" else g) for t, g in ls]
        segs.append(("\n✅ New:      ", ""))
        segs += [(t, "" if g == "added_line" else g) for t, g in rs]
        note = "  (long line compared only in part: counts are approximate)" if partial else ""
        if max(len(old), len(new)) > 2000:
            note += "  (text above shows the first 2,000 characters)"
        segs.append((f"\n📊 +{len(add)} chars, -{len(rem)} chars{note}\n" + "-" * 40 + "\n\n", ""))
    if st["changed"] > MAX_CHAR_TAB:
        segs.append((f"… first {MAX_CHAR_TAB} of {st['changed']:,} modified lines shown …\n", "hunk_header"))
    return segs


# Side by side tab. The time goes into Tk, not into comparing: inserting and laying out a line grows with the
# square of its number of coloured pieces, and laying out the visible lines cannot be split into slices.
SBS_LINE_PIECES = 40  # coloured pieces kept per long line (STAT_LONG_LINE characters or more)
SBS_PIECE_CHARS = 1000  # longer pieces are split when inserted: scrolling sideways draws whole pieces
SBS_INLINE_WORK = 10_000_000  # matching work done on the main thread, at most about 0.3 second
# line pairs of changed blocks the tab is filled with right after a compare: more make tens of thousands of
# coloured pieces, seconds of inserting even for short lines
SBS_INLINE_PAIRS = 2000


# Unified diff tab: Tk lays out every character of a very long line again on each scroll, so the text widget
# gets at most UNIFIED_LINE_CHARS characters per line. The file and Excel exports keep the full line.
UNIFIED_LINE_CHARS = 1000


def limit_unified_line(text):
    """text = one unified diff line: a prefix character, the content and a newline. Cut long content, say so."""
    body = text[1:-1] if text.endswith("\n") else text[1:]
    if len(body) <= UNIFIED_LINE_CHARS:
        return text
    hidden = len(body) - UNIFIED_LINE_CHARS
    return f"{text[0]}{body[:UNIFIED_LINE_CHARS]} … [+{hidden:,} chars hidden]\n"


def sbs_run_inline(res):
    """True when the Side by side tab is cheap enough to fill on the main thread: short lines only."""
    al, bl = res["A"].lines, res["B"].lines
    if max(map(len, al), default=0) >= STAT_LONG_LINE or max(map(len, bl), default=0) >= STAT_LONG_LINE:
        return False
    work = 0
    for tag, i1, i2, j1, j2 in res["ops"]:
        if tag == "replace":
            # lines of equal length are compared position by position, the others by matching
            work += sum(len(x) * len(y) for x, y in zip(al[i1:i2], bl[j1:j2]) if len(x) != len(y))
            if work > SBS_INLINE_WORK:
                return False
    return True


def sbs_paired_lines(ops):
    """Number of (old, new) line pairs in the changed blocks."""
    return sum(min(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in ops if tag == "replace")


# Preview of the folder window: results with more rows than this are built in a worker even with short lines
PREVIEW_INLINE_ROWS = 2000


def preview_has_many_rows(res):
    """True when the side by side view of res has more than PREVIEW_INLINE_ROWS rows (an equal block that
    build_side_by_side folds counts as its context rows and the "identical lines" row)."""
    ops, ctx = res["ops"], res["opts"]["context"]
    show_all = len(res["A"].lines) + len(res["B"].lines) <= FULL_VIEW_LIMIT
    rows = 0
    for tag, i1, i2, j1, j2 in ops:
        n = max(i2 - i1, j2 - j1)
        rows += min(n, 2 * ctx + 1) if tag == "equal" and not show_all else n
        if rows > PREVIEW_INLINE_ROWS:
            return True
    return False


# Same preview, few rows but many coloured pieces: Tk's time to lay out a line grows with the square of its
# pieces. Sum of those squares above which the worker inserts the result in slices (about 0.5 second at once)
PREVIEW_INLINE_COST = 500_000


def preview_has_many_pieces(L, R):
    """True when the squares of the piece counts of the lines of build_side_by_side's L and R add up to more
    than PREVIEW_INLINE_COST."""
    cost = 0
    for segs in (L, R):
        pieces = 0
        for text, _ in segs:
            pieces += 1
            if text == "\n":
                cost += pieces * pieces
                if cost > PREVIEW_INLINE_COST:
                    return True
                pieces = 0
    return False


# from this many preview_batches (about 100 pieces each) the old preview is deleted in two steps
PREVIEW_HEAVY_BATCHES = 500


def limit_char_pieces(ls, rs):
    """Cut the char_segments of a line pair down to about SBS_LINE_PIECES pieces per side.

    The first ones stay as they are; from there to the last difference all is one changed piece per side, so
    no difference is left without colour. Returns (left, right, True when something was cut)."""
    if max(len(ls), len(rs)) <= SBS_LINE_PIECES:
        return ls, rs, False
    # the equal pieces are the same ones on both sides: cut after one of them, keep the common end
    le = [i for i, (_, g) in enumerate(ls) if g == "removed_line"]
    re_ = [i for i, (_, g) in enumerate(rs) if g == "added_line"]
    keep = SBS_LINE_PIECES // 2 - 1
    li, ri = le[keep - 1] + 1, re_[keep - 1] + 1
    tail = 1 if le[-1] == len(ls) - 1 and re_[-1] == len(rs) - 1 else 0
    out = []
    for segs, start, tag in ((ls, li, "removed_char"), (rs, ri, "added_char")):
        stop = len(segs) - tail
        middle = "".join(t for t, _ in segs[start:stop])
        out.append(segs[:start] + ([(middle, tag)] if middle else []) + segs[stop:])
    return out[0], out[1], True


def limited_lines_note(limited):
    """Message for the lines cut by limit_char_pieces, given their (old, new) line numbers."""
    if not limited:
        return ""
    shown = ", ".join(str(old) if old == new else f"{old}/{new}" for old, new in limited[:5])
    more = ", \u2026" if len(limited) > 5 else ""
    lines = "lines" if len(limited) > 1 else "line"
    return (f"\u26a0 {len(limited):,} long {lines} with many changes (line {shown}{more}): "
            f"only about the first {SBS_LINE_PIECES // 2} changes are coloured one by one, "
            "the rest of the line is coloured as one change.")


def split_long_pieces(segs):
    """Split long texts into pieces Tk can draw one by one. Tk joins neighbours with the same tags, so every
    other piece gets the tag "piece", which has no colours."""
    out = []
    for text, tag in segs:
        if len(text) <= SBS_PIECE_CHARS:
            out.append((text, tag))
            continue
        for n, i in enumerate(range(0, len(text), SBS_PIECE_CHARS)):
            out.append((text[i:i + SBS_PIECE_CHARS], (tag, "piece") if n % 2 and tag else "piece" if n % 2 else tag))
    return out


def preview_batches(parts, size=100):
    """Cut the four piece lists of FolderResultDialog._preview_segments into batches of whole rows, about size
    pieces each: line numbers and text then stay side by side while they are inserted."""
    sources = [iter(p) for p in parts]
    batches, batch = [], ([], [], [], [])
    for _ in range(sum(text == "\n" for text, _ in parts[2])):  # rows, counted in the line number column
        for source, out in zip(sources, batch):
            for piece in source:
                out.append(piece)
                if piece[0] == "\n":
                    break
        if max(map(len, batch)) >= size:
            batches.append(batch)
            batch = ([], [], [], [])
    return batches + [batch] if batch[2] else batches


def folder_preview_worker(res, gen, cancel, out):
    """Preview of the folder window for long lines, many rows or many pieces: puts (gen, batches, blocks, limited) in the
    queue out, nothing once cancel is set. No Tk: runs in a worker thread."""
    limited = []
    try:
        L, R, blocks = TextComparisonApp.build_side_by_side(res, True, cancel, limited)
        lc, rc, lg, rg = FolderResultDialog._preview_segments(L, R)
        batches = preview_batches((split_long_pieces(lc), split_long_pieces(rc), lg, rg))
    except Cancelled:
        return
    except Exception as e:
        traceback.print_exc()
        batches, blocks, limited = [([(f"Preview failed: {e}", "")], [], [], [])], [], []
    if not cancel.is_set():
        out.put((gen, batches, blocks, limited))


def main():
    root = tk.Tk()
    TextComparisonApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()