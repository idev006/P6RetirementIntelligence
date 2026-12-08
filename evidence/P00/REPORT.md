# P00 Research — ข้อเท็จจริงจากเอกสารทางการ (K-010)

- **ID / สถานะ:** P00 ยัง **NOT_RUN** ครบชุด (ยังขาดทะเบียนการอนุมัติของหน่วยงาน) ส่วนวิจัยเอกสารทำแล้ว
- **วันที่ตรวจ:** 2026-12-08 · **ต้นทุน:** ไม่มี
- **วิธี:** Claude subagent อ่านหน้าเว็บทางการและสรุป ไม่ได้ทดสอบกับบัญชีจริง ต้องตรวจซ้ำในวัน deploy

## Cloudflare
| ข้อเท็จจริง | ค่า (Free) | ที่มา |
|---|---|---|
| CPU ต่อ HTTP request | **10 ms** | https://developers.cloudflare.com/workers/platform/limits/ |
| หน่วยความจำ / requests ต่อวัน | 128 MB / 100,000 (รีเซ็ต 00:00 UTC) | เดียวกัน |
| ขนาด Worker / เวลา startup | 64 MiB / 1 วินาที | เดียวกัน |
| subrequests ต่อ request | 50 | เดียวกัน |
| Python Workers | ต้องเปิด flag `python_workers`; หน้าเอกสารไม่ระบุสถานะ beta/GA, เวอร์ชัน Python หรือเวลา cold start | https://developers.cloudflare.com/workers/languages/python/ |
| D1 | อ่าน 5 ล้านแถว/วัน, เขียน 100,000 แถว/วัน, 5 GB; เกินแล้ว query error | https://developers.cloudflare.com/d1/platform/pricing/ |
| R2 | 10 GB-month, Class A 1 ล้าน, Class B 10 ล้านต่อเดือน | https://developers.cloudflare.com/r2/pricing/ |

## Oracle Always Free
- Ampere A1: 1,500 OCPU-hours และ 9,000 GB-hours ต่อเดือน (เทียบเท่า 2 OCPU / 12 GB) ตรงกับสมมติฐานใน blueprint
- Block storage รวม 200 GB
- อาจถูกเรียกคืนเมื่อ 7 วัน CPU p95, network และ memory ต่ำกว่า 20% **ทั้งหมด**
- ที่มา: https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm

## OpenRouter
- ซื้อเครดิตด้วยบัตรมีค่าธรรมเนียม 5.5% ขั้นต่ำ USD 0.80 (https://openrouter.ai/docs/faq, https://openrouter.ai/pricing)
- โมเดลฟรี: 20 req/นาที, 50/วัน (1,000/วันเมื่อเคยซื้อ ≥ USD 10)
- จำกัดผู้ให้บริการต่อคำขอได้: `provider.only`, `allow_fallbacks:false`, `data_collection:"deny"`, `zdr:true` (https://openrouter.ai/docs/guides/features/provider-routing)

## LINE Messaging API
- ลายเซ็น: HMAC-SHA256 ของ raw body ด้วย channel secret, Base64, header `x-line-signature` (https://developers.line.biz/en/docs/messaging-api/verify-webhook-signature/)
- `webhookEventId` ใช้กันซ้ำ; redelivery ปิดเป็นค่าเริ่มต้น; ลำดับ event ไม่รับประกัน (https://developers.line.biz/en/docs/messaging-api/receiving-messages/)
- reply token ใช้ครั้งเดียว ภายใน 1 นาที และเปลี่ยนได้โดยไม่แจ้ง; reply ละไม่เกิน 5 ข้อความ (https://developers.line.biz/en/reference/messaging-api/ — ได้จากบทสรุปของเครื่อง ไม่ได้อ่านข้อความตรง)
- reply message ไม่นับในโควตา; push/multicast/broadcast นับ (https://developers.line.biz/en/docs/messaging-api/pricing/)
- **ยังไม่ยืนยัน:** ความยาวข้อความสูงสุด, เวลาที่ webhook ต้องตอบ

## โมเดล
- fastText: repo ถูก archive เมื่อ 2024-03-19, MIT, release ล่าสุด v0.9.2 (https://github.com/facebookresearch/fastText)
- `alphaedge-ai/multilingual-e5-small-tha-32768`: MIT, 34.2M พารามิเตอร์ ตัด vocabulary จาก multilingual-e5-small
- `Qwen/Qwen3-0.6B`: Apache-2.0
- ยังไม่ได้ benchmark ตัวใด

## ผลต่อโครงการ (ข้อเสนอ)
1. **CPU 10 ms เสี่ยงสูงกับ Python Workers** ต้องวัดบน sandbox (K-022) ก่อนผูกกับ Cloudflare และเตรียมทางเลือก: paid tier แบบจำกัด, ingress บางๆ ด้วย JS, หรือรัน core บน OCI (เป็นการเปลี่ยน ADR ต้องให้ Owner อนุมัติ)
2. **เพดาน USD 10 รวมค่าธรรมเนียม:** เครดิต USD 10 ถูกเรียกเก็บ 10.80 ซึ่งเกินเพดาน เครดิต USD 9 ถูกเรียกเก็บ 9.80 จึงควรซื้อไม่เกิน 9 ต่อเดือน
3. **VM ที่งานน้อยอาจถูกเรียกคืน** ห้ามสร้างโหลดปลอม ต้องมี fallback และ rebuild ได้
4. **fastText ถูก archive:** ใช้ TF-IDF + logistic regression เป็น baseline ก่อน
