# หน้าจัดการ FAQ (Vue shell)

หน้าจอของ Knowledge Studio เป็นแค่ shell กติกาทั้งหมดอยู่ที่ `StudioEngine` ฝั่ง Python (`src/p6ri/application/engines/studio.py`)

เจ้าหน้าที่ใช้ผ่าน `studio.cmd` ไม่ต้องมี Node ไฟล์ที่ build แล้วอยู่ใน `dist/` และ commit ไว้
Node ใช้เฉพาะผู้พัฒนา

## คำสั่ง (ในโฟลเดอร์ web)
| คำสั่ง | ทำอะไร |
|---|---|
| `npm install` | ติดตั้งเครื่องมือพัฒนา (ครั้งแรก) |
| `npm run dev:stub` | รันหน้าจอด้วยข้อมูลจำลอง ไม่ต้องมี backend |
| `npm run dev` | รันกับ backend จริง (เปิด `studio.cmd` ไว้ที่พอร์ต 8765) |
| `npm test` | เทสต์อัตโนมัติ (Vitest บน stub) |
| `npm run build` | สร้าง `dist/` แล้ว commit ด้วย |

`python scripts/verify.py` รันทั้งหมดรวมถึงชุดนี้ (ข้ามและบอกชัดเจนถ้าไม่มี Node)

## โครงสร้าง
```
Views (src/views)  →  Components (src/components)
   →  Composables (src/composables)  →  Pinia stores (src/stores)
      →  API client (src/api)  ─ http.js  คุยกับ Python
                               └ stub.js  ข้อมูลจำลอง ใช้พัฒนาและเทสต์
```
- ข้อความบนหน้าจอทั้งหมดอยู่ที่ `src/text.js` แหล่งเดียว
- `contract/*.json` คือตัวอย่างคำตอบของ API เป็นแหล่งเดียวที่ stub ใช้ และ `tests/test_studio_api.py` ตรวจว่า API จริงรูปร่างตรงกัน
- ค่าตั้งพอร์ตและชื่อหัวหน้ามาจากศูนย์ตั้งค่า (`studio.port`, `studio.title`)
- ฟอนต์ Krub ฝังในระบบ (`@fontsource/krub`) ไม่เรียกเว็บภายนอก
- สิทธิ์ของบทบาทอยู่ที่ `src/p6ri/domain/staff.py` ที่เดียว หน้าจอรับมาจาก `/api/meta` และใช้ซ่อนปุ่มเท่านั้น เซิร์ฟเวอร์เป็นผู้บังคับ
- ตารางทุกหน้าใช้ `components/DataTable.vue` (เลื่อนข้างในกรอบของตัวเอง `overflow-x-auto` แต่ละคอลัมน์กำหนดความกว้างด้วยคลาส `th`/`td`) และแบ่งหน้าด้วย `components/Pagination.vue` (ไม่เกิน 7 ปุ่ม ใช้ได้บนมือถือ) หน้ารายการเก็บหน้า ขนาดหน้า และตัวกรองไว้ในที่อยู่หน้าเว็บ
- หน้าที่เป็นตารางกว้างขึ้น (`meta.wide` ใน `router.js`) ส่วนฟอร์มคงความกว้างเพื่อให้อ่านง่าย
