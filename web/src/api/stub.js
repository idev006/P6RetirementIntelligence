import meta from '../../contract/meta.json'
import list from '../../contract/list.json'
import faq from '../../contract/faq.json'
import documents from '../../contract/documents.json'

// A stand-in for the Python API, built from the shared contract samples.
// It lets the screen run and be tested with no backend. It mirrors only the few rules a screen
// needs in order to behave; the real rules live in the Python engine and are tested there.
const ok = (text = '', data = {}) => ({ kind: 'info', text, code: 'ok', data })
const no = (text, code = 'refused', data = {}) => ({ kind: 'error', text, code, data })
const copy = (value) => JSON.parse(JSON.stringify(value))

export function createStubApi() {
  const state = {
    who: '',
    rows: copy(list.data.rows),
    items: { 'C99-001': copy(faq.data.item) },
    documents: copy(documents.data.documents),
    stages: copy(meta.stages),
  }
  const find = (id) => state.items[id]
  const row = (id) => state.rows.find((r) => r.faq_id === id)
  const counts = () =>
    state.rows.reduce((all, r) => ({ ...all, [r.stage]: (all[r.stage] || 0) + 1 }), {})
  const label = (stage) => state.stages[stage]

  function setStage(id, stage) {
    row(id).stage = stage
    if (find(id)) { find(id).stage = stage; find(id).stage_label = label(stage) }
  }

  return {
    async meta() { return { ...copy(meta), who: state.who } },
    async list({ q = '', stage = '' } = {}) {
      const words = q.toLowerCase().split(/\s+/).filter(Boolean)
      const rows = state.rows.filter((r) =>
        (!stage || r.stage === stage) &&
        words.every((w) => `${r.faq_id} ${r.question} ${r.category}`.toLowerCase().includes(w)))
      return ok('', { rows: copy(rows), counts: counts(), stages: copy(state.stages) })
    },
    async faq(id = '') {
      const extra = {
        categories: copy(meta.categories), audiences: copy(meta.audiences),
        documents: state.documents.map((d) => d.title),
      }
      if (!id) return ok('', { item: {}, ...extra })
      return find(id) ? ok('', { item: copy(find(id)), ...extra }) : no('ไม่พบข้อนี้', 'unknown', extra)
    },
    async documents() { return ok('', { documents: copy(state.documents) }) },
    async who(name) { state.who = name.trim(); return ok('', { who: state.who }) },
    async save(form) {
      if (!state.who) return no('กรุณาใส่ชื่อของท่านก่อน', 'no_name')
      if (!form.question.trim()) return no('ยังไม่ได้บันทึก: ยังไม่ได้ใส่คำถาม')
      if (!form.id && !form.confirm) {
        const near = state.rows.find((r) => r.question === form.question.trim())
        if (near) return no('มีคำถามคล้ายกันอยู่แล้ว', 'similar',
          { similar: [{ faq_id: near.faq_id, question: near.question, score: 1 }] })
      }
      const id = form.id || `${form.category}-${901 + state.rows.filter((r) => r.faq_id.startsWith(form.category)).length}`
      const version = (find(id)?.version || 0) + (form.answer ? 1 : 0)
      const item = {
        ...(find(id) || {}), ...form, faq_id: id, version, author: state.who, reviewer: '', machine: false,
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
      const item = find(id)
      if (action === 'certify') {
        state.documents.find((d) => d.id === id).status = 'current'
        return ok('รับรองเอกสารแล้ว')
      }
      if (!item) return no('ไม่พบข้อนี้', 'unknown')
      if (String(version) !== String(item.version)) return no('มีคนแก้ข้อนี้ไปแล้ว กรุณาเปิดหน้าใหม่แล้วตรวจอีกครั้ง', 'stale')
      if (action === 'approve') {
        if (item.machine) return no('ข้อนี้เป็นร่างที่โปรแกรมคัดมา ต้องมีเจ้าหน้าที่ตรวจ แก้ และกด "บันทึก" ก่อน')
        if (item.author === state.who) return no('ผู้อนุมัติต้องเป็นคนละคนกับผู้เขียน')
        item.reviewer = state.who; setStage(id, 'reviewed')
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
