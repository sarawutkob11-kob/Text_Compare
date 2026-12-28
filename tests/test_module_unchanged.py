"""AC-2: module-level logic before `class TextComparisonApp` must stay unchanged.

Baseline hashes are generated from the ORIGINAL source with:
    UPDATE_HASHES=1 python -m pytest tests/test_module_unchanged.py -q
"""
import ast
import hashlib
import json
import os
import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "text_compare_tool_new.py"
HASHES = Path(__file__).parent / "golden" / "module_hashes.json"

ALLOWED_NEW_PATTERNS = [r"FONT_\w+", r"COLOR_\w+", r"PAD"]
ALLOWED_NEW_NAMES = {"paths_complete", "compare_hint", "delim_label",
                     "summarize_options", "apply_app_style", "ui_scale", "rounded_png",
                     "STAT_SPECIAL_CHARS", "STATS_INLINE_PAIRS", "stat_pair_count", "char_statistics_text",
                     "_clip"}  # X-PerfB: pinned by tests/test_clip_display.py
# X-Y4: module-level functions defined AFTER the GUI classes, guarded too. If one is changed on purpose, replace the
# hash of ONLY that name in tests/golden/module_hashes.json (never sweep the file with UPDATE_HASHES=1).
GUARDED_AFTER_CLASS = ("char_changes", "displayed_stats", "compare_with_row_stats", "write_then_replace")
ALLOWED_NEW_IMPORTS = {"import tkinter.font as tkfont", "from tkinter import font",
                       "import base64", "import zlib"}


def _names(node):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    targets = []
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
        targets = [node.target]
    out = []

    def walk(t):
        if isinstance(t, ast.Name):
            out.append(t.id)
        elif isinstance(t, (ast.Tuple, ast.List)):
            for e in t.elts:
                walk(e)
    for t in targets:
        walk(t)
    return out


def current_hashes():
    text = SRC.read_text(encoding="utf-8")
    tree = ast.parse(text)
    res = {}
    past_app = False
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "TextComparisonApp":
            past_app = True
        if past_app and not (isinstance(node, ast.FunctionDef) and node.name in GUARDED_AFTER_CLASS):
            continue
        seg = ast.get_source_segment(text, node)
        if seg is None:
            continue
        seg = seg.replace("\r\n", "\n")
        h = hashlib.sha256(seg.encode("utf-8")).hexdigest()
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            res["import:" + seg.strip()] = h
            continue
        for n in _names(node):
            res[n] = h
    return res


def test_regenerate_hashes_if_requested():
    if os.environ.get("UPDATE_HASHES") != "1":
        pytest.skip("set UPDATE_HASHES=1 to regenerate")
    HASHES.parent.mkdir(exist_ok=True)
    HASHES.write_text(json.dumps(current_hashes(), indent=1, sort_keys=True), encoding="utf-8")


def _allowed_new(name):
    if name.startswith("import:"):
        return name[len("import:"):] in ALLOWED_NEW_IMPORTS
    return name in ALLOWED_NEW_NAMES or any(re.fullmatch(p, name) for p in ALLOWED_NEW_PATTERNS)


def test_baseline_not_empty():
    base = json.loads(HASHES.read_text(encoding="utf-8"))
    for must in ("compare_files", "compute_opcodes", "read_text_lines", "export_diff_to_excel",
                 "MAX_TREE_ROWS", "AUTO_ENCODINGS", "_DATE_RE", "_TYPE_STYLE", "prepare_side"):
        assert must in base


def test_after_class_functions_are_guarded():
    base = json.loads(HASHES.read_text(encoding="utf-8"))
    cur = current_hashes()
    for n in GUARDED_AFTER_CLASS:
        assert n in cur, f"{n} not found at module level"
        assert n in base, f"{n} has no baseline hash"
        assert cur[n] == base[n], f"{n} changed; replace only this name's hash if intended"


def test_existing_names_unchanged():
    base = json.loads(HASHES.read_text(encoding="utf-8"))
    cur = current_hashes()
    missing = sorted(set(base) - set(cur))
    assert not missing, f"names removed/renamed: {missing}"
    changed = sorted(n for n in base if cur[n] != base[n])
    assert not changed, f"module-level source changed: {changed}"


def test_only_allowlisted_new_names():
    base = json.loads(HASHES.read_text(encoding="utf-8"))
    cur = current_hashes()
    extra = sorted(n for n in set(cur) - set(base) if not _allowed_new(n))
    assert not extra, f"unexpected new module-level names: {extra}"
