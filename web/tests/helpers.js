import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import App from '../src/App.vue'
import { createStubApi } from '../src/api/stub.js'
import { createAppRouter } from '../src/router.js'
import { useSession } from '../src/stores/session.js'

// Names of the stub's three accounts (password 'password-1' for all).
export const HEAD = 'หัวหน้า'
export const REVIEWER = 'ผู้ตรวจ'
export const WRITER = 'เจ้าหน้าที่'

// The whole screen on the stub, at the given address (hash route). `as` is who is signed in
// ('' = nobody; setup: true = no account exists yet).
export async function openScreen(route = '/', as = HEAD, { setup = false } = {}) {
  const api = createStubApi({ setup })
  if (as) await api.login(as, 'password-1')
  const pinia = createPinia()
  const router = createAppRouter(pinia)
  const wrapper = mount(App, { global: { plugins: [pinia, router], provide: { api } } })
  await useSession(pinia).load()
  router.push(route)
  await router.isReady()
  await flushPromises()
  return { wrapper, api, pinia, router }
}

export const settle = flushPromises
