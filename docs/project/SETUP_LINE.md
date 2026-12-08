# เตรียม LINE Official Account ทดสอบ (K-015 ส่วน LINE)

อ้างอิงเอกสาร LINE Developers ตรวจเมื่อ 2026-12-08 ชื่อเมนูอาจเปลี่ยนได้
ใช้ทดสอบภายในเท่านั้น เนื้อหาคำตอบ**ยังไม่ผ่านผู้เชี่ยวชาญ**

## กติกา
- ตั้งชื่อให้เห็นว่าเป็นของทดสอบ เช่น `P6RI ทดสอบ` และอย่าเผยแพร่ QR ให้คนนอกทีม
- ใช้แพ็กเกจฟรี ไม่ต้องขอยืนยันบัญชี (verified) ในตอนนี้
- ห้ามส่ง channel secret หรือ token ในแชต

## ขั้นตอน (Owner ทำเอง)

1. **สมัคร Business ID** ที่ https://account.line.biz/signup (ใช้บัญชี LINE หรืออีเมลของโครงการ)
2. **สร้าง Official Account** ที่ https://entry.line.biz/form/entry/unverified
3. **เปิด Messaging API:** เข้า https://manager.line.biz/ → เลือกบัญชี → ตั้งค่า → Messaging API → เปิดใช้
   - ระบบจะให้เลือก **Provider** ตั้งชื่อให้ดีเพราะ**เปลี่ยนหรือย้ายภายหลังไม่ได้** ควรเป็นชื่อหน่วยงานเจ้าของโครงการ
4. **เปิด Developers Console** https://developers.line.biz/console/ → Provider → channel ที่เพิ่งสร้าง
5. **Channel secret:** อยู่ในแท็บ Basic settings
6. **Channel access token:** แท็บ Messaging API → ล่างสุด → Issue (แบบ long-lived)
   - token แบบนี้ไม่หมดอายุ เมื่อเลิกทดสอบให้ออกใหม่หรือเพิกถอน ระบบจริงควรเปลี่ยนเป็นแบบ v2.1
7. **ปิดข้อความอัตโนมัติ:** แท็บ Messaging API → Greeting messages และ Auto-reply messages → Edit → ตั้งเป็น Disabled
   - ถ้ามีตัวเลือกให้บัญชีเข้ากลุ่มแชตได้ ให้ปิด
8. **ใส่ค่าลง `.env`**

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```
```powershell
notepad .env
```
กรอก `LINE_CHANNEL_SECRET=`, `LINE_CHANNEL_ACCESS_TOKEN=` และ `LINE_TESTER_IDS=` (user ID ของผู้ทดสอบ คั่นด้วยจุลภาค) แล้วบันทึก
`.env` เป็นที่เก็บค่าลับแห่งเดียวของโครงการ ถ้ามีไฟล์จดค่าแยกไว้ ใช้ `scripts\consolidate_secrets.py` รวมเข้า `.env` แล้วลบไฟล์เดิม

9. แจ้ง Claude ว่า "ตั้งค่า LINE แล้ว" — **ยังไม่ต้องตั้ง Webhook URL** จนกว่า Claude จะให้ URL

## ขั้นต่อไปที่ Claude จะทำ
1. สร้างตัวรับ webhook และตัวส่ง reply ที่รันบนเครื่องนี้ (ข้อมูลทดลองและบทสนทนาไม่ขึ้นคลาวด์ของโครงการ)
2. เปิด tunnel ชั่วคราวเพื่อให้ LINE เรียกเข้ามาได้ — ต้องดาวน์โหลดเครื่องมือเพิ่ม จะขออนุมัติก่อน
3. จำกัดให้ตอบเฉพาะผู้ทดสอบที่อนุญาต
4. คุณใส่ Webhook URL ในแท็บ Messaging API → Edit → Update → Verify → เปิด Use webhook

เครื่องนี้ต้องเปิดอยู่ระหว่างทดสอบ ข้อความที่พิมพ์จะผ่านระบบของ LINE ตามปกติ
reply message ไม่นับโควตาข้อความ

## ที่มา
- https://developers.line.biz/en/docs/messaging-api/getting-started/
- https://developers.line.biz/en/docs/messaging-api/building-bot/
- https://developers.line.biz/en/docs/basics/channel-access-token/
- https://developers.line.biz/en/docs/messaging-api/pricing/

ตำแหน่งของ channel secret และตัวเลือกเรื่องกลุ่มแชตไม่ได้ระบุในหน้าที่ตรวจ เป็นความรู้ทั่วไปของผู้เขียน
