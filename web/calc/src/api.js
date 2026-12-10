// The two calls of the calculator server. Both are POST so that nothing typed ends up in an address or a log.
export function createApi(send = (...args) => fetch(...args)) {
  async function post(path, body) {
    const response = await send(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    return response.json()
  }

  return {
    calculators: (code) => post('api/calculators', { code }),
    compute: (rule, inputs, code) => post('api/compute', { rule, inputs, code }),
  }
}
