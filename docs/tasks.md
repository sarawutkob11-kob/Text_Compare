# Tasks: UI/UX แบบ B

> สถานะ: `[ ]` ยังไม่เริ่ม, `[~]` กำลังทำ, `[x]` เสร็จและ test ผ่าน, `[!]` ติดปัญหา
> อ้างอิง: `docs/spec.md`, `docs/design.md` (เลขหัวข้อ § ด้านล่างชี้ไป design.md)
> คำสั่ง test: `python -m pytest tests -q` (รันจาก `text_compare/`) · test ทุกตัวสร้างไฟล์ใน `tmp_path` เท่านั้น ห้ามเรียก `mainloop()` และ mock `messagebox`/`filedialog` ทุกครั้ง
> ทุก task หลัง T2 ต้องรัน test ทั้งชุด (รวม T1/T2) ให้ผ่านก่อนปิด task
> ⚠ = task แตะ thread / event loop / busy state หนัก ให้หัวหน้าเรียก `developer` ด้วย model opus

- [x] T1: Golden test ของ logic + baseline hash (ทำก่อนแตะ source)
  - ผู้ทำ: qa-tester (ห้ามแก้ `text_compare_tool_new.py`)
  - ไฟล์: `tests/conftest.py`, `tests/golden/compare_golden.json`, `tests/golden/module_hashes.json`, `tests/test_logic_golden.py`, `tests/test_module_unchanged.py`
  - ทำอะไร:
    - conftest: fixture `tk_root` ที่ skip เมื่อเกิด TclError/ไม่มี display, fixture `app`, mock messagebox/filedialog (§2)
    - สร้างไฟล์ตัวอย่างใน `tmp_path` 5 ชุด ได้แก่ utf-8, cp874 ไทย, CSV ที่มี header ต่างกัน, ไฟล์เหมือนกัน และไฟล์ต่าง แต่ละชุดรันกับ options หลายแบบ (default, ignore ws/case, sort number desc, filter column, encoding same/separate)
    - บันทึก `stats`, `ops`, `A.lines/nums`, `B.lines/nums`, `header_note` ลง golden JSON โดยสร้างจากโค้ด**ปัจจุบัน** แล้ว test เทียบกับ golden ต้องผ่านบนโค้ดเดิม
    - เขียนสคริปต์สร้างไฟล์ตัวอย่างให้ได้ผลเหมือนกันทุกครั้ง ไม่ใช้ไฟล์ข้อมูลจริงของผู้ใช้
    - hash test: ใช้ `ast` ไล่ top-level node ทุกตัวที่อยู่ก่อน `class TextComparisonApp` (def/class/assign รวมค่าคงที่ `MAX_*`, `AUTO_ENCODINGS`, `_DATE_RE`, `_TYPE_STYLE`) แล้ว hash `ast.get_source_segment` แยกตามชื่อลง `module_hashes.json`
      - ชื่อใน golden ต้องมีอยู่และ hash ตรงทุกตัว
      - ชื่อใหม่ที่ไม่อยู่ใน golden อนุญาตเฉพาะ allowlist ใน §3: `FONT_*`, `COLOR_*`, `PAD`, `paths_complete`, `compare_hint`, `delim_label`, `summarize_options`, `apply_app_style`
      - import อนุญาตเพิ่มได้เฉพาะ `tkinter.font`
  - AC ที่ครอบคลุม: AC-1, AC-2

- [x] T2: Characterization test ของ GUI บนโค้ดเดิม
  - ผู้ทำ: qa-tester (ห้ามแก้ source)
  - ไฟล์: `tests/test_gui_characterization.py`
  - ทำอะไร: เขียน test ที่ผ่านบนโค้ดเดิม และต้องผ่านต่อหลังแก้ UI โดยอ้างแค่ attribute ที่ design §5.1 ระบุว่าคงอยู่
    - ค่า default ของ Inventory F ทุกตัว (AC-3)
    - `_snapshot_options()` หลังตั้งค่าที่ไม่ใช่ default ต้องได้ key ชุดเดิมและค่าตรง (AC-4)
    - ตาราง `_validate_inputs` ตั้ง `folder_mode`/`folder_scope`/path ตรง ๆ ครบ 3 โหมด x (ว่าง / ไม่มีอยู่จริง / ถูกต้อง) แล้วบันทึกค่าที่คืนและข้อความ messagebox (AC-10, AC-31 ส่วน validate)
    - FilterConfigDialog: add/update/delete ด้วยค่า valid และ invalid ครบ 4 แบบ แล้วตรวจ `save_and_close` (AC-11)
    - `_run_bg` กับ func ทดสอบที่ตรวจ `threading.current_thread()` และไม่แตะ Tk (AC-14)
    - `_render_results` ทั้งกรณีมี diff และไม่มี diff: `diff_count_var` ข้อความเดิม, `header_note_var`, สีของ `encoding_info_text` เขียว/เหลือง และ `_clear_results` ตั้ง status "Ready" (AC-15)
    - `_goto_next_diff`/`_goto_prev_diff` วนรอบและ tag `current_diff` ย้ายตาม (AC-16 หน้าหลัก)
    - ใส่ progress/done/cancelled/error ลง `_q` แล้วเรียก `_poll_queue()` ตรง ๆ ตรวจว่า `_busy` กลับเป็น False (AC-17)
    - **ห้าม assert สิ่งที่ task ถัดไปตั้งใจเปลี่ยน** (ไม่เช่นนั้น T2 จะ fail ตั้งแต่ T4/T7)
      - `compare_btn` enabled หลัง `_set_busy(False)` หรือหลัง "done" (พฤติกรรมข้อ 1 เปลี่ยนเรื่องนี้)
      - ข้อความแท็บหรือปุ่มที่มี emoji
      - ตำแหน่ง pack ของ `encoding_info_frame` เทียบกับ `_status_frame`
      - font family ใด ๆ
      - widget ที่จะถูกลบ (`canvas`, `scope_frame`, checkbox Compare folders)
      - ข้อความใน `diff_count_var`/`header_note_var`/encoding info ยัง assert ได้ เพราะต้องคงเดิม
  - AC ที่ครอบคลุม: AC-3, AC-4, AC-10 (ส่วน validate), AC-11, AC-14, AC-15, AC-16, AC-17

- [~] T3: ค่าคงที่ style + helper ระดับ module (ยังไม่ต่อเข้า UI)
  - ไฟล์: `text_compare_tool_new.py` (บล็อกใหม่หลัง `compare_files` + `import tkinter.font as tkfont`), `tests/test_ui_helpers.py`
  - ทำอะไร:
    - เพิ่ม `FONT_*`, `COLOR_*`, `PAD`, `paths_complete`, `compare_hint`, `delim_label`, `summarize_options` ตาม §3.1-3.3 และ `apply_app_style` ตาม §3.4 (สร้างฟังก์ชันไว้ แต่ยังไม่เรียกใน `__init__`)
    - unit test (ไม่ต้องใช้ Tk) ครอบคลุม
      - `paths_complete` กับ whitespace ใน 3 โหมด
      - `summarize_options` ทุกแถวของตาราง §3.3 ทั้ง active และ default, กรณี state default ต้องได้ `(0, [])`, ตัวอย่าง sort number desc และ filter 2 rules
      - `delim_label`
  - AC ที่ครอบคลุม: AC-21 (ส่วน logic), AC-30 (ส่วน logic), AC-2 (รันซ้ำ)

- [ ] T4: โครงหน้าหลักใหม่ (เลิก canvas) + results area + status bar + notebook 5 แท็บ
  - ไฟล์: `text_compare_tool_new.py` (`__init__`, `_create_ui`, `_create_status_bar`, `_create_results_section`, `_create_encoding_info_section`, `_update_encoding_info_display`, `_render_results`, `_clear_results`, `configure_diff_tags` ส่วน font), `tests/test_layout_b.py`
  - ทำอะไร:
    - เรียก `apply_app_style(root)` ใน `__init__` แล้วสร้าง layout ตามลำดับ pack ใน §4
      - header ตอนนี้มีแค่ title
      - status bar side=BOTTOM ที่มี `cancel_btn` + `progress_bar`
      - input card ที่ยังใส่เนื้อหา file selection/options เดิมเรียงต่อกันไปก่อน **ต้องสร้าง `options_bar` แบบโครงพร้อม `compare_btn` ("Compare", Accent.TButton) ไว้ตั้งแต่ task นี้** เพื่อให้ `_set_busy` ไม่ AttributeError หลังลบ `_create_action_buttons` แล้ว T6 ค่อยเติม toggle/summary
      - results_area
    - ลบ canvas, `scrollable_frame`, `_on_canvas_configure`, `_update_scroll_region` และ `bind_all` ของ canvas
    - results_area: `results_bar` (res_*_var, header_note_var, export_btn, folder_btn, Clear Results), `results_placeholder` และ `notebook` 5 แท็บชื่อตาม AC-5 ไม่มี emoji
      - Text/Treeview ตั้ง height ต่ำแล้วใช้ expand
      - ย้าย `export_tab_btn` ไปไว้ในแท็บ Differences
      - ย้าย encoding info ไปบนสุดของแท็บ Summary
      - Treeview tag `Changed`/`Removed`/`Added` ตั้งทั้ง bg และ fg
    - เพิ่ม `_refresh_results_view()` และ `_update_results_bar()` (§5.7)
    - `_clear_results` ให้ทำงานกับโครงใหม่ (ขั้นนี้ยังไม่มี `_expand_input`)
    - `_set_busy` ขั้นนี้คุม `export_tab_btn` เพิ่มด้วย ส่วนการแยกเป็น `_update_action_states` อยู่ใน T7
  - AC ที่ครอบคลุม: AC-5, AC-15 (หลังย้าย), AC-19, AC-20 (ส่วน placeholder/notebook ไม่ map ก่อนมีผล), AC-26

- [ ] T5: Header + mode selector 3 ตัวเลือก + แถว path
  - ไฟล์: `text_compare_tool_new.py` (`_create_header_bar`, `_create_file_selection`, `_update_folder_layout`, `_on_mode_change`, `_sync_mode_var`, `__init__` เพิ่ม `compare_mode`), `tests/test_layout_b.py`
  - ทำอะไร:
    - `mode_frame` ที่มี Toolbutton 3 ตัว + `single_folder_btn` ใน header
    - **สร้าง `collapsed_bar` ครบทุก widget ไว้ใน task นี้แต่ยังไม่ pack** ได้แก่ `bar_files_var`, `bar_enc_var`, `bar_enc_label`, `bar_options_var`, `change_btn` (command `_expand_input`) และ `compare_again_btn` (command `_compare_again`) พร้อม stub method สองตัว เพื่อให้ T7 อ้าง `compare_again_btn` ได้ ส่วน T8 ค่อยใส่พฤติกรรมจริง
    - ตั้ง `self._last_run = None` ใน `__init__`
    - `_old_row`/`_new_row` ใช้ label ข้อความเดิม
    - ลบ checkbox Compare folders, `scope_frame` และ `_ext_frame`
    - เขียน `_update_folder_layout` ใหม่ (§5.3) และใส่ `_on_mode_change`/`_sync_mode_var` (§5.6) ให้การล้าง path เหมือนเดิมทุกกรณี
    - test ครอบคลุม
      - ทั้ง 3 โหมดได้ค่า (folder_mode, folder_scope) ตาม AC-10
      - label เปลี่ยนตามโหมด และ `_new_row` ถูกซ่อนในโหมด one folder
      - files↔folder ล้าง path แต่ two↔one ไม่ล้าง
      - `_pick_single_folder` (mock askdirectory และ `_start_comparison`) ทำให้ `compare_mode` เป็น `one_folder`
      - ตาราง `_validate_inputs` ของ T2 ยังผ่าน
  - AC ที่ครอบคลุม: AC-10

- [ ] T6: Options panel แบบกลุ่ม + ปุ่ม toggle + บรรทัดสรุป N active
  - ไฟล์: `text_compare_tool_new.py` (`_create_options_section`, `_create_encoding_widgets` ส่วน label, `_set_enabled` ส่วนสี, `_show_filter_config_dialog`, `_toggle_options`, `_set_options_expanded`, `_options_state`, `_refresh_options_summary`, `__init__` เพิ่ม `_options_expanded`, `_create_ui` ลงทะเบียน trace), `tests/test_layout_b.py`, `tests/test_new_behaviors.py`
  - ทำอะไร:
    - สร้าง `options_bar` (toggle + summary + `compare_btn` + hint) และ `options_panel` แบบ grid 3 คอลัมน์ + แถว Encoding/Output ตาม §4
    - ใช้ label เต็ม ไม่มี emoji ผูกตัวแปรและ command เดิมทุกตัว รวม File Extension, Multiple filters, Filter by และ Match All/Any
    - เริ่มแบบยุบ ใส่ trace ตาม §5.4 และ refresh หลังปิด FilterConfigDialog
    - test ครอบคลุม
      - กางแล้ว widget ถูก map และยุบ/กางซ้ำแล้วค่าไม่ถูกรีเซ็ต
      - toggle สลับได้ และ instance ใหม่เริ่มยุบเสมอโดยไม่มีไฟล์ใหม่เกิดใน cwd/`tmp_path`
      - Enable ของ Sort/Filter เปิด/ปิด sub-options ได้
      - encoding mode ให้ combobox 0/1/2 ตัว
      - ตั้งค่า non-default ทีละตัวแล้ว N และ summary เปลี่ยนทันที และตั้งคืน default แล้วได้ N=0
      - กรณี filter 2 ข้อต้องผ่านเส้นทางจริง: เรียก `_show_filter_config_dialog` โดย monkeypatch `root.wait_window` ให้เติม `filter_configs` ของ dialog แล้วเรียก `dialog.save_and_close()` จากนั้นตรวจว่า N และ summary อัปเดตเอง
      - หน้าเริ่มต้น map เฉพาะ widget ตาม allowlist ใน design §4 ("Widget ที่ map ตอนเปิดแอป")
  - AC ที่ครอบคลุม: AC-7, AC-8, AC-9, AC-20 (ส่วน Options ไม่ map ตอนเริ่ม), AC-21, AC-27, AC-28

- [ ] T7: ⚠ ปุ่ม Compare disabled จน path ครบ + state ของปุ่มทุกจุด (`_set_busy` → `_update_action_states`)
  - ไฟล์: `text_compare_tool_new.py` (`_set_busy`, `_update_compare_state`, `_update_action_states`, `_clear_results`, `_create_ui` ลงทะเบียน trace path/mode), `tests/test_new_behaviors.py`
  - ทำอะไร:
    - ใส่ `_update_compare_state` / `_update_action_states` ตาม §5.5 รวม `compare_hint_var`
    - trace บน `old_file_path`, `new_file_path`, `folder_mode`, `folder_scope`
    - `_set_busy` เรียก `_update_action_states()` ห้ามแตะ `_run_bg`/`_poll_queue`
    - test ครอบคลุม
      - เปิดแอปใหม่แล้ว Compare disabled
      - กรอก path ทีละช่อง, ลบ, หรือใส่แต่ whitespace ใน 3 โหมด และเปลี่ยนโหมดแล้วสถานะคำนวณใหม่
      - path ครบแต่ไม่มีอยู่จริงแล้ว `_validate_inputs` ยังแสดง messagebox เดิม
      - `_set_busy(True/False)` ตาม AC-13 และพิมพ์ path ระหว่าง busy แล้ว Compare ยัง disabled
      - Export ทั้ง 2 ปุ่มตาม result None / total 0 / busy / มี diff
      - ทั้ง 2 ปุ่ม `cget("command")` เรียก `_export_excel` ตัวเดียวกัน และ guard "Run a comparison first." ยังอยู่
  - AC ที่ครอบคลุม: AC-13, AC-22, AC-29, AC-30, AC-31

- [ ] T8: ⚠ ยุบ input อัตโนมัติหลังสำเร็จ + collapsed bar + Change files & options + Compare again + Clear กางกลับ
  - ไฟล์: `text_compare_tool_new.py` (`_create_header_bar` ส่วน `collapsed_bar`, `_collapse_input`, `_expand_input`, `_refresh_collapsed_bar`, `_compare_again`, `_on_compare_done`, `_on_folder_done`, `_show_in_main`, `_clear_results`), `tests/test_new_behaviors.py`
  - ทำอะไร:
    - ทำ state machine ตาม §5.7 โดยใส่ collapse เฉพาะท้าย `_on_compare_done`/`_on_folder_done` ห้ามแตะ `_poll_queue`
    - test ครอบคลุม
      - compare สำเร็จด้วยไฟล์ใน `tmp_path` (รัน `_run_bg` จริงแล้ว pump `update()` จนกว่า `_busy` เป็น False พร้อม timeout) ตรวจว่า input_card ไม่ map, collapsed_bar map พร้อมข้อความชื่อไฟล์ / encoding / Options: N active และ notebook map
      - cancelled, error และ validate ไม่ผ่าน แล้วไม่ยุบ
      - Excel export ที่จบแบบ done ไม่เปลี่ยนสถานะยุบ/กาง
      - Change files & options กางกลับโดยค่าและ result ไม่หาย
      - Compare again ใช้ค่าปัจจุบัน (เปลี่ยน option ระหว่างกางแล้ว compare ใหม่ ผลต้องเปลี่ยน) และกดซ้อนตอน busy ไม่เริ่มงานใหม่
      - Clear Results กลับเป็น idle
      - โหมดโฟลเดอร์ยุบและแสดงชื่อโฟลเดอร์ (mock `FolderResultDialog` หรือปิด dialog ทันที)
      - เทียบไฟล์ก่อนแล้วเทียบโฟลเดอร์ต่อ collapsed bar ต้องแสดงชื่อโฟลเดอร์ ไม่ใช่ชื่อไฟล์เก่า (`_last_run`)
  - AC ที่ครอบคลุม: AC-32, AC-33, AC-34, AC-35 (+ Q12-ก, Q12-ข)

- [ ] T9: FolderResultDialog ธีมสว่าง + PanedWindow
  - ไฟล์: `text_compare_tool_new.py` (`FolderResultDialog.__init__`, class attrs สี, `_clear_texts`/`_on_select` ส่วนหัว LabelFrame), `tests/test_dialogs.py`
  - ทำอะไร:
    - จัดโครงใหม่ตาม §6 คงข้อความสรุปจำนวน, `SUFFIX` และ `_label` เดิม ห้ามเพิ่ม status chips หรือตัวกรองสถานะ
    - test ใช้ `fres` สังเคราะห์ครบ 6 สถานะ ตรวจว่า
      - listbox มีครบทุกแถวด้วยข้อความเดิม และ search กรองได้
      - เลือกแถว diff แล้วเติม Text ทั้งสอง pane
      - `_open_in_main` เรียก `app._show_in_main` (ใช้ spy)
      - Next/Prev วนรอบ
      - ไม่มีสี #34495E/#2C3E50/#8E44AD ใน widget tree และไม่มี widget chips
  - AC ที่ครอบคลุม: AC-12, AC-16 (FolderResultDialog), AC-23 (ส่วน dialog นี้)

- [ ] T10: FilterConfigDialog ฟอร์ม grid + Update/Delete ตาม selection + label ตามชนิด
  - ไฟล์: `text_compare_tool_new.py` (`FilterConfigDialog.__init__`, `create_dialog_ui`, `_on_type_change` ใหม่, `on_filter_select`/`refresh_filter_list` ส่วนเปิด/ปิดปุ่ม), `tests/test_dialogs.py`
  - ทำอะไร:
    - จัดฟอร์มตาม §7 ห้ามแตะ `_current_config`/`add_filter`/`update_filter`/`delete_filter`/`clear_inputs`/`save_and_close` นอกจากส่วนเปิด/ปิดปุ่ม
    - test ครอบคลุม
      - Update/Delete disabled ก่อนเลือกแถว และ enabled หลังเลือก
      - label เปลี่ยนตามชนิด filter ครบ 3 ชนิด
      - `resizable()` เป็น True ทั้งคู่ และ `grab_current()` คือ dialog
      - test ของ T2 (AC-11) ยังผ่าน
      - Match All/Any ไม่อยู่ใน dialog
  - AC ที่ครอบคลุม: AC-11, AC-24, AC-8 (ส่วน Match ไม่อยู่ใน dialog), AC-23 (ส่วน dialog นี้)

- [ ] T11: กวาดฟอนต์/สี/emoji ทั้งไฟล์ + test เดิน widget tree
  - ไฟล์: `text_compare_tool_new.py` (ส่วน GUI ที่ยังเหลือ เช่น `_show_find_dialog`), `tests/test_layout_b.py`
  - ทำอะไร:
    - ค้นหา `"Arial"`, font tuple แบบ literal และสีแบบ literal ที่หลงเหลือใน class GUI แล้วเปลี่ยนเป็นค่าคงที่ §3 (ยกเว้นสีใน `configure_diff_tags` ที่คงค่าเดิม)
    - test เดิน widget tree ของหน้าหลักและ dialog ทั้งสอง
      - ไม่มี family Arial
      - ข้อความปุ่ม/แท็บ/หัว LabelFrame ไม่มี emoji (ตรวจ codepoint ≥ U+1F000, ช่วง U+2600–U+27BF และ U+FE0F; ลูกศร ▸▾ → − · อนุญาต)
      - ข้อความข้อมูลตาม §4 ยังคงเดิม
  - AC ที่ครอบคลุม: AC-23

- [ ] T12: Test layout บนหน้าต่างจริง + checklist ฟีเจอร์ไม่หาย + เปิด/ปิดหน้าต่าง
  - ผู้ทำ: qa-tester (developer แก้ถ้า fail)
  - ไฟล์: `tests/test_layout_b.py`
  - ทำอะไร:
    - ทำ AC-18 ด้วย `deiconify` root นอกจอ, ตั้ง geometry 1000x700 แล้ว update และตรวจว่า Compare/Cancel/status bar/progress bar อยู่ในขอบหน้าต่างทั้งตอน Options ยุบและกาง (และตอน input ยุบสำหรับ Cancel/status)
    - ทำ AC-19 ด้วยการขยายหน้าต่างแล้วตรวจว่า `notebook.winfo_height()` เพิ่มขึ้น
    - ทำ AC-6 checklist: หา widget ที่ผูกตัวแปร/command ของ Inventory A และ C ครบทุกรายการ ไม่ว่าจะอยู่ในส่วนที่ซ่อนหรือไม่
    - ทำ AC-25: เปิด/ปิดหน้าต่างทั้งสามแบบไม่มี exception และ `_on_closing` ระหว่าง busy ตั้ง `_cancel` แล้ว destroy ได้
  - AC ที่ครอบคลุม: AC-6, AC-18, AC-19, AC-25

- [ ] T14: Robot library `TextCompareLibrary` + README + `.gitignore` + pytest ด้าน isolation
  - ผู้ทำ: qa-tester (เริ่มได้หลัง T8 ผ่าน; ห้ามแก้ `text_compare_tool_new.py`)
  - ไฟล์: `robot_tests/TextCompareLibrary.py`, `robot_tests/README.md`, `.gitignore` (บรรทัด `robot_tests/results/`), `tests/test_robot_isolation.py`
  - ทำอะไร:
    - เขียน library ตาม design §11.2: lifecycle, patch messagebox/filedialog/grab_set, `_pump` แบบ `update()` + timeout, `wait_until_idle`, `_after_dialog`, screenshot ผ่าน PrintWindow, ตัวสร้างไฟล์/โฟลเดอร์ปลอม และไฟล์ใหญ่สำหรับ Cancel
    - ใส่ keyword ขับ UI และ keyword ตรวจที่อ้างชื่อ attribute ตาม §5.1
    - README บอกวิธี `pip install robotframework`, คำสั่งรันตาม §11.1, วิธีอ่าน `report.html`/`log.html`/`screenshots/` และระบุว่าต้องรันบนเดสก์ท็อปที่มีหน้าจอ
    - pytest (ไม่ต้องมี robot) ตรวจว่า
      - `text_compare_tool_new.py` ไม่มี import `robot` หรือ `TextCompareLibrary` (ใช้ `ast`) (AC-44)
      - `.gitignore` มี `robot_tests/results/` และ `git check-ignore robot_tests/results/log.html` ยืนยันได้ ให้ skip ถ้าโฟลเดอร์ยังไม่ถูก track ใน git (AC-56)
      - ไฟล์ตัวอย่างที่ library สร้างให้ stats ตรงตามค่าคงที่ใน library โดยเรียก `appmod.compare_files` ตรง
  - AC ที่ครอบคลุม: AC-43, AC-44, AC-45, AC-54 (กลไก screenshot), AC-56

- [ ] T15: Robot testcases โฟลว์ 1-8 + รันทั้งชุด
  - ผู้ทำ: qa-tester (ต่อจาก T14; ถ้า fail เพราะแอปให้ส่ง bug กลับ developer ตาม workflow)
  - ไฟล์: `robot_tests/testcases/01_start_and_compare.robot`, `02_options_summary.robot`, `03_export_excel.robot`, `04_folder_mode.robot`, `05_cancel.robot`
  - ทำอะไร:
    - ทุก suite ใช้ `Test Setup` "เปิดโปรแกรม" และ `Test Teardown` "ปิดโปรแกรม" ซึ่งถ่าย screenshot เสมอ
    - ถ่าย screenshot เพิ่มหลัง action หลักของแต่ละ test อย่างน้อย 1 ภาพ
    - test case ตามโฟลว์
      - (1) เปิดใหม่: Options ไม่ map, Compare disabled
      - (2) เลือก 2 ไฟล์: Compare enabled, กด Compare แล้วรอจนเสร็จ ตรวจว่ายุบแล้ว, `bar_files_var`, Options: N active, res_* ตรงค่าคงที่ และจำนวนแถว `diff_tree` ตรง
      - (3) Change files & options กางกลับและ path คงเดิม จากนั้น Compare again สำเร็จและยุบอีกครั้ง
      - (4) ตั้ง ignore_whitespace แล้ว N/summary เปลี่ยน และตั้งคืนแล้วกลับเดิม (ทำทั้งตอนยุบและกาง)
      - (5) Export Excel ไป `workdir` แล้วไฟล์เปิดด้วย zipfile ได้และมี `[Content_Types].xml`
      - (6) Two folders แล้ว FolderResultDialog เปิด รายการและ suffix ตรงสถานะ same/diff/only_old/only_new
      - (7) Clear Results แล้ว status "Ready" input กางกลับ และ notebook ไม่ map
      - (8) ไฟล์ใหญ่ กด Compare แล้ว Cancel ระหว่างรัน (assert busy ก่อน Cancel) แล้วกลับเป็นไม่ busy ภายใน timeout, Compare enabled และไม่ยุบ
    - รัน `python -m robot --outputdir robot_tests/results robot_tests/testcases` จาก `text_compare/` ให้ผ่านทั้งชุด และรัน `python -m pytest tests -q` ซ้ำให้ผ่านด้วย
    - บันทึกผลลงไฟล์นี้
  - AC ที่ครอบคลุม: AC-46, AC-47, AC-48, AC-49, AC-50, AC-51, AC-52, AC-53, AC-54, AC-55, AC-57

- [ ] T13: ตรวจด้วยตา + แจ้งผู้ใช้ build exe (agent ไม่ build เอง; ทำหลัง T15)
  - ผู้ทำ: หัวหน้า/qa-tester ส่ง checklist ให้ผู้ใช้
  - ไฟล์: `docs/tasks.md` (บันทึกผล checklist)
  - ทำอะไร:
    - เตรียม checklist AC-36 ถึง AC-41 (ขนาดจอ 1366x768 / 1920x1080, DPI 125/150%, flow ไฟล์, flow โฟลเดอร์ทั้งสองโหมด, Sort+Filter เทียบผลกับเวอร์ชันเดิม, Cancel ระหว่างรันไฟล์ใหญ่, ความชัดของสี) ให้ผู้ใช้รันจาก `.py`
    - ถามคำสั่ง PyInstaller ที่ผู้ใช้ใช้ (Q9) แล้วให้ผู้ใช้ build และเปิด exe ตรวจตาม AC-42 ห้ามเดาคำสั่ง และห้าม agent build เอง
  - AC ที่ครอบคลุม: AC-36, AC-37, AC-38, AC-39, AC-40, AC-41, AC-42

## ตาราง AC → task
| AC | task | AC | task | AC | task |
|---|---|---|---|---|---|
| 1 | T1 | 15 | T2, T4 | 29 | T7 |
| 2 | T1 (รันซ้ำทุก task) | 16 | T2, T9 | 30 | T3, T7 |
| 3 | T2 | 17 | T2 | 31 | T2, T7 |
| 4 | T2 | 18 | T12 | 32 | T8 |
| 5 | T4 | 19 | T4, T12 | 33 | T8 |
| 6 | T12 | 20 | T4, T6 | 34 | T8 |
| 7 | T6 | 21 | T3, T6 | 35 | T8 |
| 8 | T6, T10 | 22 | T7 | 36-42 | T13 |
| 9 | T6 | 23 | T9, T10, T11 | 43 | T14 |
| 10 | T2, T5 | 24 | T10 | 44 | T14 |
| 11 | T2, T10 | 25 | T12 | 45 | T14 |
| 12 | T9 | 26 | T4 | 46-53 | T15 |
| 13 | T7 | 27 | T6 | 54 | T14, T15 |
| 14 | T2 | 28 | T6 | 55 | T15 |
| | | | | 56 | T14 |
| | | | | 57 | T15 |

ลำดับทำ: T1 → T2 → T3 → … → T12 → T14 → T15 → T13 (T14 เริ่มได้ทันทีที่ T8 ผ่าน และทำขนานกับ T9-T12 ได้)
