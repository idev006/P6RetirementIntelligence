import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import Pagination from '../src/components/Pagination.vue'
import { createHttpApi } from '../src/api/http.js'
import { METHODS } from '../src/api/index.js'
import { createStubApi } from '../src/api/stub.js'
import { useFaqs } from '../src/stores/faqs.js'
import { useNotice } from '../src/stores/notice.js'
import { HEAD, REVIEWER, WRITER, openScreen, settle } from './helpers.js'

beforeEach(() => {
  window.confirm = vi.fn(() => true)
  location.hash = ''
})

const press = (wrapper, label) => wrapper.findAll('button').find((b) => b.text() === label)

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
  it('the real client sends the marker and the token, and tells the screen when sign-in is lost', async () => {
    let seen
    globalThis.fetch = vi.fn((url, options) => {
      seen = options.headers
      return Promise.resolve({ status: url.includes('meta') ? 200 : 401, json: () => Promise.resolve({ csrf: 'abc', kind: 'error' }) })
    })
    const api = createHttpApi()
    const lost = vi.fn()
    api.onAuthLost(lost)
    await api.meta()
    await api.list()
    expect(seen['X-Studio']).toBe('1')
    expect(seen['X-Token']).toBe('abc')
    expect(lost).toHaveBeenCalledOnce()
  })
})

describe('signing in', () => {
  it('sends a person who is not signed in to the sign-in page, and in after the right password', async () => {
    const { wrapper, router } = await openScreen('/', '')
    expect(router.currentRoute.value.name).toBe('login')
    expect(wrapper.text()).not.toContain('+ เพิ่มคำถาม')
    await wrapper.find('#name').setValue(WRITER)
    await wrapper.find('#password').setValue('ผิด')
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(wrapper.text()).toContain('ชื่อหรือรหัสผ่านไม่ถูกต้อง')
    await wrapper.find('#password').setValue('password-1')
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(router.currentRoute.value.path).toBe('/')
    expect(wrapper.text()).toContain(WRITER)
  })

  it('the very first visit creates the head account (two matching passwords)', async () => {
    const { wrapper, router } = await openScreen('/', '', { setup: true })
    expect(wrapper.text()).toContain('ตั้งค่าครั้งแรก')
    await wrapper.find('#name').setValue('สมหญิง')
    await wrapper.find('#password').setValue('password-long-1')
    await wrapper.find('#again').setValue('password-long-2')
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(wrapper.text()).toContain('ไม่ตรงกัน')
    await wrapper.find('#again').setValue('password-long-1')
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(router.currentRoute.value.path).toBe('/')
    expect(wrapper.text()).toContain('หัวหน้าผู้ตรวจ')
  })

  it('signing out returns to the sign-in page', async () => {
    const { wrapper, router } = await openScreen('/')
    await press(wrapper, 'ออกจากระบบ').trigger('click')
    await settle()
    expect(router.currentRoute.value.name).toBe('login')
  })
})

describe('what each role sees', () => {
  it('a writer has no approve, publish or accounts; the account page is closed to them', async () => {
    const { wrapper, router } = await openScreen('/faq/C99-001', WRITER)
    expect(wrapper.text()).not.toContain('อนุมัติ (ผู้ตรวจ)')
    expect(wrapper.text()).not.toContain('เลิกใช้ข้อนี้')
    expect(wrapper.find('a[href="#/users"]').exists()).toBe(false)
    await router.push('/users')
    expect(router.currentRoute.value.path).toBe('/')
  })

  it('a reviewer can approve but not publish; only the head sees accounts', async () => {
    const { wrapper } = await openScreen('/faq/C99-001', REVIEWER)
    expect(wrapper.text()).toContain('อนุมัติ (ผู้ตรวจ)')
    expect(wrapper.find('a[href="#/users"]').exists()).toBe(false)
    const head = await openScreen('/', HEAD)
    expect(head.wrapper.find('a[href="#/users"]').exists()).toBe(true)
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
    expect(wrapper.findAll('button').some((b) => b.text().startsWith('เผยแพร่แล้ว'))).toBe(false) // counts follow the search
    await wrapper.find('input[type=search]').setValue('')
    await wrapper.find('form').trigger('submit')
    await settle()
    const chip = wrapper.findAll('button').find((b) => b.text().startsWith('เผยแพร่แล้ว'))
    await chip.trigger('click')
    await settle()
    expect(wrapper.findAll('tbody tr')).toHaveLength(1)
  })
})

describe('adding and editing', () => {
  it('a new question is saved and the page moves to it', async () => {
    const { wrapper, router } = await openScreen('/new', WRITER)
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
  it('the writer cannot approve their own work, another person can, and publishing waits for the head and the document', async () => {
    const { wrapper, api, pinia } = await openScreen('/faq/C99-001', HEAD)
    await wrapper.find('#answer').setValue('ยืมได้ครั้งละ 7 วัน (ตรวจแล้ว)')
    await wrapper.find('form').trigger('submit')
    await settle()
    await press(wrapper, 'อนุมัติ (ผู้ตรวจ)').trigger('click')
    await settle()
    expect(wrapper.text()).toContain('คนละคน')

    await api.logout(); await api.login(REVIEWER, 'password-1')
    await press(wrapper, 'อนุมัติ (ผู้ตรวจ)').trigger('click')
    await settle()
    expect(useFaqs(pinia).item.stage).toBe('reviewed')
    expect(await api.act('publish', { id: 'C99-001', version: 2 })).toMatchObject({ code: 'forbidden' })

    await api.logout(); await api.login(HEAD, 'password-1')
    await api.act('certify', { id: 'd2' })
    await press(wrapper, 'เผยแพร่ให้ผู้ใช้').trigger('click')
    await settle()
    expect(useFaqs(pinia).item.stage).toBe('published')
    expect(useNotice(pinia).failed).toBe(false)
  })

  it('a retired FAQ can be brought back', async () => {
    const { wrapper, pinia } = await openScreen('/faq/C99-001', HEAD)
    await press(wrapper, 'เลิกใช้ข้อนี้').trigger('click')
    await settle()
    expect(useFaqs(pinia).item.stage).toBe('held')
    await press(wrapper, 'นำกลับมาใช้').trigger('click')
    await settle()
    expect(useFaqs(pinia).item.stage).toBe('test_draft')
  })
})

describe('documents', () => {
  it('lists documents and the head certifies one; a reviewer sees no certify button', async () => {
    const { wrapper } = await openScreen('/documents')
    expect(wrapper.findAll('tbody tr')).toHaveLength(2)
    await press(wrapper, 'รับรอง').trigger('click')
    await settle()
    expect(wrapper.findAll('tbody tr').map((r) => r.text()).join(' ')).not.toContain('ยังไม่ได้รับรอง')
    const reviewer = await openScreen('/documents', REVIEWER)
    expect(press(reviewer.wrapper, 'รับรอง')).toBeUndefined()
  })
})

describe('accounts (head)', () => {
  it('adds an account, changes a role, and the last head cannot be closed', async () => {
    const { wrapper } = await openScreen('/users')
    expect(wrapper.findAll('tbody tr')).toHaveLength(3)
    await wrapper.find('input[aria-label=ชื่อ]').setValue('มือใหม่')
    await wrapper.find('input[type=password][aria-label=รหัสผ่าน]').setValue('password-new-1')
    await wrapper.findAll('form').at(0).trigger('submit')
    await settle()
    expect(wrapper.findAll('tbody tr')).toHaveLength(4)
    await wrapper.findAll('tbody tr').at(3).find('select').setValue('reviewer')
    await settle()
    expect(wrapper.text()).toContain('เปลี่ยนบทบาทแล้ว')
    await press(wrapper, 'ปิดบัญชี').trigger('click') // the first row is the only head
    await settle()
    expect(wrapper.text()).toContain('อย่างน้อย 1 คน')
  })
})

describe('own password', () => {
  it('needs the old one and two matching new ones', async () => {
    const { wrapper, router } = await openScreen('/password', WRITER)
    await wrapper.find('#old').setValue('ผิด')
    await wrapper.find('#next').setValue('password-new-1')
    await wrapper.find('#again').setValue('password-new-1')
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(wrapper.text()).toContain('รหัสผ่านเดิมไม่ถูกต้อง')
    await wrapper.find('#old').setValue('password-1')
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(router.currentRoute.value.path).toBe('/')
  })
})

describe('questions nobody answered', () => {
  it('lists groups with how often they were asked, and the closest existing FAQ when there is one', async () => {
    const { wrapper } = await openScreen('/unmet', WRITER)
    const cards = wrapper.findAll('article')
    expect(cards).toHaveLength(2)
    expect(cards[0].text()).toContain('ถาม 4 ครั้ง')
    expect(cards[0].text()).toContain('ยืมเก้าอี้สมมติได้กี่วัน')
    expect(cards[1].text()).not.toContain('ใกล้กับข้อที่มีอยู่แล้ว')
    expect(wrapper.find('a[href="#/unmet"]').exists()).toBe(true)
  })

  it('a question with no close FAQ opens a new one with the words of the user filled in', async () => {
    const { wrapper, router } = await openScreen('/unmet', WRITER)
    await press(wrapper, 'สร้าง FAQ จากคำถามนี้').trigger('click')
    await settle()
    expect(router.currentRoute.value.path).toBe('/new')
    expect(wrapper.find('#question').element.value).toBe('ซื้อสลากกินแบ่งที่ไหน')
    expect(wrapper.find('#answer').element.value).toBe('')
  })

  it('a question close to an existing FAQ adds its wording to that FAQ as other ways of asking', async () => {
    const { wrapper, router } = await openScreen('/unmet', WRITER)
    await press(wrapper, 'เปิดข้อนั้น แล้วเพิ่มเป็นคำถามแบบอื่น').trigger('click')
    await settle()
    expect(router.currentRoute.value.path).toBe('/faq/C99-001')
    const lines = wrapper.find('#phrasings').element.value.split('\n')
    expect(lines).toContain('ยืมเก้าอี้ได้นานเท่าไร')
    expect(lines).toContain('ขอยืมเก้าอี้ได้กี่วัน')
  })

  it('the other kind and the window can be chosen', async () => {
    const { wrapper } = await openScreen('/unmet', WRITER)
    await wrapper.find('select[aria-label=ประเภท]').setValue('unsure')
    await settle()
    expect(wrapper.text()).toContain('ไม่มีคำถามในช่วงนี้')
  })
})

describe('learning from what users picked', () => {
  it('a reviewer sees the wording and the FAQ picked, and accepting removes it from the list', async () => {
    const { wrapper } = await openScreen('/lessons', REVIEWER)
    expect(wrapper.text()).toContain('ลูกเรียนได้ถึงกี่ขวบถึงเบิกค่าหมอได้')
    expect(wrapper.text()).toContain('บุตรใช้สิทธิรักษาพยาบาลได้ถึงอายุเท่าไร')
    await press(wrapper, 'ให้บอทจำ').trigger('click')
    await settle()
    expect(wrapper.text()).toContain('ยังไม่มีบทเรียนใหม่')
  })

  it('a writer can read them but not decide', async () => {
    const { wrapper } = await openScreen('/lessons', WRITER)
    expect(wrapper.text()).toContain('ผู้ตรวจเป็นผู้ตัดสิน')
    expect(press(wrapper, 'ให้บอทจำ')).toBeUndefined()
  })
})

describe('adding a legal document', () => {
  const LONG = 'มาตรา 1 ข้อความสมมติสำหรับทดสอบ ใช้กับตัวอย่างเท่านั้น และไม่ใช่กฎหมายจริงแต่อย่างใด'

  it('a writer pastes the text, sees a preview, and the new document waits for the head to certify it', async () => {
    const { wrapper } = await openScreen('/documents', WRITER)
    await wrapper.find('#doc-title').setValue('ระเบียบสมมติใหม่')
    await wrapper.find('#doc-text').setValue(LONG)
    expect(wrapper.text()).toContain('ตัวอย่างข้อความที่จะบันทึก')
    expect(wrapper.text()).toContain('มาตรา 1 ข้อความสมมติ')
    await wrapper.findAll('form').at(0).trigger('submit')
    await settle()
    expect(wrapper.text()).toContain('เพิ่มเอกสารแล้ว')
    expect(wrapper.findAll('tbody tr')).toHaveLength(3)
    expect(wrapper.text()).toContain('ระเบียบสมมติใหม่')
    expect(wrapper.find('#doc-title').element.value).toBe('')
    expect(press(wrapper, 'รับรอง')).toBeUndefined() // only the head certifies
  })

  it('too short a text and a repeated title are explained and nothing is added', async () => {
    const { wrapper } = await openScreen('/documents', WRITER)
    await wrapper.find('#doc-title').setValue('ระเบียบสมมติใหม่')
    await wrapper.find('#doc-text').setValue('สั้น')
    await wrapper.findAll('form').at(0).trigger('submit')
    await settle()
    expect(wrapper.text()).toContain('สั้นเกินไป')
    await wrapper.find('#doc-title').setValue('เอกสารสมมติ')
    await wrapper.find('#doc-text').setValue(LONG)
    await wrapper.findAll('form').at(0).trigger('submit')
    await settle()
    expect(wrapper.text()).toContain('มีเอกสารชื่อนี้อยู่แล้ว')
    expect(wrapper.findAll('tbody tr')).toHaveLength(2)
  })
})

describe('the list divided by kind of welfare', () => {
  it('offers each kind with its count, filters to one, and keeps the choice in the address', async () => {
    const { wrapper, router } = await openScreen('/')
    const options = wrapper.findAll('#kind option').map((o) => o.text())
    expect(options[0]).toContain('ทุกประเภท (3)')
    expect(options).toContain('หมวดตัวอย่าง (2)')
    expect(wrapper.findAll('tbody tr')).toHaveLength(3)
    await wrapper.find('#kind').setValue('C98')
    await settle()
    expect(router.currentRoute.value.query.category).toBe('C98')
    expect(wrapper.findAll('tbody tr')).toHaveLength(1)
    await wrapper.find('#kind').setValue('')
    await settle()
    expect(wrapper.findAll('tbody tr')).toHaveLength(3)
  })

  it('opening the list at an address that names a kind shows that kind only', async () => {
    const { wrapper } = await openScreen('/?category=C99')
    expect(wrapper.findAll('tbody tr')).toHaveLength(2)
    expect(wrapper.find('#kind').element.value).toBe('C99')
  })
})

describe('the table and its pages', () => {
  it('scrolls sideways inside its own frame and has a column for each fact', async () => {
    const { wrapper } = await openScreen('/')
    const frame = wrapper.find('[role=region]')
    expect(frame.classes()).toContain('overflow-x-auto')
    const heads = wrapper.findAll('thead th').map((h) => h.text())
    expect(heads).toEqual(['รหัส', 'คำถาม', 'ประเภทสวัสดิการ', 'สถานะ', 'เวอร์ชัน', 'บอทตอบ'])
    expect(wrapper.find('table').classes()).toEqual(expect.arrayContaining(['w-max', 'min-w-full']))
    const question = wrapper.findAll('tbody tr').at(0).findAll('td').at(1)
    expect(question.classes().join(' ')).toContain('min-w-[20rem]') // the long column keeps a readable width
  })

  it('shows one page at a time, moves between pages, and keeps the page in the address', async () => {
    const { wrapper, router } = await openScreen('/?size=2')
    expect(wrapper.findAll('tbody tr')).toHaveLength(2)
    expect(wrapper.text()).toContain('แสดง 1–2 จาก 3 รายการ')
    await wrapper.find('button[aria-label="หน้าถัดไป"]').trigger('click')
    await settle()
    expect(router.currentRoute.value.query.page).toBe('2')
    expect(wrapper.findAll('tbody tr')).toHaveLength(1)
    expect(wrapper.text()).toContain('แสดง 3–3 จาก 3 รายการ')
    expect(wrapper.find('button[aria-label="หน้าถัดไป"]').attributes('disabled')).toBeDefined()
    await wrapper.find('#kind').setValue('C99') // a new choice starts again from page 1
    await settle()
    expect(router.currentRoute.value.query.page).toBeUndefined()
    expect(wrapper.findAll('tbody tr')).toHaveLength(2)
  })

  it('opening an address on a page that no longer exists shows the last page, not an empty one', async () => {
    const { wrapper } = await openScreen('/?size=2&page=9')
    expect(wrapper.findAll('tbody tr')).toHaveLength(1)
  })

  it('page buttons never exceed seven and show where the gaps are', () => {
    const at = (page) => mount(Pagination, { props: { total: 95, size: 10, page } })
    const middle = at(5).findAll('.join-item').map((b) => b.text())
    expect(middle).toEqual(['‹', '1', '…', '4', '5', '6', '…', '10', '›'])
    const start = at(1)
    expect(start.find('button[aria-label="หน้าก่อนหน้า"]').attributes('disabled')).toBeDefined()
    expect(start.text()).toContain('แสดง 1–10 จาก 95 รายการ')
    const emitted = at(5)
    emitted.findAll('button').find((b) => b.text() === '6').trigger('click')
    expect(emitted.emitted('update:page')[0]).toEqual([6])
  })
})

describe('room for tables', () => {
  it('a table page gets the wide frame', async () => {
    const { wrapper } = await openScreen('/')
    expect(wrapper.find('main').classes()).toContain('max-w-7xl')
  })

  it('a form page stays narrow enough to read', async () => {
    const { wrapper } = await openScreen('/new')
    expect(wrapper.find('main').classes()).toContain('max-w-4xl')
  })
})

describe('the server pages the list', () => {
  it('the screen holds only the page it shows and asks the server for the next one', async () => {
    const { wrapper, api, pinia } = await openScreen('/?size=2')
    expect(useFaqs(pinia).rows).toHaveLength(2) // not the whole list cut up on this side
    expect(useFaqs(pinia).total).toBe(3)
    const ask = vi.spyOn(api, 'list')
    await wrapper.find('button[aria-label="หน้าถัดไป"]').trigger('click')
    await settle()
    expect(ask).toHaveBeenCalledTimes(1)
    expect(ask).toHaveBeenCalledWith({ q: '', stage: '', category: '', page: 2, size: 2 })
    expect(useFaqs(pinia).rows).toHaveLength(1)
  })

  it('a new filter asks for page 1 again', async () => {
    const { wrapper, api } = await openScreen('/?size=2&page=2')
    const ask = vi.spyOn(api, 'list')
    await wrapper.find('#kind').setValue('C99')
    await settle()
    expect(ask).toHaveBeenCalledWith({ q: '', stage: '', category: 'C99', page: 1, size: 2 })
  })
})

describe('the review queue of AI drafts (D-19)', () => {
  it('lists the drafts with the most serious open observations first and opens one', async () => {
    const { wrapper, router } = await openScreen('/queue', REVIEWER)
    const rows = wrapper.findAll('tbody tr')
    expect(rows).toHaveLength(2)
    expect(rows[0].text()).toContain('ยืมโต๊ะสมมติ')
    expect(rows[0].find('.badge-error').text()).toBe('1')
    await rows[0].find('button').trigger('click')
    await settle()
    expect(router.currentRoute.value.path).toBe('/faq/C99-002')
  })
  it('a writer sees no link to the queue', async () => {
    const { wrapper } = await openScreen('/', WRITER)
    expect(wrapper.find('a[href="#/queue"]').exists()).toBe(false)
    expect((await openScreen('/', REVIEWER)).wrapper.find('a[href="#/queue"]').exists()).toBe(true)
  })
  it('an AI draft cannot be approved until the evidence is opened and the serious observation is answered', async () => {
    const { wrapper, api } = await openScreen('/faq/C99-002', REVIEWER)
    expect(wrapper.text()).toContain('ข้อสังเกตของผู้ช่วยตรวจ AI')
    await press(wrapper, 'อนุมัติ (ผู้ตรวจ)').trigger('click')
    await settle()
    expect(wrapper.text()).toContain('ยังไม่ได้เปิดดูหลักฐาน')

    await press(wrapper, 'เปิดดูหลักฐาน (ระบบบันทึกว่าท่านตรวจ)').trigger('click')
    await settle()
    expect(wrapper.text()).toContain('ท่านเปิดดูหลักฐานแล้ว')
    await press(wrapper, 'อนุมัติ (ผู้ตรวจ)').trigger('click')
    await settle()
    expect(wrapper.text()).toContain('ยังมีข้อสังเกตระดับสูงที่ยังไม่ได้พิจารณา 1 ข้อ')

    const high = wrapper.find('article[data-severity="high"]')
    await high.find('input').setValue('ผู้ใช้กลุ่มนี้ไม่เกี่ยวกับอายุ')
    await high.find('form').trigger('submit')
    await settle()
    expect(wrapper.text()).toContain('พิจารณาแล้วโดย ผู้ตรวจ')
    await press(wrapper, 'อนุมัติ (ผู้ตรวจ)').trigger('click')
    await settle()
    expect((await api.faq('C99-002')).data.item.stage).toBe('reviewed')
  })
  it('an empty note does not answer an observation', async () => {
    const { wrapper } = await openScreen('/faq/C99-002', REVIEWER)
    await wrapper.find('article[data-severity="high"] form').trigger('submit')
    await settle()
    expect(wrapper.text()).toContain('ใส่บันทึกการพิจารณา')
    expect(wrapper.text()).not.toContain('พิจารณาแล้วโดย')
  })
})

describe('the daily round of unanswered questions', () => {
  it('the head sees the schedule and the last rounds and can run it now; others see no link', async () => {
    const { wrapper, router } = await openScreen('/daily', HEAD)
    expect(wrapper.text()).toContain('ผู้ดูแลระบบเป็นผู้ตั้งเวลา')
    expect(wrapper.text()).toContain('เปิด เริ่มทุกวันเวลา 06:00 น.')
    expect(wrapper.findAll('tbody tr')).toHaveLength(2)
    await press(wrapper, 'รันตอนนี้').trigger('click')
    await settle()
    expect(wrapper.text()).toContain('เริ่มรอบประจำวันแล้ว')
    expect(wrapper.findAll('tbody tr')).toHaveLength(3)
    expect(router.currentRoute.value.path).toBe('/daily')
    expect((await openScreen('/', REVIEWER)).wrapper.find('a[href="#/daily"]').exists()).toBe(false)
    expect((await openScreen('/', HEAD)).wrapper.find('a[href="#/daily"]').exists()).toBe(true)
  })
  it('a reviewer who opens the address is sent away', async () => {
    const { router } = await openScreen('/daily', REVIEWER)
    expect(router.currentRoute.value.path).toBe('/')
  })
})
