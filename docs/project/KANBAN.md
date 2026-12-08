# P6-RI Kanban

> สร้างจาก `ssot/kanban.json` โดย `scripts/kanban.py render` ห้ามแก้ด้วยมือ

## ความคืบหน้า

| Milestone | เป้าวันที่ (เสนอ) | Done |
|---|---|---|
| M0 G0 Baseline | 2026-12-18 | 5/8 |
| M1 G1 Research | 2027-01-29 | 4/8 |
| M2 G2 Feasibility | 2027-03-31 | 4/10 |
| M3 G3 MVP | 2027-06-30 | 1/7 |
| M4 G4 Quality | 2027-08-13 | 0/7 |
| M5 G5 Production | 2027-08-31 | 0/2 |

## รอ Owner ตัดสินใจ

- K-003 อนุมัติเป้าหมายและวันที่ milestone
- K-012 แต่งตั้งผู้เชี่ยวชาญผู้เขียน ผู้ตรวจ และผู้ติดป้ายอิสระ
- K-015 บัญชี sandbox: LINE OA, OCI, OpenRouter

## Backlog (19)

| ID | งาน | MS | P | ผู้ทำ | รอการ์ด |
|---|---|---|---|---|---|
| K-013 | ยืนยันหมวดและคำถาม และรวบรวม PDF ต้นฉบับ | M1 | P1 | expert | K-012 |
| K-019 | ผู้เชี่ยวชาญตรวจ FAQ ทดลอง 21 ข้อและข้อสงสัยด้านเนื้อหา | M2 | P1 | expert | K-012, K-017 |
| K-023 | ทดสอบ LINE sandbox จริงและ auth ไป OCI | M2 | P1 | claude | K-021, K-022 |
| K-025 | ตัดสินใจ runtime จากผล POC | M2 | P1 | owner | K-022 |
| K-030 | OpenRouter baseline และ canonical schema | M3 | P1 | claude | K-015, K-020 |
| K-034 | Budget ledger และ privacy redaction | M3 | P1 | claude | K-030 |
| K-036 | เขียนและรับรอง FAQ: นำร่อง 30–50 ข้อ, ความสำคัญ 1 (122 ข้อ), แล้วขยายถึง ≥300 | M3 | P1 | expert | K-013 |
| K-032 | Local inference บน OCI ARM64 | M3 | P2 | claude | K-015 |
| K-033 | Hybrid benchmark เทียบ baseline | M3 | P2 | claude | K-030, K-032 |
| K-035 | ความถูกต้องของหลักฐานจาก PDF | M3 | P2 | claude | K-024 |
| K-040 | ประเมิน 40 UC กับชุดทดสอบอิสระ | M4 | P1 | claude | K-031, K-036 |
| K-041 | Reliability, security, load | M4 | P1 | claude | K-023, K-034 |
| K-042 | Backup, restore, rollback, handover | M4 | P1 | claude | K-041 |
| K-043 | Portability: ย้ายโฮสต์จริง | M4 | P2 | claude | K-040 |
| K-044 | Orchestrator acceptance | M4 | P2 | claude | K-040 |
| K-045 | Configuration Center | M4 | P2 | claude | K-034 |
| K-046 | Resource Control Center และ observability | M4 | P2 | claude | K-034 |
| K-050 | อนุมัติ production, โมเดล และค่าใช้จ่าย | M5 | P1 | owner | K-011, K-040, K-041, K-042, K-043, K-044, K-045, K-046 |
| K-051 | เปิดใช้นำร่องและส่งมอบผู้ดูแล | M5 | P1 | claude | K-050 |

## Ready (5/8)

| ID | งาน | MS | P | ผู้ทำ | รอการ์ด |
|---|---|---|---|---|---|
| K-003 | อนุมัติเป้าหมายและวันที่ milestone | M0 | P1 | owner | - |
| K-011 | ยื่นขออนุมัติการใช้คลาวด์และ PDPA | M1 | P1 | agency | K-010 |
| K-012 | แต่งตั้งผู้เชี่ยวชาญผู้เขียน ผู้ตรวจ และผู้ติดป้ายอิสระ | M1 | P1 | owner | - |
| K-015 | บัญชี sandbox: LINE OA, OCI, OpenRouter | M1 | P1 | owner | K-010 |
| K-024 | ต้นแบบ Knowledge Studio 4 ช่อง | M2 | P2 | claude | K-006 |

## In Progress (1/2)

| ID | งาน | MS | P | ผู้ทำ | รอการ์ด |
|---|---|---|---|---|---|
| K-018 | POC ถาม-ตอบ รอบ 2: ตอบผิดข้อเป็นศูนย์บน holdout ชุดใหม่ | M2 | P1 | claude | K-017 |

## Review / รออนุมัติ (1/3)

| ID | งาน | MS | P | ผู้ทำ | รอการ์ด |
|---|---|---|---|---|---|
| K-002 | กำหนดเป้าหมาย milestone และระบบ Kanban | M0 | P1 | claude | - |

## Blocked (2)

| ID | งาน | MS | P | ผู้ทำ | รอการ์ด |
|---|---|---|---|---|---|
| K-007 | CI บน GitHub Actions (test + secret scan) — ติด: เขียน workflow แล้ว รอ push รอบแรกจึงรันได้ | M0 | P1 | claude | K-006 |
| K-022 | Cloudflare Python Workers/D1/R2 บน sandbox — ติด: วัดรอบแรกแล้ว รออนุมัติสร้าง D1 เพื่อวัดภาระใกล้จริง | M2 | P1 | claude | K-006, K-014 |

## Done (14)

| ID | งาน | MS | P | ผู้ทำ | รอการ์ด |
|---|---|---|---|---|---|
| K-001 | Clone repo และสร้าง .venv (Python 3.12) พร้อม .gitignore | M0 | P1 | claude | - |
| K-004 | ตรวจ SSOT ด้วยสคริปต์และสร้าง traceability R→UC→POC | M0 | P1 | claude | - |
| K-005 | โฟลเดอร์หลักฐาน, ADR register, บันทึกสภาพแวดล้อม | M0 | P1 | claude | - |
| K-006 | โครง Python 8 ชั้น, pytest และกฎ import boundary | M0 | P1 | claude | - |
| K-008 | CoreEngine + engine contract, shell และ scenario test อัตโนมัติ (ADR-021) | M0 | P1 | claude | K-006 |
| K-010 | วิจัย quota, ราคา, license, region จากเอกสารทางการ | M1 | P1 | claude | - |
| K-014 | บัญชี sandbox Cloudflare และสิทธิ Wrangler | M1 | P1 | owner | K-010 |
| K-016 | ดาวน์โหลดเอกสารสาธารณะตั้งต้นและตรวจคุณภาพข้อความ (ยังไม่ผ่านผู้เชี่ยวชาญ) | M1 | P1 | claude | - |
| K-027 | ร่างรายการคำถาม ≥300 ข้อ 20 หมวด (D-12, ไม่มีคำตอบ) | M1 | P1 | claude | - |
| K-017 | POC ถาม-ตอบ รอบ 1: query pipeline แบบเทียบตัวอักษรและวัดผล (ยังไม่ผ่านเกณฑ์) | M2 | P1 | claude | - |
| K-020 | Response gate แบบ deterministic (mock) | M2 | P1 | claude | K-006 |
| K-021 | LINE webhook: ลายเซ็น, dedupe, redelivery (mock) | M2 | P1 | claude | K-006 |
| K-026 | Engine รองรับสถานการณ์ UC01–UC40 พร้อมเทสต์อัตโนมัติ (ข้อมูลสมมติ) | M2 | P1 | claude | - |
| K-031 | Context engine | M3 | P1 | claude | K-020 |
