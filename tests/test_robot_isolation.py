"""T14: Robot Framework support files, checked with pytest only (robot is never imported here).

AC-43 structure, AC-44 app does not import robot, AC-45 sample data, AC-56 .gitignore.
"""
import ast
import importlib.util
import os
import shutil
import subprocess
import threading

import pytest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROBOT_DIR = os.path.join(ROOT_DIR, "robot_tests")
APP_FILE = os.path.join(ROOT_DIR, "text_compare_tool_new.py")


def _load_sampledata():
    path = os.path.join(ROBOT_DIR, "textcompare_sampledata.py")
    spec = importlib.util.spec_from_file_location("textcompare_sampledata_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def sample():
    return _load_sampledata()


def _opts(old_path, new_path):
    return dict(old_path=old_path, new_path=new_path, enc_mode="auto", enc_old="utf-8", enc_new="utf-8",
                enc_both="utf-8", ignore_ws=False, ignore_case=False, context=3, sort_on=False,
                sort_mode="line", sort_order="asc", sort_col=1, sort_delim=",", filter_on=False,
                filters=[], filter_delim=",", filter_match="all", col_delim=",")


# ---------------------------------------------------------------- AC-43
def test_robot_files_exist():
    assert os.path.isfile(os.path.join(ROBOT_DIR, "TextCompareLibrary.py"))
    assert os.path.isfile(os.path.join(ROBOT_DIR, "README.md"))


def test_library_parses_and_has_thai_keywords():
    with open(os.path.join(ROBOT_DIR, "TextCompareLibrary.py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())  # syntax check without importing robot
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            for dec in node.decorator_list:
                if isinstance(dec, ast.Call) and getattr(dec.func, "id", "") == "keyword" and dec.args:
                    names.add(dec.args[0].value)
    for required in ("เปิดโปรแกรม", "ปิดโปรแกรม", "ถ่ายภาพหน้าจอ", "รอจนเปรียบเทียบเสร็จ", "กด Compare",
                     "สร้างไฟล์ตัวอย่างคู่ที่ต่างกัน", "สร้างโฟลเดอร์ตัวอย่าง", "สร้างไฟล์ใหญ่สำหรับ Cancel",
                     "กด Compare แล้ว Cancel ระหว่างรัน"):
        assert required in names, required


def test_readme_covers_install_run_and_results():
    with open(os.path.join(ROBOT_DIR, "README.md"), encoding="utf-8") as f:
        text = f.read()
    assert "pip install robotframework" in text
    assert "python -m robot --outputdir robot_tests/results robot_tests/testcases" in text
    for word in ("report.html", "log.html", "output.xml", "screenshots"):
        assert word in text


# ---------------------------------------------------------------- AC-44
def test_app_does_not_import_robot_or_library():
    with open(APP_FILE, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            imported.append(node.module or "")
    banned = ("robot", "robotframework", "TextCompareLibrary", "textcompare_sampledata")
    bad = [m for m in imported if m.split(".")[0] in banned]
    assert not bad, bad


def test_app_source_has_no_robot_text_reference():
    with open(APP_FILE, encoding="utf-8") as f:
        src = f.read()
    assert "TextCompareLibrary" not in src
    assert "robot_tests" not in src


# ---------------------------------------------------------------- AC-45
def test_sample_pair_stats_match_constants(sample, tmp_path, appmodule):
    old, new = sample.make_sample_pair(str(tmp_path))
    res = appmodule.compare_files(_opts(old, new), threading.Event())
    st = res["stats"]
    assert (st["changed"], st["removed"], st["added"], st["total"]) == (
        sample.EXPECTED_CHANGED, sample.EXPECTED_REMOVED, sample.EXPECTED_ADDED, sample.EXPECTED_TOTAL)
    assert (sample.EXPECTED_CHANGED, sample.EXPECTED_REMOVED, sample.EXPECTED_ADDED) == (3, 2, 1)


def test_sample_data_is_fake(sample, tmp_path):
    old, new = sample.make_sample_pair(str(tmp_path))
    for path in (old, new):
        with open(path, encoding="utf-8") as f:
            for line in f.read().splitlines()[1:]:
                assert line.startswith("9000"), line


def test_sample_folders_statuses_match_constants(sample, tmp_path, appmodule):
    old_dir, new_dir = sample.make_sample_folders(str(tmp_path))
    olds, news = set(os.listdir(old_dir)), set(os.listdir(new_dir))
    assert olds & news == {"same.csv", "diff.csv"}
    assert olds - news == {"only_old.csv"}
    assert news - olds == {"only_new.csv"}
    stats = {}
    for name in sorted(olds & news):
        res = appmodule.compare_files(_opts(os.path.join(old_dir, name), os.path.join(new_dir, name)),
                                      threading.Event())
        stats[name] = res["stats"]["total"]
    assert stats == {"same.csv": 0, "diff.csv": sample.FOLDER_DIFF_TOTAL}
    assert sorted(sample.expected_folder_labels()) == sorted([
        "diff.csv  (1)", "same.csv  (0)", "only_old.csv  (only in original)", "only_new.csv  (only in new)"])


def test_expected_folder_labels_match_dialog_label_format(sample, appmodule):
    # FolderResultDialog._label is a method that only reads class constants / entry dicts
    dlg = appmodule.FolderResultDialog.__new__(appmodule.FolderResultDialog)
    built = []
    for name, status in sample.FOLDER_STATUS.items():
        entry = {"name": name, "status": status}
        if status == "diff":
            entry["res"] = {"stats": {"total": sample.FOLDER_DIFF_TOTAL}}
        built.append(dlg._label(entry))
    assert sorted(built) == sorted(sample.expected_folder_labels())


def test_big_pair_is_generated_with_many_blocks(sample, tmp_path, appmodule):
    old, new = sample.make_big_pair(str(tmp_path), lines=2000, every=50)
    assert os.path.getsize(old) > 0 and os.path.getsize(new) > 0
    res = appmodule.compare_files(_opts(old, new), threading.Event())
    assert res["stats"]["blocks"] >= 2000 // 50  # thousands of blocks at the default 400,000 lines


def test_sample_files_stay_inside_given_folder(sample, tmp_path):
    before = set(os.listdir(ROOT_DIR))
    sample.make_sample_pair(str(tmp_path))
    sample.make_sample_folders(str(tmp_path))
    sample.make_big_pair(str(tmp_path), lines=500)
    assert set(os.listdir(ROOT_DIR)) == before
    assert {"old.csv", "new.csv", "old", "new", "big_old.csv", "big_new.csv"} <= set(os.listdir(tmp_path))


# ---------------------------------------------------------------- AC-54 mechanism
def test_library_has_screenshot_mechanism():
    with open(os.path.join(ROBOT_DIR, "TextCompareLibrary.py"), encoding="utf-8") as f:
        src = f.read()
    assert "PrintWindow" in src
    assert "screenshots" in src
    assert "def close_app" in src and 'self.take_screenshot(' in src.split("def close_app", 1)[1].split("def ", 2)[0]


# ---------------------------------------------------------------- AC-56
def test_gitignore_lists_results_folder():
    with open(os.path.join(ROOT_DIR, ".gitignore"), encoding="utf-8") as f:
        lines = [ln.strip() for ln in f.read().splitlines()]
    assert "robot_tests/results/" in lines
    assert "__pycache__/" in lines and ".pytest_cache/" in lines  # existing lines kept


def test_git_check_ignore_confirms_results_ignored():
    if shutil.which("git") is None:
        pytest.skip("git not available")
    probe = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=ROOT_DIR,
                           capture_output=True, text=True)
    if probe.returncode != 0:
        pytest.skip("not inside a git work tree")
    out = subprocess.run(["git", "check-ignore", "robot_tests/results/log.html"], cwd=ROOT_DIR,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
