import { createHttpApi } from './http.js'
import { createStubApi } from './stub.js'

// Both clients have the same methods (METHODS).
// `npm run dev:stub` (or ?stub in the address) runs the screen with no backend.
export function createApi() {
  const asked = typeof location !== 'undefined' && new URLSearchParams(location.search).has('stub')
  return __STUB__ || asked ? createStubApi() : createHttpApi()
}

export const METHODS = ['meta', 'onAuthLost', 'login', 'setup', 'logout', 'password', 'users', 'userAction', 'unmet',
  'lessons', 'decideLesson',
  'list', 'faq', 'documents', 'addDocument', 'daily', 'dailyRun', 'queue', 'resolve', 'save', 'act']
