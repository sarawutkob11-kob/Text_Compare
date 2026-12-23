# Spec: ออกแบบ UX/UI ของ Text File Comparison Tool ใหม่ (แบบ B) -- Visual/Layout + พฤติกรรมใหม่ 3 ข้อ

> เขียนโดย: pm | สถานะ: **อนุมัติแล้ว 2026-12-22** (ผู้ใช้เลือกแบบ B และอนุมัติพฤติกรรมใหม่ 3 ข้อ)
> ไฟล์เป้าหมาย: `text_compare_tool_new.py` (บรรทัดอ้างอิงตามไฟล์ ณ ตอนเขียน spec)
> ภาพอ้างอิง (HTML mockup, ใช้ดูเป็นแนวทาง ไม่ใช่โค้ดที่ต้อง port ตรง ๆ) อยู่ใน `C:\Users\sarawut.s\AppData\Local\Temp\claude\s\328982341350\scratchpad\tc\project\`:
> `B-Start.dc.html` (B1 หน้าเริ่มต้น options ยุบ), `B-StartOptions.dc.html` (B2 options กาง), `B-Results.dc.html` (B3 หลัง compare ผลเต็มจอ), `Folder.dc.html` (FolderResultDialog), `Filters.dc.html` (FilterConfigDialog)
> หมายเหตุ: ไฟล์ใน scratchpad เป็นไฟล์ชั่วคราว อาจถูกล้าง; สาระสำคัญของแบบ B สรุปไว้ในส่วน "แนวคิดแบบ B" ด้านล่างแล้ว

## การตัดสินใจของผู้ใช้ 2026-12-22 (มีผลเหนือข้อความเดิมที่ขัดกัน)
- C1-C8 (design §12.10): **ผู้ใช้ยืนยันแล้ว 2026-12-23: C1 = radius dialog 6/8 ตาม mockup, C2 = ข้อความ UI ตาม mockup (ล็อกใน AC-5/10/24)**; C3-C8 **ยืนยันแล้ว (ผู้ใช้ยืนยัน 2026-12-23) ใช้ค่า default ตาม Q13** (AC-58, 60, 63, 67, 68 คงเดิม)
- Statistics เป็น **แท็บที่ 6** (แทนที่ dialog เดิม) -> Notebook มี 6 แท็บ; ข้อความ "5 แท็บ" ด้านล่างให้อ่านเป็น 6 ตาม AC-5 ที่แก้แล้ว
- FolderResultDialog ~~คงโครงเดิม~~ → (ผู้ใช้เปลี่ยน 2026-12-23) ทำให้เหมือน mockup Folder ทุกจุด **ยกเว้น chips สรุปสถานะ ซึ่งไม่มี** (ผู้ใช้ชี้ขาด 2026-12-23, ปิด Q14; ตรงกับ AC-12/AC-68): ตาราง File/Status/Diffs, preview สีแบบ mockup + gutter เลขบรรทัด; Match All/Any อยู่หน้าหลักเหมือนเดิม; ไม่เพิ่มบรรทัดข้อมูลไฟล์ (encoding/จำนวนบรรทัด/ขนาด) ใต้ช่องเลือกไฟล์

## เป้าหมาย
ทำให้แอปใช้งานง่ายขึ้นด้วยการจัดหน้าจอใหม่ตามแบบ B (progressive disclosure: เริ่มด้วยหน้าเรียบง่าย, ผลลัพธ์เต็มจอหลังเปรียบเทียบ) โดย **logic และโฟลว์การทำงานทั้งหมดเหมือนเดิม** ยกเว้น 3 พฤติกรรมใหม่ที่ผู้ใช้อนุมัติ (ดูหัวข้อถัดไป)
ผู้ได้ประโยชน์: ผู้ใช้ที่เปรียบเทียบไฟล์/โฟลเดอร์เป็นประจำ ซึ่งปัจจุบันต้องเลื่อนหน้าจอและเห็นตัวเลือกจำนวนมากพร้อมกัน

## แนวคิดแบบ B (ที่อนุมัติ)
**(ก) Progressive disclosure -- หน้าเริ่มต้น (B1)** แสดงเฉพาะ: mode (Two files / Two folders / One folder - pair by date), ช่องไฟล์ 2 ช่อง + Browse, ปุ่ม "Options - N active" (กดกาง/ยุบ) พร้อมบรรทัดสรุปตัวเลือกที่ไม่ใช่ default, ปุ่ม Compare
**Options กาง (B2)** แบ่งกลุ่ม: Compare + Columns / Sort / Filter / แถว Encoding + Output

**(ข) หลัง compare เสร็จ (B3)** ส่วน input + options ยุบเป็นแถบบรรทัดเดียว: ชื่อไฟล์เก่า -> ใหม่, encoding ที่ตรวจได้, "Options: N active", ปุ่ม "Change files & options" และ "Compare again"; ผลลัพธ์ขยายเต็มพื้นที่ที่เหลือ; แถบสรุป changed/removed/added + header warning; Notebook ผลลัพธ์จำนวนแท็บและลำดับเท่าเดิม (ปัจจุบันในโค้ดมี **5 แท็บ**: Summary, Differences, Unified Diff, Side by Side, Character Changes); status bar ติดขอบล่างเสมอ

**สไตล์:** ตาราง Differences ระบายสีทั้งแถว (ttk.Treeview tag) ไม่ใช่รายช่อง · เอา emoji ออกจากปุ่ม/แท็บ · ธีมสว่างชุดเดียวทั้งแอป (รวม FolderResultDialog เลิกธีมมืด) · ฟอนต์ Segoe UI (UI) / Consolas (เนื้อหา diff) · ไม่มี dark mode
**FolderResultDialog / FilterConfigDialog:** ใช้แนวตาม `Folder.dc.html` / `Filters.dc.html` แต่ **ไม่เอา** แถบนับจำนวนตามสถานะ (status count chips) ในหน้าโฟลเดอร์ และ **ไม่ย้าย** Match All/Any เข้า FilterConfigDialog (คงไว้ที่หน้าหลักในส่วน Filter)
**ไม่ทำ** ข้อ ค (ลด/รวมแท็บ)

## พฤติกรรมใหม่ 3 ข้อที่อนุมัติ (ข้อยกเว้นเดียวของ "ไม่เปลี่ยนพฤติกรรม")
1. ปุ่ม Compare disabled จนกว่าจะเลือก path ครบ (`_validate_inputs` เดิมยังคงอยู่เป็นด่านสุดท้าย ไม่แก้ logic ภายใน)
2. หลัง compare สำเร็จ ส่วน input/options ยุบอัตโนมัติ; กด "Change files & options" เพื่อกางกลับ
3. Options เริ่มต้นแบบยุบทุกครั้งที่เปิดโปรแกรม (ไม่จำสถานะข้ามการเปิดโปรแกรม)

## ขอบเขต (In scope)
- ปรับ `TextComparisonApp._create_*`, `_update_folder_layout`, `FolderResultDialog.__init__` (ส่วนจัดวาง/สี/ฟอนต์), `FilterConfigDialog.create_dialog_ui` และ `ttk.Style`
- เพิ่มค่าคงที่ style กลาง (ฟอนต์, สี, ระยะห่าง)
- แถบ "summary line" ของ options, แถบ input แบบยุบ (collapsed bar), ปุ่ม "Change files & options" / "Compare again" (Compare again = เรียก handler เปรียบเทียบเดิมด้วยค่าปัจจุบัน)
- เพิ่ม `tests/` สำหรับ AC กลุ่ม 1-3

## นอกขอบเขต (Out of scope)
- logic ระดับ module (บรรทัด 35-946): อ่านไฟล์/encoding, diff engine, filter/sort, export Excel/HTML/diff, ผลลัพธ์ของ `compare_files`, รูปแบบไฟล์ export, ข้อความ summary/report ที่เป็นข้อมูล
- การเปลี่ยนค่า default ของตัวเลือกใด ๆ (Inventory F) และโมเดล thread (worker ห้ามแตะ widget/`tk.Variable`; ผลกลับผ่าน `_q` + `_poll_queue`)
- ฟีเจอร์ใหม่อื่นนอกจาก 3 พฤติกรรมข้างต้น: จำค่า/path ล่าสุด, keyboard shortcut ใหม่, ตัวกรองสถานะ/status count chips ใน Folder Results, drag & drop, confirm ก่อน Clear, tooltip, dark mode, การลด/รวมแท็บ
- การลบ/ซ่อนฟีเจอร์ใด ๆ ออกจากการเข้าถึง (ทุกตัวเลือกใน Inventory ต้องยังเข้าถึงได้ผ่าน Options)
- ภาษา UI อื่น, installer, เปลี่ยนชื่อไฟล์หลัก/แยกไฟล์ (ใช้ `refactorer` แยกต่างหาก)

## ข้อจำกัด / สมมติฐาน
- standard library เท่านั้น (tkinter/ttk) ห้าม ttkbootstrap/customtkinter ฯลฯ; ใช้ ttk theme ที่มากับ Python (`vista`/`clam`) และปรับ `ttk.Style` ได้
- ข้อความ UI เป็นภาษาอังกฤษ
- build exe ด้วย PyInstaller ได้ ไม่พึ่งไฟล์ asset ภายนอก (ยังไม่มี `.spec`/คำสั่ง build ให้ถามผู้ใช้ตอนจะ build ห้ามเดา)
- ยังไม่มีโฟลเดอร์ `tests/`: AC แบบ [T] ให้ qa-tester สร้าง test ใหม่ (Tk root แบบ `withdraw()`, ไม่เรียก `mainloop`, mock `messagebox`; skip ถ้าเครื่องไม่มี display)
- ชื่อ attribute/ตัวแปรเดิมที่ logic/test อ้างถึง (`old_file_path`, `new_file_path`, `result`, `_snapshot_options`, `_validate_inputs`, `_set_busy`, `_run_bg`, `_q`, `_poll_queue`, `_export_excel`, `compare_btn`, `cancel_btn`, `export_btn`, `folder_btn`, `diff_tree`, `summary_text`, `unified_text`, `left_text`, `right_text`, `char_diff_text`, `notebook`, `filter_configs`, `build_side_by_side`, `configure_diff_tags`) ต้องคงชื่อและความหมายเดิม; attribute ใหม่ (สถานะยุบ/กาง, summary line, collapsed bar) ให้ architect กำหนดชื่อใน `docs/design.md` แล้ว test อ้างตามนั้น
- นิยาม "path ครบ" (พฤติกรรมข้อ 1): โหมด Two files / Two folders = ช่อง Original และ New ไม่ว่าง (หลัง strip); โหมด One folder (pair by date) = ช่องโฟลเดอร์เดียวไม่ว่าง; ตรวจเฉพาะ "ไม่ว่าง" การตรวจว่ามีอยู่จริง/ชนิดถูกต้องยังเป็นหน้าที่ `_validate_inputs` เดิม
- นิยาม "สำเร็จ" (พฤติกรรมข้อ 2): ผ่าน `_poll_queue` สถานะ done แล้ว render ผลได้; กรณี cancelled / error / `_validate_inputs` ไม่ผ่าน ไม่ยุบ (คงสถานะกางไว้ให้แก้ไขต่อได้)
- "Options - N active" = จำนวนกลุ่มตัวเลือกที่มีค่าไม่ใช่ default (นิยามที่แน่นอนให้ architect เขียนใน design.md; ต้องอ่านจากตัวแปรเดิม ไม่ใช้ state แยก)
- ค่าที่ตัดสินแทนผู้ใช้ (ใช้แบบไม่เปลี่ยนพฤติกรรม): คง "Multiple filters" และ "Filter by" ตามเดิม (ย้ายตำแหน่งได้แต่ต้องอยู่ใน Options และผูกตัวแปรเดิม); ปุ่ม "Select one folder" เลือกแล้วเริ่มเทียบทันทีเหมือนเดิม; minsize 1000x700 เหมือนเดิม; ขนาดเริ่มต้น 85% ของจอเหมือนเดิม

## ปัญหา UX ที่พบ (อ้างอิงเดิม) และแนวทางตามแบบ B
| # | ปัญหา | ทางแก้ตามแบบ B |
|---|---|---|
| P1 | ทั้งหน้าอยู่ใน `tk.Canvas` + scrollbar เดียว (1033-1067), Notebook สูงตายตัว (`height=14/16`) | เลิก canvas เลื่อนทั้งหน้า; ผลลัพธ์ขยายเต็มพื้นที่ที่เหลือ |
| P2 | ตัวเลือกทั้งหมดแสดงพร้อมกัน (1174-1289) | Options ยุบ/กาง + summary line |
| P3/P4 | ปุ่ม Export ซ้ำ 2 จุด (1344, 1374) และปุ่มในแท็บ Differences ไม่ถูก disable | ทุกจุดเรียก `_export_excel` เดียวกันและมี enabled/disabled state เดียวกัน |
| P5 | โหมดโฟลเดอร์กระจัดกระจาย (checkbox + radio scope + ปุ่ม Select one folder) | mode selector กลุ่มเดียว 3 ตัวเลือก (map กับ `folder_mode` + `folder_scope` เดิม) |
| P6 | label ย่อ "Del:", "Col:"; filter ที่ตั้งไว้ไม่แสดงบนหน้าหลัก | ใช้ label เต็ม; แสดงจำนวน filter ที่ตั้งไว้ใน Options (อ่านจาก `filter_configs`) |
| P7 | `Multiple filters` / `Filter by` ไม่มีผลต่อ `_snapshot_options` | คงไว้ตามเดิม (ตัดสินแล้ว); ไม่แก้ในงานนี้ ถ้าต้องการตรวจเป็นบั๊กให้ใช้ `debugger` แยกต่างหาก |
| P8 | ผลสรุป/encoding info อยู่ใต้ผลลัพธ์ | แถบสรุป + encoding info อยู่ใน collapsed bar; encoding เป็นข้อความ muted ไม่มีพื้นสี (C4, แก้ 2026-12-22 แทนสีเขียว/เหลืองเดิม; เนื้อหาข้อความเดิมคงอยู่) |
| P9 | status bar ต้อง scroll ลงไปดู | ตรึงที่ขอบล่างเสมอ |
| P11 | ฟอนต์ผสม (Arial/Segoe UI/Consolas) และ FolderResultDialog ธีมมืด | style กลาง ธีมสว่างชุดเดียว |
| P12 | FolderResultDialog: แถวรายการสูงตายตัว 190px, สถานะแยกด้วยสีอย่างเดียว | paned window ปรับขนาดได้; สถานะมีข้อความ/suffix นอกเหนือจากสี (ไม่เพิ่ม status count chips/ตัวกรองสถานะ) |
| P13 | FilterConfigDialog ขนาดตายตัว 800x600, ฟอร์มปนกัน, Update/Delete ไม่สื่อว่าต้องเลือกแถว | ฟอร์ม grid, ปรับขนาดได้, Update/Delete disabled จนเลือกแถว, label เปลี่ยนตามชนิด filter (UI text เท่านั้น), validation ใน `_current_config` เดิม, Match All/Any ยังอยู่ที่หน้าหลัก |

## Inventory ฟีเจอร์เดิม (checklist ว่าไม่หาย)
**A. ปุ่ม / action ในหน้าหลัก**: Browse (Original), Browse (New), Select one folder (เลือกแล้วเทียบทันที), Compare, Cancel, Export Differences to Excel (บน), Folder Results, Clear Results, Export to Excel (ในแท็บ Differences), Copy to Clipboard (Unified), Find (Unified), Next/Previous Difference (Side by Side), Statistics (Character Changes), Configure Filters; เพิ่มใหม่: Options toggle, Change files & options, Compare again
**B. แท็บผลลัพธ์ (6 แท็บ ตาม Q11)**: Summary, Differences (Treeview 8 คอลัมน์: #, Type, Old line, New line, Column, Old value, New value, Description + diff_count + header_note เตือนสี #9A3412), Unified diff, Side by side (2 pane ซิงก์ scroll, ไฮไลต์บล็อกปัจจุบัน), Character changes, Statistics (แท็บที่ 6 แทน Statistics dialog เดิม) และ File Encoding Information (เขียวถ้า encoding ตรงกัน, เหลืองถ้าต่างกัน)
**C. ตัวเลือก**: File Extension (combobox editable: .*, .txt, .log, .csv, .json, .xml, .html, .py, .js, .css, .md, .ini, .cfg); Compare folders + scope (Two folders / One folder); Ignore whitespace, Ignore case, Show line numbers, Context lines (0-10), Save diff to file, Diff format (unified/context/html); Detect changed columns + delimiter (`,` `;` tab `|` space `:` `~`, พิมพ์เองได้); Sorting: Enable, Sort by (Line/Number/Alpha/Column), Order, Col (1-50), Delimiter; Filtering: Enable, Filter by (Column/Contains/Regex), Multiple filters, Match (All/Any), Delimiter, Configure Filters; Encoding mode: Auto-detect / Same for both (1 combobox) / Separate (2 combobox), 13 encoding (พิมพ์เองได้)
**D. FilterConfigDialog**: Filter Type (Column/Line Contains/Regex), Column no./Regex, Condition (8 ค่า: equals, not_equals, contains, not_contains, starts_with, ends_with, greater_than, less_than), Filter Value, Case Sensitive, ตารางรายการ, Add/Update/Delete, Save & Close, Cancel, validation 4 แบบเดิม, modal (`grab_set`)
**E. FolderResultDialog**: header + สรุปจำนวนแบบข้อความเดิม (Compared/Identical/Different/Errors/Only in original/Only in new/Without a pair), เส้นทางโฟลเดอร์, search, รายการไฟล์ (สีตามสถานะ + suffix), เลือกไฟล์แล้วแสดง side-by-side, Previous/Next, Open in main window (และ double-click), F11 fullscreen, Escape ออกจาก fullscreen, ข้อความสถานะ error/unpaired/only_old/only_new
**F. ค่า default ที่ต้องคงเดิม**: extension ".*"; folder_mode False; folder_scope "two"; sorting off, sort_mode "line", order "asc", column 1, delimiter ","; filtering off, filter_mode "column", filter delimiter ",", multiple False, match "all"; ignore_whitespace False; ignore_case False; show_line_numbers True; context_lines 3; save_diff False; diff_format "unified"; detect_columns True; column_delimiter ","; encoding_mode "auto"; encodings "utf-8"; ขนาดหน้าต่างเริ่มต้น 85% ของจอ, minsize 1000x700
**G. พฤติกรรมอื่นที่ต้องคงอยู่**: `_on_closing` ระหว่างรัน, `_busy` กันกดซ้อน, ข้อความ error/validation ใน messagebox, ข้อความตัดผล (MAX_TREE_ROWS ฯลฯ), สีไฮไลต์ diff ใน `configure_diff_tags` (ปรับให้เข้ากับธีมสว่างได้ แต่ความหมาย added/removed/changed ต้องแยกแยะได้ชัดเหมือนเดิม)

## User stories
- ในฐานะผู้ใช้ ฉันต้องการเห็นหน้าเริ่มต้นที่เรียบง่าย (เลือกไฟล์แล้วกด Compare) เพื่อเริ่มงานได้เร็วโดยไม่ต้องอ่านตัวเลือกทั้งหมด
- ในฐานะผู้ใช้ ฉันต้องการให้ปุ่ม Compare ใช้ไม่ได้จนกว่าจะเลือกไฟล์/โฟลเดอร์ครบ เพื่อไม่ต้องเจอ error popup
- ในฐานะผู้ใช้ ฉันต้องการให้ผลลัพธ์ขยายเต็มจอหลังเปรียบเทียบ และกางกลับมาแก้ไฟล์/ตัวเลือกได้ เพื่ออ่านผลได้โดยไม่ต้องเลื่อนหน้า
- ในฐานะผู้ใช้ ฉันต้องการเห็นสรุปตัวเลือกที่ไม่ใช่ค่า default (เช่น "Filters: 2", "Sort: number desc") แม้ตอนยุบ เพื่อไม่ลืมว่าเปิดอะไรอยู่
- ในฐานะผู้ใช้ ฉันต้องการเห็นสถานะ/progress ที่ขอบล่างเสมอ เพื่อรู้ว่าโปรแกรมกำลังทำอะไร
- ในฐานะผู้ใช้โหมดโฟลเดอร์ ฉันต้องการเลือก mode (ไฟล์/สองโฟลเดอร์/หนึ่งโฟลเดอร์ตามวันที่) ในที่เดียว เพื่อไม่สับสน

## Acceptance criteria
วิธีตรวจ: [T] = pytest อัตโนมัติ (Tk root ซ่อนไว้ ไม่เรียก mainloop ไม่เปิด messagebox) · [V] = ตรวจด้วยตา/manual checklist (qa-tester บันทึกใน `docs/tasks.md`)

**กลุ่ม 1: ไม่เปลี่ยนพฤติกรรมเดิม**
- AC-1 [T]: Given ไฟล์ตัวอย่างใน `tmp_path` (utf-8, cp874, CSV, ไฟล์เหมือนกัน, ไฟล์ต่าง) When เรียก `compare_files` ด้วย options เดียวกันก่อน/หลังแก้ UI Then `stats`, `ops`, `A.lines`, `A.nums`, `B.lines`, `B.nums`, `header_note` เหมือนเดิมทุกค่า (golden test เขียนก่อนแก้ UI)
- AC-2 [T]: Given `git diff` ของ `text_compare_tool_new.py` When ตรวจฟังก์ชันระดับ module (บรรทัด 35-946) Then ไม่ถูกแก้ นอกจาก import เพิ่มที่จำเป็น (test เทียบ hash ของ source ฟังก์ชัน + code-reviewer)
- AC-3 [T]: Given สร้าง `TextComparisonApp` When อ่านค่าเริ่มต้นของตัวแปรทั้งหมดใน Inventory F Then ตรงกับค่าเดิมทุกตัว
- AC-4 [T]: Given ตั้งตัวเลือกทุกตัวเป็นค่าที่ไม่ใช่ default When เรียก `_snapshot_options()` Then dict มี key ชุดเดิม (old_path, new_path, enc_mode, enc_old, enc_new, enc_both, ignore_ws, ignore_case, context, sort_on, sort_mode, sort_order, sort_col, sort_delim, filter_on, filters, filter_delim, filter_match, col_delim) และค่าตรงกับที่ตั้ง
- AC-5 [T]: Given สร้างหน้าต่างหลัก Then ยังมี `compare_btn`, `cancel_btn`, `export_btn`, `folder_btn`, `diff_tree` (8 คอลัมน์เดิม), `summary_text`, `unified_text`, `left_text`, `right_text`, `char_diff_text`, `notebook`; และ `notebook` มี **6 แท็บ** ชื่อ `Summary, Differences, Unified diff, Side by side, Character changes, Statistics` ตามลำดับนี้ (ตัวพิมพ์ตาม C2; ไม่มี emoji) [แก้ 2026-12-22]

**กลุ่ม 2: ฟีเจอร์ไม่หาย**
- AC-6 [T]: Given หน้าต่างหลัก When ไล่ widget ทั้งหมด Then ทุกรายการใน Inventory A และ C เข้าถึงได้ (มี widget ผูกกับตัวแปร/command เดิม แม้อยู่ในส่วนที่ยุบ) -- qa-tester เขียน checklist เป็น test
- AC-7 [T]: Given ส่วน Options ยุบอยู่ When กาง (เรียก handler/invoke ปุ่ม Options) Then widget ตัวเลือกแสดง (`winfo_ismapped` หลัง `update`) และค่าที่ตั้งไว้ไม่ถูกรีเซ็ตเมื่อยุบแล้วกางซ้ำ
- AC-8 [T]: Given Sort/Filter เมื่อเปลี่ยน checkbox Enable Then ตัวเลือกย่อยเปิด/ปิดตามเดิม (`_on_sorting_toggle`, `_on_filtering_toggle`); Match All/Any อยู่ในส่วน Filter ของหน้าหลักและผูก `filter_match` เดิม (ไม่อยู่ใน FilterConfigDialog)
- AC-9 [T]: Given encoding_mode เปลี่ยนเป็น auto/same/separate Then combobox encoding มี 0/1/2 ตัวตามลำดับ และผูก `both_files_encoding` / `old_file_encoding` + `new_file_encoding` เดิม
- AC-10 [T]: Given mode selector 3 ตัวเลือก (Two files / Two folders / One folder - pair by date) When เลือกแต่ละตัว Then `folder_mode`/`folder_scope` ได้ค่าเท่ากับที่ checkbox+radio เดิมจะให้ (False/"two", True/"two", True/"one"), ป้ายและการแสดง/ซ่อนช่อง path เป็นข้อความตาม C2 [แก้ 2026-12-22; เดิม Folder:/Original Folder:/New Folder:/Original File:/New File:] และ `_validate_inputs` คืนค่าเหมือนเดิมทุกกรณี (mock `messagebox`)
- AC-11 [T]: Given `FilterConfigDialog` (root ซ่อน ไม่ `wait_window`) When add/update/delete ด้วยค่า valid และ invalid ทั้ง 4 แบบ (ไม่ระบุ pattern, ไม่ระบุ value, column ไม่ใช่ตัวเลข, regex ผิด) Then ผลต่อ `filter_configs` และข้อความ warning เหมือนเดิม และ `save_and_close` เขียน `main_app.filter_configs` เหมือนเดิม
- AC-12 [T]: Given `FolderResultDialog` ด้วย `fres` สังเคราะห์ครบสถานะ (diff, same, error, only_old, only_new, unpaired) Then หัว dialog เป็น `Folder comparison results` [แก้ 2026-12-22] และ รายการแสดงครบทุกแถวด้วยข้อความ/suffix เดิม, search กรองได้, เลือกแถว diff แล้วเติมทั้งสอง pane, `Open in main window` เรียก `_show_in_main`, และ **ไม่มี** widget แถบนับจำนวนตามสถานะ (status count chips) เพิ่มเข้ามา (ข้อความสรุปจำนวนเดิมยังอยู่)
- AC-13 [T]: Given `_set_busy(True)` Then Compare disabled, Cancel enabled; `_set_busy(False)` กลับกัน (Compare กลับเป็น enabled เฉพาะเมื่อ path ครบตาม AC-31); ปุ่ม Export ทุกจุดเป็น disabled เมื่อ `result` เป็น None หรือ total==0 หรือ busy และ enabled เมื่อมี diff
- AC-14 [T]: Given worker thread When `_run_bg` ทำงานด้วย func ทดสอบ Then ไม่มีการเรียก widget/`tk.Variable` จาก thread อื่น (func อ่านแค่ snapshot, ผลกลับผ่าน `_q`; code-reviewer ตรวจ closure ของ worker ไม่มี `.get()`/`.set()` ของ widget)
- AC-15 [T]: Given `_render_results` กับผลตัวอย่าง (มี diff / ไม่มี diff) Then ทุกแท็บถูกเติม, `diff_count_var` ข้อความเดิม, `header_note_var` แสดงเมื่อ header ต่าง, encoding info เขียวเมื่อ encoding เท่ากันและเหลืองเมื่อต่าง, `_clear_results` ล้างทุกอย่างและตั้ง status "Ready"
- AC-16 [T]: Given Next/Previous Difference เมื่อมีหลายบล็อก Then ดัชนีวนรอบและ tag `current_diff` ย้ายตามเดิม (ทั้งหน้าหลักและ FolderResultDialog)
- AC-17 [T]: Given ใส่ข้อความสถานะ progress/done/cancelled/error ลง `_q` เมื่อ `_poll_queue` ทำงาน Then status/progress อัปเดตและ `_busy` กลับเป็น False เหมือนเดิม (mock messagebox)

**กลุ่ม 3: Layout แบบ B**
- AC-18 [T]: Given หน้าต่างหลักที่ minsize 1000x700 และขนาด ~1161x652 (จอ 1366x768) Then ไม่มี `tk.Canvas` ที่ห่อ UI ทั้งหน้า และ Compare, Cancel, status bar, progress bar มี `winfo_ismapped()` และอยู่ในพื้นที่หน้าต่าง (`winfo_rooty + height <= root bottom`) ทั้งตอน Options ยุบและกาง [แก้ 2026-12-22: ตอน idle Cancel และ progress bar **ไม่ map**; ตอน busy map ทั้งคู่และอยู่ในหน้าต่างแม้ status ยาว -- ดู AC-65]
- AC-19 [T]: Given ผลลัพธ์แสดงอยู่ When ขยายหน้าต่าง Then `notebook` สูงขึ้น (ไม่ตายตัว `height=14/16`) และ status bar ยังติดขอบล่าง
- AC-20 [T]: Given เปิดแอปใหม่ (สร้าง `TextComparisonApp`) Then หน้าเริ่มต้นแสดงเฉพาะ mode selector, ช่อง path + Browse, ปุ่ม "Options - N active" และ Compare; ส่วน Options (Compare+Columns / Sort / Filter / Encoding+Output) ไม่ถูก map (`winfo_ismapped()` False) และไม่มีแท็บผลลัพธ์/แถบสรุปให้เห็นก่อนมีผล หรือแสดงเป็นสถานะว่างตามที่ architect ออกแบบ [แก้ 2026-12-22: Cancel/progress ไม่ map ตอน idle]
- AC-21 [T]: Given Options ยุบ When ตั้งตัวเลือกให้ไม่ใช่ default (เช่น sort number desc, filter 2 ข้อ) Then บรรทัดสรุปและเลข N ใน "Options - N active" แสดงค่าตรงกับตัวแปรเดิมทันที และกลับเป็นข้อความ default/N=0 เมื่อตั้งคืน default
- AC-22 [T]: Given ปุ่ม Export ทุกจุด Then เรียก `_export_excel` เดียวกัน (ไม่มี logic ซ้ำ) และ `_export_excel` ยังมี guard "Run a comparison first." เดิม
- AC-23 [T]: Given หน้าต่างหลัก, FolderResultDialog, FilterConfigDialog When walk widget tree Then ไม่มี literal `font=("Arial", ...)` กระจาย, ใช้ฟอนต์ Segoe UI / Consolas จากค่าคงที่/style กลาง, ใช้ชุดสีธีมสว่างเดียวกัน (FolderResultDialog ไม่มีสีธีมมืดเดิม #34495E/#2C3E50/#8E44AD), และไม่มี emoji ในข้อความปุ่ม/แท็บ
- AC-24 [T]: Given `FilterConfigDialog` ก่อนเลือกแถว Then Update และ Delete disabled; หลังเลือกแถว enabled; เปลี่ยนชนิด filter แล้ว label/placeholder ของช่อง pattern เปลี่ยนเป็นข้อความตาม C2 ของแต่ละชนิด [แก้ 2026-12-22]; `resizable` True; ยังเป็น modal (`grab_current`)
- AC-25 [T]: Given เปิดและปิดหน้าต่างทั้งสามแบบบน root ซ่อน Then ไม่มี exception; ปิดหน้าต่างหลักระหว่าง busy ยังตั้ง `_cancel` และ `destroy` ได้ (`_on_closing` เดิม)
- AC-26 [T]: Given `_render_results` ด้วยผลที่มี changed/removed/added Then `diff_tree` กำหนด tag ตามชนิดแถว (changed/removed/added) ครบ และทุกแถวที่ถูกใส่มี tag ตามชนิดของมัน (ระบายทั้งแถวผ่าน `tag_configure` ไม่ใช่รายช่อง) พร้อม background/foreground ใน tag_configure ไม่ว่าง

**กลุ่ม 4: พฤติกรรมใหม่ 3 ข้อ**
- AC-27 [T]: (พฤติกรรมข้อ 3) Given สร้าง `TextComparisonApp` ใหม่ทุกครั้ง (รวมสร้างซ้ำหลังเคยกางใน instance ก่อนหน้า) Then สถานะ Options เป็นยุบเสมอ และไม่มีการอ่าน/เขียนไฟล์เก็บสถานะ (ตรวจว่าไม่มีการสร้างไฟล์ใหม่ใน cwd/`tmp_path`)
- AC-28 [T]: Given Options ยุบอยู่ When กดปุ่ม "Options - N active" Then Options กาง; กดอีกครั้ง Then ยุบ (toggle)
- AC-29 [T]: (พฤติกรรมข้อ 1) Given เปิดแอปใหม่ที่ช่อง path ว่าง Then `compare_btn` state เป็น disabled
- AC-30 [T]: (พฤติกรรมข้อ 1) Given โหมด Two files When ใส่ path ช่อง Original อย่างเดียว Then Compare ยัง disabled; ใส่ทั้งสองช่อง Then enabled; ใส่ช่องแล้วลบกลับเป็นว่างหรือมีแต่ช่องว่าง (whitespace) Then disabled อีกครั้ง; โหมด Two folders เหมือนกัน; โหมด One folder ใช้ช่องเดียวเพียงพอให้ enabled
- AC-31 [T]: (พฤติกรรมข้อ 1) Given path ครบแต่ไม่มีอยู่จริง (ใน `tmp_path`) When เรียก compare handler Then `_validate_inputs` ยังทำงานเดิมและคืนผล/ข้อความ error เหมือนเดิม (mock messagebox) -- ปุ่มที่ enabled ไม่ได้แปลว่า path ถูกต้อง; และเมื่อเปลี่ยน mode ค่า enabled/disabled คำนวณใหม่ตาม path ที่ครบของ mode ใหม่
- AC-32 [T]: (พฤติกรรมข้อ 2) Given path ถูกต้อง (ไฟล์ตัวอย่างใน `tmp_path`) และ Options กางอยู่ When compare สำเร็จ (ป้อนผลผ่าน `_q`/`_poll_queue` หรือรัน `_run_bg` จริงแล้ว pump `update()`) Then ส่วน input + options ยุบ (ไม่ map), collapsed bar map แสดงชื่อไฟล์เก่า -> ใหม่, encoding ที่ตรวจได้, "Options: N active", ปุ่ม "Change files & options" และ "Compare again", และ `notebook` map แสดงผล
- AC-33 [T]: (พฤติกรรมข้อ 2) Given compare ไม่สำเร็จ (cancelled, error, หรือ `_validate_inputs` ไม่ผ่าน) Then ส่วน input/options ไม่ถูกยุบอัตโนมัติ
- AC-34 [T]: (พฤติกรรมข้อ 2) Given หลัง compare สำเร็จและยุบอยู่ When กด "Change files & options" Then ส่วน input/options กางกลับ ค่าของ path และตัวเลือกทั้งหมดไม่ถูกรีเซ็ต และ `result`/ผลลัพธ์เดิมยังแสดงอยู่จนกว่าจะ compare ใหม่หรือ Clear Results
- AC-35 [T]: Given หลัง compare สำเร็จ When กด "Compare again" Then เรียกการเปรียบเทียบเดิมด้วย `_snapshot_options()` จากค่าปัจจุบัน (ไม่ใช้ผลที่ cache), ปุ่มถูก disable ระหว่าง busy ตาม AC-13 และไม่เปิดการเปรียบเทียบซ้อนเมื่อ `_busy` เป็น True

**กลุ่ม 5: ตรวจด้วยตา [V] (ตรวจบน exe ที่ build ใหม่ด้วย)**
- AC-36 [V]: เปิดแอปที่ 1366x768 และ 1920x1080 และ DPI scaling 125%/150% (Windows): ไม่มีข้อความถูกตัด, ปุ่มไม่ซ้อนทับ, ตัวอักษรอ่านได้ ทั้งหน้า B1, B2, B3, FolderResultDialog, FilterConfigDialog
- AC-37 [V]: flow เต็ม: เลือกสองไฟล์ -> Compare -> ผลเต็มจอ -> ดูทั้ง 6 แท็บ -> Next/Prev -> Find -> Copy -> Export Excel -> Change files & options -> Compare again -> Clear ได้โดยไม่ต้อง scroll หน้าหลัก
- AC-38 [V]: flow โฟลเดอร์ทั้งสองโหมด -> Folder Results -> เลือกไฟล์ -> Open in main window ได้ครบ และรู้สถานะแต่ละไฟล์โดยไม่พึ่งสีอย่างเดียว
- AC-39 [V]: flow Sort + Filter (เพิ่ม/แก้/ลบ filter, Match All/Any ที่หน้าหลัก) -> Compare ผลตรงกับเวอร์ชันเดิมบนไฟล์ตัวอย่างเดียวกัน
- AC-40 [V]: ระหว่างรัน (ไฟล์ใหญ่) เห็น progress/status ตลอด, กด Cancel ได้, หน้าจอไม่ค้าง
- AC-41 [V]: สีแถวใน Differences และไฮไลต์ added/removed/changed/ตัวอักษรที่เปลี่ยน แยกแยะได้ชัดบนธีมสว่าง; ผู้ใช้ 1 คนหาปุ่ม Export และตัวเลือก Sort/Filter/Encoding เจอภายใน 10 วินาทีโดยไม่ได้รับคำแนะนำ
- AC-42 [V]: build exe ด้วย PyInstaller (ตามคำสั่งที่ผู้ใช้ให้) แล้วเปิดตรวจด้วยตา หน้าตาและพฤติกรรม 3 ข้อเหมือนการรันจาก `.py`

**กลุ่ม 6: Robot Framework UI tests** (เพิ่ม 2026-12-22 ตามที่ผู้ใช้อนุมัติ; [R] = ตรวจด้วย Robot Framework รันแอปจริงในโปรเซสเดียวกัน)

เป้าหมาย: ทดสอบโฟลว์ UI ของแบบ B ด้วย Robot Framework เพื่อลดงานตรวจด้วยตา (ไม่แทน [V] ทั้งหมด) อ้างอิง pattern จาก `../database_connect_gui/robot_tests/` (`DBConnectorLibrary.py`, `testcases/*.robot`, `README.md`): keyword library Python ที่ import โปรแกรมแล้วขับ widget ในโปรเซสเดียวกัน (invoke ปุ่ม, set ตัวแปร, `root.update`), patch messagebox/filedialog ให้ test ตอบแทน, ใช้โฟลเดอร์ชั่วคราวแยก, screenshot หน้าต่างเป็นหลักฐาน

- AC-43 [R]: Given repo When ตรวจโครงสร้าง Then มี `text_compare/robot_tests/TextCompareLibrary.py`, `text_compare/robot_tests/testcases/*.robot` และ `text_compare/robot_tests/README.md` (บอกวิธีติดตั้ง `pip install robotframework`, วิธีรัน, วิธีอ่านผล/screenshot)
- AC-44 [T]: Given `robotframework` เป็น dependency สำหรับทดสอบเท่านั้น When ตรวจ `text_compare_tool_new.py` Then ไม่มี import `robot`/`robotframework` และ `TextCompareLibrary` ไม่ถูก import จากแอป (แอปยังใช้ standard library อย่างเดียว ไม่ติดไปกับ exe)
- AC-45 [R]: Given test isolation When รันทุก test case Then ใช้ไฟล์ตัวอย่างที่ library สร้างขึ้นเองในโฟลเดอร์ชั่วคราว (ข้อมูลปลอม เลขบัญชีปลอม) และลบทิ้งตอนจบ, ไม่อ่านไฟล์ข้อมูลจริงของผู้ใช้, ไม่เรียก `mainloop()` ค้าง (pump ด้วย `update()` พร้อม timeout), `messagebox`/`filedialog` ถูก patch ทุกจุดที่แอปเรียก (test ตอบแทนและบันทึกข้อความที่ถูกเรียกไว้ตรวจได้), และไม่เขียนไฟล์ใดนอกโฟลเดอร์ชั่วคราว/`robot_tests/results`
- AC-46 [R]: (โฟลว์ 1) Given เปิดโปรแกรมใหม่ Then ส่วน Options ยุบ (ไม่ map), ปุ่ม Compare disabled
- AC-47 [R]: (โฟลว์ 2) Given เลือกไฟล์ Original และ New ครบ (ไฟล์ตัวอย่างที่มีจำนวนบรรทัดต่างที่ทราบค่า) When ตรวจ Then Compare enabled; When กด Compare จนเสร็จ Then input/options ยุบ, collapsed bar แสดงชื่อไฟล์/จำนวน Options active และแถบสรุปตรงกับ stats ที่คาดไว้ (added/removed/changed), จำนวนแถวใน Differences ตรงกับจำนวนที่คาดไว้
- AC-48 [R]: (โฟลว์ 3) Given compare สำเร็จและยุบอยู่ When กด "Change files & options" Then input/options กางกลับ ค่า path ไม่ถูกรีเซ็ต; When กด "Compare again" Then เปรียบเทียบใหม่สำเร็จและยุบอีกครั้ง
- AC-49 [R]: (โฟลว์ 4) Given Options ยุบ/กางอยู่ When เปลี่ยนตัวเลือก (เช่น ignore whitespace) Then บรรทัดสรุปและเลข "N active" เปลี่ยนตาม และกลับเป็นเดิมเมื่อตั้งคืน default
- AC-50 [R]: (โฟลว์ 5) Given มีผล diff When สั่ง Export Excel โดยให้ filedialog ตอบ path ในโฟลเดอร์ทดสอบ Then ไฟล์ `.xlsx` ถูกสร้างที่ path นั้น และเปิดด้วย `zipfile` ได้ (มีไฟล์ภายในตามโครงสร้าง xlsx เช่น `[Content_Types].xml`)
- AC-51 [R]: (โฟลว์ 6) Given โหมด Two folders ด้วยโฟลเดอร์ตัวอย่างที่มีไฟล์ครบสถานะที่ทราบ (เช่น same, diff, only_old, only_new) When Compare Then `FolderResultDialog` เปิดและแสดงรายการไฟล์พร้อมสถานะตรงกับที่คาดไว้
- AC-52 [R]: (โฟลว์ 7) Given มีผลแสดงอยู่และ input/options ยุบ When กด Clear Results Then ผลถูกล้าง, status กลับเป็น "Ready" และ input/options กางกลับ (ตามข้อเสนอ Q12-ข ที่ผู้ใช้ยังไม่ปฏิเสธ; ถ้าผู้ใช้ตัดสินใจต่างไป ให้แก้ AC นี้ตามนั้น)
- AC-53 [R]: (โฟลว์ 8) Given ไฟล์ใหญ่ที่ library สร้างขึ้น (ใหญ่พอให้ยัง busy เมื่อกด Cancel) When กด Compare แล้ว Cancel ระหว่างรัน Then หน้าต่างไม่ค้าง (กลับสู่ไม่ busy ภายใน timeout ที่กำหนด), Compare enabled อีกครั้ง, input/options ไม่ยุบ (ตาม AC-33)
- AC-54 [R]: Given test case ทุกข้อ When จบ (ทั้งผ่านและไม่ผ่าน) Then มี screenshot หน้าต่างแนบใน output ของ robot (ใน `results/` และอ้างจาก `log.html`) อย่างน้อย 1 ภาพต่อ test case ในจุดสำคัญ (หลัง action หลัก) เพื่อช่วยลดงานตรวจด้วยตา
- AC-55 [R]: Given รันจาก `text_compare/` ด้วย `python -m robot --outputdir robot_tests/results robot_tests/testcases` Then test ทั้งชุดผ่านและสร้าง `report.html`/`log.html`/`output.xml` ใน `robot_tests/results/`
- AC-56 [T]: Given git When ตรวจ Then `robot_tests/results/` ไม่ถูก commit -- ข้อกำหนดให้ developer เพิ่ม `.gitignore` (เสนอ `robot_tests/results/` ใน `text_compare/.gitignore`; spec นี้ไม่แก้ไฟล์นอก `docs/spec.md` เอง) และตรวจว่า `git status`/`git check-ignore robot_tests/results/log.html` ยืนยันว่าถูก ignore
- AC-57 [R]: Given AC-28 ถึง AC-35 (พฤติกรรมใหม่ 3 ข้อ) Then Robot suite ไม่แทน pytest ที่มีอยู่ -- `python -m pytest tests -q` ยังต้องผ่านเหมือนเดิม และ [V] AC-36 ถึง AC-42 ยังต้องตรวจด้วยตาบน exe

**กลุ่ม 7: ตรงตาม mockup (เพิ่ม 2026-12-22; ตาม design §12 / T16-T19)**
- AC-36 ถึง AC-42 [V]: ถือว่าครอบคลุมจอทั้ง 6 แท็บและ dialog ตามที่ตกลงกันนี้
- AC-58 [T]: ค่า `FONT_*`/`COLOR_*` ตรงกับ token ใน design §12.1 และฟอนต์ semibold ใช้ "Segoe UI Semibold" (หรือ bold เมื่อเครื่องไม่มีฟอนต์นี้)
- AC-59 [T]: `rounded_png` คืน PNG ขนาดที่ขอ ซึ่งพิกเซลมุมโปร่ง/กึ่งโปร่งตาม radius ขอบเป็นสีที่ขอเฉพาะด้านที่ระบุ และ dash เป็นลาย on/off
- AC-60 [T]: `apply_app_style` สร้าง image element ของ ปุ่ม, Entry, Combobox, Spinbox, แท็บ, หัวตาราง, segment และ badge ครบทุก state (§12.2) โดยขนาดภาพ scale ตาม `ui_scale` และเรียกซ้ำบน root เดิมได้โดยไม่ error
- AC-61 [T]: ปุ่ม mode 3 ตัวใช้ style Left/Mid/Right `.Mode.Toolbutton` วางติดกัน และค่า `folder_mode`/`folder_scope` ยังเป็นไปตาม AC-10
- AC-62 [T]: `options_badge` เป็น label แยก ข้อความ `"N active"` ตรงกับ `summarize_options` และคลิกแล้ว toggle; `options_toggle_btn` ข้อความ `"▸ Options"`/`"▾ Options"` และสลับ style Toggle/ToggleOn
- AC-63 [T]: แท็บที่ 6 "Statistics" แสดงข้อความเดียวกับ `_char_statistics_text()` เติมเฉพาะเมื่อเปิดแท็บ และล้างเมื่อ render ใหม่หรือ Clear; ปุ่ม Statistics เปิดแท็บนี้ และไม่มีผลแล้วขึ้นข้อความเดิม
- AC-64 [T]: input card อยู่กลางและกว้างไม่เกิน 880×s (ยุบ) หรือ 1040×s (กาง) คลาดได้ ±1 px; ตอนกางช่องไฟล์สองช่องอยู่แถวเดียวกันกว้างเท่ากัน และตอนยุบซ้อนกัน; label อยู่เหนือ field
- AC-65 [T]: idle ไม่ map Cancel/progress; busy map ทั้งคู่และอยู่ในหน้าต่างแม้ status ยาว; จบงานแล้ว progress ยังอยู่และ Cancel ซ่อน
- AC-66 [T]: placeholder ในช่อง path เป็น overlay label ซึ่ง `old_file_path`/`new_file_path` ยังว่าง และ Compare ยัง disabled
- AC-67 [T]: collapsed bar มีตัวคั่น "|" และ encoding เป็นข้อความ muted ไม่มีพื้นสี; results bar ใช้ style ตาม §12.5 และมีปุ่ม D5 ครบ
- AC-68 [T]: dialog ทั้งสองใช้ token ของ §12.6/§12.7 ไม่มี chips และไม่มี Match และ Update/Delete disabled จนกว่าจะเลือกแถว
- AC-69 [R]: harness ของ T19 สร้างภาพคู่ mockup/แอปของ 5 จอที่ขนาด logical ตาม mockup (คิด DPI แล้ว) ลงใน `robot_tests/results/visual/`
- AC-70 [V]: checklist ต่อจอใน T19 ผ่านทุกข้อ และผู้ใช้อนุมัติภาพคู่

รวม 70 AC (T = 48, V = 8, R = 14)

## คำถามที่ยังเปิดอยู่
- Q9: คำสั่ง build exe ของ PyInstaller ที่ใช้ (ไม่มี `.spec` ใน repo) และให้ agent build เองหรือไม่ -- ให้ถามผู้ใช้ตอนจะ build
- Q11: **ปิดแล้ว 2026-12-22** ผู้ใช้เลือก 6 แท็บ (Statistics เป็นแท็บที่ 6) -- ดู AC-5, AC-63
- Q13: C1-C8 (design §12.10) -- **ปิดแล้ว: ผู้ใช้ยืนยัน 2026-12-23** C1 radius dialog 6/8 ตาม mockup; C2 ข้อความ UI ตาม mockup (ล็อกใน AC-5/10/24); C3-C8 ยืนยันแล้วตามค่าด้านล่าง: C3 ตัวเลข stats bar เป็น 600; C4 encoding ใน collapsed bar เป็น muted ไม่มีพื้นสี (AC-67); C5 checkbox/radio วัดจาก PNG; C6 state hover/pressed/focus/selected ตาม design; C7 ไม่ใช้ SideBySide.dc.html; C8 แสดง "N%" ข้าง progress
- Q14 (**ปิดแล้ว 2026-12-23**): ผู้ใช้ชี้ขาด FolderResultDialog **ไม่มี chips** สรุปสถานะ -- คง AC-12 และ AC-68 ตามเดิม, หัวไฟล์แก้ให้ตรงแล้ว; T18b ทำต่อได้
- Q12 (ช่องว่างที่ requirement ไม่ครอบคลุม; spec ระบุค่าเริ่มต้นที่เสนอ ผู้ใช้แก้ได้):
  - (ก) โหมดโฟลเดอร์: compare สำเร็จแล้วผลอยู่ใน FolderResultDialog -- ให้ส่วน input/options ยุบด้วยหรือไม่ (เสนอ: ยุบเหมือนโหมดไฟล์เมื่อ "done" สำเร็จ และ collapsed bar แสดงชื่อโฟลเดอร์แทนชื่อไฟล์)
  - (ข) กด "Clear Results": ให้ส่วน input/options กางกลับหรือไม่ (เสนอ: กางกลับ เพราะไม่มีผลให้ดูแล้ว)
  - (ค) ปุ่ม "Select one folder" ที่เริ่มเทียบทันทีเมื่อ Compare ยัง disabled: เสนอให้ปุ่มนี้ใช้ได้ตลอด (เพราะเลือกโฟลเดอร์แล้วเริ่มเทียบเอง ตามพฤติกรรมเดิมที่คงไว้) ตกลงตามนี้ได้ไหม
