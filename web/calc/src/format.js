export const THAI_MONTHS = ['มกราคม', 'กุมภาพันธ์', 'มีนาคม', 'เมษายน', 'พฤษภาคม', 'มิถุนายน',
  'กรกฎาคม', 'สิงหาคม', 'กันยายน', 'ตุลาคม', 'พฤศจิกายน', 'ธันวาคม']

export function money(value) {
  return Number(value).toLocaleString('th-TH', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

// What the box shows while typing: 30000 -> 30,000. Only digits and one decimal point are kept.
export function groupDigits(text) {
  const cleaned = String(text).replace(/[^\d.]/g, '')
  const [whole, ...rest] = cleaned.split('.')
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',')
  return rest.length ? `${grouped}.${rest.join('').slice(0, 2)}` : grouped
}

export const plainNumber = (text) => String(text).replace(/,/g, '')

// Thai year (พ.ศ.) in, the date the server reads (ค.ศ.) out; empty while incomplete or impossible.
export function isoFromThai(day, month, thaiYear) {
  const [d, m, y] = [Number(day), Number(month), Number(thaiYear) - 543]
  if (!d || !m || String(thaiYear).length !== 4) return ''
  const date = new Date(Date.UTC(y, m - 1, d))
  if (date.getUTCFullYear() !== y || date.getUTCMonth() !== m - 1 || date.getUTCDate() !== d) return ''
  return date.toISOString().slice(0, 10)
}
