# Tasks

> สถานะ: `[ ]` ยังไม่เริ่ม, `[~]` กำลังทำ, `[x]` เสร็จและ test ผ่าน, `[!]` ติดปัญหา

T1–T20 (UI/UX แบบ B) เสร็จทั้งหมด (T13: build exe ด้วย `pyinstaller --onefile --noconsole --name TextCompare text_compare_tool_new.py` และผู้ใช้เปิดตรวจแล้ว 2026-12-23)
งานปรับความเร็ว/ความเสถียรรอบ 2026-12-24 (P-Options, L1–L3, G1–G4, P-CharTab, บั๊ก O2/O4) เสร็จและ test ผ่านทั้งหมด (1015 passed, 2 skipped)
รายละเอียดเต็มดูที่ git history: commit `7492936` (T1–T20), `a2915ea` และ `81a6245` (รอบ 2026-12-24) และไฟล์ `docs/tasks.md` ก่อนถูกล้าง

## ข้อที่ยังเปิดอยู่
- [ ] **build exe ใหม่และให้ผู้ใช้เปิดตรวจด้วยตา** (กฎโปรเจกต์) ดู: หน้าตาเหมือนเดิม, สลับ tab ลื่นขึ้น, tab Statistics/Character changes ไม่ค้าง, จอ scale 125–150% แถว ENCODING/OUTPUT ไม่ถูกตัดด้านล่าง
- [ ] `_display_side_by_side` ยังค้าง UI หลัง Compare กับไฟล์บรรทัดยาวมาก (154 บรรทัด x 20,000 ตัว: แก้กระจาย ~3.5 วินาที, ต่างทั้งบรรทัด ~74 วินาที) มีอยู่ก่อนงานรอบนี้ (ยืนยันกับ a2915ea) ผู้ใช้ยังไม่ได้สั่งแก้
- [ ] `_align_block` ไม่เช็ก cancel: กด Cancel ระหว่างคำนวณโหมดคอลัมน์ที่คอลัมน์กว้าง (200–500 คอลัมน์) worker หยุดช้า 2–4 วินาที ไม่กระทบ UI และผลเก่าถูกทิ้งถูกต้อง
- [ ] robot_tests ยังไม่ได้รันจริง (dry run ผ่าน 35/35 เท่านั้น เพราะชุด visual จับภาพหน้าจอ ต้องได้รับอนุญาตก่อน) test เทียบ mockup `B-StartOptions` (เกณฑ์ 0.08) อาจต้องปรับหลังเอา toggle ออก และยังไม่มี assertion ว่าแผง Options ซ่อนหลังกด "Change files & options"
- [ ] `robot_tests/visual_keywords.py` บรรทัด `DEFAULT_MOCKUP_DIR` มี path ที่มีชื่อบัญชีผู้ใช้อยู่ใน git (มาจาก commit ก่อนหน้า) ควรเปลี่ยนเป็น path ที่อิงตำแหน่งไฟล์
- [ ] รอผู้ใช้ตัดสิน: เพิ่มกฎใน `.claude/CLAUDE.md` 3 ข้อ (งานคู่ขนาน, แจ้งเตือนเมื่อรออนุมัติ, Test ชุดอื่น = robot_tests)
- 🟡 (bug-hunter, ยังไม่แก้) การ์ดไม่จัดระยะใหม่เมื่อเนื้อหาสูงขึ้น (ใส่ filter 7 rules ที่ 1000x700 ขอบล่างแผงเกินเส้น) · "Statistics failed" ถูก cache จนกว่าจะ Compare ใหม่ · checkbox "Multiple filters" (`enable_multiple_filters`) ไม่มีโค้ดอ่านค่า · `stat_pair_count` ตัวแอปไม่ใช้แล้วเหลือแต่ test · `char_changes`/`displayed_stats`/`compare_with_row_stats`/`write_then_replace` อยู่ใต้ GUI class จึงไม่อยู่ใต้ hash guard ของ test_module_unchanged · ชุด test ที่ไวต่อโหลดเครื่อง: tests/test_options_perf.py::test_g_repeated_refresh_is_stable_with_folder_result (เคยล้มเมื่อเครื่องโหลด ผ่านเมื่อรันเดี่ยว)
