# Tasks

> สถานะ: `[ ]` ยังไม่เริ่ม, `[~]` กำลังทำ, `[x]` เสร็จและ test ผ่าน, `[!]` ติดปัญหา

T1–T20 (UI/UX แบบ B) เสร็จทั้งหมด (T13: build exe ด้วย `pyinstaller --onefile --noconsole --name TextCompare text_compare_tool_new.py` และผู้ใช้เปิดตรวจแล้ว 2026-12-23)
งานปรับความเร็ว/ความเสถียรรอบ 2026-12-24 (P-Options, L1–L3, G1–G4, P-CharTab, บั๊ก O2/O4) และ P-SideBySide, R-MockupDir เสร็จและ test ผ่าน (suite เต็ม 1073 passed, 2 skipped ก่อนเพิ่ม test_sbs_long_lines_risks.py ซึ่งรันแยกผ่าน; robot dry run 35/35; robot จริงชุด 01-05 และ 07 ผ่าน 11/11)
ผลวัด P-SideBySide: บรรทัดยาว 20,000 ตัว main thread ค้างหลัง Compare จาก ~4.7 วินาที (กรณีต่างทั้งบรรทัด HEAD เกิน 60 วินาที) เหลือ ~0.7-1.0 วินาที; ไฟล์ปกติ 1k/20k/100k ไม่ต่างจาก HEAD อย่างชัดเจน (20k/100k `on_compare_done` อาจสูงกว่า ~12% แต่อยู่ในช่วง noise)
รายละเอียดเต็มดูที่ git history: commit `7492936` (T1–T20), `a2915ea`, `81a6245` (รอบ 2026-12-24) และ commit ของ P-SideBySide

## ข้อที่ยังเปิดอยู่
- [ ] **build exe ใหม่และให้ผู้ใช้เปิดตรวจด้วยตา** (กฎโปรเจกต์) exe ล่าสุด `dist/2026-12-24/TextCompare.exe` สร้างก่อนงาน P-SideBySide ดู: หน้าตาเหมือนเดิม, สลับ tab ลื่นขึ้น, tab Statistics/Character changes/Side by side ไม่ค้าง, จอ scale 125–150% แถว ENCODING/OUTPUT ไม่ถูกตัดด้านล่าง
- [ ] **บั๊กเดิม (ผู้ใช้สั่งปล่อยไว้)** `_goto_prev_diff` กด Previous Difference ครั้งแรกตอน `current_diff_index = -1` ข้ามกลุ่มสุดท้ายไปกลุ่มรองสุดท้าย (`(-1 - 1) % n = n-2`) ควรไปกลุ่มสุดท้าย; ข้อสังเกตเล็ก: Clear แล้ว Compare ใหม่ขณะ tab Side by side เปิดอยู่ สตาร์ท worker ซ้ำ 2 ครั้ง (ตัวแรกถูก cancel ผลถูก)
- [ ] robot ชุด 06 (visual) ยังไม่ได้รันเพราะไม่มีไฟล์ mockup PNG 5 ไฟล์ (`B-Start`, `B-StartOptions`, `B-Results`, `Folder`, `Filters`) ตั้ง `TEXTCOMPARE_MOCKUP_DIR` ชี้โฟลเดอร์ที่มีไฟล์ แล้วรัน (เกณฑ์เทียบ `B-StartOptions` 0.08 อาจต้องปรับหลังเอา toggle ออก) และยังไม่มี assertion ว่าแผง Options ซ่อนหลังกด "Change files & options"; ถ้ารัน robot ต้องเคลียร์ `PYTHONIOENCODING=utf-8:surrogateescape` ใน shell ก่อน
- [ ] ตอนรัน robot 05_cancel มี stderr `Variable.__del__ ... main thread is not in main loop` 3 ครั้ง และ pytest ใน `tests/test_qa_final.py` ก็มี warning แบบเดียวกัน (tk.Variable ถูกเก็บกวาดจาก thread อื่นตอน teardown, test ยังผ่าน, ยังไม่ได้สอบสวน)
- [ ] หน้าต่างผลโฟลเดอร์: preview (`FolderResultDialog._on_select`) ยังเรียก `build_side_by_side` และแทรกบน main thread จึงยังค้างกับไฟล์บรรทัดยาวแบบเดิม
- [ ] tab Unified diff กับไฟล์ที่มีบรรทัดเดียวยาวมากยังไม่ได้วัด
- [ ] Side by side กับไฟล์บรรทัดยาวที่ต่างทั้งบรรทัด: Next Difference ครั้งละ ~0.1 วินาที (1 กลุ่มครอบ 100 บรรทัดยาว) และ csv กว้าง 300 คอลัมน์เปิด tab ครั้งแรกช้าลง ~0.28 วินาที (งานย้ายจาก Compare มาตอนเปิด tab)
- [ ] `_align_block` ไม่เช็ก cancel: กด Cancel ระหว่างคำนวณโหมดคอลัมน์ที่คอลัมน์กว้าง (200–500 คอลัมน์) worker หยุดช้า 2–4 วินาที ไม่กระทบ UI และผลเก่าถูกทิ้งถูกต้อง
- 🟡 (bug-hunter, ยังไม่แก้) การ์ดไม่จัดระยะใหม่เมื่อเนื้อหาสูงขึ้น (ใส่ filter 7 rules ที่ 1000x700 ขอบล่างแผงเกินเส้น) · "Statistics failed" ถูก cache จนกว่าจะ Compare ใหม่ · checkbox "Multiple filters" (`enable_multiple_filters`) ไม่มีโค้ดอ่านค่า · `stat_pair_count` ตัวแอปไม่ใช้แล้วเหลือแต่ test · `char_changes`/`displayed_stats`/`compare_with_row_stats`/`write_then_replace` อยู่ใต้ GUI class จึงไม่อยู่ใต้ hash guard ของ test_module_unchanged · ชุด test ที่ไวต่อโหลดเครื่อง: tests/test_options_perf.py::test_g_repeated_refresh_is_stable_with_folder_result (เคยล้มเมื่อเครื่องโหลด ผ่านเมื่อรันเดี่ยว)
