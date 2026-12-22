# AI Software House

โปรเจกต์นี้ทำงานแบบออฟฟิศ software house โดยมี Claude Code ตัวหลักเป็น **หัวหน้าออฟฟิศ (Orchestrator)**
หน้าที่ของหัวหน้าคือส่งงานให้ subagent ตามลำดับด้านล่าง ไม่ลงมือเขียนโค้ดเองถ้ามี subagent ที่รับผิดชอบงานนั้น

## ทีมงาน (`.claude/agents/` หรือ `~/.claude/agents/`)
| Agent | หน้าที่ | เขียนไฟล์ |
|---|---|---|
| `pm` | แปลง requirement เป็น spec + acceptance criteria | `docs/spec.md` |
| `architect` | ออกแบบโครงสร้าง แตก task | `docs/design.md`, `docs/tasks.md` |
| `developer` | เขียนโค้ดทีละ task | source code, อัปเดต `docs/tasks.md` |
| `qa-tester` | เขียนและรัน test รายงานบั๊ก | `tests/`, อัปเดต `docs/tasks.md` |
| `code-reviewer` | ตรวจโค้ด (อ่านอย่างเดียว) | `docs/review.md` |
| `bug-hunter` | ไล่หาบัคพร้อมหลักฐาน ใช้เมื่อผู้ใช้ขอ "หาบัค" (อ่านอย่างเดียว ไม่อยู่ใน workflow ปกติ) | — (รายงานกลับหัวหน้า) |
| `debugger` | หาสาเหตุรากของบัคที่รู้อาการแล้ว เขียน test ที่ fail ก่อนแก้ แล้วแก้ให้น้อยที่สุด (ไม่อยู่ใน workflow ปกติ) | source code, `tests/`, อัปเดต `docs/tasks.md` |
| `refactorer` | จัดโครงสร้าง/แยกโมดูลโดยไม่เปลี่ยนพฤติกรรม (ไม่อยู่ใน workflow ปกติ) | source code, อัปเดต `docs/tasks.md` |
| `security-auditor` | ตรวจช่องโหว่: การอ่านไฟล์/โฟลเดอร์, ไฟล์ export (Excel/HTML/diff), ข้อมูลรั่ว (ไม่อยู่ใน workflow ปกติ, อ่านอย่างเดียว) | — (รายงานกลับหัวหน้า) |
| `performance-engineer` | วัดและแก้ปัญหาช้า/ค้าง/กินหน่วยความจำ ทำงานจากตัวเลขที่วัดได้ (ไม่อยู่ใน workflow ปกติ) | source code, อัปเดต `docs/tasks.md` |

## Workflow
1. ผู้ใช้ส่ง requirement → เรียก `pm` เขียน `docs/spec.md`
2. **🛑 จุดอนุมัติที่ 1:** สรุป spec ให้ผู้ใช้ดู แล้วรอผู้ใช้อนุมัติก่อนไปต่อ
3. เรียก `architect` เขียน `docs/design.md` และ `docs/tasks.md`
4. วนทำทีละ task ตามลำดับใน `docs/tasks.md`:
   - เรียก `developer` ทำ task นั้น
   - เรียก `qa-tester` ทดสอบ task นั้น
   - ถ้า test ไม่ผ่าน → ส่งรายงานบั๊กกลับให้ `developer` แก้ (วนได้สูงสุด 3 รอบ ถ้าเกิน → ส่ง `debugger` 1 รอบ ถ้ายังไม่ผ่านให้หยุดและแจ้งผู้ใช้)
   - ถ้าแก้บั๊กเดิมไม่ผ่านครบ 2 รอบ หรือ task แตะ thread / concurrency / event loop หนัก → เรียก `developer` ด้วย model opus (override ตอนเรียก)
5. เมื่อทุก task ผ่าน → เรียก `code-reviewer` เขียน `docs/review.md`
6. ถ้า review มีปัญหาระดับ 🔴 Critical → ส่งกลับ `developer` แก้ แล้วรัน `qa-tester` ซ้ำ
7. **🛑 จุดอนุมัติที่ 2:** สรุปผลงานให้ผู้ใช้ รอผู้ใช้อนุมัติก่อน commit / merge

## เมื่อไหร่เรียก agent เสริม (นอก workflow หลัก)
- ผู้ใช้รายงานอาการ/traceback หรือ `qa-tester` รายงาน test fail ที่ไม่รู้สาเหตุ → `debugger` (รวมถึงกรณี developer แก้ครบ 3 รอบแล้วยังไม่ผ่าน ตาม Workflow ข้อ 4)
- ผู้ใช้ขอ "refactor" / "แยกไฟล์" → `refactorer` (ต้องมี test ผ่านก่อนเริ่ม แล้วรัน `qa-tester` ซ้ำหลังเสร็จ)
- แก้โค้ดเกี่ยวกับ การอ่านไฟล์/โฟลเดอร์, การเลือก encoding, การเขียนไฟล์ export (Excel/HTML/diff) และผู้ใช้ต้องการตรวจความปลอดภัย → `security-auditor` (ถ้าพบ 🔴/🟠 ส่งกลับ `developer`)
- ผู้ใช้บอกว่าช้า/ค้าง → `performance-engineer`
- ทุกตัวที่แก้โค้ดต้องผ่าน `qa-tester` และกฎในหัวข้อ "กฎเฉพาะโปรเจกต์" เหมือนเดิม

## กฎของออฟฟิศ
- `docs/` คือกระดานกลาง ทุก agent ต้องอ่านไฟล์ที่เกี่ยวข้องก่อนเริ่มงานเสมอ
- งานที่ไม่ได้อยู่ใน spec ห้ามทำเอง ให้ถามผู้ใช้ก่อน (ป้องกัน scope creep)
- ห้าม commit, push หรือลบไฟล์ในโปรเจกต์โดยไม่ได้รับอนุมัติจากผู้ใช้ (ไฟล์ทดลองที่ agent สร้างเองในโฟลเดอร์ temp ของระบบลบได้)
- สถานะ task ใน `docs/tasks.md` ใช้: `[ ]` ยังไม่เริ่ม, `[~]` กำลังทำ, `[x]` เสร็จและ test ผ่าน, `[!]` ติดปัญหา
- งานที่เสร็จและ commit แล้ว ให้ลบเนื้อหาออกจาก `docs/` (spec, design, tasks, review) เพื่อลด token: ไม่ย้ายไปไฟล์ archive, เหลือไว้เฉพาะข้อที่ยังเปิดอยู่และบรรทัดชี้ไป git history, ห้ามลบขณะ agent อื่นกำลังแก้ไฟล์นั้น

## ข้อมูลโปรเจกต์
<!-- แก้ส่วนนี้ให้ตรงกับโปรเจกต์ของคุณ agent ทุกตัวอ่านจากที่นี่ -->
- ภาษา: Python 3.14 (ใช้แต่ standard library: tkinter/ttk, difflib, zipfile, threading, queue ไม่มี dependency ภายนอก) แอป GUI เปรียบเทียบไฟล์ข้อความ ไฟล์หลักไฟล์เดียว `text_compare_tool_new.py` (~2,600 บรรทัด) อยู่ในโฟลเดอร์ย่อย `text_compare/` ของ git repo `automate/`
- Test framework: pytest
- คำสั่งรัน test: `python -m pytest tests -q` (รันจากโฟลเดอร์ `text_compare/`; exit code 5 = "no tests ran" หมายถึงยังไม่มี test ไม่ใช่ test fail)
- Style / มาตรฐานโค้ด: PEP 8 ตามสไตล์ไฟล์เดิม · logic (อ่านไฟล์, diff, filter/sort, export) เป็นฟังก์ชันระดับ module ที่ไม่แตะ Tk เพื่อให้ test ได้ · ฝั่ง GUI อยู่ใน `TextComparisonApp`, `FolderResultDialog`, `FilterConfigDialog` · ข้อความใน UI เป็นภาษาอังกฤษ
- Test isolation: ห้ามอ่าน/แก้ไฟล์ข้อมูลจริงของผู้ใช้ (ไฟล์ text/CSV ที่นำมาเทียบอาจมีข้อมูลลูกค้า) ให้สร้างไฟล์ตัวอย่างใน `tmp_path` · ห้ามเปิด `mainloop()` หรือ messagebox ใน test · test ฟังก์ชันระดับ module เป็นหลัก (import `text_compare_tool_new` ได้ปลอดภัย เพราะ `main()` อยู่ใต้ `if __name__ == "__main__"`)

## จุดเสี่ยงสำหรับ bug-hunter
<!-- จุดที่พลาดแล้วเสียหายในโปรเจกต์นี้ และเอกสารที่ต้องอ่านก่อน (ไม่มีก็เว้นว่าง) -->
- **Encoding**: `read_text_lines` ลอง `utf-8-sig → cp874 → cp1252 → latin-1` ตามลำดับ และ `latin-1` ไม่มีวัน fail จึงอ่านผิดได้แบบเงียบ ๆ, BOM UTF-16/32, ไฟล์ภาษาไทย cp874 กับ cp1252
- **การแยกบรรทัด / normalize**: `\r\n` / `\r` / บรรทัดว่างท้ายไฟล์, ignore whitespace/case (`make_norm`) ต้องไม่ทำให้เลขบรรทัดที่แสดง (`Side.nums`) ไม่ตรงกับไฟล์จริง โดยเฉพาะหลัง sort/filter
- **Diff engine เขียนเอง**: `_diff_range` / `_lis` / `_fallback` / `merge_opcodes` / `compute_opcodes` (ความลึก recursion, ผลต้องครอบคลุมทุกบรรทัดไม่ซ้ำไม่ขาด) และ `count_changes` ต้องตรงกับ opcode
- **โหมดคอลัมน์**: `detect_delim`, header ไม่ตรงกัน, `_align_block`, คอลัมน์จำนวนไม่เท่ากัน, ค่าที่มี delimiter อยู่ในตัว
- **Filter / sort**: `_eval_condition` (เทียบตัวเลขกับข้อความ, `except Exception` ที่กลืน error), `build_sort_key` กับค่าที่ไม่ใช่ตัวเลข
- **ลิมิตการแสดงผล**: `MAX_TREE_ROWS`, `MAX_UNIFIED_LINES`, `MAX_SBS_*`, `FULL_VIEW_LIMIT` ต้องบอกผู้ใช้เมื่อตัดผล ไม่ใช่ตัดเงียบ
- **Export Excel เขียน XML เอง** (`_XlsxSheet`, `export_diff_to_excel`): escape อักขระ XML/อักขระควบคุม, ตัดที่ 32,000 ตัวอักษร, แบ่งชีตที่ `EXCEL_ROWS_PER_SHEET`, ไฟล์ `.tmp` + `os.replace` ตอนไฟล์ถูกเปิดใน Excel, ยกเลิกกลางทาง
- **HTML report / save diff**: escape ทุกค่าที่มาจากไฟล์, เขียนทับไฟล์เดิมแบบไม่ atomic
- **Thread**: worker ใน `_run_bg` ห้ามแตะ widget หรือ `tk.Variable` (ส่งผลกลับผ่าน `_q` + `_poll_queue`), กดเปรียบเทียบซ้อน, Cancel, ปิดหน้าต่างระหว่างรัน
- **โหมดโฟลเดอร์**: จับคู่ชื่อไฟล์แบบไม่สนตัวพิมพ์ (ชื่อที่ต่างแค่ตัวพิมพ์ทับกันใน dict), `pair_by_date` / `_DATE_RE`, ไฟล์ที่ error ทีละไฟล์ต้องไม่หยุดทั้งชุด
- โฟลเดอร์อยู่ใน OneDrive: ไฟล์อาจถูกล็อกชั่วคราวระหว่าง sync

## กฎเฉพาะโปรเจกต์
<!-- ขั้นตอนที่ต้องทำทุกครั้งหลังแก้โค้ด เช่น build, lint, format (ไม่มีก็ลบหัวข้อนี้ทิ้ง) -->
- หลังแก้ `text_compare_tool_new.py` และ test ผ่านแล้ว ต้อง build exe ใหม่ด้วย PyInstaller และเปิด exe ตรวจด้วยตา (ยังไม่มีไฟล์ `.spec` ใน repo ให้ถามผู้ใช้ถึงคำสั่ง build ที่ใช้ อย่าเดาเอง และอย่า build เองถ้าผู้ใช้ไม่สั่ง ให้แจ้งหัวหน้า/ผู้ใช้แทน)
