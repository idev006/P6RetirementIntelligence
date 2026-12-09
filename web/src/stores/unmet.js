import { defineStore } from 'pinia'
import { inject, ref } from 'vue'

// Questions users asked that no FAQ answered (no who: only text, how often, when).
export const useUnmet = defineStore('unmet', () => {
  const api = inject('api')
  const groups = ref([])
  const total = ref(0)
  const stages = ref({})
  const days = ref(30)
  const kind = ref('no_faq')

  async function fetchAll() {
    const reply = await api.unmet({ days: days.value, kind: kind.value })
    if (reply.kind !== 'error') ({ groups: groups.value, total: total.value, stages: stages.value } = reply.data)
    return reply
  }

  return { groups, total, stages, days, kind, fetchAll }
})
