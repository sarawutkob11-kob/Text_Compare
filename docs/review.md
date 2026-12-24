# Code Review

รีวิว 2026-12-22 และ 2026-12-23 (T16–T18) ไม่มี 🔴 Critical และ 🟠 Major ที่แก้แล้วทั้งหมด
เนื้อหาเต็มดูที่ git history: commit `7492936` (ไฟล์ `docs/review.md` ก่อนถูกล้าง)

## ข้อที่ยังเปิดอยู่ (ผู้ใช้ตัดสินแล้วว่าไม่ทำ 2026-12-23)
- 🟡 เลขบรรทัด 7 หลักใน Folder gutter ถูกตัดเหลือ 6 หลัก
- 🟡 `_handled` ไม่ถูกรีเซ็ตใน `_refresh_list`
- 🔵 security-auditor: ข้อความ error ของ worker อาจแสดงเนื้อหาไฟล์ (ส่วน "บันทึก unified diff ไม่ atomic" แก้แล้วใน commit `a2915ea` ด้วย `write_then_replace`)
