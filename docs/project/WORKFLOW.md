# Kanban — กติกาการทำงาน

ข้อมูลการ์ดอยู่ที่ `ssot/kanban.json` ที่เดียว ส่วน `KANBAN.md` และ `board.html` สร้างจากสคริปต์ ห้ามแก้ด้วยมือ

## คอลัมน์
| คอลัมน์ | ความหมาย | WIP limit |
|---|---|---|
| backlog | ยังไม่พร้อมทำ | - |
| ready | ผ่าน Definition of Ready | 8 |
| in_progress | กำลังทำ | 2 |
| review | รอตรวจหรือรออนุมัติ | 3 |
| blocked | ติดสิ่งภายนอก ต้องระบุเหตุผล | - |
| done | ผ่าน Definition of Done | - |

เส้นทางปกติ: backlog → ready → in_progress → review → done

## Definition of Ready
เกณฑ์รับงานชัดเจน และการ์ดที่ต้องทำก่อนเป็น done ครบ

## Definition of Done
- ผ่านเกณฑ์รับงานของการ์ด และมี `evidence` (ไฟล์ คำสั่ง หรือ commit) ที่ตรวจซ้ำได้
- การ์ด POC ใช้สถานะ NOT_RUN/PASS/FAIL/BLOCKED ใน `ssot/poc.yaml` แยกต่างหาก การ์ด done ไม่เท่ากับ POC PASS
- ไม่มี secret หรือข้อมูลส่วนบุคคลใน repo

## ลำดับความสำคัญ
P1 = อยู่บนเส้นทางวิกฤตของ milestone ปัจจุบัน · P2 = สำคัญ · P3 = ทำเมื่อมีเวลา

## รอบการทำงาน
- เริ่มงาน: หยิบการ์ด P1 จาก ready เมื่อ WIP ยังว่าง
- ทุกสัปดาห์: ทบทวนการ์ด blocked และคิวตัดสินใจของ Owner แล้วเติม ready
- ทุก milestone: สาธิตผล, retrospective สั้นๆ, ทบทวนวันที่

## คำสั่ง
```powershell
.\.venv\Scripts\python.exe scripts\kanban.py check
```
```powershell
.\.venv\Scripts\python.exe scripts\kanban.py render
```
```powershell
.\.venv\Scripts\python.exe scripts\kanban.py move K-010 in_progress
```
การย้ายไป blocked ใช้ `--reason` และการย้ายไป done ใช้ `--evidence`
