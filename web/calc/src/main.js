import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import { createApi } from './api.js'
import { createCalcRouter } from './router.js'
import './style.css'

const app = createApp(App)
app.provide('api', createApi())
app.use(createPinia())
app.use(createCalcRouter())
app.mount('#app')
