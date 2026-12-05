import api from '../config/api'

export async function getAnalytics(days = 7) {
  const { data } = await api.get('/admin/analytics', { params: { days } })
  return data
}

export async function getOperations(days = 7) {
  // Tasks for today + a short real activity timeline (roadmap 1.3).
  const { data } = await api.get('/admin/operations', { params: { days } })
  return data
}

export async function getEngineHealth() {
  // Live engine reachability, collection/models, last sync and fallback events.
  const { data } = await api.get('/admin/engine-health')
  return data
}

export async function getSettings() {
  const { data } = await api.get('/admin/settings')
  return data
}

export async function updateSettings(settings) {
  const { data } = await api.put('/admin/settings', settings)
  return data
}

export async function resetSettings() {
  const { data } = await api.post('/admin/settings/reset')
  return data
}

export async function getModels() {
  // { embedding: {id: {label, ...}}, reranker: {id: {label}} } from the live engine
  const { data } = await api.get('/admin/models')
  return data
}

export async function setAgenticMode(enabled) {
  // Instant Agentic-V2 flip — separate from the batched settings save so the
  // admin can A/B the two pipelines live mid-demo.
  const { data } = await api.post('/admin/agentic-mode', { enabled })
  return data
}

export async function getSystemEvents() {
  // Recent degradation/fallback events (fusion fallback, dead arms, ...).
  const { data } = await api.get('/admin/system-events')
  return data.events
}

export async function clearSystemEvents() {
  const { data } = await api.post('/admin/system-events/clear')
  return data
}

export async function getUsers(options = {}) {
  const { data } = await api.get('/admin/users', { signal: options.signal })
  return data
}

export async function createUser(payload) {
  const { data } = await api.post('/admin/users', payload)
  return data
}

export async function updateUser(username, patch) {
  const { data } = await api.patch(`/admin/users/${encodeURIComponent(username)}`, patch)
  return data
}

export async function resetUserPassword(username, newPassword) {
  const { data } = await api.post(`/admin/users/${encodeURIComponent(username)}/password`, {
    new_password: newPassword,
  })
  return data
}

export async function deleteUser(username) {
  const { data } = await api.delete(`/admin/users/${encodeURIComponent(username)}`)
  return data
}

export async function getUserActivity(username, limit = 20) {
  const { data } = await api.get(`/admin/users/${encodeURIComponent(username)}/activity`, {
    params: { limit },
  })
  return data
}

// ---------- Frequent Prompts (FAQs) ----------

export async function getPrompts(options = {}) {
  const { data } = await api.get('/admin/prompts', { signal: options.signal })
  return data
}

export async function createPrompt(payload) {
  const { data } = await api.post('/admin/prompts', payload)
  return data
}

export async function updatePrompt(id, patch) {
  const { data } = await api.patch(`/admin/prompts/${id}`, patch)
  return data
}

export async function deletePrompt(id) {
  const { data } = await api.delete(`/admin/prompts/${id}`)
  return data
}

export async function reorderPrompts(items) {
  const { data } = await api.patch('/admin/prompts/reorder', { items })
  return data
}
