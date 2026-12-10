import { defineStore } from 'pinia'
import { inject, ref } from 'vue'

// Ways of asking that users pointed at a FAQ; the bot learns one only when staff accept it.
export const useLessons = defineStore('lessons', () => {
  const api = inject('api')
  const lessons = ref([])
  const doubtful = ref([])

  async function fetchAll() {
    const reply = await api.lessons()
    if (reply.kind !== 'error') ({ lessons: lessons.value, doubtful: doubtful.value } = reply.data)
    return reply
  }

  const decide = (key, decision) => api.decideLesson(key, decision)

  return { lessons, doubtful, fetchAll, decide }
})
