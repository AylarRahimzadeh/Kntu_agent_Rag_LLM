import api from '../config/api'

export async function getActiveAnnouncements() {
  const response = await api.get('/announcements/active')
  return response.data
}

export async function listAnnouncements(options = {}) {
  const response = await api.get('/admin/announcements', { signal: options.signal })
  return response.data
}

export async function createAnnouncement(payload) {
  const response = await api.post('/admin/announcements', payload)
  return response.data
}

export async function updateAnnouncement(id, payload) {
  const response = await api.patch(`/admin/announcements/${id}`, payload)
  return response.data
}

export async function deleteAnnouncement(id) {
  const response = await api.delete(`/admin/announcements/${id}`)
  return response.data
}
