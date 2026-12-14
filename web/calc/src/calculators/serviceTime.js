export default {
  code: 'CAL-01',
  slug: 'service-time',
  title: 'เวลาราชการ',
  blurb: 'รับราชการมากี่ปี กี่เดือน',
  icon: 'M8 2v4M16 2v4M3 10h18M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z',
  fields: [
    { key: 'start', type: 'date', label: 'วันบรรจุเข้ารับราชการ' },
    { key: 'end', type: 'date', label: 'วันออกจากราชการ', help: 'ถ้าเกษียณอายุ คือวันที่ 30 กันยายน' },
    { key: 'birth', type: 'date', label: 'วันเกิด', optional: true, help: 'ถ้าบรรจุก่อนอายุครบ 18 ปี ระบบจะเริ่มนับตั้งแต่วันที่อายุครบ 18 ปี' },
    { key: 'extra_days', type: 'number', label: 'เวลาทวีคูณ', unit: 'วัน', optional: true, help: 'ถ้าไม่มีหรือไม่ทราบ ให้เว้นว่าง' },
  ],
  headline: (r) => ({ label: 'เวลาราชการของท่าน', value: `${r.years} ปี ${r.months} เดือน ${r.days} วัน` }),
}
