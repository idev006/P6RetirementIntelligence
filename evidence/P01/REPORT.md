# P01 Cloudflare sandbox — บัญชีและการรันในเครื่อง

- **ID / สถานะ:** P01 ยัง **NOT_RUN** (ยังไม่ deploy จึงยังไม่มีผลวัด CPU/RAM/quota)
- **วันที่:** 2026-12-08 · **ต้นทุน:** ไม่มี
- **สภาพแวดล้อม:** Windows AMD64, Node 24.15.0, Wrangler 4.171.1, compatibility date 2026-12-01 (runtime ใช้ Python 3.14)

## บัญชี
- `wrangler login` แบบ OAuth; Owner ล็อกอินและกด Allow เอง
- สิทธิที่ได้: account (read), user (read), workers_scripts (write), workers_tail (read), d1 (write), offline_access
- ไม่ได้ขอสิทธิ billing หรือสิทธิอื่น; `wrangler d1 list` ไม่พบฐานข้อมูล
- credential อยู่ในโปรไฟล์ผู้ใช้ของ Windows นอก repo (ไม่ได้ใช้ `.env`)

## รันในเครื่อง (`wrangler dev`, workerd + Pyodide)
| คำขอ | ผล | เวลาที่ Wrangler รายงาน (wall time) |
|---|---|---|
| `/health` ครั้งแรก | 200 | 3284 ms |
| `/health` ครั้งถัดมา | 200 | 16 ms |
| `/answer?faq_ids=DEMO-001` | answer พร้อมหลักฐาน 2 ชิ้น | 14 ms |
| `/answer?faq_ids=DEMO-EXPIRED` | abstain `not_effective` | 8 ms |
| `/answer?faq_ids=DEMO-COND` | clarify `missing:demo_group` | 8 ms |
| `...&fact.demo_group=a` | answer | 9 ms |
| `/nope` | 404 | 8 ms |

## ปัญหาที่พบ
1. runtime ต้องการ `workers-py >= 1.9` สำหรับโมดูล `workers` แต่ pywrangler 1.17.10 สร้าง Pyodide venv บน Windows ไม่สำเร็จ (`ModuleNotFoundError: No module named 'python'`)
2. ทางแก้ปัจจุบัน: flag `disable_python_external_sdk` ใช้ได้เพราะยังไม่มีไลบรารีภายนอก **เมื่อต้องใช้ไลบรารี ต้องแก้เรื่อง pywrangler** (เช่น deploy จาก Linux CI) และ flag นี้อาจถูกยกเลิกในอนาคต

## ข้อจำกัด
- เวลาในเครื่องเป็น wall time ไม่ใช่ CPU time และเทียบกับเพดาน 10 ms ของแพ็กเกจฟรีไม่ได้
- คำขอแรก 3.3 วินาทีเป็นสัญญาณให้วัด cold start บนระบบจริง
