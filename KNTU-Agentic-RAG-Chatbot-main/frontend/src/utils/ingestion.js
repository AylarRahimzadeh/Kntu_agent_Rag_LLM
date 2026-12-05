// Upload limits shown on the ingestion intro page and in the wizard.
// Keep in step with backend/config.py: CONVERT_MAX_FILE_SIZE_MB (default 128).
// Large PDFs are converted by the backend in parts, so the wizard accepts the
// whole dataset (text-based and scanned) without a 15MB cutoff.
export const MAX_FILE_SIZE_MB = 128
export const MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024

// Small, text-based PDF committed under frontend/public/samples/.
export const SAMPLE_PDF_HREF = '/samples/regulation-sample.pdf'
export const SAMPLE_PDF_NAME = 'regulation-sample.pdf'

// Warnings that are serious enough to block publishing until the officer fixes
// the source document. Everything else is informational and can be accepted.
export const BLOCKING_WARNING_TYPES = [
  'text_coverage',
  'few_headings',
  'duplicate_article_number',
]

const FA_DIGITS = '۰۱۲۳۴۵۶۷۸۹'

export function toFa(value) {
  return String(value ?? '').replace(/\d/g, (d) => FA_DIGITS[Number(d)])
}

export function toEnDigits(value) {
  return String(value ?? '').replace(/[۰-۹٠-٩]/g, (ch) => {
    const code = ch.charCodeAt(0)
    if (code >= 0x06f0 && code <= 0x06f9) return String(code - 0x06f0)
    if (code >= 0x0660 && code <= 0x0669) return String(code - 0x0660)
    return ch
  })
}

export function formatFileSize(bytes) {
  const size = Number(bytes) || 0
  if (size < 1024) return `${toFa(size)} بایت`
  if (size < 1024 * 1024) return `${toFa((size / 1024).toFixed(1))} کیلوبایت`
  return `${toFa((size / 1024 / 1024).toFixed(2))} مگابایت`
}

// «ماده»، «تبصره» و «جدول» یک‌به‌یک توسط مسئول آموزش بازبینی می‌شوند.
// A table under a generic heading (or at the document root) is not covered by
// an article/note approval, so it is reviewable on its own.
export function isReviewableNode(node) {
  return Boolean(node && (node.is_article || node.is_note || node.is_table || node.type === 'Table'))
}

export function findNodeById(node, nodeId) {
  if (!node || !nodeId) return null
  if (node.id === nodeId) return node
  for (const child of node.children || []) {
    const found = findNodeById(child, nodeId)
    if (found) return found
  }
  return null
}

export function collectReviewableNodes(node, out = []) {
  if (!node) return out
  if (isReviewableNode(node)) out.push(node)
  for (const child of node.children || []) collectReviewableNodes(child, out)
  return out
}

export function countNodes(node) {
  if (!node) return 0
  return 1 + (node.children || []).reduce((sum, child) => sum + countNodes(child), 0)
}

export function nodeHasWarning(node) {
  if (!node) return false
  if (node.confidence === 'low') return true
  return Boolean(node.warnings && node.warnings.length > 0)
}

// Keep a node when it matches the active filters, or when one of its
// descendants does (so the path to a matching item stays visible).
export function filterTreeByFlags(node, { onlyWarnings = false, onlyUnapproved = false } = {}) {
  if (!node) return null
  const children = (node.children || [])
    .map((child) => filterTreeByFlags(child, { onlyWarnings, onlyUnapproved }))
    .filter(Boolean)
  const matchesWarnings = !onlyWarnings || nodeHasWarning(node)
  const matchesUnapproved = !onlyUnapproved || (isReviewableNode(node) && !node.review_approved)
  if (matchesWarnings && matchesUnapproved) {
    return { ...node, children }
  }
  if (children.length > 0) {
    return { ...node, children }
  }
  return null
}

export function countReviewStatus(nodes = []) {
  const total = nodes.length
  const approved = nodes.filter((node) => node.review_approved).length
  return { total, approved, pending: total - approved }
}

// Single validation contract shared by the review summary and the publish
// checklist. It only reads data the existing preview endpoint already returns.
export function summarizePreview(preview, job = null) {
  const summary = preview?.summary || {}
  const warnings = summary.warnings || []
  const reviewableNodes = collectReviewableNodes(preview?.tree)
  const review = countReviewStatus(reviewableNodes)
  const tableNodes = reviewableNodes.filter(
    (node) => node.is_table || node.type === 'Table',
  )
  const tables = countReviewStatus(tableNodes)
  const metadata = preview?.metadata || job?.metadata || {}
  const metadataConfirmed = Boolean(preview?.metadata_confirmed ?? job?.metadata_confirmed)
  const title = String(metadata.regulation_title || '').trim()
  const year = metadata.regulation_year
  const metadataComplete = Boolean(
    metadataConfirmed && title && year !== '' && year !== null && year !== undefined,
  )
  const blockingWarnings = warnings.filter((warning) =>
    BLOCKING_WARNING_TYPES.includes(warning?.type),
  )
  const textCoverageOk = summary.text_coverage_ok !== false
  const status = preview?.status || job?.status || ''
  const statusBlocked = status === 'FAILED' || status === 'CANCELLED'
  const canPublish = Boolean(
    metadataComplete &&
      review.pending === 0 &&
      blockingWarnings.length === 0 &&
      textCoverageOk &&
      !statusBlocked,
  )

  return {
    nodeCount: summary.total_nodes ?? countNodes(preview?.tree),
    articlesCount: summary.articles_count ?? 0,
    notesCount: summary.notes_count ?? 0,
    chunksCount: summary.chunks_count ?? 0,
    warnings,
    warningsCount: warnings.length,
    blockingWarnings,
    textCoverageOk,
    review,
    tables,
    metadata,
    metadataConfirmed,
    metadataComplete,
    title,
    year,
    statusBlocked,
    canPublish,
  }
}
