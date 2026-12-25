# Code Review — 2026-12-25 (X-Align, โหมดงานเล็ก, เทียบ diff กับ `main`)

## สรุป
ผ่าน — 🔴 0, 🟠 0, 🟡 3 (รอบนี้ 1 ซึ่งมีอยู่ก่อน X-Align, ค้างจากรอบก่อน 2), 🟢 3 และ 🔵 ค้างจากรอบก่อน 1

เงื่อนไขงานเล็ก: แก้ source ไฟล์เดียวและ `cancel=None` เป็นพารามิเตอร์เสริมท้ายของฟังก์ชันภายใน แต่งานแตะการยกเลิก worker ซึ่งใกล้หัวข้อ concurrency (แค่อ่าน Event เดิม ไม่เพิ่ม thread, lock หรือ state ร่วม) ให้หัวหน้าตัดสิน

## 🔴 Critical
- ไม่พบ

## 🟠 High
- ไม่พบ

## 🟡 Medium
- X-Align [text_compare_tool_new.py:3081] (มีอยู่ก่อน นอกขอบเขต task) `_fill_diff_tree` จับคู่บล็อกเดิมซ้ำบน main thread หลัง worker เสร็จ — ไฟล์ที่มีบล็อก replace 400x400 บรรทัด 300 คอลัมน์ `_align_block` ใช้ ~1.9 วินาที หน้าต่างค้างช่วงนั้นและกด Cancel ไม่ได้ (`_set_busy(False)` ทำไปแล้ว) — การส่ง `cancel` เข้าไปไม่ช่วย เพราะ main thread รับการกดปุ่มไม่ได้ ต้องเก็บแถวที่จับคู่แล้วจาก worker มาใช้ หรือย้ายงานไป worker (เกี่ยวกับข้อ `_on_compare_done` ค้างใน `docs/tasks.md`)

## 🟢 Low
- X-Align [tests/test_charchg_qa.py:93, 145] docstring (และ comment "about 0.5 s (the alignment)" ท้าย assert ของ test แรก) ยังบอกว่า `_align_block` ยกเลิกไม่ได้ — คนอ่านเข้าใจผิดว่ายังมีข้อจำกัดนี้ ผล test ไม่กระทบ — แก้ข้อความ
- X-Align [tests/test_align_cancel_qa.py:140-151] `test_item5_stale_result_dropped...` ชื่อและ comment บอกว่าเริ่ม worker ของ Statistics แล้วผลเก่าถูกทิ้ง แต่ test ไม่ได้เปิด tab Statistics และไม่ตรวจข้อความใน tab ตรวจแค่ Compare → Cancel → Compare ใหม่ — เรื่องผลเก่ามี test อื่นคุมอยู่ (`tests/test_stats_worker.py:183`, `tests/test_charchg_qa.py:143`) — แก้ชื่อ/comment หรือเพิ่มการเปิด tab
- X-Align [docs/tasks.md:17-19] task เป็น `[x]` แต่บรรทัดย่อยยังเขียน "รอ qa-tester" และข้อความเดิมของปัญหาเดียวกันยังเป็น `[ ]` — session ถัดไปจะเห็นเป็นงานค้าง — ลบบรรทัด 19 และแก้บรรทัด 18

## รอบก่อน

รีวิว 2026-12-22 และ 2026-12-23 (T16–T18) ไม่มี 🔴 Critical และ 🟠 Major ที่แก้แล้วทั้งหมด
เนื้อหาเต็มดูที่ git history: commit `7492936` (ไฟล์ `docs/review.md` ก่อนถูกล้าง)

## ข้อที่ยังเปิดอยู่ (ผู้ใช้ตัดสินแล้วว่าไม่ทำ 2026-12-23)
- 🟡 เลขบรรทัด 7 หลักใน Folder gutter ถูกตัดเหลือ 6 หลัก (ค้างจากรอบก่อน)
- 🟡 `_handled` ไม่ถูกรีเซ็ตใน `_refresh_list` (ค้างจากรอบก่อน)
- 🔵 security-auditor: ข้อความ error ของ worker อาจแสดงเนื้อหาไฟล์ (ส่วน "บันทึก unified diff ไม่ atomic" แก้แล้วใน commit `a2915ea` ด้วย `write_then_replace`) (ค้างจากรอบก่อน)
