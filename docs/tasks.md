# Tasks

> สถานะ: `[ ]` ยังไม่เริ่ม, `[~]` กำลังทำ, `[x]` เสร็จและ test ผ่าน, `[!]` ติดปัญหา

T1–T20 เสร็จทั้งหมด (T13: build exe ด้วย `pyinstaller --onefile --noconsole --name TextCompare text_compare_tool_new.py` และผู้ใช้เปิดตรวจแล้ว 2026-12-23)
รายละเอียดเต็มดูที่ git history: commit `7492936` (ไฟล์ `docs/tasks.md` ก่อนถูกล้าง)

## ข้อที่ยังเปิดอยู่
- [~] P-Options (QA รอบสุดท้าย: suite เดิมผ่านหมด แต่พบบั๊ก O4 ใน tests/test_qa_final.py::test_switching_encoding_modes_keeps_output_row_inside — สลับ Auto-detect -> Same for both ที่ความกว้าง ~1000 combobox OUTPUT ล้นแผง 58 px เพราะ _layout_output_row ใช้ reqwidth เก่า; รอ developer แก้): เอาปุ่ม Options (toggle/badge/summary) ออก ให้แผง Options แสดงตลอด (เหตุผล: toggle ช้า ~0.4-0.5 วินาทีต่อการกด) คงของจากรอบก่อน: `_apply_card_fill` ครั้งเดียว, `_refresh_results_view` ข้าม pack เมื่อสถานะไม่เปลี่ยน, debounce `_on_root_configure` + `_cancel_layout_jobs`. แก้ test ที่อิง toggle แล้ว (developer ทำเสร็จ รอ qa-tester ตรวจและตัดสินใจ build exe)
  - L1/L2/L3 (developer, รอ qa-tester): L1 ซ่อน `options_panel` ตอนมีผล (`_apply_card_fill`/`_show_options_panel`; Clear Results คืนแผง) แก้ test_min ข้างล่างผ่านแล้ว · L2 `_on_folder_done` เรียก `_collapse_input` ก่อน `_refresh_results_view` · L3 แถว OUTPUT ขึ้นบรรทัดใหม่เมื่อไม่พอ (`_layout_output_row`) · test ใหม่: tests/test_layout_l.py
  - L1b (developer, รอ qa-tester): แผง options ซ่อนเฉพาะเมื่อพื้นที่ผลเหลือ < `TextComparisonApp.MIN_NOTEBOOK_WITH_OPTIONS` (200px) ตัดสินใจใน `_options_panel_fits` (เรียกจาก `_apply_card_fill`) แสดงเมื่อหน้าต่างสูง ~>= 913px (จอนี้) · test: tests/test_layout_l.py (ท้ายไฟล์), tests/test_layout_b.py (keep_panel_hidden)
  - QA (รอบก่อน): tests/test_min_window.py::test_min_file_result_after_change_files_and_options fail (Compare -> Change files & options ที่ 1000x700 notebook สูง 1 px; ต้องสูง >= ~850 px ถึงได้ 137 px) คง `[~]` รอ developer แก้
- [x] G1–G4 (logic, developer ทำเสร็จ, qa-tester ผ่านแล้ว; test ใหม่: tests/test_logic_g.py) helper ใหม่อยู่ใต้ GUI class จึงไม่แตะ hash ใน test_module_unchanged
  - G1 Statistics นับตัวอักษรบรรทัดยาว: `char_changes` ใช้ร่วมกับแท็บ Character changes (ตัดหัว/ท้ายร่วม + autojunk=False) แจ้งในข้อความเมื่อเทียบได้บางส่วน; ลิมิต `STAT_MAX_MIDDLE`, `STAT_PAIR_WORK`, `STAT_WORK_LIMIT`; บรรทัดยาวคำนวณใน worker เสมอ (`stats_run_inline`)
  - G2 Save diff: `write_then_replace` เขียน `.tmp` แล้ว `os.replace` (unified/context/HTML)
  - G3 `clear_btn` ปิดตอน busy และ `_clear_results` ไม่ทำงานตอน busy
  - G4 ยอดสรุปโหมดคอลัมน์นับจากแถวที่ตารางแสดง: `compare_with_row_stats` / `displayed_stats` (`count_changes`/`compare_files` และ golden คงค่าเดิม)

  - หมายเหตุ: แก้บั๊ก OUTPUT row ล้นแผงหลังสลับ Encoding mode ที่ ~1000 px แล้ว (idle job ที่ update_idletasks ก่อนวัด, cancel ใน _cancel_layout_jobs); suite เต็ม 932 passed, 2 skipped. เป็นบั๊กข้อสุดท้ายที่ทราบ รอ qa-tester ยืนยัน
- [x] P-CharTab (qa-tester ผ่าน: suite เต็ม 1015 passed, 2 skipped; golden ตรวจซ้ำกับ a2915ea ตรง): แท็บ Character changes ไม่ค้าง UI กับไฟล์บรรทัดยาว
  - ผลเล็ก (`char_tab_run_inline`: ไม่มีบรรทัด >= 200 ตัว, งานรวม <= `CHAR_TAB_INLINE_WORK` 200,000, แถวต่าง <= `CHAR_TAB_INLINE_ROWS` 5,000) เติมทันทีหลัง Compare; ที่เหลือคำนวณใน worker เมื่อเปิดแท็บครั้งแรก (`_fill_character_tab`, `char_change_segments`, queue kind "charchg") แล้วเติมทีละช่วง (`_insert_character_slice`)
  - ข้อความ/สีเหมือน commit a2915ea · test ใหม่: tests/test_charchg_worker.py + tests/golden/char_tab.json
  - ยังค้างนอกขอบเขต: `_display_side_by_side` ยังค้าง UI หลัง Compare กับไฟล์บรรทัดยาว (154 บรรทัด x 20,000 ตัว: แก้กระจาย 200 จุด/บรรทัด ~3.5 วินาที, ต่างกันทั้งบรรทัด ~74 วินาที)
