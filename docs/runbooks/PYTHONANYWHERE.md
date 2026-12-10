# รันบอทบน PythonAnywhere (ชั่วคราว, แพ็กเกจฟรี)

โปรแกรมเดียวกันรันได้สองแบบ

| แบบ | ใช้ที่ | วิธีเปิด | thread |
|---|---|---|---|
| ปกติ | เครื่องของเรา / server | `start_bot.cmd` (`--line`) | ใช้ |
| WSGI | web host ที่ไม่รองรับ thread | `composition.web_app(โฟลเดอร์)` | ไม่ใช้ |

แบบ WSGI ต่างจากปกติ: ถาม AI สองตัวทีละตัว (ช้าลง), ไม่มีงานรายวันอัตโนมัติ, ไม่มีการค้นตามความหมาย, บอทและเครื่องคำนวณอยู่ที่อยู่เดียวกัน

สถานะ: **ใช้งานจริงแล้วตั้งแต่ 2026-12-10** ที่ https://thaipoliceregion6.pythonanywhere.com (Python 3.12, มี ffmpeg; ทดสอบบนเซิร์ฟเวอร์แล้วว่า AI ตอบและสร้างเสียงได้)

## 1. เจ้าของสมัครบัญชี
สมัครแพ็กเกจ Beginner (ฟรี) ที่ pythonanywhere.com ชื่อผู้ใช้จะกลายเป็นที่อยู่เว็บ `ชื่อผู้ใช้.pythonanywhere.com`

## 2. อัปโหลดไฟล์ไปที่ `/home/ชื่อผู้ใช้/p6ri/`
ต้องได้รับอนุมัติก่อน เพราะมีกุญแจ ประวัติแชต และ LINE user ID

สร้างไฟล์เดียวด้วย `scripts\pack_server.py https://ชื่อผู้ใช้.pythonanywhere.com` ได้ `data/deploy/p6ri.zip` อัปโหลดในหน้า Files แล้วใน Bash console สั่ง `mkdir -p p6ri && cd p6ri && unzip -oq ~/p6ri.zip && rm ~/p6ri.zip && chmod 600 .env` จากนั้นลบ zip ในเครื่อง

**ระวัง:** zip มีฐานข้อมูล ถ้าอัปเดตโค้ดอย่างเดียว อย่าแตกทับ `data/` เพราะประวัติบนเซิร์ฟเวอร์จะหาย (`unzip -oq ~/p6ri.zip 'src/*' 'config/*' 'web/*'`)

ในไฟล์มี

- โค้ด: `src/`, `config/`, `ssot/`, `web/dist-calc/`
- ข้อมูล: `data/knowledge/knowledge.db`, `data/state/p6ri.db` (หยุดบอทในเครื่องก่อนคัดลอก), `data/audio/`, `data/calc/trial_code.txt`
- กุญแจ: `.env` แล้วเพิ่มบรรทัด `P6RI_PUBLIC_URL=https://ชื่อผู้ใช้.pythonanywhere.com`

## 3. สร้างเว็บแอป
หน้า **Web** → Add a new web app → Manual configuration → Python 3.12 (หรือใหม่กว่า) แล้วแก้ไฟล์ WSGI configuration ให้เหลือเท่านี้

```python
import sys
sys.path.insert(0, "/home/ชื่อผู้ใช้/p6ri/src")
from p6ri.composition import web_app
application = web_app("/home/ชื่อผู้ใช้/p6ri")
```

เปิด Force HTTPS แล้วกด **Reload**

## 4. ตรวจ
- `https://ชื่อผู้ใช้.pythonanywhere.com/health` ต้องได้หน้าว่างสถานะ 200
- `/contact` เห็นหน้าติดต่อ, `/` เห็นเครื่องคำนวณ
- ถ้าพัง ดู Error log ในหน้า Web

## 5. สลับ LINE (สั่งจากเครื่องเรา)
```powershell
.venv\Scripts\python.exe scripts\line_webhook.py set https://ชื่อผู้ใช้.pythonanywhere.com
```
```powershell
.venv\Scripts\python.exe scripts\line_richmenu.py install --base https://ชื่อผู้ใช้.pythonanywhere.com
```
แล้วหยุดตัวในเครื่อง (`scripts\start_bot.ps1 -Stop`, `scripts\start_calc.ps1 -Stop`)

## ดูแล
- เข้าหน้า Web กดต่ออายุ**ทุกเดือน**
- สำรอง `data/state/p6ri.db` กลับมาเป็นระยะ
- ย้ายกลับเครื่องเรา: ดาวน์โหลดสองฐานข้อมูลกลับมา แล้วเปิด `start_bot.cmd` (สคริปต์จะสลับ LINE ให้เอง)

## ถ้าเสียงไม่ออก
การแปลงเสียงต้องใช้ `ffmpeg` ถ้าเครื่องปลายทางไม่มี บอทจะตอบเป็นข้อความอย่างเดียว
