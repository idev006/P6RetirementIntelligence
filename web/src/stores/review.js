import { defineStore } from 'pinia'
import { inject, ref } from 'vue'

// The AI drafts waiting for a person (D-19), and what a reviewer does with the AI reviewer's observations.
export const useReview = defineStore('review', () => {
  const api = inject('api')
  const rows = ref([])
  const total = ref(0)
  const loading = ref(false)

  async function fetchQueue({ page = 1, size = 25 } = {}) {
    loading.value = true
    const reply = await api.queue({ page, size })
    loading.value = false
    if (reply.kind !== 'error') ({ rows: rows.value, total: total.value } = reply.data)
    return reply
  }

  // Says that this person opened the evidence of this version: approving an AI draft needs it.
  const openEvidence = (item) => api.act('open_evidence', { id: item.faq_id, version: item.version })
  const resolve = (finding, resolution) => api.resolve(finding, resolution)

  return { rows, total, loading, fetchQueue, openEvidence, resolve }
})
