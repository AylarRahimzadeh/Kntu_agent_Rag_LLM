import api from "../config/api";

export async function uploadDocument(file) {
  const form = new FormData();
  form.append("file", file);
  const { data } = await api.post("/documents/upload", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

export async function uploadDocuments(files) {
  const form = new FormData();
  for (const file of files) form.append("files", file);
  const { data } = await api.post("/documents/upload/batch", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

export async function listDocuments(params = {}, options = {}) {
  const { data } = await api.get("/documents/", { params, signal: options.signal });
  return data;
}

export async function getDocumentStats() {
  const { data } = await api.get("/documents/stats");
  return data;
}

export async function getDocumentIds(params = {}) {
  const { data } = await api.get("/documents/ids", { params });
  return data;
}

export async function getDocumentDetail(id) {
  const { data } = await api.get(`/documents/${id}/detail`);
  return data;
}

export async function bulkReindexDocuments(ids) {
  const { data } = await api.post("/documents/bulk-reindex", { ids });
  return data;
}

export async function exportDocumentsCsv(params = {}) {
  const { data, headers } = await api.get("/documents/export.csv", {
    params,
    responseType: "blob",
  });
  return { blob: data, contentDisposition: headers?.["content-disposition"] || "" };
}

export async function deleteDocument(id) {
  await api.delete(`/documents/${id}`);
}

export async function deleteDocuments(ids) {
  const { data } = await api.post("/documents/bulk-delete", { ids });
  return data;
}

export async function updateDocumentStatus(id, status) {
  const { data } = await api.patch(`/documents/${id}/status`, { status });
  return data;
}

export async function updateDocumentMetadata(id, metadata) {
  const { data } = await api.patch(`/documents/${id}/metadata`, metadata);
  return data;
}

export async function reprocessDocument(id) {
  const { data } = await api.post(`/documents/${id}/reprocess`);
  return data;
}

export async function reindexAll() {
  // Re-indexes all locally-stored documents on the engine.
  const { data } = await api.post("/documents/reindex");
  return data;
}

export async function getReindexStatus() {
  // { pending_reindex: bool, document_count: int }
  const { data } = await api.get("/documents/reindex-status");
  return data;
}
