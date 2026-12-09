import { defineStore } from 'pinia'
import { computed, inject, ref } from 'vue'

const blankEvidence = () => ({ document: '', locator: '', quote: '' })
const emptyForm = () => ({
  id: '', version: 0, category: '', question: '', phrasings: '', answer: '', key: '', spoken: '',
  audience: '', effective: '', priority: '2', evidence: [blankEvidence()],
})

// The list of FAQs, and the one being edited (item = what was saved, form = what is typed).
export const useFaqs = defineStore('faqs', () => {
  const api = inject('api')
  const rows = ref([])
  const counts = ref({})
  const categories = ref([])
  const total = ref(0)
  const page = ref(1)
  const categoryCounts = ref({})
  const stages = ref({})
  const loading = ref(false)
  const item = ref({})
  const form = ref(emptyForm())
  const documents = ref([])
  const similar = ref([])
  let saved = JSON.stringify(form.value)

  const dirty = computed(() => JSON.stringify(form.value) !== saved)
  const isNew = computed(() => !form.value.id)

  async function fetchList(query = {}) {
    loading.value = true
    const reply = await api.list(query)
    loading.value = false
    if (reply.kind !== 'error') {
      ({ rows: rows.value, counts: counts.value, stages: stages.value, total: total.value, page: page.value } = reply.data)
      categories.value = reply.data.categories
      categoryCounts.value = reply.data.category_counts
    }
    return reply
  }

  function remember() { saved = JSON.stringify(form.value) }

  async function open(id = '', prefill = {}) {
    similar.value = []
    const reply = await api.faq(id)
    documents.value = reply.data.documents || []
    if (reply.kind === 'error') return reply
    item.value = reply.data.item
    const it = item.value
    form.value = id ? {
      id: it.faq_id, version: it.version, category: it.category_code, question: it.question,
      phrasings: (it.phrasings || []).join('\n'), answer: it.answer, key: it.key, spoken: it.spoken,
      audience: it.audience, effective: it.effective, priority: String(it.priority),
      evidence: it.evidence.length ? it.evidence.map((e) => ({ ...e })) : [blankEvidence()],
    } : emptyForm()
    remember()
    // Words taken from a real user's question: staff see them in the form and decide whether to save.
    if (prefill.question && !id) form.value.question = prefill.question
    const have = new Set(form.value.phrasings.split('\n').filter(Boolean).concat(form.value.question))
    const added = [...new Set(prefill.phrasings || [])].filter((p) => p && !have.has(p))
    if (added.length) form.value.phrasings = [form.value.phrasings, ...added].filter(Boolean).join('\n')
    return reply
  }

  async function save(confirm = false) {
    const reply = await api.save({ ...form.value, confirm })
    similar.value = reply.code === 'similar' ? reply.data.similar : []
    if (reply.kind !== 'error') remember()
    return reply
  }

  const act = (action) => api.act(action, { id: item.value.faq_id, version: item.value.version })
  const addEvidence = () => form.value.evidence.push(blankEvidence())

  return { rows, total, page, counts, categories, categoryCounts, stages, loading, item, form, documents, similar, dirty, isNew,
           fetchList, open, save, act, addEvidence }
})
