# -*- coding: utf-8 -*-
"""Fake sample data for the Robot Framework UI tests of Text Compare.

This module does NOT import Robot Framework or tkinter, so pytest can import it
and check the constants against the real ``compare_files`` (see
tests/test_robot_isolation.py).  Everything is generated from the constants
below; nothing is read from real user files.  Account numbers are fake
(``9000000...``).
"""
import os

HEADER = "ACCOUNT_NO,CCY,PROD,BALANCE"

# ---- pair of files with a known diff (AC-47) -------------------------------
# 14 data rows. Changed rows are 2, 6, 10 (BALANCE only, so one cell each),
# removed rows are 4 and 8 (only in old), the added row sits after row 12.
# Every removed/added row is separated from any changed row by an unchanged row,
# so _align_block cannot pair them into "changed" lines.
SAMPLE_ROWS = 14
CHANGED_ROWS = (2, 6, 10)
REMOVED_ROWS = (4, 8)
ADDED_AFTER_ROW = 12

EXPECTED_CHANGED = len(CHANGED_ROWS)  # 3
EXPECTED_REMOVED = len(REMOVED_ROWS)  # 2
EXPECTED_ADDED = 1
EXPECTED_TOTAL = EXPECTED_CHANGED + EXPECTED_REMOVED + EXPECTED_ADDED  # 6

# ---- sample folders (AC-51) -------------------------------------------------
# file name -> status the folder dialog must show
FOLDER_STATUS = {
    "same.csv": "same",
    "diff.csv": "diff",
    "only_old.csv": "only_old",
    "only_new.csv": "only_new",
}
FOLDER_DIFF_TOTAL = 1  # diff.csv: one changed cell

# label suffix used by FolderResultDialog._label for the non-diff statuses
_SUFFIX = {"same": "(0)", "only_old": "(only in original)", "only_new": "(only in new)"}


def _row(n, balance=None):
    bal = f"{n * 1000 + 0.25:.2f}" if balance is None else balance
    return f"900000{n:04d},THB,P{n % 3},{bal}"


def _write(path, lines):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(lines) + "\n")


def make_sample_pair(directory, old_name="old.csv", new_name="new.csv"):
    """Create old/new CSV files whose diff is EXPECTED_* (changed/removed/added)."""
    old_lines = [HEADER] + [_row(n) for n in range(1, SAMPLE_ROWS + 1)]
    new_lines = [HEADER]
    for n in range(1, SAMPLE_ROWS + 1):
        if n in REMOVED_ROWS:
            continue
        new_lines.append(_row(n, balance="999.99") if n in CHANGED_ROWS else _row(n))
        if n == ADDED_AFTER_ROW:
            new_lines.append(_row(900, balance="1.00"))
    old_path = os.path.join(directory, old_name)
    new_path = os.path.join(directory, new_name)
    _write(old_path, old_lines)
    _write(new_path, new_lines)
    return old_path, new_path


def make_sample_folders(directory):
    """Create <directory>/old and <directory>/new with the four known statuses."""
    old_dir = os.path.join(directory, "old")
    new_dir = os.path.join(directory, "new")
    os.makedirs(old_dir, exist_ok=True)
    os.makedirs(new_dir, exist_ok=True)
    body = [HEADER] + [_row(n) for n in range(1, 6)]
    changed = [HEADER] + [_row(n, balance="999.99") if n == 3 else _row(n) for n in range(1, 6)]
    _write(os.path.join(old_dir, "same.csv"), body)
    _write(os.path.join(new_dir, "same.csv"), body)
    _write(os.path.join(old_dir, "diff.csv"), body)
    _write(os.path.join(new_dir, "diff.csv"), changed)
    _write(os.path.join(old_dir, "only_old.csv"), body)
    _write(os.path.join(new_dir, "only_new.csv"), body)
    return old_dir, new_dir


def expected_folder_labels():
    """Listbox lines FolderResultDialog must show for make_sample_folders data."""
    labels = []
    for name, status in FOLDER_STATUS.items():
        if status == "diff":
            labels.append(f"{name}  ({FOLDER_DIFF_TOTAL:,})")
        else:
            labels.append(f"{name}  {_SUFFIX[status]}")
    return labels


def make_big_pair(directory, lines=400_000, every=50):
    """Two large files whose diff has thousands of separate blocks (AC-53).

    Every `every` lines one line is removed from the new file and, offset by half
    a period, one line is added, so compute_opcodes has a lot to do.
    """
    old_path = os.path.join(directory, "big_old.csv")
    new_path = os.path.join(directory, "big_new.csv")
    half = max(1, every // 2)
    with open(old_path, "w", encoding="utf-8", newline="") as fo, \
            open(new_path, "w", encoding="utf-8", newline="") as fn:
        fo.write(HEADER + "\n")
        fn.write(HEADER + "\n")
        for n in range(1, lines + 1):
            line = _row(n % 10000, balance=str(n)) + "\n"
            fo.write(line)
            if n % every == 0:
                continue  # removed from new
            fn.write(line)
            if n % every == half:
                fn.write(f"900009999,THB,PX,{n}.5\n")  # added in new
    return old_path, new_path
