import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createHttpApi } from '../src/api/http.js'
import { METHODS } from '../src/api/index.js'
import { createStubApi } from '../src/api/stub.js'
import { useFaqs } from '../src/stores/faqs.js'
import { useNotice } from '../src/stores/notice.js'
import { openScreen, settle } from './helpers.js'

beforeEach(() => {
  window.confirm = vi.fn(() => true)
  location.hash = ''
})

describe('the two API clients are interchangeable', () => {
  it('have the same methods', () => {
    for (const client of [createStubApi(), createHttpApi()]) {
      expect(Object.keys(client).sort()).toEqual([...METHODS].sort())
    }
  })
  it('the real client says so in Thai when the server is not there', async () => {
    globalThis.fetch = vi.fn(() => Promise.reject(new Error('down')))
    const reply = await createHttpApi().list()
    expect(reply.kind).toBe('error')
    expect(reply.text).toContain('เชื่อมต่อ')
  })
})

describe('the list', () => {
  it('shows every FAQ with its stage and filters by search and by stage', async () => {
    const { wrapper } = await openScreen('/')
    expect(wrapper.findAll('tbody tr')).toHaveLength(3)
    await wrapper.find('input[type=search]').setValue('เก้าอี้')
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(wrapper.findAll('tbody tr')).toHaveLength(1)
    await wrapper.find('input[type=search]').setValue('')
    const chip = wrapper.findAll('button').find((b) => b.text().startsWith('เผยแพร่แล้ว'))
    await chip.trigger('click')
    await settle()
    expect(wrapper.findAll('tbody tr')).toHaveLength(1)
  })
})

describe('adding and editing', () => {
  it('a new question is saved and the page moves to it', async () => {
    const { wrapper, router } = await openScreen('/new')
    await wrapper.find('#category').setValue('C99')
    await wrapper.find('#question').setValue('คำถามใหม่ในการทดสอบ')
    await wrapper.find('#answer').setValue('คำตอบใหม่')
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(router.currentRoute.value.path).toMatch(/^\/faq\/C99-9/)
    expect(wrapper.text()).toContain('บันทึกแล้ว รอผู้ตรวจ')
  })

  it('a missing question is explained and nothing leaves the page', async () => {
    const { wrapper, router } = await openScreen('/new')
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(router.currentRoute.value.path).toBe('/new')
    expect(wrapper.text()).toContain('ยังไม่ได้ใส่คำถาม')
  })

  it('a question like an existing one is warned about before it is added twice', async () => {
    const { wrapper, pinia } = await openScreen('/new')
    await wrapper.find('#category').setValue('C99')
    await wrapper.find('#question').setValue('ยืมเก้าอี้สมมติได้กี่วัน')
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(wrapper.text()).toContain('มีคำถามคล้ายกันอยู่แล้ว')
    expect(useFaqs(pinia).similar).toHaveLength(1)
  })

  it('asks before leaving a page with typed changes', async () => {
    const { wrapper, router } = await openScreen('/faq/C99-001')
    await wrapper.find('#answer').setValue('แก้ไปครึ่งทาง')
    window.confirm = vi.fn(() => false)
    await router.push('/')
    await settle()
    expect(window.confirm).toHaveBeenCalled()
    expect(router.currentRoute.value.path).toBe('/faq/C99-001')
  })
})

describe('review and publishing', () => {
  async function savedBy(name) {
    const screen = await openScreen('/faq/C99-001', name)
    await screen.wrapper.find('#answer').setValue('ยืมได้ครั้งละ 7 วัน (ตรวจแล้ว)')
    await screen.wrapper.find('form').trigger('submit')
    await settle()
    return screen
  }
  const press = (wrapper, label) => wrapper.findAll('button').find((b) => b.text() === label)

  it('the writer cannot approve their own work, another person can, and publishing waits for the document', async () => {
    const { wrapper, api, pinia } = await savedBy('ก')
    await press(wrapper, 'อนุมัติ (ผู้ตรวจ)').trigger('click')
    await settle()
    expect(wrapper.text()).toContain('คนละคน')

    await api.who('ข')
    await press(wrapper, 'อนุมัติ (ผู้ตรวจ)').trigger('click')
    await settle()
    expect(useFaqs(pinia).item.stage).toBe('reviewed')

    await api.act('certify', { id: 'd1' }) // evidence document is already certified in the sample
    await api.act('certify', { id: 'd2' })
    await press(wrapper, 'เผยแพร่ให้ผู้ใช้').trigger('click')
    await settle()
    expect(useFaqs(pinia).item.stage).toBe('published')
    expect(useNotice(pinia).failed).toBe(false)
  })

  it('a retired FAQ can be brought back', async () => {
    const { wrapper, pinia } = await savedBy('ก')
    await press(wrapper, 'เลิกใช้ข้อนี้').trigger('click')
    await settle()
    expect(useFaqs(pinia).item.stage).toBe('held')
    await press(wrapper, 'นำกลับมาใช้').trigger('click')
    await settle()
    expect(useFaqs(pinia).item.stage).toBe('expert_draft')
  })
})

describe('documents', () => {
  it('lists documents and certifies one', async () => {
    const { wrapper } = await openScreen('/documents')
    expect(wrapper.findAll('tbody tr')).toHaveLength(2)
    await wrapper.findAll('button').find((b) => b.text() === 'รับรอง').trigger('click')
    await settle()
    expect(wrapper.text()).not.toContain('ยังไม่ได้รับรอง')
  })
})

describe('who is using it', () => {
  it('asks for a name first and remembers it', async () => {
    const { wrapper, router } = await openScreen('/', '')
    expect(router.currentRoute.value.name).toBe('who')
    await wrapper.find('input').setValue('สมชาย')
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(router.currentRoute.value.path).toBe('/')
    expect(wrapper.text()).toContain('สมชาย')
  })
})
