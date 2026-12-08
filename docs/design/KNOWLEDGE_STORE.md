# การออกแบบระบบเก็บองค์ความรู้ (Knowledge Store)

สถานะ: **APPROVED** โดย Owner (MT) 2026-12-08 รวมมติข้อ 9 ทั้งสามข้อ · ขยาย `MASTER_BLUEPRINT.md` §7

สถานะการทำ: ข้อ 8 ลำดับ 1–3 ทำแล้ว ยังไม่ทำ: embeddings (ตารางมีแล้ว), Knowledge Studio,
สำรองรายวัน, ส่งออก JSON/CSV, ซ้อมกู้คืน และทดสอบบน D1
จุดที่ต่างจากตารางข้อ 3 (รอ Owner รับทราบ): `verified_by`/`verified_at` ของหลักฐานอ่านจาก
review ที่อนุมัติ ไม่เก็บซ้ำใน `evidence` เพราะตารางนั้นแก้ไม่ได้ และคง `page_locator` ไว้เป็นข้อความที่แสดง

## ความสัมพันธ์ความรู้ (อนุมัติ 2026-12-08, migration `0004`)
- `sections`: ตัวบทรายมาตราของเอกสารประเภทกฎหมาย
- `edges(src, relation, dst, origin, confirmed_by)`: `section refers_to section`, `faq cites section`,
  `faq related faq` · `origin` = program / ai_draft / person
- เก็บใน SQLite ไม่ใช้ graph database; ความสัมพันธ์ใช้นำทางและรายงานผลกระทบ **ไม่ใช่คำตอบหรือหลักฐาน**
- สร้างใหม่ด้วย `scripts/relate.py` (ของที่คนทำไว้ไม่ถูกลบ) และดูผลกระทบด้วย `relate.py impact <เอกสาร> <มาตรา>`
- `documents.doc_type` บอกลำดับศักดิ์ (พ.ร.บ. > พ.ร.ฎ. > กฎกระทรวง > หนังสือเวียน > คู่มือ) ยังไม่ใช้ตัดสินอัตโนมัติ

## 1. เป้าหมายการออกแบบ
คำถามที่ระบบต้องตอบได้เสมอ:
1. คำตอบนี้**มาจากเอกสารฉบับไหน หน้าไหน** และฉบับนั้นยังใช้อยู่หรือไม่
2. **ใครเขียน ใครตรวจ เมื่อไร** และผู้ใช้เห็นข้อความใดในวันใด
3. กฎหมายเปลี่ยน — **FAQ ข้อไหนได้รับผลกระทบ**
4. เผยแพร่ผิด — **ย้อนกลับทั้งชุดได้ทันที**
5. ย้ายเครื่องหรือกู้คืน — ได้ข้อมูลครบและตรวจ hash ได้

## 2. ทบทวนโครงที่มีอยู่ (`adapters/knowledge_db.py`, commit 9641095)

| จุดอ่อน | ผลเสีย |
|---|---|
| หลักฐานเก็บ**ชื่อเอกสารเป็นข้อความ** ไม่ผูกกับเวอร์ชันเอกสาร | ตอบข้อ 1 และ 3 ไม่ได้ **สำคัญที่สุด** |
| เอกสารไม่มีวันมีผล สถานะ หรือฉบับที่มาแทน | ไม่รู้ว่าอ้างกฎหมายที่ยกเลิกแล้วหรือไม่ |
| คำถามที่ยังไม่มีคำตอบถูกเก็บเป็น "เวอร์ชันเนื้อหา" ว่างๆ | ปนงานค้างกับเนื้อหา |
| การตรวจเป็นเพียงสองช่องชื่อ | ไม่มีประวัติตีกลับ/ความเห็น |
| เผยแพร่ทีละข้อ ไม่มีชุดเผยแพร่ | ย้อนทั้งชุดไม่ได้ |
| คำค้นไม่ระบุที่มา (AI ร่าง/คนยืนยัน) | ตรวจสอบ D-12 ไม่ได้ |
| ไม่มีหมวด ผู้รับผิดชอบ audit หรือการสำรอง | ดูแลระยะยาวไม่ได้ |
| สร้างตารางด้วย `CREATE IF NOT EXISTS` | แก้โครงภายหลังไม่ปลอดภัย → ใช้ Alembic |

ตอนนี้ยังไม่มีคำตอบที่รับรองเลย **การปรับโครงตอนนี้ถูกที่สุด**

## 3. โครงข้อมูลที่เสนอ

```mermaid
erDiagram
  categories ||--o{ faq_items : contains
  topics ||--o{ faq_items : about
  documents ||--o{ document_versions : has
  document_versions ||--o{ evidence : quoted_from
  faq_items ||--o{ faq_versions : has
  faq_items ||--o{ phrasings : searched_by
  faq_versions ||--o{ faq_conditions : applies_when
  faq_versions ||--o{ faq_references : cites
  evidence ||--o{ faq_references : used_in
  faq_versions ||--o{ reviews : reviewed_by
  releases ||--o{ release_items : publishes
  faq_versions ||--o{ release_items : included_in
  phrasings ||--o{ embeddings : vectorised_as
```

| ตาราง | ฟิลด์หลัก |
|---|---|
| `categories` | code (C01), name, sort, owner |
| `topics` | id, label, keywords |
| `documents` | id, title, issuer, doc_type, official_url |
| `document_versions` | id, document_id, sha256 (unique), object_key, published_on, effective_from/to, status (`unreviewed`/`current`/`superseded`/`revoked`), text_quality (`good`/`garbled`/`scanned`), supersedes_id |
| `evidence` | id, **document_version_id**, section, page_pdf, page_printed, quote_exact, quote_hash, method (`human_visual`/`text_match`), verified_by, verified_at |
| `faq_items` | id (รหัสคำถาม), category_code, priority, topic_id, aspect, subject, question_draft, backlog_status |
| `faq_versions` | id, faq_id, version, question, answer_exact (ห้ามว่าง), effective_from/to, content_hash, author, created_at |
| `faq_conditions` | faq_version_id, field, allowed, clarify_question |
| `faq_references` | faq_version_id, evidence_id, display_order, role |
| `reviews` | id, faq_version_id, reviewer, decision (`approve`/`return`), comment, at |
| `releases` / `release_items` | id, at, by, note / release_id, faq_version_id |
| `holds` | faq_id, reason (`suspended`/`disputed`), by, at, lifted_at |
| `phrasings` | id, faq_id, text, source (`ai_draft`/`expert`/`user_gap`), confirmed_by |
| `embeddings` | phrasing_id, model, revision, vector — สร้างใหม่ได้เสมอ ไม่ใช่ข้อมูลหลัก |
| `audit_events` | at, actor, action, entity, entity_id |

## 4. วงจรชีวิตและกฎ

```mermaid
stateDiagram-v2
  [*] --> คำถามค้าง
  คำถามค้าง --> ร่าง : ผู้เชี่ยวชาญเขียน
  ร่าง --> รอตรวจ
  รอตรวจ --> ร่าง : ตีกลับ
  รอตรวจ --> อนุมัติ : คนที่สองตรวจ
  อนุมัติ --> เผยแพร่ : อยู่ใน release
  เผยแพร่ --> พักใช้ : hold
  พักใช้ --> เผยแพร่ : ปลด hold
  เผยแพร่ --> ถอน : release ใหม่ไม่รวม
```

- **สิ่งที่ตอบผู้ใช้ = รายการใน release ล่าสุด ลบด้วย hold** ไม่ดูสถานะรายแถว
- เผยแพร่เป็นชุดในธุรกรรมเดียว; ย้อนกลับ = สร้าง release ใหม่จากชุดเก่า (ตรวจวันมีผลซ้ำ)
- เข้า release ได้เมื่อ: มีหลักฐาน ≥1 ที่ตรวจแล้ว, อ้างเอกสารสถานะ `current`, มี review `approve` จากคนที่ไม่ใช่ผู้เขียน
- เอกสารถูก `superseded`/`revoked` → ระบบออกรายการ FAQ ที่กระทบ และตั้ง hold รอผู้เชี่ยวชาญ
- เวอร์ชัน หลักฐาน การตรวจ และ release แก้หรือลบไม่ได้ (บังคับด้วย trigger)
- AI เขียนได้เฉพาะ `phrasings` (source=`ai_draft`) และ `embeddings`

## 5. การแยกฐานข้อมูล

| ฐาน | เนื้อหา | เหตุผลที่แยก |
|---|---|---|
| `knowledge.db` | ตารางข้อ 3 | สำรองและเก็บถาวร; ส่งต่อได้ ไม่มีข้อมูลผู้ใช้ |
| `p6ri.db` (state) | inbox, outbox, session, ledger, config | มีอายุการเก็บและสิทธิเข้าถึงต่างกัน |

ต้นฉบับ PDF อยู่เป็นไฟล์ (ภายหลัง R2) ฐานเก็บ hash และตำแหน่ง

## 6. Alembic

| ทางเลือก | ข้อดี | ข้อเสีย |
|---|---|---|
| **Alembic + SQL ตรง (แนะนำ)** | มีประวัติ migration ทดสอบได้; adapter ยังใช้ `sqlite3` ของ Python; สร้าง SQL สำหรับ D1 ได้ (`upgrade --sql`) | เพิ่ม dependency (Alembic ดึง SQLAlchemy มาด้วย) |
| Alembic + SQLAlchemy ORM | autogenerate | core/adapter ผูกกับ ORM; เกินจำเป็น |
| สคริปต์ SQL เรียงเลขเอง / `wrangler d1 migrations` | ไม่เพิ่ม dependency | ต้องเขียนกลไกเอง และทดสอบยากกว่า |

ข้อกำหนดการใช้:
- Alembic อยู่ชั้น infrastructure/เครื่องมือ **core ไม่ import**; ไม่รันภายใน Worker รันตอน deploy
- `0001` = โครงปัจจุบัน (stamp ฐานที่มีอยู่), `0002` = โครงข้อ 3 พร้อมย้ายข้อมูล
- โปรแกรมไม่ยอมเริ่มถ้า revision ของฐานไม่ตรงกับโค้ด
- **สำรองไฟล์ก่อน upgrade ทุกครั้ง; ย้อนด้วยการกู้สำรอง** ไม่ใช้ downgrade ที่ทำลายข้อมูล
- เทสต์: สร้างจากว่าง, upgrade จาก `0001` ที่มีข้อมูล, เทียบจำนวนแถวและ hash
- บน D1 ต้องตรวจ SQL ที่สร้างก่อนเสมอ (trigger และ batch migration อาจต่างจาก SQLite ในเครื่อง) — **ยังไม่ได้ทดสอบ**

## 7. การสำรองและส่งออก
- สำรองอัตโนมัติด้วย SQLite backup API ก่อน import/migrate และรายวัน เก็บ 30 ชุด พร้อม hash
- ส่งออกเป็น JSON/CSV มีเลขเวอร์ชันโครง สำหรับย้ายระบบ (R20, R22)
- ต้องซ้อมกู้คืนก่อนมีคำตอบจริง (P13)

## 8. ลำดับทำ (หลังอนุมัติ)
1. Alembic + `0001` + สำรองอัตโนมัติ
2. `0002`: หลักฐานผูกเวอร์ชันเอกสาร, backlog แยกจากเวอร์ชัน, reviews
3. releases + holds + รายงานผลกระทบ
4. embeddings (หลังอนุมัติการทดลองค้นด้วยความหมาย)
5. หน้าจอ Knowledge Studio สำหรับผู้เชี่ยวชาญ (แทนการกรอก Excel)

## 9. เรื่องที่ต้องให้ Owner/หน่วยงานตัดสิน
| เรื่อง | ข้อเสนอ |
|---|---|
| ต้องมีผู้ตรวจคนที่สองทุกข้อหรือไม่ | ต้องมี |
| ใครมีสิทธิสั่งเผยแพร่ (release) | หัวหน้าผู้เชี่ยวชาญ ไม่ใช่ผู้พัฒนา |
| เก็บประวัติเนื้อหานานเท่าใด | ถาวร (ไม่มีข้อมูลผู้ใช้) |
