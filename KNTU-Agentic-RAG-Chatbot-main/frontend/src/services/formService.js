import api from '../config/api'

/**
 * Download a form file through the authenticated /api/forms/{doc_id}/file
 * endpoint. Uses axios so the X-Demo-User header interceptor is applied.
 */
export async function downloadFormFile(form) {
  const docId = form?.doc_id
  if (!docId) throw new Error('missing form doc_id')
  const { data } = await api.get(`/forms/${encodeURIComponent(docId)}/file`, {
    responseType: 'blob',
  })
  const objectUrl = URL.createObjectURL(data)
  try {
    const anchor = document.createElement('a')
    anchor.href = objectUrl
    anchor.download = form.filename || `${docId}${form.file_ext || ''}`
    document.body.appendChild(anchor)
    anchor.click()
    anchor.remove()
  } finally {
    URL.revokeObjectURL(objectUrl)
  }
}
