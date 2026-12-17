// Every way of leaving the service against every length of service: what is received.
// Design: docs/design/rights-matrix.html. The cells are checked against the bot's rules by
// tests/test_rights_matrix.py, so the page and the chat cannot disagree. Not yet checked by an expert.

export const YEARS = ['ไม่ถึง 1 ปี', '1 ถึงไม่ถึง 10 ปี', '10 ถึงไม่ถึง 25 ปี', '25 ปีขึ้นไป']

// cells: pen = pension (or a lump sum instead), gra = lump sum, no = nothing, fam = the heirs receive
export const WAYS = [
  { id: 'retire', name: 'เกษียณ', note: 'อายุ 60', law: 'ม.13', cells: ['no', 'gra', 'pen', 'pen'] },
  { id: 'resign50', name: 'ลาออก', note: 'อายุ 50 ขึ้นไป', law: 'ม.13', cells: ['no', 'gra', 'pen', 'pen'] },
  { id: 'resign', name: 'ลาออก', note: 'อายุไม่ถึง 50', law: 'ม.14, 17', cells: ['no', 'no', 'gra', 'pen'] },
  { id: 'disability', name: 'ทุพพลภาพ', note: 'ป่วยจนทำงานต่อไม่ได้', law: 'ม.12', cells: ['no', 'gra', 'pen', 'pen'] },
  { id: 'abolished', name: 'ยุบตำแหน่ง', note: 'ให้ออกโดยไม่ผิด', law: 'ม.11', cells: ['no', 'gra', 'pen', 'pen'] },
  { id: 'dismissed', name: 'ถูกไล่ออก', note: 'มีความผิด', law: 'ม.8', cells: ['no', 'no', 'no', 'no'] },
  { id: 'death', name: 'เสียชีวิต', note: 'ขณะรับราชการ', law: 'ม.48', cells: ['fam', 'fam', 'fam', 'fam'] },
]

export const LABEL = { pen: 'บำนาญ', gra: 'บำเหน็จ', no: 'ไม่ได้', fam: 'ทายาทได้' }
export const TITLE = {
  pen: 'ได้บำนาญ (หรือเลือกบำเหน็จแทน)', gra: 'ได้บำเหน็จ', no: 'ไม่มีสิทธิบำเหน็จบำนาญ', fam: 'ครอบครัวมีสิทธิ',
}

const yes = (title, sub = '') => ({ ok: true, title, sub })
const no = (title, sub = '') => ({ ok: false, title, sub })

export function rightsOf(kind, member, way) {
  if (kind === 'pen') {
    return [
      yes('บำนาญ ทุกเดือนตลอดชีวิต', member ? 'เงินเดือนเฉลี่ย 60 เดือน × ปีราชการ ÷ 50 ไม่เกิน 70%' : 'เงินเดือนเดือนสุดท้าย × ปีราชการ ÷ 50'),
      ...(member ? [yes('เงินสะสม สมทบ ชดเชย จาก กบข.', 'ยอดดูได้ในแอป กบข.')] : []),
      yes('ค่ารักษาพยาบาล ตัวเองและครอบครัว'),
      yes('ค่าการศึกษาบุตร'),
      yes('เงินก้อนเบิกก่อนได้ (บำเหน็จดำรงชีพ)', 'ไม่เกิน 15 เท่าของบำนาญ ตามช่วงอายุ'),
      yes('เงินช่วยค่าครองชีพ (ช.ค.บ.)', 'ถ้าบำนาญรวมไม่ถึง 11,000 บาท ได้เติมให้ครบ'),
      yes('เมื่อเสียชีวิต ครอบครัวได้บำเหน็จตกทอด', member ? '30 เท่าของบำนาญ หักที่เบิกก่อนแล้ว' : '30 เท่าของบำนาญรวม ช.ค.บ. หักที่เบิกก่อนแล้ว'),
      yes('เมื่อเสียชีวิต เงินช่วยพิเศษ 3 เดือน'),
    ]
  }
  if (kind === 'gra') {
    return [
      yes('บำเหน็จ เงินก้อนครั้งเดียว', 'เงินเดือนเดือนสุดท้าย × ปีราชการ'),
      ...(member ? [yes('เงินสะสมและเงินสมทบจาก กบข.'), no('เงินชดเชยจาก กบข.')] : []),
      ...['บำนาญรายเดือน', 'ค่ารักษาพยาบาลหลังออก', 'ค่าการศึกษาบุตร', 'บำเหน็จดำรงชีพ และ ช.ค.บ.', 'บำเหน็จตกทอดและเงินช่วยพิเศษ'].map((t) => no(t)),
    ]
  }
  if (kind === 'no') {
    return [
      no('บำเหน็จหรือบำนาญจากรัฐ'),
      ...(member ? [yes('เงินสะสมและเงินสมทบจาก กบข.', way === 'dismissed' ? 'กรณีถูกไล่ออก ให้ถามเจ้าหน้าที่ก่อน' : 'เฉพาะผู้ที่ส่งเงินสะสม')] : []),
      no('ค่ารักษาพยาบาลและค่าการศึกษาบุตร'),
    ]
  }
  return [
    yes('บำเหน็จตกทอด', 'เงินเดือนเดือนสุดท้าย × ปีราชการ แบ่งให้บุตร คู่สมรส บิดามารดา'),
    ...(member ? [yes('เงินในกองทุน กบข.', 'จ่ายให้ทายาท')] : []),
    yes('บำนาญพิเศษ ถ้าตายเพราะการทำหน้าที่', 'จ่ายให้ครอบครัวเพิ่ม'),
  ]
}
