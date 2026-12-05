import api from '../config/api'

// Calendar events are shared with every admin; notes are private to the
// signed-in officer (the backend scopes them by X-Demo-User).

export async function getCalendarRange(start, end) {
  const response = await api.get('/admin/calendar', { params: { start, end } })
  return response.data
}

// Read-only look-ahead used by the student dashboard. The backend only
// exposes shared events (no officer notes) for any signed-in user.
export async function getUpcomingEvents(days = 30) {
  const response = await api.get('/calendar/upcoming', { params: { days } })
  return response.data
}

export async function createCalendarEvent(payload) {
  const response = await api.post('/admin/calendar/events', payload)
  return response.data
}

export async function updateCalendarEvent(id, payload) {
  const response = await api.patch(`/admin/calendar/events/${id}`, payload)
  return response.data
}

export async function deleteCalendarEvent(id) {
  await api.delete(`/admin/calendar/events/${id}`)
}

export async function getDailyNote(date) {
  const response = await api.get('/admin/calendar/notes', { params: { date } })
  return response.data
}

export async function saveDailyNote(date, content) {
  const response = await api.put(
    '/admin/calendar/notes',
    { content },
    { params: { date } }
  )
  return response.data
}
