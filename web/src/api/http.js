import { text } from '../text.js'

// The real client: talks to the Python studio API on the same address. Same methods as stub.js.
// A request the server refuses because the person is no longer signed in calls the handler.
export function createHttpApi(base = '') {
  let csrf = ''
  let authLost = () => {}

  async function request(path, options = {}) {
    try {
      const response = await fetch(base + path, {
        ...options,
        headers: { 'Content-Type': 'application/json', 'X-Studio': '1', 'X-Token': csrf },
        credentials: 'same-origin',
      })
      const reply = await response.json()
      if (response.status === 401 && path !== '/api/login') authLost()
      return reply
    } catch {
      return { kind: 'error', text: text.offline, code: 'offline', data: {} }
    }
  }
  const post = (path, body = {}) => request(path, { method: 'POST', body: JSON.stringify(body) })

  return {
    async meta() {
      const meta = await request('/api/meta')
      csrf = meta.csrf || ''
      return meta
    },
    onAuthLost(handler) { authLost = handler },
    login: (name, password) => post('/api/login', { name, password }),
    setup: (name, password) => post('/api/setup', { name, password }),
    logout: () => post('/api/logout'),
    password: (old, next) => post('/api/password', { old, new: next }),
    users: () => request('/api/users'),
    unmet: ({ days = 30, kind = 'no_faq' } = {}) =>
      request(`/api/unmet?${new URLSearchParams({ days, kind })}`),
    lessons: () => request('/api/lessons'),
    decideLesson: (key, decision) => post('/api/lesson', { key, decision }),
    userAction: (action, fields) => post(`/api/users/${action}`, fields),
    list: ({ q = '', stage = '', category = '', page = 1, size = 25 } = {}) =>
      request(`/api/list?${new URLSearchParams({ q, stage, category, page, size })}`),
    faq: (id = '') => request(`/api/faq?${new URLSearchParams({ id })}`),
    documents: () => request('/api/documents'),
    addDocument: ({ title, issuer = '', text }) => post('/api/documents/add', { title, issuer, text }),
    daily: () => request('/api/daily'),
    dailyRun: () => post('/api/daily_run'),
    queue: ({ page = 1, size = 25 } = {}) => request(`/api/queue?${new URLSearchParams({ page, size })}`),
    resolve: (finding, resolution) => post('/api/resolve', { finding, resolution }),
    save: (form) => post('/api/save', form),
    act: (action, { id, version }) => post(`/api/${action}`, { id, version }),
  }
}
