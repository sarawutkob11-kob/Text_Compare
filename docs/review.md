# Code Review — 2026-12-27

เหลือเฉพาะข้อที่ยังเปิด (ไม่มี 🔴/🟠) เนื้อหาเต็มดูที่ git history: commit `f6d8e05` (ไฟล์ `docs/review.md` ก่อนถูกล้าง)

## S-Y10 (งานเล็ก) — 2026-12-27
สรุป: **ผ่าน** — 🔴 0, 🟠 0, 🟡 0, 🟢 2 (นับเฉพาะข้อใหม่ของ S-Y10) เกณฑ์ (1)-(6) ครบ และยังเข้าเงื่อนไขงานเล็ก (แก้ source ไฟล์เดียว ไม่เปลี่ยนวิธีทำงานของ worker)

- 🟢 S-Y10 (มีอยู่ก่อน นอกเกณฑ์) [text_compare_tool_new.py:3332-3346, 3437-3449, 3582-3594] ธง running ถูกตั้งก่อน `threading.Thread(...).start()` ที่อยู่นอก `try` ถ้าสร้าง thread ไม่ได้ (`RuntimeError: can't start new thread` ตอนทรัพยากรเครื่องหมด) ธงจะค้างและ tab ค้างที่ "Calculating..." จนกว่าจะ Compare ใหม่ เป็นอาการแบบเดียวกับ X-Y10 แต่โอกาสเกิดน้อยมาก (พบจากการอ่านโค้ด ยังไม่ได้จำลอง) — ให้ `start()` อยู่ใน `try` เดียวกัน แล้วตั้งธงหลัง `start()` สำเร็จ (ผล worker กลับมาทาง `_q` บน main thread จึงไม่มี race)
- 🟢 S-Y10 (มีอยู่ก่อน นอกเกณฑ์) [text_compare_tool_new.py:4212-4218] หน้าต่างผลโฟลเดอร์ `_start_preview` ใช้ลำดับเดิม (ตั้งธงก่อนใส่ "Calculating..." โดยไม่มี `try`) ถ้าใส่ข้อความไม่ได้ preview จะไม่เริ่มและไม่มีข้อความ failed (พบจากการอ่านโค้ด ยังไม่ได้จำลอง) — ถ้าจะแก้ ให้เปิด task แยก

## 🟢 จากรอบ X-Freeze / X-Y
- X-Freeze [text_compare_tool_new.py:4498, 4508] แผนถูกเก็บครบทุกบล็อกและอยู่กับ `res` จนผลถูกแทนที่หรือล้าง โหมดโฟลเดอร์ถือไว้ทุกไฟล์ใน `entries[*]["res"]` — วัดได้ ~1.8-2.0 MiB ต่อ 20,000 คู่บรรทัด (~100 ไบต์ต่อคู่) โตตามจำนวนบรรทัดที่ต่าง แต่ตารางใช้แค่ `MAX_TREE_ROWS` แถวแรก — ถ้าจะลด ให้หยุดเก็บแผนเมื่อนับแถวเกิน `MAX_TREE_ROWS` (ค้างจากรอบก่อน)
- 🟢 X-Y1 (มีอยู่ก่อน) [text_compare_tool_new.py:3491] ผลเล็กที่คำนวณบน main thread ไม่มี try/except ถ้า error tab จะว่างโดยไม่มีข้อความ "Statistics failed" (exe แบบ `--noconsole` ไม่เห็น traceback ด้วย) ตอนนี้เปิด tab ซ้ำแล้วลองใหม่ได้ แต่ผู้ใช้ไม่รู้ว่าล้ม ยังไม่พบข้อมูลที่ทำให้เกิดจริง — แสดงข้อความแบบเดียวกับ worker (ค้างจากรอบก่อน)
- 🟢 X-Y1 [text_compare_tool_new.py:3504] ข้อความ failed ไม่บอกวิธีลองใหม่: คลิกหัว tab Statistics ที่เปิดอยู่ไม่เกิด `<<NotebookTabChanged>>` และปุ่ม Statistics อยู่ใน tab Character changes (บรรทัด 2525) ผู้ใช้จึงต้องสลับ tab ไปกลับ ยอมรับได้ตามเกณฑ์ผ่าน — ถ้าจะปรับ ให้เติมข้อความเช่น "Open this tab again to retry." (ค้างจากรอบก่อน)
- 🟢 X-Y1 [tests/test_stats_worker_risks.py:387-388] `assert not app._stats_running` ซ้ำกับ `pump_until` บรรทัด 385 และ `is not res` หลวมกว่าค่าที่ควรเป็น — ใช้ `app._stats_for is None` (ส่วนที่ตรวจข้อความและ traceback ยังอยู่ครบ test ไม่ได้หลวมลง) (ค้างจากรอบก่อน)
- 🟢 X-Y8/X-Y11 [text_compare_tool_new.py:3262-3267, 3387-3391] Side by side หรือ Character changes ของผลเล็กล้มตอน Compare: เดิมมี popup "Error while showing results" ตอนนี้สถานะขึ้น "Comparison complete" และข้อความ failed อยู่ใน tab นั้นที่เดียว ผู้ใช้ exe `--noconsole` ที่ไม่เปิด tab จะไม่รู้ว่าล้ม ตรงตามเกณฑ์ผ่าน และดีกว่าเดิมที่ผลส่วนที่เหลือไม่ขึ้น ยังไม่พบสิ่งที่ทำให้เกิดเองในการใช้งานจริง — ถ้าจะปรับ ให้เติมในข้อความสถานะว่า tab ไหนแสดงไม่ได้
- 🟢 X-Y12 [tests/test_encoding_row_shrink_qa.py:57-63, 75-81] `_requested()` ตัดความสูงจริงของแผงและตำแหน่ง y ของ OUTPUT ออก โดยให้เหตุผลว่าเป็นเรื่องของ X-Y2 แล้ว `print` ค่าแทนการ assert ตอนนี้ X-Y2 เสร็จแล้ว ถ้าความสูงเพี้ยนในกรณี 7 rules test นี้ไม่จับ (กรณี 1000x700 มี `test_card_refit.py::test_seven_rules_fit_after_encoding_round_trip` จับอยู่) — เทียบ `_layout()` เต็มและเอา `print` ออก

## ข้อที่ยังเปิดอยู่ (ผู้ใช้ตัดสินแล้วว่าไม่ทำ 2026-12-23)
- 🟡 เลขบรรทัด 7 หลักใน Folder gutter ถูกตัดเหลือ 6 หลัก (ค้างจากรอบก่อน)
- 🟡 `_handled` ไม่ถูกรีเซ็ตใน `_refresh_list` (ค้างจากรอบก่อน)
- 🔵 security-auditor: ข้อความ error ของ worker อาจแสดงเนื้อหาไฟล์ (ส่วน "บันทึก unified diff ไม่ atomic" แก้แล้วใน commit `a2915ea` ด้วย `write_then_replace`) (ค้างจากรอบก่อน)
