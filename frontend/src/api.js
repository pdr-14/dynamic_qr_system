import { reactive } from 'vue'

const TOKEN_KEY = 'dqr_token'

function readToken() {
  try {
    return localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

export const auth = reactive({
  token: readToken(),
  set(token) {
    this.token = token
    try { localStorage.setItem(TOKEN_KEY, token) } catch { /* private mode */ }
  },
  clear() {
    this.token = null
    try { localStorage.removeItem(TOKEN_KEY) } catch { /* private mode */ }
  },
})

function formatDetail(detail) {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map((e) => String(e.msg).replace(/^Value error, /, '')).join('; ')
  return 'Request failed'
}

/** Small fetch wrapper. Paths are relative so the app works under a sub-path. */
export async function api(path, { method = 'GET', body, blob = false } = {}) {
  const headers = {}
  if (auth.token) headers.Authorization = `Bearer ${auth.token}`
  let payload = body
  if (body !== undefined && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }

  const res = await fetch(`api/${path}`, { method, headers, body: payload })
  if (res.status === 401 && path !== 'login') {
    auth.clear()
    location.hash = '#/login'
    throw new Error('Session expired, please log in again')
  }
  if (!res.ok) {
    let message = res.statusText
    try { message = formatDetail((await res.json()).detail) } catch { /* not JSON */ }
    throw new Error(message)
  }
  if (blob) return res.blob()
  if (res.status === 204) return null
  return res.json()
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    return false
  }
}
