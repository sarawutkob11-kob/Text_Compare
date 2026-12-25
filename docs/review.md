# Code Review — 2026-12-25 (X-Freeze, โหมดงานเล็ก, เทียบ diff กับ `main` 137c562)

## สรุป
ผ่าน — 🔴 0, 🟠 0, 🟡 3 (รอบนี้ 1, ค้างจากรอบก่อน 2), 🟢 3 และ 🔵 ค้างจากรอบก่อน 1

ยังเข้าเงื่อนไขงานเล็ก: แก้ source ไฟล์เดียว, `plans=None` ต่อท้ายพารามิเตอร์เดิม, ไม่เพิ่ม thread หรือ lock

## 🔴 Critical
- ไม่พบ

## 🟠 High
- ไม่พบ

## 🟡 Medium
- X-Freeze [tests/test_freeze_plan_qa.py:15-28] fixture `before` อ่านโค้ดอ้างอิงจาก `git show HEAD:` — พอ commit งานนี้ HEAD คือโค้ดใหม่ จึงเสีย baseline ก่อน X-Freeze: test ที่ใช้ `before` (e2e, non-column, option change, `ALIGN_MAX_CELLS`) เทียบโค้ดกับตัวเองเมื่อ working tree สะอาด (วันนี้ยังใช้ได้ และ `tests/test_freeze_plan.py` ยังเทียบแถวกับสำเนาตรึงใน golden) — ตรึงเป็น commit `137c562` หรือเพิ่มสำเนาตรึงของ commit นั้น (สำเนา `golden/options_before` ใช้แทนไม่ได้ เพราะไม่มี `compare_with_row_stats`) และแก้ docstring บรรทัด 1-2 ที่บอกว่าใช้ `golden/options_before`

## 🟢 Low
- X-Freeze [text_compare_tool_new.py:4498, 4508] แผนถูกเก็บครบทุกบล็อกและอยู่กับ `res` จนผลถูกแทนที่หรือล้าง โหมดโฟลเดอร์ถือไว้ทุกไฟล์ใน `entries[*]["res"]` — วัดได้ ~1.8-2.0 MiB ต่อ 20,000 คู่บรรทัด (~100 ไบต์ต่อคู่) โตตามจำนวนบรรทัดที่ต่าง แต่ตารางใช้แค่ `MAX_TREE_ROWS` แถวแรก — ถ้าจะลด ให้หยุดเก็บแผนเมื่อนับแถวเกิน `MAX_TREE_ROWS`
- X-Freeze [tests/test_freeze_plan_qa.py:126-137, 153-172] `test_stale_foreign_plan_misuse_is_detectable` ไม่มี assert จึงผ่านเสมอ และ `test_cancel_mid_..._leaves_no_partial_plans_in_result` ไม่ได้ตรวจแผนใน res ตรวจแค่ว่าเกิด `Cancelled` และหยุดเร็ว — ชื่อบอกเกินสิ่งที่ตรวจ — ลบหรือแก้ชื่อ
- X-Freeze [docs/tasks.md:13, 24] บรรทัด 13 ยังเขียน "รอ qa-tester" และข้อ 🟡 บรรทัด 24 (ปัญหาเดียวกัน) ยังเป็น `[ ]` — session ถัดไปจะเห็นเป็นงานค้าง — ปรับสถานะ

## รอบ X-Align (2026-12-25)
- 🟡 X-Align [text_compare_tool_new.py:3081] `_fill_diff_tree` จับคู่บล็อกเดิมซ้ำบน main thread (~1.9 วินาที กด Cancel ไม่ได้) → ปิดแล้ว (X-Freeze)
- 🟢 X-Align [tests/test_charchg_qa.py:93, 145] docstring/comment บอกว่า `_align_block` ยกเลิกไม่ได้ → ปิดแล้ว
- 🟢 X-Align [tests/test_align_cancel_qa.py:140-151] ชื่อ test ไม่ตรงกับที่ตรวจ → ปิดแล้ว
- 🟢 X-Align [docs/tasks.md] สถานะและข้อความซ้ำของ X-Align → ปิดแล้ว

## รอบก่อน

รีวิว 2026-12-22 และ 2026-12-23 (T16–T18) ไม่มี 🔴 Critical และ 🟠 Major ที่แก้แล้วทั้งหมด
เนื้อหาเต็มดูที่ git history: commit `7492936` (ไฟล์ `docs/review.md` ก่อนถูกล้าง)

## ข้อที่ยังเปิดอยู่ (ผู้ใช้ตัดสินแล้วว่าไม่ทำ 2026-12-23)
- 🟡 เลขบรรทัด 7 หลักใน Folder gutter ถูกตัดเหลือ 6 หลัก (ค้างจากรอบก่อน)
- 🟡 `_handled` ไม่ถูกรีเซ็ตใน `_refresh_list` (ค้างจากรอบก่อน)
- 🔵 security-auditor: ข้อความ error ของ worker อาจแสดงเนื้อหาไฟล์ (ส่วน "บันทึก unified diff ไม่ atomic" แก้แล้วใน commit `a2915ea` ด้วย `write_then_replace`) (ค้างจากรอบก่อน)
