# D-05 ทะเบียน configuration กลาง (ADR-019)

- **อนุมัติ:** Owner 2026-12-08 · **สถานะ:** ทำแล้วบางส่วนของ ADR-019 · P16 ใน SSOT ยัง NOT_RUN
- **คำสั่ง:** `scripts/verify.py` (297 เทสต์ผ่าน), `tests/test_config.py`

## ทำแล้ว
- schema เดียว มีชนิด ขอบเขต และกลุ่ม CFG (`domain/config.py`): ธีม, ข้อความติดต่อ, วันเก็บบทสนทนา, เกณฑ์ค้น, AI เปิด/โมเดล, งบ
- ค่าเริ่มต้นใน Git; snapshot ที่ใช้จริงเป็นเวอร์ชันใน SQLite พร้อมผู้ทำ เวลา และการกระทำ; secrets แยกอยู่ `.env`
- preview ผลกระทบ, เผยแพร่แบบ atomic (ปฏิเสธถ้ามีคนแก้ก่อน), rollback, export/import แบบมี schema version
- CoreEngine ตรึง config หนึ่งเวอร์ชันต่อคำขอ; เปลี่ยนแล้วมีผลคำขอถัดไปโดยไม่รีสตาร์ต
- ปิดตัวกรองข้อมูลส่วนบุคคลหรือป้ายคำเตือนผ่าน config ไม่ได้; เกณฑ์ค้นมีพื้นต่ำสุด; งบไม่เกิน USD 10; ใช้ได้เฉพาะโมเดลในทะเบียน
- โปรไฟล์: standard, economy, local_only, emergency

## คำสั่ง (admin shell)
`config.list`, `config.preview k=v`, `config.set k=v`, `config.profile name=…`, `config.rollback`,
`config.export`, `config.import json=…`, `theme.*`

## ยังไม่ครบตาม ADR-019
- ไม่มี Admin UI ภาษาไทยแบบแยกกลุ่ม/มุมมอง Basic-Advanced และยังไม่มีการล็อกอิน (D-06)
- ค่าทุกตัวเป็นแบบ hot; ยังไม่มีค่าประเภท reload/deploy/protected ในทะเบียน
- โปรไฟล์ High Accuracy, Maintenance, Development, Testing ยังไม่กำหนด
- `local_only` ยังไม่มี Local AI จริง มีผลแค่ปิด AI ภายนอก
- คำคำเฉพาะ/คำเดี่ยว และข้อความระบบอื่นยังอยู่ในโค้ด
