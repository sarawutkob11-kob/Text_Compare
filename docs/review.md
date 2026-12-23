# Code Review — 2026-12-22

ขอบเขต: uncommitted changes เทียบ HEAD `4399616` ได้แก่ `text_compare_tool_new.py` (GUI layout B, T3–T11), `tests/` ทั้งไฟล์ใหม่และที่แก้, `robot_tests/` (T14/T15) และ `.gitignore`
ไม่ได้ตรวจ `tests/test_layout_b.py` เพราะ qa-tester กำลังแก้อยู่สำหรับ T12

## สรุป
**ผ่าน แบบมีเงื่อนไข** — 🔴 0, 🟠 1, 🟡 4, 🔵 7
เงื่อนไข: T12 (AC-6/18/19/25) ต้องเสร็จ และ T13 (ตรวจด้วยตา [V] + build exe โดยผู้ใช้) ต้องทำ ไม่มีข้อใดที่ทำให้ผลเปรียบเทียบผิดหรือข้อมูลเสียหาย

ผล test ที่รันระหว่าง review: `python -m pytest tests -q --deselect tests/test_layout_b.py` = **570 passed, 2 skipped** (skip คือ regenerate golden/hash), 171 deselected (test_layout_b)

ตรวจแล้วไม่มีปัญหา
- **Module logic ไม่ถูกแตะ**: hunk แรกของ diff เริ่มที่บรรทัด 1109 (ใน `TextComparisonApp`) และ `test_module_unchanged` ผ่าน
- **เมธอดในรายการ "ห้ามแก้" ไม่มี hunk**: `_run_bg`, `_poll_queue`, `_cancel_task`, `_snapshot_options`, `_validate_inputs`, `_start_comparison`, `_start_folder_comparison`, `_pick_single_folder`, `_browse`, `_export_excel`, `_save_diff_file` และ `_on_closing`
- **Thread**: closure ของ worker ทุกตัวไม่อ้าง `self` และไม่เรียก `.get()/.set()` กับ widget หรือ Variable
  - `compare_files(o, ...)` ใช้แค่ snapshot
  - `work` ของโหมดโฟลเดอร์ใช้ `ext`/`single`/`o` ที่อ่านไว้บน main thread แล้ว
  - `work` ของ export/save ใช้ `res`/`A`/`B`/`path`
  - trace ทุกตัวทำงานบน main thread เท่านั้น
- **Collapse** เกิดเฉพาะท้าย `_on_compare_done` (2075) และ `_on_folder_done` (2049) ส่วน "done" ของ Excel export และ save diff ไม่ยุบ
- **Busy guard**: `_start_comparison` มี guard `_busy` อยู่แล้ว และ `_run_bg` เรียก `_set_busy(True)` แบบ synchronous จึงกด Compare หรือ Compare again ซ้อนไม่ได้ (ยกเว้นข้อ 🟠 ด้านล่าง)
- **Robot patch ครอบทุกจุด**: แอปเรียก `messagebox.xxx` / `filedialog.xxx` ผ่าน module เท่านั้น (บรรทัด 3 `from tkinter import ttk, filedialog, messagebox`) จึงไม่มีจุดที่หลุด patch
- **Robot isolation**: `workdir` อยู่ใต้ `%TEMP%` ไฟล์ตัวอย่างเป็นข้อมูลปลอม (`9000…`) และ `set_save_path` ใช้ `basename` จึงเขียนไฟล์ได้แค่ใน workdir ส่วน `.gitignore` ignore `robot_tests/results/` แล้ว (`git check-ignore` ยืนยัน)
- **ข้อมูลส่วนตัว**: ไม่พบชื่อผู้ใช้ ชื่อบริษัท หรืออีเมลในไฟล์ใหม่/ที่แก้ (`robot_tests/`, `tests/`, `.gitignore`)
  - หมายเหตุนอกขอบเขต: `docs/spec.md:5` มี path `C:\Users\<user>\...` ซึ่ง commit ไปแล้วตั้งแต่ก่อนรอบนี้

## 🔴 Critical (ต้องแก้ก่อน merge)
- ไม่มี

## 🟠 Major (ควรแก้)
- **[text_compare_tool_new.py:2058] `_show_in_main` เรียก `_set_busy(False)` โดยไม่เช็กว่ามีงานรันอยู่** (บรรทัดนี้มีมาก่อน ไม่ใช่ regression แต่ diff รอบนี้แก้เมธอดนี้ และปุ่ม Compare again ใน collapsed bar ทำให้เจอง่ายขึ้น)
  - สถานการณ์:
    1. เทียบโฟลเดอร์จนเสร็จ ให้ FolderResultDialog (non-modal) เปิดค้างไว้
    2. กด "Compare again" กับโฟลเดอร์ใหญ่
    3. ระหว่างรัน ดับเบิลคลิกไฟล์ในหน้าต่างผลโฟลเดอร์
  - ผลกระทบ:
    - `_busy` กลายเป็น False ทั้งที่ worker ยังรันอยู่
    - ปุ่ม Cancel ถูก disable จึงยกเลิกงานที่รันอยู่ไม่ได้
    - Compare และ Compare again กลับมา enabled ผู้ใช้จึงเริ่มงานที่สองซ้อนได้
    - `_run_bg` สร้าง `_cancel` ใหม่ ทำให้ Cancel หยุดได้แค่งานล่าสุด
    - งานที่จบทีหลังเขียนทับ `result`/`folder_result` ผลที่แสดงจึงอาจมาจากงานเก่า
    - กรณีเดียวกันเกิดได้ระหว่าง Excel export
  - แนวทางแก้: ใน `_show_in_main` ให้เรียก `_set_busy(False)` เฉพาะเมื่อ `not self._busy` (หรือไม่เรียกเลยแล้วใช้ `_update_action_states()` แทน) หรือให้ `_open_in_main` ไม่ทำอะไรเมื่อ `app._busy` การแก้นี้เปลี่ยนพฤติกรรมเดิม จึงต้องให้ผู้ใช้อนุมัติก่อน

## 🟡 Minor
- **[text_compare_tool_new.py:1757-1760, 2044-2049] หลังเทียบไฟล์แล้วเทียบโฟลเดอร์ต่อ แถบผลลัพธ์ใหม่ยังแสดงตัวเลขและปุ่ม Export ของไฟล์คู่เก่า ใต้ชื่อโฟลเดอร์**
  - สถานการณ์: เทียบ `old.csv`/`new.csv` (6 differences) → Change files & options → Two folders → Compare
    - collapsed bar แสดง `dirA → dirB`
    - `results_bar` ยังแสดง "6 differences ~ 3 changed − 2 removed + 1 added"
    - "Export Differences to Excel" ยัง enabled และจะ export ไฟล์คู่เก่า
    - `tests/test_auto_collapse.py:344-361` ยืนยันว่า `result` เก่ายังค้างอยู่
  - ผลกระทบ: ผู้ใช้อาจเข้าใจว่าโฟลเดอร์มี 6 differences และ export ผิดชุด design §5.7 ยอมรับไว้ว่า notebook จะค้างผลเก่า แต่การวางแถบสรุปตัวเลขกับ Export ไว้ใต้ชื่อโฟลเดอร์เป็นของใหม่ในรอบนี้
  - แนวทางแก้ (ทางเลือก ต้องถามผู้ใช้):
    - `_refresh_results_view` ไม่ pack notebook/res_* เมื่อ `_last_run == "folder"` แล้วแสดง placeholder โฟลเดอร์แทน และให้ `_update_action_states` ปิด Export ในกรณีนี้
    - หรือเติมคำนำหน้า "Last file result:" ใน results_bar
- **[text_compare_tool_new.py:2875] trace ของ `filter_type_var` ใน FilterConfigDialog ไม่ถูก `trace_remove` ตอน dialog ถูกทำลาย**
  - กลไก: `trace_add` สร้าง Tcl command ที่ interpreter ถือ CallWrapper → lambda → `self` (dialog) ไว้ ทำให้ dialog object, Variable ทั้ง 5 ตัว และ `filter_configs` ไม่ถูกคืนจนกว่าจะปิด root
  - สถานการณ์: เปิด/ปิด Configure Filters ซ้ำ ๆ ทุกครั้งจะรั่วหนึ่งชุด (เล็ก)
  - ข้อเดียวกันที่มีมาก่อน: `FolderResultDialog.search_var.trace_add` (2611) ซึ่งถือ `self.entries` ที่มี `res` เต็มของทุกไฟล์ (lines ของทั้งสองฝั่ง) จึงรั่วหน่วยความจำมากขึ้นทุกครั้งที่เทียบโฟลเดอร์หรือกด Folder Results
  - แนวทางแก้: เก็บ id ที่ `trace_add` คืนมา แล้ว bind `<Destroy>` ของ toplevel (กรองให้ `event.widget is top`) ไปเรียก `var.trace_remove("write", id)`
- **[robot_tests/testcases/01_start_and_compare.robot:35-55] AC-48 ไม่ได้กดปุ่ม "Compare again" จริง** test "Change files and options กางกลับ แล้ว Compare again" เรียก `กด Compare` (compare_btn) หลังกางกลับ ทั้งที่ AC-48 ระบุว่า When กด "Compare again" และไม่มี suite ไหนเรียก keyword `กด Compare again` เลย
  - ผลกระทบ: ถ้า `compare_again_btn` ผูก command ผิด Robot suite จะไม่จับ (pytest `test_auto_collapse.py:228` ครอบคลุมอยู่)
  - แนวทางแก้: เพิ่มขั้น `กด Compare again` + `รอจนเปรียบเทียบเสร็จ` + ตรวจว่ายุบตอน input ยุบอยู่
- **[tests/test_auto_collapse.py:225] assert แบบ `x == "Options: 1 active" or "Options:" in x`** ครึ่งหลังเป็นจริงเสมอเมื่อ bar มีข้อความ จึงไม่ได้ตรวจว่า N = 1 หลังตั้ง `ignore_case`
  - ผลกระทบ: ถ้า trace ของ `ignore_case` หาย test นี้ยังผ่าน
  - แนวทางแก้: assert ค่าเท่ากับ `"Options: 1 active"` อย่างเดียว

## 🔵 Nit
- **[text_compare_tool_new.py:1549-1550] `_refresh_options_summary` return ก่อนอัปเดตลูกศรเมื่อ `_options_state()` เป็น None**
  - สถานการณ์: ลบเลขในช่อง Context lines ให้ว่าง แล้วกดปุ่ม Options เพื่อยุบ panel หายไปแต่ปุ่มยังเป็น "▾ Options · …" จนกว่าจะพิมพ์ค่าที่ถูกต้อง
  - แนวทางแก้: อัปเดตลูกศรใน `_set_options_expanded` แยกจากการนับ N
- **[text_compare_tool_new.py:2055-2062] หลัง Open in main window ตอน collapsed bar ยุบจากการเทียบโฟลเดอร์** bar จะแสดง `p.txt → q.txt` แต่ "Compare again" รันการเทียบทั้งโฟลเดอร์ (path ปัจจุบันยังเป็นโฟลเดอร์) ป้ายกับการกระทำไม่ตรงกัน (ทำตาม design §5.3 ที่กำหนดให้เป็นแบบนี้) เสนอให้ผู้ใช้ตัดสินใจ
- **[text_compare_tool_new.py:1604-1608] `_refresh_options_summary()` หลัง `wait_window` ไม่ป้องกันกรณี root ถูกทำลายแล้ว** ถ้าผู้ใช้ปิดหน้าต่างหลักขณะ Filter dialog เปิดอยู่ `options_toggle_btn.configure` จะ raise TclError ใน callback (มีแค่ traceback ไม่เสียข้อมูล) แนวทางแก้: เช็ก `self.root.winfo_exists()` ก่อนเรียก
- **[text_compare_tool_new.py:2044, 2048] `_on_folder_done` เรียก `_refresh_results_view()` สองครั้ง** ครั้งแรกเรียกก่อนตั้ง `_last_run` จึงซ้ำซ้อน ลบครั้งแรกได้
- **[robot_tests/TextCompareLibrary.py:527-546] keyword `เพิ่ม filter ผ่าน dialog` ใช้งานไม่ได้ตามที่เขียน** ปุ่ม "Configure Filters..." อยู่ใน `filter_options_frame` ซึ่ง `_set_enabled(..., False)` ไว้ตั้งแต่เริ่ม และ `set_option enable_filtering True` ไม่เรียก `_on_filtering_toggle` ดังนั้น `invoke()` จึงไม่ทำอะไร dialog ไม่เปิด แล้ว `_after_dialog` จะบันทึก tk-error "dialog never opened" ทำให้ teardown fail ตอนนี้ยังไม่มี suite ไหนใช้ แนวทางแก้: invoke checkbox Enable filtering ก่อน หรือเรียก `_on_filtering_toggle()`
- **[robot_tests/TextCompareLibrary.py:325, 306]**
  - `shutil.rmtree(workdir, ignore_errors=True)` ทำให้ไฟล์ใหญ่ปลอม (~2 x 20 MB) ค้างใน `%TEMP%` แบบเงียบ ๆ ถ้า worker ยังเปิดไฟล์อยู่ AC-45 ข้อ "ลบทิ้งตอนจบ" จึงไม่การันตี แนวทางแก้: ถ้าโฟลเดอร์ยังอยู่หลัง rmtree ให้ `logger.warn`
  - guard ที่ 306 เป็นจริงเสมอ เพราะ `mkdtemp` คืน path ใต้ `gettempdir()` อยู่แล้ว จะเอาออกหรือคงไว้เป็นเอกสารก็ได้
- **[robot_tests/README.md:20-22, .gitignore:3]** ถ้ารัน `python -m robot robot_tests/testcases` โดยไม่ใส่ `--outputdir` robot จะเขียน `log.html`/`report.html`/`output.xml`/`screenshots/` ลง `text_compare/` ซึ่งไม่ถูก ignore แนวทางแก้: เพิ่มคำเตือนใน README หรือเพิ่ม pattern ใน `.gitignore`

## Scope
ไม่พบงานเกิน spec ส่วนที่เพิ่มมา (`compare_hint`, `single_folder_btn` ใน header, `_path_args`, retry ของ `_make_tk_root` ใน conftest, `textcompare_sampledata.py` แยกจาก library) อยู่ใน design หรือเป็น helper ภายในที่ไม่เปลี่ยนพฤติกรรม

---

# Code Review — 2026-12-23 (T16–T18)

ขอบเขต: ส่วนของ `text_compare_tool_new.py` ที่ T16 (style engine: `ui_scale`, `rounded_png`, `apply_app_style`), T17 (หน้าหลัก, status bar, แท็บ Statistics) และ T18 (`FolderResultDialog`, `FilterConfigDialog`, `dialog_section`) แก้ เทียบกับ HEAD `4399616`
วิธีตรวจ: อ่าน `git diff` และ source เท่านั้น ไม่ได้รัน pytest, Robot หรือ Tk เพราะ qa-tester กำลังรันอยู่
- ตัวเลขเวลาในรีวิวนี้วัดโดยดึงฟังก์ชันออกมารันเดี่ยว ๆ ด้วย `ast` ไม่ได้ import โมดูลและไม่ได้สร้าง Tk
- `apply_app_style` วัดโดยใช้ stub แทน ttk/Tk
- ขณะวัด เครื่องรันงานของ QA อยู่ด้วย จึงควรถือตัวเลขเป็นค่าประมาณ

ไม่รายงานซ้ำเรื่องที่ตัดสินแล้วหรืออยู่ใน T20 ได้แก่ chips, Match, radius 6/8, ข้อความ UI, `_show_in_main`/`_set_busy` และผลไฟล์คู่เก่าค้าง

## สรุป
**ต้องแก้ (ไม่มีข้อบล็อก merge)** — 🔴 0, 🟠 2, 🟡 5, 🔵 7
- ไม่มีข้อที่ทำให้ผลเปรียบเทียบผิด ข้อมูลเสียหาย หรือเป็นช่องโหว่
- ไม่มีการเขียนไฟล์ใหม่: PNG สร้างในหน่วยความจำแล้วส่งให้ Tk ผ่าน base64
- ไม่พบ path, ชื่อผู้ใช้ หรืออีเมลใน source

ข้อของรอบ 2026-12-22 ที่ T17 ปิดแล้ว (ตรวจใน source)
- trace ของ `search_var` และ `filter_type_var` ถูก `trace_remove` ตอน `<Destroy>` แล้ว (กรอง `e.widget is top`/`d`)
- `_refresh_options_summary` อัปเดตลูกศรก่อนเช็ก `state is None` แล้ว
- `_show_filter_config_dialog` เช็ก `winfo_exists()` หลัง `wait_window` แล้ว
- `_on_folder_done` (2776-2783) เรียก `_refresh_results_view()` ครั้งเดียวแล้ว

ข้อที่ยังเปิดจากรอบก่อนแต่อยู่ใน T19/T20 แล้ว: AC-48 Robot, assert ที่เป็นจริงเสมอ, keyword filter dialog, `.gitignore` ของ output robot, 🟠 `_show_in_main` และ 🟡 ผลไฟล์คู่เก่าค้าง

## 🔴 Critical (ต้องแก้ก่อน merge)
- ไม่มี

## 🟠 Major (ควรแก้)
- **[text_compare_tool_new.py:2417-2439, 1016] เส้นประ placeholder สร้างใหม่ทั้งภาพด้วย Python บน main thread หน้าจอค้าง 0.7–2.6 วินาทีทุกครั้งที่ขนาดเปลี่ยน**
  - กลไก: `_rebuild_placeholder_image` เรียก `rounded_png(width, height, …, dash=(3, 2))` ด้วยขนาดเต็มของ placeholder
    - fast path ของ `rounded_png` ข้ามเฉพาะพิกเซลด้านใน
    - พิกเซลแถบขอบ (`radius + bw + 1` พิกเซลจากทุกด้าน) ทำ supersampling 4x4 = 16 จุด แต่ละจุดเรียก `inside()` และ `band_color()`
  - ผลวัด (รันฟังก์ชันเดี่ยว ๆ):
    | ขนาด | เวลา |
    |---|---|
    | 1100x90 (r3, bw1) | 0.74 s |
    | 1600x120 (r4, bw2 คือ 150%) | 1.33 s |
    | 2400x150 | 2.58 s |
  - สถานการณ์:
    - เปิดแอป: จอ Start มี placeholder จึงช้าตั้งแต่เปิด
    - ลากขยายหน้าต่าง: ค้างหนึ่งครั้งต่อทุกความกว้างที่หยุดเกิน 120 ms
    - Maximize/restore
    - Clear Results หรือยุบ/กาง input ที่ทำให้ความกว้างหรือความสูงเปลี่ยน
  - cache ใน `rounded_png.__dict__["cache"]` ช่วยได้เฉพาะขนาดที่เคยเจอ ซึ่งก็เป็นเหตุให้ test ที่ใช้ขนาดเดิมซ้ำไม่จับปัญหานี้ และ cache ยังโตไม่มีขีดจำกัด (หนึ่ง entry ต่อคู่ w,h แม้ entry ละแค่ 1–2 KB)
  - แนวทางแก้ (ส่ง `performance-engineer` ตาม CLAUDE.md):
    - ให้ `rounded_png` supersample เฉพาะสี่เหลี่ยมมุม (`radius + bw`) แล้วเขียนพิกเซลขอบตรงหรือเส้นประโดยตรงทีละแถวหรือคอลัมน์ ซึ่งจะเร็วขึ้นหลายสิบเท่าโดยภาพเหมือนเดิม
    - หรือสร้างเฉพาะมุมกับลายประหนึ่งช่วง แล้วต่อด้วย `PhotoImage.copy`/`put` แบบ tile
    - จำกัดขนาด cache เช่น LRU 32
- **[text_compare_tool_new.py:1260-1265, 1365-1371, 1402-1408, 1458] เรียก `apply_app_style` ซ้ำบน root เดิมแล้ว style ลูกเสีย ซึ่งขัด AC-60 ("เรียกซ้ำบน root เดิมได้")** qa-tester รายงาน FAIL ข้อนี้ใน T19 แล้ว ข้อนี้คือสาเหตุราก
  - กลไก: `originals = {}` เป็นตัวแปร local ที่สร้างใหม่ทุกครั้งที่เรียก ในการเรียกครั้งที่สอง
    1. `btn("TButton")` ทำให้ `originals["TButton"]` เป็น layout ที่ swap แล้ว (มี `tc.TButton` อยู่แทน `Button.border`)
    2. `btn("Accent.TButton", base="TButton")` หา `Button.border` ไม่เจอ จึงได้ layout ที่ชี้ `tc.TButton`
  - ผลกระทบ:
    - Accent, Outline, Toggle, ToggleOn, Dlg, DlgAccent, DlgOutline และ DlgDanger กลายเป็นภาพปุ่มขาวขอบเทา: ปุ่ม Compare ไม่เป็นสีน้ำเงิน แต่ตัวอักษรยังขาว จึงแทบมองไม่เห็น
    - `Path`/`PathCompact`/`Dlg.TEntry` ได้ภาพของ `TEntry`
    - `Dlg.Treeview.Heading` ได้ภาพหัวตารางของหน้าหลัก
    - Combobox ไม่โดน เพราะตั้ง layout เองทุก style
    - ใน production มีที่เรียกจุดเดียว (1562) ผู้ใช้จึงยังไม่เจอ แต่ harness หรือ test ที่สร้าง `TextComparisonApp` ซ้ำบน root เดิมจะเจอ
  - แนวทางแก้: เก็บ layout ต้นฉบับไว้บน root เช่น `root._tc_layouts` แบบเดียวกับ `_tc_images` หรือ swap จาก `style.layout(base)` เฉพาะตอนที่ยังมี `old` อยู่ ถ้าไม่มีให้แทน `"tc." + base` ด้วย key ของ style นั้น

## 🟡 Minor
- **[text_compare_tool_new.py:3752-3754] `FilterConfigDialog` ตั้ง `geometry(960·s x 680·s)` โดยไม่จำกัดตามขนาดจอ** ต่างจาก `FolderResultDialog` (3406) ที่ใช้ `min(…, sw - 40)`
  - สถานการณ์ (AC-36 / T13 ทดสอบ 1366x768 ที่ DPI 125/150%): ถ้า process รู้ DPI (exe หรือ manifest ของ python) ที่ 125% จะได้ 1200x850 px บนจอสูง 768 ทำให้ footer และปุ่ม "Save & close" ตกขอบจอ
  - dialog เป็น modal (`grab_set`) ผู้ใช้จึงต้องรู้ว่าต้องลากย่อเองก่อนกดบันทึกได้
  - ถ้าไม่รู้ DPI ที่ 1366x768 100% สูง 680 + title bar + taskbar ยังพอดีแบบเฉียดฉิว
  - แนวทางแก้: `min(round(960*sc), sw - 40)` x `min(round(680*sc), sh - 80)`
- **[text_compare_tool_new.py:3504, 3665] gutter เลขบรรทัดในหน้าต่าง Folder results กว้าง 6 ตัวอักษร จึงตัดเลข 7 หลักทิ้งแบบเงียบ ๆ**
  - `num.rjust(5) + " "` ของบรรทัด 1,234,567 คือ `"1234567 "` แต่ Text `width=6, wrap=NONE` แสดงได้แค่ `"123456"`
  - ผลกระทบ: ไฟล์ล้านบรรทัดขึ้นไป (เช่น CSV ใหญ่) จะแสดงเลขบรรทัดผิด ซึ่งเป็นจุดเสี่ยงที่ CLAUDE.md ระบุไว้ว่าเลขที่แสดงต้องตรงกับไฟล์จริง
  - ก่อน T18 เลขอยู่ในบรรทัดเดียวกับข้อความ (`f"{n:>7}: "`) จึงไม่ถูกตัด
  - แนวทางแก้: คำนวณ width ของ gutter จาก `len(str(max line number)) + 1` ตอน `_on_select` หรือตั้งอย่างน้อย 8
- **[text_compare_tool_new.py:3684-3707] `_handled` เป็น tuple ของ index ใน `self.shown` แต่ `_refresh_list` ไม่ reset ค่านี้**
  - สถานการณ์:
    1. เลือกแถว 0 (ไฟล์ A)
    2. พิมพ์ในช่องค้นหา รายการสร้างใหม่ด้วย iid `"0"`, `"1"`, … ชุดเดิม
    3. คลิกแถว 0 ซึ่งตอนนี้เป็นไฟล์ B
  - ถ้า Tk ไม่ส่ง `<<TreeviewSelect>>` ตอนลบแถวที่ถูกเลือก (ขึ้นกับรุ่น Tk) `curselection()` จะเท่ากับ `_handled` = `(0,)` ทำให้ `_on_select` ถูกข้าม
    - preview ยังแสดงไฟล์ A
    - "Open in main window" ใช้ `_current()` จึงเปิดไฟล์ B ให้ผลที่เห็นกับที่เปิดไม่ตรงกัน
  - ถ้า Tk ส่ง event นั้น ปัญหานี้ไม่เกิด แต่ preview จะว่างหลังพิมพ์ค้นหา
  - แนวทางแก้: ตั้ง `self._handled = ()` ใน `_refresh_list` (แก้ 1 บรรทัด ปลอดภัยทั้งสองกรณี)
- **[text_compare_tool_new.py:2436] ลายประ `dash=(3, 2)` ไม่คูณ scale** ที่ 150% ขอบหนา `px(1)` = 2 แต่ช่วงประยังเป็น 3/2 px ทำให้ลายถี่และดูทึบกว่า mockup ซึ่งขัด design §12.1 ที่ว่าระยะทุกค่าต้องคูณ `s`
  - แนวทางแก้: `dash=(self._px(3), self._px(2))`
- **[text_compare_tool_new.py:1197-1500] `apply_app_style` สร้างภาพ 84 ภาพตอนเปิดแอป ใช้เวลาประมาณ 1.1 s (100%) ถึง 1.6 s (150%)** (วัดด้วย stub เวลาของ Tk ยังไม่รวม) เมื่อรวมกับ placeholder ข้อ 🟠 ทำให้เปิดหน้าต่างแรกช้าขึ้นราว 2 วินาทีเทียบกับก่อน T16
  - แนวทางแก้: ข้อเดียวกับ 🟠 (supersample เฉพาะมุม) หรือสร้างภาพ dialog (`Dlg*`, `DlgSec*`) แบบ lazy ตอนเปิด dialog ครั้งแรก ให้ `performance-engineer` วัดจริงก่อน

## 🔵 Nit
- **[text_compare_tool_new.py:3326] `dialog_section` เป็นฟังก์ชันระดับ module ที่สร้าง widget** ขัด style ใน CLAUDE.md (ฟังก์ชันระดับ module ต้องไม่แตะ Tk) ควรย้ายไปเป็น staticmethod ของ dialog หรือ mixin
- **[text_compare_tool_new.py:1199-1210] `global FONT_UI_SEMIBOLD, …` ถูก rebind ตอนเครื่องไม่มี Segoe UI Semibold** ค่าคงที่ระดับ module จึงเปลี่ยนแบบถาวรตาม root แรก (ทางเดียว) ถ้าจะคงไว้ ให้เขียน comment ว่าตั้งใจ หรือเก็บไว้ใน `root._tc_fonts`
- **[text_compare_tool_new.py:3111-3121] ปุ่มใน Find dialog วางบน Toplevel พื้นเทาของระบบ** แต่ `btn()` ตั้ง `background=white` ไว้ใต้มุมโปร่ง (comment ที่ 1295-1296 บอกว่า "every button sits on a white surface") มุมปุ่มจึงเป็นจุดขาวบนพื้นเทา เกิดกับ Update/Delete/Add บนพื้น `#FAFBFC` ด้วยแต่แทบมองไม่เห็น
- **[text_compare_tool_new.py:1384-1387] `style.configure/map("Mode.Toolbutton", …)` เดิมไม่มีผลแล้ว** เพราะ Left/Mid/Right ตั้ง padding และ map เองทั้งหมด ลบได้
- **[text_compare_tool_new.py:3548-3559] `_auto_hide` ซ่อน/แสดง scrollbar ทั้งแนวตั้งและแนวนอนใน callback ของ scroll** เมื่อเนื้อหาพอดีขอบ การแสดงแถบหนึ่งทำให้อีกแนวล้น แล้ววนแสดง/ซ่อนสลับกันได้ (flicker loop แบบ autoscrollbar คลาสสิก) ยังไม่เห็นเกิดจริง ให้ QA ลองไฟล์ที่ยาวหรือกว้างพอดี pane
- **[text_compare_tool_new.py:3573, 3669-3677] Previous/Next ใน Folder results ไม่มีตัวบอก block ปัจจุบันแล้ว** (`current_diff` ไม่มีสี) ผู้ใช้เห็นแค่การเลื่อน ถ้า block อยู่ในจอเดียวกันจะดูเหมือนปุ่มไม่ทำงาน (mockup ไม่มี จึงเสนอให้ผู้ใช้ตัดสิน)
- **[text_compare_tool_new.py:3943-3953] `on_filter_select` เปิด Update/Delete ตอนเลือก แต่ไม่ปิดเมื่อ selection ว่าง** (ctrl-click ยกเลิกการเลือกใน `selectmode` extended) ปุ่มจึงยัง enabled แล้วกดได้ messagebox "No Selection" ไม่เสียข้อมูล แนวทางแก้: else-branch ที่ disable ทั้งคู่ ข้ออื่นใน `_on_compare_done` / `_show_in_main` (2808/2795) เรียก `_refresh_results_view()` ซ้ำหลัง `_render_results` (2833) ซึ่งซ้ำซ้อนเล็กน้อย

## Scope
- ไม่พบงานเกิน spec
- ส่วนที่เพิ่มนอกตาราง §12 เป็น helper ภายในที่ design อนุญาต (D2 ฉบับ 2026-12-23 ให้ทำตาม mockup Folder) ได้แก่:
  - `FileList` adapter
  - gutter และ `_preview_segments`
  - `_auto_hide`
  - `dialog_section`
  - `_rule_text`/`_refresh_filter_rules`
- `test_module_unchanged` ต้องมี `dialog_section` ใน allowlist ด้วย (ยังไม่ได้ตรวจไฟล์ test เพราะ qa-tester กำลังแก้)
