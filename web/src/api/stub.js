import meta from '../../contract/meta.json'
import list from '../../contract/list.json'
import faq from '../../contract/faq.json'
import documents from '../../contract/documents.json'
import users from '../../contract/users.json'
import unmet from '../../contract/unmet.json'
import lessons from '../../contract/lessons.json'
import queue from '../../contract/queue.json'
import daily from '../../contract/daily.json'

// A stand-in for the Python API, built from the shared contract samples.
// It lets the screen run and be tested with no backend. It mirrors only the few rules a screen
// needs in order to behave; the real rules live in the Python engines and are tested there.
const ok = (text = '', data = {}) => ({ kind: 'info', text, code: 'ok', data })
const no = (text, code = 'refused', data = {}) => ({ kind: 'error', text, code, data })
const copy = (value) => JSON.parse(JSON.stringify(value))
const rank = Object.fromEntries(Object.keys(meta.roles).map((role, n) => [role, n + 1]))

// Two AI drafts waiting for a person, with what the AI reviewer found (the queue sample says how many of each).
function aiDrafts() {
  const base = copy(faq.data.item)
  const findings = {
    'C99-002': [
      { id: 1, severity: 'high', kind: 'missing_condition', problem: 'ตกเงื่อนไขอายุ 60 ปี', look_at: 'เอกสารสมมติ ข้อ 2', source: 'faq-reviewer', resolved_by: '', resolved_at: '', resolution: '' },
      { id: 2, severity: 'medium', kind: 'unclear', problem: 'ถ้อยคำกำกวม', look_at: 'เอกสารสมมติ ข้อ 3', source: 'faq-reviewer', resolved_by: '', resolved_at: '', resolution: '' },
    ],
    'C99-003': [
      { id: 3, severity: 'low', kind: 'wrong_reference', problem: 'ไม่ระบุตำแหน่งหลักฐาน', look_at: '', source: 'faq-reviewer', resolved_by: '', resolved_at: '', resolution: '' },
    ],
  }
  return Object.fromEntries(queue.data.rows.map((r) => [r.faq_id, {
    ...base, faq_id: r.faq_id, question: r.question, version: r.version, stage: 'ai_draft', stage_label: '2 ร่างคำตอบโดย AI ยังไม่มีคนตรวจ',
    author: 'AI-ร่างคำตอบ (Fable 5.2)', machine: true, ai_draft: true, findings: findings[r.faq_id],
  }]))
}

export function createStubApi({ setup = false } = {}) {
  const state = {
    setup,
    user: null,
    staff: setup ? [] : [
      { name: 'หัวหน้า', role: 'head', password: 'password-1', active: true },
      { name: 'ผู้ตรวจ', role: 'reviewer', password: 'password-1', active: true },
      { name: 'เจ้าหน้าที่', role: 'writer', password: 'password-1', active: true },
    ],
    rows: copy(list.data.rows),
    items: { 'C99-001': copy(faq.data.item), ...aiDrafts() },
    viewed: new Set(),
    daily: copy(daily.data),
    documents: copy(documents.data.documents),
    stages: copy(meta.stages),
  }
  const find = (id) => state.items[id]
  const row = (id) => state.rows.find((r) => r.faq_id === id)
  const label = (stage) => state.stages[stage]
  const can = (action) => !!state.user && rank[state.user.role] >= rank[meta.permissions[action] || 'writer']
  const guard = (action) => {
    if (!state.user) return no('กรุณาเข้าสู่ระบบ', 'auth')
    if (!can(action)) return no(`ท่านไม่มีสิทธิ์ทำรายการนี้ (ต้องเป็น${meta.roles[meta.permissions[action]]}ขึ้นไป)`, 'forbidden')
    return null
  }
  const setStage = (id, stage) => {
    row(id).stage = stage
    if (find(id)) { find(id).stage = stage; find(id).stage_label = label(stage) }
  }
  const signIn = (account) => { state.user = { name: account.name, role: account.role }; return ok('', copy(state.user)) }

  return {
    async meta() {
      const full = { ...copy(meta), setup: state.setup, user: state.user && copy(state.user) }
      return state.user ? full : { title: full.title, setup: full.setup, user: null, csrf: '', roles: full.roles, permissions: full.permissions }
    },
    onAuthLost() {},
    async login(name, password) {
      const account = state.staff.find((s) => s.name.toLowerCase() === name.trim().toLowerCase())
      if (!account || !account.active || account.password !== password) return no('ชื่อหรือรหัสผ่านไม่ถูกต้อง (หรือบัญชีถูกปิด)', 'bad_login')
      return signIn(account)
    },
    async setup(name, password) {
      if (!state.setup) return no('ตั้งค่าครั้งแรกไปแล้ว', 'already')
      if (password.length < 8) return no('รหัสผ่านต้องยาวอย่างน้อย 8 ตัวอักษร')
      const account = { name: name.trim(), role: 'head', password, active: true }
      state.staff.push(account); state.setup = false
      return signIn(account)
    },
    async logout() { state.user = null; return ok() },
    async password(old, next) {
      const me = state.staff.find((s) => s.name === state.user?.name)
      if (!me || me.password !== old) return no('รหัสผ่านเดิมไม่ถูกต้อง')
      if (next.length < 8) return no('รหัสผ่านต้องยาวอย่างน้อย 8 ตัวอักษร')
      me.password = next
      return ok('เปลี่ยนรหัสผ่านแล้ว')
    },
    async users() {
      return guard('users') || ok('', { users: state.staff.map(({ name, role, active }) => ({ name, role, active })), roles: copy(meta.roles) })
    },
    async userAction(action, { name, role, password }) {
      const denied = guard('users')
      if (denied) return denied
      if (action === 'add') {
        if (state.staff.some((s) => s.name.toLowerCase() === name.toLowerCase())) return no('มีชื่อนี้อยู่แล้ว')
        state.staff.push({ name, role, password, active: true })
        return ok('เพิ่มบัญชีแล้ว')
      }
      const account = state.staff.find((s) => s.name === name)
      if (!account) return no('ไม่พบชื่อนี้', 'unknown')
      const heads = state.staff.filter((s) => s.role === 'head' && s.active)
      const last = heads.length === 1 && heads[0] === account
      if (action === 'role') { if (last && role !== 'head') return no('ต้องมีหัวหน้าผู้ตรวจอย่างน้อย 1 คน'); account.role = role; return ok('เปลี่ยนบทบาทแล้ว') }
      if (action === 'reset') { account.password = password; return ok('ตั้งรหัสผ่านใหม่แล้ว') }
      if (action === 'disable') { if (last) return no('ต้องมีหัวหน้าผู้ตรวจอย่างน้อย 1 คน'); account.active = false; return ok('ปิดบัญชีแล้ว') }
      account.active = true
      return ok('เปิดบัญชีแล้ว')
    },
    async lessons() {
      if (!state.user) return no('กรุณาเข้าสู่ระบบ', 'auth')
      const data = copy(lessons.data)
      data.lessons = data.lessons.filter((x) => !(state.decided || []).includes(x.key))
      return ok('', data)
    },
    async decideLesson(key, decision) {
      const denied = guard('lesson')
      if (denied) return denied
      state.decided = [...(state.decided || []), key]
      return ok(decision === 'accept' ? 'บอทจำแล้ว ครั้งหน้าถามแบบนี้จะเจอข้อนี้' : 'ไม่ใช้ข้อนี้แล้ว')
    },
    async unmet({ days = 30, kind = 'no_faq' } = {}) {
      if (!state.user) return no('กรุณาเข้าสู่ระบบ', 'auth')
      const data = copy(unmet.data)
      if (kind === 'unsure') data.groups = []
      return ok('', { ...data, days, kind, stages: copy(state.stages) })
    },
    async list({ q = '', stage = '', category = '', page = 1, size = 25 } = {}) {
      if (!state.user) return no('กรุณาเข้าสู่ระบบ', 'auth')
      const words = q.toLowerCase().split(/\s+/).filter(Boolean)
      const matching = state.rows.filter((r) =>
        words.every((w) => `${r.faq_id} ${r.question} ${r.category}`.toLowerCase().includes(w)))
      const ofKind = matching.filter((r) => !category || r.category_code === category)
      const stageCounts = ofKind.reduce((all, r) => ({ ...all, [r.stage]: (all[r.stage] || 0) + 1 }), {})
      const kindCounts = matching.filter((r) => !stage || r.stage === stage)
        .reduce((all, r) => ({ ...all, [r.category_code]: (all[r.category_code] || 0) + 1 }), {})
      const found = ofKind.filter((r) => !stage || r.stage === stage)
      const last = Math.max(1, Math.ceil(found.length / size))
      const now = Math.min(Math.max(page, 1), last)
      return ok('', { rows: copy(found.slice((now - 1) * size, now * size)), total: found.length, page: now, size,
                      counts: stageCounts, stages: copy(state.stages), categories: copy(meta.categories),
                      category_counts: kindCounts })
    },
    async faq(id = '') {
      if (!state.user) return no('กรุณาเข้าสู่ระบบ', 'auth')
      const extra = {
        categories: copy(meta.categories), audiences: copy(meta.audiences),
        documents: state.documents.map((d) => d.title),
      }
      if (!id) return ok('', { item: {}, ...extra })
      return find(id) ? ok('', { item: copy(find(id)), ...extra }) : no('ไม่พบข้อนี้', 'unknown', extra)
    },
    async daily() { return state.user ? ok('', copy(state.daily)) : no('กรุณาเข้าสู่ระบบ', 'auth') },
    async dailyRun() {
      const denied = guard('daily_run')
      if (denied) return denied
      if (state.daily.running) return no('มีรอบที่กำลังทำงานอยู่ รอให้จบก่อน', 'running')
      state.daily.runs.unshift({ id: state.daily.runs.length + 1, trigger: 'manual', by: state.user.name, started: 'now',
                                 finished: 'now', status: 'ok', summary: 'เตรียม 40 ข้อ' })
      return ok('เริ่มรอบประจำวันแล้ว ดูผลที่ตารางด้านล่างอีกครู่', { id: state.daily.runs[0].id })
    },
    async queue({ page = 1, size = 25 } = {}) {
      if (!state.user) return no('กรุณาเข้าสู่ระบบ', 'auth')
      const waiting = Object.values(state.items).filter((i) => i.stage === 'ai_draft').map((i) => ({
        faq_id: i.faq_id, category_code: i.category_code, category: i.category, question: i.question, version: i.version,
        high: i.findings.filter((f) => f.severity === 'high' && !f.resolved_at).length,
        medium: i.findings.filter((f) => f.severity === 'medium' && !f.resolved_at).length,
        low: i.findings.filter((f) => f.severity === 'low' && !f.resolved_at).length, findings: i.findings.length,
      })).sort((a, b) => b.high - a.high || b.medium - a.medium || b.low - a.low)
      return ok('', { rows: waiting.slice((page - 1) * size, page * size), total: waiting.length, page, size })
    },
    async resolve(finding, resolution) {
      const denied = guard('resolve')
      if (denied) return denied
      if (!resolution.trim()) return no('ใส่บันทึกการพิจารณา (แก้แล้ว หรือเหตุที่ไม่เป็นปัญหา)', 'no_resolution')
      const found = Object.values(state.items).flatMap((i) => i.findings || []).find((f) => f.id === Number(finding))
      if (!found) return no('ไม่พบข้อสังเกตนี้', 'unknown')
      Object.assign(found, { resolved_by: state.user.name, resolved_at: 'now', resolution })
      return ok('บันทึกการพิจารณาแล้ว')
    },
    async documents() { return guard('documents') || ok('', { documents: copy(state.documents) }) },
    async addDocument({ title, text }) {
      const denied = guard('document_add')
      if (denied) return denied
      if (!title.trim()) return no('ยังไม่ได้เพิ่มเอกสาร: ยังไม่ได้ใส่ชื่อเอกสาร')
      if (text.trim().length < 50) return no('ยังไม่ได้เพิ่มเอกสาร: ข้อความสั้นเกินไป (อย่างน้อย 50 ตัวอักษร)')
      if (state.documents.some((d) => d.title.toLowerCase() === title.trim().toLowerCase())) {
        return no('มีเอกสารชื่อนี้อยู่แล้ว ใช้ชื่ออื่น', 'duplicate')
      }
      const id = `u-${state.documents.length + 1}`
      state.documents.push({ id, title: title.trim(), status: 'unreviewed' })
      return ok('เพิ่มเอกสารแล้ว ยังไม่ได้รับรอง หัวหน้าผู้ตรวจต้องรับรองว่าเป็นฉบับปัจจุบันก่อนเผยแพร่คำตอบที่อ้างถึง', { id, chars: text.length })
    },
    async save(form) {
      const denied = guard('save')
      if (denied) return denied
      if (!form.question.trim()) return no('ยังไม่ได้บันทึก: ยังไม่ได้ใส่คำถาม')
      if (!form.id && !form.confirm) {
        const near = state.rows.find((r) => r.question === form.question.trim())
        if (near) return no('มีคำถามคล้ายกันอยู่แล้ว', 'similar',
          { similar: [{ faq_id: near.faq_id, question: near.question, score: 1 }] })
      }
      const id = form.id || `${form.category}-${901 + state.rows.filter((r) => r.faq_id.startsWith(form.category)).length}`
      const version = (find(id)?.version || 0) + (form.answer ? 1 : 0)
      const item = {
        ...(find(id) || {}), ...form, faq_id: id, version, author: state.user.name, reviewer: '', machine: false,
        phrasings: form.phrasings.split('\n').filter(Boolean), stage: form.answer ? 'expert_draft' : 'question',
        stage_label: label(form.answer ? 'expert_draft' : 'question'), evidence: copy(form.evidence),
        category_code: form.category || find(id)?.category_code,
      }
      state.items[id] = item
      if (!row(id)) state.rows.push({ faq_id: id, category: '', priority: 2, question: '', version, stage: item.stage, serving: false })
      Object.assign(row(id), { question: form.question, version, stage: item.stage })
      return ok(form.answer ? 'บันทึกแล้ว รอผู้ตรวจ' : 'บันทึกคำถามแล้ว ยังไม่มีคำตอบ', { id })
    },
    async act(action, { id, version }) {
      const denied = guard(action)
      if (denied) return denied
      const item = find(id)
      if (action === 'certify') {
        state.documents.find((d) => d.id === id).status = 'current'
        return ok('รับรองเอกสารแล้ว')
      }
      if (!item) return no('ไม่พบข้อนี้', 'unknown')
      if (String(version) !== String(item.version)) return no('มีคนแก้ข้อนี้ไปแล้ว กรุณาเปิดหน้าใหม่แล้วตรวจอีกครั้ง', 'stale')
      if (action === 'open_evidence') { state.viewed.add(`${id}:${item.version}:${state.user.name}`); return ok('บันทึกว่าท่านเปิดดูหลักฐานแล้ว') }
      if (action === 'approve' && item.ai_draft) {
        if (!state.viewed.has(`${id}:${item.version}:${state.user.name}`)) return no('อนุมัติไม่ได้: ท่านยังไม่ได้เปิดดูหลักฐานของเวอร์ชันนี้ (เปิดแผง "หลักฐาน" ก่อน)', 'evidence_not_opened')
        const left = item.findings.filter((f) => f.severity === 'high' && !f.resolved_at).length
        if (left) return no(`อนุมัติไม่ได้: ยังมีข้อสังเกตระดับสูงที่ยังไม่ได้พิจารณา ${left} ข้อ (ใส่บันทึกว่าแก้แล้วหรือเหตุที่ไม่เป็นปัญหา)`, 'high_open')
        item.reviewer = state.user.name; setStage(id, 'reviewed')
        return ok('อนุมัติแล้ว รอเผยแพร่')
      }
      if (action === 'approve') {
        if (item.machine) return no('ข้อนี้เป็นร่างที่โปรแกรมคัดมา ต้องมีเจ้าหน้าที่ตรวจ แก้ และกด "บันทึก" ก่อน')
        if (item.author === state.user.name) return no('ผู้อนุมัติต้องเป็นคนละคนกับผู้เขียน')
        item.reviewer = state.user.name; setStage(id, 'reviewed')
        return ok('อนุมัติแล้ว รอเผยแพร่')
      }
      if (action === 'return') { setStage(id, 'returned'); return ok('ส่งกลับให้ผู้เขียนแก้แล้ว') }
      if (action === 'publish') {
        const stale = item.evidence.some((e) => state.documents.find((d) => d.title === e.document)?.status !== 'current')
        if (stale) return no('เผยแพร่ไม่ได้: เอกสารอ้างอิงยังไม่ได้รับรองว่าเป็นฉบับปัจจุบัน (ดูหน้า "เอกสาร")')
        setStage(id, 'published'); row(id).serving = true
        return ok('เผยแพร่แล้ว ผู้ใช้จะได้รับคำตอบฉบับนี้')
      }
      if (action === 'remove') { item.before = item.stage; setStage(id, 'held'); row(id).serving = false; return ok('เลิกใช้ข้อนี้แล้ว บอทจะไม่ตอบข้อนี้ (กู้คืนได้)') }
      if (action === 'restore') { setStage(id, item.before || 'expert_draft'); return ok('นำกลับมาใช้แล้ว') }
      return no('ไม่รู้จักคำสั่ง', 'unknown')
    },
  }
}
