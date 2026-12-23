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

- [x] T3: ค่าคงที่ style + helper ระดับ module (ยังไม่ต่อเข้า UI)
  - ไฟล์: `text_compare_tool_new.py` (บล็อกใหม่หลัง `compare_files` + `import tkinter.font as tkfont`), `tests/test_ui_helpers.py`
  - ทำอะไร:
    - เพิ่ม `FONT_*`, `COLOR_*`, `PAD`, `paths_complete`, `compare_hint`, `delim_label`, `summarize_options` ตาม §3.1-3.3 และ `apply_app_style` ตาม §3.4 (สร้างฟังก์ชันไว้ แต่ยังไม่เรียกใน `__init__`)
    - unit test (ไม่ต้องใช้ Tk) ครอบคลุม
      - `paths_complete` กับ whitespace ใน 3 โหมด
      - `summarize_options` ทุกแถวของตาราง §3.3 ทั้ง active และ default, กรณี state default ต้องได้ `(0, [])`, ตัวอย่าง sort number desc และ filter 2 rules
      - `delim_label`
  - AC ที่ครอบคลุม: AC-21 (ส่วน logic), AC-30 (ส่วน logic), AC-2 (รันซ้ำ)

- [x] T4: โครงหน้าหลักใหม่ (เลิก canvas) + results area + status bar + notebook 5 แท็บ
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

- [x] T5: Header + mode selector 3 ตัวเลือก + แถว path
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

- [x] T6: Options panel แบบกลุ่ม + ปุ่ม toggle + บรรทัดสรุป N active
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

- [x] T7: ⚠ ปุ่ม Compare disabled จน path ครบ + state ของปุ่มทุกจุด (`_set_busy` → `_update_action_states`)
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

- [x] T8: ⚠ ยุบ input อัตโนมัติหลังสำเร็จ + collapsed bar + Change files & options + Compare again + Clear กางกลับ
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

- [x] T9: FolderResultDialog ธีมสว่าง + PanedWindow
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

- [x] T10: FilterConfigDialog ฟอร์ม grid + Update/Delete ตาม selection + label ตามชนิด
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

- [x] T11: กวาดฟอนต์/สี/emoji ทั้งไฟล์ + test เดิน widget tree
  - ไฟล์: `text_compare_tool_new.py` (ส่วน GUI ที่ยังเหลือ เช่น `_show_find_dialog`), `tests/test_layout_b.py`
  - ทำอะไร:
    - ค้นหา `"Arial"`, font tuple แบบ literal และสีแบบ literal ที่หลงเหลือใน class GUI แล้วเปลี่ยนเป็นค่าคงที่ §3 (ยกเว้นสีใน `configure_diff_tags` ที่คงค่าเดิม)
    - test เดิน widget tree ของหน้าหลักและ dialog ทั้งสอง
      - ไม่มี family Arial
      - ข้อความปุ่ม/แท็บ/หัว LabelFrame ไม่มี emoji (ตรวจ codepoint ≥ U+1F000, ช่วง U+2600–U+27BF และ U+FE0F; ลูกศร ▸▾ → − · อนุญาต)
      - ข้อความข้อมูลตาม §4 ยังคงเดิม
  - AC ที่ครอบคลุม: AC-23

- [x] T12: Test layout บนหน้าต่างจริง + checklist ฟีเจอร์ไม่หาย + เปิด/ปิดหน้าต่าง
  - ผู้ทำ: qa-tester (developer แก้ถ้า fail)
  - ไฟล์: `tests/test_layout_b.py`
  - ทำอะไร:
    - ทำ AC-18 ด้วย `deiconify` root นอกจอ, ตั้ง geometry 1000x700 แล้ว update และตรวจว่า Compare/Cancel/status bar/progress bar อยู่ในขอบหน้าต่างทั้งตอน Options ยุบและกาง (และตอน input ยุบสำหรับ Cancel/status)
    - ทำ AC-19 ด้วยการขยายหน้าต่างแล้วตรวจว่า `notebook.winfo_height()` เพิ่มขึ้น
    - ทำ AC-6 checklist: หา widget ที่ผูกตัวแปร/command ของ Inventory A และ C ครบทุกรายการ ไม่ว่าจะอยู่ในส่วนที่ซ่อนหรือไม่
    - ทำ AC-25: เปิด/ปิดหน้าต่างทั้งสามแบบไม่มี exception และ `_on_closing` ระหว่าง busy ตั้ง `_cancel` แล้ว destroy ได้
  - AC ที่ครอบคลุม: AC-6, AC-18, AC-19, AC-25

- [x] T14: Robot library `TextCompareLibrary` + README + `.gitignore` + pytest ด้าน isolation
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

- [x] T15: Robot testcases โฟลว์ 1-8 + รันทั้งชุด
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
  - ผลรัน (qa-tester): `python -m robot --outputdir robot_tests/results robot_tests/testcases` = 9 tests, 9 passed, 0 failed (5 suites; screenshot 21 ภาพ); `python -m pytest tests -q -rs` = 600 passed, 2 skipped (golden/hash regenerate)
  - AC ที่ครอบคลุม: AC-46, AC-47, AC-48, AC-49, AC-50, AC-51, AC-52, AC-53, AC-54, AC-55, AC-57

## Visual fidelity (design §12) — developer ทำทีละ task ในไฟล์เดียว ห้ามทำขนาน

> ก่อนเริ่ม T16 ให้หัวหน้าส่ง "บล็อก spec ที่ต้องเพิ่ม" ท้ายไฟล์นี้ให้ pm และให้ผู้ใช้ตอบ C1-C8 (design §12.10) ถ้าผู้ใช้ยังไม่ตอบ ให้ใช้ default ไปก่อน

- [x] T16: Style engine (rounded image elements + `apply_app_style` ใหม่)
  - ไฟล์: `text_compare_tool_new.py` (บล็อก UI constants, `ui_scale`, `rounded_png`, `apply_app_style`), `tests/test_ui_helpers.py`, `tests/test_module_unchanged.py` (allowlist ตาม §12.2)
  - ทำอะไร:
    - เพิ่มและเปลี่ยนค่าคงที่ตาม §12.1
    - เขียน `rounded_png` แบบ pure (PNG ผ่าน zlib, partial alpha) และ `ui_scale`
    - สร้าง style/element ทั้งหมดในตาราง §12.2, §12.3 และ §12.4 รวม state disabled/pressed/active/focus/selected
    - วัด indicator ของ checkbox/radio และลาย dash จาก PNG ใน `tc\shots` (C5, §12.5)
    - ยังไม่ย้าย widget
  - AC: AC-58, AC-59, AC-60

- [x] T17: ⚠ หน้าหลัก (Start / StartOptions / Results / status bar / แท็บ Statistics)
  - ไฟล์: `text_compare_tool_new.py` (`TextComparisonApp._create_*`, `_recenter`, `_set_options_expanded`, `_expand_input`, `_refresh_options_summary`, `_refresh_collapsed_bar`, `_set_busy`, `_clear_results`, `_render_results`, `_char_statistics_text`, `_show_char_statistics`)
  - ทำอะไร:
    - จัด layout ตาม §12.5 และใส่แท็บ Statistics ตาม §12.8 โดยคงข้อจำกัดใน §12.5 ทุกข้อ
    - ข้อความ UI ตาม C2
    - ซ่อน/แสดง Cancel และ progress ตาม D5
    - งานจาก review (ไม่เปลี่ยนพฤติกรรม):
      - ล้าง trace ของ `filter_type_var`/`search_var` ตอน dialog destroy
      - `_refresh_options_summary` อัปเดตลูกศรแม้ state เป็น None
      - เช็ก `winfo_exists()` หลัง `wait_window` ของ filter dialog
      - ลบ `_refresh_results_view` ที่เรียกซ้ำใน `_on_folder_done`
  - AC: AC-61, AC-62, AC-63, AC-64, AC-65, AC-66, AC-67 (+ AC-5, AC-10, AC-18, AC-20 ฉบับแก้)

- [x] T18: restyle FolderResultDialog + FilterConfigDialog
  - ไฟล์: `text_compare_tool_new.py` (`FolderResultDialog.__init__`, `COLORS`, `FilterConfigDialog.__init__`/`create_dialog_ui`/`_on_type_change` ส่วนข้อความ)
  - ทำอะไร:
    - ทำตาม §12.6 และ §12.7
    - ห้ามมี chips และห้ามมี Match
    - method ของ T9/T10 ไม่แก้
  - AC: AC-68 (+ AC-12, AC-24 ฉบับแก้)

- [x] T19: QA visual fidelity + ปรับ test เดิม  <!-- qa 2026-12-23 รอบยืนยันซ้ำ: pytest ทุกไฟล์ผ่าน (รวม test_rounded_png 11 passed; ไม่มี fail; skip 1 ใน test_logic_golden และ test_module_unchanged เดิม); robot 33 test ผ่าน 33 ล้ม 0 (เพิ่มตรวจมุม input_card ทั้ง 4 ของ StartOptions และ test เรียก apply_app_style ซ้ำ ปุ่ม Compare ยัง #1D4ED8 จาก pixel); มุม input_card Start ทั้ง 4 = #F4F5F7. ข้อจำกัด: DPI 125/150% ตรวจไม่ได้ (harness ใช้ DPI ของเครื่องเท่านั้น สลับไม่ได้) ต้องให้ผู้ใช้ตรวจใน T13; ภาพคู่ให้ผู้ใช้ดู: robot_tests/results/visual/*.html -->
  - ผู้ทำ: qa-tester (ห้ามแก้ source)
  - ไฟล์: `robot_tests/visual_compare.py` (ใหม่), `robot_tests/README.md`, `tests/*` ที่ผูก style/ข้อความเดิม, `robot_tests/TextCompareLibrary.py`, `.gitignore`
  - ทำอะไร:
    - (ผู้ใช้สั่ง 2026-12-22) ใช้ Robot ตรวจว่าตรงแบบ: เพิ่ม suite `robot_tests/testcases/06_visual_fidelity.robot` + keyword ใน `TextCompareLibrary` ที่ (1) เปิดแอปที่ขนาด mockup แต่ละจอ (2) ถ่าย screenshot (3) ตรวจ token ทีละ element จาก pixel จริง ตามตำแหน่ง `winfo_rootx/y` ของ widget เช่น สีพื้นปุ่ม Compare = #1D4ED8, ขอบการ์ด = #D9DDE3, ขอบช่องกรอก = #B8BEC7, มุมปุ่มโค้ง (pixel มุมไม่ใช่สีขอบ), segmented control ติดกัน, badge, แท็บ, หัวตาราง, status bar (4) เทียบภาพรวมกับ mockup PNG แบบมี tolerance (5) บันทึกภาพคู่ mockup/แอปลง `robot_tests/results/` ให้ผู้ใช้ดู — ทุกข้อใน checklist ต้องมี keyword ตรวจ ถ้า fail = ไม่ตรงแบบ ส่งกลับ developer
    - harness
      - ตั้ง DPI awareness ก่อน `tk.Tk()`
      - สร้าง app แล้วจึงตั้ง geometry **หลัง** `__init__` (เพราะ `__init__` ตั้ง 85% ของจอ)
      - ขนาด logical × `winfo_fpixels('1i')/96`: Start และ StartOptions 1200x760, Results 1200x900, Folder 1200x820, Filters 960x680
      - ถ่ายเฉพาะ client area แล้วตัดขอบดำของ PrintWindow ออก
      - ใช้ข้อมูลปลอมให้ตรงกับ mockup
      - รับ path โฟลเดอร์ mockup เป็น argument เพราะ scratchpad ถูกล้างได้
      - เขียน `robot_tests/results/visual/<screen>.html` ที่แสดงภาพ mockup คู่กับภาพแอป ที่ CSS width 1200 (ไม่ใช้ PIL)
    - checklist ผ่าน/ไม่ผ่านต่อจอ (บันทึกในไฟล์นี้) ทุกข้อเทียบกับ token ใน §12:
      - **Start**:
        - header: พื้นขาว เส้นล่าง #D9DDE3 padding 10/20 title Semibold 11
        - segmented: 3 ปุ่มติดกัน radius 3 เฉพาะด้านปลาย ปุ่มที่เลือก #1D4ED8 ข้อความขาว ขอบอื่น #B8BEC7 padding 14/6
        - card: กว้าง 880 อยู่กลาง ขอบ #D9DDE3 radius 3 padding 24 อยู่ใต้ header 40
        - label ช่อง: Semibold 10 และ "(old)" สี #4B5563
        - entry: Consolas 10 padding 10/8 ขอบ #B8BEC7 radius 3 และ placeholder เป็น overlay
        - Browse…: padding 16/8 radius 3
        - เส้นคั่น #E5E7EB เหนือแถว Options (padding 16)
        - toggle: radius 3 และ badge #DBEAFE/#1E3A8A ขนาด 9pt radius 3
        - summary: 9pt #374151
        - Compare disabled: #93A8D8 padding 28/10 สูง 40
        - hint: 9pt #4B5563 ชิดขวา
        - placeholder: เส้นประ #C3C8D0 (dash 3 on/2 off) radius 3 padding 28 ห่าง card 20
        - status: "Ready" อย่างเดียว 9pt #374151 เส้นบน #D9DDE3 padding 20/7 และไม่มี Cancel/progress
      - **StartOptions**:
        - card กว้าง 1040 padding 24/22
        - ช่องไฟล์อยู่ข้างกันกว้างเท่ากัน gap 16 Consolas 9
        - toggle: #EEF3FF / ขอบ #1D4ED8 / ข้อความ #1E3A8A และไม่มี summary
        - Compare enabled #1D4ED8 padding 28/9
        - panel: ขอบ #E5E7EB radius 3 สามคอลัมน์เท่ากัน มีเส้นคั่น padding 16/14
        - หัวกลุ่ม 8pt bold #4B5563
        - control: padding 6/3 radius 3 และ disabled #6B7280/#D1D5DB
        - แถว Encoding/Output: inline gap 28 พร้อมเส้นบน
      - **Results**:
        - collapsed header: "|" #B8BEC7, ชื่อไฟล์ Consolas 9, encoding+Options 9pt #4B5563 ไม่มีพื้นสี, ปุ่ม 12/6 และ Accent 16/6
        - stats bar: Semibold 10 ใช้สี ~/−/+ ตาม token, เวลา 9pt muted, warning #9A3412, เส้นล่าง #D9DDE3 และปุ่ม D5 padding 12/5
        - แท็บ: 6 แท็บ ไม่เลือก #E9ECF0 padding 14/7, เลือก ขาว Semibold padding 14/8, radius 3 ด้านบน, ขอบ #C3C8D0, gap 2
        - toolbar: padding 10/8 เส้นล่าง #E5E7EB, Export to Excel แบบ outline #1D4ED8
        - หัวตาราง: #EEF0F3 Semibold 9 padding 8/6 เส้นล่าง #C3C8D0 เส้นขวา #D9DDE3
        - แถว: สีพื้นตามชนิด ข้อความ #1F2328 และความกว้างคอลัมน์ตาม %
        - status: progress 180x6 #1D4ED8 บนราง #E5E7EB พร้อม "100%"
      - **Folder**:
        - head: padding 20/12 เส้นล่าง #E1E4E8 title Semibold 11 path Consolas 9 และไม่มี chips
        - section: radius 8 ขอบ #E1E4E8 ซ้ายกว้างประมาณ 421
        - listbox: Consolas 9 แถวเลือก #EAF1FF และสีสถานะตาม §12.6
        - ปุ่ม: radius 6 ขอบ #C9CED6 และ Open in main window เป็น Accent
      - **Filters**:
        - ขนาด 960x680 พื้นขาว head padding 22/16 title Semibold 12 และไม่มี Match
        - ตาราง: radius 8 หัวตาราง #F3F4F6 Semibold 9
        - edit panel: #FAFBFC radius 8 padding 16 และ label อยู่บน field
        - Update outline #1D4ED8, Delete ขอบ #E7A39C ข้อความ #B42318 และ disabled จนกว่าจะเลือกแถว
        - footer: เส้นบน และ Save & close เป็น Accent
      - **ทุกจอ**: ทำซ้ำที่ DPI 100/125/150% (ระยะและ radius ต้อง scale ตาม)
    - ปรับ test ที่ล็อก style/ข้อความเดิม และห้ามลดการตรวจพฤติกรรม:
      - test_ui_helpers:12-37 (ค่าคงที่)
      - test_mode_selector:27-29, 40, 60-65 (label และ style ของปุ่ม mode)
      - test_layout_b:19, 111, 116, 182-183, 801, 824 และ AC-18 ส่วน Cancel/progress ให้ตรวจตอน busy
      - test_options_panel:593-597 (N อ่านจาก `options_badge`)
      - test_auto_collapse:81-82, 115-116 (C4)
      - test_ui_sweep:397-402 (ข้อความใน `stats_text`)
      - test ข้อความของ dialog ตาม C2
      - Robot `TextCompareLibrary.py`:603, 612
    - งานจาก review:
      - robot AC-48 ต้องกดปุ่ม `compare_again_btn` จริง
      - แก้ assert ที่เป็นจริงเสมอใน `tests/test_auto_collapse.py:225`
      - keyword "เพิ่ม filter ผ่าน dialog": ลบถ้าไม่มีที่ใช้ ถ้ามีที่ใช้ให้แก้ให้ทำงาน
      - เพิ่ม pattern ของ output robot ใน `.gitignore` (หรือเขียนหมายเหตุใน README)
    - รัน pytest และ robot ให้ผ่านทั้งชุด แล้วส่งภาพคู่ให้หัวหน้า
  - AC: AC-69, AC-70 (+ AC-58 ถึง AC-68 ส่วน [T])

- [ ] T13: ตรวจบนเครื่องผู้ใช้ + build exe (agent ไม่ build เอง; ทำหลัง T19 ผ่าน)
  - ผู้ทำ: หัวหน้าส่ง checklist ให้ผู้ใช้
  - ทำอะไร:
    - ผู้ใช้เปิดจาก `.py` ที่ 1366x768 และ 1920x1080 และที่ DPI 125/150% แล้วดูว่าไม่มีข้อความถูกตัดหรือปุ่มซ้อน (AC-36)
    - ถามคำสั่ง PyInstaller (Q9) แล้วให้ผู้ใช้ build และเปิด exe ตรวจเอง (AC-42) ห้ามเดาคำสั่ง
    - รายการที่ตัดออกและที่ครอบคลุมแล้ว:
      - flow ไฟล์/โฟลเดอร์ (AC-37/38): Robot 01-04
      - Sort+Filter เทียบเวอร์ชันเดิม (AC-39): golden test ของ T1
      - Cancel บนไฟล์ใหญ่ (AC-40): Robot 05
      - สีและหน้าตา (AC-41): ภาพคู่ของ T19 (AC-70)
  - AC: AC-36, AC-42

- ไม่วางแผนจนกว่าผู้ใช้ตัดสิน (จาก review):
  - 🟠 `_show_in_main` / `_set_busy` ระหว่างมีงานรันอยู่
  - 🟡 Export และสถิติค้างหลังเทียบไฟล์แล้วเทียบโฟลเดอร์ต่อ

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
| 8 | T6, T10 | 22 | T7 | 36, 42 | T13 |
| 9 | T6 | 23 | T9, T10, T11 | 43 | T14 |
| 10 | T2, T5 | 24 | T10 | 44 | T14 |
| 11 | T2, T10 | 25 | T12 | 45 | T14 |
| 12 | T9 | 26 | T4 | 46-53 | T15 |
| 13 | T7 | 27 | T6 | 54 | T14, T15 |
| 14 | T2 | 28 | T6 | 55 | T15 |
| | | | | 56 | T14 |
| | | | | 57 | T15 |
| 37, 38 | Robot 01-04 | 39 | T1 golden | 40 | Robot 05 |
| 41 | T19 (AC-70) | 58-60 | T16, T19 | 61-67 | T17, T19 |
| 68 | T18, T19 | 69-70 | T19 | | |

ลำดับทำ: T16 → T17 → T18 → T19 → T13 (ทำทีละ task ในไฟล์เดียว)

## บล็อก spec ที่ต้องเพิ่ม (ให้หัวหน้าส่ง pm ลง `docs/spec.md` เพราะ architect ไม่แก้ spec)
- ปิด Q11: ผู้ใช้เลือก 6 แท็บ
- AC-5: แก้เป็น 6 แท็บ `Summary, Differences, Unified diff, Side by side, Character changes, Statistics` (ตัวพิมพ์ตาม C2)
- AC-10: แก้ label เป็นข้อความตาม C2
- AC-12: แก้หัว dialog เป็น `Folder comparison results`
- AC-18, AC-20: Cancel/progress ไม่ map ตอน idle และต้อง map และอยู่ในหน้าต่างระหว่าง busy
- P8: encoding ใน collapsed bar เป็นข้อความ muted (C4)
- AC-24: แก้ label ตามชนิด filter ตาม C2
- AC-36 ถึง AC-42: ถือว่าครอบคลุมตามตาราง AC ด้านบน
- AC ใหม่
  - AC-58 [T]: ค่า `FONT_*`/`COLOR_*` ตรงกับ token ใน design §12.1 และฟอนต์ semibold ใช้ "Segoe UI Semibold" (หรือ bold เมื่อเครื่องไม่มีฟอนต์นี้)
  - AC-59 [T]: `rounded_png` คืน PNG ขนาดที่ขอ ซึ่งพิกเซลมุมโปร่ง/กึ่งโปร่งตาม radius ขอบเป็นสีที่ขอเฉพาะด้านที่ระบุ และ dash เป็นลาย on/off
  - AC-60 [T]: `apply_app_style` สร้าง image element ของ ปุ่ม, Entry, Combobox, Spinbox, แท็บ, หัวตาราง, segment และ badge ครบทุก state (§12.2) โดยขนาดภาพ scale ตาม `ui_scale` และเรียกซ้ำบน root เดิมได้โดยไม่ error
  - AC-61 [T]: ปุ่ม mode 3 ตัวใช้ style Left/Mid/Right `.Mode.Toolbutton` วางติดกัน และค่า `folder_mode`/`folder_scope` ยังเป็นไปตาม AC-10
  - AC-62 [T]: `options_badge` เป็น label แยก ข้อความ `"N active"` ตรงกับ `summarize_options` และคลิกแล้ว toggle; `options_toggle_btn` ข้อความ `"▸ Options"`/`"▾ Options"` และสลับ style Toggle/ToggleOn
  - AC-63 [T]: แท็บที่ 6 "Statistics" แสดงข้อความเดียวกับ `_char_statistics_text()` เติมเฉพาะเมื่อเปิดแท็บ และล้างเมื่อ render ใหม่หรือ Clear; ปุ่ม Statistics เปิดแท็บนี้ และไม่มีผลแล้วขึ้นข้อความเดิม
  - AC-64 [T]: input card อยู่กลางและกว้างไม่เกิน 880×s (ยุบ) หรือ 1040×s (กาง) คลาดได้ ±1 px; ตอนกางช่องไฟล์สองช่องอยู่แถวเดียวกันกว้างเท่ากัน และตอนยุบซ้อนกัน; label อยู่เหนือ field
  - AC-65 [T]: idle ไม่ map Cancel/progress; busy map ทั้งคู่และอยู่ในหน้าต่างแม้ status ยาว; จบงานแล้ว progress ยังอยู่และ Cancel ซ่อน
  - AC-66 [T]: placeholder ในช่อง path เป็น overlay label ซึ่ง `old_file_path`/`new_file_path` ยังว่าง และ Compare ยัง disabled
  - AC-67 [T]: collapsed bar มีตัวคั่น "\|" และ encoding เป็นข้อความ muted ไม่มีพื้นสี; results bar ใช้ style ตาม §12.5 และมีปุ่ม D5 ครบ
  - AC-68 [T]: dialog ทั้งสองใช้ token ของ §12.6/§12.7 ไม่มี chips และไม่มี Match และ Update/Delete disabled จนกว่าจะเลือกแถว
  - AC-69 [R]: harness ของ T19 สร้างภาพคู่ mockup/แอปของ 5 จอที่ขนาด logical ตาม mockup (คิด DPI แล้ว) ลงใน `robot_tests/results/visual/`
  - AC-70 [V]: checklist ต่อจอใน T19 ผ่านทุกข้อ และผู้ใช้อนุมัติภาพคู่

- [x] T20: แก้บั๊กจาก review ตามที่ผู้ใช้อนุมัติ 2026-12-23 (ทำหลัง T19 เสร็จ — developer แล้ว qa-tester)
  - 🟠 ระหว่างงานรันอยู่ (`_busy`) ห้ามเปิดไฟล์จาก FolderResultDialog ในหน้าหลัก (double-click / Open in main window): ไม่เรียก `_set_busy(False)`, status bar บอกให้รอหรือกด Cancel ก่อน — Cancel ต้องยังทำงาน
  - 🟡 เริ่มเทียบโฟลเดอร์ → ล้างผลไฟล์คู่เก่าในหน้าหลัก (ตัวเลขผล, stats, ปุ่ม Export disabled) จนกว่าจะเปิดไฟล์ใหม่
  - ห้ามแตะ logic ระดับ module; test ใหม่ใน tests/test_review_fixes.py + Robot ถ้าเกี่ยวกับ flow
  - developer (2026-12-23): แก้แล้ว (`_show_in_main` guard `_busy`, `_clear_file_result` แยกจาก `_clear_results` และเรียกตอนเริ่มเทียบโฟลเดอร์) test ใหม่ 6 ข้อผ่าน — รอ qa-tester (Robot flow) และรอ qa-tester ปรับ `tests/test_auto_collapse.py:354` (`assert shown.result is not None`) ซึ่งยืนยันพฤติกรรมเดิมที่ T20 แก้ จึง fail ตามคาด
  - qa-tester (2026-12-23): ผ่าน — แก้ `tests/test_auto_collapse.py:354` เป็น `result is None`; พิสูจน์ด้วย monkeypatch `_show_in_main` แบบเก่า: test_review_fixes ล้ม 3 ข้อ (busy guard) ผ่าน 3 ข้อที่เหลือ; เพิ่ม `robot_tests/testcases/07_review_fixes.robot` (2 testcase + keyword ใน TextCompareLibrary); pytest ทีละไฟล์ผ่านทุกไฟล์ (test_layout_b 171, test_options_panel 101, test_gui_characterization 121, test_auto_collapse 21, test_dialogs 46, test_review_fixes 6 ฯลฯ); robot ทั้งชุด 35/35 ผ่าน

