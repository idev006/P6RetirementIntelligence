import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import App from '../src/App.vue'
import { createStubApi } from '../src/api/stub.js'
import { createAppRouter } from '../src/router.js'
import { useSession } from '../src/stores/session.js'

// The whole screen on the stub, at the given address (hash route).
export async function openScreen(route = '/', who = 'ก') {
  const api = createStubApi()
  const pinia = createPinia()
  await api.who(who)
  const router = createAppRouter(pinia)
  const wrapper = mount(App, { global: { plugins: [pinia, router], provide: { api } } })
  await useSession(pinia).load()
  router.push(route)
  await router.isReady()
  await flushPromises()
  return { wrapper, api, pinia, router }
}

export const settle = flushPromises
