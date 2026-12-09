# สำหรับนักพัฒนา

## ตั้งค่าครั้งแรก
```powershell
py -3.12 -m venv .venv
```
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Wrangler (เฉพาะงาน Cloudflare ต้องมี Node; เวอร์ชันล็อกใน `package-lock.json`)
เครื่องที่ปิดการรันสคริปต์ PowerShell ต้องเรียก `npm.cmd` / `npx.cmd`
```powershell
npm.cmd ci
```
```powershell
npx.cmd --no-install wrangler --version
```

รัน Worker ทดสอบในเครื่อง (ข้อมูลสมมติ) แล้วเปิด http://127.0.0.1:8787/health
```powershell
npx.cmd --no-install wrangler dev --ip 127.0.0.1 --port 8787
```

## ตรวจก่อนส่งงาน (ครบทุกอย่างในคำสั่งเดียว)
```powershell
.\.venv\Scripts\python.exe scripts\verify.py
```

## ลอง shell (ข้อมูลสมมติ)
```powershell
$env:PYTHONPATH = "src"; .\.venv\Scripts\python.exe -m p6ri.composition
```

## POC ถาม-ตอบกับเอกสารจริง (ยังไม่รับรอง ใช้ภายในเท่านั้น)
```powershell
.\.venv\Scripts\python.exe scripts\fetch_documents.py
```
```powershell
.\.venv\Scripts\python.exe scripts\build_poc_faq.py
```
```powershell
$env:PYTHONPATH = "src"; .\.venv\Scripts\python.exe -m p6ri.composition --poc data\poc\faq.json
```
แล้วพิมพ์ เช่น `ask กบข คืออะไร` · วัดผลด้วย `scripts\eval_poc.py dev`

## เพิ่ม engine ใหม่
1. เขียน class ใน `src/p6ri/application/engines/` ตามสัญญา `Engine` ใน `application/ports.py`
2. ต่อเข้าใน `src/p6ri/composition.py`
3. เพิ่ม scenario ใน `tests/scenarios/`

ดูหลักการใน [ADR-021](../adr/ADR-021.md)

## กฎ import ระหว่างชั้น (ข้อเสนอการตีความ ADR-017/018)

| ชั้น (`src/p6ri/`) | import ได้ |
|---|---|
| domain | (ตัวเอง) |
| application (ประกาศ ports) | domain |
| intelligence, adapters | application, domain |
| orchestration | application, domain |
| gateway | orchestration, application, domain |
| presentation | gateway |
| infrastructure | adapters, application, domain |
| `composition.py` | ทุกชั้น |

domain, application, orchestration, gateway และ presentation ใช้ได้เฉพาะ standard library
domain และ application ห้ามใช้โมดูล I/O ตัวตรวจเป็นแบบ static จึงจับ dynamic import ไม่ได้

## เปิดบอท LINE ทดสอบบนเครื่องนี้
- ดับเบิลคลิก `start_bot.cmd` = ปิดของเก่า เปิดอุโมงค์ เปิดบอท และตั้ง webhook ใหม่ (ใช้ซ้ำได้เมื่อบอทเงียบ)
- `start_bot.cmd -Status` ตรวจว่าออนไลน์ไหม; `start_bot.cmd -Stop` ปิด
- บอทและอุโมงค์อยู่ในหน้าต่างที่ย่อไว้ ปิดหน้าต่าง สั่ง Sleep หรือรีสตาร์ตเครื่อง = บอทหยุด ต้องเปิดใหม่
- รหัสเชิญและรายชื่อคนที่เข้าแล้วอยู่ในฐานข้อมูล ไม่หายเมื่อเปิดใหม่

