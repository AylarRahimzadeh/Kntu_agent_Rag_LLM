import api from '../config/api'

export async function listDocuments(params = {}, options = {}) {
  const { data } = await api.get('/admin/dataset', {
    params,
    signal: options.signal,
  })
  return data
}

export async function getDocument(docId, options = {}) {
  const { data } = await api.get(`/admin/dataset/${encodeURIComponent(docId)}`, {
    signal: options.signal,
  })
  return data
}

export async function getMarkdown(docId, options = {}) {
  const { data } = await api.get(
    `/admin/dataset/${encodeURIComponent(docId)}/markdown`,
    { signal: options.signal },
  )
  return data
}

export async function getArticle(docId, articleNo, options = {}) {
  const { data } = await api.get(
    `/admin/dataset/${encodeURIComponent(docId)}/articles/${articleNo}`,
    { signal: options.signal },
  )
  return data
}

export async function getSentences(docId, articleNo, options = {}) {
  const { data } = await api.get(
    `/admin/dataset/${encodeURIComponent(docId)}/sentences`,
    { params: articleNo ? { article_no: articleNo } : {}, signal: options.signal },
  )
  return data
}

export async function searchDocument(docId, q, limit = 30) {
  const { data } = await api.get(
    `/admin/dataset/${encodeURIComponent(docId)}/search`,
    { params: { q, limit } },
  )
  return data
}

export async function patchDocument(docId, patch) {
  // Legacy sidecar fields (year/approving_body/topic/status); supervisor only.
  const { data } = await api.patch(
    `/admin/dataset/${encodeURIComponent(docId)}`,
    patch,
  )
  return data
}

export async function patchDocumentMetadata(docId, patch) {
  // Jalali metadata written to manifest + knowledge JSONL by the shared service.
  const { data } = await api.patch(
    `/admin/dataset/${encodeURIComponent(docId)}/metadata`,
    patch,
  )
  return data
}

export async function fetchFile(docId) {
  // A plain <a href> would not send the X-Demo-User header used by the
  // existing demo auth, so fetch the blob through axios and open that.
  const response = await api.get(
    `/admin/dataset/${encodeURIComponent(docId)}/file`,
    { responseType: 'blob' },
  )
  return response.data
}

export function fileUrl(docId) {
  // Kept for diagnostics/backward compatibility; the admin page uses the
  // authenticated blob path above.
  return `/api/admin/dataset/${encodeURIComponent(docId)}/file`
}
