# Use case ของเจ้าหน้าที่สวัสดิการ: การจัดการ FAQ

เอกสารนี้ตอบว่า "เจ้าหน้าที่สวัสดิการต้องทำอะไรกับ FAQ บ้าง และระบบรองรับถึงไหนแล้ว"
ต่างจาก `ssot/use_cases.yaml` (UC01–UC40) ที่เป็นของผู้ใช้ที่ถามบอท รหัสของเอกสารนี้ขึ้นต้นด้วย **SU**
เทสต์อัตโนมัติ `tests/test_staff_use_cases.py` ตรวจว่า use case ที่บอกว่า "ทำแล้ว" มีเทสต์อ้างถึง และเทสต์นั้นมีอยู่จริง

## ผู้เกี่ยวข้อง
| ผู้กระทำ | บทบาทในระบบ | ทำอะไร |
|---|---|---|
| เจ้าหน้าที่สวัสดิการ (ผู้เขียน) | `writer` | เขียน แก้ ค้นหา FAQ |
| ผู้ตรวจ | `reviewer` | อนุมัติหรือส่งกลับ เลิกใช้ นำกลับมาใช้ |
| หัวหน้าผู้ตรวจ | `head` | เผยแพร่ รับรองเอกสาร จัดการบัญชี |
| ผู้ดูแลเครื่อง | (ไม่มีบทบาท ใช้คำสั่งที่เครื่อง) | กู้รหัสผ่านหัวหน้า ปรับค่า ทดลองกับสำเนา |
| ผู้ใช้บอท (ตำรวจ/ผู้เกษียณ) | — | ได้รับคำตอบที่เผยแพร่แล้วเท่านั้น (อยู่ใน UC01–UC40) |

**หลักเดียวที่ทุก use case ยึด:** ผู้เขียนเขียน คนละคนตรวจ หัวหน้าเผยแพร่ โปรแกรมและ AI ไม่เขียนคำตอบและไม่อนุมัติแทนใคร

```mermaid
flowchart LR
  W[เจ้าหน้าที่ ผู้เขียน] --> A1(SU06 ค้นหา)
  W --> A2(SU08 เพิ่มคำถาม)
  W --> A3(SU09 แก้ไข)
  W --> A4(SU11 ตรวจร่างโปรแกรม)
  R[ผู้ตรวจ] --> B1(SU12 อนุมัติ/ส่งกลับ)
  R --> B2(SU15 เลิกใช้/กู้คืน)
  H[หัวหน้า] --> C1(SU13 รับรองเอกสาร)
  H --> C2(SU14 เผยแพร่)
  H --> C3(SU04 จัดการบัญชี)
  O[ผู้ดูแลเครื่อง] --> D1(SU05 กู้รหัสผ่าน)
  O --> D2(SU19 ตั้งค่า)
  O --> D3(SU20 ทดลองกับสำเนา)
  W --> A6(SU22 เพิ่มเอกสารกฎหมาย)
  W --> A5(SU25 ดูคำถามที่ยังไม่มี FAQ)
```

## วงจรของ FAQ หนึ่งข้อ
```mermaid
stateDiagram-v2
  [*] --> question: SU08 เพิ่มคำถาม
  question --> expert_draft: SU09 เขียนคำตอบและหลักฐาน
  test_draft --> expert_draft: SU11 คนตรวจ แก้ และบันทึก
  expert_draft --> reviewed: SU12 ผู้ตรวจอนุมัติ (คนละคน)
  expert_draft --> returned: SU12 ส่งกลับ
  returned --> expert_draft: SU09 แก้แล้วบันทึก
  reviewed --> published: SU14 หัวหน้าเผยแพร่ (เอกสารต้องรับรองแล้ว)
  published --> expert_draft: SU09 แก้ = เวอร์ชันใหม่ (ฉบับเผยแพร่ยังใช้อยู่)
  expert_draft --> held: SU15 เลิกใช้
  published --> held: SU15 เลิกใช้
  held --> expert_draft: SU15 กู้คืน
```

---

## กลุ่ม ก. เข้าใช้งานและบัญชี

### SU01 เข้าสู่ระบบ
**ผู้กระทำ:** ทุกบทบาท · **เป้าหมาย:** เข้าใช้หน้าจัดการด้วยชื่อของตน เพื่อให้บันทึกได้ว่าใครเขียนใครตรวจ
**ขั้นตอน:** เปิดหน้า (ดับเบิลคลิก `studio.cmd`) → ใส่ชื่อและรหัสผ่าน → เห็นรายการ FAQ
**ทางเลือก/ข้อผิดพลาด:** ชื่อหรือรหัสผิดหรือบัญชีถูกปิด → ข้อความเดียวกันทุกกรณี (ไม่บอกว่าผิดที่ไหน); ผิด 5 ครั้ง → รอ 1 นาที; ไม่ได้ใช้นาน 8 ชั่วโมง → ให้เข้าใหม่
**กติกา:** รหัสผ่านเก็บเป็นแฮช; หน้าอื่นทุกหน้าใช้ไม่ได้ถ้ายังไม่เข้าสู่ระบบ
**สถานะ:** ทำแล้ว
**ทดสอบ:** `tests/test_staff.py::test_sign_in_checks_the_password_and_waits_after_repeated_mistakes` · `tests/test_studio_api.py::test_nothing_is_open_without_signing_in_and_the_meta_says_what_to_show` · `web/tests/screen.test.js::sends a person who is not signed in to the sign-in page, and in after the right password`

### SU02 ตั้งค่าครั้งแรก
**ผู้กระทำ:** ผู้ดูแลเครื่อง หรือหัวหน้าคนแรก · **เป้าหมาย:** สร้างบัญชีหัวหน้าผู้ตรวจ ตอนที่ยังไม่มีบัญชีใดเลย
**ขั้นตอน:** เปิดหน้าครั้งแรก → ระบบแสดงฟอร์ม "สร้างบัญชีหัวหน้า" → ใส่ชื่อ รหัสผ่านสองครั้ง → เข้าใช้ได้ทันที
**ข้อผิดพลาด:** รหัสสั้นกว่า 8 ตัวหรือสองครั้งไม่ตรง → ไม่สร้าง; มีบัญชีแล้ว → ฟอร์มนี้ใช้ไม่ได้อีก
**สถานะ:** ทำแล้ว
**ทดสอบ:** `tests/test_staff.py::test_the_first_account_is_the_head_and_set_up_works_only_once` · `web/tests/screen.test.js::the very first visit creates the head account (two matching passwords)`

### SU03 เปลี่ยนรหัสผ่านของตัวเอง
**ขั้นตอน:** เมนู "เปลี่ยนรหัสผ่าน" → ใส่รหัสเดิมและรหัสใหม่สองครั้ง · **ข้อผิดพลาด:** รหัสเดิมผิด → ไม่เปลี่ยน
**สถานะ:** ทำแล้ว
**ทดสอบ:** `tests/test_studio_api.py::test_a_person_changes_their_own_password` · `web/tests/screen.test.js::needs the old one and two matching new ones`

### SU04 หัวหน้าจัดการบัญชี
**ผู้กระทำ:** หัวหน้า · **เป้าหมาย:** ให้คนใหม่เข้าใช้ ปรับสิทธิ์ ตั้งรหัสให้คนที่ลืม ปิดบัญชีคนที่ย้ายงาน
**ขั้นตอน:** เมนู "บัญชี" → เพิ่มชื่อ บทบาท รหัสผ่านเริ่มต้น / เปลี่ยนบทบาทในรายการ / ตั้งรหัสใหม่ / ปิด-เปิดบัญชี
**กติกา:** ต้องมีหัวหน้าอย่างน้อย 1 คนเสมอ; บัญชีที่ปิดหรือถูกลดสิทธิ์มีผลทันที แม้กำลังใช้งานอยู่; คนอื่นที่ไม่ใช่หัวหน้าเข้าหน้านี้ไม่ได้
**สถานะ:** ทำแล้ว
**ทดสอบ:** `tests/test_staff.py::test_only_the_head_manages_accounts` · `tests/test_staff.py::test_there_is_always_a_head_and_a_closed_account_cannot_sign_in` · `tests/test_studio_api.py::test_a_changed_or_closed_account_takes_effect_at_once` · `web/tests/screen.test.js::adds an account, changes a role, and the last head cannot be closed`

### SU05 กู้รหัสผ่านของหัวหน้า
**ผู้กระทำ:** ผู้ดูแลเครื่อง · **เมื่อ:** หัวหน้าลืมรหัสเอง ไม่มีหัวหน้าคนอื่นช่วย
**ขั้นตอน:** รัน `scripts/staff.py reset ชื่อ` ที่เครื่อง → พิมพ์รหัสใหม่ที่ช่องซ่อน (ไม่ใส่ในคำสั่ง)
**สถานะ:** ทำแล้ว (ตัวคำสั่ง) · ยังไม่มีเทสต์อัตโนมัติของตัวสคริปต์ มีเพียงเทสต์ว่าสคริปต์โหลดได้ (`tests/test_scripts_load.py`)
**ทดสอบ:**

---

## กลุ่ม ข. จัดการเนื้อหา FAQ

### SU06 ค้นหาและกรองรายการ แบ่งตามประเภทสวัสดิการ
**เป้าหมาย:** หาข้อที่ต้องทำต่อ เช่น "ร่างที่รอตรวจของสวัสดิการรักษาพยาบาล" หรือ "ข้อที่ยังไม่มีคำตอบของภาษี"
**ขั้นตอน:** หน้ารายการแสดง FAQ เป็นตาราง (คอลัมน์ รหัส / คำถาม / ประเภทสวัสดิการ / สถานะ / เวอร์ชัน / บอทตอบ) แบ่งหน้าที่เซิร์ฟเวอร์ (10/25/50/100 ข้อต่อหน้า ขอได้ไม่เกิน 200) หน้าจอถือเฉพาะหน้าที่แสดง → เลือก "ประเภทสวัสดิการ" ในกล่องเลือก (21 ประเภท เช่น บำเหน็จบำนาญ กองทุน กบข. บำเหน็จดำรงชีพ รักษาพยาบาล การศึกษาบุตร ภาษี ทุกตัวเลือกบอกจำนวนข้อ) → กดป้ายสถานะเพื่อกรองต่อ (จำนวนในป้ายตามประเภทที่เลือก) → พิมพ์คำหรือรหัสเพื่อค้นหา
**กติกา:** ฐานข้อมูลเป็นผู้กรอง นับ และแบ่งหน้า ผ่านตารางสถานะ FAQ (read model) กับ index ที่ออกแบบตามคำค้น งานของหนึ่งหน้าจึงไม่ขึ้นกับจำนวน FAQ ทั้งหมด (วัดที่ 20,000 ข้อ: evidence/PERF-LIST/REPORT.md); ตารางเลื่อนซ้ายขวาในกรอบของตัวเองเมื่อหน้าจอแคบ (หน้าไม่ล้น) คอลัมน์สั้นอยู่บรรทัดเดียว คอลัมน์คำถามกว้างพอให้อ่าน; หน้าที่ขอดูที่ไม่มีแล้วแสดงหน้าสุดท้าย; จำนวนในแต่ละตัวเลือกบอกว่าถ้าเลือกแล้วจะเห็นกี่ข้อ (ตามคำค้นและสถานะที่ใช้อยู่); ที่อยู่หน้าเว็บจำที่เลือกไว้ จึงกลับมาหน้าเดิมหรือส่งลิงก์ให้เพื่อนร่วมงานได้; ประเภทของแต่ละข้อมาจากรหัสหมวด (ไม่ต้องกรอกซ้ำ)
**สถานะ:** ทำแล้ว
**ทดสอบ:** `tests/test_studio.py::test_the_list_is_divided_by_kind_of_welfare_and_each_count_says_what_it_would_show` · `web/tests/screen.test.js::shows every FAQ with its stage and filters by search and by stage` · `web/tests/screen.test.js::offers each kind with its count, filters to one, and keeps the choice in the address` · `web/tests/screen.test.js::opening the list at an address that names a kind shows that kind only` · `web/tests/screen.test.js::scrolls sideways inside its own frame and has a column for each fact` · `web/tests/screen.test.js::shows one page at a time, moves between pages, and keeps the page in the address` · `web/tests/screen.test.js::page buttons never exceed seven and show where the gaps are` · `tests/test_faq_status.py::test_the_read_model_equals_the_slow_computation_after_every_kind_of_change` · `tests/test_faq_status.py::test_a_page_is_filtered_counted_and_clamped_by_the_database` · `tests/test_faq_status.py::test_the_studio_asks_for_pages_and_refuses_what_it_will_not_give` · `tests/test_faq_status.py::test_the_queries_use_their_indexes_and_never_sort_or_scan_for_a_page` · `web/tests/screen.test.js::the screen holds only the page it shows and asks the server for the next one` · `web/tests/screen.test.js::a new filter asks for page 1 again`

### SU07 ดูรายละเอียดและสิ่งที่ผู้ใช้จะเห็น
**ขั้นตอน:** เปิดข้อ → เห็นสถานะ ผู้เขียน ผู้ตรวจ คำตอบ หลักฐาน และกล่อง "ผู้ใช้จะเห็น" (ประโยคสั้นถ้ามี ไม่เช่นนั้นทั้งคำตอบ)
**สถานะ:** ทำแล้ว (ส่วนแสดงตัวอย่างเป็นข้อความธรรมดา ยังไม่ใช่รูปการ์ด LINE)
**ทดสอบ:** `tests/test_studio_api.py::test_the_samples_the_app_is_built_on_have_the_shape_of_the_real_api`

### SU08 เพิ่มคำถามใหม่
**ผู้กระทำ:** เจ้าหน้าที่ (ผู้เขียน) · **เป้าหมาย:** เพิ่มคำถามที่ผู้ใช้ถามบ่อยและยังไม่มีในระบบ
**ขั้นตอน:** "+ เพิ่มคำถาม" → เลือกหมวด → กรอก 4 ช่อง (คำถาม+คำถามแบบอื่น / คำตอบ / หลักฐาน: เอกสาร หน้า/มาตรา ข้อความอ้างอิง / ใช้กับใคร) → บันทึก
**ทางเลือก:** บันทึกเฉพาะคำถามโดยยังไม่มีคำตอบได้ (รอเขียนทีหลัง)
**ข้อผิดพลาด:** ระบบเตือนถ้ามีคำถามคล้ายกันอยู่แล้ว ให้ตรวจและติ๊กยืนยันก่อน; ไม่ใส่คำถาม/ไม่เลือกหมวด/หลักฐานไม่ครบ 3 ช่อง → ไม่บันทึกและบอกเหตุผลเป็นภาษาไทย
**กติกา:** รหัสใหม่ออกให้เอง (หมวด-901 ขึ้นไป); คำตอบเก็บตามที่พิมพ์ทุกตัวอักษร ไม่มี AI เขียนหรือแก้
**สถานะ:** ทำแล้ว
**ทดสอบ:** `tests/test_studio.py::test_create_edit_approve_publish_retire_and_restore` · `tests/test_studio.py::test_mistakes_save_nothing_and_are_explained` · `tests/test_studio_api.py::test_the_app_writes_through_the_same_rules` · `web/tests/screen.test.js::a new question is saved and the page moves to it` · `web/tests/screen.test.js::a missing question is explained and nothing leaves the page` · `web/tests/screen.test.js::a question like an existing one is warned about before it is added twice`

### SU09 แก้คำตอบ หลักฐาน หรือคำถามแบบอื่น
**เป้าหมาย:** ปรับถ้อยคำ แก้ให้ตรงระเบียบใหม่ เพิ่มวิธีถามแบบอื่น
**ขั้นตอน:** เปิดข้อ → แก้ → บันทึก → เกิด**เวอร์ชันใหม่** รอผู้ตรวจ (เวอร์ชันเก่ายังอยู่)
**กติกา:** ผู้ใช้ยังเห็นฉบับที่เผยแพร่ไว้ จนกว่าเวอร์ชันใหม่จะผ่านและเผยแพร่; ถ้ามีคนแก้ข้อเดียวกันไปก่อน ระบบไม่ให้เขียนทับเงียบๆ; ออกจากหน้าที่ยังไม่บันทึก ระบบเตือน; ประโยคสั้นต้องคัดจากคำตอบตรงตัว
**สถานะ:** ทำแล้ว
**ทดสอบ:** `tests/test_studio.py::test_create_edit_approve_publish_retire_and_restore` · `tests/test_studio.py::test_a_second_editor_cannot_silently_overwrite` · `web/tests/screen.test.js::asks before leaving a page with typed changes`

### SU10 ปรับตามการอ้างอิงหลายแห่ง
**เป้าหมาย:** ข้อเดียวอ้างหลายมาตราหรือหลายเอกสาร **ขั้นตอน:** ปุ่ม "+ เพิ่มหลักฐาน" ใส่ได้ไม่จำกัดจำนวน แต่ละอันมีเอกสาร หน้า/มาตรา ข้อความ
**สถานะ:** ทำแล้ว (อยู่ในการบันทึกของ SU08/SU09 ไม่มีเทสต์แยก)
**ทดสอบ:** `tests/test_studio_api.py::test_the_samples_the_app_is_built_on_have_the_shape_of_the_real_api`

### SU11 ตรวจร่างที่โปรแกรมคัดมาจากเอกสาร
**บริบท:** ตอนนี้มีร่างทดสอบจากตัวบท 284 ข้อ ที่โปรแกรมคัดข้อความตรงตัวมา ยังไม่มีใครตรวจ
**ขั้นตอน:** เปิดข้อ (ป้าย "ร่างทดสอบ") → อ่านเทียบเอกสาร แก้ให้ถูกและให้เป็นภาษาคน → บันทึก (เจ้าหน้าที่กลายเป็นผู้เขียน) → ส่งต่อให้ผู้ตรวจ
**กติกา:** ร่างของโปรแกรมอนุมัติตรงๆ ไม่ได้ ต้องมีคนบันทึกก่อน เพื่อให้มี "ผู้เขียน" ที่เป็นคนจริง
**สถานะ:** ทำแล้ว
**ทดสอบ:** `tests/test_studio.py::test_a_program_draft_needs_a_person_before_approval`

### SU12 อนุมัติหรือส่งกลับ
**ผู้กระทำ:** ผู้ตรวจ (คนละคนกับผู้เขียน) · **ขั้นตอน:** เปิดข้อที่รอตรวจ → เทียบกับเอกสาร → "อนุมัติ" หรือ "ส่งกลับแก้"
**กติกา:** ผู้เขียนอนุมัติงานตัวเองไม่ได้; อนุมัติต้องมีหลักฐานครบ; ถ้ามีคนแก้ไปแล้วระหว่างที่เปิดอยู่ ระบบให้เปิดหน้าใหม่ (ไม่อนุมัติเวอร์ชันที่ไม่ได้อ่าน)
**สถานะ:** ทำแล้ว
**ทดสอบ:** `tests/test_studio.py::test_each_role_can_do_only_what_it_is_for` · `tests/test_studio.py::test_create_edit_approve_publish_retire_and_restore` · `tests/test_studio_api.py::test_roles_are_enforced_by_the_server_not_the_screen` · `web/tests/screen.test.js::the writer cannot approve their own work, another person can, and publishing waits for the head and the document`

### SU13 รับรองว่าเอกสารอ้างอิงเป็นฉบับปัจจุบัน
**ผู้กระทำ:** หัวหน้า · **เป้าหมาย:** ยืนยันว่ากฎหมาย/ระเบียบที่ใช้อ้างยังบังคับใช้ จึงจะเผยแพร่คำตอบที่อ้างถึงได้
**ขั้นตอน:** เมนู "เอกสาร" → ดูสถานะ → "รับรอง" (มีหน้ายืนยัน)
**สถานะ:** ทำแล้ว (รับรองได้ เพิ่มเอกสารใหม่ได้ที่ SU22) · **ยังไม่ทำ:** ทำเครื่องหมาย "ถูกแทนที่/ยกเลิก" ดู SU23
**ทดสอบ:** `web/tests/screen.test.js::lists documents and the head certifies one; a reviewer sees no certify button` · `tests/test_studio_api.py::test_roles_are_enforced_by_the_server_not_the_screen`

### SU14 เผยแพร่ให้ผู้ใช้จริง
**ผู้กระทำ:** หัวหน้า · **เงื่อนไข:** อนุมัติแล้ว เอกสารอ้างอิงทุกฉบับรับรองแล้ว
**ขั้นตอน:** เปิดข้อที่ "ตรวจผ่าน รอเผยแพร่" → "เผยแพร่ให้ผู้ใช้" → ยืนยัน
**ข้อผิดพลาด:** ติดข้อใดบอกเป็นภาษาไทย เช่น "เอกสารอ้างอิงยังไม่ได้รับรอง" ผู้ตรวจเผยแพร่เองไม่ได้
**สถานะ:** ทำแล้ว
**ทดสอบ:** `tests/test_studio.py::test_create_edit_approve_publish_retire_and_restore` · `tests/test_studio.py::test_each_role_can_do_only_what_it_is_for`

### SU15 เลิกใช้และนำกลับมาใช้
**ผู้กระทำ:** ผู้ตรวจ ขึ้นไป · **เมื่อ:** พบว่าข้อใดผิดหรือล้าสมัยและต้องหยุดตอบทันที
**ขั้นตอน:** "เลิกใช้ข้อนี้" (มีหน้ายืนยัน) → บอทหยุดตอบข้อนี้ทันที; ภายหลัง "นำกลับมาใช้" ได้
**สถานะ:** ทำแล้ว
**ทดสอบ:** `tests/test_studio.py::test_create_edit_approve_publish_retire_and_restore` · `web/tests/screen.test.js::a retired FAQ can be brought back`

### SU16 ทำเป็นชุดใหญ่ใน Excel
**เมื่อ:** มีหลายสิบข้อพร้อมกัน เช่น ผู้เชี่ยวชาญนั่งตรวจรวดเดียว
**ขั้นตอน:** `export_faq.cmd` → แก้ในตาราง เปลี่ยนช่องสถานะ บันทึก CSV UTF-8 → `import_faq.cmd` รายงานผลภาษาไทยว่าข้อไหนผ่าน/ติดอะไร
**กติกา:** แถวที่ไม่ได้เปลี่ยนสถานะไม่ถูกอ่าน; นำเข้าอนุมัติได้ แต่**ไม่เผยแพร่** (ต้องทำที่ SU14); สำรองฐานข้อมูลก่อนทุกครั้ง
**สถานะ:** ทำแล้ว (ทางเลือกสำหรับงานชุดใหญ่ ไม่ผ่านการล็อกอินของหน้าจอ ใช้ได้เฉพาะผู้ที่ถึงเครื่อง)
**ทดสอบ:** `tests/test_expert_sheet.py::test_what_a_person_did_not_touch_is_not_read` · `tests/test_expert_sheet.py::test_an_approved_row_comes_back_exactly_and_says_what_still_blocks_publishing` · `tests/test_expert_sheet.py::test_mistakes_are_named_in_thai_and_nothing_of_that_item_is_written` · `tests/test_expert_sheet.py::test_cells_a_spreadsheet_would_treat_as_formulas_are_protected`

### SU17 ชุดนำร่อง 50 ข้อ
**เป้าหมาย:** เลือกข้อที่ถูกถามบ่อยให้ผู้เชี่ยวชาญตรวจก่อน พร้อมข้อสังเกตว่าแต่ละข้อต้องระวังอะไร
**ขั้นตอน:** แก้รายการใน `docs/knowledge/pilot50.txt` → `expert_sheet.py export --list` ได้ตารางเรียงตามที่เลือก มีช่อง "ข้อควรตรวจ"
**สถานะ:** ทำแล้ว
**ทดสอบ:** `tests/test_expert_sheet.py::test_a_listed_pack_keeps_its_order_notes_and_still_imports`

---

## กลุ่ม ค. การดูแลระบบ

### SU18 บอทใช้ข้อมูลที่แก้แล้วทันที
**เป้าหมาย:** ไม่ต้องให้ใครรีสตาร์ตบอทหลังแก้ FAQ **ผลที่เห็น:** หลังบันทึกหรือเผยแพร่ ผู้ใช้ที่ถามหลังจากนั้นได้ข้อมูลล่าสุด (ดัชนีค้นหาสร้างใหม่เองในเสี้ยววินาที)
**สถานะ:** ทำแล้ว
**ทดสอบ:** `tests/test_studio.py::test_create_edit_approve_publish_retire_and_restore`

### SU19 ปรับค่าของหน้าจัดการ
**ผู้กระทำ:** ผู้ดูแลเครื่อง · พอร์ต (`studio.port`) และชื่อหัวหน้าจอ (`studio.title`) ตั้งผ่านศูนย์ตั้งค่า (`--admin`: `config.set studio.port=...`) มีผลเมื่อเปิดหน้าใหม่
**สถานะ:** ทำแล้ว (ตั้งได้ ยังไม่มีเทสต์เฉพาะค่านี้นอกจากเทสต์ทดลองที่ใช้ค่าพอร์ตแยก)
**ทดสอบ:** `tests/test_trial.py::test_the_sandbox_is_a_copy_with_practice_material_and_its_own_accounts`

### SU20 ทดลองใช้กับสำเนา
**เป้าหมาย:** ให้เจ้าหน้าที่ฝึกหรือเป็นผู้ทดสอบความง่ายได้ โดยไม่แตะข้อมูลจริง
**ขั้นตอน:** `scripts/trial.py prepare` → `trial.cmd` (พอร์ต 8766 หัวหน้าจอบอกว่าเป็นสำเนา) → จดผลใน `observations.csv` → `trial.py report` สรุปเทียบเกณฑ์ ดู `docs/knowledge/USABILITY_TRIAL.md`
**สถานะ:** ทำแล้ว (ชุดเครื่องมือ) · ผลทดลองกับคนจริง **ยังไม่ได้ทำ**
**ทดสอบ:** `tests/test_trial.py::test_a_sheet_is_made_for_every_person_and_task` · `tests/test_trial.py::test_the_summary_judges_against_the_targets_and_ignores_empty_rows`

### SU21 หมดเวลาหรือถูกปิดบัญชีระหว่างใช้งาน
**พฤติกรรม:** ถ้าเซสชันหมด (8 ชั่วโมงไม่ใช้) หรือบัญชีถูกปิด การกระทำถัดไปจะพากลับหน้าเข้าสู่ระบบ ไม่เสียข้อมูลฝั่งเซิร์ฟเวอร์
**สถานะ:** ทำแล้ว
**ทดสอบ:** `tests/test_studio_api.py::test_a_changed_or_closed_account_takes_effect_at_once` · `tests/test_studio_api.py::test_sessions_cookie_csrf_and_sign_out` · `web/tests/screen.test.js::signing out returns to the sign-in page`

---

## กลุ่ม ง. ที่เจ้าหน้าที่ต้องการแต่ยังไม่มีในหน้าจอ (ช่องว่าง)

เรียงตามที่ผมเห็นว่าช่วยงานจริงมากที่สุด ทุกข้อเป็นข้อเสนอ รออนุมัติก่อนทำ (SU22 และ SU25 ทำแล้ว ยังอยู่กลุ่มนี้เพื่อคงเลขเดิม)

### SU22 เพิ่มเอกสารกฎหมายใหม่เข้าระบบ
**ผู้กระทำ:** เจ้าหน้าที่ขึ้นไป (รับรองเป็นของหัวหน้า SU13) · **เป้าหมาย:** นำกฎหมายหรือระเบียบฉบับใหม่เข้าระบบเอง เพื่อใช้เป็นหลักฐานอ้างอิงของ FAQ โดยไม่ต้องให้ผู้พัฒนาทำ
**ขั้นตอน:** เมนู "เอกสาร" → ฟอร์ม "เพิ่มเอกสารใหม่" → ใส่ชื่อ (และหน่วยงานที่ออก ถ้ามี) → เลือกไฟล์ข้อความ .txt หรือวางข้อความ → ดูตัวอย่างข้อความที่จะบันทึก (ตรวจว่าภาษาไทยไม่เพี้ยน) → "เพิ่มเอกสาร"
**ผลลัพธ์:** เอกสารขึ้นในรายการด้วยสถานะ "ยังไม่ได้รับรอง" และเลือกเป็นหลักฐานในฟอร์ม FAQ ได้ทันที แต่คำตอบที่อ้างเอกสารนี้**เผยแพร่ไม่ได้** จนกว่าหัวหน้าจะรับรอง (SU13)
**ข้อผิดพลาดที่ระบบกัน (ไม่เก็บอะไรเลย และบอกเป็นภาษาไทย):** ไม่มีชื่อ; ข้อความสั้นกว่า 50 ตัวอักษร; ไฟล์ไม่ใช่ข้อความ (เช่น PDF หรือรูป); ไฟล์ไม่ใช่ UTF-8; ข้อความเสียหายจากการคัดลอก PDF (มีอักขระแปลกปลอม); ใหญ่เกิน 2 MB; ชื่อซ้ำ; ข้อความเหมือนเอกสารที่มีอยู่แล้วทุกตัวอักษร
**กติกา:** ข้อความเก็บเป็นไฟล์ในเครื่องนี้เท่านั้น (ไม่ส่งออก) พร้อมค่าแฮช; รหัสเอกสารมาจากข้อความ ข้อความเดียวกันจึงเพิ่มซ้ำสองชื่อไม่ได้; บันทึกชื่อผู้เพิ่ม
**ข้อจำกัด:** รับเฉพาะไฟล์ข้อความ ไม่อ่าน PDF หรือรูป (ต้องคัดข้อความมาก่อน); เอกสารที่ชื่อซ้ำกับของเดิมถือเป็น "ฉบับใหม่ของเอกสารเดิม" ซึ่งยังไม่รองรับในหน้านี้ (ดู SU23); ระบบยังไม่ตรวจว่า "ข้อความอ้างอิง" ใน FAQ ปรากฏตรงตัวในเอกสารนี้หรือไม่ (ข้อเสนอต่อยอดที่ควรทำ)
**สถานะ:** ทำแล้ว
**ทดสอบ:** `tests/test_documents.py::test_a_document_is_kept_as_a_file_and_listed_as_not_yet_certified` · `tests/test_documents.py::test_what_cannot_be_a_document_is_refused_and_nothing_is_kept` · `tests/test_documents.py::test_the_same_title_or_the_same_text_cannot_be_added_twice` · `tests/test_documents.py::test_only_signed_in_staff_may_add_and_a_missing_store_is_said` · `tests/test_documents.py::test_an_answer_citing_a_new_document_publishes_only_after_the_head_certifies_it` · `tests/test_studio_api.py::test_a_document_is_added_through_the_app_even_when_large_but_not_by_a_stranger` · `web/tests/screen.test.js::a writer pastes the text, sees a preview, and the new document waits for the head to certify it` · `web/tests/screen.test.js::too short a text and a repeated title are explained and nothing is added`

### SU23 เมื่อเอกสารถูกแทนที่หรือยกเลิก  [ลำดับ 1]
**ปัญหา:** ระบบหลังบ้านพักข้อที่อ้างเอกสารนั้นให้อัตโนมัติ และบอกรายการที่ต้องทบทวน แต่หน้าจอยังไม่มีปุ่มและรายงาน
**ข้อเสนอ:** หน้า "เอกสาร" มีปุ่ม "ทำเครื่องหมายว่าถูกแทนที่/ยกเลิก" พร้อมแสดงรายการ FAQ ที่ได้รับผลกระทบเพื่อไปตรวจต่อ (รายการที่ถูกพักเข้ากลุ่ม "พักใช้")
**สถานะ:** ยังไม่ทำ (บางส่วนทำที่หลังบ้านแล้ว)
**ทดสอบ:**

### SU24 ย้อนการเผยแพร่  [ลำดับ 2]
**ปัญหา:** ถ้าเผยแพร่ผิดทั้งชุด ต้องรันคำสั่ง `knowledge.py rollback` ที่เครื่อง
**ข้อเสนอ:** หน้า "ประวัติการเผยแพร่" ของหัวหน้า แสดงรอบที่เผยแพร่ ใคร เมื่อไร เปลี่ยนอะไร และปุ่ม "ย้อนกลับไปรอบก่อน"
**สถานะ:** ยังไม่ทำ (บางส่วนทำที่หลังบ้านแล้ว)
**ทดสอบ:**

### SU25 ดูคำถามที่ผู้ใช้ถามแต่บอทตอบไม่ได้
**ผู้กระทำ:** เจ้าหน้าที่ขึ้นไป · **เป้าหมาย:** รู้ว่าควรเขียน FAQ อะไรเพิ่ม และข้อไหนควรเพิ่ม "คำถามแบบอื่น" เพื่อให้บอทหยิบถูก
**ขั้นตอน:** เมนู "คำถามที่ยังไม่มี FAQ" → เลือกประเภท (ไม่มี FAQ ตอบ / บอทต้องถามกลับ) และช่วงวัน (7/30/90) → เห็นกลุ่มคำถามที่คล้ายกัน เรียงตามจำนวนครั้งที่ถาม
- ถ้ามี FAQ ที่ใกล้เคียงอยู่แล้ว (ทุกสถานะรวมข้อที่ยังไม่มีคำตอบ) → ปุ่ม "เปิดข้อนั้น แล้วเพิ่มเป็นคำถามแบบอื่น" เปิดข้อนั้นโดยใส่ถ้อยคำของผู้ใช้ในช่อง "คำถามแบบอื่น" ให้ตรวจ
- ถ้าไม่มี → ปุ่ม "สร้าง FAQ จากคำถามนี้" เปิดฟอร์มเพิ่มคำถามโดยกรอกคำถามให้ ส่วนคำตอบและหลักฐานเจ้าหน้าที่เขียนเอง
**กติกา:** ไม่แสดงและไม่ส่งออกว่าใครถาม (ไม่มี user key ไม่มี LINE ID); ข้อความเลขยาวและเบอร์โทรถูกปิดไว้แล้วตอนบันทึก; ไม่มี AI เขียนคำตอบ; ข้อความที่เติมให้เป็นเพียงร่างในฟอร์ม ไม่บันทึกจนกว่าเจ้าหน้าที่กด "บันทึก"
**ข้อจำกัด:** ข้อความอิสระของผู้ใช้อาจมีข้อมูลส่วนบุคคลที่ระบบจับไม่ได้ (เช่น ชื่อ) หน้าจอจึงเตือนไม่ให้คัดลอกไปใส่ FAQ; การจัดกลุ่มใช้ความคล้ายของตัวอักษร ยังไม่ได้ปรับเกณฑ์กับข้อมูลจริงจำนวนมาก (ตอนนี้มีข้อมูลจริงเพียงไม่กี่รายการ)
**สถานะ:** ทำแล้ว
**ทดสอบ:** `tests/test_insight.py::test_similar_questions_are_one_group_and_the_most_asked_comes_first` · `tests/test_insight.py::test_a_group_names_the_closest_faq_so_staff_look_there_before_writing_a_new_one` · `tests/test_insight.py::test_nothing_that_says_who_asked_is_returned` · `tests/test_insight.py::test_the_window_and_the_kind_decide_what_is_listed` · `tests/test_insight.py::test_who_may_look_and_what_is_a_bad_request` · `tests/test_studio_api.py::test_the_samples_the_app_is_built_on_have_the_shape_of_the_real_api` · `web/tests/screen.test.js::lists groups with how often they were asked, and the closest existing FAQ when there is one` · `web/tests/screen.test.js::a question with no close FAQ opens a new one with the words of the user filled in` · `web/tests/screen.test.js::a question close to an existing FAQ adds its wording to that FAQ as other ways of asking`

### SU26 ดูภาพรวมคุณภาพ  [ลำดับ 3]
**ข้อเสนอ:** หน้าสรุปเป็นตัวเลขอย่างเดียว ข้อที่เผยแพร่แล้ว/รอตรวจ/ไม่มีคำตอบ อัตราที่บอทตอบได้ตรง จำนวนที่ถามแล้วถูกส่งต่อเจ้าหน้าที่ เทียบเป้า (≥95% ตอบตรง ผิดเรื่อง 0)
**สถานะ:** ยังไม่ทำ
**ทดสอบ:**

---

## สรุปความครบถ้วน
| กลุ่ม | ทำแล้ว | ยังไม่ทำ |
|---|---|---|
| ก. เข้าใช้งานและบัญชี (SU01–SU05) | 5 | 0 |
| ข. เนื้อหา FAQ (SU06–SU17) | 12 | 0 |
| ค. ดูแลระบบ (SU18–SU21) | 4 | 0 |
| ง. ช่องว่าง (SU22–SU26) | 2 (SU22, SU25) | 3 |

"ทำแล้ว" หมายถึงทำงานและมีเทสต์อัตโนมัติ ไม่ได้หมายถึงว่าเจ้าหน้าที่จริงใช้ง่ายแล้ว ส่วนนั้นรอผลทดลอง (SU20)
