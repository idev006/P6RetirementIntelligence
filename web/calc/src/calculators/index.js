// One file per calculator. To add one: write its file, add it here, and add its rule and formula on the server.
import serviceTime from './serviceTime.js'
import gratuity from './gratuity.js'
import pensionGpf from './pensionGpf.js'
import livingLumpsum from './livingLumpsum.js'
import deathLumpsum from './deathLumpsum.js'
import heirShares from './heirShares.js'

export const GROUPS = [
  { title: 'ก่อนและเมื่อเกษียณ', items: [serviceTime, gratuity, pensionGpf] },
  { title: 'หลังเกษียณและครอบครัว', items: [livingLumpsum, deathLumpsum, heirShares] },
]

export const CALCULATORS = GROUPS.flatMap((group) => group.items)

export const bySlug = (slug) => CALCULATORS.find((calculator) => calculator.slug === slug)
