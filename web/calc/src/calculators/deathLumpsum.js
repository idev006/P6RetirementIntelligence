import { money } from '../format.js'

export default {
  code: 'CAL-05',
  slug: 'death-lumpsum',
  title: 'บำเหน็จตกทอด',
  blurb: 'เงินที่ทายาทได้ เมื่อผู้รับบำนาญเสียชีวิต',
  icon: 'M12 3l8 4v5c0 5-3.5 8-8 9-4.5-1-8-4-8-9V7z',
  fields: [
    { key: 'monthly_pension', type: 'money', label: 'บำนาญต่อเดือนของผู้เสียชีวิต', unit: 'บาท' },
    { key: 'living_received', type: 'money', label: 'บำเหน็จดำรงชีพที่รับไปแล้ว', unit: 'บาท', optional: true },
    { key: 'collateral_paid', type: 'money', label: 'เงินที่ต้องหักใช้หนี้ที่ค้ำประกันไว้', unit: 'บาท', optional: true },
  ],
  headline: (r) => ({ label: 'บำเหน็จตกทอดประมาณ', value: money(r.amount), unit: 'บาท' }),
  next: { slug: 'heirs', label: 'ดูว่าทายาทแต่ละคนได้เท่าไร', carry: (r) => ({ amount: r.amount }) },
}
