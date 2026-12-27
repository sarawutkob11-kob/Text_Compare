# Tasks

> สถานะ: `[ ]` ยังไม่เริ่ม, `[~]` กำลังทำ, `[x]` เสร็จและ test ผ่าน, `[!]` ติดปัญหา

T1–T20 (UI/UX แบบ B) เสร็จทั้งหมด (T13: build exe ด้วย `pyinstaller --onefile --noconsole --name TextCompare text_compare_tool_new.py` และผู้ใช้เปิดตรวจแล้ว 2026-12-23)
งานปรับความเร็ว/ความเสถียรรอบ 2026-12-24 (P-Options, L1–L3, G1–G4, P-CharTab, บั๊ก O2/O4) และ P-SideBySide, R-MockupDir เสร็จและ test ผ่าน (suite เต็ม 1073 passed, 2 skipped ก่อนเพิ่ม test_sbs_long_lines_risks.py ซึ่งรันแยกผ่าน; robot dry run 35/35; robot จริงชุด 01-05 และ 07 ผ่าน 11/11)
ผลวัด P-SideBySide: บรรทัดยาว 20,000 ตัว main thread ค้างหลัง Compare จาก ~4.7 วินาที (กรณีต่างทั้งบรรทัด HEAD เกิน 60 วินาที) เหลือ ~0.7-1.0 วินาที; ไฟล์ปกติ 1k/20k/100k ไม่ต่างจาก HEAD อย่างชัดเจน (20k/100k `on_compare_done` อาจสูงกว่า ~12% แต่อยู่ในช่วง noise)
รอบ 2026-12-25 (สาขา fix/followups-2026-12-25): แก้ Previous Difference ครั้งแรกให้ไปกลุ่มสุดท้าย, preview หน้าต่างผลโฟลเดอร์ย้ายไป worker (บรรทัดยาว 20,000 ตัว เลือกไฟล์ค้าง 8.6-9 วินาที → 0.03 วินาที), แก้ warning `Variable.__del__` (หน้าต่างผลโฟลเดอร์ค้างอยู่ใน reference cycle `listbox.d` แล้วถูกเก็บกวาดจาก thread อื่น ตัดวงจรตอนปิดหน้าต่าง) จำกัดความยาวบรรทัดใน Unified diff (X-Unified) suite เต็ม 1135 passed, 2 skipped; robot dry run 35/35
รายละเอียดเต็มดูที่ git history: commit `7492936` (T1–T20), `a2915ea`, `81a6245` (รอบ 2026-12-24), commit ของ P-SideBySide และ commit ของสาขา fix/followups-2026-12-25
รอบ 2026-12-27 (commit `f6d8e05`, merge `e32f02e`): X-Freeze, X-Align และ X-Y1 ถึง X-Y12 เสร็จ ผู้ใช้ตรวจ `dist/2026-12-27/TextCompare.exe` ผ่านแล้ว (รุ่นก่อนหน้าที่เก็บไว้: `dist/2026-12-25_c`) รันชุดเต็ม 1515 passed, 2 skipped, 1 failed (test ขึ้นกับเวลา แก้แล้ว รันเฉพาะไฟล์ที่เกี่ยวข้องผ่าน 67 + 235 ไม่ได้รันชุดเต็มซ้ำ)

## ข้อที่ยังเปิดอยู่
- [ ] (ผู้ใช้สั่งบันทึกเป็นข้อเปิด 2026-12-25) 🟢 จาก code-reviewer รอบ X-Y1: (1) ผลเล็กที่คำนวณบน main thread (`_fill_statistics_tab` inline) ไม่มี try/except ถ้า error tab ว่างเงียบ (2) ข้อความ "Statistics failed" ไม่บอกวิธีลองใหม่ (คลิกหัว tab ที่เปิดอยู่ไม่ลองใหม่ ต้องสลับ tab ไปกลับ) (3) `tests/test_stats_worker_risks.py:387-388` assert `_stats_running` ซ้ำ และ `is not res` ควรเป็น `is None`
- [x] **S-Y10** (ผู้ใช้สั่งแก้ 2026-12-27, รายละเอียดบั๊กอยู่ในข้อ X-Y10 ถัดไป) เกณฑ์ผ่าน เมื่อการใส่ "Calculating..." โยน error ใน `_fill_side_by_side_tab`, `_fill_character_tab` หรือ `_fill_statistics_tab`:
  (1) ธง running เป็น False และไม่มี worker ค้าง
  (2) tab แสดง "Side by side failed: …" / "Character changes failed: …" / "Statistics failed: …" และช่องกลับเป็นอ่านอย่างเดียว
  (3) error ถูกรายงานผ่าน `report_callback_exception` ไม่เงียบ
  (4) เปิด tab ซ้ำแล้วคำนวณใหม่ได้สำเร็จ (ไม่ cache ความล้มเหลว)
  (5) ถ้าใส่ข้อความ failed ไม่ได้ด้วย ธง running ยังเป็น False และช่องไม่ค้างให้พิมพ์ได้
  (6) ทางปกติไม่เปลี่ยนพฤติกรรม
- [x] **X-Y10** (แก้แล้วใน S-Y10 2026-12-27; ข้อความเดิมของบั๊ก) 🟡 error ตอนใส่ "Calculating..." ทำให้ Side by side, Character changes และ Statistics ว่าง ธง running ค้าง ไม่ลองใหม่ (qa-tester ยืนยันด้วย error จำลอง มีมาตั้งแต่โค้ดเดิม); Statistics ไม่มีข้อความ failed และช่องค้าง `normal`; exe `--noconsole` ไม่มี stderr ให้เห็น; 🟢 ถ้าใส่ข้อความ failed ไม่ได้ด้วย ช่องว่างและพิมพ์ได้
- [ ] (ผู้ใช้สั่งแล้ว 2026-12-25 ให้ไม่แตะ) checkbox "Multiple filters" (`enable_multiple_filters`) ไม่มีโค้ดอ่านค่า และ `stat_pair_count` ตัวแอปไม่ใช้แล้วเหลือแต่ test เป็นการตัดสินใจเรื่องฟีเจอร์ ยังไม่ตัดสิน
- [ ] หน้าตั้งค่าที่จอ scale 125-150% ขนาดหน้าต่าง 1000x700: แผงถูกตัดตั้งแต่ไม่มี filter (จำลองด้วย `tk scaling`: -163px / -316px) ยังไม่ได้ตรวจบนจอ scale จริง การจัดระยะใหม่ของ X-Y2 แก้ไม่ได้
- [ ] robot ชุด 06 (visual) ยังไม่ได้รันเพราะไม่มีไฟล์ mockup PNG 5 ไฟล์ (`B-Start`, `B-StartOptions`, `B-Results`, `Folder`, `Filters`) ตั้ง `TEXTCOMPARE_MOCKUP_DIR` ชี้โฟลเดอร์ที่มีไฟล์ แล้วรัน (เกณฑ์เทียบ `B-StartOptions` 0.08 อาจต้องปรับหลังเอา toggle ออก) และยังไม่มี assertion ว่าแผง Options ซ่อนหลังกด "Change files & options"; ถ้ารัน robot ต้องเคลียร์ `PYTHONIOENCODING=utf-8:surrogateescape` ใน shell ก่อน
- [ ] Unified diff (แก้แล้ว 2026-12-25 ด้วยเพดาน `UNIFIED_LINE_CHARS` = 1000 ตัว/บรรทัด พร้อมข้อความ "… [+N chars hidden]"; ส่วนที่เกินดู/คัดลอก/ค้นหาจากแผงไม่ได้ ใช้ Save diff หรือ Excel) ที่ยังเหลือ: `_on_compare_done` ค้าง main thread 0.8-5.9 วินาทีกับบรรทัดยาว ส่วนใหญ่มาจาก `_fill_diff_tree` (tab Differences 20,000 แถว) ไม่ใช่ Unified (ไฟล์ปกติ 20k บรรทัดก็ค้างราว 1.5 วินาที); `MAX_UNIFIED_LINES` จำกัดที่จำนวนบรรทัด ไม่ใช่จำนวนตัวอักษร; หมายเหตุ: ตัวเลข "เลื่อนทั้งไฟล์ 13-23 วินาที" จากการวัดรอบแรกไม่ตรงกับการวัดซ้ำ (ที่ช้าจริงคือเลื่อนแนวนอน 300 ก้าว ไม่จำกัด >20 วินาที, จำกัด 1000 ตัว 0.52 วินาที) ให้ถือว่าไม่แน่นอน
- [ ] Side by side กับไฟล์บรรทัดยาวที่ต่างทั้งบรรทัด: Next Difference ครั้งละ ~0.1 วินาที (1 กลุ่มครอบ 100 บรรทัดยาว) และ csv กว้าง 300 คอลัมน์เปิด tab ครั้งแรกช้าลง ~0.28 วินาที (งานย้ายจาก Compare มาตอนเปิด tab)
- [ ] Clear แล้ว Compare ใหม่ขณะ tab Side by side เปิดอยู่ สตาร์ท worker ซ้ำ 2 ครั้ง (ตัวแรกถูก cancel ผลถูกต้อง) และ preview โฟลเดอร์: บรรทัดยาว ≥200 ตัวขึ้น "Calculating..." แวบหนึ่งแม้ไฟล์เล็ก, ส่วนจัดวางบรรทัดยาวที่มองเห็นยังค้าง ~0.2-0.45 วินาที, เลือกไฟล์เดิมซ้ำคำนวณใหม่ (ไม่มี cache), ไฟล์บรรทัดสั้นจำนวนมากยังสร้างบน main thread (วัดถึง 5,000 บรรทัด)
- [ ] 🟢 (X-Freeze) กรณี 20,000 แถว `_on_compare_done` รอบแรกวัดได้ 1.08 วินาที (รอบถัดไป 0.52-0.57) สูงกว่า baseline 0.7-0.8 ยังไม่ทราบสาเหตุ (อาจเป็น noise/วอร์มอัป)
- [ ] 🟢 (X-Freeze) `iter_diff_rows`/`iter_column_diff_rows` ไม่ตรวจว่า `plans` ตรงกับข้อมูลที่ส่งเข้ามา (แผนของการเทียบอื่นที่คีย์ชนกันถูกใช้โดยไม่ error) ในแอปไม่เกิดเพราะ `res` สร้างและอ่านเป็นชุดเดียวกัน
- [ ] 🟢 test ยังหน่วง 5→600ms แบบเดียวกัน อาจล้มสุ่มเมื่อเครื่องช้า: `tests/test_charchg_worker.py:352`, `tests/test_folder_preview_long_lines.py:297`, `tests/test_poll_queue_errors_qa.py:18`
