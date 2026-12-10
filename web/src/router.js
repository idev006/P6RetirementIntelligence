import { createRouter, createWebHashHistory } from 'vue-router'
import { useNotice } from './stores/notice.js'
import { useSession } from './stores/session.js'
import AccountView from './views/AccountView.vue'
import DocumentsView from './views/DocumentsView.vue'
import EditView from './views/EditView.vue'
import LessonsView from './views/LessonsView.vue'
import ListView from './views/ListView.vue'
import DailyView from './views/DailyView.vue'
import QueueView from './views/QueueView.vue'
import LoginView from './views/LoginView.vue'
import UnmetView from './views/UnmetView.vue'
import UsersView from './views/UsersView.vue'

export function createAppRouter(pinia) {
  const router = createRouter({
    history: createWebHashHistory(),
    routes: [
      { path: '/', name: 'list', component: ListView, meta: { wide: true } },
      { path: '/new', name: 'new', component: EditView },
      { path: '/faq/:id', name: 'edit', component: EditView, props: true },
      { path: '/documents', name: 'documents', component: DocumentsView, meta: { wide: true } },
      { path: '/daily', name: 'daily', component: DailyView, meta: { needs: 'daily_run', wide: true } },
      { path: '/queue', name: 'queue', component: QueueView, meta: { wide: true } },
      { path: '/unmet', name: 'unmet', component: UnmetView },
      { path: '/lessons', name: 'lessons', component: LessonsView },
      { path: '/users', name: 'users', component: UsersView, meta: { needs: 'users', wide: true } },
      { path: '/password', name: 'password', component: AccountView },
      { path: '/login', name: 'login', component: LoginView },
      { path: '/:rest(.*)*', redirect: '/' },
    ],
  })
  router.beforeEach((to) => {
    const session = useSession(pinia)
    if (!session.ready) return
    if (!session.user) return to.name === 'login' ? undefined : { name: 'login', query: { back: to.fullPath } }
    if (to.name === 'login') return '/'
    if (to.meta.needs && !session.can(to.meta.needs)) return '/'
  })
  router.afterEach(() => useNotice(pinia).pageChanged())
  return router
}
