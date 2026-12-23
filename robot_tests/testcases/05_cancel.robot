*** Settings ***
Documentation     โฟลว์ 8: Cancel ระหว่างรัน (AC-53)
Library           ../TextCompareLibrary.py
Test Setup        เปิดโปรแกรม
Test Teardown     ปิดโปรแกรม

*** Test Cases ***
กด Cancel ระหว่างเปรียบเทียบไฟล์ใหญ่แล้วโปรแกรมกลับมาใช้ได้
    ${old}    ${new}=    สร้างไฟล์ใหญ่สำหรับ Cancel
    เลือกไฟล์ Original    ${old}
    เลือกไฟล์ New    ${new}
    กด Compare แล้ว Cancel ระหว่างรัน    60
    ถ่ายภาพหน้าจอ    หลัง Cancel
    ปุ่มต้องกดได้    compare_btn
    ปุ่มต้องกดไม่ได้    cancel_btn
    ส่วนต้องมองเห็น    input_card
    ส่วนต้องไม่มองเห็น    collapsed_bar
    ต้องไม่มี messagebox ชนิด    showerror
