import { money } from '../format.js'

const GROUPS = [['children', 'บุตร'], ['spouse', 'คู่สมรส'], ['parents', 'บิดามารดา']]

export default {
  code: 'CAL-06',
  slug: 'heirs',
  title: 'ส่วนแบ่งทายาท',
  blurb: 'บำเหน็จตกทอดแบ่งให้ใครเท่าไร',
  icon: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21v-2a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v2M16 4a4 4 0 0 1 0 7M22 21v-2a5 5 0 0 0-4-4.9',
  fields: [
    { key: 'amount', type: 'money', label: 'บำเหน็จตกทอดทั้งหมด', unit: 'บาท' },
    { key: 'children', type: 'count', label: 'บุตร', unit: 'คน', max: 20 },
    { key: 'spouse', type: 'count', label: 'คู่สมรสตามกฎหมาย', unit: 'คน', max: 1 },
    { key: 'parents', type: 'count', label: 'บิดามารดาที่ยังมีชีวิต', unit: 'คน', max: 2 },
  ],
  headline: (r) => ({
    label: 'แต่ละคนได้ประมาณ',
    rows: GROUPS.filter(([key]) => r[key] !== undefined)
      .map(([key, label]) => ({ label: `${label} คนละ`, value: money(r[`each_${key}`]), unit: 'บาท' })),
  }),
}
