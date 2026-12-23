# Design: UI/UX แบบ B ของ Text File Comparison Tool

> เขียนโดย: architect | อ้างอิง: `docs/spec.md` (อนุมัติ 2026-12-22) | ไฟล์เป้าหมาย: `text_compare_tool_new.py`
> ข้อตัดสินจากหัวหน้า: Notebook คง 5 แท็บ (Statistics ยังเป็น dialog), Q12 ใช้ค่าที่ spec เสนอทั้ง 3 ข้อ, Q9 (คำสั่ง build) ยังเปิด

## 1. ภาพรวมแนวทาง

ทำในไฟล์เดิมไฟล์เดียว เขียนส่วนสร้าง widget ของ `TextComparisonApp` ใหม่ทั้งหมด (`_create_*`) แทน canvas เลื่อนทั้งหน้าด้วย layout แบบ `pack` 4 ชั้น ได้แก่ header (บน), status bar (ล่าง, pack ก่อน), input card (ยุบได้) และ results area (`expand=True`)
- ตัวแปร `tk.*Var` ทุกตัวใน `__init__` ไม่เปลี่ยน ทั้งชื่อ ชนิด และค่า default
- method ที่เป็นตัวทำงาน (`_snapshot_options`, `_validate_inputs`, `_start_comparison`, `_start_folder_comparison`, `_run_bg`, `_poll_queue`, `_render_results` ฯลฯ) ไม่แก้ logic ภายใน
- สิ่งที่เพิ่มเป็นของใหม่ทั้งหมด: state ยุบ/กาง 2 ตัว, trace บน Variable เพื่อ refresh UI, ฟังก์ชันระดับ module แบบ pure ไม่แตะ Tk (นับ N / สรุปตัวเลือก / เช็ก path ครบ) ซึ่งเอาไป test ได้โดยไม่ต้องมี display

เหตุผลที่ทำแบบนี้
- ไม่แยกไฟล์ เพราะ spec ห้าม (การแยกไฟล์เป็นงานของ refactorer)
- เขียนเฉพาะ widget tree ใหม่ เพราะความเสี่ยงอยู่ที่ layout ไม่ใช่ logic และ golden test (T1/T2) จะพิสูจน์ได้ว่าพฤติกรรมเดิมไม่เปลี่ยน
- ใช้ theme `clam` เพราะ `vista` ไม่ยอมให้ตั้งสีปุ่ม/พื้นหลัง ซึ่งทำให้ทำปุ่ม Compare สีน้ำเงินหรือสีธีมสว่างชุดเดียวไม่ได้

## 2. ไฟล์ที่สร้าง/แก้

| ไฟล์ | หน้าที่ | ใครเขียน |
|---|---|---|
| `text_compare_tool_new.py` | แก้เฉพาะ class GUI 3 ตัว + เพิ่มบล็อก "UI constants & helpers" ระหว่าง `compare_files` กับ `class TextComparisonApp` + เพิ่ม `import tkinter.font as tkfont` | developer |
| `tests/conftest.py` | fixture `tk_root` (สร้าง `tk.Tk()`, `withdraw()`, skip ถ้าไม่มี display/TclError, `destroy()` ตอนจบ), fixture `app` (สร้าง `TextComparisonApp(tk_root)` แล้ว cancel `after` ของ `_poll_queue` หลังจบ), fixture mock `messagebox`/`filedialog` ด้วย `monkeypatch` | qa-tester |
| `tests/golden/` | `compare_golden.json` (ผล `compare_files` ก่อนแก้) และ `module_hashes.json` (hash source ของฟังก์ชันระดับ module ก่อนแก้) | qa-tester (สร้างจากโค้ดปัจจุบันก่อน developer แตะ source) |
| `tests/test_logic_golden.py`, `tests/test_module_unchanged.py` | AC-1, AC-2 | qa-tester |
| `tests/test_gui_characterization.py` | AC-3, 4, 10(validate), 11, 14, 15, 16, 17 (เขียนบนโค้ดเดิม ต้องผ่านทั้งก่อนและหลังแก้) | qa-tester |
| `tests/test_ui_helpers.py`, `tests/test_layout_b.py`, `tests/test_new_behaviors.py`, `tests/test_dialogs.py` | AC กลุ่ม 3-4 และ AC-12, 24 | qa-tester |

ไม่มีไฟล์ asset ภายนอก (ฟอนต์และสีเป็นค่าคงที่ในโค้ด) จึง build ด้วย PyInstaller ได้เหมือนเดิม

## 3. ค่าคงที่ style กลาง + helper ระดับ module (ใหม่)

วางเป็นบล็อกเดียว **หลัง** `compare_files` และ **ก่อน** `class TextComparisonApp` ห้ามแทรกในช่วงบรรทัด 35-946 เดิม

```python
# ---- UI constants & helpers (no Tk unless noted) ----
FONT_FAMILY_UI = "Segoe UI"
FONT_FAMILY_MONO = "Consolas"
FONT_UI = (FONT_FAMILY_UI, 10)
FONT_UI_BOLD = (FONT_FAMILY_UI, 10, "bold")
FONT_UI_SMALL = (FONT_FAMILY_UI, 9)
FONT_SECTION = (FONT_FAMILY_UI, 8, "bold")      # หัวกลุ่ม COMPARE / SORT BEFORE COMPARE ...
FONT_TITLE = (FONT_FAMILY_UI, 12, "bold")
FONT_DIALOG_TITLE = (FONT_FAMILY_UI, 14, "bold")
FONT_MONO = (FONT_FAMILY_MONO, 10)
FONT_MONO_BOLD = (FONT_FAMILY_MONO, 10, "bold")
FONT_MONO_LARGE = (FONT_FAMILY_MONO, 11)

COLOR_BG = "#F4F5F7"          # พื้นหน้าต่าง
COLOR_SURFACE = "#FFFFFF"     # การ์ด/แถบ/list
COLOR_BORDER = "#D9DDE3"
COLOR_TEXT = "#1F2328"
COLOR_MUTED = "#4B5563"
COLOR_DISABLED = "#9CA3AF"    # แทน "#999999" ใน _set_enabled
COLOR_ACCENT = "#1D4ED8"      # ปุ่มหลัก / selection
COLOR_ACCENT_DARK = "#1E3A8A"
COLOR_ACCENT_SOFT = "#DBEAFE"
COLOR_ACCENT_DISABLED = "#93A8D8"
COLOR_CHANGED_BG, COLOR_CHANGED_FG = "#FEF6E4", "#92400E"
COLOR_REMOVED_BG, COLOR_REMOVED_FG = "#FCE8E8", "#B42318"
COLOR_ADDED_BG, COLOR_ADDED_FG = "#E6F6EA", "#166534"
COLOR_WARN_FG = "#B42318"     # header_note (เดิม #C00000 สีแดง)
COLOR_ENC_SAME = ("#D4EDDA", "#155724")   # (bg, fg) ค่าเดิมของ encoding info
COLOR_ENC_DIFF = ("#FFF3CD", "#856404")
PAD = 8                       # ระยะห่างมาตรฐาน; ใช้ PAD, PAD*2

def paths_complete(folder_mode: bool, folder_scope: str, old_path: str, new_path: str) -> bool: ...
def compare_hint(folder_mode: bool, folder_scope: str, old_path: str, new_path: str) -> str: ...
def delim_label(d: str | None) -> str: ...
def summarize_options(state: dict) -> tuple[int, list[str]]: ...
def apply_app_style(root: tk.Misc) -> ttk.Style: ...   # แตะ Tk (ตัวเดียวในบล็อกนี้)
```

### 3.1 `paths_complete` / `compare_hint` (พฤติกรรมใหม่ข้อ 1)
- `single = folder_mode and folder_scope == "one"` (ความหมายเดียวกับ `_single_folder`)
- คืน `bool(old_path.strip()) and (single or bool(new_path.strip()))`
- เช็กแค่ว่า "ไม่ว่าง" ส่วนการเช็กว่ามีอยู่จริงยังเป็นหน้าที่ `_validate_inputs` เดิม
- `compare_hint` คืนข้อความใต้ปุ่ม Compare ตาม mockup B1 และคืน `""` เมื่อ path ครบ ตัวอย่าง: `"Choose the original file to enable Compare"`, `"Choose the new file to enable Compare"`, `"Choose the original folder and the new folder to enable Compare"`, `"Choose a folder to enable Compare"` (ใช้คำว่า file/folder ตามโหมด และระบุช่องที่ยังว่าง)

### 3.2 `delim_label`
`"\t"` หรือ `"\\t"` คืน `"tab"`, `" "` คืน `"space"`, `None` คืน `"off"` ค่าอื่นคืนตัวมันเอง

### 3.3 `summarize_options(state)` คือนิยาม N ใน "Options · N active"
`state` เป็น dict ที่ได้จาก `TextComparisonApp._options_state()` (หัวข้อ 5.4) โดยมี key ชุดเดียวกับ `_snapshot_options()` บวก `ext`, `show_nums`, `save_diff`, `diff_format`
- **N = จำนวน "กลุ่ม" ที่มีค่าไม่ใช่ default** โดยแต่ละกลุ่มนับไม่เกิน 1
- คืน `(N, parts)` โดย `parts` เรียงตามลำดับในตาราง
- บรรทัดสรุป = `" · ".join(parts)` หรือ `"All options at default"` เมื่อ N = 0

| # | กลุ่ม | active เมื่อ (default ตาม Inventory F) | ข้อความใน parts |
|---|---|---|---|
| 1 | Ignore whitespace | `ignore_ws` True | `Ignore whitespace` |
| 2 | Ignore case | `ignore_case` True | `Ignore case` |
| 3 | Context lines | `context != 3` | `Context lines: {context}` |
| 4 | Line numbers | `show_nums` False | `Line numbers hidden` |
| 5 | Changed columns | `col_delim is None` (ปิด detect) หรือ `col_delim != ","` | `Changed columns: off` / `Changed columns ({delim_label(col_delim)})` |
| 6 | Sort | `sort_on` True | `Sort: {sort_mode} {sort_order}` และเมื่อ mode = `column` ต่อท้าย `, column {sort_col} ({delim_label(sort_delim)})` |
| 7 | Filter | `filter_on` True | `Filter: {n} rule(s)` (ใช้ `rule` เมื่อ n = 1) ต่อท้าย `, match any` เมื่อ match = `any` และ `, delimiter {delim_label(filter_delim)}` เมื่อ filter_delim ≠ `,` |
| 8 | Encoding | `enc_mode != "auto"` | `Encoding: {enc_both}` (same) / `Encoding: {enc_old} / {enc_new}` (separate) |
| 9 | Save diff | `save_diff` True | `Save diff ({diff_format})` |
| 10 | File extension | `ext.strip() != ".*"` | `Extension: {ext}` |

ข้อตัดสิน (เขียนให้ชัดเพื่อไม่ให้เกิน spec)
- ไม่นับ `folder_mode` / `folder_scope` เพราะเป็น mode ไม่ใช่ option
- ไม่นับ `filter_mode` และ `enable_multiple_filters` เพราะไม่มีผลต่อการเทียบ (P7) แต่ widget ยังอยู่ในส่วน Filter ตามเดิม
- sub-option ของ Sort/Filter ไม่นับเมื่อ Enable ปิด
- mockup B1 แสดง "Changed columns (,)" เป็น active ซึ่งขัดกับ default (detect=True, ",") จึงยึด "ไม่ใช่ default" ตาม spec
- หลัง compare ถ้า `detect_delim` ตรวจได้ delimiter อื่น `_on_compare_done` เดิมจะ set `column_delimiter` และ N จะเพิ่มตามค่าจริงของตัวแปร ถือว่าถูกต้อง เพราะต้องอ่านจากตัวแปรเดิม
- `filters` เป็นรายการที่ `_snapshot_options` copy มาจาก `filter_configs`

Test ต้องมีกรณี state ที่ได้จาก app ค่า default แล้ว `summarize_options(...) == (0, [])` เพื่อจับกรณี default ใน `__init__` ไม่ตรงกับตาราง

### 3.4 `apply_app_style(root)`
- `style.theme_use("clam")`
- ตั้งฟอนต์ default ผ่าน `tkfont.nametofont("TkDefaultFont"/"TkTextFont"/"TkHeadingFont"/"TkMenuFont")` เป็น Segoe UI 10 และ `TkFixedFont` เป็น Consolas 10
- `root.configure(background=COLOR_BG)`
- กำหนด style ชื่อต่อไปนี้ (ทุก widget ใช้ชื่อเหล่านี้ ห้ามใส่สีหรือฟอนต์แบบ literal กระจาย)
  - `TFrame`/`TLabel`/`TCheckbutton`/`TRadiobutton`/`TLabelframe`: bg = `COLOR_BG`
  - `Card.TFrame`, `Card.TLabel`, `Card.TCheckbutton`, `Card.TRadiobutton`: bg = `COLOR_SURFACE` (input card, header, status bar, results bar)
  - `Accent.TButton`: bg = `COLOR_ACCENT`, fg ขาว, ตัวหนา; `map` ให้ disabled ใช้ `COLOR_ACCENT_DISABLED`/ขาว และ active ใช้ `COLOR_ACCENT_DARK`
  - `Mode.Toolbutton` (ต่อจาก `Toolbutton`): selected ใช้ `COLOR_ACCENT`/ขาว, ปกติใช้ `COLOR_SURFACE`
  - `Section.TLabel`: `FONT_SECTION`, fg = `COLOR_MUTED`; `Muted.TLabel`: `FONT_UI_SMALL`, fg = `COLOR_MUTED`; `Title.TLabel`: `FONT_TITLE`; `Warn.TLabel`: fg = `COLOR_WARN_FG`
  - `Changed.TLabel`/`Removed.TLabel`/`Added.TLabel`: fg ตามสีชนิด ตัวหนา (ใช้ในแถบสรุปผล)
  - `Treeview`: `rowheight = tkfont.Font(font=FONT_UI).metrics("linespace") + 6` (รองรับ DPI 125/150%), `Treeview.Heading` ใช้ `FONT_UI_BOLD`
- ส่ง root ให้ทุกการเรียกที่ผูกกับ interpreter: `ttk.Style(root)`, `tkfont.nametofont(name, root=root)`, `tkfont.Font(root=root, font=FONT_UI)` (test สร้าง root หลายตัว ห้ามพึ่ง default root)
- เรียกใน `TextComparisonApp.__init__` ก่อน `_create_ui()` **ต่อ root ทุกครั้ง**
- dialog เป็น Toplevel ของ root เดียวกันจึงใช้ style ร่วมกัน ไม่ต้องเรียกซ้ำ

## 4. Widget tree ใหม่ของหน้าหลัก

```
root (bg COLOR_BG, geometry 85% ของจอ, minsize 1000x700 ตามเดิม)
├─ self.header_bar        Card.TFrame   pack(side=TOP, fill=X)                    [ลำดับ pack 1]
│   ├─ Title.TLabel "Text Compare"                              pack(LEFT)
│   ├─ self.mode_frame    (แสดงเมื่อ input กาง)                 pack(LEFT)
│   │   ├─ 3 x ttk.Radiobutton style Mode.Toolbutton, variable=self.compare_mode
│   │   │     "Two files"(files) / "Two folders"(folders) / "One folder · pair by date"(one_folder)
│   │   │     command=self._on_mode_change
│   │   └─ self.single_folder_btn  "Select one folder and compare..." command=self._pick_single_folder (enabled ตลอด, Q12-ค)
│   └─ self.collapsed_bar (แสดงเมื่อ input ยุบ)                 pack(LEFT, fill=X, expand=True)
│       ├─ Label textvariable=self.bar_files_var   (FONT_MONO)  "old.csv → new.csv"
│       ├─ self.bar_enc_label  textvariable=self.bar_enc_var    "cp874 / utf-8-sig" (bg/fg = COLOR_ENC_SAME/DIFF)
│       ├─ Muted label textvariable=self.bar_options_var        "Options: N active"
│       ├─ self.compare_again_btn "Compare again" Accent.TButton pack(RIGHT) command=self._compare_again
│       └─ self.change_btn "Change files & options"              pack(RIGHT) command=self._expand_input
├─ self._status_frame     Card.TFrame   pack(side=BOTTOM, fill=X)                 [ลำดับ pack 2, ห้ามสลับ]
│   ├─ "Status:" + Label textvariable=self.status_var            pack(LEFT)
│   ├─ self.progress_bar  ttk.Progressbar variable=self.progress_var length=200  pack(RIGHT)
│   └─ self.cancel_btn    "Cancel" command=self._cancel_task, disabled เริ่มต้น    pack(RIGHT)
├─ self.input_card        Card.TFrame   pack(side=TOP, fill=X, padx=PAD*2, pady=PAD)  [ลำดับ pack 3, ยุบได้]
│   ├─ self._old_row      Frame: self.old_label(ข้อความเดิม) | Entry(old_file_path, FONT_MONO) | "Browse..."
│   ├─ self._new_row      Frame: self.new_label | Entry(new_file_path) | "Browse..."   (pack_forget เมื่อ single)
│   ├─ self.options_bar   Frame (เส้นคั่นบน)
│   │   ├─ self.options_toggle_btn  "▸ Options · N active" / "▾ Options · N active" command=self._toggle_options
│   │   ├─ self.options_summary_label textvariable=self.options_summary_var (Muted, wraplength ปรับตามความกว้าง)
│   │   └─ self.compare_btn "Compare" Accent.TButton pack(RIGHT) command=self._start_comparison
│   ├─ self.compare_hint_label textvariable=self.compare_hint_var (Muted, anchor E)
│   └─ self.options_panel  Frame (ไม่ pack ตอนเริ่ม; pack(fill=X, after=self.compare_hint_label) เมื่อกาง)
│       ├─ grid 3 คอลัมน์ weight เท่ากัน:
│       │   col0 self._compare_group: Section "COMPARE"
│       │        File extension [combobox file_extension, values เดิม] "(Use .* for all files)"
│       │        Ignore whitespace / Ignore case / Show line numbers / Context lines [Spinbox 0-10]
│       │        Section "COLUMNS": "Detect changed columns in difference list / Excel" [detect_columns]
│       │        "Delimiter:" [combobox column_delimiter, values เดิม]
│       │   col1 Section "SORT BEFORE COMPARE": "Enable sorting before comparison" [enable_sorting, command=_on_sorting_toggle]
│       │        self.sort_options_frame (ชื่อเดิม):
│       │          "Sort by:" radios Line/Number/Alphabetical/Column (sort_mode ค่าเดิม)
│       │          "Order:" Ascending/Descending (sort_order) · "Column no.:" Spinbox 1-50 (sort_column)
│       │          "Delimiter:" combobox sort_delimiter (values เดิม)
│       │   col2 Section "FILTER BEFORE COMPARE": "Enable filtering before comparison" [enable_filtering, command=_on_filtering_toggle]
│       │        self.filter_options_frame (ชื่อเดิม):
│       │          "Filter by:" radios Column/Contains/Regex (filter_mode) · "Multiple filters" [enable_multiple_filters]
│       │          "Match:" All/Any (filter_match_mode)  <- อยู่หน้าหลักตามเดิม
│       │          "Delimiter:" combobox filter_delimiter · Label textvariable=self.filter_count_var ("2 rules configured")
│       │          "Configure Filters..." command=self._show_filter_config_dialog
│       └─ row1 (columnspan 3, เส้นคั่นบน):
│            Section "ENCODING" radios Auto-detect / Same for both files / Separate encodings
│                   (encoding_mode, command=self._create_encoding_widgets) + self.encoding_widgets_frame (ชื่อเดิม)
│            Section "OUTPUT"   "Save diff to file" [save_diff] · "Diff format:" combobox diff_format readonly
└─ self.results_area      Frame  pack(side=TOP, fill=BOTH, expand=True, padx=PAD*2, pady=(0, PAD))  [ลำดับ pack 4]
    ├─ self.results_bar   Card.TFrame (pack เมื่อมี result หรือ folder_result)
    │   ├─ self.res_total_var "481 differences" (ตัวหนา) | self.res_changed_var (Changed.TLabel)
    │   │   | self.res_removed_var (Removed.TLabel) | self.res_added_var (Added.TLabel) | self.res_time_var (Muted)
    │   ├─ Warn.TLabel textvariable=self.header_note_var (ย้ายมาจากแท็บ Differences ชื่อ var เดิม)
    │   └─ pack(RIGHT): "Clear Results"(command=_clear_results) | self.folder_btn "Folder Results" | self.export_btn "Export Differences to Excel"
    ├─ self.results_placeholder  Label (แสดงเมื่อไม่มี self.result) ข้อความตาม 5.6
    └─ self.notebook     (pack(fill=BOTH, expand=True) เมื่อมี self.result) 5 แท็บ ลำดับเดิม ไม่มี emoji:
        "Summary":   self.encoding_info_frame (LabelFrame "File Encoding Information", pack บนสุดเมื่อมีผล)
                     + self.encoding_info_text (Text height=4, สีเขียว/เหลืองเดิม) + self.summary_text
        "Differences": toolbar [self.export_tab_btn "Export to Excel" -> _export_excel] [Label diff_count_var]
                     + self.diff_tree (8 คอลัมน์เดิม, height=5, tags Added/Removed/Changed)
        "Unified Diff": [Copy to Clipboard] [Find] + self.unified_text
        "Side by Side": [Next Difference] [Previous Difference] + LabelFrame "Original File"/"New File"
                     + self.left_text / self.right_text (sync scroll เดิมทุกอย่าง)
        "Character Changes": Label + [Statistics] (dialog เดิม) + self.char_diff_text
```

**Widget ที่ map ตอนเปิดแอป (state idle, AC-20)** มีเฉพาะชุดนี้ ส่วนอื่นต้องไม่ map
- header: title, `mode_frame` (3 Toolbutton + `single_folder_btn`)
- input card: `_old_row`, `_new_row` (ยกเว้นโหมด one folder), `options_bar` (`options_toggle_btn`, `options_summary_label`, `compare_btn`), `compare_hint_label`
- `results_placeholder`
- `_status_frame` (status label, `cancel_btn` disabled, `progress_bar`)

ที่ต้องไม่ map: `options_panel`, `collapsed_bar`, `results_bar`, `notebook`

กติกา layout ที่ต้องรักษา
- **ลำดับ pack**: header, `_status_frame` (side=BOTTOM), input_card, results_area ถ้าพื้นที่ไม่พอ pack จะตัดตัวที่ pack ทีหลังก่อน status bar และปุ่ม Compare (อยู่ใน `options_bar` ก่อน `options_panel`) จึงไม่ถูกดันออกนอกจอ (AC-18) เมื่อกาง input กลับให้ใช้ `pack(..., before=self.results_area)`
- Text/Treeview ทุกตัวใน notebook ตั้ง `height` ต่ำ (Text `height=5`, Treeview `height=5`) แล้วให้ `expand` เติมพื้นที่ ห้ามใช้ `height=14/16` (AC-19)
- **สร้าง widget ทุกตัวครั้งเดียวตอนเริ่ม** แล้วซ่อนด้วย `pack_forget` ห้ามสร้างแบบ lazy (AC-6 ต้องหา widget ได้แม้อยู่ในส่วนที่ซ่อน) ยกเว้น `encoding_widgets_frame` ที่ `_create_encoding_widgets` เดิมสร้างใหม่ตาม mode อยู่แล้ว
- `diff_tree.tag_configure(tag, background=..., foreground=...)` สำหรับ `"Changed"`/`"Removed"`/`"Added"` ใช้สี `COLOR_*` (ชื่อ tag เดิมตามค่า `typ` จาก `iter_column_diff_rows`) และระบายทั้งแถว (AC-26)
- `configure_diff_tags` คงชื่อ tag และสีเดิมทั้งหมด เปลี่ยนแค่ literal `("Consolas", 10, "bold")` เป็น `FONT_MONO_BOLD` (สีเดิมเป็นโทนสว่างอยู่แล้ว)
- ลบออก: `self.canvas`, `self.scrollable_frame`, `self.canvas_window`, `_on_canvas_configure`, `_update_scroll_region`, `bind_all("<MouseWheel>")` ของ canvas, `self.scope_frame`, `self._ext_frame`, checkbox "Compare folders", `_create_action_buttons` (ปุ่มย้ายไป results_bar/status bar/options_bar) ตรวจแล้วไม่มีโค้ดอื่นอ้างถึงนอกจาก `_update_folder_layout` ซึ่งเขียนใหม่

ข้อความ: ลบ emoji ออกเฉพาะ **ปุ่ม แท็บ หัว LabelFrame/section และ label ของ widget** ข้อความที่เป็นเนื้อหา/ข้อมูลต้อง **คงเดิมทุกตัวอักษร** ได้แก่ `diff_count_var` ("✅ No differences" ...), `header_note_var` ("⚠ ..."), `_generate_summary`, `_update_encoding_info_display` ("📄 File Encoding Details: ..."), `_display_unified_diff`, `_update_character_diff_tab`, `build_side_by_side`, `_show_char_statistics` และข้อความใน messagebox ทุกตัว label ของ path ใช้ข้อความเดิม (`Original File:`/`New File:`/`Original Folder:`/`New Folder:`/`Folder:`) ตาม AC-10

## 5. Interface ใหม่/ที่แก้ใน `TextComparisonApp`

### 5.1 Attribute ใหม่ (test อ้างชื่อเหล่านี้)
| ชื่อ | ชนิด | ความหมาย |
|---|---|---|
| `compare_mode` | `tk.StringVar` `"files"`/`"folders"`/`"one_folder"` | ตัวแปรเงาของ `folder_mode`+`folder_scope` (ค่าจริงยังอยู่ที่สองตัวเดิม) |
| `_options_expanded` | `bool` เริ่ม False ทุกครั้งที่สร้าง instance | Options กางหรือไม่ (ไม่อ่าน/เขียนไฟล์ใด) |
| `_input_collapsed` | `bool` เริ่ม False | input card ยุบอยู่หรือไม่ |
| `_last_run` | `None`/`"file"`/`"folder"` เริ่ม None | ผลล่าสุดที่ collapsed bar ต้องแสดง (เพราะ `_on_folder_done` เดิมไม่ล้าง `self.result` จึงใช้ `self.result` ตัดสินไม่ได้) |
| `header_bar`, `mode_frame`, `single_folder_btn`, `collapsed_bar`, `change_btn`, `compare_again_btn`, `bar_files_var`, `bar_enc_var`, `bar_enc_label`, `bar_options_var` | widget/var | ตามหัวข้อ 4 |
| `input_card`, `_old_row`, `_new_row`, `options_bar`, `options_toggle_btn`, `options_summary_var`, `options_summary_label`, `compare_hint_var`, `compare_hint_label`, `options_panel`, `filter_count_var` | widget/var | ตามหัวข้อ 4 |
| `results_area`, `results_bar`, `results_placeholder`, `export_tab_btn`, `res_total_var`, `res_changed_var`, `res_removed_var`, `res_added_var`, `res_time_var`, `progress_bar` | widget/var | ตามหัวข้อ 4 |

Attribute เดิมที่ต้องอยู่ครบ ชื่อและความหมายเดิม ได้แก่ ทุกตัวในข้อจำกัดของ spec รวมถึง `old_label`, `new_label`, `sort_options_frame`, `filter_options_frame`, `encoding_widgets_frame`, `encoding_info_frame`, `encoding_info_text`, `diff_count_var`, `header_note_var`, `status_var`, `progress_var`, `_status_frame`, `left_sy`, `right_sy`, `diff_blocks`, `current_diff_index`, `folder_result`

### 5.2 Method ใหม่
```python
def _create_header_bar(self, parent) -> None
def _create_results_section(self, parent) -> None        # เขียนใหม่: results_bar + placeholder + notebook
def _on_mode_change(self) -> None
def _sync_mode_var(self) -> None                          # folder_mode/folder_scope -> compare_mode
def _toggle_options(self) -> None
def _set_options_expanded(self, expanded: bool) -> None
def _options_state(self) -> dict | None                   # ดู 5.4
def _refresh_options_summary(self) -> None                # อัปเดต toggle text, summary line, bar_options_var, filter_count_var
def _update_compare_state(self) -> None                   # ดู 5.5
def _update_action_states(self) -> None                   # ดู 5.5
def _collapse_input(self) -> None
def _expand_input(self) -> None
def _refresh_collapsed_bar(self) -> None
def _refresh_results_view(self) -> None                   # results_bar / placeholder / notebook ตาม self.result, self.folder_result
def _update_results_bar(self, res: dict) -> None
def _compare_again(self) -> None                          # = self._start_comparison()
```

### 5.3 Method เดิมที่แก้ (เฉพาะส่วน UI; ห้ามแตะ logic ภายในที่ระบุ)
| method | เปลี่ยนอะไร |
|---|---|
| `__init__` | เพิ่ม `apply_app_style(root)` ก่อน `_create_ui()`, เพิ่ม `self.compare_mode`, `self._options_expanded = False`, `self._input_collapsed = False` (ตัวแปรเดิมไม่แตะ) |
| `_create_ui` | สร้างตามลำดับ pack ในหัวข้อ 4 แล้ว**ลงทะเบียน trace ตอนท้าย** (หัวข้อ 5.4/5.5) จากนั้นเรียก `_update_folder_layout()`, `_refresh_options_summary()`, `_update_action_states()`, `_refresh_results_view()` |
| `_create_file_selection`, `_create_options_section`, `_create_encoding_widgets`, `_create_status_bar`, `_create_encoding_info_section` | จัดวาง/สไตล์ใหม่ ผูกตัวแปรและ command เดิม; `_create_encoding_widgets` คงพฤติกรรม 0/1/2 combobox และ list encoding 13 ตัวเดิม เปลี่ยนแค่ label (เอา emoji ออก) และ font |
| `_update_folder_layout` | เขียนใหม่: ตั้งข้อความ `old_label`/`new_label` ตามเดิม, `_new_row.pack_forget()` เมื่อ single ไม่เช่นนั้น `pack(fill=X, after=self._old_row)`, เรียก `_sync_mode_var()` และ `_update_compare_state()` |
| `_set_enabled` | สี label ใช้ `COLOR_TEXT`/`COLOR_DISABLED` แทน `#000000`/`#999999` (logic เดิม) |
| `_show_filter_config_dialog` | หลัง `wait_window` เรียก `self._refresh_options_summary()` (เพราะ `filter_configs` เป็น list ไม่มี trace) |
| `_set_busy` | `self._busy = busy`, `cancel_btn` ตามเดิม แล้วเรียก `self._update_action_states()` (ย้ายการคุม compare/export ไปไว้ที่นั่น) |
| `_on_compare_done` | ต่อท้าย**หลัง** `_render_results` + `_set_busy(False)` + status และ**ก่อน** `_save_diff_file()`: `self._last_run = "file"; self._refresh_results_view(); self._collapse_input()` |
| `_on_folder_done` | ต่อท้ายหลังเปิด FolderResultDialog: `self._last_run = "folder"; self._refresh_results_view(); self._collapse_input()` (Q12-ก) |
| `_show_in_main` | หลัง `_render_results` เรียก `self._last_run = "file"; self._refresh_results_view(); self._refresh_collapsed_bar()` **ไม่เปลี่ยน** `_input_collapsed` |
| `_render_results` | ต่อท้าย `self._update_results_bar(res)` |
| `_update_encoding_info_display` | ข้อความและสีเดิมทุกตัว เปลี่ยนเฉพาะตำแหน่ง pack เป็น `pack(fill=X, before=self.summary_text)` ในแท็บ Summary แทน `before=self._status_frame` |
| `_fill_diff_tree` | ไม่แก้ (tag ชื่อเดิม) |
| `_clear_results` | ทำทุกอย่างเดิม แต่แทนบรรทัด `export_btn.state(["disabled"])` ด้วย `self._update_action_states()`, ล้าง `res_*_var`, ตั้ง `self._last_run = None` แล้วเรียก `self._refresh_results_view(); self._expand_input()` (Q12-ข) |

**ห้ามแก้**: `_run_bg`, `_poll_queue`, `_cancel_task`, `_snapshot_options`, `_validate_inputs`, `_start_comparison`, `_start_folder_comparison`, `_pick_single_folder`, `_on_folder_mode_toggle`, `_browse`, `_export_excel`, `_save_diff_file`, `build_side_by_side`, `_generate_summary`, `_display_*`, `_update_character_diff_tab`, `_goto_*`, `_highlight_current_diff`, scroll sync ทั้งหมด, `_on_closing`

### 5.4 Options toggle + summary
- `_toggle_options()` เรียก `self._set_options_expanded(not self._options_expanded)`
- `_set_options_expanded(True)` ทำ `options_panel.pack(fill=X, after=self.compare_hint_label)`; ส่วน `False` ทำ `pack_forget()` จากนั้นอัปเดตลูกศรใน `options_toggle_btn` ทั้งสองกรณี ค่าตัวแปรไม่ถูกแตะ (AC-7)
- `_options_state()` คืน `dict(self._snapshot_options(), ext=self.file_extension.get(), show_nums=self.show_line_numbers.get(), save_diff=self.save_diff.get(), diff_format=self.diff_format.get())` และ **ครอบ `try/except (tk.TclError, ValueError)` แล้วคืน `None`** เพราะ `_snapshot_options` ทำ `int()` กับ Spinbox ซึ่ง raise ระหว่างผู้ใช้พิมพ์ค้าง (เช่นช่องว่าง)
- `_refresh_options_summary()`: ถ้า state เป็น None ให้คงข้อความเดิมไว้ ไม่เช่นนั้นให้ `n, parts = summarize_options(state)` แล้วตั้ง
  - `options_toggle_btn["text"] = f"{'▾' if self._options_expanded else '▸'} Options · {n} active"`
  - `options_summary_var` = บรรทัดสรุป, `bar_options_var = f"Options: {n} active"`
  - `filter_count_var = f"{len(self.filter_configs)} rule(s) configured"`
- **trace** (`trace_add("write", lambda *_: self._refresh_options_summary())`) บน `file_extension, ignore_whitespace, ignore_case, show_line_numbers, context_lines, save_diff, diff_format, detect_columns, column_delimiter, enable_sorting, sort_mode, sort_order, sort_column, sort_delimiter, enable_filtering, filter_delimiter, filter_match_mode, encoding_mode, old_file_encoding, new_file_encoding, both_files_encoding`
- `filter_configs` ไม่มี trace จึง refresh ใน `_show_filter_config_dialog` หลังปิด dialog และใน test ที่ตั้ง `app.filter_configs = [...]` ตรง ๆ ต้องเรียก `app._refresh_options_summary()` เอง

### 5.5 การเปิด/ปิดปุ่ม (พฤติกรรมใหม่ข้อ 1 + P3/P4)
```python
def _update_compare_state(self):
    ok = paths_complete(self.folder_mode.get(), self.folder_scope.get(),
                        self.old_file_path.get(), self.new_file_path.get())
    self.compare_btn.state(["!disabled"] if (ok and not self._busy) else ["disabled"])
    self.compare_hint_var.set(compare_hint(...same args...))

def _update_action_states(self):
    self._update_compare_state()
    self.compare_again_btn.state(["disabled"] if self._busy else ["!disabled"])
    has_diff = bool(self.result and self.result["stats"]["total"] > 0)
    for b in (self.export_btn, self.export_tab_btn):
        b.state(["!disabled"] if (has_diff and not self._busy) else ["disabled"])
```
- trace `write` บน `old_file_path`, `new_file_path`, `folder_mode`, `folder_scope` ให้เรียก `_update_compare_state()` ซึ่งเช็ก `_busy` เสมอ ดังนั้นการพิมพ์ใน Entry ระหว่างรันจะไม่เปิด Compare
- `folder_btn` คงพฤติกรรมเดิม: `_on_folder_done` เปิด, `_clear_results` ปิด, busy ไม่แตะ
- `single_folder_btn` เปิดตลอด เพราะ `_pick_single_folder` มี guard `_busy` เองอยู่แล้ว (Q12-ค)
- `_validate_inputs` ยังเป็นด่านสุดท้ายใน `_start_comparison` ตามเดิม (AC-31)

### 5.6 Mode selector (P5, AC-10)
```python
def _on_mode_change(self):
    mode = self.compare_mode.get()
    folder = mode != "files"
    scope = "one" if mode == "one_folder" else "two"
    if folder != self.folder_mode.get():
        self.folder_mode.set(folder)
        self.folder_scope.set(scope)
        self._on_folder_mode_toggle()      # เดิม: ล้าง path ทั้งสอง + _update_folder_layout()
    else:
        self.folder_scope.set(scope)       # เดิม: radio scope ไม่ล้าง path
        self._update_folder_layout()

def _sync_mode_var(self):
    self.compare_mode.set("files" if not self.folder_mode.get()
                          else ("one_folder" if self.folder_scope.get() == "one" else "folders"))
```
- ค่าที่ได้ต้องเป็น files=(False,"two"), folders=(True,"two"), one_folder=(True,"one")
- เปลี่ยนระหว่างไฟล์กับโฟลเดอร์ต้องล้าง path เหมือน checkbox เดิม ส่วนเปลี่ยนระหว่าง two กับ one ในโหมดโฟลเดอร์ไม่ล้าง เหมือน radio เดิม
- `_pick_single_folder` (ไม่แก้) set ตัวแปรเดิมแล้วเรียก `_update_folder_layout` ซึ่งเรียก `_sync_mode_var` ทำให้ปุ่ม mode ตรงกันเอง
- `compare_mode` ไม่มี trace ใช้แค่ `command` จึงไม่วน

### 5.7 State machine ยุบ/กาง

State มี 2 แกนที่อิสระต่อกัน
- `_options_expanded` เปลี่ยนได้ทางเดียวคือ `_toggle_options` และเริ่ม False ทุก instance (AC-27)
- `_input_collapsed` มีสถานะตามตารางด้านล่าง

| สถานะ | `_input_collapsed` | `result`/`folder_result` | ที่เห็น |
|---|---|---|---|
| **idle** | False | None/None | header(mode) + input card + placeholder "Results will fill this window after you press Compare." |
| **editing** (หลังกด Change files & options) | False | มีอย่างใดอย่างหนึ่ง | header(mode) + input card + results_bar + notebook (หรือ placeholder โฟลเดอร์) ผลเดิมยังอยู่ (AC-34) |
| **collapsed** | True | มีอย่างใดอย่างหนึ่ง | header(collapsed_bar) + results_bar + notebook/placeholder โฟลเดอร์ |

Transition
- `idle/editing` เข้า `collapsed`: เกิดได้ **ที่เดียว** คือท้าย `_on_compare_done` และ `_on_folder_done` (สำเร็จแล้วเท่านั้น)
  - ห้ามใส่ใน `_poll_queue` สาขา "done" เพราะ `_export_excel` และ `_save_diff_file` ก็จบด้วย "done" เหมือนกัน
  - ถ้า render ผล throw ระหว่างทาง `_poll_queue` จะจับ exception ทำให้ไม่ถึงบรรทัด collapse จึงไม่ยุบ ตรงตามนิยาม "สำเร็จ"
- กรณี cancelled / error / `_validate_inputs` ไม่ผ่าน / `_snapshot_options` error ไม่เรียกอะไรเพิ่ม ทำให้สถานะเดิมคงอยู่ (AC-33)
- `collapsed` เข้า `editing`: `change_btn` เรียก `_expand_input()`
- ไม่ว่าสถานะใด เมื่อเรียก `_clear_results` จะกลับเป็น `idle` (`_expand_input()` + `_refresh_results_view()`)
- `collapsed` + "Compare again": เรียก `_compare_again()` ซึ่งคือ `_start_comparison()` ใช้ `_snapshot_options()` ใหม่จากค่าปัจจุบัน และไม่เปลี่ยนสถานะระหว่างรัน (ยังยุบ ผลเดิมแสดงอยู่) ปุ่มนี้ disabled ระหว่าง busy และ `_start_comparison` มี guard `_busy` อยู่แล้วจึงไม่รันซ้อน (AC-35) ถ้าไม่สำเร็จจะคงยุบไว้พร้อมผลเดิม
- `_show_in_main` (จาก FolderResultDialog) ไม่เปลี่ยน `_input_collapsed` แค่ refresh results view และ bar

```python
def _collapse_input(self):
    self._input_collapsed = True
    self.input_card.pack_forget()
    self.mode_frame.pack_forget()
    self._refresh_collapsed_bar()
    self.collapsed_bar.pack(side=tk.LEFT, fill=tk.X, expand=True)

def _expand_input(self):
    self._input_collapsed = False
    self.collapsed_bar.pack_forget()
    self.mode_frame.pack(side=tk.LEFT)
    self.input_card.pack(side=tk.TOP, fill=tk.X, padx=PAD * 2, pady=PAD, before=self.results_area)
```

`_refresh_collapsed_bar()` แยกกรณีด้วย `self._last_run` (ไม่ใช้ `self.result` เพราะหลัง folder compare ค่า `self.result` จากการเทียบไฟล์ครั้งก่อนยังค้างอยู่ตามพฤติกรรมเดิม ส่วน notebook ที่ยังแสดงผลเก่าก็เป็นพฤติกรรมเดิม ไม่แก้)
- `_last_run == "file"` (ใช้ `self.result`): `bar_files_var = f"{basename(old_path)} → {basename(new_path)}"`, `bar_enc_var = f"{A.encoding} / {B.encoding}"` และสี bar_enc_label เป็น `COLOR_ENC_SAME` เมื่อ encoding เท่ากัน หรือ `COLOR_ENC_DIFF` เมื่อต่างกัน
- `_last_run == "folder"` (ใช้ `self.folder_result`): `bar_files_var = f"{basename(old_dir)} → {basename(new_dir)}"` หรือ `f"{basename(old_dir)} (pair by date)"` เมื่อ single และ `bar_enc_var = ""`
- ทั้งสองกรณีตั้ง `bar_options_var` จาก `_refresh_options_summary`

`_refresh_results_view()`
- `results_bar` pack เมื่อ `result or folder_result`
- `notebook` pack เมื่อ `result` มีค่า ไม่เช่นนั้นแสดง `results_placeholder` แทน
- ข้อความ placeholder เมื่อมีแค่ folder_result: `"Folder results are shown in the Folder Results window. Select a file there and choose Open in main window to see it here."`

`_update_results_bar(res)`
- `res_total_var` = `f"{total:,} differences"` หรือ `"No differences"`
- `res_changed_var` = `f"~ {changed:,} changed"`, `res_removed_var` = `f"− {removed:,} removed"`, `res_added_var` = `f"+ {added:,} added"`
- `res_time_var` = `f"{res['elapsed']:.1f} s"`

### 5.8 Thread / event loop (ห้ามเปลี่ยน contract)
- worker ใน `_run_bg` ยังรับแค่ `o` ที่ snapshot ไว้ใน main thread ผลกลับผ่าน `_q` และ `_poll_queue` ตามเดิม โค้ด UI ใหม่ทุกตัว (trace, refresh, collapse) ทำงานใน main thread เท่านั้น
- worker ไม่ set Variable ใด ๆ trace จึงไม่ถูกเรียกจาก thread อื่น
- ลำดับใน `_poll_queue` "done" เดิมคือ `_set_busy(False)` ก่อน `on_done` ตอนนั้น `self.result` ยังเป็นค่าเก่า ทำให้ export อาจเปิดตามผลเก่าชั่วครู่ แต่ `_on_compare_done` เรียก `_set_busy(False)` ซ้ำหลัง set result จึงถูกต้องตามเดิม ห้ามสลับลำดับนี้
- `_on_compare_done` มี `root.update_idletasks()` อยู่แล้ว การ pack/forget เพิ่มทำหลัง render จึงไม่กระทบ
- `_on_closing` ไม่แก้ และ `after` ของ `_poll_queue` ยังเป็น `_after_id` เดิม

## 6. FolderResultDialog (ธีมสว่าง, P12, AC-12)
- class attr `LIST_BG`, `HEAD_BG`, `ACCENT` คงชื่อไว้แต่เปลี่ยนค่าเป็น `COLOR_SURFACE`, `COLOR_SURFACE`, `COLOR_ACCENT` (ห้ามเหลือ #34495E/#2C3E50/#8E44AD)
- `COLORS` ใช้โทนอ่านได้บนพื้นขาว: diff=`COLOR_CHANGED_FG`, same=`COLOR_ADDED_FG`, error=`COLOR_REMOVED_FG`, only_old/only_new/unpaired=`COLOR_MUTED`
- `SUFFIX` และ `_label` **ไม่แก้** ทำให้สถานะยังอ่านได้จาก suffix ไม่ได้พึ่งสีอย่างเดียว
- โครงใหม่ใช้ ttk ทั้งหมด (ไม่มี `tk.Frame(bg=...)` สีมืด)
  ```
  top (Toplevel; geometry/minsize/zoomed/F11/Escape เดิม)
  ├─ head  Card.TFrame: Title.TLabel "Folder Comparison Results" | Muted label where (ข้อความเดิม)
  ├─ bar   Card.TFrame: Label info (ข้อความสรุปจำนวนเดิมทุกตัวอักษร) — ไม่มี status chips/ตัวกรองสถานะ
  └─ body  ttk.PanedWindow(orient=HORIZONTAL)  fill both expand
      ├─ left (weight=1): Label "Files" + ttk.Entry(textvariable=self.search_var)
      │                   + self.listbox (tk.Listbox bg COLOR_SURFACE fg COLOR_TEXT,
      │                     selectbackground COLOR_ACCENT, font FONT_UI) + scrollbars เดิม
      └─ right (weight=3): title bar Card.TFrame: Label(textvariable=self.title_var, FONT_UI_BOLD)
                            | "Previous" | "Next" | "Open in main window"(Accent.TButton)
                          + panes: self.left_frame/self.right_frame (LabelFrame) + left_text/right_text (FONT_MONO)
  ```
- ชื่อ attribute และ method ทั้งหมดคงเดิม (`entries`, `shown`, `search_var`, `listbox`, `title_var`, `left_frame`, `right_frame`, `left_text`, `right_text`, `blocks`, `block_idx`, `_step`, `_refresh_list`, `_on_select`, `_open_in_main` ...)
- ข้อความหัว LabelFrame ใน `_clear_texts`/`_on_select` เอา emoji ออก: `"Original File"`, `"New File"`, `f"Original File — {name}"`, `f"New File — {name}"` ส่วน `title_var` คงข้อความเดิม
- `width=20, height=8` ของ Text คงไว้ เพื่อไม่ให้ request ใหญ่เกินจนดัน pane

## 7. FilterConfigDialog (P13, AC-11, AC-24)
- `geometry("800x600")` คงเป็นขนาดเริ่ม เพิ่ม `minsize(640, 480)` และ `resizable(True, True)` ส่วน `transient` และ `grab_set` คงเดิม
- โครงใช้ grid
  - หัว: Label `"Filter Configuration"` (FONT_DIALOG_TITLE) + Muted label ข้อความเดิม
  - LabelFrame "Current Filters": `self.filter_tree` คอลัมน์เดิม (fill both expand)
  - LabelFrame "Add/Edit Filter": grid 2 คอลัมน์
    - row0 "Filter Type:" + radios Column / Line Contains / Regex (ค่าเดิม)
    - row1 `self.pattern_label` + Entry(`column_pattern_var`)
    - row2 "Condition:" + combobox (8 ค่าเดิม, readonly)
    - row3 `self.value_label` + Entry(`filter_value_var`) + Case Sensitive
    - row4 `self.add_btn` "Add Filter", `self.update_btn` "Update Filter", `self.delete_btn` "Delete Filter"
  - ล่าง: "Cancel" และ "Save & Close" (Accent.TButton) ชิดขวา
- label เปลี่ยนตามชนิด filter (UI text เท่านั้น) ผ่าน `self.filter_type_var.trace_add("write", ...)` ที่เรียก `self._on_type_change()`:
  | type | pattern_label | value_label |
  |---|---|---|
  | column | `Column no.:` | `Filter Value:` |
  | line_contains | `Column / pattern (not used):` | `Filter Value:` |
  | regex | `Regex pattern:` | `Filter Value (not used):` |
- Update/Delete เริ่ม disabled เมื่อไม่มี selection
  - `on_filter_select` ทำ logic เดิมแล้วเปิดทั้งสองปุ่มเมื่อมี selection
  - `refresh_filter_list` ทำ logic เดิมแล้วปิดทั้งสองปุ่ม เพราะ selection หาย
  - warning "No Selection" เดิมใน `update_filter`/`delete_filter` คงไว้ เป็นด่านเมื่อเรียกตรง
- **ห้ามแก้** `_current_config` (validation 4 แบบ), `add_filter`, `update_filter`, `delete_filter`, `clear_inputs`, `save_and_close` นอกจากส่วนเปิด/ปิดปุ่มข้างต้น และไม่ย้าย Match All/Any เข้ามาใน dialog

## 8. Data model / schema
- ไม่มีการเปลี่ยน dict ผลลัพธ์ `compare_files`, รูปแบบ `fres`, `filter_configs`, key ของ `_snapshot_options`, หรือไฟล์ export
- dict ใหม่มีตัวเดียวคือ `state` ของ `_options_state()` (= key ของ snapshot + `ext`, `show_nums`, `save_diff`, `diff_format`) ซึ่งใช้ใน UI เท่านั้น
- ไม่มีไฟล์ config และไม่จำสถานะข้ามการเปิดโปรแกรม (พฤติกรรมข้อ 3)

## 9. ความเสี่ยง และผลกระทบกับส่วนเดิม
| ความเสี่ยง | ผลกระทบ | การป้องกัน |
|---|---|---|
| **ไม่มี git baseline**: `text_compare/` ยัง untracked (`?? ./`) ทำให้ `git diff` ใช้พิสูจน์ AC-2 ไม่ได้ | ตรวจไม่ได้ว่า logic ถูกแตะ | T1 เก็บ hash source ต่อชื่อฟังก์ชันด้วย `ast` จากไฟล์ปัจจุบันก่อนแก้ (ไม่ใช้เลขบรรทัด) และแนะนำให้ผู้ใช้ commit baseline ก่อนเริ่ม |
| `_set_busy(False)` เดิมเปิด Compare เสมอ | พฤติกรรมข้อ 1 พัง | ย้ายไป `_update_action_states` + `_update_compare_state` และ trace เช็ก `_busy` |
| ใส่ collapse ผิดที่ (เช่นใน `_poll_queue`) | export/save diff เสร็จแล้วยุบเอง | ใส่เฉพาะ `_on_compare_done`/`_on_folder_done` |
| `_snapshot_options` raise ระหว่างพิมพ์ใน Spinbox | trace callback throw ทุกครั้งที่กดคีย์ | `_options_state` จับ `TclError/ValueError` |
| ttk `clam` หน้าตาต่างจาก native Windows และ DPI 125/150% | ข้อความถูกตัด, row ของ Treeview เตี้ย | rowheight คำนวณจาก font metrics, ไม่ fix ความกว้างเป็น pixel, ตรวจ AC-36 ด้วยตา |
| options_panel สูงเกินที่ minsize 1000x700 ตอนกาง | results area เหลือ 0 px | ยอมรับได้ (ผลยังอยู่ ยุบ Options แล้วเห็น) ลำดับ pack ทำให้ Compare/Cancel/status ไม่ถูกตัด; T12 ตรวจ AC-18 |
| `winfo_ismapped()` เป็น False เสมอเมื่อ root `withdraw()` | test AC-7/18/20/32 fail ทั้งที่ layout ถูก | test เรื่อง map ให้ `deiconify()` root ที่ตำแหน่งนอกจอ (`geometry("+-3000+-3000")` หรือ `attributes("-alpha", 0)`) แล้ว `update()`; test อื่นใช้ helper `is_packed(w)` ที่ไล่ `winfo_manager()` ขึ้นไปถึง root |
| ลืม trace บนตัวแปรบางตัว | N/summary ไม่อัปเดตทันที | test AC-21 วนตั้งค่า non-default ทีละตัวตามตาราง 3.3 |
| `filter_configs` ถูกแทนทั้ง list ใน `save_and_close` | summary ไม่รู้ตัว | refresh หลัง `wait_window` |
| ย้ายปุ่ม/ลบ checkbox folder | ฟีเจอร์หาย | AC-6 checklist test (T12) |
| emoji ในข้อความข้อมูลถูกลบไปด้วยโดยไม่ตั้งใจ | AC-15 `diff_count_var` ข้อความเปลี่ยน | ขอบเขตการลบ emoji ระบุในหัวข้อ 4; golden test T2 จับ |
| สร้าง `TextComparisonApp` หลายตัวใน test เดียว | `_poll_queue` after ค้าง → TclError ตอน teardown | fixture cancel `_after_id` แล้ว destroy root |
| build exe (Q9) | ยังไม่รู้คำสั่ง | T13 แจ้งผู้ใช้ ไม่ให้ agent build |

## 10. การตัดสินใจสำคัญ
| เรื่อง | เลือก | เหตุผล |
|---|---|---|
| ttk theme | `clam` | ตั้งสีปุ่ม/พื้นได้ ซึ่ง `vista` ทำไม่ได้ และหน้าตาเหมือนกันทุกเครื่อง |
| ที่วาง Cancel/Export/Folder/Clear | Cancel + progress ใน status bar (เห็นตลอด), Export/Folder/Clear ใน results_bar | input card ยุบได้ แต่ "Compare again" ต้องกด Cancel ได้ |
| ที่วาง "Select one folder" | header ข้าง mode selector | ใช้ได้ตลอด (Q12-ค) และอยู่ใกล้ mode One folder |
| ที่วาง File Extension | Options › COMPARE | ไม่อยู่ใน mockup แต่อยู่ใน Inventory C และนับใน N |
| encoding info | widget เดิม (สีเขียว/เหลืองเดิม) ย้ายไปบนสุดของแท็บ Summary + แบบย่อสีเดียวกันใน collapsed bar | P8 ต้องการให้เห็นใน bar และ AC-15 ต้องการ widget/สีเดิม |
| header_note_var | ย้าย label ไปที่ results_bar (ชื่อ var เดิม) | เห็นได้ทุกแท็บ ตาม mockup B3 |
| ความกว้างของ path | แถวซ้อนกัน 2 แถว (ไม่ใช้ grid 2 คอลัมน์แบบ B2) | label เดิมยาวไม่เท่ากัน และเปลี่ยนตาม mode แบบนี้ง่ายและไม่ตัดข้อความ |
| FolderResultDialog list | คง `tk.Listbox` + `_label` เดิม (ไม่เปลี่ยนเป็นตารางแบบ mockup) | AC-12 ต้องการข้อความ/suffix เดิม และไม่เพิ่มคอลัมน์สถานะ (ใกล้กับ status chips ที่ไม่เอา) |
| ตำแหน่ง helper ใหม่ | หลัง `compare_files` ก่อน class GUI | ไม่แทรกช่วง logic 35-946 และ hash test ใช้ allowlist ชื่อใหม่ |
| ข้อความ hint ใต้ Compare | มี (`compare_hint`) ตามที่หัวหน้าตัดสินแล้ว | ถือเป็นส่วนหนึ่งของพฤติกรรม "Compare disabled" ที่ผู้ใช้อนุมัติ และอยู่ใน mockup B1 |

## 11. Robot Framework UI tests: `robot_tests/TextCompareLibrary.py` (AC-43 ถึง AC-57)

ใช้ pattern เดียวกับ `../database_connect_gui/robot_tests/DBConnectorLibrary.py`: keyword library ภาษา Python import แอปแล้วขับ widget ในโปรเซสเดียวกัน แอปไม่รู้จัก library นี้เลย (AC-44: `text_compare_tool_new.py` ห้าม import `robot` หรือ library)

### 11.1 โครงไฟล์
```
text_compare/
  .gitignore                       # มีบรรทัด robot_tests/results/ (AC-56)
  robot_tests/
    README.md                      # pip install robotframework, คำสั่งรัน, อ่าน report/log/screenshot
    TextCompareLibrary.py
    testcases/
      01_start_and_compare.robot   # โฟลว์ 1, 2, 3, 7
      02_options_summary.robot     # โฟลว์ 4
      03_export_excel.robot        # โฟลว์ 5
      04_folder_mode.robot         # โฟลว์ 6
      05_cancel.robot              # โฟลว์ 8
    results/                       # output ของ robot (ignored)
```
คำสั่งรัน (AC-55) ใช้ตามนี้จาก `text_compare/`: `python -m robot --outputdir robot_tests/results robot_tests/testcases`

### 11.2 Library
- ใช้ `@library(scope="TEST", auto_keywords=False)` ทำให้ได้ instance ใหม่ทุก test และ state ของ `_options_expanded` เริ่มใหม่ทุกครั้ง
- `sys.path.insert(0, APP_DIR)` แล้ว `import text_compare_tool_new as appmod`
- ไม่ต้องตั้ง DPI awareness แบบ global ถ้า screenshot ยังคม ถ้าจะใช้ `SetProcessDpiAwareness(1)` แบบตัวอย่างเดิมก็ใช้ได้ (มีผลเฉพาะโปรเซสของ robot)
- **Lifecycle** (keyword ภาษาไทยตาม pattern เดิม ส่วนชื่อ method เป็นภาษาอังกฤษ)
  - `open_app` / "เปิดโปรแกรม"
    - `self.workdir = tempfile.mkdtemp(prefix="textcompare_robot_")`
    - ติดตั้ง patch แล้ว `root = tk.Tk()`, `root.geometry("1280x800+40+40")`, `root.report_callback_exception` เก็บ error
    - สร้าง `app = appmod.TextComparisonApp(root)` แล้ว `_pump(300)`
  - `close_app` / "ปิดโปรแกรม" (Test Teardown)
    - ถ่าย screenshot ตอนจบเสมอ (AC-54 ทั้งกรณีผ่านและไม่ผ่าน)
    - `wait_until_idle(20)` (กลืน error)
    - cancel ทุก `after` ด้วย `after info` แล้ว `root.destroy()`
    - คืน patch และ `shutil.rmtree(workdir)` (AC-45)
    - fail ถ้ามี tk-error ระหว่าง test
- **Patch** ด้วย `_patch(obj, name, value)` ที่จำค่าเดิมไว้คืน
  - `messagebox.showinfo/showwarning/showerror` บันทึก `(kind, title, message)` ลง `self.messages` และ `logger.info`
  - `filedialog.asksaveasfilename` คืน `self.save_path` และบันทึก `initialfile`
  - `filedialog.askopenfilename` คืนค่าจากคิว `self.open_paths` (pop ทีละตัว)
  - `filedialog.askdirectory` คืนค่าจากคิว `self.dir_paths`
  - `tk.Misc.grab_set` แบบไม่ fail เมื่อ grab ไม่ได้ (FilterConfigDialog เรียก)
  - แอปเรียกผ่าน `messagebox.xxx` / `filedialog.xxx` (attribute ของ module) การ patch ที่ module `tkinter.messagebox`/`tkinter.filedialog` จึงครอบทุกจุด
- **Pump แบบไม่ค้าง (AC-45)**: `_pump(ms)` ใช้ loop `while time.time() < end: root.update(); time.sleep(0.02)` ห้ามเรียก `mainloop()` แบบไม่มีกำหนด
  - `_poll_queue` ของแอปทำงานผ่าน `after(100)` ซึ่ง `update()` เป็นตัวรันให้ ผลจาก worker จึงกลับมาที่ main thread ตามปกติ
  - library ห้ามแตะ `_q` หรือเรียก worker เอง
- **รอ worker**: `wait_until_idle(timeout=30)` / "รอจนเปรียบเทียบเสร็จ" pump 200 ms ก่อน แล้ววน `_pump(150)` ตราบที่ `app._busy` เป็น True เกิน timeout ให้ fail พร้อม screenshot จากนั้น pump อีก 300 ms (ให้ render ผลและ collapse เสร็จ)
- **Modal dialog** (`_show_filter_config_dialog` เรียก `wait_window` ซึ่งบล็อก keyword):
  - ใช้ `_after_dialog(predicate, action)` ตั้ง `root.after` ให้หา Toplevel ที่ title ตรงกัน แล้วสั่ง action ก่อนกดปุ่ม
  - action ที่ใช้: ตั้ง var ของ dialog → `add_filter()` → `save_and_close()`
  - `FolderResultDialog` ไม่ modal จึงหาจาก `_toplevels()` ได้ตรง ๆ
- **Screenshot (AC-54)**: copy `_grab_window_png` / `_window_handle_and_size` (Windows PrintWindow + เขียน PNG ด้วย zlib ไม่ต้องใช้ PIL) จากตัวอย่างเดิม
  - บันทึกไว้ที่ `${OUTPUT DIR}/screenshots/<test>_<n>.png` แล้วแนบ `<img>` ใน `log.html` ด้วย `logger.info(html=True)`
  - ถ่ายทั้งหน้าหลักและ Toplevel ที่ map อยู่
  - ถ่ายไม่ได้ให้ `logger.warn` ไม่ทำให้ test fail
  - **ไม่ต้องมีโค้ด canvas scroll แบบตัวอย่างเดิม** เพราะแบบ B ไม่มี canvas แล้ว
- **ไฟล์ปลอม (AC-45)**: สร้างใน `workdir` เท่านั้น ใช้ข้อมูลปลอม เช่นเลขบัญชีขึ้นต้น `9000000…` แบบ CSV `ACCOUNT_NO,CCY,PROD,BALANCE`
  - "สร้างไฟล์ตัวอย่างคู่ที่ต่างกัน" สร้าง old/new ที่ผลต่างรู้ค่าแน่นอน ค่า default คือ changed=3, removed=2, added=1 (ตัวเลขกำหนดเป็นค่าคงที่ใน library และคำนวณจากการสร้างได้ ไม่ใช่อ่านจากแอป)
    - removed/added ต้องเป็นแถวที่ไม่อยู่ติดกับแถว changed เพื่อไม่ให้ `_align_block` จับคู่ใหม่จนตัวเลขเพี้ยน
    - qa-tester ยืนยันตัวเลขด้วยการเรียก `appmod.compare_files` ตรงใน pytest ก่อน
  - "สร้างโฟลเดอร์ตัวอย่าง" มี `old/` และ `new/` โดยไฟล์ `same.csv` เหมือนกัน, `diff.csv` ต่างกัน, `only_old.csv` มีแค่ใน old และ `only_new.csv` มีแค่ใน new (AC-51)
  - "สร้างไฟล์ใหญ่สำหรับ Cancel" (AC-53)
    - สร้าง 2 ไฟล์ ขนาด `lines` บรรทัด (default 400_000) โดยแทรก/ลบบรรทัดกระจายทุก ๆ ~50 บรรทัดให้เกิดหลายพัน block ทำให้ `compute_opcodes` ใช้เวลาหลายวินาที
    - keyword "กด Compare แล้ว Cancel ระหว่างรัน" ทำตามลำดับ: invoke `compare_btn`, pump ~300 ms, **assert ว่า `app._busy` ยังเป็น True** (ถ้าไม่ใช่ให้ fail พร้อมข้อความ "ไฟล์เล็กเกินไป เพิ่ม lines") แล้ว invoke `cancel_btn` และ `wait_until_idle(timeout=30)`
    - การยกเลิกเกิดได้จริงเพราะ `compare_files` เช็ก `cancel` หลังอ่านไฟล์และใน `compute_opcodes`
- **Keyword ขับ UI** (อ้างชื่อ attribute ตาม §5.1):
  - "เลือกโหมด" (`files`/`folders`/`one_folder`) ทำ `app.compare_mode.set(v); app._on_mode_change()`
  - "เลือกไฟล์ Original/New" ใส่ path ลงคิว `open_paths` แล้ว invoke ปุ่ม Browse ของ `_old_row`/`_new_row` เพื่อผ่าน `_browse` จริง
  - "กด Compare" = `compare_btn.invoke()` (ปุ่ม disabled จะ invoke ไม่ได้ ใช้ยืนยันพฤติกรรมข้อ 1)
  - "กด Options" = `options_toggle_btn.invoke()`
  - "กด Change files & options" = `change_btn.invoke()`, "กด Compare again" = `compare_again_btn.invoke()`, "กด Clear Results" หาปุ่มใน `results_bar` จากข้อความ
  - "กด Export Excel ไปที่" ตั้ง `save_path` แล้ว `export_btn.invoke()` และ `wait_until_idle`
  - "ตั้งค่าตัวเลือก" (`name`, `value`) เช่น `ignore_whitespace True` ทำ `getattr(app, name).set(value)` แล้ว pump
  - "เพิ่ม filter ผ่าน dialog" ใช้ `_after_dialog` ตามข้างบน
- **Keyword ตรวจ**
  - ปุ่มกดได้/ไม่ได้ใช้ `instate(["disabled"])`
  - ส่วนที่ map ใช้ `winfo_ismapped()` (root ไม่ withdraw จึงใช้ได้จริง) เช่น `options_panel`, `input_card`, `collapsed_bar`, `notebook`
  - ข้อความตรวจจาก `options_toggle_btn["text"]`, `options_summary_var`, `bar_files_var`, `bar_options_var`, `res_changed_var`/`res_removed_var`/`res_added_var`, `status_var`
  - จำนวนแถว Differences = `len(diff_tree.get_children())`
  - ค่า path ใน `old_file_path`/`new_file_path`
  - รายการใน FolderResultDialog อ่านจาก `listbox.get(0, END)` เทียบกับข้อความ/suffix ของ `_label` เดิม
  - ไฟล์ xlsx เปิดด้วย `zipfile.ZipFile` แล้วต้องมี `[Content_Types].xml` และ `xl/workbook.xml`
- **ความเสี่ยงเฉพาะ Robot**
  - หน้าต่างจริงต้องเปิดบนเดสก์ท็อป รันแบบไม่มี session (เช่น CI ไม่มี display) ไม่ได้
  - เวลา Cancel ขึ้นกับเครื่อง จึงมี assert busy กันผลบวกปลอม
  - ไฟล์อยู่ใน OneDrive ทำให้ `workdir` ต้องอยู่ใน `%TEMP%` ไม่ใช่ในโฟลเดอร์โปรเจกต์
  - robot suite ไม่แทน pytest ต้องรันทั้งสองชุด (AC-57)

## §12 Visual spec (mockup fidelity)

แหล่งความจริงคือ inline CSS ใน `tc\project\{B-Start,B-StartOptions,B-Results,Folder,Filters}.dc.html` ส่วน PNG ใน `tc\shots\` ใช้แค่เทียบภาพ (T19) และวัดสิ่งที่ HTML ไม่มี CSS
**ต่างจาก mockup ได้เฉพาะ D1-D5 และ §12.9 เท่านั้น**
- D1: Statistics เป็นแท็บที่ 6
- D2: ~~Folder dialog คงโครง T9~~ → ผู้ใช้เปลี่ยน 2026-12-23: ทำตาม mockup Folder ทุกจุด (T18b)
- D3: Filter dialog ไม่มี Match และคงปุ่ม T10
- D4: ไม่มีบรรทัด file-info
- D5: คงปุ่มที่ mockup ไม่มี และซ่อน Cancel/progress ตอน idle

**Supersedes**
- หัวไฟล์บรรทัด 4: 5 แท็บ → 6 แท็บ
- §3: ค่า `FONT_TITLE`, `FONT_DIALOG_TITLE`, `COLOR_DISABLED`, `COLOR_WARN_FG`
- §3.4: `apply_app_style`
- §4: idle allowlist ไม่รวม `cancel_btn`/`progress_bar` อีกต่อไป
- §4/§5.7: `bar_enc_label` ไม่มีพื้นสีแล้ว (C4)
- §10: แถว path ซ้อนกันตอนยุบ และวางข้างกันตอนกาง
- §6/§7: เฉพาะส่วนสีและฟอนต์

### 12.1 Tokens
หน่วย
- ฟอนต์: `pt = round(px × 0.75)` เพราะ Tk รับเฉพาะ pt จำนวนเต็ม
- ระยะ: ระยะ, ขอบ, radius และขนาดภาพทุกค่าเป็น CSS px ที่ 96 dpi ตอนใช้ต้องคูณ `s = ui_scale(root) = winfo_fpixels("1i")/96` แล้ว round เพราะตัวเลขล้วนใน ttk และ PhotoImage เป็น pixel ดิบ
- weight 600: ใช้ family `"Segoe UI Semibold"` ถ้าไม่มีใน `tkfont.families()` ให้ fallback เป็น `"bold"`

| ฟอนต์ CSS | Tk | ค่าคงที่ |
|---|---|---|
| Segoe UI 13px | 10 | `FONT_UI` (เดิม) |
| 13px 600 | Semibold 10 | ใหม่ `FONT_UI_SEMIBOLD` |
| 15px 600 (title) | Semibold 11 | `FONT_TITLE` เปลี่ยน |
| 16px 600 (filter title) | Semibold 12 | `FONT_DIALOG_TITLE` เปลี่ยน |
| 12px, 12.5px | 9 | `FONT_UI_SMALL` (เดิม) |
| 12.5px 600 (หัวตาราง) | Semibold 9 | ใหม่ `FONT_UI_SMALL_SEMIBOLD` |
| 11px 700 (หัวกลุ่ม) | 8 bold | `FONT_SECTION` (เดิม) |
| Consolas 13px (path ตอนยุบ) | 10 | `FONT_MONO` (เดิม) |
| Consolas 12/12.5px (path ตอนกาง, collapsed bar, dialog, listbox) | 9 | ใหม่ `FONT_MONO_SMALL` |
| Consolas 13px 600 | 10 bold | `FONT_MONO_BOLD` (เดิม) |
| family | – | ใหม่ `FONT_FAMILY_UI_SEMIBOLD = "Segoe UI Semibold"` |

| hex | บทบาท | ค่าคงที่ |
|---|---|---|
| #F4F5F7 | พื้นหน้าต่าง | `COLOR_BG` |
| #FFFFFF | header, card, bars, ปุ่มรอง, entry, tab client | `COLOR_SURFACE` |
| #1F2328 | ข้อความหลัก | `COLOR_TEXT` |
| #D9DDE3 | ขอบ card, เส้นใต้ header/results bar, เส้นบน status bar, เส้นขวาหัวคอลัมน์ | `COLOR_BORDER` |
| #B8BEC7 | ขอบปุ่มรอง/entry/combobox/spinbox/segment, ตัวคั่น "\|" | ใหม่ `COLOR_CONTROL_BORDER` |
| #E5E7EB | เส้นบนแถว Options, กรอบ options panel, เส้นคั่นคอลัมน์, เส้นใต้ toolbar แท็บ, ราง progress | ใหม่ `COLOR_DIVIDER` |
| #C3C8D0 | เส้นประ placeholder, ขอบแท็บ/tab client, เส้นใต้หัวคอลัมน์ | ใหม่ `COLOR_BORDER_STRONG` |
| #4B5563 | "(old)", hint, เวลา, encoding/Options ใน bar, หัวกลุ่ม, placeholder | `COLOR_MUTED` |
| #374151 | summary line, status, diff count, label ฟอร์ม filter, สถานะ only_* | ใหม่ `COLOR_TEXT_SECONDARY` |
| #6B7280 | ข้อความ disabled | `COLOR_DISABLED` เปลี่ยนจาก #9CA3AF |
| #D1D5DB | ขอบ disabled, เส้นใต้หัวตาราง filter | ใหม่ `COLOR_DISABLED_BORDER` |
| #1D4ED8 | ปุ่มหลัก, segment ที่เลือก, ขอบ toggle ตอนกาง, ปุ่ม outline, แถบ progress | `COLOR_ACCENT` |
| #1E3A8A | ข้อความ badge และ toggle ตอนกาง, hover | `COLOR_ACCENT_DARK` |
| #DBEAFE | พื้น badge | `COLOR_ACCENT_SOFT` |
| #EEF3FF | พื้น toggle ตอนกาง | ใหม่ `COLOR_ACCENT_TINT` |
| #93A8D8 | Compare disabled | `COLOR_ACCENT_DISABLED` |
| #E9ECF0 | แท็บที่ไม่เลือก | ใหม่ `COLOR_TAB_BG` |
| #EEF0F3 | หัวคอลัมน์ Differences | ใหม่ `COLOR_HEADING_BG` |
| #FEF6E4 / #FCE8E8 / #E6F6EA | พื้นแถว | `COLOR_*_BG` (เดิม) |
| #92400E / #B42318 / #166534 | ตัวเลข ~/−/+, สถานะในโฟลเดอร์, ข้อความ Delete | `COLOR_*_FG` (เดิม) |
| #9A3412 | header warning | `COLOR_WARN_FG` เปลี่ยนจาก #B42318 |
| #E1E4E8 | dialog: ขอบ section, เส้นใต้ header, เส้นคั่น pane, เส้นบน footer | ใหม่ `COLOR_DLG_BORDER` |
| #C9CED6 | dialog: ขอบปุ่ม/entry | ใหม่ `COLOR_DLG_CONTROL_BORDER` |
| #F3F4F6 | หัวตาราง filter | ใหม่ `COLOR_DLG_HEADING_BG` |
| #EAF1FF | แถวที่เลือกใน dialog | ใหม่ `COLOR_SELECTED_ROW` |
| #FAFBFC | กล่อง Edit selected filter | ใหม่ `COLOR_DLG_PANEL_BG` |
| #E7A39C | ขอบปุ่ม Delete | ใหม่ `COLOR_DANGER_BORDER` |

ค่าที่ไม่แตะ: `COLOR_ENC_*` (แท็บ Summary ตาม AC-15) และสีใน `configure_diff_tags`

radius
- B-*: 3px ที่ปุ่ม, field, card, badge, placeholder, ปลาย segment และมุมบนของแท็บ
- มุมฉาก: tab client, progress และตาราง
- Folder/Filters: 6px สำหรับปุ่ม/entry และ 8px สำหรับ section (C1)
- ขอบทุกเส้นหนา 1px

### 12.2 Style engine
ชื่อระดับ module ที่ QA ต้องเพิ่มใน allowlist ของ `test_module_unchanged.py`
- ฟังก์ชัน: `ui_scale`, `rounded_png`
- import: `import zlib` และ `import base64`
- `FONT_*`/`COLOR_*` ใหม่ผ่าน pattern เดิมอยู่แล้ว
- ห้ามตั้งชื่อเช่น `PAD_X` เพราะ allowlist ใช้ `PAD` แบบ fullmatch ให้ใช้ `self._px(v)` (method ที่คืน `round(v*self._scale)`)

```python
def ui_scale(root: tk.Misc) -> float: ...
def rounded_png(width: int, height: int, radius: int, fill: str | None, border: str | None = None,
                sides: str = "tlbr", corners: str = "tl tr br bl",
                dash: tuple[int, int] | None = None) -> bytes:
    """Pure (no Tk). RGBA PNG via zlib; corners anti-aliased by 4x4 supersampling (partial alpha)."""
```

`apply_app_style(root)`
- ใช้ theme clam
- named fonts คงค่าเดิม
- ภาพเก็บใน `root._tc_images` เพื่อกัน GC
- เช็ก `style.element_names()` ก่อน `element_create` เพราะชื่อซ้ำจะ raise
- 9-slice ขนาด `2b+2` และ `border=b, sticky="nsew"` โดย `b = px(radius)+px(1)`
- ลำดับ state: disabled, pressed, active, focus, selected
- ขอบแบนของ widget ที่ไม่ใช้ภาพ (LabelFrame, Scrollbar, PanedWindow): ตั้ง `bordercolor` แล้วให้ `lightcolor` และ `darkcolor` เป็นสีพื้น
- โหลดภาพด้วย `PhotoImage(master=root, data=base64)` ไม่ใช้ `put()` เพราะ `put()` ไม่มี partial alpha

| style (ชื่อเดิมห้ามเปลี่ยน) | image: radius/fill/ขอบ/sides ต่อ state | padding px | font/fg |
|---|---|---|---|
| `TButton` | 3/#FFF/#B8BEC7 · disabled ขอบ #D1D5DB | ตามจอ | `FONT_UI`/#1F2328 · dis #6B7280 |
| `Accent.TButton` | 3/#1D4ED8/#1D4ED8 · dis #93A8D8 · active #1E3A8A | ตามจอ | Semibold 10/#FFF |
| `Outline.TButton` ใหม่ | 3/#FFF/#1D4ED8 · dis ขอบ #D1D5DB | 12,5 | Semibold 10/#1D4ED8 |
| `Toggle.TButton` / `ToggleOn.TButton` ใหม่ | 3/#FFF/#B8BEC7 / 3/#EEF3FF/#1D4ED8 | 14,8 / 14,7 (+ที่ badge) | 10 / #1F2328 , #1E3A8A |
| `Badge.TLabel` ใหม่ | 3/#DBEAFE/ไม่มีขอบ | 7,1 | 9/#1E3A8A |
| `Left/Mid/Right.Mode.Toolbutton` ใหม่ | §12.3 | 14,6 | 10 · selected #FFF |
| `TEntry` (`Path.TEntry` 10,8 / `PathCompact.TEntry` 9,7), `TCombobox`, `TSpinbox` (6,3) | field 3/#FFF/#B8BEC7 · dis #D1D5DB · focus C6 | ดูซ้าย | font ผ่าน widget option |
| `Card.TFrame` | 3/#FFF/#D9DDE3 | 24 / 24,22 | |
| `HeaderBar`, `ResultsBar`, `StatusBar`, `OptionsRule`, `TabBar`, `OptBottom`, `OptCol` `.TFrame` ใหม่ | 0/#FFF/ขอบด้านเดียว: b #D9DDE3, b #D9DDE3, t #D9DDE3, t #E5E7EB, b #E5E7EB, t #E5E7EB, r #E5E7EB | ตามจอ | |
| `OptionsPanel.TFrame` ใหม่ | 3/#FFF/#E5E7EB | 0 | |
| `Placeholder.TLabel` ใหม่ | ภาพเต็มขนาด §12.5 | 28 | 10/#4B5563 |
| `FieldLabel` / `Secondary` / `Total.TLabel` ใหม่ | – | – | Semibold 10/#1F2328 · 9/#374151 · Semibold 10/#1F2328 |
| `Changed/Removed/Added.TLabel` | – | – | Semibold 10 / `_FG` (C3) |
| `Warn.TLabel` | – | – | 9/#9A3412 |
| `Horizontal.TProgressbar` | trough #E5E7EB, bar #1D4ED8, border 0, thickness 6 | – | |
| `Dlg*.TButton/TEntry/TCombobox` ใหม่ | radius 6 ขอบ #C9CED6 (§12.6-7) | ตามจอ | |
| checkbox/radio | image indicator (C5) | – | 10 |

### 12.3 Segmented control
- ปุ่ม 3 ตัวชิดกัน `padx=0`
- shared edge เป็นขอบขวาของปุ่มทางซ้าย ตาม `border-left:0`
- แต่ละปุ่ม: Left sides tlbr มุม tl, bl; Mid sides tbr มุมฉาก; Right sides tbr มุม tr, br
- สี: selected fill และขอบ #1D4ED8 กับข้อความ #FFF; ปกติ fill #FFF ขอบ #B8BEC7 ข้อความ #1F2328; disabled ขอบ #D1D5DB
- `single_folder_btn` (D5) ใช้ TButton padding 14,6 และอยู่ห่างออกไป 16

### 12.4 Notebook
- client: 0/#FFF/#C3C8D0
- แท็บที่ไม่เลือก: มุมบน 3, fill #E9ECF0, ขอบ tlr #C3C8D0, padding 14,7, ฟอนต์ 10
- แท็บที่เลือก: fill #FFF, padding 14,8, Semibold 10, `expand (0,0,0,1)` เพื่อให้ทับเส้นบนของ client
- gap 2 ทำเป็นคอลัมน์โปร่งในภาพ
- แท็บชิดล่าง
- notebook ใช้ `padx=20, pady=12`

### 12.5 หน้าหลัก
**ข้อจำกัดจาก test**
- `root.pack_slaves()[0:4]` ต้องเรียงตามเดิม ห้ามเพิ่ม frame ที่ root
- direct children เดิมต้องคงอยู่: title ใน `header_bar`; ปุ่ม 3 ตัวใน `results_bar`; `compare_btn` และ `options_toggle_btn` ใน `options_bar`
- ตอน idle มีได้เฉพาะ widget ใต้ `_old_row`, `_new_row`, `options_bar` และ `compare_hint_label`
- `_new_row` ใช้ pack และอยู่ถัดจาก `_old_row`
- ไม่มี Canvas: `results_placeholder` ยังเป็น Label
- ชื่อ attribute เดิมทุกตัวต้องคงอยู่ และ `.invoke()` ต้องใช้ได้
- ห้ามใช้ `class_=`
- placeholder ในช่อง path ต้องเป็น overlay label ห้ามเขียนลงตัวแปร
- status bar pack Cancel และ progress ด้าน RIGHT ก่อน label แล้ว re-pack ด้วย `before=self._status_label`
- logic ระดับ module และ `configure_diff_tags` ห้ามแก้

**Header**
- ลูกทั้งหมด pack ด้าน LEFT
- B-Start: pady 10, padx ซ้าย/ขวาของกลุ่ม 20, gap 16
- B-Results: pady 9, gap 14

**Start (B-Start)**
- `input_card`
  - ใช้ `pady=(40,0)` และ padx ที่คำนวณโดย `_recenter()` ทุกครั้งที่ root `<Configure>`: `max(20, (W-maxw)//2)`
  - maxw = 880 ตอนยุบ และ 1040 ตอนกาง
  - `results_placeholder` ใช้ padx ค่าเดียวกัน
  - `_expand_input` และ `_set_options_expanded` ต้องเรียก `_recenter()`
- `_paths_frame` ใหม่ห่อ `_old_row` และ `_new_row`
  - แต่ละ row มีแถวบนเป็น `old_label` (FieldLabel) ต่อด้วย " (old)" (10 / #4B5563) ซึ่งซ่อนในโหมด single
  - แถวล่างเป็น Entry (`Path.TEntry`, `FONT_MONO`) ตามด้วย Browse (padding 16,8) ห่าง 8
  - label ห่าง field 6, row ห่างกัน 18
- `options_bar` (OptionsRule)
  - `pady=(18,0)` และ padding top 16, gap 12
  - `compare_btn` pack ด้าน RIGHT ก่อน: padding 28,10 สูงอย่างน้อย 40
  - `options_toggle_btn` ข้อความ `"▸ Options"` ด้าน padding ขวาเว้นเท่าความกว้าง badge + 8
  - `options_badge` ใหม่ มี master เป็น `options_bar` ข้อความ `"N active"` วางด้วย `place(in_=toggle, relx=1, x=-14, rely=.5, anchor="e")` และคลิกแล้วต้อง invoke toggle
  - `options_summary_label` ใช้ Secondary
- `compare_hint_label` ใช้ Muted ชิดขวา `pady=(8,0)`
- placeholder แสดงเฉพาะช่อง New ในโหมดไฟล์ ด้วยข้อความ `Choose the new version of the file…` (ช่องอื่น mockup ไม่ให้ข้อความ จึงไม่แสดง)

**StartOptions (B-StartOptions)**
- card padding 24,22, `pady=(28,0)`, maxw 1040
- row วางด้วย `pack(side=LEFT, fill=X, expand=True)` และ `_new_row` เว้น `padx=(16,0)`
- ความกว้างสองคอลัมน์ต้องเท่ากัน: `<Configure>` ตั้ง width ของแต่ละ row = `(W-16)//2` และใช้ `pack_propagate(False)`
- Entry ใช้ `PathCompact` กับ `FONT_MONO_SMALL`, Browse padding 12,7
- `options_bar` padding top 14 ห่าง row 16
  - toggle เปลี่ยนเป็น `ToggleOn` ข้อความ `"▾ Options"`
  - ซ่อน summary label เพราะ mockup มีแค่ spacer
  - Compare padding 28,9
- `options_panel` (OptionsPanel)
  - `pady=(16,0)` แบ่ง grid 3 คอลัมน์ uniform
  - คอลัมน์ padding 16,14 ใช้ `OptCol` ยกเว้นคอลัมน์สุดท้าย ระยะระหว่างแถว 9
  - หัวกลุ่มที่สองเว้นด้านบน +8
  - sub-option เยื้อง 24 ระยะแถว Sort 7 และ Filter 5
  - label กับ control ห่าง 8, Spinbox กว้าง 52
- แถวล่าง `OptBottom` padding 16,12
  - หัวกลุ่มอยู่บรรทัดเดียวกับ radio gap 8 ระหว่างกลุ่ม 28
  - ลบ `ttk.Separator` เดิม
- ตัวเลือก D5 (File extension, Filter by, Multiple filters, `encoding_widgets_frame`) ใช้ token เดียวกัน

**Placeholder**
- `pack(fill=X, padx=<card>, pady=(20,0))` ไม่ expand
- ภาพสร้างใหม่ที่ `<Configure>` ผ่าน `after_idle`: `rounded_png(w, h, 3, None, #C3C8D0, dash=(3,2))`
- ห้ามใช้ 9-slice เพราะจะยืดลายประ
- dash 3 on / 2 off = (3,2) วัดจาก PNG mockup จริงแล้ว

**Results (B-Results)**
- `collapsed_bar` เรียงดังนี้
  1. title
  2. `"|"` สี #B8BEC7
  3. `bar_files_var` (Mono 9)
  4. `bar_enc_label` (Muted ไม่มีพื้น) + `" · "` + `bar_options_var` (Muted)
  5. spacer
  6. `change_btn` (12,6)
  7. `compare_again_btn` (Accent 16,6) ขอบขวา 20
- `results_bar` (ResultsBar 20,8) เต็มความกว้าง โดย `results_area` ใช้ `padx=0`
  - เรียง total, changed, removed, added, time (Muted), spacer, warn
  - ปุ่ม D5 ได้แก่ Clear Results, Folder Results (TButton 12,5) และ `export_btn` (Outline) pack ด้าน RIGHT ก่อน gap 8
- toolbar ของทุกแท็บ: TabBar padding 10,8 ปุ่ม 12,5 gap 8
- Differences
  - `export_tab_btn` (Outline) ตามด้วย `diff_count_var` (Secondary)
- `diff_tree`
  - font 9, พื้น #FFF, `rowheight = linespace + 10 + 1`
  - Heading: ภาพ #EEF0F3 ขอบล่าง #C3C8D0 ขอบขวา #D9DDE3, padding 8,6, Semibold 9, ห้ามเปลี่ยนสีตอน hover
  - tag ใช้ fg = `COLOR_TEXT` และ bg เดิม
  - ความกว้างคอลัมน์ตาม `<th>`: 5/8/7/7/16/15/15/27% คำนวณใหม่ที่ `<Configure>`
- แท็บที่ B ไม่แสดง: tab client ขาว, Text `borderwidth=0`, padx 10, pady 8

**Status bar**
- padding 20,7 (ก่อนรัน) และ 20,6 (หลังรัน)
- ลบ "Status:"
- `_status_label` ใช้ Secondary
- ด้าน RIGHT: `cancel_btn` (12,5), `_progress_pct_label` ใหม่ (`f"{int(p)}%"`) และ progress กว้าง 180 สูง 6 gap 14
- การแสดง (D5)
  - idle หรือหลัง clear: ไม่แสดงทั้งคู่
  - busy: แสดงทั้งคู่
  - จบงาน: ซ่อน Cancel แต่ progress และ % ยังแสดง
  - `cancel_btn.state` ยังเหมือนเดิม

### 12.6 FolderResultDialog (D2)
- โครง T9 คงเดิม
- พื้น #F4F5F7
- head: ภาพ 0/#FFF/#E1E4E8 ขอบล่าง, padding 20,12, gap 14
  - เรียง title, `where` (Mono 9 #4B5563 ย้ายมาจาก bar), spacer, `info` (ข้อความเดิม 9 #374151)
  - ไม่ pack `bar`
- PanedWindow
  - padding 20,16, sash 16 สี #F4F5F7, sash เริ่มที่ประมาณ 421 (ส่วนซ้ายกว้างประมาณ 421 ตาม mockup)
- section ซ้ายและขวา: ภาพ 8/#FFF/#E1E4E8
- ด้านซ้าย
  - หัว padding 12,10 ขอบล่าง: "Files" Semibold + " (N)" Muted + Entry ค้นหา (`Dlg.TEntry` 9,7 Mono 9)
  - listbox: Mono 9, select bg #EAF1FF fg #1F2328, ไม่มีขอบ
  - `COLORS` เป็น diff #92400E, same #166534, error #B42318 และ only_*/unpaired #374151
- ด้านขวา
  - title bar padding 12,8: `title_var` (Mono bold) แล้ว spacer
  - Previous/Next (`Dlg.TButton` 10,6) และ Open in main window (`DlgAccent` 12,6) gap 8
  - pane: Text Mono 9 ไม่มีขอบ, line-height 22 (spacing1+spacing3), padx 8, pady 4

### 12.7 FilterConfigDialog (D3)
- ขนาดเริ่ม 960x680×s, minsize คงเดิม, พื้น #FFF
- head: ขอบล่าง #E1E4E8, padding 22,16, title `FONT_DIALOG_TITLE` และคำอธิบายสี #4B5563 ห่าง 2
- list
  - padding 22,16: "Current filters" Semibold ห่างตาราง 8
  - กรอบตาราง 8/#FFF/#E1E4E8
  - Heading #F3F4F6 ขอบล่าง #D1D5DB, padding 10,7, Semibold 9, สี #374151
  - `rowheight = linespace + 14 + 1`, select #EAF1FF
  - คอลัมน์ 16/24/18/26/16%
- edit panel
  - margin 0,22, ภาพ 8/#FAFBFC/#E1E4E8, padding 16, gap 14
  - แถว Filter type: label กว้าง 120 สี #374151 radio ห่างกัน 18
  - grid 3 คอลัมน์ gap 14: label อยู่บน field ห่าง 4 (Entry 9,7 Mono 9; Combobox 8,6)
  - ปุ่ม gap 8 padding 14,7
    - add: Dlg
    - update: DlgOutline (#1D4ED8)
    - delete: DlgDanger (ขอบ #E7A39C ข้อความ #B42318)
    - disabled: ขอบ #D1D5DB ข้อความ #6B7280
- footer: ขอบบน #E1E4E8, padding 22,14
  - Cancel 16,8
  - Save (DlgAccent 18,8)
- method ทั้งหมดของ T10 ไม่แก้

### 12.8 Statistics tab (D1)
- ปัจจุบันเป็น GUI method `_show_char_statistics` ที่คำนวณแล้วแสดงด้วย messagebox
- แยกโค้ดคำนวณทั้งก้อนแบบไม่แก้ไปไว้ใน `_char_statistics_text() -> str | None`
- แท็บ 6 ชื่อ "Statistics": `self.stats_text` (Text height 5, `FONT_UI`, disabled)
- เติมเฉพาะตอนเปิดแท็บ (lazy) ผ่าน `<<NotebookTabChanged>>` และ cache ด้วย `self._stats_for is self.result`
  - ห้ามคำนวณตอน render เพราะ SequenceMatcher อาจทำงานถึง 50k ครั้งบน main thread
- `_render_results` และ `_clear_results` ต้องล้างข้อความ
- ปุ่ม Statistics ยังเรียก `_show_char_statistics`
  - ไม่มีผล: messagebox เดิม
  - มีผล: `notebook.select(stats_frame)`

### 12.9 ทำใน Tk ให้ตรงไม่ได้ (แจ้งผู้ใช้)
| mockup | ที่ทำได้ใกล้สุด |
|---|---|
| ฟอนต์ 12.5 / 11 / 15px | 9 / 8 / 11 pt |
| letter-spacing .06em | ไม่มี |
| คอลัมน์ mono ใน Treeview | ทุกคอลัมน์เป็น Segoe UI 9 (Treeview ตั้งฟอนต์ต่อคอลัมน์ไม่ได้) |
| เส้นแถวในตาราง | ไม่มีเส้น (เพิ่มความสูงแถว 1px แทน) |
| checkbox/radio native ของ Edge | ใช้ image indicator ที่วัดจาก PNG |
| "→" สี #4B5563 ใน collapsed bar | ทั้งบรรทัดเป็น #1F2328 เพราะ label เดียวมีสีเดียว |
| gap 8 ระหว่าง "▸" กับ "Options" | 1 space |
| text rendering DirectWrite / text-overflow ellipsis | GDI / ตัดข้อความเฉย ๆ |
| ไม่มี scrollbar ใน mockup | scrollbar แบบแบน |

### 12.10 รอผู้ใช้ตัดสิน (ระหว่างนี้ใช้ค่า default)
- **C1 radius ของ dialog**: default ใช้ 6/8 ตาม mockup ของ dialog นั้น ๆ ทางเลือกคือใช้ 3px ทั้งแอป
- **C2 ข้อความ UI ที่ต่างจากที่ AC/test ล็อกไว้**: default ใช้ข้อความ mockup แล้วแก้ AC-5, AC-10, AC-24 และ test ตาม
  - label ช่อง path: `Original file (old)`, `New file`, `Original folder (old)`, `New folder`, `Folder`
  - `Browse…`
  - แท็บ: `Unified diff`, `Side by side`, `Character changes`, `Statistics`
  - Options: `Show changed columns`, `Enable sorting`, `Enable filtering`, `Context lines`, `Delimiter`, `Column no.`, `Configure filters…`, `Same for both`, `Separate per file`
  - Sort by เป็น Combobox แบบ readonly
  - รายการ rule แสดงด้วย Mono 9
  - toggle `▸ Options` + badge
  - Folder: `Folder comparison results`, `↑ Previous`, `Next ↓`
  - Filter: `Configure filters`, `Lines that do not match are removed before the comparison runs.`, `Current filters`, `Edit selected filter`, `Filter type`, `Condition`, `Case sensitive`, `Add as new`, `Update`, `Delete`, `Save & close`
  - label ตามชนิด: column `Column no. or regex`/`Value`, line_contains `Column / pattern (not used)`/`Value`, regex `Regex pattern`/`Value (not used)`
  - Delimiter: mockup เป็น `<select>` แบบ ", comma" แต่ Inventory C ต้องพิมพ์เองได้ จึงคง combobox ค่าดิบไว้
- **C3**: HTML ใส่ 600 ให้ตัวเลขใน stats bar แต่ brief บอก non-bold. Default: 600
- **C4**: encoding ใน collapsed bar ตาม HTML เป็น muted แต่ spec P8 และ test_auto_collapse:81-82, 115-116 ล็อกสีเขียว/เหลือง. Default: HTML
- **C5**: checkbox/radio วัดจาก PNG
- **C6**: HTML ไม่ได้กำหนด state. Default:
  - Accent hover/pressed #1E3A8A
  - ปุ่มรอง hover เหมือนปกติ
  - Entry focus ขอบ #1D4ED8
  - Treeview selected #1D4ED8 ข้อความ #FFF
- **C7**: SideBySide.dc.html ไม่ใช่แบบ B และ gutter ต้องแก้ code ที่ห้ามแตะ. Default: ไม่ใช้ไฟล์นี้
- **C8**: ข้อความ "100%" ข้าง progress. Default: เพิ่ม
