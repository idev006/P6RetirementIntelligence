import { text } from '../text.js'

// The real client: talks to the Python studio API on the same address. Same methods as stub.js.
export function createHttpApi(base = '') {
  let token = ''

  async function request(path, options = {}) {
    try {
      const response = await fetch(base + path, {
        ...options,
        headers: { 'Content-Type': 'application/json', 'X-Token': token },
        credentials: 'same-origin',
      })
      return await response.json()
    } catch {
      return { kind: 'error', text: text.offline, code: 'offline', data: {} }
    }
  }
  const post = (path, body) => request(path, { method: 'POST', body: JSON.stringify(body) })

  return {
    async meta() {
      const meta = await request('/api/meta')
      token = meta.token || ''
      return meta
    },
    list: ({ q = '', stage = '' } = {}) => request(`/api/list?${new URLSearchParams({ q, stage })}`),
    faq: (id = '') => request(`/api/faq?${new URLSearchParams({ id })}`),
    documents: () => request('/api/documents'),
    who: (name) => post('/api/who', { name }),
    save: (form) => post('/api/save', form),
    act: (action, { id, version }) => post(`/api/${action}`, { id, version }),
  }
}
