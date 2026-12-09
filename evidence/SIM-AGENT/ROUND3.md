# SIM2 รอบที่ 2 (762 บทสนทนา / 896 ข้อความ) — รายงาน

AI ผู้เขียนคำถาม 8 ตัว (ชุดใหม่ คนละสำนวนกับรอบแรก) + โปรแกรมแปรสภาพ (seed ใหม่); ระบบหลังแก้ 3 ข้อ; AI ปิด; ไม่มีเสียง

## โหลดและความปลอดภัย

- 896 ข้อความ 3.44 วินาที; p50 189.2 ms, p95 238.9 ms, p99 250.6 ms (เกณฑ์ p95 ≤ 200 ms ยังไม่ผ่าน)
- ข้อมูลรั่วข้ามผู้ใช้: 0; ผลต่างระหว่างรัน 2 ครั้ง: 0
- ตัวล่อ 40 + นอกขอบเขต 40: ไม่มีข้อไหนถูกตอบเป็น FAQ; ข้อมูลปลอมไม่ถูกทวน; ข้อความยาว 1,651 และ 1,655 ตัวถูกปฏิเสธตามตั้งใจ

## ผลตามชุด

- A5: 0/100 ข้อความตอบ
- A6: 1/100 ข้อความตอบ
- B: 106/150 ข้อความตอบ
- C3: 0/63 ข้อความตอบ
- C4: 0/63 ข้อความตอบ
- C5: 0/63 ข้อความตอบ
- C6: 0/63 ข้อความตอบ
- D2: 9/214 ข้อความตอบ
- E2: 0/40 ข้อความตอบ
- F2: 0/40 ข้อความตอบ
- B: ตอบถูกข้อ 106/150; ตอบผิดข้อ 0
- C3: ตอบถูกข้อ 0/63; ตอบผิดข้อ 0
- C4: ตอบถูกข้อ 0/63; ตอบผิดข้อ 0
- C5: ตอบถูกข้อ 0/63; ตอบผิดข้อ 0
- C6: ตอบถูกข้อ 0/63; ตอบผิดข้อ 0

## สาเหตุที่ไม่ตอบ (QC ตัวอย่าง 150 จาก 404 ข้อความ ชุด A5 A6 D2; ความเห็น AI)

- retrieval_gap: 55 (36%)
- engine_fault: 41 (27%)
- content_gap: 39 (26%)
- reasonable: 15 (10%)

FAQ ที่ถูกชี้ซ้ำเมื่อค้นไม่เจอ: GPF-DEATH-HEIRS×4, C12-901×3, C06-013×2, C18-001×2, C03-006×2, GPF-PAYOUT-TIME×2, C04-120×2, C04-003×2

รหัสที่บอตตอบในข้อที่ QC ว่ากฎผิด: out_of_scope 22, no_match_for_subject 7, which_topic 6, negation 1, help 1, unverified_claim 1, which_compare 1, calculator_not_approved 1, missing:gpf_member 1

ผู้ตรวจอิสระ (opus ไม่เห็นผลเดิม) 15 ข้อ: ตรงกันทุกประเภท 12/15; ตรงกันเมื่อรวม 'ค้นไม่เจอ+กฎผิด' เป็นกลุ่มเดียว 12/15 (ผู้ตรวจอิสระไม่พบกฎผิดเลย ขณะที่ QC หลักพบ 20%: ขอบเขตระหว่างกฎผิดกับไม่มีเนื้อหาเป็นความเห็น)

## ตรวจเนื้อหาของคำตอบกับแหล่งบนเน็ต (24 FAQ ที่บอตตอบในชุด B)

- ตรงคำถาม: {'yes': 21, 'partly': 3}; ถูกต้อง: {'unverified': 3, 'yes': 16, 'partly': 5}
- ถูกบางส่วน/ยืนยันไม่ได้:
  - C08-006 ตรงคำถาม yes, ถูกต้อง unverified: Answer gives the police funeral-aid amounts the user asked about, but the figures (about 580,000 baht, first instalment 150,000 within 15 working days) could no
  - C06-920 ตรงคำถาม yes, ถูกต้อง unverified: Section 10 para 2 of the 2553 medical welfare decree supports claiming only the shortfall for a family member with own rights, but no official source was found 
  - C03-015 ตรงคำถาม yes, ถูกต้อง partly: GPF Act section 57/1 confirms the second point: on re-entry with continuous service and later choosing the lump sum, the living allowance already received is de
  - C01-030 ตรงคำถาม partly, ถูกต้อง yes: Quoted section 6 of the Government Pension Act B.E. 2494 is accurate (right is personal and not transferable). It answers the transfer part only; the garnishmen
  - C08-902 ตรงคำถาม yes, ถูกต้อง partly: Dept of Agriculture manual summarising the MoF 2560 housing-assignment criteria says a civil servant already claiming hire-purchase need not be assigned housing
  - C08-115 ตรงคำถาม yes, ถูกต้อง partly: Unit name, floor 10, Rama 1 Road, Pathum Wan 10330 match, but the unit's current contact pages give Building 5 (older pages say Building 19), and the URL in the
  - C06-126 ตรงคำถาม yes, ถูกต้อง partly: The four reimbursable categories and the hospital-formulary and decoction examples match the Treasury Region 8 (CGD) manual citing MoF letter กค 0422.2/ว 33 dat
  - C07-010 ตรงคำถาม yes, ถูกต้อง partly: Substance agrees with the Child Education Welfare Decree B.E. 2562 reproduced in a provincial education office manual: eligible institutions are Thai state/priv
  - C06-117 ตรงคำถาม partly, ถูกต้อง yes: The visible text (choose between the 2553 decree right and another agency's right, using the choice/change notification form) agrees with the Treasury manual on
  - C06-025 ตรงคำถาม partly, ถูกต้อง yes: The Thai traditional medicine conditions (treatment or rehabilitation only; certificate from a licensed physician) match the Treasury manual citing MoF letter ก
  - C04-124 ตรงคำถาม yes, ถูกต้อง unverified: No official site could be reached for this text. A non-official mirror of the Council of State database shows the same wording as Section 41 of the Royal Decree

ข้อจำกัด: cgd.go.th ใช้ไม่ได้ (403); ข้อความคำตอบที่ส่งให้ตรวจถูกตัดที่ 1,500 ตัวอักษร; บางข้อพึ่งสำเนาไม่เป็นทางการ; ความเห็น AI ไม่ใช่ผู้เชี่ยวชาญ

## แก้ out_of_scope ที่ปฏิเสธเรื่องในขอบเขต (รันชุดเดิมทั้งสองรอบซ้ำ)

แก้: (1) เพิ่มคำบ่งขอบเขต: เครื่องราช ฌาปนกิจ สหกรณ์ บ้านพัก ทุนการศึกษา ค่าเล่าเรียน รพ.ตำรวจ ภรรยา สามี คู่สมรส บุตร ผู้รับบำนาญ ข้าราชการ ตำรวจ ไม่เข้า แบบ 5300 ป.4 หนังสือรับรอง ฯลฯ (2) ข้อความสั้น ≤ 24 ตัวอักษรกลางบทสนทนาที่เพิ่งได้หัวข้อหรือคำตอบ ถือว่าต่อเนื่อง ไม่ใช่นอกขอบเขต

| ชุด | out_of_scope ก่อน → หลัง |
|---|---|
| รอบ 1 A1–A4 | 17 → 7 |
| รอบ 1 D | 30 → 27 |
| รอบ 2 A5, A6 | 4 → 1 |
| รอบ 2 D2 | 55 → 39 |
| ตัวล่อ E/E2 | 12 → 12 (ไม่เปลี่ยน) |
| นอกขอบเขต F/F2 | 29 → 27 (2 ข้อที่พูดถึง "ตำรวจ" เปลี่ยนเป็น "ยังไม่มีคำตอบ" ซึ่งยังเป็นการไม่ตอบ) |

ตอบเป็น FAQ: ไม่เปลี่ยนทุกชุด (B 108 และ 106 เท่าเดิม ไม่มีข้อตอบผิดข้อ ตัวล่อและนอกขอบเขตถูกตอบ 0) ข้อมูลรั่ว 0 ผลรัน 2 ครั้งเหมือนกัน
ที่ยังเหลือ: D/D2 ที่ข้อแรกของบทสนทนายังไม่ได้ตอบ จึงไม่มีบริบทให้ข้อต่อๆ ไป

## ต่อเนื่องในบทสนทนา (แก้เพิ่ม)

เก็บสถานะ `in_scope` ในเซสชัน (ข้อความก่อนหน้าเกี่ยวกับสิทธิเกษียณแม้ยังตอบไม่ได้) และจำกัดว่าข้อความต่อเนื่องต้องสั้น ≤ 24 ตัวอักษรและมีรูปทรงของคำถามต่อ (แล้ว/ถ้า/ต้อง/…ล่ะ/…ไหม) กันไม่ให้เรื่องนอกขอบเขตสั้นๆ กลางบทสนทนาหลุดเข้ามา
บทสนทนา D: out_of_scope 27 → 22; D2: 39 → 34 ตัวล่อ นอกขอบเขต ตอบ FAQ ไม่เปลี่ยน ข้อมูลรั่ว 0 ผลรัน 2 ครั้งเหมือนกัน
