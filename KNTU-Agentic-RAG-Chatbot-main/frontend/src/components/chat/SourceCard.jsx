import { useEffect, useRef, useState } from 'react'
import {
  ChevronDownIcon,
  ChevronUpIcon,
  DocumentTextIcon,
  ChevronLeftIcon,
} from '@heroicons/react/24/outline'
import Num from '../ui/Num'
import { MarkdownTable } from '../ui/Markdown'
import { splitTableBlocks } from '../../utils/markdownTable'

const RETRIEVER_LABELS = {
  rerank: 'بازرتبه‌بندی',
  hybrid: 'ترکیبی',
  dense: 'برداری',
  sparse: 'کلیدواژه‌ای',
}

function scoreColor(score) {
  if (score >= 0.9) return 'bg-kntu-green'
  if (score >= 0.8) return 'bg-kntu-navyLight'
  return 'bg-kntu-orange'
}

function PathBreadcrumb({ path }) {
  if (!path) return null
  const parts = path.split(/[‹>]/).map((part) => part.trim()).filter(Boolean)
  return (
    <div className="flex flex-wrap items-center gap-0.5 text-meta font-medium text-kntu-navy dark:text-kntu-navyLight">
      {parts.map((part, index) => (
        <span key={index} className="flex items-center">
          {index > 0 && <ChevronLeftIcon className="mx-0.5 h-3 w-3 opacity-50" aria-hidden="true" />}
          <span>{part}</span>
        </span>
      ))}
    </div>
  )
}

// A passage longer than this gets clamped to a few lines with a "show more"
// toggle, so long citations don't flood the card but stay fully readable.
const PREVIEW_CHARS = 180

/**
 * The list of retrieved passages, shared by the in-bubble card and the
 * "شواهد و منابع" panel (roadmap 1.1). Kept as a plain list so it can live in
 * an inline card, a desktop aside or a mobile bottom sheet.
 */
export function SourceList({ sources = [], highlight }) {
  const [expanded, setExpanded] = useState({})
  const [flash, setFlash] = useState(null) // 1-based index briefly ring-highlighted
  const itemRefs = useRef({})

  // When a citation chip is clicked, scroll its source into view and flash it.
  useEffect(() => {
    if (!highlight?.n) return
    const element = itemRefs.current[highlight.n]
    if (!element) return
    element.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    setFlash(highlight.n)
    const timer = setTimeout(() => setFlash(null), 1600)
    return () => clearTimeout(timer)
  }, [highlight])

  if (!sources.length) return null

  const toggleExpand = (index) => setExpanded((value) => ({ ...value, [index]: !value[index] }))

  return (
    <div className="divide-y divide-borderSubtle">
      {sources.map((source, index) => {
        const number = index + 1
        const percent = source.score != null ? Math.round(source.score * 100) : null
        const excerpt = source.excerpt || ''
        const isLong = excerpt.length > PREVIEW_CHARS
        const segments = splitTableBlocks(excerpt)
        const hasTable = segments.some((segment) => segment.type === 'table')
        const isOpen = !!expanded[index]
        const isFlashing = flash === number

        return (
          <article
            key={index}
            ref={(node) => { itemRefs.current[number] = node }}
            className={`space-y-2 p-3 scroll-mt-2 transition-colors duration-250 ${
              isFlashing ? 'bg-kntu-navy/5 ring-1 ring-inset ring-kntu-navy/40 dark:bg-kntu-navyLight/10 dark:ring-kntu-navyLight/40' : ''
            }`}
          >
            <div className="flex items-start justify-between gap-2">
              <div className="flex min-w-0 items-center gap-2">
                <span className="inline-flex h-6 w-6 flex-shrink-0 items-center justify-center rounded-md bg-kntu-navy/10 text-xs font-bold text-kntu-navy dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight">
                  <Num value={number} />
                </span>
                <PathBreadcrumb path={source.node_path} />
              </div>
              {source.retriever && (
                <span className="flex-shrink-0 rounded bg-surfaceMuted px-1.5 py-0.5 text-meta text-muted">
                  {RETRIEVER_LABELS[source.retriever] || source.retriever}
                </span>
              )}
            </div>

            <blockquote
              className={`border-s-2 border-borderSubtle ps-2 text-sm leading-relaxed text-subtle ${
                isLong && !isOpen && !hasTable ? 'line-clamp-3' : ''
              }`}
            >
              {segments.map((segment, segmentIndex) =>
                segment.type === 'table' ? (
                  <MarkdownTable key={segmentIndex} table={segment} compact />
                ) : (
                  <span key={segmentIndex} className="block whitespace-pre-line">
                    {segment.content}
                  </span>
                ),
              )}
            </blockquote>
            {isLong && !hasTable && (
              <button
                type="button"
                onClick={() => toggleExpand(index)}
                className="text-meta font-medium text-kntu-navy ui-hover-surface rounded px-1 py-0.5 dark:text-kntu-navyLight"
              >
                {isOpen ? 'نمایش کمتر' : 'نمایش کامل متن'}
              </button>
            )}

            {source.image_url && (
              <figure className="overflow-hidden rounded-lg border border-borderSubtle bg-surfaceSubtle">
                <a
                  href={source.image_url}
                  target="_blank"
                  rel="noreferrer"
                  className="block"
                  aria-label="بازکردن تصویر راهنما"
                >
                  <img
                    src={source.image_url}
                    alt={`تصویر راهنما: ${source.regulation_title || source.doc_name || ''}`}
                    loading="lazy"
                    className="max-h-72 w-full object-contain"
                  />
                </a>
              </figure>
            )}

            {source.filter_fallback && (
              <p className="rounded-md bg-amber-50 px-2 py-1 text-meta text-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
                نتیجهٔ فیلتر مقطع کافی نبود؛ این منابع بدون فیلتر مقطع بازیابی شده‌اند.
              </p>
            )}

            {percent != null && (
              <div className="flex items-center gap-2">
                <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-surfaceMuted">
                  <div
                    className={`h-full rounded-full ${scoreColor(source.score)} transition-all duration-700`}
                    style={{ width: `${percent}%` }}
                  />
                </div>
                <span className="w-9 text-start text-meta font-bold tabular-nums text-muted">
                  <Num value={percent} />٪
                </span>
              </div>
            )}

            <div className="flex flex-wrap items-center gap-1.5">
              <span className="inline-flex items-center gap-1 rounded bg-surfaceMuted px-2 py-0.5 text-meta text-muted">
                <DocumentTextIcon className="h-3 w-3" aria-hidden="true" />
                {source.regulation_title || source.doc_name}
              </span>
              {source.regulation_year && (
                <span
                  className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-meta font-bold ${
                    source.is_current === false
                      ? 'bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300'
                      : 'bg-kntu-navy/10 text-kntu-navy dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight'
                  }`}
                  title={source.approval_date ? `تاریخ تصویب: ${source.approval_date}` : undefined}
                >
                  مصوب <Num value={source.regulation_year} />
                  {source.is_current === false ? ' — نسخه قدیمی' : ''}
                </span>
              )}
              {source.issued_by && <span className="text-meta text-muted">{source.issued_by}</span>}
              {source.page && (
                <span className="inline-flex items-center gap-1 rounded bg-surfaceMuted px-2 py-0.5 text-meta text-muted">
                  صفحهٔ <Num value={source.page} />
                </span>
              )}
            </div>
          </article>
        )
      })}
    </div>
  )
}

export default function SourceCard({
  sources,
  open: controlledOpen,
  onToggle,
  highlight,
  defaultOpen = false,
  className = '',
}) {
  const [internalOpen, setInternalOpen] = useState(defaultOpen)

  const isControlled = controlledOpen !== undefined
  const open = isControlled ? controlledOpen : internalOpen
  const toggle = () => (isControlled ? onToggle?.() : setInternalOpen((value) => !value))

  if (!sources?.length) return null

  return (
    <div className={`overflow-hidden rounded-lg border border-borderSubtle bg-surface ${className}`}>
      <button
        type="button"
        onClick={toggle}
        aria-expanded={open}
        className="flex min-h-[44px] w-full items-center justify-between gap-2 bg-surfaceSubtle px-3 py-2 text-subtle ui-hover-surface"
      >
        <span className="flex items-center gap-2 text-meta font-semibold">
          <DocumentTextIcon className="h-4 w-4" aria-hidden="true" />
          منابع استنادی
          <span className="rounded-full bg-kntu-navy/10 px-2 py-0.5 text-kntu-navy dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight">
            <Num value={sources.length} /> منبع
          </span>
        </span>
        {open
          ? <ChevronUpIcon className="h-4 w-4" aria-hidden="true" />
          : <ChevronDownIcon className="h-4 w-4" aria-hidden="true" />}
      </button>

      {open && (
        <div className="animate-slideDown">
          <SourceList sources={sources} highlight={highlight} />
        </div>
      )}
    </div>
  )
}
