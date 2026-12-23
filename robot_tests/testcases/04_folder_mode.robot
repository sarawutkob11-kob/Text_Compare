*** Settings ***
Documentation     โฟลว์ 6: โหมด Two folders (AC-51)
Library           ../TextCompareLibrary.py
Test Setup        เปิดโปรแกรม
Test Teardown     ปิดโปรแกรม

*** Test Cases ***
Two folders เปิดหน้าต่างผลและรายการตรงสถานะ
    ${old}    ${new}=    สร้างโฟลเดอร์ตัวอย่าง
    เลือกโหมด    folders
    เลือกไฟล์ Original    ${old}
    เลือกไฟล์ New    ${new}
    ปุ่มต้องกดได้    compare_btn
    กด Compare
    รอจนเปรียบเทียบเสร็จ
    หน้าต่างผลโฟลเดอร์ต้องเปิดอยู่
    ถ่ายภาพหน้าจอ    หน้าต่างผลเปรียบเทียบโฟลเดอร์
    รายการในหน้าต่างผลโฟลเดอร์ต้องตรงกับโฟลเดอร์ตัวอย่าง
    ต้องไม่มี messagebox ชนิด    showerror
