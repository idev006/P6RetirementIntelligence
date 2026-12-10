import { money } from '../format.js'

export default {
  code: 'CAL-04',
  slug: 'living-lumpsum',
  title: 'บำเหน็จดำรงชีพ',
  blurb: 'เงินก้อนที่ผู้รับบำนาญขอรับได้',
  icon: 'M12 21s-8-5-8-11a4.5 4.5 0 0 1 8-3 4.5 4.5 0 0 1 8 3c0 6-8 11-8 11z',
  fields: [
    { key: 'monthly_pension', type: 'money', label: 'บำนาญที่ได้ต่อเดือน', unit: 'บาท' },
    { key: 'age', type: 'number', label: 'อายุปัจจุบัน', unit: 'ปี' },
    { key: 'received', type: 'money', label: 'บำเหน็จดำรงชีพที่เคยรับแล้ว', unit: 'บาท', optional: true, help: 'ถ้ายังไม่เคยรับ ให้เว้นว่าง' },
    { key: 'collateral_left', type: 'money', label: 'สิทธิที่เหลือหลังค้ำประกันเงินกู้', unit: 'บาท', optional: true, help: 'กรอกเฉพาะผู้ที่นำสิทธิบำเหน็จตกทอดไปค้ำเงินกู้' },
  ],
  headline: (r) => ({ label: 'ขอรับได้ครั้งนี้ประมาณ', value: money(r.amount), unit: 'บาท' }),
}
