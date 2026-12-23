*** Settings ***
Documentation     โฟลว์ 4 และ 7: เปลี่ยน Options แล้วตัวเลข N/summary เปลี่ยน, Clear Results (AC-49, AC-52)
Library           ../TextCompareLibrary.py
Test Setup        เปิดโปรแกรม
Test Teardown     ปิดโปรแกรม

*** Test Cases ***
ตั้ง Ignore whitespace ตอนยุบแล้ว N เปลี่ยน และตั้งคืนแล้วกลับเดิม
    [Documentation]    โฟลว์ 4 ตอนยุบ (AC-49)
    ${old}    ${new}=    สร้างไฟล์ตัวอย่างคู่ที่ต่างกัน
    เลือกไฟล์ Original    ${old}
    เลือกไฟล์ New    ${new}
    กด Compare
    รอจนเปรียบเทียบเสร็จ
    จำนวน Options ที่ active ต้องเป็น    0
    ตั้งค่าตัวเลือก    ignore_whitespace    True
    ถ่ายภาพหน้าจอ    ตั้ง ignore_whitespace ตอนยุบ
    จำนวน Options ที่ active ต้องเป็น    1
    แถบสรุปต้องตรงกับไฟล์ตัวอย่าง
    ตั้งค่าตัวเลือกคืนเป็นค่าเริ่มต้น    ignore_whitespace    False
    รอจนเปรียบเทียบเสร็จ
    จำนวน Options ที่ active ต้องเป็น    0
    แถบสรุปต้องตรงกับไฟล์ตัวอย่าง
    จำนวนแถว Differences ต้องตรงกับไฟล์ตัวอย่าง
    ถ่ายภาพหน้าจอ    ตั้งคืนค่าเดิมตอนยุบ

ตั้ง Ignore whitespace ตอนกางแล้ว N เปลี่ยน และตั้งคืนแล้วกลับเดิม
    [Documentation]    โฟลว์ 4 ตอนกาง (AC-49)
    ${old}    ${new}=    สร้างไฟล์ตัวอย่างคู่ที่ต่างกัน
    เลือกไฟล์ Original    ${old}
    เลือกไฟล์ New    ${new}
    กด Compare
    รอจนเปรียบเทียบเสร็จ
    กด Change files & options
    กด Options
    ส่วนต้องมองเห็น    options_panel
    จำนวน Options ที่ active ต้องเป็น    0
    ตั้งค่าตัวเลือก    ignore_whitespace    True
    ถ่ายภาพหน้าจอ    ตั้ง ignore_whitespace ตอนกาง
    จำนวน Options ที่ active ต้องเป็น    1
    ตั้งค่าตัวเลือกคืนเป็นค่าเริ่มต้น    ignore_whitespace    False
    จำนวน Options ที่ active ต้องเป็น    0
    ถ่ายภาพหน้าจอ    ตั้งคืนค่าเดิมตอนกาง

Clear Results แล้วกลับสถานะเริ่มต้น
    [Documentation]    โฟลว์ 7 (AC-52)
    ${old}    ${new}=    สร้างไฟล์ตัวอย่างคู่ที่ต่างกัน
    เลือกไฟล์ Original    ${old}
    เลือกไฟล์ New    ${new}
    กด Compare
    รอจนเปรียบเทียบเสร็จ
    ส่วนต้องมองเห็น    notebook
    กด Clear Results
    ถ่ายภาพหน้าจอ    หลัง Clear Results
    ตัวแปรต้องเป็น    status_var    Ready
    ส่วนต้องมองเห็น    input_card
    ส่วนต้องไม่มองเห็น    collapsed_bar
    ส่วนต้องไม่มองเห็น    notebook
