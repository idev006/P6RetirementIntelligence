import { money } from '../format.js'

export default {
  code: 'CAL-03',
  slug: 'pension',
  title: 'บำนาญ (สมาชิก กบข.)',
  blurb: 'เงินรายเดือนหลังเกษียณ',
  icon: 'M3 17l6-6 4 4 8-8M15 7h6v6',
  fields: [
    { key: 'average_salary', type: 'money', label: 'เงินเดือนเฉลี่ย 60 เดือนสุดท้าย', unit: 'บาท', help: 'เฉลี่ยจากเงินเดือน 5 ปีสุดท้าย' },
    { key: 'years', type: 'number', label: 'เวลาราชการ', unit: 'ปี', help: 'ใส่ทศนิยมได้ เช่น 30.5' },
  ],
  headline: (r) => ({ label: 'บำนาญเดือนละประมาณ', value: money(r.amount), unit: 'บาท' }),
}
