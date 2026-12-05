import api from '../config/api'

// Roadmap 4.4 — read-only admin audit trail. Only real fields from
// `document_index_events` are sent back by the API; this client adds nothing.
export async function getAuditLog({
  actor,
  action,
  status,
  days,
  page = 1,
  pageSize = 20,
  signal,
} = {}) {
  const params = { page, page_size: pageSize }
  if (actor) params.actor = actor
  if (action) params.action = action
  if (status) params.status = status
  if (days) params.days = days
  const { data } = await api.get('/admin/audit', { params, signal })
  return data
}
