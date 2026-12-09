import { defineStore } from 'pinia'
import { computed, inject, ref } from 'vue'

// Who is signed in, what their role may do, and the lists that come with the API.
// The server decides what is allowed; `can` only decides which buttons to show.
export const useSession = defineStore('session', () => {
  const api = inject('api')
  const ready = ref(false)
  const failed = ref('')
  const setup = ref(false)
  const user = ref(null)
  const title = ref('จัดการ FAQ')
  const roles = ref({})
  const permissions = ref({})
  const categories = ref([])
  const audiences = ref({})
  const stages = ref({})

  const rank = computed(() => Object.fromEntries(Object.keys(roles.value).map((r, n) => [r, n + 1])))
  const roleLabel = computed(() => (user.value ? roles.value[user.value.role] : ''))
  const can = (action) =>
    !!user.value && rank.value[user.value.role] >= rank.value[permissions.value[action] || Object.keys(roles.value)[0]]

  async function load() {
    const meta = await api.meta()
    if (meta.kind === 'error') {
      failed.value = meta.text
      return false
    }
    failed.value = ''
    setup.value = meta.setup
    user.value = meta.user
    title.value = meta.title
    roles.value = meta.roles
    permissions.value = meta.permissions
    categories.value = meta.categories || []
    audiences.value = meta.audiences || {}
    stages.value = meta.stages || {}
    ready.value = true
    return true
  }

  async function signIn(name, password) {
    const reply = await (setup.value ? api.setup(name, password) : api.login(name, password))
    if (reply.kind !== 'error') await load()
    return reply
  }

  async function signOut() {
    await api.logout()
    await load()
  }

  const expire = () => { user.value = null }

  return { ready, failed, setup, user, title, roles, permissions, categories, audiences, stages,
           roleLabel, can, load, signIn, signOut, expire }
})
