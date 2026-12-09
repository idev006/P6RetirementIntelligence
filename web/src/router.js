import { createRouter, createWebHashHistory } from 'vue-router'
import { useNotice } from './stores/notice.js'
import { useSession } from './stores/session.js'
import DocumentsView from './views/DocumentsView.vue'
import EditView from './views/EditView.vue'
import ListView from './views/ListView.vue'
import WhoView from './views/WhoView.vue'

export function createAppRouter(pinia) {
  const router = createRouter({
    history: createWebHashHistory(),
    routes: [
      { path: '/', name: 'list', component: ListView },
      { path: '/new', name: 'new', component: EditView },
      { path: '/faq/:id', name: 'edit', component: EditView, props: true },
      { path: '/documents', name: 'documents', component: DocumentsView },
      { path: '/who', name: 'who', component: WhoView },
      { path: '/:rest(.*)*', redirect: '/' },
    ],
  })
  router.beforeEach((to) => {
    const session = useSession(pinia)
    if (session.ready && !session.who && to.name !== 'who') return { name: 'who', query: { back: to.fullPath } }
  })
  router.afterEach(() => useNotice(pinia).pageChanged())
  return router
}
