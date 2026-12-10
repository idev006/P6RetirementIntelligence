import { createRouter, createWebHashHistory } from 'vue-router'
import HomeView from './views/HomeView.vue'
import CalculatorView from './views/CalculatorView.vue'
import { bySlug } from './calculators/index.js'

export function createCalcRouter(history = createWebHashHistory()) {
  return createRouter({
    history,
    scrollBehavior: () => ({ top: 0 }),
    routes: [
      { path: '/', name: 'home', component: HomeView },
      {
        path: '/c/:slug', name: 'calculator', component: CalculatorView, props: true,
        beforeEnter: (to) => (bySlug(to.params.slug) ? true : { name: 'home' }),
      },
      { path: '/:rest(.*)*', redirect: '/' },
    ],
  })
}
