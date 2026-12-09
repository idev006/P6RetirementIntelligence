# สคริปต์ที่นำออกแล้ว (2026-12-09)

เป็นการทดลองที่จบแล้ว รายงานหลักฐานเก่ายังอ้างชื่อได้ ดูไฟล์เดิมจาก git:
`git show fdcfd21:scripts/ชื่อไฟล์`

| ไฟล์ | เดิมใช้ทำอะไร |
|---|---|
| `scripts/voice_trial.py` | ทดลองเสียงหลายตัว (เลือก VachanaTTS แล้ว) — evidence/POC-VOICE |
| `scripts/voice_inspect.py` | ตรวจหน่วยเสียงของโมเดลที่ไม่ได้เลือก — evidence/POC-VOICE |
| `scripts/voice_listen.py` | ให้เครื่องฟังตรวจเสียงทดลอง — evidence/POC-VOICE |
| `scripts/pdf_compare.py` | เปรียบเทียบตัวอ่าน PDF (ได้ข้อสรุปแล้ว) |
| `scripts/check_wording.py` | ทดลองค้นด้วยคำอื่นที่คลังใหญ่ — ใช้ poc_intent.py แทน |
| `scripts/eval_poc.py` | วัดชุดคำถามรุ่นแรก — ใช้ kpi.py และ poc_intent.py แทน |
| `scripts/probe_core.py` | ยิงคำถามขอบเขตด้วยมือ — tests/test_scope.py ตรวจแทน |
| `scripts/openrouter_check.py` | เช็ก key ครั้งแรก |
| `scripts/consolidate_secrets.py` | ย้ายค่าลับจากไฟล์จดเข้า .env ครั้งเดียว (ทำแล้ว) |
