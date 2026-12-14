import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createWebHashHistory } from 'vue-router'
import { beforeEach } from 'vitest'
import App from '../calc/src/App.vue'
import { createCalcRouter } from '../calc/src/router.js'
import { CALCULATORS } from '../calc/src/calculators/index.js'
import { groupDigits, isoFromThai } from '../calc/src/format.js'

const rules = (open) => [...CALCULATORS, { code: 'CAL-07', title: 'ภาพรวม' }].map((c) => ({ code: c.code, name: c.title, reference: 'มาตรา ทดสอบ', quote: 'ตัวบททดสอบ', url: 'https://example.test/law', open, approved: false }))

async function start(path, { open = true, reply } = {}) {
  const sent = []
  const api = {
    calculators: async (code) => ({ rules: rules(open && Boolean(code)), trial: open && Boolean(code) }),
    compute: async (rule, inputs, code) => { sent.push({ rule, inputs, code }); return typeof reply === 'function' ? reply(inputs) : reply },
  }
  const pinia = createPinia()
  setActivePinia(pinia)
  const router = createCalcRouter(createMemoryHistory())
  router.push(path)
  await router.isReady()
  const wrapper = mount(App, { global: { plugins: [pinia, router], provide: { api } } })
  await flushPromises()
  return { wrapper, router, sent }
}

beforeEach(() => sessionStorage.clear())
window.scrollTo = () => {} // jsdom has no scrolling

test('typing is grouped in thousands and a Thai date becomes the date the server reads', () => {
  expect(groupDigits('1234567.891')).toBe('1,234,567.89')
  expect(groupDigits('3a0,0b00')).toBe('30,000')
  expect(isoFromThai('30', '9', '2569')).toBe('2026-09-30')
  expect(isoFromThai('31', '2', '2569')).toBe('')
  expect(isoFromThai('1', '1', '256')).toBe('')
})

test('every calculator has its own page address and fields', () => {
  expect(new Set(CALCULATORS.map((c) => c.slug)).size).toBe(6)
  expect(CALCULATORS.every((c) => c.fields.length && typeof c.headline === 'function')).toBe(true)
})

test('without the team code the calculators are closed', async () => {
  const { wrapper } = await start('/')
  expect(wrapper.text()).toContain('ยังไม่เปิดใช้')
  expect(wrapper.findAll('a[href^="/c/"]')).toHaveLength(0)
  expect(wrapper.text()).not.toContain('โหมดทดลอง')
})

test('the team link opens them with a warning and the code leaves the address', async () => {
  const { wrapper, router } = await start('/?team=abc')
  expect(wrapper.text()).toContain('โหมดทดลองของทีมงาน')
  expect(wrapper.findAll('a[href^="/c/"]')).toHaveLength(6)
  expect(router.currentRoute.value.fullPath).toBe('/')
})

test('a calculation sends the plain numbers and shows the result, the working and the law', async () => {
  const reply = { code: 'calculated', result: { amount: '600000' }, steps: ['ขั้นที่หนึ่ง'], notes: [], disclaimer: 'ประมาณการ', warning: 'ยังไม่รับรอง' }
  const { wrapper, sent } = await start('/c/gratuity?team=abc', { reply })
  await wrapper.find('form').trigger('submit')
  expect(wrapper.text()).toContain('กรุณากรอกเงินเดือนเดือนสุดท้าย')
  await wrapper.find('input[name="last_salary"]').setValue('30000')
  await wrapper.find('input[name="years"]').setValue('20')
  await wrapper.find('form').trigger('submit')
  await flushPromises()
  expect(sent).toEqual([{ rule: 'CAL-02', inputs: { last_salary: '30000', years: '20' }, code: 'abc' }])
  for (const words of ['600,000.00', 'ขั้นที่หนึ่ง', 'ยังไม่รับรอง', 'ตัวบททดสอบ']) expect(wrapper.text()).toContain(words)
  await wrapper.find('input[name="years"]').setValue('21')
  expect(wrapper.text()).not.toContain('600,000.00') // an old result never stays beside new numbers
})

test('my rights: the home page leads there, and the two choices are shown side by side', async () => {
  const reply = {
    code: 'calculated', warning: 'ยังไม่รับรอง', disclaimer: 'ประมาณการ', steps: ['ขั้นที่หนึ่ง'], notes: [],
    result: { gratuity: '1504000', pension: '28800', living_60: '200000', living_65: '200000', living_70: '32000', death: '432000', death_no_living: '864000', special_aid: '86400' },
    extra: { eligible: true, rights: [{ label: 'ค่ารักษาพยาบาล', pension: true, gratuity: false, reference: 'มาตรา ทดสอบ' }] },
  }
  const { wrapper, router, sent } = await start('/?team=abc', { reply })
  expect(wrapper.find('[data-testid="my-rights"]').attributes('href')).toBe('/me')
  router.push('/me')
  await flushPromises()
  await wrapper.find('form').trigger('submit')
  expect(wrapper.text()).toContain('กรุณาเลือกว่าเป็นสมาชิก')
  await wrapper.find('[data-member="yes"]').trigger('click')
  await wrapper.find('[data-testid="by-years"]').trigger('click') // the old way in: the length of service as years
  await wrapper.find('input[name="years"]').setValue('32')
  await wrapper.find('input[name="last_salary"]').setValue('47000')
  await wrapper.find('input[name="average_salary"]').setValue('45000')
  await wrapper.find('form').trigger('submit')
  await flushPromises()
  expect(sent).toEqual([{ rule: 'CAL-07', inputs: { member: 'yes', years: '32', last_salary: '47000', average_salary: '45000' }, code: 'abc' }])
  for (const words of ['28,800', '1,504,000', 'ค่ารักษาพยาบาล', 'อายุ 65', '864,000', 'ยังไม่รับรอง']) expect(wrapper.text()).toContain(words)
  await wrapper.find('[data-member="no"]').trigger('click')
  expect(wrapper.find('input[name="average_salary"]').exists()).toBe(false)
  expect(wrapper.text()).not.toContain('28,800')
})

test('my rights: a pensioner and a family have their own questions and answers', async () => {
  const reply = {
    code: 'calculated', warning: 'ยังไม่รับรอง', disclaimer: 'ประมาณการ', steps: [], notes: [],
    result: { death: '432000', special_aid: '86400' },
    extra: { status: 'family', shares: [{ label: 'บุตร', people: 2, each: '108000' }] },
  }
  const { wrapper, sent } = await start('/me?team=abc', { reply })
  await wrapper.find('[data-who="family"]').trigger('click')
  expect(wrapper.find('input[name="years"]').exists()).toBe(false)
  await wrapper.find('form').trigger('submit')
  expect(wrapper.text()).toContain('กรุณากรอกบำนาญเดือนละ')
  await wrapper.find('input[name="monthly_pension"]').setValue('28800')
  await wrapper.find('input[name="children"]').setValue('2')
  await wrapper.find('form').trigger('submit')
  await flushPromises()
  expect(sent).toEqual([{ rule: 'CAL-07', inputs: { status: 'family', monthly_pension: '28800', children: '2' }, code: 'abc' }])
  for (const words of ['432,000', '86,400', 'บุตร 2 คน ได้คนละ 108,000', 'ใบมรณบัตร', 'ยังไม่รับรอง']) expect(wrapper.text()).toContain(words)
  await wrapper.find('[data-who="retired"]').trigger('click')
  expect(wrapper.find('input[name="age"]').exists()).toBe(true)
  expect(wrapper.text()).not.toContain('432,000') // the family's result does not stay under the pensioner's form
})

test('my rights: without the salary average the rest is still shown, never a made-up pension', async () => {
  const reply = {
    code: 'calculated', warning: '', disclaimer: '', steps: [], notes: [], result: { gratuity: '1504000' },
    extra: { status: 'working', eligible: true, pension_unknown: true, rights: [] },
  }
  const { wrapper, sent } = await start('/me?team=abc', { reply })
  await wrapper.find('[data-member="yes"]').trigger('click')
  await wrapper.find('[data-testid="average-unknown"]').setValue(true)
  expect(wrapper.find('input[name="average_salary"]').exists()).toBe(false)
  await wrapper.find('[data-testid="by-years"]').trigger('click')
  await wrapper.find('input[name="years"]').setValue('32')
  await wrapper.find('input[name="last_salary"]').setValue('47000')
  await wrapper.find('form').trigger('submit')
  await flushPromises()
  expect(sent[0].inputs).toEqual({ member: 'yes', years: '32', last_salary: '47000', average_unknown: '1' })
  expect(wrapper.find('[data-testid="choice-pension"]').text()).toContain('ยังคำนวณไม่ได้')
  expect(wrapper.text()).toContain('1,504,000')
})

// Phase 2 of docs/design/CALCULATOR_V2.md: the dates go to the server, and what it derives is shown as it is.
const LEAVING = {
  date: '2028-09-30', text: '30 ก.ย. 2571', year: 2571, computed: true, retirement_date: '2028-09-30',
  retirement_text: '30 ก.ย. 2571', age: 60, service: { years: 38, months: 5, days: 0 },
}
const derived = (leaving = LEAVING, byLaw = false) => (inputs) => (inputs.preview
  ? { code: 'calculated', result: {}, steps: [], notes: [], extra: { status: 'working', leaving, member_by_law: byLaw } }
  : { code: 'calculated', warning: '', disclaimer: '', steps: [], notes: [], result: { gratuity: '1805583.33', pension: '31500' },
      extra: { status: 'working', eligible: true, rights: [], leaving, years_for_amount: '38.4167', years_for_right: '38', average_estimated: true, average_salary: '45000' } })

async function fillDate(wrapper, label, [day, month, year]) {
  await wrapper.find(`select[aria-label="${label} วันที่"]`).setValue(day)
  await wrapper.find(`select[aria-label="${label} เดือน"]`).setValue(month)
  await wrapper.find(`input[aria-label="${label} ปี พ.ศ."]`).setValue(year)
  await flushPromises()
}

test('my rights: from two dates the server gives the retirement day, and five salaries stand in for the average', async () => {
  const { wrapper, sent } = await start('/me?team=abc', { reply: derived() })
  expect(wrapper.find('input[name="years"]').exists()).toBe(false)
  await fillDate(wrapper, 'วันเกิด', ['15', '5', '2511'])
  expect(sent).toHaveLength(0) // nothing is asked until both dates are complete
  await fillDate(wrapper, 'วันบรรจุเข้ารับราชการ', ['1', '5', '2533'])
  expect(sent).toEqual([{ rule: 'CAL-07', inputs: { birth: '1968-05-15', start: '1990-05-01', preview: '1' }, code: 'abc' }])
  const plan = wrapper.find('[data-testid="plan"]').text()
  for (const words of ['ระบบคิดว่าท่านเกษียณ', '30 ก.ย. 2571', 'อายุวันออก 60 ปี', '38 ปี 5 เดือน']) expect(plan).toContain(words)
  await wrapper.find('[data-member="yes"]').trigger('click')
  await wrapper.find('input[name="last_salary"]').setValue('47000')
  await wrapper.find('[data-testid="help-average"]').trigger('click')
  expect(wrapper.find('input[name="average_salary"]').exists()).toBe(false)
  await wrapper.find('input[name="salary_1"]').setValue('43000')
  await wrapper.find('form').trigger('submit')
  await flushPromises()
  expect(wrapper.text()).toContain('กรุณาใส่เงินเดือนให้ครบทั้ง 5 ปี')
  for (const n of [2, 3, 4, 5]) await wrapper.find(`input[name="salary_${n}"]`).setValue(String(42000 + n * 1000))
  await wrapper.find('form').trigger('submit')
  await flushPromises()
  expect(sent.at(-1).inputs).toEqual({
    member: 'yes', birth: '1968-05-15', start: '1990-05-01', last_salary: '47000',
    salary_1: '43000', salary_2: '44000', salary_3: '45000', salary_4: '46000', salary_5: '47000',
  })
  const result = wrapper.find('[data-testid="leaving"]').text()
  for (const words of ['เกษียณ', '30 ก.ย. 2571', '38 ปี 5 เดือน', '38.4167', 'ค่าประมาณ', '45,000']) expect(result).toContain(words)
  expect(wrapper.text()).toContain('31,500')
})

test('my rights: the year of leaving can be changed, and the server says what that gives', async () => {
  const early = { ...LEAVING, date: '2026-09-30', text: '30 ก.ย. 2569', year: 2569, computed: false, age: 58, service: { years: 36, months: 5, days: 0 } }
  const { wrapper, sent } = await start('/me?team=abc', { reply: (inputs) => derived(inputs.leave_year ? early : LEAVING)(inputs) })
  await fillDate(wrapper, 'วันเกิด', ['15', '5', '2511'])
  await fillDate(wrapper, 'วันบรรจุเข้ารับราชการ', ['1', '5', '2533'])
  expect(wrapper.find('input[name="leave_year"]').exists()).toBe(false)
  await wrapper.find('[data-testid="change-year"]').trigger('click')
  await wrapper.find('input[name="leave_year"]').setValue('256')
  await flushPromises()
  expect(sent).toHaveLength(1) // a year still being typed is not sent
  await wrapper.find('input[name="leave_year"]').setValue('2569')
  await flushPromises()
  expect(sent.at(-1).inputs).toEqual({ birth: '1968-05-15', start: '1990-05-01', leave_year: '2569', preview: '1' })
  const plan = wrapper.find('[data-testid="plan"]').text()
  for (const words of ['คิดตามปีที่ท่านเลือกออก', '30 ก.ย. 2569', '36 ปี 5 เดือน', 'วันเกษียณตามอายุคือ 30 ก.ย. 2571']) expect(plan).toContain(words)
  await wrapper.find('[data-member="no"]').trigger('click')
  await wrapper.find('input[name="last_salary"]').setValue('47000')
  await wrapper.find('form').trigger('submit')
  await flushPromises()
  expect(sent.at(-1).inputs).toEqual({ member: 'no', birth: '1968-05-15', start: '1990-05-01', leave_year: '2569', last_salary: '47000' })
  await wrapper.find('[data-testid="retirement-again"]').trigger('click')
  await flushPromises()
  expect(sent.at(-1).inputs).toEqual({ birth: '1968-05-15', start: '1990-05-01', preview: '1' })
  expect(wrapper.find('[data-testid="leaving"]').exists()).toBe(false) // the old result does not stay beside a new year
})

test('my rights: a person appointed after the fund began is not asked about membership', async () => {
  const { wrapper, sent } = await start('/me?team=abc', { reply: derived(LEAVING, true) })
  await fillDate(wrapper, 'วันเกิด', ['1', '1', '2518'])
  await fillDate(wrapper, 'วันบรรจุเข้ารับราชการ', ['27', '3', '2540'])
  expect(wrapper.find('[data-testid="member-by-law"]').text()).toContain('เป็นสมาชิก กบข. โดยกฎหมาย')
  expect(wrapper.find('[data-member="no"]').exists()).toBe(false)
  await wrapper.find('input[name="last_salary"]').setValue('40000')
  await wrapper.find('form').trigger('submit')
  expect(wrapper.text()).toContain('กรุณากรอกเงินเดือนเฉลี่ย') // the last salary never takes its place
  await wrapper.find('input[name="average_salary"]').setValue('38000')
  await wrapper.find('form').trigger('submit')
  await flushPromises()
  expect(sent.at(-1).inputs).toEqual({ member: 'yes', birth: '1975-01-01', start: '1997-03-27', last_salary: '40000', average_salary: '38000' })
})

test('my rights: dates the server refuses are answered in its words, and nothing is derived on the page', async () => {
  const refuse = () => ({ code: 'invalid_input', message: 'วันเกิดต้องก่อนวันบรรจุ' })
  const { wrapper } = await start('/me?team=abc', { reply: refuse })
  await fillDate(wrapper, 'วันเกิด', ['1', '5', '2533'])
  await fillDate(wrapper, 'วันบรรจุเข้ารับราชการ', ['15', '5', '2511'])
  expect(wrapper.find('[data-testid="plan"]').exists()).toBe(false)
  expect(wrapper.find('[data-testid="plan-problem"]').text()).toBe('วันเกิดต้องก่อนวันบรรจุ')
  await wrapper.find('[data-member="no"]').trigger('click')
  await wrapper.find('form').trigger('submit')
  await flushPromises()
  expect(wrapper.text()).toContain('กรุณากรอกเงินเดือนเดือนสุดท้าย')
})

test('a slow answer without the code never closes a page the team link has opened', async () => {
  const waiting = []
  const api = { calculators: (code) => new Promise((answer) => waiting.push({ code, answer })) }
  const pinia = createPinia()
  setActivePinia(pinia)
  window.history.replaceState({}, '', '#/me?team=abc')
  const router = createCalcRouter(createWebHashHistory()) // as in a browser: the app starts before the link is read
  const wrapper = mount(App, { global: { plugins: [pinia, router], provide: { api } } })
  await router.isReady()
  await flushPromises()
  expect(waiting.map((w) => w.code)).toEqual(['', 'abc'])
  waiting[1].answer({ rules: rules(true), trial: true })
  await flushPromises()
  waiting[0].answer({ rules: rules(false), trial: false }) // arrives late
  await flushPromises()
  expect(wrapper.text()).not.toContain('ยังไม่เปิดใช้')
  expect(wrapper.find('form').exists()).toBe(true)
})

test('all rights on one screen: tapping a box shows what that case receives, for each group', async () => {
  const { wrapper, router } = await start('/?team=abc')
  expect(wrapper.find('[data-testid="all-rights"]').attributes('href')).toBe('/all')
  router.push('/all')
  await flushPromises()
  expect(wrapper.findAll('[data-cell]')).toHaveLength(28)
  await wrapper.find('[data-cell="retire-3"]').trigger('click')
  let detail = wrapper.find('[data-testid="detail"]').text()
  for (const words of ['ได้บำนาญ', 'เฉลี่ย 60 เดือน', 'ค่ารักษาพยาบาล', 'ถ้าเลือกบำเหน็จแทน']) expect(detail).toContain(words)
  await wrapper.find('[data-member="no"]').trigger('click')
  detail = wrapper.find('[data-testid="detail"]').text()
  expect(detail).toContain('เงินเดือนเดือนสุดท้าย')
  expect(detail).not.toContain('กบข.')
  await wrapper.find('[data-cell="resign-1"]').trigger('click')
  expect(wrapper.find('[data-testid="detail"]').text()).toContain('ไม่มีสิทธิบำเหน็จบำนาญ')
})

test('all rights stays closed without the team code', async () => {
  const { wrapper } = await start('/all')
  expect(wrapper.text()).toContain('ยังไม่เปิดใช้')
  expect(wrapper.findAll('[data-cell]')).toHaveLength(0)
})

// Second batch from the usability trial (2026-12-14).
const FULL = {
  code: 'calculated', warning: 'ยังไม่รับรอง', disclaimer: 'ประมาณการ', steps: [], notes: [],
  result: { gratuity: '1504000', pension: '28800', living_60: '200000', living_65: '200000', living_70: '32000', death: '432000', death_no_living: '864000', special_aid: '86400' },
  extra: { eligible: true, rights: [{ label: 'ค่ารักษาพยาบาล', pension: true, gratuity: false, reference: 'มาตรา ทดสอบ' }] },
}
const NO_STEPS = 'ยังไม่มีข้อมูลที่ผู้เชี่ยวชาญตรวจแล้ว'
const count = (text, words) => text.split(words).length - 1

async function fillWorking(wrapper) {
  await wrapper.find('[data-member="yes"]').trigger('click')
  await wrapper.find('[data-testid="by-years"]').trigger('click')
  await wrapper.find('input[name="years"]').setValue('32')
  await wrapper.find('input[name="last_salary"]').setValue('47000')
  await wrapper.find('input[name="average_salary"]').setValue('45000')
  await wrapper.find('form').trigger('submit')
  await flushPromises()
}

test('a visitor without the team code is told to open the calculator from the LINE menu, and no code is hinted at', async () => {
  const { wrapper } = await start('/')
  expect(wrapper.text()).toContain('เปิดเครื่องคำนวณจากเมนูในแชต LINE')
  expect(wrapper.text()).not.toMatch(/รหัส|team|code/i)
  const open = await start('/?team=abc')
  expect(open.wrapper.text()).not.toContain('เมนูในแชต LINE')
})

test('my rights: the two choices read as one or the other, not as a single option', async () => {
  const { wrapper } = await start('/me?team=abc', { reply: FULL })
  await fillWorking(wrapper)
  expect(wrapper.text()).toContain('เลือกรับได้อย่างใดอย่างหนึ่ง')
  expect(wrapper.text()).not.toContain('เลือกได้ทางเดียว')
})

test('my rights: not knowing the average sits with the average field, beside the helper', async () => {
  const { wrapper } = await start('/me?team=abc', { reply: FULL })
  await wrapper.find('[data-member="yes"]').trigger('click')
  const box = wrapper.find('[data-testid="average-box"]')
  for (const part of ['input[name="average_salary"]', '[data-testid="help-average"]', '[data-testid="average-unknown"]']) expect(box.find(part).exists()).toBe(true)
  expect(box.find('input[name="last_salary"]').exists()).toBe(false)
  await wrapper.find('[data-testid="help-average"]').trigger('click')
  const helping = wrapper.find('[data-testid="average-box"]')
  expect(helping.html().indexOf('data-testid="average-unknown"')).toBeLessThan(helping.html().indexOf('name="salary_1"')) // not under five more fields
  await wrapper.find('[data-testid="average-unknown"]').setValue(true)
  expect(wrapper.find('[data-testid="average-box"]').find('[data-testid="average-unknown"]').exists()).toBe(true)
  expect(wrapper.find('input[name="salary_1"]').exists()).toBe(false)
})

test('my rights: what is missing is said beside the field it is about, and at the button too', async () => {
  const { wrapper } = await start('/me?team=abc', { reply: FULL })
  await wrapper.find('form').trigger('submit')
  expect(wrapper.find('[data-problem="member"]').text()).toContain('กรุณาเลือกว่าเป็นสมาชิก')
  await wrapper.find('[data-member="yes"]').trigger('click')
  expect(wrapper.find('[data-problem]').exists()).toBe(false) // a change clears it
  await wrapper.find('form').trigger('submit')
  expect(wrapper.find('[data-problem="birth"]').text()).toContain('กรุณากรอกวันเกิด')
  await wrapper.find('[data-testid="by-years"]').trigger('click')
  await wrapper.find('form').trigger('submit')
  expect(wrapper.find('[data-problem="years"]').text()).toContain('กรุณากรอกรับราชการกี่ปี')
  await wrapper.find('input[name="years"]').setValue('32')
  await wrapper.find('form').trigger('submit')
  expect(wrapper.find('[data-problem="last_salary"]').text()).toContain('กรุณากรอกเงินเดือนเดือนสุดท้าย')
  await wrapper.find('input[name="last_salary"]').setValue('47000')
  await wrapper.find('form').trigger('submit')
  expect(wrapper.find('[data-problem="average_salary"]').text()).toContain('กรุณากรอกเงินเดือนเฉลี่ย')
  expect(wrapper.find('[data-testid="average-box"]').find('[data-problem="average_salary"]').exists()).toBe(true)
  expect(wrapper.find('form > [role="alert"]').text()).toContain('กรุณากรอกเงินเดือนเฉลี่ย')
  await wrapper.find('[data-testid="help-average"]').trigger('click')
  await wrapper.find('form').trigger('submit')
  expect(wrapper.find('[data-problem="average_salary"]').text()).toContain('กรุณาใส่เงินเดือนให้ครบทั้ง 5 ปี')
})

test('my rights: pressing the button while unsure about membership repeats how to find out', async () => {
  const { wrapper, sent } = await start('/me?team=abc', { reply: FULL })
  await wrapper.find('[data-member="unsure"]').trigger('click')
  await wrapper.find('form').trigger('submit')
  await flushPromises()
  for (const where of ['[data-problem="member"]', 'form > [role="alert"]']) {
    expect(wrapper.find(where).text()).toContain('กรุณาเลือกว่าเป็นสมาชิก')
    expect(wrapper.find(where).text()).toContain('ดูได้จากแอป กบข. (ถ้าเข้าใช้ได้แปลว่าเป็นสมาชิก) หรือถามฝ่ายการเงินต้นสังกัด')
  }
  expect(sent).toHaveLength(0)
})

test('my rights: that the steps are not written yet is said once for the section, with no dead toggle on every card', async () => {
  const working = await start('/me?team=abc', { reply: FULL })
  await fillWorking(working.wrapper)
  expect(working.wrapper.text()).toContain('อายุ 70') // the whole timeline is there
  expect(count(working.wrapper.text(), NO_STEPS)).toBe(1)
  expect(working.wrapper.findAll('details').filter((d) => d.text().includes(NO_STEPS))).toHaveLength(0)
  const reply = { ...FULL, result: { pension: '28800', living_now: '200000', death: '664000', special_aid: '86400' },
    extra: { status: 'retired', later: [], rights: [{ label: 'ค่ารักษาพยาบาล' }, { label: 'ค่าเล่าเรียนบุตร' }] } }
  const retired = await start('/me?team=abc', { reply })
  await retired.wrapper.find('[data-who="retired"]').trigger('click')
  await retired.wrapper.find('input[name="monthly_pension"]').setValue('28800')
  await retired.wrapper.find('input[name="age"]').setValue('62')
  await retired.wrapper.find('form').trigger('submit')
  await flushPromises()
  expect(retired.wrapper.text()).toContain('ค่าเล่าเรียนบุตร')
  expect(count(retired.wrapper.text(), NO_STEPS)).toBe(1)
})

test('my rights: a number the server finds odd is warned about above the figures, which stay', async () => {
  const odd = { ...FULL, extra: { ...FULL.extra, input_warnings: ['เงินเดือนทดสอบน้อยผิดปกติ', 'เงินเดือนเฉลี่ยทดสอบสูงมาก'] } }
  const { wrapper } = await start('/me?team=abc', { reply: odd })
  await fillWorking(wrapper)
  expect(wrapper.findAll('[data-testid="input-warning"]').map((w) => w.text())).toEqual(odd.extra.input_warnings)
  const text = wrapper.text()
  expect(text.indexOf('เงินเดือนเฉลี่ยทดสอบสูงมาก')).toBeLessThan(text.indexOf('28,800'))
  expect(text.indexOf('เงินเดือนเฉลี่ยทดสอบสูงมาก')).toBeGreaterThan(text.indexOf('ดูสิทธิของฉัน'))
  for (const figure of ['28,800', '1,504,000']) expect(text).toContain(figure)
  const plain = await start('/me?team=abc', { reply: FULL })
  await fillWorking(plain.wrapper)
  expect(plain.wrapper.find('[data-testid="input-warning"]').exists()).toBe(false)
})
