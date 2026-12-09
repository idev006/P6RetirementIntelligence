import { defineStore } from 'pinia'
import { inject, ref } from 'vue'

// Accounts (head only) and the signed-in person's own password.
export const useAccounts = defineStore('accounts', () => {
  const api = inject('api')
  const rows = ref([])

  async function fetchAll() {
    const reply = await api.users()
    if (reply.kind !== 'error') rows.value = reply.data.users
    return reply
  }

  async function change(action, fields) {
    const reply = await api.userAction(action, fields)
    if (reply.kind !== 'error') await fetchAll()
    return reply
  }

  const changePassword = (old, next) => api.password(old, next)

  return { rows, fetchAll, change, changePassword }
})
