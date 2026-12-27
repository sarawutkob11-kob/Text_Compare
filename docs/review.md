# Code Review — 2026-12-25

## สรุป
ผ่าน — 🔴 0, 🟠 0, 🟡 2 (ค้างจากรอบก่อน ผู้ใช้ตัดสินแล้วว่าไม่ทำ), 🟢 7 (รอบล่าสุด 3, ค้างจากรอบก่อน 4) และ 🔵 ค้างจากรอบก่อน 1 (นับเฉพาะข้อที่ยังเปิด)

รอบล่าสุดคือ "รอบ X-Y1 ถึง X-Y12" ท้ายไฟล์ หัวข้อ 🔴/🟠/🟡/🟢 ด้านล่างนี้เป็นของรอบ X-Freeze (เทียบ diff กับ `main` 137c562)

## 🔴 Critical
- ไม่พบ

## 🟠 High
- ไม่พบ

## 🟡 Medium
- X-Freeze [tests/test_freeze_plan_qa.py:15-28] fixture `before` อ่านโค้ดอ้างอิงจาก `git show HEAD:` — พอ commit งานนี้ HEAD คือโค้ดใหม่ จึงเสีย baseline ก่อน X-Freeze: test ที่ใช้ `before` (e2e, non-column, option change, `ALIGN_MAX_CELLS`) เทียบโค้ดกับตัวเองเมื่อ working tree สะอาด (วันนี้ยังใช้ได้ และ `tests/test_freeze_plan.py` ยังเทียบแถวกับสำเนาตรึงใน golden) — ตรึงเป็น commit `137c562` หรือเพิ่มสำเนาตรึงของ commit นั้น (สำเนา `golden/options_before` ใช้แทนไม่ได้ เพราะไม่มี `compare_with_row_stats`) และแก้ docstring บรรทัด 1-2 ที่บอกว่าใช้ `golden/options_before` → ปิดแล้ว (ตรึงที่ `137c562`)

## 🟢 Low
- X-Freeze [text_compare_tool_new.py:4498, 4508] แผนถูกเก็บครบทุกบล็อกและอยู่กับ `res` จนผลถูกแทนที่หรือล้าง โหมดโฟลเดอร์ถือไว้ทุกไฟล์ใน `entries[*]["res"]` — วัดได้ ~1.8-2.0 MiB ต่อ 20,000 คู่บรรทัด (~100 ไบต์ต่อคู่) โตตามจำนวนบรรทัดที่ต่าง แต่ตารางใช้แค่ `MAX_TREE_ROWS` แถวแรก — ถ้าจะลด ให้หยุดเก็บแผนเมื่อนับแถวเกิน `MAX_TREE_ROWS` (ค้างจากรอบก่อน)
- X-Freeze [tests/test_freeze_plan_qa.py:126-137, 153-172] `test_stale_foreign_plan_misuse_is_detectable` ไม่มี assert จึงผ่านเสมอ และ `test_cancel_mid_..._leaves_no_partial_plans_in_result` ไม่ได้ตรวจแผนใน res ตรวจแค่ว่าเกิด `Cancelled` และหยุดเร็ว — ชื่อบอกเกินสิ่งที่ตรวจ — ลบหรือแก้ชื่อ → ปิดแล้ว
- X-Freeze [docs/tasks.md:13, 24] บรรทัด 13 ยังเขียน "รอ qa-tester" และข้อ 🟡 บรรทัด 24 (ปัญหาเดียวกัน) ยังเป็น `[ ]` — session ถัดไปจะเห็นเป็นงานค้าง — ปรับสถานะ → ปิดแล้ว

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

## รอบ X-Y1 (2026-12-25, เทียบ diff กับ HEAD `bd728d5`)

ผ่าน — 🔴 0, 🟠 0, 🟡 1 (บั๊กเดิมนอกขอบเขต), 🟢 3 (นับเฉพาะรอบนี้ ข้อเก่าด้านบนไม่ได้ตรวจซ้ำ และไม่ได้ตรวจ X-Y3/X-Y4 ที่อยู่ใน working tree เดียวกัน)

- 🟡 X-Y1 (นอกขอบเขต, มีอยู่ก่อน) [text_compare_tool_new.py:3373, 3401] "Character changes failed" ถูก cache: worker ส่งข้อความ error เป็น segs ปกติ แล้ว `_insert_character_slice` ตั้ง `_charchg_for = res` เสมอ — เปิด tab ซ้ำไม่คำนวณใหม่จนกว่าจะ Compare ใหม่ — ส่งธง ok ผ่านคิว "charchg" แบบเดียวกับ Statistics → ปิดแล้ว (X-Y5)
- 🟢 X-Y1 (มีอยู่ก่อน) [text_compare_tool_new.py:3491] ผลเล็กที่คำนวณบน main thread ไม่มี try/except ถ้า error tab จะว่างโดยไม่มีข้อความ "Statistics failed" (exe แบบ `--noconsole` ไม่เห็น traceback ด้วย) ตอนนี้เปิด tab ซ้ำแล้วลองใหม่ได้ แต่ผู้ใช้ไม่รู้ว่าล้ม ยังไม่พบข้อมูลที่ทำให้เกิดจริง — แสดงข้อความแบบเดียวกับ worker (ค้างจากรอบก่อน)
- 🟢 X-Y1 [text_compare_tool_new.py:3504] ข้อความ failed ไม่บอกวิธีลองใหม่: คลิกหัว tab Statistics ที่เปิดอยู่ไม่เกิด `<<NotebookTabChanged>>` และปุ่ม Statistics อยู่ใน tab Character changes (บรรทัด 2525) ผู้ใช้จึงต้องสลับ tab ไปกลับ ยอมรับได้ตามเกณฑ์ผ่าน — ถ้าจะปรับ ให้เติมข้อความเช่น "Open this tab again to retry." (ค้างจากรอบก่อน)
- 🟢 X-Y1 [tests/test_stats_worker_risks.py:387-388] `assert not app._stats_running` ซ้ำกับ `pump_until` บรรทัด 385 และ `is not res` หลวมกว่าค่าที่ควรเป็น — ใช้ `app._stats_for is None` (ส่วนที่ตรวจข้อความและ traceback ยังอยู่ครบ test ไม่ได้หลวมลง) (ค้างจากรอบก่อน)

## รอบ X-Y1 ถึง X-Y12 (2026-12-25, เทียบ working tree กับ `bd728d5`)

ผ่าน — 🔴 0, 🟠 0, 🟡 0, 🟢 3 (ปัญหาใหม่ของรอบนี้ ขอบเขต: X-Y1 ถึง X-Y9, X-Y11, X-Y12)

- 🟢 X-Y8/X-Y11 [text_compare_tool_new.py:3262-3267, 3387-3391] Side by side หรือ Character changes ของผลเล็กล้มตอน Compare: เดิมมี popup "Error while showing results" ตอนนี้สถานะขึ้น "Comparison complete" และข้อความ failed อยู่ใน tab นั้นที่เดียว ผู้ใช้ exe `--noconsole` ที่ไม่เปิด tab จะไม่รู้ว่าล้ม ตรงตามเกณฑ์ผ่าน และดีกว่าเดิมที่ผลส่วนที่เหลือไม่ขึ้น ยังไม่พบสิ่งที่ทำให้เกิดเองในการใช้งานจริง — ถ้าจะปรับ ให้เติมในข้อความสถานะว่า tab ไหนแสดงไม่ได้
- 🟢 X-Y12 [tests/test_encoding_row_shrink_qa.py:57-63, 75-81] `_requested()` ตัดความสูงจริงของแผงและตำแหน่ง y ของ OUTPUT ออก โดยให้เหตุผลว่าเป็นเรื่องของ X-Y2 แล้ว `print` ค่าแทนการ assert ตอนนี้ X-Y2 เสร็จแล้ว ถ้าความสูงเพี้ยนในกรณี 7 rules test นี้ไม่จับ (กรณี 1000x700 มี `test_card_refit.py::test_seven_rules_fit_after_encoding_round_trip` จับอยู่) — เทียบ `_layout()` เต็มและเอา `print` ออก
- 🟢 [docs/tasks.md:23, 28, 32, 35, 38, 42, 45-50, 62] กระดานไม่ตรงกับสถานะจริง: X-Y5 เป็น `[x]` แต่ไม่มีบันทึกผล developer/qa-tester; หลายข้อยังเขียน "รอ qa-tester" เหนือบรรทัดที่บอกว่าผ่านแล้ว; บรรทัด 62 ยังระบุเรื่องที่แก้แล้วว่า "ยังไม่แก้"; ข้อเปิด scale 125-150% อยู่ในเนื้อของ X-Y2 ที่เป็น `[x]` จึงอาจหายตอนล้าง `docs/` หลัง commit — ปรับข้อความ และแยก scale 125-150% เป็น `[ ]` ของตัวเอง

### ผลตรวจจุดที่ระบุ
- `_poll_queue` [2806-2819]: error แยกทีละข้อความ, รายงานผ่าน `report_callback_exception`, หยุดเฉพาะเมื่อหน้าต่างหายไป, มีรอบ poll เดียว; popup ของ error อื่นใน "done" ยังอยู่ (`test_done_callback_exception_shows_error`)
- ธง running และ cache ของสาม tab: ผลเก่ายังถูกทิ้งด้วย `gen` และตั้ง `_*_for` หลังแสดงครบเท่านั้น
- `module_hashes.json`: ค่าเดิมเปลี่ยน 0 ชื่อ, เพิ่ม 4 ชื่อตาม X-Y4 และ diff ไม่ได้แตะ 4 ฟังก์ชันนั้น
- test เดิมที่แก้: ไม่ได้ผ่อนเกณฑ์ เปลี่ยนตามพฤติกรรมที่ตั้งใจ (ไม่ cache ตอนล้ม) ข้อที่หลวมมีแค่ `is not res` ซึ่งบันทึกไว้แล้วในรอบ X-Y1
- ข้อมูลส่วนตัว: ค้นชื่อผู้ใช้ ชื่อบริษัท อีเมล และ path ของเครื่องในไฟล์ที่แก้และไฟล์ใหม่ ไม่พบ
- Dependency ใหม่: ไม่มี

### ข้อที่รู้หรือยอมรับแล้ว (ไม่นับซ้ำ)
- X-Y10 🟡 (ข้อเปิดใน `docs/tasks.md`) รวมกรณีที่ใส่ข้อความ failed ไม่ได้ด้วย: ใน except ของ X-Y8/X-Y11 [3265, 3389] error จะหลุดออกไป และผลส่วนที่เหลือไม่แสดงเหมือนเดิม
- แถว OUTPUT ถูกตัดในโหมด same/separate ตอนช่อง path ว่างที่ 1000x700, scale 125-150%, checkbox "Multiple filters"

### Test
- รันเฉพาะส่วน 22 ไฟล์ 587 passed, 1 skipped (ไม่ใช่ทั้งชุด): ไฟล์ใหม่ 15 ไฟล์, test เดิมที่แก้ และ `test_gui_characterization.py` (300 passed 1 skipped + 287 passed)
- ยังไม่ได้รัน: ทั้งชุด, robot, exe; ยังรอผู้ใช้ตรวจด้วยตา X-Y2, X-Y9, X-Y12
