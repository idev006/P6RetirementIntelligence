import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory } from 'vue-router'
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
    compute: async (rule, inputs, code) => { sent.push({ rule, inputs, code }); return reply },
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
