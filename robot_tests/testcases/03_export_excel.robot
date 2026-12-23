*** Settings ***
Documentation     โฟลว์ 5: Export Excel (AC-50)
Library           ../TextCompareLibrary.py
Test Setup        เปิดโปรแกรม
Test Teardown     ปิดโปรแกรม

*** Test Cases ***
Export Excel ได้ไฟล์ที่เปิดด้วย zipfile ได้
    ${old}    ${new}=    สร้างไฟล์ตัวอย่างคู่ที่ต่างกัน
    เลือกไฟล์ Original    ${old}
    เลือกไฟล์ New    ${new}
    กด Compare
    รอจนเปรียบเทียบเสร็จ
    ${path}=    กด Export Excel ไปที่    export_result.xlsx
    ถ่ายภาพหน้าจอ    หลัง Export Excel
    ไฟล์ Excel ต้องเปิดด้วย zipfile ได้    ${path}
    ต้องไม่มี messagebox ชนิด    showerror
