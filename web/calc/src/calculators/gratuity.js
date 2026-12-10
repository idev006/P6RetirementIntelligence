import { money } from '../format.js'

export default {
  code: 'CAL-02',
  slug: 'gratuity',
  title: 'บำเหน็จ',
  blurb: 'เงินก้อนครั้งเดียวเมื่อออกจากราชการ',
  icon: 'M3 7h18v12H3zM3 11h18M7 15h4',
  fields: [
    { key: 'last_salary', type: 'money', label: 'เงินเดือนเดือนสุดท้าย', unit: 'บาท' },
    { key: 'years', type: 'number', label: 'เวลาราชการ', unit: 'ปี', help: 'ใส่ทศนิยมได้ เช่น 30.5' },
  ],
  headline: (r) => ({ label: 'บำเหน็จประมาณ', value: money(r.amount), unit: 'บาท' }),
}
