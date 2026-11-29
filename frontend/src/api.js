const TOKEN_KEY = 'gapfinder_token'
const USER_KEY = 'gapfinder_user'

export function getToken() {
  return localStorage.getItem(TOKEN_KEY) || ''
}

export function getSavedUser() {
  try {
    const raw = localStorage.getItem(USER_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

export function saveAuth(token, user) {
  localStorage.setItem(TOKEN_KEY, token)
  localStorage.setItem(USER_KEY, JSON.stringify(user))
}

export function clearAuth() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
}

async function request(path, options = {}) {
  const token = getToken()
  const headers = { ...(options.headers || {}) }
  if (token) {
    headers.Authorization = `Bearer ${token}`
  }
  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }

  const res = await fetch(path, { ...options, headers })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    if (res.status === 401 && !path.includes('/auth/')) {
      clearAuth()
    }
    throw new Error(data.detail || `Request failed (${res.status})`)
  }
  return data
}

export const api = {
  health: () => request('/api/health'),
  login: (email, password) =>
    request('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  register: (name, email, password) =>
    request('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({ name, email, password }),
    }),
  me: () => request('/api/auth/me'),
  configureLlm: (provider, api_key) =>
    request('/api/config/llm', {
      method: 'POST',
      body: JSON.stringify({ provider, api_key }),
    }),

  listDocuments: () => request('/api/documents'),
  uploadDocument: (file, docType) => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('doc_type', docType)
    return request('/api/documents/upload', { method: 'POST', body: fd })
  },
  getDocumentChunks: (docId) => request(`/api/documents/${docId}/chunks`),
  deleteDocument: (docId) => request(`/api/documents/${docId}`, { method: 'DELETE' }),

  getTopics: () => request('/api/topics'),
  buildTopics: () => request('/api/topics/build', { method: 'POST' }),

  generateQuiz: (payload) =>
    request('/api/quiz/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listAttempts: () => request('/api/quiz/attempts'),
  getAttempt: (id) => request(`/api/quiz/attempts/${id}`),
  submitQuiz: (id, answers) =>
    request(`/api/quiz/attempts/${id}/submit`, {
      method: 'POST',
      body: JSON.stringify({ answers }),
    }),

  getGapReport: () => request('/api/gap-report'),
  getRevisionPlan: () => request('/api/revision-plan'),
  generateRevisionPlan: (days_available, hours_per_day) =>
    request('/api/revision-plan/generate', {
      method: 'POST',
      body: JSON.stringify({ days_available, hours_per_day }),
    }),

  getProgress: () => request('/api/progress'),

  getChat: () => request('/api/chat'),
  askChat: (topic_name, question) =>
    request('/api/chat/ask', {
      method: 'POST',
      body: JSON.stringify({ topic_name, question }),
    }),
  clearChat: () => request('/api/chat', { method: 'DELETE' }),

  resetDemo: () => request('/api/demo/reset', { method: 'POST' }),
  clearWorkspace: () => request('/api/workspace/clear', { method: 'POST' }),
}
