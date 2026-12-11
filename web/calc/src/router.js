import { createRouter, createWebHashHistory } from 'vue-router'
import HomeView from './views/HomeView.vue'
import CalculatorView from './views/CalculatorView.vue'
import MyRightsView from './views/MyRightsView.vue'
import AllRightsView from './views/AllRightsView.vue'
import { bySlug } from './calculators/index.js'

export function createCalcRouter(history = createWebHashHistory()) {
  return createRouter({
    history,
    scrollBehavior: () => ({ top: 0 }),
    routes: [
      { path: '/', name: 'home', component: HomeView },
      { path: '/me', name: 'me', component: MyRightsView },
      { path: '/all', name: 'all', component: AllRightsView },
      {
        path: '/c/:slug', name: 'calculator', component: CalculatorView, props: true,
        beforeEnter: (to) => (bySlug(to.params.slug) ? true : { name: 'home' }),
      },
      { path: '/:rest(.*)*', redirect: '/' },
    ],
  })
}
