import { defineStore } from 'pinia'
import { inject, ref } from 'vue'

export const useDocuments = defineStore('documents', () => {
  const api = inject('api')
  const rows = ref([])

  async function fetchAll() {
    const reply = await api.documents()
    if (reply.kind !== 'error') rows.value = reply.data.documents
    return reply
  }

  async function certify(id) {
    const reply = await api.act('certify', { id, version: '' })
    if (reply.kind !== 'error') await fetchAll()
    return reply
  }

  async function add(fields) {
    const reply = await api.addDocument(fields)
    if (reply.kind !== 'error') await fetchAll()
    return reply
  }

  return { rows, fetchAll, certify, add }
})
