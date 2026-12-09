import { onBeforeUnmount, onMounted } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { text } from '../text.js'

// Ask before leaving a page that has typed but unsaved changes (also when only the id changes).
export function useLeaveGuard(isDirty) {
  const warn = (event) => { if (isDirty()) event.preventDefault() }
  const ask = () => (isDirty() ? window.confirm(text.leave) : true)
  onMounted(() => window.addEventListener('beforeunload', warn))
  onBeforeUnmount(() => window.removeEventListener('beforeunload', warn))
  onBeforeRouteLeave(ask)
  onBeforeRouteUpdate(ask)
}
