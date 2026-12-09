import { defineStore } from 'pinia'
import { inject, ref } from 'vue'

// The daily round of unanswered questions: its schedule (set by the system administrator) and the last rounds.
export const useDaily = defineStore('daily', () => {
  const api = inject('api')
  const status = ref({ enabled: false, time: '', limit: 0, days: 1, next: '', running: false, runs: [] })

  async function fetchStatus() {
    const reply = await api.daily()
    if (reply.kind !== 'error') status.value = reply.data
    return reply
  }

  async function runNow() {
    const reply = await api.dailyRun()
    await fetchStatus()
    return reply
  }

  return { status, fetchStatus, runNow }
})
