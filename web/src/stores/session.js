import { defineStore } from 'pinia'
import { inject, ref } from 'vue'

// Who is using the screen and the lists that come with the API (categories, stages, ...).
export const useSession = defineStore('session', () => {
  const api = inject('api')
  const ready = ref(false)
  const failed = ref('')
  const who = ref('')
  const title = ref('จัดการ FAQ')
  const categories = ref([])
  const audiences = ref({})
  const stages = ref({})

  async function load() {
    const meta = await api.meta()
    if (meta.kind === 'error') {
      failed.value = meta.text
      return false
    }
    who.value = meta.who
    title.value = meta.title
    categories.value = meta.categories
    audiences.value = meta.audiences
    stages.value = meta.stages
    ready.value = true
    return true
  }

  async function setWho(name) {
    const reply = await api.who(name)
    if (reply.kind !== 'error') who.value = name.trim()
    return reply
  }

  return { ready, failed, who, title, categories, audiences, stages, load, setWho }
})
