import api from '../config/api'

export async function createJob(file, onUploadProgress) {
  const form = new FormData()
  form.append('file', file)
  const res = await api.post('/ingestion/jobs', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress,
  })
  return res.data
}

export async function listJobs() {
  const res = await api.get('/ingestion/jobs')
  return res.data
}

export async function getJob(jobId) {
  const res = await api.get(`/ingestion/jobs/${jobId}`)
  return res.data
}

export async function getJobPreview(jobId) {
  const res = await api.get(`/ingestion/jobs/${jobId}/preview`)
  return res.data
}

export async function updateMarkdown(jobId, markdown) {
  const res = await api.put(`/ingestion/jobs/${jobId}/markdown`, { markdown })
  return res.data
}

export async function updateJobMetadata(jobId, metadata) {
  const res = await api.put(`/ingestion/jobs/${jobId}/metadata`, metadata)
  return res.data
}

export async function updateJobNode(jobId, nodeId, { title, content }) {
  const res = await api.put(`/ingestion/jobs/${jobId}/nodes/${nodeId}`, { title, content })
  return res.data
}

export async function deleteJobNode(jobId, nodeId) {
  const res = await api.delete(`/ingestion/jobs/${jobId}/nodes/${nodeId}`)
  return res.data
}

export async function reviewNodes(jobId, nodeIds, approved = true) {
  const res = await api.post(`/ingestion/jobs/${jobId}/review`, {
    node_ids: nodeIds,
    approved,
  })
  return res.data
}

export async function approveJob(jobId) {
  const res = await api.post(`/ingestion/jobs/${jobId}/approve`)
  return res.data
}

export async function cancelJob(jobId) {
  const res = await api.post(`/ingestion/jobs/${jobId}/cancel`)
  return res.data
}
