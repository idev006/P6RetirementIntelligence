import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import { createApi } from './api/index.js'
import { createAppRouter } from './router.js'
import { useSession } from './stores/session.js'
import './style.css'

const app = createApp(App)
const pinia = createPinia()
const api = createApi()
app.provide('api', api)
app.use(pinia)
const session = useSession(pinia)
await session.load()
const router = createAppRouter(pinia)
api.onAuthLost(() => { session.expire(); router.push('/login') }) // timed out or closed elsewhere
app.use(router)
app.mount('#app')
