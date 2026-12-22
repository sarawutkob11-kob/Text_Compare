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
def _align_block(al, bl, delim, norm):
    na, nb = len(al), len(bl)
    if na * nb > ALIGN_MAX_CELLS:
        return None
    fix = (lambda s: norm(s)) if norm else (lambda s: s)
    sa = [[fix(c) for c in x.split(delim)] for x in al]
    sb = [[fix(c) for c in x.split(delim)] for x in bl]

    def sim(x, y):
        n = max(len(x), len(y))
        return sum(1 for p, q in zip(x, y) if p == q) / n if n else 0.0

    best = [[0.0] * (nb + 1) for _ in range(na + 1)]
    pair = [[None] * (nb + 1) for _ in range(na + 1)]
    for i in range(na - 1, -1, -1):
        for j in range(nb - 1, -1, -1):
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


def iter_diff_rows(A, B, ops, col_delim=None, norm=None):
    al, bl, an, bn = A.lines, B.lines, A.nums, B.nums
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            continue
        if tag == "replace" and col_delim:
            plan = _align_block(al[i1:i2], bl[j1:j2], col_delim, norm)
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
def iter_column_diff_rows(A, B, ops, col_delim=None, norm=None, with_segs=False):
    headers = _header_pair(A, B, col_delim)
    kmaps = (_key_map(headers[0]), _key_map(headers[1])) if headers else ({}, {})
    for typ, onum, nnum, old, new in iter_diff_rows(A, B, ops, col_delim, norm):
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
FONT_FAMILY_MONO = "Consolas"
FONT_UI = (FONT_FAMILY_UI, 10)
FONT_UI_BOLD = (FONT_FAMILY_UI, 10, "bold")
FONT_UI_SMALL = (FONT_FAMILY_UI, 9)
FONT_SECTION = (FONT_FAMILY_UI, 8, "bold")
FONT_TITLE = (FONT_FAMILY_UI, 12, "bold")
FONT_DIALOG_TITLE = (FONT_FAMILY_UI, 14, "bold")
FONT_MONO = (FONT_FAMILY_MONO, 10)
FONT_MONO_BOLD = (FONT_FAMILY_MONO, 10, "bold")
FONT_MONO_LARGE = (FONT_FAMILY_MONO, 11)

COLOR_BG = "#F4F5F7"
COLOR_SURFACE = "#FFFFFF"
COLOR_BORDER = "#D9DDE3"
COLOR_TEXT = "#1F2328"
COLOR_MUTED = "#4B5563"
COLOR_DISABLED = "#9CA3AF"
COLOR_ACCENT = "#1D4ED8"
COLOR_ACCENT_DARK = "#1E3A8A"
COLOR_ACCENT_SOFT = "#DBEAFE"
COLOR_ACCENT_DISABLED = "#93A8D8"
COLOR_CHANGED_BG, COLOR_CHANGED_FG = "#FEF6E4", "#92400E"
COLOR_REMOVED_BG, COLOR_REMOVED_FG = "#FCE8E8", "#B42318"
COLOR_ADDED_BG, COLOR_ADDED_FG = "#E6F6EA", "#166534"
COLOR_WARN_FG = "#B42318"
COLOR_ENC_SAME = ("#D4EDDA", "#155724")
COLOR_ENC_DIFF = ("#FFF3CD", "#856404")
PAD = 8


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
    """Apply the shared ttk theme/fonts to root (touches Tk)."""
    style = ttk.Style(root)
    style.theme_use("clam")
    for name in ("TkDefaultFont", "TkTextFont", "TkHeadingFont", "TkMenuFont"):
        tkfont.nametofont(name, root=root).configure(family=FONT_FAMILY_UI, size=10)
    tkfont.nametofont("TkFixedFont", root=root).configure(family=FONT_FAMILY_MONO, size=10)
    root.configure(background=COLOR_BG)

    style.configure("TFrame", background=COLOR_BG)
    style.configure("Card.TFrame", background=COLOR_SURFACE)
    for s in ("TLabel", "TCheckbutton", "TRadiobutton", "TLabelframe", "TLabelframe.Label"):
        style.configure(s, background=COLOR_BG, foreground=COLOR_TEXT)
    for s in ("Card.TLabel", "Card.TCheckbutton", "Card.TRadiobutton"):
        style.configure(s, background=COLOR_SURFACE, foreground=COLOR_TEXT)

    style.configure("Accent.TButton", background=COLOR_ACCENT, foreground="#FFFFFF",
                    font=FONT_UI_BOLD, borderwidth=0, padding=(12, 5))
    style.map("Accent.TButton",
              background=[("disabled", COLOR_ACCENT_DISABLED), ("active", COLOR_ACCENT_DARK)],
              foreground=[("disabled", "#FFFFFF")])
    style.configure("Mode.Toolbutton", background=COLOR_SURFACE, foreground=COLOR_TEXT, padding=(10, 4))
    style.map("Mode.Toolbutton",
              background=[("selected", COLOR_ACCENT), ("active", COLOR_ACCENT_SOFT)],
              foreground=[("selected", "#FFFFFF")])

    style.configure("Section.TLabel", font=FONT_SECTION, foreground=COLOR_MUTED)
    style.configure("Muted.TLabel", font=FONT_UI_SMALL, foreground=COLOR_MUTED)
    style.configure("Title.TLabel", font=FONT_TITLE)
    style.configure("Warn.TLabel", foreground=COLOR_WARN_FG)
    style.configure("Changed.TLabel", foreground=COLOR_CHANGED_FG, font=FONT_UI_BOLD)
    style.configure("Removed.TLabel", foreground=COLOR_REMOVED_FG, font=FONT_UI_BOLD)
    style.configure("Added.TLabel", foreground=COLOR_ADDED_FG, font=FONT_UI_BOLD)

    rowheight = tkfont.Font(root=root, font=FONT_UI).metrics("linespace") + 6
    style.configure("Treeview", rowheight=rowheight, font=FONT_UI)
    style.configure("Treeview.Heading", font=FONT_UI_BOLD)
    return style


class TextComparisonApp:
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

        self._create_ui()
        # Add proper window close protocol
        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)
        self._after_id = self.root.after(100, self._poll_queue)

    def _on_closing(self):
        self._cancel.set()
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

    def _create_ui(self):
        canvas = tk.Canvas(self.root)
        scrollbar = ttk.Scrollbar(self.root, orient="vertical", command=canvas.yview)
        self.scrollable_frame = ttk.Frame(canvas)
        self.scrollable_frame.bind("<Configure>", lambda e: self._update_scroll_region())
        self.canvas_window = canvas.create_window((0, 0), window=self.scrollable_frame, anchor="n")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.bind("<Configure>", self._on_canvas_configure)
        # Pack the canvas and scrollbar
        canvas.pack(side="left", fill="both", expand=True, padx=10, pady=10)
        scrollbar.pack(side="right", fill="y")
        # Store canvas reference
        self.canvas = canvas

        # Bind mousewheel to canvas for scrolling
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", _on_mousewheel))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))

        # Use scrollable_frame as the main_frame for all UI elements
        main_frame = self.scrollable_frame
        # File selection section
        self._create_file_selection(main_frame)
        # Options section
        self._create_options_section(main_frame)
        # Action buttons
        self._create_action_buttons(main_frame)
        # Results section
        self._create_results_section(main_frame)
        # Add encoding info display section
        self._create_encoding_info_section(main_frame)
        # Status bar
        self._create_status_bar(main_frame)

    def _on_canvas_configure(self, event):
        # natural width, centered, but never wider than the window (wide children scroll inside themselves)
        width = min(self.scrollable_frame.winfo_reqwidth(), event.width)
        self.canvas.itemconfigure(self.canvas_window, width=width)
        self.canvas.coords(self.canvas_window, event.width // 2, 0)
        # Update the scroll region
        self._update_scroll_region()

    def _update_scroll_region(self):
        """Update the scroll region of the canvas"""
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _create_file_selection(self, parent):
        file_frame = ttk.LabelFrame(parent, text="File Selection", padding="10")
        file_frame.pack(fill=tk.X, pady=(0, 10))

        # File extension selection
        ext_frame = ttk.Frame(file_frame)
        ext_frame.pack(fill=tk.X, pady=(0, 10))
        ttk.Label(ext_frame, text="File Extension:").pack(side=tk.LEFT, padx=(0, 5))
        ttk.Combobox(
            ext_frame, textvariable=self.file_extension,
            values=[".*", ".txt", ".log", ".csv", ".json", ".xml", ".html", ".py", ".js", ".css", ".md", ".ini", ".cfg"],
            width=10, state="normal",
        ).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Label(ext_frame, text="(Use .* for all files)").pack(side=tk.LEFT)
        ttk.Checkbutton(ext_frame, text="📁 Compare folders (files with the same name)",
                        variable=self.folder_mode, command=self._on_folder_mode_toggle).pack(side=tk.LEFT, padx=(30, 0))
        self._ext_frame = ext_frame
        ttk.Button(ext_frame, text="📅 Select one folder (same file, different date)",
                   command=self._pick_single_folder).pack(side=tk.LEFT, padx=(15, 0))

        self.scope_frame = ttk.Frame(file_frame)
        ttk.Radiobutton(self.scope_frame, text="Two folders (same file name in both)", variable=self.folder_scope,
                        value="two", command=self._update_folder_layout).pack(side=tk.LEFT, padx=(0, 15))
        ttk.Radiobutton(self.scope_frame, text="One folder (same file name, different date)",
                        variable=self.folder_scope, value="one",
                        command=self._update_folder_layout).pack(side=tk.LEFT)

        # Original file selection
        old_frame = ttk.Frame(file_frame)
        old_frame.pack(fill=tk.X, pady=5)
        self.old_label = ttk.Label(old_frame, text="Original File:")
        self.old_label.pack(side=tk.LEFT, padx=(0, 5))
        ttk.Entry(old_frame, textvariable=self.old_file_path, width=60).pack(side=tk.LEFT, padx=(0, 5), fill=tk.X, expand=True)
        ttk.Button(old_frame, text="Browse...", command=lambda: self._browse(self.old_file_path, "Select Original File")).pack(side=tk.LEFT)

        # New file selection
        new_frame = ttk.Frame(file_frame)
        new_frame.pack(fill=tk.X, pady=5)
        self.new_label = ttk.Label(new_frame, text="New File:")
        self.new_label.pack(side=tk.LEFT, padx=(0, 5))
        ttk.Entry(new_frame, textvariable=self.new_file_path, width=60).pack(side=tk.LEFT, padx=(0, 5), fill=tk.X, expand=True)
        ttk.Button(new_frame, text="Browse...", command=lambda: self._browse(self.new_file_path, "Select New File")).pack(side=tk.LEFT)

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
        folder = self.folder_mode.get()
        single = self._single_folder()
        old_row, new_row = self.old_label.master, self.new_label.master
        if folder:
            self.scope_frame.pack(fill=tk.X, pady=(0, 5), after=self._ext_frame)
        else:
            self.scope_frame.pack_forget()
        self.old_label.config(text=("Folder:" if single else "Original Folder:") if folder else "Original File:")
        self.new_label.config(text="New Folder:" if folder else "New File:")
        if single:
            new_row.pack_forget()
        else:
            new_row.pack(fill=tk.X, pady=5, after=old_row)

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

    def _create_options_section(self, parent):
        options_frame = ttk.LabelFrame(parent, text="Comparison Options", padding="10")
        options_frame.pack(fill=tk.X, pady=(0, 10))

        # Comparison options (existing)
        comp_frame = ttk.Frame(options_frame)
        comp_frame.pack(fill=tk.X, pady=(0, 5))
        ttk.Checkbutton(comp_frame, text="Ignore whitespace", variable=self.ignore_whitespace).pack(side=tk.LEFT, padx=(0, 15))
        ttk.Checkbutton(comp_frame, text="Ignore case", variable=self.ignore_case).pack(side=tk.LEFT, padx=(0, 15))
        ttk.Checkbutton(comp_frame, text="Show line numbers", variable=self.show_line_numbers).pack(side=tk.LEFT, padx=(0, 15))

        # Context lines and save options (existing)
        context_frame = ttk.Frame(options_frame)
        context_frame.pack(fill=tk.X, pady=5)
        ttk.Label(context_frame, text="Context lines:").pack(side=tk.LEFT, padx=(0, 5))
        ttk.Spinbox(context_frame, from_=0, to=10, textvariable=self.context_lines, width=5).pack(side=tk.LEFT, padx=(0, 15))
        ttk.Checkbutton(context_frame, text="Save diff to file", variable=self.save_diff).pack(side=tk.LEFT, padx=(0, 15))
        ttk.Label(context_frame, text="Diff format:").pack(side=tk.LEFT, padx=(0, 5))
        ttk.Combobox(context_frame, textvariable=self.diff_format, values=["unified", "context", "html"],
                     width=10, state="readonly").pack(side=tk.LEFT)

        list_frame = ttk.Frame(options_frame)
        list_frame.pack(fill=tk.X, pady=5)
        ttk.Checkbutton(list_frame, text="📋 Detect changed columns in difference list / Excel, delimiter:",
                        variable=self.detect_columns).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Combobox(list_frame, textvariable=self.column_delimiter,
                     values=[",", ";", "\t", "|", " ", ":", "~"], width=5, state="normal").pack(side=tk.LEFT)

        # Create horizontal container for sorting and filtering
        processing_container = ttk.Frame(options_frame)
        processing_container.pack(fill=tk.X, pady=(10, 0))

        # Sorting options section (LEFT SIDE)
        sorting_frame = ttk.LabelFrame(processing_container, text="📊 Sorting Options (Pre-process)", padding="5")
        sorting_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))
        ttk.Checkbutton(sorting_frame, text="🔢 Enable sorting before comparison",
                        variable=self.enable_sorting, command=self._on_sorting_toggle).pack(anchor=tk.W, pady=(0, 5))

        # Sorting options (initially disabled)
        self.sort_options_frame = ttk.Frame(sorting_frame)
        self.sort_options_frame.pack(fill=tk.X, pady=(5, 0))

        # Sort mode selection
        sort_mode_frame = ttk.Frame(self.sort_options_frame)
        sort_mode_frame.pack(fill=tk.X, pady=(0, 5))
        ttk.Label(sort_mode_frame, text="Sort by:", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=(0, 10))
        for text, val in (("📄 Line", "line"), ("🔢 Number", "number"), ("🔤 Alpha", "alphabetical"), ("📋 Column", "column")):
            ttk.Radiobutton(sort_mode_frame, text=text, variable=self.sort_mode, value=val).pack(side=tk.LEFT, padx=(0, 5))

        # Sort details
        sort_detail_frame = ttk.Frame(self.sort_options_frame)
        sort_detail_frame.pack(fill=tk.X, pady=(5, 0))
        ttk.Label(sort_detail_frame, text="Order:", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Radiobutton(sort_detail_frame, text="⬆️ Asc", variable=self.sort_order, value="asc").pack(side=tk.LEFT, padx=(0, 5))
        ttk.Radiobutton(sort_detail_frame, text="⬇️ Desc", variable=self.sort_order, value="desc").pack(side=tk.LEFT, padx=(0, 10))
        ttk.Label(sort_detail_frame, text="Col:", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=(0, 2))
        ttk.Spinbox(sort_detail_frame, from_=1, to=50, textvariable=self.sort_column, width=4).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Label(sort_detail_frame, text="Del:", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=(0, 2))
        ttk.Combobox(sort_detail_frame, textvariable=self.sort_delimiter, values=[",", ";", "\t", "|", " "],
                     width=4, state="normal").pack(side=tk.LEFT)

        # NEW: Filtering options section (RIGHT SIDE)
        filtering_frame = ttk.LabelFrame(processing_container, text="🔍 Filtering Options (Pre-process)", padding="5")
        filtering_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5, 0))
        ttk.Checkbutton(filtering_frame, text="🎯 Enable filtering before comparison",
                        variable=self.enable_filtering, command=self._on_filtering_toggle).pack(anchor=tk.W, pady=(0, 5))

        # Filtering options (initially disabled)
        self.filter_options_frame = ttk.Frame(filtering_frame)
        self.filter_options_frame.pack(fill=tk.X, pady=(5, 0))

        # Filter mode selection
        filter_mode_frame = ttk.Frame(self.filter_options_frame)
        filter_mode_frame.pack(fill=tk.X, pady=(0, 5))
        ttk.Label(filter_mode_frame, text="Filter by:", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=(0, 5))
        for text, val in (("📋 Column", "column"), ("📄 Contains", "line_contains"), ("🔗 Regex", "regex")):
            ttk.Radiobutton(filter_mode_frame, text=text, variable=self.filter_mode, value=val).pack(side=tk.LEFT, padx=(0, 5))

        # Filter configuration frame
        filter_config_frame = ttk.Frame(self.filter_options_frame)
        filter_config_frame.pack(fill=tk.X, pady=(5, 0))

        # Multiple filters option
        multi_filter_frame = ttk.Frame(filter_config_frame)
        multi_filter_frame.pack(fill=tk.X, pady=(0, 3))
        ttk.Checkbutton(multi_filter_frame, text="🔀 Multiple filters",
                        variable=self.enable_multiple_filters).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Label(multi_filter_frame, text="Match:", font=("Arial", 8, "bold")).pack(side=tk.LEFT, padx=(0, 2))
        ttk.Radiobutton(multi_filter_frame, text="All", variable=self.filter_match_mode, value="all").pack(side=tk.LEFT, padx=(0, 3))
        ttk.Radiobutton(multi_filter_frame, text="Any", variable=self.filter_match_mode, value="any").pack(side=tk.LEFT)

        # Delimiter for column filtering
        delimiter_frame = ttk.Frame(filter_config_frame)
        delimiter_frame.pack(fill=tk.X, pady=(0, 3))
        ttk.Label(delimiter_frame, text="Delimiter:", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Combobox(delimiter_frame, textvariable=self.filter_delimiter,
                     values=[",", ";", "\t", "|", " ", ":", "~"], width=8, state="normal").pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(delimiter_frame, text="⚙️ Configure Filters", command=self._show_filter_config_dialog).pack(side=tk.LEFT)

        self._set_enabled(self.sort_options_frame, False)
        self._set_enabled(self.filter_options_frame, False)

        # Encoding options section
        encoding_frame = ttk.LabelFrame(options_frame, text="File Encoding Options", padding="5")
        encoding_frame.pack(fill=tk.X, pady=(10, 0))
        # Encoding mode selection
        mode_frame = ttk.Frame(encoding_frame)
        mode_frame.pack(fill=tk.X, pady=(0, 5))
        ttk.Label(mode_frame, text="Encoding Mode:", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=(0, 10))
        for text, val in (("🔍 Auto-detect", "auto"), ("📝 Same for both files", "same"), ("⚙️ Separate encodings", "separate")):
            ttk.Radiobutton(mode_frame, text=text, variable=self.encoding_mode, value=val,
                            command=self._create_encoding_widgets).pack(side=tk.LEFT, padx=(0, 10))
        # Encoding selection widgets
        self.encoding_widgets_frame = ttk.Frame(encoding_frame)
        self.encoding_widgets_frame.pack(fill=tk.X, pady=(5, 0))
        self._create_encoding_widgets()

    def _set_enabled(self, container, enabled):
        for w in container.winfo_children():
            if isinstance(w, (ttk.Frame, ttk.LabelFrame)):
                self._set_enabled(w, enabled)
            elif isinstance(w, ttk.Label):
                w.configure(foreground="#000000" if enabled else "#999999")
            elif isinstance(w, (ttk.Radiobutton, ttk.Checkbutton, ttk.Button, ttk.Spinbox, ttk.Combobox)):
                w.state(["!disabled"] if enabled else ["disabled"])

    def _on_sorting_toggle(self):
        self._set_enabled(self.sort_options_frame, self.enable_sorting.get())

    def _on_filtering_toggle(self):
        self._set_enabled(self.filter_options_frame, self.enable_filtering.get())

    def _create_encoding_widgets(self):
        for w in self.encoding_widgets_frame.winfo_children():
            w.destroy()
        options = ["utf-8", "utf-8-sig", "cp874", "tis-620", "latin-1", "cp1252", "iso-8859-1",
                   "ascii", "utf-16", "utf-32", "cp437", "cp850", "iso-8859-15"]
        mode = self.encoding_mode.get()
        if mode == "auto":
            ttk.Label(self.encoding_widgets_frame,
                      text="ℹ️ Encoding is detected automatically (utf-8 / utf-8-sig, cp874 (Thai), cp1252, latin-1, UTF-16/32 by BOM)",
                      foreground="#666666").pack(anchor=tk.W)
        elif mode == "same":
            f = ttk.Frame(self.encoding_widgets_frame)
            f.pack(fill=tk.X)
            ttk.Label(f, text="📄 Encoding for both files:", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=(0, 5))
            ttk.Combobox(f, textvariable=self.both_files_encoding, values=options, width=15, state="normal").pack(side=tk.LEFT)
        else:
            for label, var in (("📄 Original file encoding:", self.old_file_encoding),
                               ("📄 New file encoding:", self.new_file_encoding)):
                f = ttk.Frame(self.encoding_widgets_frame)
                f.pack(fill=tk.X, pady=(0, 3))
                ttk.Label(f, text=label, font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=(0, 5))
                ttk.Combobox(f, textvariable=var, values=options, width=15, state="normal").pack(side=tk.LEFT)

    def _show_filter_config_dialog(self):
        """Show filter configuration dialog"""
        dialog = FilterConfigDialog(self.root, self)
        self.root.wait_window(dialog.dialog)

    def _create_action_buttons(self, parent):
        button_frame = ttk.Frame(parent)
        button_frame.pack(fill=tk.X, pady=(0, 10))
        left = ttk.Frame(button_frame)
        left.pack(side=tk.LEFT)

        self.compare_btn = ttk.Button(left, text="🔍 Compare Files", command=self._start_comparison)
        self.compare_btn.pack(side=tk.LEFT, padx=(0, 10))
        self.cancel_btn = ttk.Button(left, text="⏹ Cancel", command=self._cancel_task, state="disabled")
        self.cancel_btn.pack(side=tk.LEFT, padx=(0, 10))
        self.export_btn = ttk.Button(left, text="📤 Export Differences to Excel",
                                     command=self._export_excel, state="disabled")
        self.export_btn.pack(side=tk.LEFT, padx=(0, 10))
        self.folder_btn = ttk.Button(left, text="📂 Folder Results", command=self._show_folder_results,
                                    state="disabled")
        self.folder_btn.pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(left, text="🗑️ Clear Results", command=self._clear_results).pack(side=tk.LEFT, padx=(0, 10))

        ttk.Separator(parent, orient="horizontal").pack(fill=tk.X, pady=(0, 10))

    def _create_results_section(self, parent):
        results_frame = ttk.LabelFrame(parent, text="Comparison Results", padding="10")
        results_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        # Create notebook for different views
        self.notebook = ttk.Notebook(results_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        # Summary tab
        summary_frame = ttk.Frame(self.notebook)
        self.notebook.add(summary_frame, text="📊 Summary")
        self.summary_text = tk.Text(summary_frame, height=14, wrap=tk.WORD)
        s = ttk.Scrollbar(summary_frame, orient=tk.VERTICAL, command=self.summary_text.yview)
        self.summary_text.configure(yscrollcommand=s.set)
        self.summary_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        s.pack(side=tk.RIGHT, fill=tk.Y)

        diff_frame = ttk.Frame(self.notebook)
        self.notebook.add(diff_frame, text="📋 Differences")
        tb = ttk.Frame(diff_frame)
        tb.pack(fill=tk.X, pady=(0, 5))
        ttk.Button(tb, text="📤 Export to Excel", command=self._export_excel).pack(side=tk.LEFT, padx=(0, 10))
        self.diff_count_var = tk.StringVar(value="")
        ttk.Label(tb, textvariable=self.diff_count_var).pack(side=tk.LEFT)
        self.header_note_var = tk.StringVar(value="")
        ttk.Label(tb, textvariable=self.header_note_var, foreground="#C00000").pack(side=tk.LEFT, padx=(15, 0))

        tree_frame = ttk.Frame(diff_frame)
        tree_frame.pack(fill=tk.BOTH, expand=True)
        cols = ("no", "type", "old_line", "new_line", "col", "old", "new", "desc")
        self.diff_tree = ttk.Treeview(tree_frame, columns=cols, show="headings", height=16)
        for c, title, w in (("no", "#", 60), ("type", "Type", 70), ("old_line", "Old line", 70),
                            ("new_line", "New line", 70), ("col", "Column", 150), ("old", "Old value", 280),
                            ("new", "New value", 280), ("desc", "Description", 520)):
            self.diff_tree.heading(c, text=title)
            self.diff_tree.column(c, width=w, minwidth=50, stretch=False)
        self.diff_tree.tag_configure("Added", background="#E6FFE6")
        self.diff_tree.tag_configure("Removed", background="#FFE6E6")
        self.diff_tree.tag_configure("Changed", background="#FEF9E7")
        ty = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.diff_tree.yview)
        tx = ttk.Scrollbar(tree_frame, orient=tk.HORIZONTAL, command=self.diff_tree.xview)
        self.diff_tree.configure(yscrollcommand=ty.set, xscrollcommand=tx.set)
        self.diff_tree.grid(row=0, column=0, sticky="nsew")
        ty.grid(row=0, column=1, sticky="ns")
        tx.grid(row=1, column=0, sticky="ew")
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

        # Unified diff tab with character-level highlighting
        unified_frame = ttk.Frame(self.notebook)
        self.notebook.add(unified_frame, text="📝 Unified Diff")
        ut = ttk.Frame(unified_frame)
        ut.pack(fill=tk.X, pady=(0, 5))
        ttk.Button(ut, text="📋 Copy to Clipboard", command=self._copy_unified_diff).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(ut, text="🔍 Find", command=self._show_find_dialog).pack(side=tk.LEFT)
        utf = ttk.Frame(unified_frame)
        utf.pack(fill=tk.BOTH, expand=True)
        self.unified_text = tk.Text(utf, font=("Consolas", 10), wrap=tk.NONE, background="#FAFAFA")
        uy = ttk.Scrollbar(utf, orient=tk.VERTICAL, command=self.unified_text.yview)
        ux = ttk.Scrollbar(utf, orient=tk.HORIZONTAL, command=self.unified_text.xview)
        self.unified_text.configure(yscrollcommand=uy.set, xscrollcommand=ux.set)
        self.unified_text.grid(row=0, column=0, sticky="nsew")
        uy.grid(row=0, column=1, sticky="ns")
        ux.grid(row=1, column=0, sticky="ew")
        utf.grid_rowconfigure(0, weight=1)
        utf.grid_columnconfigure(0, weight=1)

        sbs_frame = ttk.Frame(self.notebook)
        self.notebook.add(sbs_frame, text="🔄 Side by Side")
        sbt = ttk.Frame(sbs_frame)
        sbt.pack(fill=tk.X, pady=(0, 5))
        ttk.Button(sbt, text="⏭️ Next Difference", command=self._goto_next_diff).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Button(sbt, text="⏮️ Previous Difference", command=self._goto_prev_diff).pack(side=tk.LEFT)
        content = ttk.Frame(sbs_frame)
        content.pack(fill=tk.BOTH, expand=True)

        left_frame = ttk.LabelFrame(content, text="📄 Original File")
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 2))
        self.left_text = tk.Text(left_frame, font=("Consolas", 10), wrap=tk.NONE, background="#FFFFFF")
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

        right_frame = ttk.LabelFrame(content, text="📄 New File")
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(2, 0))
        self.right_text = tk.Text(right_frame, font=("Consolas", 10), wrap=tk.NONE, background="#FFFFFF")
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

        char_frame = ttk.Frame(self.notebook)
        self.notebook.add(char_frame, text="🔤 Character Changes")
        ct = ttk.Frame(char_frame)
        ct.pack(fill=tk.X, pady=(0, 5))
        ttk.Label(ct, text="Character-level analysis of modified lines:").pack(side=tk.LEFT)
        ttk.Button(ct, text="📊 Statistics", command=self._show_char_statistics).pack(side=tk.RIGHT)
        self.char_diff_text = tk.Text(char_frame, font=("Consolas", 11), wrap=tk.WORD, background="#FEFEFE")
        cs = ttk.Scrollbar(char_frame, orient=tk.VERTICAL, command=self.char_diff_text.yview)
        self.char_diff_text.configure(yscrollcommand=cs.set)
        self.char_diff_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        cs.pack(side=tk.RIGHT, fill=tk.Y)

        self._configure_text_tags()

    @staticmethod
    def configure_diff_tags(tw):
        tw.tag_configure("added_line", background="#D9F5DC", foreground="#000000")
        tw.tag_configure("removed_line", background="#FADBDD", foreground="#000000")
        tw.tag_configure("filler_line", background="#ECECEC", foreground="#000000")
        tw.tag_configure("added_char", background="#57D26B", foreground="#000000")
        tw.tag_configure("removed_char", background="#FF8C96", foreground="#000000")
        tw.tag_configure("line_number", foreground="#8C8C8C")
        tw.tag_configure("file_header", background="#F0F0F0", foreground="#1890FF", font=("Consolas", 10, "bold"))
        tw.tag_configure("hunk_header", background="#E6F7FF", foreground="#1890FF", font=("Consolas", 10, "bold"))
        tw.tag_configure("current_diff", background="#FFD700", foreground="#8B4513")
        # keep the character-level highlights visible on top of the current-block highlight
        tw.tag_lower("current_diff", "added_char")
        tw.tag_configure("search_match", background="#FFFF00", foreground="#000000")

    def _configure_text_tags(self):
        for tw in (self.unified_text, self.left_text, self.right_text, self.char_diff_text):
            self.configure_diff_tags(tw)
        self.unified_text.tag_raise("search_match")

    def _create_encoding_info_section(self, parent):
        self.encoding_info_frame = ttk.LabelFrame(parent, text="File Encoding Information", padding="5")
        self.encoding_info_text = tk.Text(self.encoding_info_frame, height=4, wrap=tk.WORD, background="#F8F9FA",
                                          foreground="#495057", font=("Arial", 9), state=tk.DISABLED)
        self.encoding_info_text.pack(fill=tk.X, pady=5)

    def _create_status_bar(self, parent):
        self.status_var = tk.StringVar(value="Ready")
        status_frame = ttk.Frame(parent)
        status_frame.pack(fill=tk.X)
        self._status_frame = status_frame
        ttk.Label(status_frame, text="Status:").pack(side=tk.LEFT)
        ttk.Label(status_frame, textvariable=self.status_var).pack(side=tk.LEFT, padx=(5, 0))
        # Progress bar
        self.progress_var = tk.DoubleVar()
        ttk.Progressbar(status_frame, orient=tk.HORIZONTAL, length=200, mode="determinate",
                        variable=self.progress_var).pack(side=tk.RIGHT, padx=(10, 0))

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
        self.compare_btn.state(["disabled"] if busy else ["!disabled"])
        self.cancel_btn.state(["!disabled"] if busy else ["disabled"])
        has_diff = bool(self.result and self.result["stats"]["total"] > 0)
        self.export_btn.state(["!disabled"] if (has_diff and not busy) else ["disabled"])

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
        try:
            while True:
                msg = self._q.get_nowait()
                kind = msg[0]
                if kind == "progress":
                    self._status(msg[1], msg[2])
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
        except queue.Empty:
            pass
        except tk.TclError:
            return
        self._after_id = self.root.after(100, self._poll_queue)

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

        self._run_bg("Comparison", lambda progress, cancel: compare_files(o, cancel, progress),
                     self._on_compare_done)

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
                    r = compare_files(dict(o, old_path=os.path.join(old_dir, a),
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

        self._run_bg("Folder comparison", work, self._on_folder_done)

    def _on_folder_done(self, fres):
        self.folder_result = fres
        self.folder_btn.state(["!disabled"])
        self._status(f"Folder comparison complete: {fres['compared']} files ({fres['elapsed']:.1f}s)", 100)
        self._show_folder_results()

    def _show_folder_results(self):
        if self.folder_result:
            FolderResultDialog(self, self.folder_result)

    def _show_in_main(self, res):
        self.result = res
        self._render_results(res)
        self._set_busy(False)
        self._status(f"Showing {os.path.basename(res['opts']['old_path'])}", 100)

    def _on_compare_done(self, res):
        self.result = res
        if res["opts"]["col_delim"] and res["opts"]["col_delim"] != resolve_delim(self.column_delimiter.get()):
            self.column_delimiter.set(res["opts"]["col_delim"])
        self._status("Rendering results...", 70)
        self.root.update_idletasks()
        self._render_results(res)
        self._set_busy(False)
        self._status(f"Comparison complete ({res['elapsed']:.1f}s + display)", 100)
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
        self._update_character_diff_tab(res)
        self._update_encoding_info_display(res)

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
            L += ["⚠ " + res["header_note"], ""]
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
        self.encoding_info_frame.pack(fill=tk.X, pady=(0, 10), before=self._status_frame)
        self.encoding_info_text.config(state=tk.NORMAL)
        self.encoding_info_text.delete("1.0", tk.END)
        self.encoding_info_text.insert("1.0", info)
        if A.encoding == B.encoding:
            # Same encoding - green background
            self.encoding_info_text.config(background="#D4EDDA", foreground="#155724")
        else:
            # Different encodings - yellow background
            self.encoding_info_text.config(background="#FFF3CD", foreground="#856404")
        self.encoding_info_text.config(state=tk.DISABLED)

    @staticmethod
    def _oneline(s, n=300):
        return s.replace("\t", "    ")[:n]

    def _fill_diff_tree(self, res):
        tree = self.diff_tree
        kids = tree.get_children()
        if kids:
            tree.delete(*kids)
        st, o = res["stats"], res["opts"]
        shown = 0
        truncated = False
        for n, (typ, onum, nnum, col, otext, ntext, desc, _a, _b) in enumerate(
                iter_column_diff_rows(res["A"], res["B"], res["ops"], o["col_delim"], res["norm"]), 1):
            if n > MAX_TREE_ROWS:
                truncated = True
                break
            tree.insert("", "end", values=(n, typ, "" if onum is None else onum, "" if nnum is None else nnum,
                                           col, self._oneline(otext), self._oneline(ntext), desc),
                        tags=(typ,))
            shown = n
        self.header_note_var.set("⚠ " + res["header_note"] if res["header_note"] else "")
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
            if kind in char_tag:
                segs.append((text[0], char_tag[kind]))
                segs.append((text[1:], tag_for[kind]))
            else:
                segs.append((text, tag_for[kind]))
            count += 1
        self._bulk_insert(w, segs)
        w.config(state=tk.DISABLED)

    @staticmethod
    def build_side_by_side(res, shownum):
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

    def _display_side_by_side(self, res):
        L, R, self.diff_blocks = self.build_side_by_side(res, self.show_line_numbers.get())
        self.current_diff_index = -1
        for widget, segs in ((self.left_text, L), (self.right_text, R)):
            widget.config(state=tk.NORMAL)
            widget.delete("1.0", tk.END)
            self._bulk_insert(widget, segs)
            widget.config(state=tk.DISABLED)

    def _update_character_diff_tab(self, res):
        w = self.char_diff_text
        w.config(state=tk.NORMAL)
        w.delete("1.0", tk.END)
        st, o = res["stats"], res["opts"]
        segs = [("🔤 CHARACTER-LEVEL ANALYSIS\n" + "=" * 50 + "\n\n", "")]
        pairs = [r for r in islice((r for r in iter_diff_rows(res["A"], res["B"], res["ops"]) if r[0] == "Changed"),
                                   MAX_CHAR_TAB)]
        if not pairs:
            segs.append(("No modified lines to analyse"
                         + (f" ({st['removed']:,} removed / {st['added']:,} added lines only)." if st["total"] else "."), ""))
        for n, (_, onum, nnum, old, new) in enumerate(pairs, 1):
            sm = difflib.SequenceMatcher(None, old[:2000], new[:2000], autojunk=False)
            ops_ = sm.get_opcodes()
            add_c = sum(j2 - j1 for t, i1, i2, j1, j2 in ops_ if t in ("insert", "replace"))
            rem_c = sum(i2 - i1 for t, i1, i2, j1, j2 in ops_ if t in ("delete", "replace"))
            ls, rs = char_segments(old[:2000], new[:2000])
            segs.append((f"📍 Change {n}  (old line {onum} → new line {nnum})\n", "line_number"))
            segs.append(("❌ Original: ", ""))
            segs += [(t, "" if g == "removed_line" else g) for t, g in ls]
            segs.append(("\n✅ New:      ", ""))
            segs += [(t, "" if g == "added_line" else g) for t, g in rs]
            segs.append((f"\n📊 +{add_c} chars, -{rem_c} chars\n" + "-" * 40 + "\n\n", ""))
        if st["changed"] > MAX_CHAR_TAB:
            segs.append((f"… first {MAX_CHAR_TAB} of {st['changed']:,} modified lines shown …\n", "hunk_header"))
        self._bulk_insert(w, segs)
        w.config(state=tk.DISABLED)

    def _goto_next_diff(self):
        if not self.diff_blocks:
            return
        self.current_diff_index = (self.current_diff_index + 1) % len(self.diff_blocks)
        self._highlight_current_diff()

    def _goto_prev_diff(self):
        if not self.diff_blocks:
            return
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
        res = self.result
        st = res["stats"]
        added = removed = ws = alnum = special = n = 0
        special_chars = set(r"""!@#$%^&*()_+[]{}|;':",.<>?`~-=/\\""")
        for typ, _, _, old, new in iter_diff_rows(res["A"], res["B"], res["ops"]):
            if typ != "Changed":
                continue
            n += 1
            if n > MAX_STAT_PAIRS:
                break
            sm = difflib.SequenceMatcher(None, old[:1000], new[:1000], autojunk=True)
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
        if st["changed"] > MAX_STAT_PAIRS:
            lines.append(f"\n(analysed the first {MAX_STAT_PAIRS:,} changed lines)")
        messagebox.showinfo("Character Statistics", "\n".join(lines))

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
            rows = iter_column_diff_rows(A, B, res["ops"], o["col_delim"], res["norm"], with_segs=True)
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

        def work(progress, cancel):
            progress("Saving diff...", 10)
            if fmt == "html":
                write_html_report(path, A, B, ops, f"{old_name} vs {new_name}", o["context"],
                                  progress, cancel, total)
            else:
                fromfile = f"Original: {os.path.basename(o['old_path'])}"
                tofile = f"New: {os.path.basename(o['new_path'])}"
                if fmt == "context":
                    lines_iter = iter_context(A, B, ops, o["context"], fromfile, tofile)
                else:
                    lines_iter = (text for _, text in iter_unified(A, B, ops, o["context"], fromfile, tofile))
                with open(path, "w", encoding="utf-8", newline="") as f:
                    for n, text in enumerate(lines_iter):
                        f.write(text)
                        if n % 20000 == 0 and cancel.is_set():
                            raise Cancelled()
            return path

        self._run_bg("Save diff", work,
                     lambda p: (self._status("Diff saved", 100), messagebox.showinfo("Saved", f"Diff report saved to:\n{p}")))

    def _clear_results(self):
        self.result = None
        self.folder_result = None
        self.folder_btn.state(["disabled"])
        self.diff_blocks = []
        self.current_diff_index = -1
        for tw in (self.summary_text, self.unified_text, self.left_text, self.right_text, self.char_diff_text):
            tw.config(state=tk.NORMAL)
            tw.delete("1.0", tk.END)
            tw.config(state=tk.DISABLED)
        kids = self.diff_tree.get_children()
        if kids:
            self.diff_tree.delete(*kids)
        self.diff_count_var.set("")
        self.header_note_var.set("")
        self.encoding_info_frame.pack_forget()
        self.export_btn.state(["disabled"])
        self.status_var.set("Ready")
        self.progress_var.set(0)


class FolderResultDialog:
    LIST_BG = "#34495E"
    HEAD_BG = "#2C3E50"
    ACCENT = "#8E44AD"
    COLORS = {"diff": "#FFB86C", "same": "#7CE38B", "error": "#FF6B6B",
              "only_old": "#A0A8B0", "only_new": "#A0A8B0", "unpaired": "#A0A8B0"}
    SUFFIX = {"same": "(0)", "error": "(error)", "only_old": "(only in original)", "only_new": "(only in new)",
              "unpaired": "(no pair)"}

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

        head = tk.Frame(top, bg=self.HEAD_BG)
        head.pack(fill=tk.X)
        tk.Label(head, text="📂 Folder Comparison Results", bg=self.HEAD_BG, fg="white",
                 font=("Segoe UI", 16, "bold"), pady=14, padx=14).pack(side=tk.LEFT)

        count = lambda s: sum(1 for e in self.entries if e["status"] == s)
        info = (f"Compared: {fres['compared']}  |  Identical: {count('same')}  |  Different: {count('diff')}"
                f"  |  Errors: {count('error')}"
                + (f"  |  Without a pair: {count('unpaired')}" if fres.get("single") else
                   f"  |  Only in original: {count('only_old')}  |  Only in new: {count('only_new')}"))
        bar = tk.Frame(top, bg="#ECF0F1")
        bar.pack(fill=tk.X)
        tk.Label(bar, text=info, bg="#ECF0F1", anchor="w", padx=14, pady=4).pack(fill=tk.X)
        where = (f"Folder: {fres['old_dir']}    (oldest date → newest date)" if fres.get("single")
                 else f"Original: {fres['old_dir']}    New: {fres['new_dir']}")
        tk.Label(bar, text=where, bg="#ECF0F1",
                 fg="#555555", anchor="w", padx=14).pack(fill=tk.X)

        body = tk.Frame(top)
        body.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        left = tk.Frame(body, bg=self.LIST_BG, height=190)
        left.pack(side=tk.TOP, fill=tk.X)
        left.pack_propagate(False)
        lhead = tk.Frame(left, bg=self.LIST_BG)
        lhead.pack(fill=tk.X, padx=6, pady=6)
        tk.Label(lhead, text="Files", bg=self.LIST_BG, fg="white",
                 font=("Segoe UI", 11, "bold")).pack(side=tk.LEFT, padx=(0, 10))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._refresh_list())
        tk.Entry(lhead, textvariable=self.search_var).pack(side=tk.LEFT, fill=tk.X, expand=True)
        lf = tk.Frame(left, bg=self.LIST_BG)
        lf.pack(fill=tk.BOTH, expand=True, padx=4, pady=(0, 4))
        self.listbox = tk.Listbox(lf, bg=self.LIST_BG, fg="white", selectbackground=self.ACCENT,
                                  selectforeground="white", activestyle="none", exportselection=False,
                                  borderwidth=0, highlightthickness=0, font=("Segoe UI", 10))
        ls = ttk.Scrollbar(lf, orient=tk.VERTICAL, command=self.listbox.yview)
        lx = ttk.Scrollbar(lf, orient=tk.HORIZONTAL, command=self.listbox.xview)
        self.listbox.configure(yscrollcommand=ls.set, xscrollcommand=lx.set)
        self.listbox.grid(row=0, column=0, sticky="nsew")
        ls.grid(row=0, column=1, sticky="ns")
        lx.grid(row=1, column=0, sticky="ew")
        lf.grid_rowconfigure(0, weight=1)
        lf.grid_columnconfigure(0, weight=1)
        self.listbox.bind("<<ListboxSelect>>", lambda e: self._on_select())
        self.listbox.bind("<Double-Button-1>", lambda e: self._open_in_main())

        right = tk.Frame(body)
        right.pack(side=tk.TOP, fill=tk.BOTH, expand=True, pady=(8, 0))
        title = tk.Frame(right, bg=self.ACCENT)
        title.pack(fill=tk.X)
        self.title_var = tk.StringVar()
        tk.Label(title, textvariable=self.title_var, bg=self.ACCENT, fg="white",
                 font=("Segoe UI", 12, "bold"), anchor="w", padx=10, pady=6).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(title, text="Open in main window", command=self._open_in_main).pack(side=tk.RIGHT, padx=8, pady=4)
        ttk.Button(title, text="⏭️ Next", command=lambda: self._step(1)).pack(side=tk.RIGHT, pady=4)
        ttk.Button(title, text="⏮️ Previous", command=lambda: self._step(-1)).pack(side=tk.RIGHT, pady=4)

        self.blocks = []
        self.block_idx = -1
        self._syncing = False
        panes = ttk.Frame(right)
        panes.pack(fill=tk.BOTH, expand=True)
        frames, texts, vbars, hbars = [], [], [], []
        for _ in range(2):
            fr = ttk.LabelFrame(panes)
            fr.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=2)
            tw = tk.Text(fr, font=("Consolas", 10), wrap=tk.NONE, background="#FFFFFF", state=tk.DISABLED,
                         width=20, height=8)
            sy = ttk.Scrollbar(fr, orient=tk.VERTICAL, command=self._scroll_both)
            sx = ttk.Scrollbar(fr, orient=tk.HORIZONTAL, command=self._scroll_both_x)
            tw.grid(row=0, column=0, sticky="nsew")
            sy.grid(row=0, column=1, sticky="ns")
            sx.grid(row=1, column=0, sticky="ew")
            fr.grid_rowconfigure(0, weight=1)
            fr.grid_columnconfigure(0, weight=1)
            TextComparisonApp.configure_diff_tags(tw)
            tw.bind("<MouseWheel>", self._wheel)
            tw.bind("<Shift-MouseWheel>", self._wheel)
            frames.append(fr)
            texts.append(tw)
            vbars.append(sy)
            hbars.append(sx)
        self.left_frame, self.right_frame = frames
        self.left_text, self.right_text = texts
        for i in (0, 1):
            other = texts[1 - i]
            texts[i].configure(
                yscrollcommand=lambda f, l, sb=vbars[i], ot=other: self._sync(sb, ot, "y", f, l),
                xscrollcommand=lambda f, l, sb=hbars[i], ot=other: self._sync(sb, ot, "x", f, l))
        self._clear_texts()

        self._refresh_list()
        if self.shown:
            first = next((i for i, e in enumerate(self.shown) if e["status"] == "diff"), 0)
            self.listbox.selection_set(first)
            self.listbox.see(first)
            self._on_select()

    def _scroll_both(self, *args):
        self.left_text.yview(*args)
        self.right_text.yview(*args)

    def _scroll_both_x(self, *args):
        self.left_text.xview(*args)
        self.right_text.xview(*args)

    def _sync(self, scrollbar, other, axis, first, last):
        scrollbar.set(first, last)
        if not self._syncing:
            self._syncing = True
            try:
                (other.yview_moveto if axis == "y" else other.xview_moveto)(first)
            finally:
                self._syncing = False

    def _wheel(self, event):
        step = int(-event.delta / 120)
        if event.state & 0x0001:
            self._scroll_both_x("scroll", step, "units")
        else:
            self._scroll_both("scroll", step, "units")
        return "break"

    def _clear_texts(self):
        self.blocks = []
        self.block_idx = -1
        self.left_frame.config(text="📄 Original File")
        self.right_frame.config(text="📄 New File")
        for tw in (self.left_text, self.right_text):
            tw.config(state=tk.NORMAL)
            tw.delete("1.0", tk.END)
            tw.config(state=tk.DISABLED)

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
        self.listbox.delete(0, tk.END)
        for i, e in enumerate(self.shown):
            self.listbox.insert(tk.END, self._label(e))
            self.listbox.itemconfig(i, fg=self.COLORS[e["status"]])

    def _current(self):
        sel = self.listbox.curselection()
        return self.shown[sel[0]] if sel else None

    def _on_select(self):
        e = self._current()
        self._clear_texts()
        if not e:
            return
        st = e["status"]
        if st == "error":
            self.title_var.set(f"{e['name']} — could not compare: {e['error']}")
            return
        if st == "unpaired":
            self.title_var.set(f"{e['name']} — no other file with the same name and a different date")
            return
        if st in ("only_old", "only_new"):
            self.title_var.set(f"{e['name']} — exists only in the {'original' if st == 'only_old' else 'new'} folder")
            return
        res = e["res"]
        total = res["stats"]["total"]
        o = res["opts"]
        L, R, self.blocks = TextComparisonApp.build_side_by_side(res, self.app.show_line_numbers.get())
        for tw, segs in ((self.left_text, L), (self.right_text, R)):
            tw.config(state=tk.NORMAL)
            TextComparisonApp._bulk_insert(tw, segs)
            tw.config(state=tk.DISABLED)
        self.left_frame.config(text=f"📄 Original File — {os.path.basename(o['old_path'])}")
        self.right_frame.config(text=f"📄 New File — {os.path.basename(o['new_path'])}")
        self.title_var.set(f"{e['name']} — {total:,} differences" if total else f"{e['name']} — identical")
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
        self.dialog.geometry("800x600")
        self.dialog.transient(parent)
        self.dialog.grab_set()
        self.create_dialog_ui()

    def create_dialog_ui(self):
        # Title
        title_frame = ttk.Frame(self.dialog)
        title_frame.pack(fill=tk.X, padx=20, pady=(20, 10))
        ttk.Label(title_frame, text="🔍 Filter Configuration", font=("Arial", 16, "bold")).pack()
        ttk.Label(title_frame, text="Configure filters to apply before file comparison", font=("Arial", 10)).pack()

        # Filter list frame
        list_frame = ttk.LabelFrame(self.dialog, text="Current Filters", padding="10")
        list_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 10))
        # Create treeview for filters
        columns = ("Type", "Column/Pattern", "Condition", "Value", "Case Sensitive")
        self.filter_tree = ttk.Treeview(list_frame, columns=columns, show="headings", height=8)
        for col in columns:
            self.filter_tree.heading(col, text=col)
            self.filter_tree.column(col, width=120)
        v = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.filter_tree.yview)
        h = ttk.Scrollbar(list_frame, orient=tk.HORIZONTAL, command=self.filter_tree.xview)
        self.filter_tree.configure(yscrollcommand=v.set, xscrollcommand=h.set)
        self.filter_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        v.pack(side=tk.RIGHT, fill=tk.Y)
        h.pack(side=tk.BOTTOM, fill=tk.X)

        # Filter configuration frame
        config_frame = ttk.LabelFrame(self.dialog, text="Add/Edit Filter", padding="10")
        config_frame.pack(fill=tk.X, padx=20, pady=(0, 10))

        # Filter type
        type_frame = ttk.Frame(config_frame)
        type_frame.pack(fill=tk.X, pady=(0, 5))
        ttk.Label(type_frame, text="Filter Type:", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=(0, 10))
        self.filter_type_var = tk.StringVar(value=self.main_app.filter_mode.get())
        for text, val in (("📋 Column", "column"), ("📄 Line Contains", "line_contains"), ("🔗 Regex", "regex")):
            ttk.Radiobutton(type_frame, text=text, variable=self.filter_type_var, value=val).pack(side=tk.LEFT, padx=(0, 10))

        # Column/Pattern input
        input_frame = ttk.Frame(config_frame)
        input_frame.pack(fill=tk.X, pady=(0, 5))
        ttk.Label(input_frame, text="Column no. / Regex:", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=(0, 5))
        self.column_pattern_var = tk.StringVar()
        ttk.Entry(input_frame, textvariable=self.column_pattern_var, width=20).pack(side=tk.LEFT, padx=(0, 20))
        # Condition
        ttk.Label(input_frame, text="Condition:", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=(0, 5))
        self.condition_var = tk.StringVar(value="equals")
        ttk.Combobox(input_frame, textvariable=self.condition_var,
                     values=["equals", "not_equals", "contains", "not_contains", "starts_with", "ends_with",
                             "greater_than", "less_than"], state="readonly", width=15).pack(side=tk.LEFT, padx=(0, 20))

        # Value input
        value_frame = ttk.Frame(config_frame)
        value_frame.pack(fill=tk.X, pady=(0, 5))
        ttk.Label(value_frame, text="Filter Value:", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=(0, 5))
        self.filter_value_var = tk.StringVar()
        ttk.Entry(value_frame, textvariable=self.filter_value_var, width=30).pack(side=tk.LEFT, padx=(0, 20))
        # Case sensitive option
        self.case_sensitive_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(value_frame, text="Case Sensitive", variable=self.case_sensitive_var).pack(side=tk.LEFT)

        # Buttons frame
        button_frame = ttk.Frame(config_frame)
        button_frame.pack(fill=tk.X, pady=(10, 0))
        ttk.Button(button_frame, text="➕ Add Filter", command=self.add_filter).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Button(button_frame, text="✏️ Update Filter", command=self.update_filter).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Button(button_frame, text="🗑️ Delete Filter", command=self.delete_filter).pack(side=tk.LEFT, padx=(0, 20))

        dbf = ttk.Frame(self.dialog)
        dbf.pack(fill=tk.X, padx=20, pady=(0, 20))
        ttk.Button(dbf, text="💾 Save & Close", command=self.save_and_close).pack(side=tk.RIGHT, padx=(5, 0))
        ttk.Button(dbf, text="❌ Cancel", command=self.dialog.destroy).pack(side=tk.RIGHT)

        self.filter_tree.bind("<<TreeviewSelect>>", self.on_filter_select)
        self.refresh_filter_list()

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

    def refresh_filter_list(self):
        for item in self.filter_tree.get_children():
            self.filter_tree.delete(item)
        for c in self.filter_configs:
            self.filter_tree.insert("", "end", values=(c["type"], c["column_pattern"], c["condition"],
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


def main():
    root = tk.Tk()
    TextComparisonApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()