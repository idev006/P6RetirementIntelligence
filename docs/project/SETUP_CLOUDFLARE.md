# เตรียมบัญชี Cloudflare sandbox (K-014 ส่วน Cloudflare)

ใช้เพื่อวัด CPU/RAM/quota ด้วย**ข้อมูลสมมติเท่านั้น** ไม่ใช่ production
อ้างอิงเอกสารทางการ ตรวจเมื่อ 2026-12-08 ชื่อเมนูอาจเปลี่ยนได้

## กติกา
- ไม่สมัครแพ็กเกจเสียเงิน ไม่ซื้อโดเมน **ยังไม่เปิด R2** (ต้องผ่านขั้น checkout subscription)
- ห้ามส่งรหัสผ่าน token หรือรหัส 2FA ในแชต

## สถานะ 2026-12-08
ตั้งค่าแล้วด้วย `wrangler login` (ดู `evidence/P01/REPORT.md`) ข้อ 4–7 ด้านล่างเป็นทางเลือกแบบ API token สำหรับ CI หรือเครื่องอื่น

ล็อกอินใหม่ด้วยสิทธิจำกัดเท่าเดิม
```powershell
npx.cmd --no-install wrangler login --scopes account:read user:read workers_scripts:write workers_tail:read d1:write
```
เลิกใช้: `npx.cmd --no-install wrangler logout`

## ขั้นตอน (Owner ทำเอง)

1. **เลือกอีเมล** ควรเป็นอีเมลกลางของโครงการหรือหน่วยงาน เพื่อส่งมอบต่อได้
2. **สมัคร** ที่ https://dash.cloudflare.com/sign-up แล้วกดยืนยันในอีเมล
3. **เปิด 2FA:** My Profile → Authentication (แนะนำแอป authenticator) และเก็บรหัสกู้คืนไว้ที่ปลอดภัย
4. **คัดลอก Account ID:** กด Ctrl+K ในหน้า dashboard แล้วเลือก "Copy account ID"
5. **สร้าง API token:** Manage account → Account API tokens → Create token → Start from scratch
   - ชื่อ `p6ri-sandbox`
   - นโยบายระดับ Account ให้สิทธิเฉพาะ: **Workers Scripts: Edit**, **D1: Edit**, **Account Settings: Read**
   - ถ้ามีช่องวันหมดอายุ ให้ตั้งราว 90 วัน
   - Continue to summary → Create token (ค่า token แสดงครั้งเดียว)
6. **ใส่ค่าลงไฟล์ `.env`** ในโฟลเดอร์โครงการ (Wrangler อ่านไฟล์นี้เอง และ Git ไม่เก็บ)

```powershell
Copy-Item .env.example .env
```
```powershell
notepad .env
```

7. **ตรวจว่า Git ไม่เก็บไฟล์นี้** ต้องแสดง `.env`

```powershell
git check-ignore .env
```

8. แจ้ง Claude ว่า "ตั้งค่าแล้ว" โดยไม่ต้องส่งค่าใดๆ

ถ้าระบบถามชื่อ subdomain ของ `workers.dev` ให้ใช้ชื่อกลางๆ เช่น `p6ri-sandbox` เพราะเป็นชื่อที่คนภายนอกเห็นได้

## ขั้นต่อไปที่ Claude จะทำ (ขออนุมัติก่อน)
- ติดตั้ง `workers-py` (pywrangler) จาก PyPI และ Wrangler จาก npm; เครื่องมี Node 24.15.0 และ uv 0.13.13 แล้ว
- Deploy Worker ทดสอบที่มี answer gate กับข้อมูลสมมติ และ D1 หนึ่งฐาน — จะมี URL สาธารณะบน `workers.dev`
- วัด CPU ต่อคำขอและเวลา startup เทียบเพดาน 10 ms / 1 วินาที แล้วรายงานเพื่อให้ Owner ตัดสินใจ (K-025)

## ยกเลิกเมื่อเลิกใช้
ลบหรือ revoke token ในหน้า Account API tokens และลบไฟล์ `.env`

## ที่มา
- https://developers.cloudflare.com/fundamentals/account/create-account/
- https://developers.cloudflare.com/fundamentals/user-profiles/2fa/
- https://developers.cloudflare.com/fundamentals/api/get-started/create-token/
- https://developers.cloudflare.com/workers/wrangler/system-environment-variables/
- https://developers.cloudflare.com/r2/get-started/

ชุดสิทธิของ token เป็นข้อเสนอจากตารางสิทธิ ยังไม่ได้ทดลอง deploy จริง ถ้าไม่พอจะแจ้งว่าต้องเพิ่มสิทธิใด
