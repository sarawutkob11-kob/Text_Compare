# Robot Framework UI tests for Text Compare

These tests open the real program (`text_compare_tool_new.py`) in a window, drive its
buttons like a user, check what is on screen, and attach screenshots to the report.
They do **not** replace the pytest suite in `tests/` (run both).

`robotframework` is a test-only dependency. The program itself still uses only the
standard library and never imports `robot` or `TextCompareLibrary`.

## Install

```
pip install robotframework
```

## Run

Run from the `text_compare/` folder, on a Windows desktop with a screen (a real
window is opened; it cannot run in a session without a display):

```
python -m robot --outputdir robot_tests/results robot_tests/testcases
```

Run one suite or one test:

```
python -m robot --outputdir robot_tests/results robot_tests/testcases/01_start_and_compare.robot
python -m robot --outputdir robot_tests/results --test "Some test name" robot_tests/testcases
```

Suite `06_visual_fidelity.robot` (T19) checks the look of the program against design 12 from real
pixels (window, dialogs, tokens, rounded corners, whole image against the mockup PNGs). It needs the
folder with the mockup PNGs (`B-Start.png`, `B-StartOptions.png`, `B-Results.png`, `Folder.png`,
`Filters.png`):

```
python -m robot --outputdir robot_tests/results -v MOCKUP_DIR:<path to tc/shots> robot_tests/testcases/06_visual_fidelity.robot
```

Without `-v MOCKUP_DIR:` the folder is taken from the environment variable `TEXTCOMPARE_MOCKUP_DIR`,
else `robot_tests/mockups/` (the PNGs are not part of this repo).

Every `ตรวจ` line is one checklist item; a FAIL means "does not match the design". The pairs
(mockup, app, diff, and `<screen>.html` side by side at width 1200) are written to
`results/visual/`.

Also run the pytest suite: `python -m pytest tests -q`.

While the suite runs the program window is shown at the top-left of the screen;
do not click in it and keep it visible.

## Reading the result

Output goes to `robot_tests/results/` (ignored by git):

| File | What it is |
|---|---|
| `report.html` | pass/fail summary per suite and test |
| `log.html` | step by step log; open a failed test to see the keyword that failed |
| `output.xml` | machine readable result |
| `screenshots/*.png` | window screenshots, linked from `log.html` |

Screenshots are embedded in `log.html` as images (click one to open it full size).
Every test takes at least one after its main action, and the test teardown always
takes a last one (also when the test fails), showing the main window and any open
dialog such as Folder Comparison Results.

## Isolation

* Sample files are fake (account numbers start with `9000000`) and are created by the
  library in `%TEMP%\textcompare_robot_*`; the folder is deleted when each test ends.
* The tests never read your real files. Export files are written only inside that
  temp folder.
* `messagebox` and `filedialog` are replaced during the test: the answers come from the
  test and the texts shown are recorded and can be asserted.
* The Tk event loop is pumped with `update()` and a timeout; `mainloop()` is never used.

## Files

| File | Purpose |
|---|---|
| `TextCompareLibrary.py` | keyword library (Thai keyword names, English method names) |
| `visual_keywords.py` | keywords of suite 06 (screenshot of the client area, pixel/token checks), mixed into the library |
| `visual_compare.py` | stdlib PNG reader/writer, colour helpers, block-wise image comparison, pair html |
| `textcompare_sampledata.py` | fake sample data generators and expected values (no `robot` import, so pytest can check them) |
| `testcases/*.robot` | the test suites |
| `results/` | robot output (not committed) |

## Main keywords

Lifecycle: `เปิดโปรแกรม`, `ปิดโปรแกรม`, `รอจนเปรียบเทียบเสร็จ`, `รอ ${seconds} วินาที`, `ถ่ายภาพหน้าจอ`

Sample data: `สร้างไฟล์ตัวอย่างคู่ที่ต่างกัน`, `สร้างโฟลเดอร์ตัวอย่าง`, `สร้างไฟล์ใหญ่สำหรับ Cancel`

Actions: `เลือกโหมด`, `เลือกไฟล์ Original`, `เลือกไฟล์ New`, `กด Compare`,
`กด Change files & options`, `กด Compare again`, `กด Clear Results`, `กด Cancel`,
`กด Export Excel ไปที่`, `ตั้งค่าตัวเลือก`, `เพิ่ม filter ผ่าน dialog`,
`กด Compare แล้ว Cancel ระหว่างรัน`

Checks: `ส่วนต้องมองเห็น`, `ส่วนต้องไม่มองเห็น`, `ปุ่มต้องกดได้`, `ปุ่มต้องกดไม่ได้`,
`ตัวแปรต้องเป็น`, `ตัวแปรต้องมีข้อความ`, `จำนวน Options ที่ active ต้องเป็น` (อ่านจาก `bar_options_var`),
`แถบสรุปต้องตรงกับไฟล์ตัวอย่าง`, `จำนวนแถว Differences ต้องตรงกับไฟล์ตัวอย่าง`,
`ไฟล์ Excel ต้องเปิดด้วย zipfile ได้`, `รายการในหน้าต่างผลโฟลเดอร์ต้องตรงกับโฟลเดอร์ตัวอย่าง`,
`ข้อความ messagebox ล่าสุดต้องมี`

## Notes

* The Cancel test depends on the machine speed: it asserts the program is still busy
  when Cancel is pressed. If it fails with "ไฟล์เล็กเกินไป", raise `lines` in
  `สร้างไฟล์ใหญ่สำหรับ Cancel`.
* If the repository is in OneDrive, the temp folder is on the local disk
  (`%TEMP%`), so sync does not lock the sample files.
