import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import { createApi } from './api/index.js'
import { createAppRouter } from './router.js'
import { useSession } from './stores/session.js'
import './style.css'

const app = createApp(App)
const pinia = createPinia()
app.provide('api', createApi())
app.use(pinia)
await useSession(pinia).load()
app.use(createAppRouter(pinia))
app.mount('#app')
