import api from '../config/api'

// Roadmap 4.3 — read-only, role-aware notification feed.
export async function listNotifications({ limit = 12, days = 7, signal } = {}) {
  const { data } = await api.get('/notifications', {
    params: { limit, days },
    signal,
  })
  return data
}
