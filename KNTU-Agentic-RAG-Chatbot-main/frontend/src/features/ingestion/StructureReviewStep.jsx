import { useEffect, useMemo, useRef, useState } from 'react'
import {
  ArrowLeftIcon,
  ArrowRightIcon,
  CheckCircleIcon,
  ChevronDownIcon,
  ChevronRightIcon,
  ClipboardDocumentCheckIcon,
  DocumentCheckIcon,
  DocumentTextIcon,
  ExclamationTriangleIcon,
  EyeIcon,
  PencilSquareIcon,
  SparklesIcon,
  TrashIcon,
} from '@heroicons/react/24/outline'
import Button from '../../components/ui/Button'
import ConfirmDialog from '../../components/ui/ConfirmDialog'
import EmptyState from '../../components/ui/EmptyState'
import { Field, Input, Textarea } from '../../components/ui/Field'
import { Tabs } from '../../components/ui/Tabs'
import Spinner from '../../components/ui/Spinner'
import {
  deleteJobNode,
  getJobPreview,
  reviewNodes,
  updateJobMetadata,
  updateJobNode,
  updateMarkdown,
} from '../../services/ingestionService'
import { useToast } from '../../context/ToastContext'
import {
  collectReviewableNodes,
  filterTreeByFlags,
  findNodeById,
  isReviewableNode,
  nodeHasWarning,
  summarizePreview,
  toEnDigits,
  toFa,
} from '../../utils/ingestion'

// Human labels for the chunking rule reported by the backend preview.
const RULE_LABELS = {
  normal: 'عادی',
  merge: 'ادغام تبصره',
  split: 'شکست متن',
  table: 'جدول',
}

function countSubtree(node) {
  if (!node) return 0
  return 1 + (node.children || []).reduce((sum, child) => sum + countSubtree(child), 0)
}

// Read-only grid for a Markdown table extracted by the backend preview. The
// officer reviews columns and rows directly — no raw pipes, no re-parsing.
function TablePreview({ table, maxHeight = 'max-h-72' }) {
  if (!table || !Array.isArray(table.headers) || table.headers.length === 0) {
    return null
  }
  const headers = table.headers
  const rows = Array.isArray(table.rows) ? table.rows : []

  return (
    <div className="space-y-1.5" data-testid="table-preview">
      <div className="flex flex-wrap items-center gap-2 text-xs text-kntu-gray-600 dark:text-night-muted">
        <span className="font-bold text-kntu-navy dark:text-kntu-navyLight">جدول</span>
        <span className="tabular-nums">
          {toFa(headers.length)} ستون · {toFa(rows.length)} ردیف
        </span>
      </div>
      <div
        className={`overflow-auto ${maxHeight} rounded-lg border border-kntu-gray-200 dark:border-night-border`}
      >
        <table
          dir="rtl"
          className="min-w-full border-collapse text-xs sm:text-sm"
          aria-label="جدول استخراج‌شده از سند"
        >
          <thead className="sticky top-0 z-10 bg-kntu-gray-100 dark:bg-night-800">
            <tr>
              {headers.map((cell, index) => (
                <th
                  key={index}
                  scope="col"
                  className="border-b border-kntu-gray-200 px-2.5 py-2 text-right font-bold text-kntu-gray-900 dark:border-night-border dark:text-night-text"
                >
                  {cell || `ستون ${toFa(index + 1)}`}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, rowIndex) => (
              <tr
                key={rowIndex}
                className="odd:bg-white even:bg-kntu-gray-50 dark:odd:bg-night-850 dark:even:bg-night-900"
              >
                {headers.map((_, cellIndex) => (
                  <td
                    key={cellIndex}
                    className="border-b border-kntu-gray-100 px-2.5 py-1.5 align-top text-kntu-gray-800 last:border-b-0 dark:border-night-border dark:text-night-text"
                  >
                    {row?.[cellIndex] || ''}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length === 0 && (
        <p className="text-xs italic text-kntu-gray-600 dark:text-night-muted">
          این جدول فقط سرستون دارد و ردیف داده‌ای ندارد.
        </p>
      )}
    </div>
  )
}

function SaveIndicator({ state, error, onRetry }) {
  if (state === 'idle') return null
  const base = 'inline-flex items-center gap-1.5 rounded-md px-2 min-h-11 text-xs font-medium'
  if (state === 'error') {
    return (
      <button
        type="button"
        data-testid="autosave-indicator"
        data-state="error"
        onClick={onRetry}
        className={`${base} text-danger ui-hover-danger`}
        title={error || 'ذخیره نشد'}
      >
        <ExclamationTriangleIcon className="h-4 w-4" aria-hidden="true" />
        <span>خطا — تلاش دوباره</span>
      </button>
    )
  }
  return (
    <span
      data-testid="autosave-indicator"
      data-state={state}
      aria-live="polite"
      className={`${base} ${
        state === 'saved'
          ? 'text-kntu-green bg-green-50 dark:bg-green-950/30'
          : 'text-kntu-gray-600 dark:text-night-muted bg-kntu-gray-100 dark:bg-night-800'
      }`}
    >
      {state === 'saved' ? (
        <CheckCircleIcon className="h-4 w-4" aria-hidden="true" />
      ) : (
        <Spinner size="sm" />
      )}
      <span>{state === 'saved' ? 'ذخیره شد' : 'در حال ذخیره…'}</span>
    </span>
  )
}

function TreeNode({
  node,
  selectedNodeId,
  onSelect,
  onApprove,
  onEdit,
  onDelete,
  busyNodeId,
  depth = 0,
}) {
  const [open, setOpen] = useState(true)
  const isSelected = selectedNodeId === node.id
  const hasChildren = node.children && node.children.length > 0
  const reviewable = isReviewableNode(node)

  return (
    <div className="select-none text-xs sm:text-sm">
      <div
        role="treeitem"
        aria-selected={isSelected}
        aria-expanded={hasChildren ? open : undefined}
        data-testid={`tree-node-${node.id}`}
        data-node-id={node.id}
        onClick={() => onSelect(node)}
        className={`flex items-center gap-1.5 min-h-11 py-1.5 px-2 rounded-lg cursor-pointer transition-colors ${
          isSelected
            ? 'bg-kntu-navy/10 dark:bg-kntu-navyLight/20 text-kntu-navy dark:text-night-text font-bold'
            : 'ui-hover-row text-kntu-gray-800 dark:text-night-text'
        }`}
      >
        {hasChildren ? (
          <button
            type="button"
            onClick={(event) => {
              event.stopPropagation()
              setOpen(!open)
            }}
            aria-expanded={open}
            aria-label={open ? 'بستن زیرشاخه' : 'باز کردن زیرشاخه'}
            className="h-11 w-11 shrink-0 inline-flex items-center justify-center rounded-md text-kntu-gray-600 dark:text-night-muted ui-hover-icon ui-press"
          >
            {open ? (
              <ChevronDownIcon className="h-4 w-4" aria-hidden="true" />
            ) : (
              <ChevronRightIcon className="h-4 w-4" aria-hidden="true" />
            )}
          </button>
        ) : (
          <span className="w-11 shrink-0" />
        )}

        {node.type === 'Table' ? (
          <span className="text-xs px-1.5 py-0.5 rounded bg-emerald-100 dark:bg-emerald-950/40 text-emerald-800 dark:text-emerald-300 font-bold shrink-0">
            جدول
          </span>
        ) : (
          <span className="text-xs px-1.5 py-0.5 rounded bg-kntu-gray-200 dark:bg-night-700 text-kntu-gray-700 dark:text-night-muted font-mono shrink-0">
            {node.heading_level ? `H${node.heading_level}` : 'است'}
          </span>
        )}

        <span className="truncate flex-1 min-w-0">{node.title}</span>

        {node.is_note && (
          <span className="px-2 py-0.5 rounded-full text-xs font-bold bg-amber-100 dark:bg-amber-950/40 text-amber-800 dark:text-amber-300 border border-amber-300 dark:border-amber-800 shrink-0">
            تبصره
          </span>
        )}
        {node.is_article && (
          <span className="px-2 py-0.5 rounded-full text-xs font-bold bg-blue-100 dark:bg-blue-950/40 text-blue-800 dark:text-blue-300 border border-blue-300 dark:border-blue-800 shrink-0">
            ماده
          </span>
        )}
        {nodeHasWarning(node) && (
          <ExclamationTriangleIcon
            className="h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400"
            aria-label="این گره هشدار دارد"
          />
        )}

        {reviewable && (
          <span
            className="flex items-center gap-1 flex-shrink-0"
            onClick={(event) => event.stopPropagation()}
          >
            <button
              type="button"
              title={node.review_approved ? 'لغو تأیید این مورد' : 'تأیید این مورد'}
              aria-label={node.review_approved ? 'لغو تأیید این مورد' : 'تأیید این مورد'}
              onClick={() => onApprove(node)}
              disabled={busyNodeId === node.id}
              className={`inline-flex items-center justify-center gap-1 h-11 px-2 rounded-md text-xs font-bold border ui-press disabled:opacity-50 ${
                node.review_approved
                  ? 'bg-green-100 text-green-700 border-green-300 dark:bg-green-950/40 dark:text-green-300 dark:border-green-800'
                  : 'bg-kntu-green text-white border-kntu-green'
              }`}
            >
              {busyNodeId === node.id ? (
                <Spinner size="sm" />
              ) : (
                <CheckCircleIcon className="h-4 w-4" aria-hidden="true" />
              )}
              <span className="hidden sm:inline">{node.review_approved ? 'تأیید شده' : 'تأیید'}</span>
            </button>
            <button
              type="button"
              title="ویرایش متن این مورد"
              aria-label="ویرایش متن این مورد"
              onClick={() => onEdit(node)}
              className="h-11 w-11 inline-flex items-center justify-center rounded-md text-kntu-gray-700 dark:text-night-text bg-kntu-gray-100 dark:bg-night-700 ui-hover-icon ui-press"
            >
              <PencilSquareIcon className="h-4 w-4" aria-hidden="true" />
            </button>
            <button
              type="button"
              title="حذف این مورد"
              aria-label="حذف این مورد"
              onClick={() => onDelete(node)}
              className="h-11 w-11 inline-flex items-center justify-center rounded-md text-danger bg-red-50 dark:bg-red-950/30 ui-hover-danger ui-press"
            >
              <TrashIcon className="h-4 w-4" aria-hidden="true" />
            </button>
          </span>
        )}
      </div>

      {hasChildren && open && (
        <div className="space-y-0.5" role="group">
          {node.children.map((child) => (
            <TreeNode
              key={child.id}
              node={child}
              selectedNodeId={selectedNodeId}
              onSelect={onSelect}
              onApprove={onApprove}
              onEdit={onEdit}
              onDelete={onDelete}
              busyNodeId={busyNodeId}
              depth={depth + 1}
            />
          ))}
        </div>
      )}
    </div>
  )
}

export default function StructureReviewStep({
  jobId,
  onCancel,
  onContinue,
  onDirtyChange,
  registerFlush,
}) {
  const toast = useToast()
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [previewData, setPreviewData] = useState(null)
  const [selectedNodeId, setSelectedNodeId] = useState(null)
  const [mode, setMode] = useState('tree') // 'tree' | 'editor'
  const [editedMd, setEditedMd] = useState('')
  const [savingMd, setSavingMd] = useState(false)
  const [mobileTab, setMobileTab] = useState('tree')

  // Per-node review state
  const [busyNodeId, setBusyNodeId] = useState(null)
  const [bulkApproving, setBulkApproving] = useState(false)
  const [editingNodeId, setEditingNodeId] = useState(null)
  const [editTitle, setEditTitle] = useState('')
  const [editContent, setEditContent] = useState('')
  const [savingNode, setSavingNode] = useState(false)
  const [editDirty, setEditDirty] = useState(false)
  const [editError, setEditError] = useState('')
  const [approveError, setApproveError] = useState('')
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deletingNode, setDeletingNode] = useState(false)

  // Autosave status: idle | saving | saved | error
  const [saveState, setSaveState] = useState('idle')
  const [saveError, setSaveError] = useState('')
  const timerRef = useRef(null)
  const editBaseRef = useRef({ title: '', content: '' })

  // Filters
  const [onlyWarnings, setOnlyWarnings] = useState(false)
  const [onlyUnapproved, setOnlyUnapproved] = useState(false)

  // Regulation identity card (year / approval date / title / issuer).
  const [metadata, setMetadata] = useState({
    regulation_title: '',
    regulation_year: '',
    approval_date: '',
    issued_by: '',
    is_current: true,
  })
  const [metadataConfirmed, setMetadataConfirmed] = useState(false)
  const [metadataWarning, setMetadataWarning] = useState(null)
  const [metadataDirty, setMetadataDirty] = useState(false)
  const [savingMetadata, setSavingMetadata] = useState(false)
  const [metadataError, setMetadataError] = useState('')
  const [dateCandidates, setDateCandidates] = useState([])
  const [yearCandidates, setYearCandidates] = useState([])
  const [titleCandidates, setTitleCandidates] = useState([])

  const tree = previewData?.tree
  const summary = previewData?.summary
  const warnings = summary?.warnings || []
  const validation = useMemo(() => summarizePreview(previewData), [previewData])

  const selectedNode = useMemo(
    () => findNodeById(tree, selectedNodeId),
    [tree, selectedNodeId],
  )
  const reviewableNodes = useMemo(() => collectReviewableNodes(tree), [tree])
  const approvedCount = reviewableNodes.filter((node) => node.review_approved).length
  const pendingCount = reviewableNodes.length - approvedCount
  const allReviewed = pendingCount === 0
  const reviewIndex = reviewableNodes.findIndex((node) => node.id === selectedNodeId)
  const progressPercent = reviewableNodes.length
    ? Math.round((approvedCount / reviewableNodes.length) * 100)
    : 100
  const selectedIsReviewable = isReviewableNode(selectedNode)
  const editingSelected = Boolean(selectedNode && editingNodeId === selectedNode.id)
  const isTextLineNode = selectedNode?.legal_source === 'text_line'

  const visibleTree = useMemo(
    () => filterTreeByFlags(tree, { onlyWarnings, onlyUnapproved }),
    [tree, onlyWarnings, onlyUnapproved],
  )

  useEffect(() => {
    onDirtyChange?.(Boolean(editDirty || metadataDirty))
  }, [editDirty, metadataDirty, onDirtyChange])

  useEffect(() => () => {
    if (timerRef.current) clearTimeout(timerRef.current)
  }, [])

  const applyMetadataFromPreview = (data) => {
    const meta = data?.metadata || {}
    setMetadata({
      regulation_title: meta.regulation_title || '',
      regulation_year: meta.regulation_year ?? '',
      approval_date: meta.approval_date || '',
      issued_by: meta.issued_by || '',
      is_current: meta.is_current !== false,
    })
    setMetadataConfirmed(Boolean(data?.metadata_confirmed))
    setMetadataWarning(data?.metadata_warning || null)
    setDateCandidates(data?.metadata_candidates?.date_candidates || [])
    setYearCandidates(data?.metadata_candidates?.year_candidates || [])
    setTitleCandidates(data?.metadata_candidates?.title_candidates || [])
    setMetadataDirty(false)
    setMetadataError('')
  }

  const loadPreview = async ({ keepSelection = false } = {}) => {
    setLoading(true)
    setLoadError('')
    try {
      const data = await getJobPreview(jobId)
      setPreviewData(data)
      setEditedMd(data.markdown || '')
      applyMetadataFromPreview(data)
      const list = collectReviewableNodes(data.tree)
      setSelectedNodeId((prev) => {
        if (keepSelection && findNodeById(data.tree, prev)) return prev
        return list[0]?.id || data.tree?.id || null
      })
      return data
    } catch (err) {
      const msg = err.response?.data?.detail || 'خطا در دریافت ساختار آیین‌نامه'
      setLoadError(msg)
      toast.error(msg)
      return null
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (jobId) loadPreview()
  }, [jobId]) // eslint-disable-line react-hooks/exhaustive-deps

  const refreshPreview = async () => {
    const data = await getJobPreview(jobId)
    setPreviewData(data)
    setEditedMd(data.markdown || '')
    return data
  }

  const handleSaveMarkdown = async () => {
    setSavingMd(true)
    try {
      await updateMarkdown(jobId, editedMd)
      toast.success('تغییرات مارک‌داون ذخیره شد. ساختار دوباره تحلیل گردید.')
      await loadPreview({ keepSelection: true })
      setMode('tree')
    } catch {
      toast.error('خطا در ذخیره تغییرات مارک‌داون')
    } finally {
      setSavingMd(false)
    }
  }

  const updateMetaField = (key, value) => {
    setMetadata((prev) => ({ ...prev, [key]: value }))
    setMetadataDirty(true)
    setMetadataError('')
  }

  const applyDateCandidate = (candidate) => {
    setMetadata((prev) => ({
      ...prev,
      approval_date: candidate.date,
      regulation_year: candidate.year,
    }))
    setMetadataDirty(true)
  }

  const applyYearCandidate = (candidate) => {
    setMetadata((prev) => ({ ...prev, regulation_year: candidate.year }))
    setMetadataDirty(true)
  }

  const applyTitleCandidate = (candidate) => {
    setMetadata((prev) => ({ ...prev, regulation_title: candidate.title }))
    setMetadataDirty(true)
  }

  const handleSaveMetadata = async ({ silent = false } = {}) => {
    setSavingMetadata(true)
    setMetadataError('')
    try {
      const rawYear = toEnDigits(metadata.regulation_year).trim()
      const data = await updateJobMetadata(jobId, {
        regulation_title: metadata.regulation_title.trim() || null,
        regulation_year: rawYear ? Number(rawYear) : null,
        approval_date: toEnDigits(metadata.approval_date).trim() || null,
        issued_by: metadata.issued_by.trim() || null,
        is_current: Boolean(metadata.is_current),
      })
      setPreviewData(data)
      setEditedMd(data.markdown || '')
      applyMetadataFromPreview(data)
      if (!silent) toast.success('شناسنامه آیین‌نامه ذخیره و تأیید شد.')
      return data
    } catch (err) {
      const msg = err.response?.data?.detail || 'خطا در ذخیره شناسنامه آیین‌نامه'
      setMetadataError(msg)
      toast.error(msg)
      return null
    } finally {
      setSavingMetadata(false)
    }
  }

  const saveNodeDraft = async () => {
    if (!editingNodeId) return true
    if (!editTitle.trim()) {
      const msg = 'عنوان ماده یا تبصره نمی‌تواند خالی باشد.'
      setEditError(msg)
      setSaveState('error')
      setSaveError(msg)
      return false
    }
    if (timerRef.current) {
      clearTimeout(timerRef.current)
      timerRef.current = null
    }
    setSavingNode(true)
    setSaveState('saving')
    setSaveError('')
    setEditError('')
    try {
      // A source title is always a single line. For inferred (plain-text)
      // material, extra lines are appended to the node body instead of
      // breaking the Markdown heading/marker line.
      const titleLines = editTitle.split('\n')
      const cleanTitle = titleLines[0].trim()
      const extraTitleLines = titleLines.slice(1).join('\n').trim()
      const cleanContent = [extraTitleLines, editContent].filter((part) => part.trim()).join('\n')

      const data = await updateJobNode(jobId, editingNodeId, {
        title: cleanTitle,
        content: cleanContent,
      })
      setPreviewData(data)
      setEditedMd(data.markdown || '')
      editBaseRef.current = { title: editTitle, content: editContent }
      setEditDirty(false)
      setSaveState('saved')
      return true
    } catch (err) {
      const msg = err.response?.data?.detail || 'خطا در ذخیره تغییرات این مورد'
      setSaveState('error')
      setSaveError(msg)
      toast.error(msg)
      return false
    } finally {
      setSavingNode(false)
    }
  }

  const flushPending = async () => {
    if (timerRef.current) {
      clearTimeout(timerRef.current)
      timerRef.current = null
    }
    if (metadataDirty) {
      const saved = await handleSaveMetadata({ silent: true })
      if (!saved) return false
    }
    if (editingNodeId && editDirty) {
      return saveNodeDraft()
    }
    return true
  }

  useEffect(() => {
    registerFlush?.(flushPending)
    return () => registerFlush?.(null)
  }) // re-register with the latest state after every render

  const exitEditMode = () => {
    if (timerRef.current) {
      clearTimeout(timerRef.current)
      timerRef.current = null
    }
    setEditingNodeId(null)
    setEditTitle('')
    setEditContent('')
    setEditDirty(false)
    setEditError('')
    setSaveState('idle')
    setSaveError('')
  }

  const handleStartEdit = async (node) => {
    if (!node) return
    if (editingNodeId && editingNodeId !== node.id && editDirty) {
      const saved = await saveNodeDraft()
      if (!saved) return
    }
    setSelectedNodeId(node.id)
    setEditingNodeId(node.id)
    setEditTitle(node.title || '')
    setEditContent(node.content || '')
    editBaseRef.current = { title: node.title || '', content: node.content || '' }
    setEditDirty(false)
    setEditError('')
    setSaveState('idle')
    setSaveError('')
  }

  const handleEditTitle = (value) => {
    setEditTitle(value)
    setEditDirty(true)
    setEditError('')
    setSaveState('saving')
    if (timerRef.current) clearTimeout(timerRef.current)
    timerRef.current = setTimeout(() => {
      timerRef.current = null
      saveNodeDraft()
    }, 800)
  }

  const handleEditContent = (value) => {
    setEditContent(value)
    setEditDirty(true)
    setEditError('')
    setSaveState('saving')
    if (timerRef.current) clearTimeout(timerRef.current)
    timerRef.current = setTimeout(() => {
      timerRef.current = null
      saveNodeDraft()
    }, 800)
  }

  const handleSaveAndClose = async () => {
    const ok = await saveNodeDraft()
    if (ok) exitEditMode()
  }

  const selectNode = async (node) => {
    if (!node) return
    if (node.id !== selectedNodeId && editingNodeId) {
      if (editDirty) {
        const saved = await saveNodeDraft()
        if (!saved) return
      }
      exitEditMode()
      setSelectedNodeId(node.id)
      return
    }
    if (node.id !== selectedNodeId) setSelectedNodeId(node.id)
  }

  const goToReview = async (offset) => {
    const nextIndex = reviewIndex + offset
    if (nextIndex < 0 || nextIndex >= reviewableNodes.length) return
    const target = findNodeById(tree, reviewableNodes[nextIndex].id)
    if (target) await selectNode(target)
  }

  const handleApproveNode = async (node) => {
    if (!node || busyNodeId) return
    const flushed = await flushPending()
    if (!flushed) return
    const wasApproved = Boolean(node.review_approved)
    setBusyNodeId(node.id)
    setApproveError('')
    try {
      await reviewNodes(jobId, [node.id], !wasApproved)
      const data = await getJobPreview(jobId)
      setPreviewData(data)
      setEditedMd(data.markdown || '')
      if (editingNodeId === node.id) exitEditMode()
      if (!wasApproved) {
        // Auto-advance to the next item that still needs approval.
        const list = collectReviewableNodes(data.tree)
        const index = list.findIndex((item) => item.id === node.id)
        let nextId = node.id
        for (let step = 1; step <= list.length; step += 1) {
          const candidate = list[(index + step) % list.length]
          if (!candidate.review_approved) {
            nextId = candidate.id
            break
          }
        }
        setSelectedNodeId(nextId)
        toast.success('این مورد تأیید شد.')
      } else {
        toast.info('تأیید این مورد برداشته شد.')
      }
    } catch (err) {
      const msg = err.response?.data?.detail || 'خطا در ثبت تأیید این مورد'
      setApproveError(msg)
      toast.error(msg)
    } finally {
      setBusyNodeId(null)
    }
  }

  const handleApproveAll = async () => {
    const ids = reviewableNodes.filter((node) => !node.review_approved).map((node) => node.id)
    if (!ids.length) return
    const flushed = await flushPending()
    if (!flushed) return
    setBulkApproving(true)
    setApproveError('')
    try {
      await reviewNodes(jobId, ids, true)
      const data = await getJobPreview(jobId)
      setPreviewData(data)
      setEditedMd(data.markdown || '')
      toast.success(`${toFa(ids.length)} مورد باقی‌مانده تأیید شد.`)
    } catch (err) {
      const msg = err.response?.data?.detail || 'خطا در تأیید گروهی موارد باقی‌مانده'
      setApproveError(msg)
      toast.error(msg)
    } finally {
      setBulkApproving(false)
    }
  }

  const handleDeleteNode = async () => {
    if (!deleteTarget) return
    setDeletingNode(true)
    try {
      const data = await deleteJobNode(jobId, deleteTarget.id)
      setPreviewData(data)
      setEditedMd(data.markdown || '')
      setDeleteTarget(null)
      exitEditMode()
      setSelectedNodeId(collectReviewableNodes(data.tree)[0]?.id || data.tree?.id || null)
      toast.success('مورد انتخاب‌شده حذف و ساختار دوباره تحلیل شد.')
    } catch (err) {
      toast.error(err.response?.data?.detail || 'خطا در حذف این مورد')
    } finally {
      setDeletingNode(false)
    }
  }

  const isTypingTarget = (target) =>
    Boolean(
      target &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'TEXTAREA' ||
          target.tagName === 'SELECT' ||
          target.isContentEditable),
    )

  const handleTreeKeyDown = (event) => {
    if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return
    if (isTypingTarget(event.target)) return
    // A confirm dialog or any modal owns the keyboard while it is open. The
    // navigation drawer stays mounted with aria-hidden="true", so ignore it.
    if (document.querySelector('[role="dialog"]:not([aria-hidden="true"])')) return
    const key = event.key.toLowerCase()
    if (key === 'a') {
      event.preventDefault()
      goToReview(-1)
    } else if (key === 'e') {
      event.preventDefault()
      goToReview(1)
    } else if (key === 'd') {
      event.preventDefault()
      if (selectedIsReviewable && !busyNodeId) handleApproveNode(selectedNode)
    }
  }

  const handleContinue = async () => {
    const flushed = await flushPending()
    if (!flushed) return
    onContinue?.()
  }

  if (loading && !previewData) {
    return (
      <div className="space-y-3" data-testid="review-loading" aria-busy="true">
        <div className="skeleton h-16 w-full rounded-xl" />
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="skeleton lg:col-span-5 h-[420px] rounded-xl" />
          <div className="skeleton lg:col-span-7 h-[420px] rounded-xl" />
        </div>
      </div>
    )
  }

  if (loadError && !previewData) {
    return (
      <div data-testid="review-error">
        <EmptyState
          icon={ExclamationTriangleIcon}
          title="دریافت ساختار سند ممکن نشد"
          description={loadError}
          action={
            <Button variant="primary" onClick={() => loadPreview()}>
              تلاش دوباره
            </Button>
          }
        />
      </div>
    )
  }

  return (
    <div className="space-y-5">
      {/* KPI Stats Bar */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="bg-white dark:bg-night-850 p-3.5 rounded-xl border border-kntu-gray-200 dark:border-night-border">
          <p className="text-xs text-kntu-gray-600 dark:text-night-muted">تعداد مواد قانونی</p>
          <p className="text-xl font-bold text-kntu-navy dark:text-kntu-navyLight mt-0.5 tabular-nums">
            {toFa(summary?.articles_count || 0)}
          </p>
        </div>
        <div className="bg-white dark:bg-night-850 p-3.5 rounded-xl border border-kntu-gray-200 dark:border-night-border">
          <p className="text-xs text-kntu-gray-600 dark:text-night-muted">تعداد تبصره‌ها</p>
          <p className="text-xl font-bold text-amber-600 dark:text-amber-400 mt-0.5 tabular-nums">
            {toFa(summary?.notes_count || 0)}
          </p>
        </div>
        <div className="bg-white dark:bg-night-850 p-3.5 rounded-xl border border-kntu-gray-200 dark:border-night-border">
          <p className="text-xs text-kntu-gray-600 dark:text-night-muted">قطعات حاصل (Chunks)</p>
          <p className="text-xl font-bold text-kntu-green mt-0.5 tabular-nums">
            {toFa(summary?.chunks_count || 0)}
          </p>
        </div>
        <div className="bg-white dark:bg-night-850 p-3.5 rounded-xl border border-kntu-gray-200 dark:border-night-border">
          <p className="text-xs text-kntu-gray-600 dark:text-night-muted">هشدارهای ساختار</p>
          <p
            className={`text-xl font-bold mt-0.5 tabular-nums ${
              warnings.length ? 'text-red-600 dark:text-red-400' : 'text-kntu-green'
            }`}
          >
            {toFa(warnings.length)}
          </p>
        </div>
      </div>

      {/* Regulation identity card — auto-extracted, officer-confirmed. */}
      <div className="p-4 rounded-xl bg-white dark:bg-night-850 border border-kntu-gray-200 dark:border-night-border space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 flex-wrap">
            <h3 className="font-bold text-sm text-kntu-gray-900 dark:text-night-text">
              شناسنامه آیین‌نامه
            </h3>
            {metadataConfirmed ? (
              <span className="text-xs px-2 py-0.5 rounded-full font-bold bg-green-100 text-green-800 dark:bg-green-950/40 dark:text-green-300">
                تأییدشده
              </span>
            ) : (
              <span className="text-xs px-2 py-0.5 rounded-full font-bold bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
                استخراج خودکار — در انتظار تأیید
              </span>
            )}
            {metadata.regulation_year !== '' && metadata.regulation_year != null && (
              <span className="text-xs px-2 py-0.5 rounded-full font-bold bg-kntu-navy/10 text-kntu-navy dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight">
                مصوب {toFa(metadata.regulation_year)}
              </span>
            )}
          </div>
          <span className="text-xs text-kntu-gray-600 dark:text-night-muted">
            سال تصویب در پاسخ‌ها و کارت منبع نمایش داده می‌شود.
          </span>
        </div>

        {(metadataWarning || metadata.regulation_year === '' || metadata.regulation_year == null) && (
          <div className="p-2.5 rounded-lg bg-amber-50 dark:bg-amber-950/20 border border-amber-200 dark:border-amber-800/40 text-xs text-amber-800 dark:text-amber-200 flex items-start gap-2">
            <ExclamationTriangleIcon className="h-4 w-4 flex-shrink-0 mt-0.5" aria-hidden="true" />
            <span>
              {metadataWarning ||
                'سال تصویب مشخص نشده است؛ انتشار انجام می‌شود اما پاسخ‌ها بدون سال ارائه می‌شوند.'}
            </span>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <Field label="عنوان آیین‌نامه" className="sm:col-span-2">
            <Input
              value={metadata.regulation_title}
              onChange={(event) => updateMetaField('regulation_title', event.target.value)}
              dir="rtl"
              placeholder="مثلاً دستورالعمل اجرایی امتحانات مقطع کارشناسی"
            />
          </Field>
          <Field label="سال تصویب" required>
            <Input
              value={metadata.regulation_year}
              onChange={(event) => updateMetaField('regulation_year', event.target.value)}
              inputMode="numeric"
              dir="ltr"
              placeholder="1392"
            />
          </Field>
          <Field label="تاریخ تصویب">
            <Input
              value={metadata.approval_date}
              onChange={(event) => updateMetaField('approval_date', event.target.value)}
              dir="ltr"
              placeholder="1392/10/09"
            />
          </Field>
          <Field label="مرجع تصویب" className="sm:col-span-2">
            <Input
              value={metadata.issued_by}
              onChange={(event) => updateMetaField('issued_by', event.target.value)}
              dir="rtl"
              placeholder="شورای آموزشی دانشگاه"
            />
          </Field>
          <label className="flex items-center gap-2 text-xs text-kntu-gray-700 dark:text-night-muted min-h-11">
            <input
              type="checkbox"
              checked={Boolean(metadata.is_current)}
              onChange={(event) => updateMetaField('is_current', event.target.checked)}
              className="h-4 w-4 rounded border-kntu-gray-300 text-kntu-navy focus:ring-kntu-navy"
            />
            نسخه جاری/معتبر
          </label>
          <div className="flex items-end">
            <Button
              variant="secondary"
              size="md"
              onClick={() => handleSaveMetadata()}
              loading={savingMetadata}
              loadingText="در حال ذخیره…"
              icon={PencilSquareIcon}
              className="w-full"
            >
              ذخیره و تأیید شناسنامه
            </Button>
          </div>
        </div>

        {metadataError && (
          <p role="alert" className="text-xs text-danger flex items-center gap-1.5">
            <ExclamationTriangleIcon className="h-4 w-4" aria-hidden="true" />
            {metadataError}
          </p>
        )}

        {(dateCandidates.length > 0 || yearCandidates.length > 0 || titleCandidates.length > 1) && (
          <div className="pt-2 border-t border-kntu-gray-100 dark:border-night-border space-y-2">
            {dateCandidates.length > 0 && (
              <div>
                <p className="text-xs font-semibold text-kntu-gray-700 dark:text-night-muted mb-1">
                  تاریخ‌های پیداشده در متن (برای انتخاب کلیک کنید):
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {dateCandidates.slice(0, 4).map((candidate) => (
                    <button
                      key={candidate.date}
                      type="button"
                      title={candidate.excerpt}
                      onClick={() => applyDateCandidate(candidate)}
                      className="text-xs min-h-11 px-2 py-1 rounded-md border border-kntu-gray-200 dark:border-night-border bg-kntu-gray-50 dark:bg-night-900 ui-hover-border ui-press text-kntu-gray-800 dark:text-night-text"
                    >
                      <span className="font-bold tabular-nums">{toFa(candidate.date)}</span>
                      <span className="text-kntu-gray-500 dark:text-night-muted"> — {candidate.reason}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}
            {yearCandidates.length > 0 && (
              <div>
                <p className="text-xs font-semibold text-kntu-gray-700 dark:text-night-muted mb-1">
                  سال‌های ذکرشده:
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {yearCandidates.slice(0, 4).map((candidate) => (
                    <button
                      key={candidate.year}
                      type="button"
                      title={candidate.excerpt}
                      onClick={() => applyYearCandidate(candidate)}
                      className="text-xs min-h-11 px-3 rounded-md border border-kntu-gray-200 dark:border-night-border bg-kntu-gray-50 dark:bg-night-900 ui-hover-border ui-press text-kntu-gray-800 dark:text-night-text font-bold tabular-nums"
                    >
                      {toFa(candidate.year)}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {titleCandidates.length > 1 && (
              <div>
                <p className="text-xs font-semibold text-kntu-gray-700 dark:text-night-muted mb-1">
                  عنوان‌های پیشنهادی:
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {titleCandidates.slice(0, 3).map((candidate, index) => (
                    <button
                      key={`${candidate.title}-${index}`}
                      type="button"
                      title={candidate.title}
                      onClick={() => applyTitleCandidate(candidate)}
                      className="text-xs min-h-11 px-2 py-1 rounded-md border border-kntu-gray-200 dark:border-night-border bg-kntu-gray-50 dark:bg-night-900 ui-hover-border ui-press text-kntu-gray-800 dark:text-night-text max-w-full truncate"
                    >
                      {candidate.title}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Review progress + bulk action */}
      <div className="flex flex-col sm:flex-row sm:items-center gap-3 justify-between p-3.5 rounded-xl bg-white dark:bg-night-850 border border-kntu-gray-200 dark:border-night-border">
        <div className="flex-1 min-w-0">
          <div className="flex items-center justify-between text-xs mb-1.5 gap-2">
            <span className="font-bold text-kntu-gray-800 dark:text-night-text">
              پیشرفت بازبینی ماده‌ها، تبصره‌ها و جدول‌ها
            </span>
            <span
              className={`font-bold tabular-nums ${
                allReviewed ? 'text-kntu-green' : 'text-amber-600 dark:text-amber-400'
              }`}
            >
              {toFa(approvedCount)} از {toFa(reviewableNodes.length)} مورد
            </span>
          </div>
          <div className="h-2 rounded-full bg-kntu-gray-100 dark:bg-night-700 overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-250 ${
                allReviewed ? 'bg-kntu-green' : 'bg-kntu-navyLight'
              }`}
              style={{ width: `${progressPercent}%` }}
            />
          </div>
          <p className="text-xs text-kntu-gray-600 dark:text-night-muted mt-1.5">
            هر ماده، تبصره و جدول را انتخاب کنید؛ در صورت نیاز ویرایش/حذف و در غیر این صورت تأیید کنید.
          </p>
        </div>
        <Button
          variant="secondary"
          size="md"
          onClick={handleApproveAll}
          disabled={allReviewed || bulkApproving || reviewableNodes.length === 0}
          loading={bulkApproving}
          loadingText="در حال تأیید…"
          icon={CheckCircleIcon}
          className="flex-shrink-0"
        >
          تأیید همه موارد باقی‌مانده ({toFa(pendingCount)})
        </Button>
      </div>

      {Array.isArray(previewData?.ocr_fallback_pages) &&
        previewData.ocr_fallback_pages.length > 0 && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 dark:border-amber-800/40 dark:bg-amber-950/20">
            <div className="flex items-start gap-2 text-xs font-bold text-amber-800 dark:text-amber-300">
              <ExclamationTriangleIcon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                این سند در {toFa(previewData.ocr_fallback_pages.length)} صفحه با OCR
                جایگزین بازسازی شده است.
              </span>
            </div>
            <p className="mt-1.5 text-xs leading-relaxed text-amber-700 dark:text-amber-200/90">
              صفحات {previewData.ocr_fallback_pages.map((page) => toFa(page)).join('، ')} با
              موتور محلی (Tesseract) خوانده شده‌اند و ممکن است چند کلمه یا خط نادرست
              باشند؛ متن این صفحه‌ها را با دقت بیشتری بازبینی کنید.
            </p>
          </div>
        )}

      {summary?.text_coverage_ok === false && (
        <div className="p-4 rounded-xl bg-red-50 dark:bg-red-950/20 border border-red-200 dark:border-red-800/40 space-y-2">
          <div className="flex items-center gap-2 text-red-800 dark:text-red-300 font-bold text-xs sm:text-sm">
            <ExclamationTriangleIcon className="h-5 w-5" aria-hidden="true" />
            <span>برخی خطوط متن در تحلیل ساختار پوشش داده نشده‌اند — پیش از انتشار بازبینی کنید.</span>
          </div>
          <p className="text-xs text-red-700 dark:text-red-200/90">
            متن اصلی سند دست‌نخورده باقی مانده است؛ این هشدار تنها به معنای ناکامل بودن نگاشت ساختار است.
          </p>
        </div>
      )}

      {summary?.chunks_approximate && (
        <p className="text-xs text-kntu-gray-600 dark:text-night-muted flex items-center gap-1">
          <SparklesIcon className="h-4 w-4" aria-hidden="true" />
          پیش‌نمایش چانک‌ها و توکن‌ها تقریبی است؛ چانک‌بندی واقعی هنگام انتشار با موتور RAG انجام می‌شود.
        </p>
      )}

      {warnings.length > 0 && (
        <div className="p-4 rounded-xl bg-amber-50 dark:bg-amber-950/20 border border-amber-200 dark:border-amber-800/40 space-y-2">
          <div className="flex items-center gap-2 text-amber-800 dark:text-amber-300 font-bold text-xs sm:text-sm">
            <ExclamationTriangleIcon className="h-5 w-5" aria-hidden="true" />
            <span>هشدارهای اعتبارسنجی ساختار سند:</span>
          </div>
          <ul className="list-disc pr-5 text-xs text-amber-700 dark:text-amber-200/90 space-y-1">
            {warnings.map((warning, index) => (
              <li key={index}>
                {warning.message}
                {warning.line ? (
                  <span className="font-mono">
                    {' '}(خط {toFa(warning.line)}
                    {warning.excerpt ? `: «${warning.excerpt}»` : ''})
                  </span>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Mode Switcher (Tree Workspace vs Markdown Editor) */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-kntu-gray-200 dark:border-night-border pb-2">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setMode('tree')}
            aria-pressed={mode === 'tree'}
            className={`flex items-center gap-1.5 min-h-11 px-3 rounded-lg text-xs font-medium transition-colors ui-press ${
              mode === 'tree'
                ? 'bg-kntu-navy text-white dark:bg-kntu-navyLight dark:text-night-950'
                : 'text-kntu-gray-600 dark:text-night-muted ui-hover-row'
            }`}
          >
            <EyeIcon className="h-4 w-4" aria-hidden="true" />
            <span>میزکار درختی</span>
          </button>
          <button
            type="button"
            onClick={() => setMode('editor')}
            aria-pressed={mode === 'editor'}
            className={`flex items-center gap-1.5 min-h-11 px-3 rounded-lg text-xs font-medium transition-colors ui-press ${
              mode === 'editor'
                ? 'bg-kntu-navy text-white dark:bg-kntu-navyLight dark:text-night-950'
                : 'text-kntu-gray-600 dark:text-night-muted ui-hover-row'
            }`}
          >
            <PencilSquareIcon className="h-4 w-4" aria-hidden="true" />
            <span>ویرایش متن مارک‌داون</span>
          </button>
        </div>
        <span className="text-xs text-kntu-gray-600 dark:text-night-muted truncate max-w-full">
          فایل: {previewData?.original_filename}
        </span>
      </div>

      {mode === 'tree' ? (
        <>
          <div className="lg:hidden" data-testid="mobile-review-tabs">
            <Tabs
              tabs={[
                { value: 'tree', label: 'درخت' },
                { value: 'inspector', label: 'بازرس' },
              ]}
              value={mobileTab}
              onChange={setMobileTab}
              ariaLabel="نمای بازبینی ساختار"
              panelId="review-panel"
            />
          </div>

          <div
            id="review-panel"
            className="grid grid-cols-1 lg:grid-cols-12 gap-4 lg:items-stretch"
          >
            {/* Tree column */}
            <section
              className={`${
                mobileTab === 'tree' ? 'flex' : 'hidden'
              } lg:flex lg:col-span-5 flex-col rounded-xl border border-kntu-gray-200 dark:border-night-border bg-white dark:bg-night-850 overflow-hidden h-[62vh] min-h-[380px] lg:h-[calc(100vh-16rem)] lg:min-h-[480px]`}
              aria-label="درخت ساختار سند"
            >
              <div className="p-3 border-b border-kntu-gray-100 dark:border-night-border space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="font-bold text-xs text-kntu-gray-900 dark:text-night-text">
                    ساختار سلسله‌مراتبی سند
                  </h3>
                  <SaveIndicator
                    state={saveState}
                    error={saveError}
                    onRetry={() => saveNodeDraft()}
                  />
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <button
                    type="button"
                    aria-pressed={onlyWarnings}
                    onClick={() => setOnlyWarnings((value) => !value)}
                    data-testid="tree-filter-warnings"
                    className={`inline-flex items-center gap-1.5 h-11 px-3 rounded-lg text-xs font-medium border ui-press ${
                      onlyWarnings
                        ? 'bg-amber-100 text-amber-800 border-amber-300 dark:bg-amber-950/40 dark:text-amber-300 dark:border-amber-800'
                        : 'bg-white dark:bg-night-900 text-kntu-gray-700 dark:text-night-text border-kntu-gray-200 dark:border-night-border ui-hover-surface'
                    }`}
                  >
                    <ExclamationTriangleIcon className="h-4 w-4" aria-hidden="true" />
                    فقط هشدارها
                  </button>
                  <button
                    type="button"
                    aria-pressed={onlyUnapproved}
                    onClick={() => setOnlyUnapproved((value) => !value)}
                    data-testid="tree-filter-unapproved"
                    className={`inline-flex items-center gap-1.5 h-11 px-3 rounded-lg text-xs font-medium border ui-press ${
                      onlyUnapproved
                        ? 'bg-kntu-navy/10 text-kntu-navy border-kntu-navy/30 dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight dark:border-kntu-navyLight/30'
                        : 'bg-white dark:bg-night-900 text-kntu-gray-700 dark:text-night-text border-kntu-gray-200 dark:border-night-border ui-hover-surface'
                    }`}
                  >
                    <CheckCircleIcon className="h-4 w-4" aria-hidden="true" />
                    فقط تأییدنشده‌ها
                  </button>
                </div>
                <div
                  className="flex flex-wrap items-center gap-2 text-xs text-kntu-gray-600 dark:text-night-muted"
                  data-testid="tree-key-hints"
                >
                  <span>میان‌بر کیبورد:</span>
                  <span className="inline-flex items-center gap-1">
                    <kbd className="inline-flex min-w-6 items-center justify-center rounded-md border border-kntu-gray-200 dark:border-night-border bg-kntu-gray-50 dark:bg-night-900 px-1.5 py-0.5 font-mono text-xs">A</kbd>
                    قبلی
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <kbd className="inline-flex min-w-6 items-center justify-center rounded-md border border-kntu-gray-200 dark:border-night-border bg-kntu-gray-50 dark:bg-night-900 px-1.5 py-0.5 font-mono text-xs">E</kbd>
                    بعدی
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <kbd className="inline-flex min-w-6 items-center justify-center rounded-md border border-kntu-gray-200 dark:border-night-border bg-kntu-gray-50 dark:bg-night-900 px-1.5 py-0.5 font-mono text-xs">D</kbd>
                    تأیید گره
                  </span>
                </div>
              </div>

              <div
                role="tree"
                tabIndex={0}
                aria-label="ناوبری درخت ساختار با کلیدهای A، E و D"
                data-testid="structure-tree"
                onKeyDown={handleTreeKeyDown}
                className="flex-1 overflow-y-auto p-2 focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-kntu-navy/40 dark:focus-visible:ring-kntu-navyLight/40"
              >
                {visibleTree ? (
                  <TreeNode
                    node={visibleTree}
                    selectedNodeId={selectedNodeId}
                    onSelect={selectNode}
                    onApprove={handleApproveNode}
                    onEdit={handleStartEdit}
                    onDelete={(node) => setDeleteTarget(node)}
                    busyNodeId={busyNodeId}
                  />
                ) : (
                  <div data-testid="tree-empty-filter">
                    <EmptyState
                      compact
                      icon={EyeIcon}
                      title="موردی با این فیلتر پیدا نشد"
                      description="یکی از فیلترها را بردارید یا همهٔ گره‌ها را ببینید."
                      action={
                        <Button
                          variant="secondary"
                          size="md"
                          onClick={() => {
                            setOnlyWarnings(false)
                            setOnlyUnapproved(false)
                          }}
                        >
                          پاک‌کردن فیلترها
                        </Button>
                      }
                    />
                  </div>
                )}
              </div>
            </section>

            {/* Inspector column */}
            <section
              className={`${
                mobileTab === 'inspector' ? 'flex' : 'hidden'
              } lg:flex lg:col-span-7 flex-col rounded-xl border border-kntu-gray-200 dark:border-night-border bg-white dark:bg-night-850 overflow-hidden h-[62vh] min-h-[380px] lg:h-[calc(100vh-16rem)] lg:min-h-[480px]`}
              aria-label="بازرس و ویرایشگر گره"
              data-testid="inspector-panel"
            >
              <div className="flex-1 overflow-y-auto p-4">
                {selectedNode ? (
                  <div className="space-y-4">
                    <div>
                      <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                        <div className="flex items-center gap-2 flex-wrap min-w-0">
                          <span className="text-xs px-2 py-0.5 rounded bg-kntu-navy/10 text-kntu-navy dark:text-kntu-navyLight font-bold">
                            {selectedNode.is_table || selectedNode.type === 'Table'
                              ? 'جدول'
                              : selectedNode.type}
                            {selectedNode.heading_level ? ` — H${selectedNode.heading_level}` : ''}
                          </span>
                          {selectedNode.is_note && (
                            <span className="text-xs px-2 py-0.5 rounded bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300 font-bold">
                              تبصره قانونی
                            </span>
                          )}
                          {selectedIsReviewable && (
                            <span
                              className={`text-xs px-2 py-0.5 rounded font-bold ${
                                selectedNode.review_approved
                                  ? 'bg-green-100 text-green-800 dark:bg-green-950/40 dark:text-green-300'
                                  : 'bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300'
                              }`}
                            >
                              {selectedNode.review_approved ? 'تأییدشده' : 'در انتظار تأیید'}
                            </span>
                          )}
                          {selectedNode.legal_type && (
                            <span
                              className={`text-xs px-2 py-0.5 rounded font-bold ${
                                selectedNode.confidence === 'low'
                                  ? 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300 border border-dashed border-amber-400'
                                  : 'bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-300'
                              }`}
                              title={
                                selectedNode.legal_source === 'text_line'
                                  ? 'این دسته‌بندی از متن اداری استنتاج شده است (خطی ماده‌محور) نه از سرتیتر Markdown.'
                                  : undefined
                              }
                            >
                              {selectedNode.legal_number
                                ? `${selectedNode.legal_type} ${selectedNode.legal_number}`
                                : selectedNode.legal_type}
                              {selectedNode.legal_source === 'text_line' && ' (استنتاجی از متن)'}
                              {selectedNode.confidence === 'low' && ' (غیرقطعی)'}
                            </span>
                          )}
                        </div>

                        {reviewIndex >= 0 && (
                          <div className="flex items-center gap-1 flex-shrink-0">
                            <Button
                              variant="ghost"
                              size="md"
                              onClick={() => goToReview(-1)}
                              disabled={reviewIndex <= 0}
                              aria-label="گره قبلی"
                            >
                              <ArrowRightIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                            </Button>
                            <span className="text-xs text-kntu-gray-600 dark:text-night-muted tabular-nums">
                              {toFa(reviewIndex + 1)} / {toFa(reviewableNodes.length)}
                            </span>
                            <Button
                              variant="ghost"
                              size="md"
                              onClick={() => goToReview(1)}
                              disabled={reviewIndex >= reviewableNodes.length - 1}
                              aria-label="گره بعدی"
                            >
                              <ArrowLeftIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                            </Button>
                          </div>
                        )}
                      </div>
                      <h3 className="text-base font-bold text-kntu-gray-900 dark:text-night-text break-words">
                        {selectedNode.title}
                      </h3>
                      <p className="text-xs text-kntu-gray-600 dark:text-night-muted mt-1 font-mono break-words">
                        مسیر: {selectedNode.breadcrumb}
                      </p>
                      {selectedNode.warnings && selectedNode.warnings.length > 0 && (
                        <div className="mt-2 p-2 rounded-lg bg-amber-50 dark:bg-amber-950/20 border border-amber-200 dark:border-amber-800/40 space-y-1">
                          {selectedNode.warnings.map((warning, index) => (
                            <p key={index} className="text-xs text-amber-700 dark:text-amber-200/90">
                              ⚠ {warning.message}
                              {warning.line ? ` (خط ${toFa(warning.line)})` : ''}
                            </p>
                          ))}
                        </div>
                      )}
                    </div>

                    {/* Student-facing preview built from the same preview data. */}
                    <div
                      className="rounded-xl border border-kntu-navy/20 dark:border-night-border bg-kntu-navy/5 dark:bg-night-900 p-3"
                      data-testid="student-preview"
                    >
                      <p className="text-xs font-bold text-kntu-navy dark:text-kntu-navyLight mb-2">
                        آنچه دانشجو می‌بیند
                      </p>
                      <div className="rounded-lg bg-white dark:bg-night-850 border border-kntu-gray-200 dark:border-night-border p-3">
                        <p className="text-sm font-bold text-kntu-gray-900 dark:text-night-text">
                          {validation.title || previewData?.original_filename || 'آیین‌نامه'}
                          {validation.year !== '' && validation.year != null && (
                            <span className="text-xs font-medium text-kntu-gray-600 dark:text-night-muted">
                              {' '}
                              — مصوب {toFa(validation.year)}
                            </span>
                          )}
                        </p>
                        <p className="text-xs text-kntu-gray-600 dark:text-night-muted mt-1">
                          {selectedNode.breadcrumb}
                        </p>
                        {selectedNode.is_table || selectedNode.type === 'Table' ? (
                          selectedNode.table ? (
                            <div className="mt-2">
                              <TablePreview table={selectedNode.table} maxHeight="max-h-56" />
                            </div>
                          ) : (
                            <p className="text-xs sm:text-sm text-kntu-gray-800 dark:text-night-text mt-2 whitespace-pre-wrap line-clamp-6">
                              {selectedNode.content || selectedNode.title}
                            </p>
                          )
                        ) : (
                          <p className="text-xs sm:text-sm text-kntu-gray-800 dark:text-night-text mt-2 whitespace-pre-wrap line-clamp-6">
                            {selectedNode.content || selectedNode.title}
                          </p>
                        )}
                      </div>
                    </div>

                    {editingSelected ? (
                      <div className="space-y-3">
                        <Field
                          label={isTextLineNode ? 'متن سرخط ماده / تبصره' : 'عنوان (سرتیتر)'}
                          error={editError}
                          errorTestId="node-edit-error"
                        >
                          {isTextLineNode ? (
                            <Textarea
                              value={editTitle}
                              onChange={(event) => handleEditTitle(event.target.value)}
                              dir="rtl"
                              rows={3}
                            />
                          ) : (
                            <Input
                              value={editTitle}
                              onChange={(event) => handleEditTitle(event.target.value)}
                              dir="rtl"
                            />
                          )}
                        </Field>
                        <Field label={isTextLineNode ? 'ادامه متن این مورد' : 'متن این مورد'}>
                          <Textarea
                            value={editContent}
                            onChange={(event) => handleEditContent(event.target.value)}
                            dir="rtl"
                            rows={8}
                            placeholder={
                              isTextLineNode
                                ? 'در صورت نیاز، ادامه متن را اینجا بنویسید...'
                                : 'متن ماده یا تبصره را بنویسید...'
                            }
                          />
                        </Field>
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-xs text-kntu-gray-600 dark:text-night-muted">
                            تغییرات پس از ۸۰۰ میلی‌ثانیه خودکار ذخیره می‌شوند.
                          </span>
                          <div className="flex items-center gap-2">
                            <Button variant="ghost" size="md" onClick={exitEditMode} disabled={savingNode}>
                              بستن بدون ذخیره
                            </Button>
                            <Button
                              variant="primary"
                              size="md"
                              onClick={handleSaveAndClose}
                              loading={savingNode}
                              loadingText="در حال ذخیره…"
                            >
                              ذخیره و پایان ویرایش
                            </Button>
                          </div>
                        </div>
                      </div>
                    ) : (
                      <>
                        <div>
                          <h5 className="font-semibold text-xs text-kntu-gray-700 dark:text-night-muted mb-1.5">
                            {selectedNode.is_table || selectedNode.type === 'Table'
                              ? `جدول استخراج‌شده (${toFa(selectedNode.table?.column_count || 0)} ستون، ${toFa(selectedNode.table?.row_count || 0)} ردیف):`
                              : `متن مستقیم بند / ماده (${toFa(selectedNode.direct_tokens || 0)} توکن):`}
                          </h5>
                          {selectedNode.is_table || selectedNode.type === 'Table' ? (
                            selectedNode.table ? (
                              <TablePreview table={selectedNode.table} />
                            ) : (
                              <div className="p-3 rounded-lg bg-kntu-gray-50 dark:bg-night-900 border border-kntu-gray-200 dark:border-night-border text-xs sm:text-sm leading-relaxed whitespace-pre-wrap max-h-48 overflow-y-auto">
                                {selectedNode.content}
                              </div>
                            )
                          ) : (
                            <div className="p-3 rounded-lg bg-kntu-gray-50 dark:bg-night-900 border border-kntu-gray-200 dark:border-night-border text-xs sm:text-sm leading-relaxed whitespace-pre-wrap max-h-48 overflow-y-auto">
                              {selectedNode.content || (
                                <span className="text-kntu-gray-600 dark:text-night-muted italic">
                                  این گره فاقد متن مستقیم است و محتوا در زیرمجموعه‌های آن قرار دارد.
                                </span>
                              )}
                            </div>
                          )}
                        </div>

                        {selectedIsReviewable && (
                          <div className="flex flex-wrap items-center gap-2 p-3 rounded-xl bg-kntu-gray-50 dark:bg-night-900 border border-kntu-gray-200 dark:border-night-border">
                            <Button
                              variant={selectedNode.review_approved ? 'secondary' : 'primary'}
                              size="md"
                              onClick={() => handleApproveNode(selectedNode)}
                              disabled={busyNodeId === selectedNode.id}
                              loading={busyNodeId === selectedNode.id}
                              icon={CheckCircleIcon}
                              data-testid="node-approve"
                            >
                              {selectedNode.review_approved
                                ? 'تأیید شده — لغو تأیید'
                                : selectedNode.is_table || selectedNode.type === 'Table'
                                  ? 'تأیید این جدول و رفتن به مورد بعدی'
                                  : 'تأیید و رفتن به مورد بعدی'}
                            </Button>
                            <Button
                              variant="secondary"
                              size="md"
                              onClick={() => handleStartEdit(selectedNode)}
                              icon={PencilSquareIcon}
                            >
                              ویرایش متن
                            </Button>
                            <Button
                              variant="danger"
                              size="md"
                              onClick={() => setDeleteTarget(selectedNode)}
                              icon={TrashIcon}
                            >
                              حذف
                            </Button>
                          </div>
                        )}

                        {approveError && (
                          <p role="alert" className="text-xs text-danger flex items-center gap-1.5">
                            <ExclamationTriangleIcon className="h-4 w-4" aria-hidden="true" />
                            {approveError}
                          </p>
                        )}

                        <div>
                          <h5 className="font-semibold text-xs text-kntu-gray-700 dark:text-night-muted mb-1.5">
                            قطعات تولیدشده برای نمایه‌سازی (Chunks):
                          </h5>
                          {selectedNode.chunks && selectedNode.chunks.length > 0 ? (
                            <div className="space-y-2">
                              {selectedNode.chunks.map((chunk, index) => (
                                <div
                                  key={index}
                                  className="p-2.5 rounded-lg bg-kntu-gray-50 dark:bg-night-900 border border-kntu-gray-200 dark:border-night-border flex items-center justify-between gap-2 text-xs"
                                >
                                  <div className="min-w-0 flex-1">
                                    <span className="font-mono text-kntu-navy dark:text-kntu-navyLight font-bold">
                                      {chunk.chunk_id}
                                    </span>
                                    <p className="truncate text-kntu-gray-600 dark:text-night-muted mt-0.5">
                                      {chunk.text}
                                    </p>
                                  </div>
                                  <div className="flex items-center gap-2 flex-shrink-0">
                                    <span className="px-2 py-0.5 rounded text-xs font-bold bg-kntu-gray-200 dark:bg-night-700">
                                      قانون: {RULE_LABELS[chunk.rule] || chunk.rule}
                                    </span>
                                    {chunk.approximate && (
                                      <span
                                        className="px-2 py-0.5 rounded text-xs font-bold bg-sky-100 dark:bg-sky-950/40 text-sky-700 dark:text-sky-300"
                                        title="چانک‌بندی واقعی هنگام انتشار در موتور RAG انجام می‌شود"
                                      >
                                        تقریبی
                                      </span>
                                    )}
                                    <span className="tabular-nums font-bold">
                                      {toFa(chunk.token_count)}~ توکن
                                    </span>
                                  </div>
                                </div>
                              ))}
                            </div>
                          ) : (
                            <p className="text-xs text-kntu-gray-600 dark:text-night-muted italic">
                              چانک مستقیمی برای این سطح تولید نشده است.
                            </p>
                          )}
                        </div>
                      </>
                    )}
                  </div>
                ) : (
                  <EmptyState
                    compact
                    icon={DocumentTextIcon}
                    title="گره‌ای انتخاب نشده است"
                    description="یک گره از درخت را برای مشاهده و ویرایش انتخاب کنید."
                  />
                )}
              </div>
            </section>
          </div>
        </>
      ) : (
        <div className="space-y-3">
          <Field label="ویرایش متن مارک‌داون سند">
            <Textarea
              value={editedMd}
              onChange={(event) => setEditedMd(event.target.value)}
              dir="rtl"
              rows={18}
              className="font-mono"
            />
          </Field>
          <div className="flex items-center justify-end gap-2">
            <Button variant="ghost" size="md" onClick={() => setMode('tree')}>
              انصراف از ویرایش
            </Button>
            <Button
              variant="primary"
              size="md"
              onClick={handleSaveMarkdown}
              loading={savingMd}
              loadingText="در حال اعمال…"
            >
              ذخیره و بازتحلیل ساختار
            </Button>
          </div>
        </div>
      )}

      {/* Pre-publish validation summary */}
      <div
        className="rounded-xl border border-kntu-gray-200 dark:border-night-border bg-white dark:bg-night-850 p-4"
        data-testid="validation-summary"
      >
        <div className="flex items-center gap-2 mb-3">
          <ClipboardDocumentCheckIcon
            className="h-[18px] w-[18px] text-kntu-navy dark:text-kntu-navyLight"
            aria-hidden="true"
          />
          <h3 className="text-sm font-bold text-kntu-gray-900 dark:text-night-text">
            خلاصهٔ اعتبارسنجی پیش از انتشار
          </h3>
        </div>
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-2">
          <div className="rounded-lg bg-kntu-gray-50 dark:bg-night-900 p-2.5">
            <p className="text-xs text-kntu-gray-600 dark:text-night-muted">تعداد گره‌ها</p>
            <p className="text-sm font-bold tabular-nums text-kntu-gray-900 dark:text-night-text mt-0.5">
              {toFa(validation.nodeCount)}
            </p>
          </div>
          <div className="rounded-lg bg-kntu-gray-50 dark:bg-night-900 p-2.5">
            <p className="text-xs text-kntu-gray-600 dark:text-night-muted">هشدارها</p>
            <p
              className={`text-sm font-bold tabular-nums mt-0.5 ${
                validation.warningsCount
                  ? 'text-amber-600 dark:text-amber-400'
                  : 'text-kntu-green'
              }`}
            >
              {toFa(validation.warningsCount)}
            </p>
          </div>
          <div className="rounded-lg bg-kntu-gray-50 dark:bg-night-900 p-2.5">
            <p className="text-xs text-kntu-gray-600 dark:text-night-muted">تأییدنشده</p>
            <p
              className={`text-sm font-bold tabular-nums mt-0.5 ${
                validation.review.pending ? 'text-amber-600 dark:text-amber-400' : 'text-kntu-green'
              }`}
            >
              {toFa(validation.review.pending)}
            </p>
          </div>
          <div className="rounded-lg bg-kntu-gray-50 dark:bg-night-900 p-2.5">
            <p className="text-xs text-kntu-gray-600 dark:text-night-muted">جدول‌ها</p>
            <p
              className={`text-sm font-bold tabular-nums mt-0.5 ${
                validation.tables.pending ? 'text-amber-600 dark:text-amber-400' : 'text-kntu-green'
              }`}
            >
              {toFa(validation.tables.total)}
            </p>
            <p className="text-[10px] text-kntu-gray-600 dark:text-night-muted mt-0.5">
              {validation.tables.pending
                ? `${toFa(validation.tables.pending)} در انتظار تأیید`
                : 'همه تأیید شده'}
            </p>
          </div>
          <div className="rounded-lg bg-kntu-gray-50 dark:bg-night-900 p-2.5">
            <p className="text-xs text-kntu-gray-600 dark:text-night-muted">فراداده</p>
            <p
              className={`text-sm font-bold mt-0.5 ${
                validation.metadataComplete ? 'text-kntu-green' : 'text-amber-600 dark:text-amber-400'
              }`}
            >
              {validation.metadataComplete ? 'کامل' : 'ناقص'}
            </p>
          </div>
        </div>
        {validation.blockingWarnings.length > 0 && (
          <p className="mt-3 text-xs text-red-700 dark:text-red-300 flex items-start gap-1.5">
            <ExclamationTriangleIcon className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
            <span>
              {toFa(validation.blockingWarnings.length)} هشدار مسدودکننده وجود دارد؛ تا رفع آن انتشار
              انجام نمی‌شود.
            </span>
          </p>
        )}
      </div>

      {/* Action Footer */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-4 border-t border-kntu-gray-200 dark:border-night-border">
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="ghost" size="md" onClick={onCancel}>
            انصراف
          </Button>
        </div>

        <div className="flex flex-col items-stretch sm:items-end gap-1.5">
          {!allReviewed && reviewableNodes.length > 0 && (
            <span className="text-xs text-amber-600 dark:text-amber-400">
              برای انتشار، ابتدا همه ماده‌ها، تبصره‌ها و جدول‌ها را تأیید کنید ({toFa(pendingCount)} مورد باقی مانده است).
            </span>
          )}
          {allReviewed && !validation.metadataComplete && (
            <span className="text-xs text-amber-600 dark:text-amber-400">
              شناسنامه هنوز کامل/تأیید نشده است؛ در مرحلهٔ انتشار قابل رفع است.
            </span>
          )}
          <Button
            variant="primary"
            size="md"
            onClick={handleContinue}
            disabled={!allReviewed || savingNode || savingMetadata || bulkApproving}
            loading={savingNode || savingMetadata}
            loadingText="در حال ذخیره…"
            icon={DocumentCheckIcon}
            data-testid="continue-to-publish"
          >
            ادامه به انتشار
          </Button>
        </div>
      </div>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="حذف ماده / تبصره"
        message={
          deleteTarget
            ? `آیا از حذف «${deleteTarget.title}»${
                countSubtree(deleteTarget) > 1
                  ? ` و ${toFa(countSubtree(deleteTarget) - 1)} زیرمجموعه آن`
                  : ''
              } از سند اطمینان دارید؟ این تغییر مستقیماً روی فایل مارک‌داون اعمال و ساختار دوباره تحلیل می‌شود.`
            : ''
        }
        confirmLabel="بله، حذف کن"
        cancelLabel="انصراف"
        danger
        loading={deletingNode}
        onConfirm={handleDeleteNode}
        onClose={() => !deletingNode && setDeleteTarget(null)}
      />
    </div>
  )
}
