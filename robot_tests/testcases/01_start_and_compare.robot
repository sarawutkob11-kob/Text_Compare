*** Settings ***
Documentation     โฟลว์ 1-3: เปิดโปรแกรม, เลือก 2 ไฟล์แล้วเปรียบเทียบ, Change files / Compare again (AC-46, AC-47, AC-48)
Library           ../TextCompareLibrary.py
Test Setup        เปิดโปรแกรม
Test Teardown     ปิดโปรแกรม

*** Test Cases ***
เปิดใหม่ Options ไม่แสดง และ Compare กดไม่ได้
    [Documentation]    โฟลว์ 1 (AC-46)
    ส่วนต้องไม่มองเห็น    options_panel
    ปุ่มต้องกดไม่ได้    compare_btn
    ตัวแปรต้องเป็น    status_var    Ready
    ถ่ายภาพหน้าจอ    เปิดโปรแกรมใหม่

เลือก 2 ไฟล์แล้ว Compare จนเสร็จและแถบยุบ
    [Documentation]    โฟลว์ 2 (AC-47)
    ${old}    ${new}=    สร้างไฟล์ตัวอย่างคู่ที่ต่างกัน
    เลือกไฟล์ Original    ${old}
    เลือกไฟล์ New    ${new}
    ปุ่มต้องกดได้    compare_btn
    ถ่ายภาพหน้าจอ    เลือกไฟล์ครบ 2 ไฟล์
    กด Compare
    รอจนเปรียบเทียบเสร็จ
    ถ่ายภาพหน้าจอ    หลังเปรียบเทียบเสร็จ
    ส่วนต้องไม่มองเห็น    input_card
    ส่วนต้องมองเห็น    collapsed_bar
    แถบยุบต้องแสดงชื่อไฟล์    ${old}    ${new}
    ส่วนต้องมองเห็น    results_bar
    ส่วนต้องมองเห็น    notebook
    จำนวน Options ที่ active ต้องเป็น    0
    แถบสรุปต้องตรงกับไฟล์ตัวอย่าง
    จำนวนแถว Differences ต้องตรงกับไฟล์ตัวอย่าง
    ต้องไม่มี messagebox ชนิด    showerror

Change files and options กางกลับ แล้ว Compare again
    [Documentation]    โฟลว์ 3 (AC-48)
    ${old}    ${new}=    สร้างไฟล์ตัวอย่างคู่ที่ต่างกัน
    เลือกไฟล์ Original    ${old}
    เลือกไฟล์ New    ${new}
    กด Compare
    รอจนเปรียบเทียบเสร็จ
    ส่วนต้องไม่มองเห็น    input_card
    กด Compare again
    รอจนเปรียบเทียบเสร็จ
    ส่วนต้องมองเห็น    collapsed_bar
    แถบสรุปต้องตรงกับไฟล์ตัวอย่าง
    กด Change files & options
    ถ่ายภาพหน้าจอ    หลังกด Change files & options
    ส่วนต้องมองเห็น    input_card
    ส่วนต้องไม่มองเห็น    collapsed_bar
    ตัวแปรต้องเป็น    old_file_path    ${old}
    ตัวแปรต้องเป็น    new_file_path    ${new}
    กด Compare
    รอจนเปรียบเทียบเสร็จ
    ถ่ายภาพหน้าจอ    หลัง Compare อีกครั้ง
    ส่วนต้องไม่มองเห็น    input_card
    ส่วนต้องมองเห็น    collapsed_bar
    แถบสรุปต้องตรงกับไฟล์ตัวอย่าง
    จำนวนแถว Differences ต้องตรงกับไฟล์ตัวอย่าง
