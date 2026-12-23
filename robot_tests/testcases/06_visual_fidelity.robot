*** Settings ***
Documentation     T19 (AC-69, AC-70): หน้าตาของโปรแกรมต้องตรงแบบ (design §12) ตรวจจาก pixel จริงของ screenshot
...               ทุกบรรทัด "ตรวจ" คือ 1 ข้อใน checklist ของ T19 ถ้า FAIL = ไม่ตรงแบบ (ส่งกลับ developer)
...               รันแบบกำหนดโฟลเดอร์ mockup: robot -v MOCKUP_DIR:<path to tc/shots> robot_tests/testcases/06_visual_fidelity.robot
...               ภาพคู่ mockup/แอป (png + html) อยู่ที่ results/visual/
Library           ../TextCompareLibrary.py
Test Setup        เปิดโปรแกรม
Test Teardown     ปิดโปรแกรม

*** Variables ***
${MOCKUP_DIR}     ${EMPTY}

*** Keywords ***
ตรวจ
    [Arguments]    ${keyword}    @{args}
    Run Keyword And Continue On Failure    ${keyword}    @{args}

เปิดจอ
    [Arguments]    ${screen}
    Run Keyword If    '${MOCKUP_DIR}' != ''    ตั้งโฟลเดอร์ mockup    ${MOCKUP_DIR}
    เปิดจอเพื่อตรวจภาพ    ${screen}

*** Test Cases ***
Start: ภาพรวมตรงกับ mockup B-Start
    เปิดจอ    start
    ตรวจ    ภาพรวมต้องตรงกับ mockup    0.08

Start: window และ header
    เปิดจอ    start
    ตรวจ    พื้นที่จุด    10    200    \#F4F5F7
    ตรวจ    พื้นของ widget ต้องเป็นสี    header_bar    \#FFFFFF
    ตรวจ    ขอบของ widget ต้องเป็นสี    header_bar    b    \#D9DDE3
    ตรวจ    widget ต้องมีฟอนต์    _title_label    Segoe UI Semibold    11    normal
    ตรวจ    ระยะของ widget จากขอบของ widget ต้องเป็น    _title_label    header_bar    l    20

Start: segmented control
    เปิดจอ    start
    ตรวจ    widget สองตัวต้องติดกัน    mode_frame.\#0    mode_frame.\#1
    ตรวจ    widget สองตัวต้องติดกัน    mode_frame.\#1    mode_frame.\#2
    ตรวจ    พื้นของ widget ต้องเป็นสี    mode_frame.\#0    \#1D4ED8
    ตรวจ    ข้อความของ widget ต้องเป็นสี    mode_frame.\#0    \#FFFFFF    \#1D4ED8
    ตรวจ    พื้นของ widget ต้องเป็นสี    mode_frame.\#1    \#FFFFFF
    ตรวจ    พื้นของ widget ต้องเป็นสี    mode_frame.\#2    \#FFFFFF
    ตรวจ    ขอบของ widget ต้องเป็นสี    mode_frame.\#1    t    \#B8BEC7
    ตรวจ    ขอบของ widget ต้องเป็นสี    mode_frame.\#2    b    \#B8BEC7
    ตรวจ    มุมของ widget ต้องโค้ง    mode_frame.\#0    tl    \#1D4ED8
    ตรวจ    มุมของ widget ต้องโค้ง    mode_frame.\#0    bl    \#1D4ED8
    ตรวจ    มุมของ widget ต้องเป็นมุมฉาก    mode_frame.\#0    tr    \#1D4ED8
    ตรวจ    มุมของ widget ต้องเป็นมุมฉาก    mode_frame.\#1    br    \#B8BEC7
    ตรวจ    มุมของ widget ต้องโค้ง    mode_frame.\#2    tr    \#B8BEC7
    ตรวจ    มุมของ widget ต้องโค้ง    mode_frame.\#2    br    \#B8BEC7
    ตรวจ    ขนาด widget ต้องเป็น    mode_frame.\#0    *    34    4

Start: card และช่องกรอก
    เปิดจอ    start
    ตรวจ    ความกว้าง widget ต้องไม่เกิน    input_card    880
    ตรวจ    widget ต้องอยู่กลางหน้าต่าง    input_card
    ตรวจ    ระยะแนวตั้งใต้ widget ต้องเป็น    header_bar    input_card    40
    ตรวจ    พื้นของ widget ต้องเป็นสี    input_card    \#FFFFFF
    ตรวจ    ขอบของ widget ต้องเป็นสี    input_card    l    \#D9DDE3
    ตรวจ    ขอบของ widget ต้องเป็นสี    input_card    t    \#D9DDE3
    ตรวจ    มุมของ widget ต้องโค้ง    input_card    tl    \#D9DDE3
    ตรวจ    มุมของ widget ต้องโค้ง    input_card    br    \#D9DDE3
    ตรวจ    มุมของ widget ต้องเป็นสีพื้นหลังของ parent    input_card    tl    \#F4F5F7
    ตรวจ    มุมของ widget ต้องเป็นสีพื้นหลังของ parent    input_card    tr    \#F4F5F7
    ตรวจ    มุมของ widget ต้องเป็นสีพื้นหลังของ parent    input_card    bl    \#F4F5F7
    ตรวจ    มุมของ widget ต้องเป็นสีพื้นหลังของ parent    input_card    br    \#F4F5F7
    ตรวจ    ระยะของ widget จากขอบของ widget ต้องเป็น    _paths_frame    input_card    l    24
    ตรวจ    ระยะของ widget จากขอบของ widget ต้องเป็น    _paths_frame    input_card    t    24
    ตรวจ    widget ต้องมีฟอนต์    old_label    Segoe UI Semibold    10    normal
    ตรวจ    ข้อความของ widget ต้องเป็นสี    _old_suffix    \#4B5563    \#FFFFFF
    ตรวจ    widget ต้องมีฟอนต์    _old_entry    Consolas    10    normal
    ตรวจ    ขอบของ widget ต้องเป็นสี    _old_entry    l    \#B8BEC7
    ตรวจ    ขอบของ widget ต้องเป็นสี    _old_entry    t    \#B8BEC7
    ตรวจ    มุมของ widget ต้องโค้ง    _old_entry    tl    \#B8BEC7
    ตรวจ    มุมของ widget ต้องโค้ง    _new_entry    br    \#B8BEC7
    ตรวจ    widget ต้องแสดงอยู่    _new_placeholder
    ตรวจ    ตัวแปรต้องเป็น    new_file_path    ${EMPTY}
    ตรวจ    ข้อความของ widget ต้องเป็นสี    _new_placeholder    \#4B5563    \#FFFFFF
    ตรวจ    ขอบของ widget ต้องเป็นสี    _old_browse    l    \#B8BEC7
    ตรวจ    พื้นของ widget ต้องเป็นสี    _old_browse    \#FFFFFF
    ตรวจ    มุมของ widget ต้องโค้ง    _old_browse    tr    \#B8BEC7
    ตรวจ    ขนาด widget ต้องเป็น    _old_browse    *    36    4

Start: แถว Options, Compare และ hint
    เปิดจอ    start
    ตรวจ    ขอบของ widget ต้องเป็นสี    options_bar    t    \#E5E7EB
    ตรวจ    ระยะของ widget จากขอบของ widget ต้องเป็น    options_toggle_btn    options_bar    t    16    3
    ตรวจ    พื้นของ widget ต้องเป็นสี    options_toggle_btn    \#FFFFFF
    ตรวจ    ขอบของ widget ต้องเป็นสี    options_toggle_btn    l    \#B8BEC7
    ตรวจ    มุมของ widget ต้องโค้ง    options_toggle_btn    tl    \#B8BEC7
    ตรวจ    widget ต้องแสดงอยู่    options_badge
    ตรวจ    พื้นของ widget ต้องเป็นสี    options_badge    \#DBEAFE    3    2
    ตรวจ    ข้อความของ widget ต้องเป็นสี    options_badge    \#1E3A8A    \#DBEAFE
    ตรวจ    มุมของ widget ต้องโค้ง    options_badge    tl    \#DBEAFE
    ตรวจ    widget ต้องมีฟอนต์    options_badge    Segoe UI    9    normal
    ตรวจ    widget ต้องมีฟอนต์    options_summary_label    Segoe UI    9    normal
    ตรวจ    ข้อความของ widget ต้องเป็นสี    options_summary_label    \#374151    \#F4F5F7
    ตรวจ    พื้นของ widget ต้องเป็นสี    compare_btn    \#93A8D8
    ตรวจ    ข้อความของ widget ต้องเป็นสี    compare_btn    \#FFFFFF    \#93A8D8
    ตรวจ    ความสูง widget ต้องไม่น้อยกว่า    compare_btn    40
    ตรวจ    ขนาด widget ต้องเป็น    compare_btn    *    40    3
    ตรวจ    มุมของ widget ต้องโค้ง    compare_btn    tl    \#93A8D8
    ตรวจ    widget ต้องมีฟอนต์    compare_hint_label    Segoe UI    9    normal
    ตรวจ    ข้อความของ widget ต้องเป็นสี    compare_hint_label    \#4B5563    \#FFFFFF
    ตรวจ    ระยะของ widget จากขอบของ widget ต้องเป็น    compare_hint_label    input_card    r    24    3

Start: placeholder และ status bar
    เปิดจอ    start
    ตรวจ    เส้นประของ widget ต้องเป็นสี    results_placeholder    \#C3C8D0
    ตรวจ    ระยะแนวตั้งใต้ widget ต้องเป็น    input_card    results_placeholder    20
    ตรวจ    ข้อความของ widget ต้องเป็นสี    results_placeholder    \#4B5563    \#F4F5F7
    ตรวจ    ขอบของ widget ต้องเป็นสี    _status_frame    t    \#D9DDE3
    ตรวจ    พื้นของ widget ต้องเป็นสี    _status_frame    \#FFFFFF
    ตรวจ    widget ต้องมีฟอนต์    _status_label    Segoe UI    9    normal
    ตรวจ    ข้อความของ widget ต้องเป็นสี    _status_label    \#374151    \#FFFFFF
    ตรวจ    ตัวแปรต้องเป็น    status_var    Ready
    ตรวจ    widget ต้องไม่แสดง    cancel_btn
    ตรวจ    widget ต้องไม่แสดง    progress_bar
    ตรวจ    ระยะของ widget จากขอบของ widget ต้องเป็น    _status_label    _status_frame    l    20

StartOptions: ภาพรวมตรงกับ mockup B-StartOptions
    เปิดจอ    options
    ตรวจ    ภาพรวมต้องตรงกับ mockup    0.08

StartOptions: card ช่องไฟล์ และ toggle
    เปิดจอ    options
    ตรวจ    ความกว้าง widget ต้องไม่เกิน    input_card    1092
    ตรวจ    widget ต้องอยู่กลางหน้าต่าง    input_card
    ตรวจ    มุมของ widget ต้องเป็นสีพื้นหลังของ parent    input_card    tl    \#F4F5F7
    ตรวจ    มุมของ widget ต้องเป็นสีพื้นหลังของ parent    input_card    tr    \#F4F5F7
    ตรวจ    มุมของ widget ต้องเป็นสีพื้นหลังของ parent    input_card    bl    \#F4F5F7
    ตรวจ    มุมของ widget ต้องเป็นสีพื้นหลังของ parent    input_card    br    \#F4F5F7
    ตรวจ    ระยะของ widget จากขอบของ widget ต้องเป็น    _paths_frame    input_card    l    24
    ตรวจ    ระยะของ widget จากขอบของ widget ต้องเป็น    _paths_frame    input_card    t    22
    ตรวจ    widget ต้องอยู่ในแถวเดียวกัน    _old_row    _new_row
    ตรวจ    widget สองตัวต้องกว้างเท่ากัน    _old_row    _new_row
    ตรวจ    ระยะแนวนอนระหว่าง widget ต้องเป็น    _old_row    _new_row    16
    ตรวจ    widget ต้องมีฟอนต์    _old_entry    Consolas    9    normal
    ตรวจ    พื้นของ widget ต้องเป็นสี    options_toggle_btn    \#EEF3FF
    ตรวจ    ขอบของ widget ต้องเป็นสี    options_toggle_btn    l    \#1D4ED8
    ตรวจ    ขอบของ widget ต้องเป็นสี    options_toggle_btn    t    \#1D4ED8
    ตรวจ    ข้อความของ widget ต้องเป็นสี    options_toggle_btn    \#1E3A8A    \#EEF3FF
    ตรวจ    มุมของ widget ต้องโค้ง    options_toggle_btn    tl    \#1D4ED8
    ตรวจ    widget ต้องไม่แสดง    options_summary_label
    ตรวจ    พื้นของ widget ต้องเป็นสี    compare_btn    \#1D4ED8
    ตรวจ    ข้อความของ widget ต้องเป็นสี    compare_btn    \#FFFFFF    \#1D4ED8
    ตรวจ    ขนาด widget ต้องเป็น    compare_btn    *    38    3
    ตรวจ    มุมของ widget ต้องโค้ง    compare_btn    tl    \#1D4ED8

StartOptions: เรียก apply_app_style ซ้ำแล้วปุ่ม Compare ยังเป็นสี Accent
    เปิดจอ    options
    ตรวจ    พื้นของ widget ต้องเป็นสี    compare_btn    \#1D4ED8
    เรียก apply_app_style ซ้ำแล้วถ่ายภาพใหม่
    ตรวจ    พื้นของ widget ต้องเป็นสี    compare_btn    \#1D4ED8
    ตรวจ    ข้อความของ widget ต้องเป็นสี    compare_btn    \#FFFFFF    \#1D4ED8
    ตรวจ    มุมของ widget ต้องโค้ง    compare_btn    tl    \#1D4ED8
    ตรวจ    พื้นของ widget ต้องเป็นสี    options_toggle_btn    \#EEF3FF
    ตรวจ    มุมของ widget ต้องเป็นสีพื้นหลังของ parent    input_card    tl    \#F4F5F7
    ตรวจ    พื้นของ widget ต้องเป็นสี    mode_frame.\#0    \#1D4ED8

StartOptions: options panel
    เปิดจอ    options
    ตรวจ    ขอบของ widget ต้องเป็นสี    options_panel    l    \#E5E7EB
    ตรวจ    ขอบของ widget ต้องเป็นสี    options_panel    t    \#E5E7EB
    ตรวจ    มุมของ widget ต้องโค้ง    options_panel    tl    \#E5E7EB
    ตรวจ    มุมของ widget ต้องเป็นสีพื้นหลังของ parent    options_panel    tl    \#FFFFFF
    ตรวจ    มุมของ widget ต้องเป็นสีพื้นหลังของ parent    options_panel    tr    \#FFFFFF
    ตรวจ    มุมของ widget ต้องเป็นสีพื้นหลังของ parent    options_panel    bl    \#FFFFFF
    ตรวจ    มุมของ widget ต้องเป็นสีพื้นหลังของ parent    options_panel    br    \#FFFFFF
    ตรวจ    คอลัมน์ของ options_panel ต้องกว้างเท่ากัน
    ตรวจ    ขอบของ widget ต้องเป็นสี    grid:options_panel:0    r    \#E5E7EB
    ตรวจ    ขอบของ widget ต้องเป็นสี    grid:options_panel:1    r    \#E5E7EB
    ตรวจ    ระยะของ widget จากขอบของ widget ต้องเป็น    text:options_panel:COMPARE    grid:options_panel:0    l    16    3
    ตรวจ    ระยะของ widget จากขอบของ widget ต้องเป็น    text:options_panel:COMPARE    grid:options_panel:0    t    14    3
    ตรวจ    widget ต้องมีฟอนต์    text:options_panel:COMPARE    Segoe UI    8    bold
    ตรวจ    ข้อความของ widget ต้องเป็นสี    text:options_panel:COMPARE    \#4B5563    \#FFFFFF
    ตรวจ    ข้อความของ widget ต้องเป็นสี    text:options_panel:SORT BEFORE COMPARE    \#4B5563    \#FFFFFF
    ตรวจ    ขอบของ widget ต้องเป็นสี    style:options_panel:OptBottom.TFrame    t    \#E5E7EB
    ตรวจ    ขอบของ widget ต้องเป็นสี    cls:options_panel:TCombobox:disabled    l    \#D1D5DB
    ตรวจ    มุมของ widget ต้องโค้ง    cls:options_panel:TCombobox:disabled    tl    \#D1D5DB
    ตรวจ    style ของ widget ต้องกำหนดค่า    TCombobox    foreground    \#6B7280    disabled
    ตรวจ    ขอบของ widget ต้องเป็นสี    cls:options_panel:TSpinbox    l    \#B8BEC7
    ตรวจ    ขนาด widget ต้องเป็น    cls:options_panel:TSpinbox    *    28    5
    ตรวจ    พื้นของ widget ต้องเป็นสี    options_panel    \#FFFFFF    3    10

Results: ภาพรวมตรงกับ mockup B-Results
    เปิดจอ    results
    ตรวจ    ภาพรวมต้องตรงกับ mockup    0.08

Results: collapsed header
    เปิดจอ    results
    ตรวจ    พื้นของ widget ต้องเป็นสี    header_bar    \#FFFFFF
    ตรวจ    ขอบของ widget ต้องเป็นสี    header_bar    b    \#D9DDE3
    ตรวจ    ข้อความของ widget ต้องเป็นสี    text:collapsed_bar:|    \#B8BEC7    \#FFFFFF
    ตรวจ    widget ต้องมีฟอนต์    _bar_files_label    Consolas    9    normal
    ตรวจ    widget ต้องมีฟอนต์    bar_enc_label    Segoe UI    9    normal
    ตรวจ    ข้อความของ widget ต้องเป็นสี    bar_enc_label    \#4B5563    \#FFFFFF
    ตรวจ    พื้นของ widget ต้องเป็นสี    bar_enc_label    \#FFFFFF
    ตรวจ    ข้อความของ widget ต้องเป็นสี    var:collapsed_bar:bar_options_var    \#4B5563    \#FFFFFF
    ตรวจ    ขอบของ widget ต้องเป็นสี    change_btn    l    \#B8BEC7
    ตรวจ    มุมของ widget ต้องโค้ง    change_btn    tl    \#B8BEC7
    ตรวจ    ขนาด widget ต้องเป็น    change_btn    *    32    4
    ตรวจ    พื้นของ widget ต้องเป็นสี    compare_again_btn    \#1D4ED8
    ตรวจ    ข้อความของ widget ต้องเป็นสี    compare_again_btn    \#FFFFFF    \#1D4ED8
    ตรวจ    มุมของ widget ต้องโค้ง    compare_again_btn    tl    \#1D4ED8
    ตรวจ    ขนาด widget ต้องเป็น    compare_again_btn    *    32    4

Results: stats bar
    เปิดจอ    results
    ตรวจ    พื้นของ widget ต้องเป็นสี    results_bar    \#FFFFFF
    ตรวจ    ขอบของ widget ต้องเป็นสี    results_bar    b    \#D9DDE3
    ตรวจ    widget ต้องมีฟอนต์    var:results_bar:res_total_var    Segoe UI Semibold    10    normal
    ตรวจ    widget ต้องมีฟอนต์    var:results_bar:res_changed_var    Segoe UI Semibold    10    normal
    ตรวจ    ข้อความของ widget ต้องเป็นสี    var:results_bar:res_changed_var    \#92400E    \#FFFFFF
    ตรวจ    ข้อความของ widget ต้องเป็นสี    var:results_bar:res_removed_var    \#B42318    \#FFFFFF
    ตรวจ    ข้อความของ widget ต้องเป็นสี    var:results_bar:res_added_var    \#166534    \#FFFFFF
    ตรวจ    widget ต้องมีฟอนต์    var:results_bar:res_time_var    Segoe UI    9    normal
    ตรวจ    ข้อความของ widget ต้องเป็นสี    var:results_bar:res_time_var    \#4B5563    \#FFFFFF
    ตรวจ    style ของ widget ต้องกำหนดค่า    Warn.TLabel    foreground    \#9A3412
    ตรวจ    ขอบของ widget ต้องเป็นสี    text:results_bar:Clear Results    l    \#B8BEC7
    ตรวจ    ขอบของ widget ต้องเป็นสี    text:results_bar:Folder Results    l    \#D1D5DB
    ตรวจ    ขนาด widget ต้องเป็น    text:results_bar:Clear Results    *    32    4
    ตรวจ    ขอบของ widget ต้องเป็นสี    export_btn    l    \#1D4ED8
    ตรวจ    ข้อความของ widget ต้องเป็นสี    export_btn    \#1D4ED8    \#FFFFFF

Results: tabs
    เปิดจอ    results
    ตรวจ    จำนวนแท็บต้องเป็น    6    Summary    Differences    Unified diff    Side by side    Character changes    Statistics
    ตรวจ    พื้นของแท็บต้องเป็นสี    0    \#E9ECF0
    ตรวจ    พื้นของแท็บต้องเป็นสี    2    \#E9ECF0
    ตรวจ    พื้นของแท็บต้องเป็นสี    1    \#FFFFFF
    ตรวจ    ขอบบนของแท็บต้องเป็นสี    0    \#C3C8D0
    ตรวจ    ขอบบนของแท็บต้องเป็นสี    1    \#C3C8D0
    ตรวจ    มุมบนของแท็บต้องโค้ง    0    \#C3C8D0
    ตรวจ    ขนาดแท็บต้องเป็น    0    33    3
    ตรวจ    ขนาดแท็บต้องเป็น    1    35    3
    ตรวจ    ช่องว่างระหว่างแท็บต้องเป็น    2
    ตรวจ    พื้นที่จุด    20    400    \#C3C8D0

Results: toolbar และตาราง Differences
    เปิดจอ    results
    ตรวจ    ขอบของ widget ต้องเป็นสี    export_tab_btn    l    \#1D4ED8
    ตรวจ    ข้อความของ widget ต้องเป็นสี    export_tab_btn    \#1D4ED8    \#FFFFFF
    ตรวจ    ข้อความของ widget ต้องเป็นสี    var:notebook:diff_count_var    \#374151    \#FFFFFF
    ตรวจ    widget ต้องมีฟอนต์    var:notebook:diff_count_var    Segoe UI    9    normal
    ตรวจ    ขอบของ widget ต้องเป็นสี    export_tab_btn.master    b    \#E5E7EB
    ตรวจ    หัวตารางต้องมีสีพื้น    \#EEF0F3
    ตรวจ    เส้นล่างหัวตารางต้องเป็นสี    \#C3C8D0
    ตรวจ    เส้นขวาหัวคอลัมน์ต้องเป็นสี    \#D9DDE3
    ตรวจ    หัวคอลัมน์ต้อง anchor ซ้าย
    ตรวจ    หัวคอลัมน์ต้องชิดซ้าย    \#2
    ตรวจ    ฟอนต์ของ style ต้องเป็น    Treeview.Heading    Segoe UI Semibold    9    normal
    ตรวจ    widget ต้องมีฟอนต์    diff_tree    Segoe UI    9    normal
    ตรวจ    สีของ tag ในตารางต้องเป็น    diff_tree    Changed    background    \#FEF6E4
    ตรวจ    สีของ tag ในตารางต้องเป็น    diff_tree    Removed    background    \#FCE8E8
    ตรวจ    สีของ tag ในตารางต้องเป็น    diff_tree    Added    background    \#E6F6EA
    ตรวจ    สีของ tag ในตารางต้องเป็น    diff_tree    Changed    foreground    \#1F2328
    ตรวจ    สีพื้นแถวตารางต้องเป็น    Changed    \#FEF6E4
    ตรวจ    สีพื้นแถวตารางต้องเป็น    Removed    \#FCE8E8
    ตรวจ    สีพื้นแถวตารางต้องเป็น    Added    \#E6F6EA
    ตรวจ    ความสูงแถวตารางต้องเป็น    diff_tree    27    2
    ตรวจ    ความกว้างคอลัมน์ตารางต้องเป็นสัดส่วน    5    8    7    7    16    15    15    27

Results: status bar หลังรัน
    เปิดจอ    results
    ตรวจ    ขอบของ widget ต้องเป็นสี    _status_frame    t    \#D9DDE3
    ตรวจ    สถานะ progress ต้องเป็น    180    6    \#1D4ED8
    ตรวจ    ข้อความของ widget ต้องเป็นสี    _progress_pct_label    \#374151    \#FFFFFF
    ตรวจ    widget ต้องแสดงอยู่    progress_bar
    ตรวจ    widget ต้องไม่แสดง    cancel_btn
    ตรวจ    ระยะของ widget จากขอบของ widget ต้องเป็น    _status_label    _status_frame    l    20

Folder: ภาพรวมตรงกับ mockup Folder
    เปิดจอ    folder
    ตรวจ    ภาพรวมต้องตรงกับ mockup    0.10

Folder: head และไม่มี chips
    เปิดจอ    folder
    ตรวจ    พื้นที่จุด    8    500    \#F4F5F7
    ตรวจ    พื้นของ widget ต้องเป็นสี    style:top:DlgHead.TFrame    \#FFFFFF
    ตรวจ    ขอบของ widget ต้องเป็นสี    style:top:DlgHead.TFrame    b    \#E1E4E8
    ตรวจ    widget ต้องมีฟอนต์    text:top:Folder comparison results    Segoe UI Semibold    11    normal
    ตรวจ    widget ต้องมีฟอนต์    has:top:exports    Consolas    9    normal
    ตรวจ    ข้อความของ widget ต้องเป็นสี    has:top:exports    \#4B5563    \#FFFFFF
    ตรวจ    ข้อความของ widget ต้องเป็นสี    has:top:pairs compared    \#374151    \#FFFFFF
    ตรวจ    widget ต้องไม่มีอยู่    text:top:Status:
    ตรวจ    widget ต้องไม่มีอยู่    has:top:different
    ตรวจ    widget ต้องไม่มีอยู่    has:top:identical
    ตรวจ    widget ต้องไม่มีอยู่    has:top:1 error
    ตรวจ    widget ต้องไม่มีอยู่    has:top:only in original
    ตรวจ    widget ต้องไม่มีอยู่    has:top:only in new

Folder: sections รายการไฟล์
    เปิดจอ    folder
    ตรวจ    ขอบของ widget ต้องเป็นสี    pane:_body:0    l    \#E1E4E8
    ตรวจ    ขอบของ widget ต้องเป็นสี    pane:_body:0    t    \#E1E4E8
    ตรวจ    มุมของ widget ต้องโค้ง    pane:_body:0    tl    \#E1E4E8    8
    ตรวจ    มุมของ widget ต้องโค้ง    pane:_body:0    bl    \#E1E4E8    8
    ตรวจ    มุมของ widget ต้องโค้ง    pane:_body:1    tr    \#E1E4E8    8
    ตรวจ    พื้นของ widget ต้องเป็นสี    pane:_body:0    \#FFFFFF    10
    ตรวจ    ขนาด widget ต้องเป็น    pane:_body:0    422    *    5
    ตรวจ    widget ต้องมีฟอนต์    text:top:Files    Segoe UI Semibold    10    normal
    ตรวจ    ข้อความของ widget ต้องเป็นสี    has:top:(    \#4B5563    \#FFFFFF
    ตรวจ    ฟอนต์ของ style ต้องเป็น    Dlg.Treeview.Heading    Segoe UI Semibold    9    normal
    ตรวจ    หัวตารางต้องมีสีพื้น    \#F3F4F6    3    file_tree
    ตรวจ    เส้นล่างหัวตารางต้องเป็นสี    \#D1D5DB    3    file_tree
    ตรวจ    หัวคอลัมน์ต้อง anchor ซ้าย    file_tree
    ตรวจ    หัวคอลัมน์ต้องชิดซ้าย    \#1    14    file_tree    \#F3F4F6
    ตรวจ    สีพื้นแถวที่ n ของตารางต้องเป็น    file_tree    0    \#EAF1FF
    ตรวจ    สีพื้นแถวที่ n ของตารางต้องเป็น    file_tree    1    \#FFFFFF
    ตรวจ    widget ต้องมีฟอนต์    file_tree    Segoe UI    9    normal
    ตรวจ    สีของ tag ในตารางต้องเป็น    file_tree    diff    foreground    \#92400E
    ตรวจ    สีของ tag ในตารางต้องเป็น    file_tree    same    foreground    \#166534
    ตรวจ    สีของ tag ในตารางต้องเป็น    file_tree    error    foreground    \#B42318
    ตรวจ    สีของ tag ในตารางต้องเป็น    file_tree    only_old    foreground    \#374151
    ตรวจ    สีของ tag ในตารางต้องเป็น    file_tree    only_new    foreground    \#374151
    ตรวจ    ค่าในตารางต้องเป็น    file_tree    0    Status    \u2260 Different

Folder: ส่วน preview ด้านขวา
    เปิดจอ    folder
    ตรวจ    ขอบของ widget ต้องเป็นสี    pane:_body:1    l    \#E1E4E8
    ตรวจ    มุมของ widget ต้องโค้ง    pane:_body:1    tl    \#E1E4E8    8
    ตรวจ    widget ต้องมีฟอนต์    has:top:loan_balance.csv    Consolas    10    bold
    ตรวจ    ข้อความของ widget ต้องเป็นสี    has:top:changed    \#4B5563    \#FFFFFF
    ตรวจ    ขอบของ widget ต้องเป็นสี    text:top:\u2191 Previous    l    \#C9CED6
    ตรวจ    มุมของ widget ต้องโค้ง    text:top:\u2191 Previous    tl    \#C9CED6    6
    ตรวจ    ขอบของ widget ต้องเป็นสี    text:top:Next \u2193    l    \#C9CED6
    ตรวจ    พื้นของ widget ต้องเป็นสี    text:top:Open in main window    \#1D4ED8
    ตรวจ    ข้อความของ widget ต้องเป็นสี    text:top:Open in main window    \#FFFFFF    \#1D4ED8
    ตรวจ    มุมของ widget ต้องโค้ง    text:top:Open in main window    tl    \#1D4ED8    6
    ตรวจ    ระยะแนวนอนระหว่าง widget ต้องเป็น    text:top:\u2191 Previous    text:top:Next \u2193    8
    ตรวจ    พื้นที่ใน widget ที่สัดส่วน    left_gutter    0.5    0.97    \#F6F7F9
    ตรวจ    พื้นที่ใน widget ที่สัดส่วน    right_gutter    0.5    0.97    \#F6F7F9
    ตรวจ    ขอบของ widget ต้องเป็นสี    right_frame    l    \#E1E4E8    3    -1
    ตรวจ    widget ต้องแสดงอยู่    left_gutter
    ตรวจ    widget ต้องมีฟอนต์    left_text    Consolas    9    normal
    ตรวจ    สีของ tag ในตารางต้องเป็น    left_text    removed_line    background    \#FDECEC
    ตรวจ    สีของ tag ในตารางต้องเป็น    right_text    added_line    background    \#E7F5EC
    ตรวจ    สีของ tag ในตารางต้องเป็น    left_text    changed_line    background    \#FFF7E8
    ตรวจ    สีของ tag ในตารางต้องเป็น    left_gutter    changed_line    background    \#FFEFCF
    ตรวจ    สีของ tag ในตารางต้องเป็น    left_gutter    removed_line    background    \#F9D7D3
    ตรวจ    สีของ tag ในตารางต้องเป็น    right_gutter    added_line    background    \#CDEBD6
    ตรวจ    สีพื้นบรรทัดของ Text ที่มี tag ต้องเป็น    left_text    removed_line    \#FDECEC
    ตรวจ    สีพื้นบรรทัดของ Text ที่มี tag ต้องเป็น    right_text    added_line    \#E7F5EC
    ตรวจ    สีพื้นบรรทัดของ Text ที่มี tag ต้องเป็น    left_text    changed_line    \#FFF7E8
    ตรวจ    สีพื้นบรรทัดของ Text ที่มี tag ต้องเป็น    left_gutter    removed_line    \#F9D7D3

Filters: ภาพรวมตรงกับ mockup Filters
    เปิดจอ    filters
    ตรวจ    ภาพรวมต้องตรงกับ mockup    0.10

Filters: head, ตาราง และ edit panel
    เปิดจอ    filters
    ตรวจ    ขนาด widget ต้องเป็น    dialog    960    680    2
    ตรวจ    พื้นที่จุด    900    600    \#FFFFFF
    ตรวจ    ขอบของ widget ต้องเป็นสี    style:dialog:DlgHead.TFrame    b    \#E1E4E8
    ตรวจ    widget ต้องมีฟอนต์    text:dialog:Configure filters    Segoe UI Semibold    12    normal
    ตรวจ    ข้อความของ widget ต้องเป็นสี    has:dialog:Lines that do not match    \#4B5563    \#FFFFFF
    ตรวจ    widget ต้องไม่มีอยู่    text:dialog:Match
    ตรวจ    widget ต้องไม่มีอยู่    text:dialog:Match:
    ตรวจ    ขอบของ widget ต้องเป็นสี    filter_tree.master.master    l    \#E1E4E8
    ตรวจ    มุมของ widget ต้องโค้ง    filter_tree.master.master    tl    \#E1E4E8    8
    ตรวจ    มุมของ widget ต้องโค้ง    filter_tree.master.master    br    \#E1E4E8    8
    ตรวจ    หัวตารางต้องมีสีพื้น    \#F3F4F6    3    filter_tree
    ตรวจ    เส้นล่างหัวตารางต้องเป็นสี    \#D1D5DB    3    filter_tree
    ตรวจ    ฟอนต์ของ style ต้องเป็น    Dlg.Treeview.Heading    Segoe UI Semibold    9    normal
    ตรวจ    หัวคอลัมน์ต้อง anchor ซ้าย    filter_tree
    ตรวจ    สีพื้นแถวที่ n ของตารางต้องเป็น    filter_tree    0    \#EAF1FF
    ตรวจ    สีพื้นแถวที่ n ของตารางต้องเป็น    filter_tree    1    \#FFFFFF
    ตรวจ    ความกว้างคอลัมน์ของตารางต้องเป็นสัดส่วน    filter_tree    16    24    18    26    16
    ตรวจ    ค่าในตารางต้องเป็น    filter_tree    0    Type    Column
    ตรวจ    ค่าในตารางต้องเป็น    filter_tree    2    Type    Line contains
    ตรวจ    พื้นของ widget ต้องเป็นสี    text:dialog:Edit selected filter    \#FAFBFC    2    1
    ตรวจ    widget ต้องมีฟอนต์    text:dialog:Edit selected filter    Segoe UI Semibold    10    normal
    ตรวจ    ข้อความของ widget ต้องเป็นสี    text:dialog:Filter type    \#374151    \#FAFBFC
    ตรวจ    ข้อความของ widget ต้องเป็นสี    text:dialog:Condition    \#374151    \#FAFBFC
    ตรวจ    widget ต้องอยู่ในแถวเดียวกัน    text:dialog:Column no. or regex    text:dialog:Condition
    ตรวจ    ขอบของ widget ต้องเป็นสี    cls:dialog:TEntry    l    \#C9CED6
    ตรวจ    มุมของ widget ต้องโค้ง    cls:dialog:TEntry    tl    \#C9CED6    6

Filters: ปุ่มและ footer
    เปิดจอ    filters
    ตรวจ    ขอบของ widget ต้องเป็นสี    add_btn    l    \#C9CED6
    ตรวจ    มุมของ widget ต้องโค้ง    add_btn    tl    \#C9CED6    6
    ตรวจ    ขอบของ widget ต้องเป็นสี    update_btn    l    \#1D4ED8
    ตรวจ    ข้อความของ widget ต้องเป็นสี    update_btn    \#1D4ED8    \#FFFFFF
    ตรวจ    ขอบของ widget ต้องเป็นสี    delete_btn    l    \#E7A39C
    ตรวจ    ข้อความของ widget ต้องเป็นสี    delete_btn    \#B42318    \#FFFFFF
    ตรวจ    ขอบของ widget ต้องเป็นสี    style:dialog:DlgFooter.TFrame    t    \#E1E4E8
    ตรวจ    พื้นของ widget ต้องเป็นสี    text:dialog:Save & close    \#1D4ED8
    ตรวจ    ข้อความของ widget ต้องเป็นสี    text:dialog:Save & close    \#FFFFFF    \#1D4ED8
    ตรวจ    มุมของ widget ต้องโค้ง    text:dialog:Save & close    tl    \#1D4ED8    6
    ตรวจ    ขอบของ widget ต้องเป็นสี    text:dialog:Cancel    l    \#C9CED6
    ตรวจ    ระยะของ widget จากขอบของ widget ต้องเป็น    text:dialog:Save & close    style:dialog:DlgFooter.TFrame    r    22    3

Filters: Update/Delete ถูกปิดจนกว่าจะเลือกแถว
    เปิดจอ    filters
    ตรวจ    widget ต้องอยู่ใน state    update_btn    !disabled
    ตรวจ    widget ต้องอยู่ใน state    delete_btn    !disabled
    เปิดจอ    filters_nosel
    ตรวจ    widget ต้องอยู่ใน state    update_btn    disabled
    ตรวจ    widget ต้องอยู่ใน state    delete_btn    disabled
    ตรวจ    ขอบของ widget ต้องเป็นสี    update_btn    l    \#D1D5DB
    ตรวจ    ขอบของ widget ต้องเป็นสี    delete_btn    l    \#D1D5DB
    ตรวจ    ข้อความของ widget ต้องเป็นสี    update_btn    \#6B7280    \#FFFFFF
    ตรวจ    ข้อความของ widget ต้องเป็นสี    delete_btn    \#6B7280    \#FFFFFF
