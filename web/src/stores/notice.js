import { defineStore } from 'pinia'
import { ref } from 'vue'

// The one-line message after an action. `flash` survives the next page change (used before
// navigating); `show` stays on the current page only.
export const useNotice = defineStore('notice', () => {
  const message = ref('')
  const failed = ref(false)
  let armed = false

  const show = (text, isFailure = false) => { message.value = text; failed.value = isFailure; armed = false }
  const flash = (text, isFailure = false) => { show(text, isFailure); armed = true }
  const clear = () => { message.value = ''; failed.value = false; armed = false }
  const pageChanged = () => { if (armed) armed = false; else clear() }
  const report = (reply) => show(reply.text, reply.kind === 'error')

  return { message, failed, show, flash, clear, pageChanged, report }
})
