# POC การรักษาบริบทในการถามตอบต่อเนื่อง

| ช่อง | ค่า |
|---|---|
| ID / สถานะ | POC-CONTEXT-01 / **PASS บางส่วน** (ชุดพัฒนา 42/44, ชุดกันไว้ 19/19, ตอบผิดข้อ 0) |
| ข้อกำหนด | R04, R05, R11 · UC บทสนทนาต่อเนื่อง · P06 |
| วันที่ / ฐานโค้ดก่อนแก้ | 2026-12-08 / `a942cd9` |
| ข้อมูล | ฐานความรู้ในเครื่อง: คำตอบร่างทดลอง 21 ข้อจาก พ.ร.บ.กบข. (โหมด preview) |
| คำสั่ง | `scripts/poc_context.py [--holdout] [--ai]` · session ลง SQLite และมีรีสตาร์ตกลางคัน |
| บทสนทนา | `docs/project/context_dialogues.json`, `context_dialogues_holdout.json` |
| ค่าใช้จ่าย AI | รวมทั้งเดือนตามบัญชีงบของระบบ $0.0047 |

## ผล
| ชุด | ก่อนแก้ ปิด AI | ก่อนแก้ เปิด AI | หลังแก้ ปิด AI | หลังแก้ เปิด AI |
|---|---|---|---|---|
| พัฒนา (44 รอบ) | 23, ผิดข้อ 1 | 26, ผิดข้อ 0 | 42, ผิดข้อ 0 | 41, ผิดข้อ 0 |
| กันไว้ (19 รอบ) | 10, ผิดข้อ 0 | ไม่ได้รัน | 19, ผิดข้อ 0 | 19, ผิดข้อ 0 |

## สาเหตุที่พบและแก้
- คำลงท้ายสุภาพทำให้ตอบรับไม่ถูกเข้าใจ ("เป็นครับ", "ใช่ค่ะ", "ใช่ เป็นสมาชิก")
- ไม่รู้จัก "เท่าไหร่", "กี่ปี", "ขอหลักฐาน", "เมื่อกี้", "อยากถามเรื่อง..."
- ถามต่อเรื่องกู้/ค้ำ และสวัสดิการ ไม่ผูกกับหัวข้อเดิม
- "แล้วบำเหน็จล่ะ" ลืมว่าถามเรื่องอะไรอยู่
- "แล้วของผมเองล่ะ" หลังถามแทนคนอื่น

## ที่ยังไม่ผ่าน
- "แล้วคำนวณยังไง" ขณะหัวข้อคือกองทุน กบข.: ระบบเสนอข้อเรื่องอัตราส่งเงินสะสม (ถามเรื่องสมาชิกก่อน)
  แทนการถามว่าหมายถึงเงินใด
- "ลาออกตอนอายุ 50 ได้ไหม" ค้นไม่เจอข้อ "เหตุสูงอายุ" (การค้นเทียบตัวอักษร ต้องใช้การค้นตามความหมาย)
- เปิด AI แล้ว "ได้ไม่เกินเท่าไร" ถูกถามยืนยันแทนการตอบ (สองโมเดลเห็นต่างกัน)

## ข้อจำกัดของผลนี้
Claude เป็นผู้เขียนทั้งกฎ บทสนทนา และผลที่คาดไว้ ชุดกันไว้เขียนก่อนแก้แต่หลังเห็นประเภทข้อผิดพลาด
จึง**ไม่ใช่การประเมินอิสระ** ต้องใช้คำถามจากผู้ใช้จริงและผู้ติดป้ายอิสระ

## ผลรายรอบ (หลังแก้ ปิด AI)
### ชุดพัฒนา
ผ่าน 42/44 รอบสนทนา, ตอบผิดข้อ 0

#### D1 ถามต่อในเรื่องเดียวกันโดยละคำ
| # | ผู้ใช้พิมพ์ | คาดไว้ | ได้ | ผล |
|---|---|---|---|---|
| 1 | บำนาญคืออะไร | GPF-DEF-PENSION | GPF-DEF-PENSION | ✓ |
| 2 | รับราชการกี่ปีถึงได้ | code:missing:gpf_member | missing:gpf_member | ✓ |
| 3 | เป็น | GPF-ELIGIBLE-PENSION | GPF-ELIGIBLE-PENSION | ✓ |
| 4 | แล้วคำนวณยังไง | GPF-CALC-PENSION | GPF-CALC-PENSION | ✓ |
| 5 | ขอหลักฐาน | refs:GPF-CALC-PENSION | GPF-CALC-PENSION (หลักฐาน) | ✓ |
| 6 | แล้วบำเหน็จล่ะ | GPF-CALC-GRATUITY | GPF-CALC-GRATUITY | ✓ |
| 7 | กี่ปีถึงได้ | GPF-ELIGIBLE-GRATUITY | GPF-ELIGIBLE-GRATUITY | ✓ |

#### D2 เปลี่ยนเรื่องแล้วย้อนกลับ
| # | ผู้ใช้พิมพ์ | คาดไว้ | ได้ | ผล |
|---|---|---|---|---|
| 1 | บำเหน็จตกทอดคืออะไร | GPF-DEF-DEATH | GPF-DEF-DEATH | ✓ |
| 2 | แบ่งให้ใครบ้าง | code:missing:gpf_member | missing:gpf_member | ✓ |
| 3 | ใช่ เป็นสมาชิก | GPF-DEATH-HEIRS | GPF-DEATH-HEIRS | ✓ |
| 4 | ขอถามเรื่องบำเหน็จดำรงชีพ | code:topic | topic | ✓ |
| 5 | ได้ไม่เกินเท่าไร | GPF-LIVING-RIGHT | GPF-LIVING-RIGHT | ✓ |
| 6 | กลับไปเรื่องเมื่อกี้ | GPF-DEATH-HEIRS | GPF-DEATH-HEIRS | ✓ |
| 7 | จ่ายกี่เท่า | GPF-DEATH-AMOUNT | GPF-DEATH-AMOUNT | ✓ |
| 8 | เอาไปค้ำเงินกู้ได้ไหม | GPF-COLLATERAL | GPF-COLLATERAL | ✓ |

#### D3 แก้ข้อมูลตัวเอง และกรณีสมมติ
| # | ผู้ใช้พิมพ์ | คาดไว้ | ได้ | ผล |
|---|---|---|---|---|
| 1 | ผมไม่ได้เป็นสมาชิก กบข | code:fact_updated | fact_updated | ✓ |
| 2 | สมาชิกกู้เงินจากกองทุนได้ไหม | code:not_applicable | not_applicable | ✓ |
| 3 | ขอแก้ ผมเป็นสมาชิก กบข | code:fact_updated | fact_updated | ✓ |
| 4 | สมาชิกกู้เงินจากกองทุนได้ไหม | GPF-LOAN | GPF-LOAN | ✓ |
| 5 | สมมติว่าผมไม่ได้เป็นสมาชิก | code:not_applicable | not_applicable | ✓ |
| 6 | สมาชิกกู้เงินจากกองทุนได้ไหม | GPF-LOAN | GPF-LOAN | ✓ |

#### D4 ถามแทนคนอื่นแล้วกลับมาเรื่องตัวเอง
| # | ผู้ใช้พิมพ์ | คาดไว้ | ได้ | ผล |
|---|---|---|---|---|
| 1 | รับราชการกี่ปีจึงมีสิทธิได้บำนาญ | code:missing:gpf_member | missing:gpf_member | ✓ |
| 2 | เป็น | GPF-ELIGIBLE-PENSION | GPF-ELIGIBLE-PENSION | ✓ |
| 3 | แล้วภรรยาผมล่ะ | code:no_match_for_subject | no_match_for_subject | ✓ |
| 4 | แล้วของผมเองล่ะ | GPF-ELIGIBLE-PENSION | GPF-ELIGIBLE-PENSION | ✓ |

#### D5 ล้างข้อมูล และผู้ใช้อีกคนไม่เห็นข้อมูลกัน
| # | ผู้ใช้พิมพ์ | คาดไว้ | ได้ | ผล |
|---|---|---|---|---|
| 1 | ผมเป็นสมาชิก กบข | code:fact_updated | fact_updated | ✓ |
| 2 | (อีกคน) สมาชิกกู้เงินจากกองทุนได้ไหม | code:missing:gpf_member | missing:gpf_member | ✓ |
| 3 | สมาชิกกู้เงินจากกองทุนได้ไหม | GPF-LOAN | GPF-LOAN | ✓ |
| 4 | เริ่มใหม่ | code:reset | reset | ✓ |
| 5 | สมาชิกกู้เงินจากกองทุนได้ไหม | code:missing:gpf_member | missing:gpf_member | ✓ |
| 6 | แล้วคำนวณยังไง | code:which_topic | missing:gpf_member | ✗ |

#### D6 คุยเรื่องอื่นแทรก และระบบรีสตาร์ตกลางคัน
| # | ผู้ใช้พิมพ์ | คาดไว้ | ได้ | ผล |
|---|---|---|---|---|
| 1 | ผมเป็นสมาชิก กบข | code:fact_updated | fact_updated | ✓ |
| 2 | ยื่นขอเงิน กบข แล้วได้เงินภายในกี่วัน | GPF-PAYOUT-TIME | GPF-PAYOUT-TIME | ✓ |
| 3 | ขอบคุณครับ | code:thanks | thanks | ✓ |
| 4 | วันนี้อากาศดีนะ | code:out_of_scope | out_of_scope | ✓ |
| 5 | (ระบบรีสตาร์ต) | | | |
| 6 | แล้วออมต่อได้ไหม | GPF-KEEP-SAVING | GPF-KEEP-SAVING | ✓ |
| 7 | ขอหลักฐาน | refs:GPF-KEEP-SAVING | GPF-KEEP-SAVING (หลักฐาน) | ✓ |

#### D7 ภาษาพูดและคำถามต่อสั้นๆ
| # | ผู้ใช้พิมพ์ | คาดไว้ | ได้ | ผล |
|---|---|---|---|---|
| 1 | อยากรู้เรื่องบำนาญ | code:topic | topic | ✓ |
| 2 | 1 | GPF-DEF-PENSION | GPF-DEF-PENSION | ✓ |
| 3 | แล้วจะได้เท่าไหร่ | code:missing:gpf_member | missing:gpf_member | ✓ |
| 4 | เป็นครับ | GPF-CALC-PENSION | GPF-CALC-PENSION | ✓ |
| 5 | ลาออกตอนอายุ 50 ได้ไหม | GPF-OLD-AGE | no_match | ✗ |
| 6 | มีสวัสดิการอะไรอีก | GPF-PENSIONER-WELFARE | GPF-PENSIONER-WELFARE | ✓ |
| 7 | ขอบคุณค่ะ | code:thanks | thanks | ✓ |

### ชุดกันไว้
ผ่าน 19/19 รอบสนทนา, ตอบผิดข้อ 0

#### H1 คำลงท้ายสุภาพและคำถามต่อ
| # | ผู้ใช้พิมพ์ | คาดไว้ | ได้ | ผล |
|---|---|---|---|---|
| 1 | บำเหน็จคืออะไรครับ | GPF-DEF-GRATUITY | GPF-DEF-GRATUITY | ✓ |
| 2 | ต้องรับราชการกี่ปีคะ | code:missing:gpf_member | missing:gpf_member | ✓ |
| 3 | ใช่ค่ะ | GPF-ELIGIBLE-GRATUITY | GPF-ELIGIBLE-GRATUITY | ✓ |
| 4 | แล้วคิดยังไงครับ | GPF-CALC-GRATUITY | GPF-CALC-GRATUITY | ✓ |
| 5 | ขอดูหลักฐานด้วยครับ | refs:GPF-CALC-GRATUITY | GPF-CALC-GRATUITY (หลักฐาน) | ✓ |
| 6 | แล้วบำนาญล่ะครับ | GPF-CALC-PENSION | GPF-CALC-PENSION | ✓ |

#### H2 ย้อนเรื่องและถามกลับสั้นๆ
| # | ผู้ใช้พิมพ์ | คาดไว้ | ได้ | ผล |
|---|---|---|---|---|
| 1 | ผมเป็นสมาชิก กบข ครับ | code:fact_updated | fact_updated | ✓ |
| 2 | ผู้รับบำนาญเสียชีวิต ทายาทได้เงินช่วยพิเศษไหม | GPF-SPECIAL-AID | GPF-SPECIAL-AID | ✓ |
| 3 | อยากถามเรื่องบำนาญ | code:topic | topic | ✓ |
| 4 | 2 | GPF-ELIGIBLE-PENSION | GPF-ELIGIBLE-PENSION | ✓ |
| 5 | กลับมาเรื่องก่อนหน้า | GPF-SPECIAL-AID | GPF-SPECIAL-AID | ✓ |
| 6 | บำเหน็จตกทอดจ่ายกี่เท่าครับ | GPF-DEATH-AMOUNT | GPF-DEATH-AMOUNT | ✓ |
| 7 | แล้วกู้โดยใช้ค้ำได้ไหมคะ | GPF-COLLATERAL | GPF-COLLATERAL | ✓ |

#### H3 ไม่ใช่สมาชิก แล้วแก้ข้อมูล
| # | ผู้ใช้พิมพ์ | คาดไว้ | ได้ | ผล |
|---|---|---|---|---|
| 1 | ยื่นขอเงิน กบข กี่วันได้เงิน | code:missing:gpf_member | missing:gpf_member | ✓ |
| 2 | ไม่ใช่ครับ | code:not_applicable | not_applicable | ✓ |
| 3 | ที่จริงผมเป็นสมาชิก กบข ครับ | code:fact_updated | fact_updated | ✓ |
| 4 | ยื่นขอเงิน กบข กี่วันได้เงิน | GPF-PAYOUT-TIME | GPF-PAYOUT-TIME | ✓ |
| 5 | ขอบคุณมากครับ | code:thanks | thanks | ✓ |
| 6 | แล้วถ้ายังไม่ถอนล่ะครับ ออมต่อได้ไหม | GPF-KEEP-SAVING | GPF-KEEP-SAVING | ✓ |
