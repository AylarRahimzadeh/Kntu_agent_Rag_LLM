import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  ArrowDownTrayIcon,
  ArrowPathIcon,
  BookOpenIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  DocumentMagnifyingGlassIcon,
  DocumentTextIcon,
  MagnifyingGlassIcon,
  PencilSquareIcon,
  XMarkIcon,
} from '@heroicons/react/24/outline'
import PageHeader from '../../components/layout/PageHeader'
import ContentContainer from '../../components/layout/ContentContainer'
import Badge from '../../components/ui/Badge'
import EmptyState from '../../components/ui/EmptyState'
import Markdown from '../../components/ui/Markdown'
import Skeleton from '../../components/ui/Skeleton'
import { Field, Input, Select } from '../../components/ui/Field'
import { useToast } from '../../context/ToastContext'
import * as datasetService from '../../services/datasetService'

const STATUS_LABELS = {
  current: 'جاری',
  superseded: 'منسوخ',
  amended: 'اصلاح‌شده',
  draft: 'پیش‌نویس',
}

const TYPE_LABELS = {
  regulation: 'آیین‌نامه',
  regulation_amendment: 'الحاقیه',
  instruction: 'دستورالعمل',
  guide: 'راهنما',
  form: 'فرم',
  syllabus: 'سیلابس',
  curriculum: 'برنامهٔ درسی',
  calendar: 'تقویم',
}

const DEGREE_LABELS = {
  all: 'همه مقاطع',
  bachelor: 'کارشناسی',
  master: 'کارشناسی ارشد',
  doctorate: 'دکتری',
}

function fa(value) {
  return String(value ?? '').replace(/\d/g, (digit) => '۰۱۲۳۴۵۶۷۸۹'[Number(digit)])
}

function groupArticles(doc) {
  const articles = doc?.articles || []
  if (!articles.length) return []
  const sections = [...(doc.sections || [])].sort(
    (a, b) => (a.from_article || 0) - (b.from_article || 0),
  )
  if (!sections.length) return [{ title: 'مواد', articles }]

  const groups = []
  const covered = new Set()
  const firstFrom = Number(sections[0].from_article || 0)

  // Phase-2 sections are incomplete for some regulations (e.g. the doctorate
  // regulation only starts at article 13).  Never hide articles just because
  // the section index has no earlier heading: render them in an explicit
  // "مواد آغازین" group instead.
  if (firstFrom > 1) {
    const early = articles.filter((article) => {
      const n = Number(article.article_no || 0)
      return n > 0 && n < firstFrom
    })
    if (early.length) {
      groups.push({ title: 'مواد آغازین', page: null, articles: early })
      early.forEach((article) => covered.add(Number(article.article_no)))
    }
  }

  sections.forEach((section, index) => {
    const next = sections[index + 1]
    const from = Number(section.from_article || 0)
    const to = next ? Number(next.from_article || 0) : Number.POSITIVE_INFINITY
    const items = articles.filter((article) => {
      const n = Number(article.article_no || 0)
      return n >= from && n < to
    })
    if (items.length) {
      groups.push({
        title: section.title || 'بخش',
        page: section.page,
        articles: items,
      })
      items.forEach((article) => covered.add(Number(article.article_no)))
    }
  })

  // Defensive: if a future section index has a gap, still show every article.
  const remaining = articles.filter(
    (article) => !covered.has(Number(article.article_no)),
  )
  if (remaining.length) {
    groups.push({ title: 'سایر مواد', page: null, articles: remaining })
  }
  return groups
}

export default function DatasetPage() {
  const toast = useToast()
  const [filters, setFilters] = useState({
    degree: '',
    doc_type: '',
    year: '',
    q: '',
    page: 1,
  })
  const [qInput, setQInput] = useState('')
  const [list, setList] = useState({ items: [], total: 0, page: 1, facets: {} })
  const [listLoading, setListLoading] = useState(true)
  const [selectedId, setSelectedId] = useState(null)
  const [doc, setDoc] = useState(null)
  const [docLoading, setDocLoading] = useState(false)
  const [activeArticle, setActiveArticle] = useState(null)
  const [article, setArticle] = useState(null)
  const [articleLoading, setArticleLoading] = useState(false)
  const [outlineText, setOutlineText] = useState(null)
  const [fullMarkdown, setFullMarkdown] = useState(null)
  const [fullLoading, setFullLoading] = useState(false)
  const [inDocQ, setInDocQ] = useState('')
  const [matches, setMatches] = useState([])
  const [sentences, setSentences] = useState(null)
  const [editing, setEditing] = useState(false)
  const [editForm, setEditForm] = useState({
    year: '',
    approving_body: '',
    topic: '',
    status: 'current',
  })
  const [saving, setSaving] = useState(false)
  const [fileLoading, setFileLoading] = useState(false)

  const loadList = useCallback(async () => {
    setListLoading(true)
    try {
      const data = await datasetService.listDocuments({
        degree: filters.degree || undefined,
        doc_type: filters.doc_type || undefined,
        year: filters.year || undefined,
        q: filters.q || undefined,
        page: filters.page,
        page_size: 50,
      })
      setList(data)
      const stillVisible = data.items?.some((item) => item.doc_id === selectedId)
      if (!stillVisible) setSelectedId(data.items?.[0]?.doc_id || null)
    } catch (error) {
      toast.error(error?.response?.data?.detail || 'بارگذاری فهرست اسناد ناموفق بود')
    } finally {
      setListLoading(false)
    }
  }, [filters, selectedId, toast])

  useEffect(() => {
    loadList()
  }, [loadList])

  useEffect(() => {
    if (!selectedId) return
    let cancelled = false
    setDocLoading(true)
    setArticle(null)
    setActiveArticle(null)
    setOutlineText(null)
    setFullMarkdown(null)
    setMatches([])
    setSentences(null)
    datasetService
      .getDocument(selectedId)
      .then((data) => {
        if (cancelled) return
        setDoc(data)
        setEditForm({
          year: data.year === '-' ? '' : data.year || '',
          approving_body: data.approving_body === '-' ? '' : data.approving_body || '',
          topic: data.topic || '',
          status: data.status || 'current',
        })
        const first = data.articles?.[0]
        if (first) {
          setActiveArticle(first.article_no)
        } else if (data.outline?.length) {
          setOutlineText(data.outline[0])
        }
      })
      .catch((error) => {
        if (!cancelled) {
          toast.error(error?.response?.data?.detail || 'بارگذاری سند ناموفق بود')
        }
      })
      .finally(() => {
        if (!cancelled) setDocLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [selectedId, toast])

  useEffect(() => {
    if (!selectedId || activeArticle == null) {
      setArticle(null)
      return
    }
    let cancelled = false
    setArticleLoading(true)
    datasetService
      .getArticle(selectedId, activeArticle)
      .then((data) => {
        if (!cancelled) setArticle(data)
      })
      .catch((error) => {
        if (!cancelled) {
          toast.error(error?.response?.data?.detail || 'بارگذاری ماده ناموفق بود')
        }
      })
      .finally(() => {
        if (!cancelled) setArticleLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [selectedId, activeArticle, toast])

  const groups = useMemo(() => groupArticles(doc), [doc])
  const pages = Math.max(1, Math.ceil((list.total || 0) / (list.page_size || 50)))
  const canPreview = doc && doc.source_ext === '.pdf'
  const fileLabel = canPreview ? 'نمایش فایل اصلی' : 'دانلود فایل اصلی'

  const runInDocSearch = async (event) => {
    event.preventDefault()
    if (!selectedId || !inDocQ.trim()) {
      setMatches([])
      return
    }
    try {
      const data = await datasetService.searchDocument(selectedId, inDocQ.trim())
      setMatches(data.matches || [])
    } catch (error) {
      toast.error(error?.response?.data?.detail || 'جستجو در سند ناموفق بود')
    }
  }

  const loadFullMarkdown = async () => {
    if (!doc) return
    setFullLoading(true)
    try {
      const data = await datasetService.getMarkdown(doc.doc_id)
      setFullMarkdown(data.markdown || '')
      setArticle(null)
      setOutlineText(null)
    } catch (error) {
      toast.error(error?.response?.data?.detail || 'دریافت متن کامل ناموفق بود')
    } finally {
      setFullLoading(false)
    }
  }

  const loadSentences = async () => {
    if (!selectedId) return
    try {
      const data = await datasetService.getSentences(selectedId, activeArticle)
      setSentences(data)
    } catch (error) {
      toast.error(error?.response?.data?.detail || 'تقسیم جمله ناموفق بود')
    }
  }

  const openOriginalFile = async () => {
    if (!doc) return
    // Open the PDF tab synchronously (before the await) so popup blockers do
    // not reject the blob URL that is created after the download.
    const previewWindow = doc.source_ext === '.pdf' ? window.open('', '_blank') : null
    setFileLoading(true)
    try {
      const blob = await datasetService.fetchFile(doc.doc_id)
      const url = URL.createObjectURL(blob)
      if (doc.source_ext === '.pdf') {
        if (previewWindow) previewWindow.location.href = url
        else window.open(url, '_blank', 'noopener,noreferrer')
        window.setTimeout(() => URL.revokeObjectURL(url), 60_000)
      } else {
        const anchor = document.createElement('a')
        anchor.href = url
        anchor.download = `${doc.title || doc.doc_id}${doc.source_ext || ''}`
        document.body.appendChild(anchor)
        anchor.click()
        anchor.remove()
        window.setTimeout(() => URL.revokeObjectURL(url), 10_000)
      }
    } catch (error) {
      if (previewWindow) previewWindow.close()
      toast.error(error?.response?.data?.detail || 'دریافت فایل اصلی ناموفق بود')
    } finally {
      setFileLoading(false)
    }
  }

  const saveMetadata = async () => {
    if (!doc) return
    setSaving(true)
    try {
      const updated = await datasetService.patchDocument(doc.doc_id, {
        year: editForm.year || '-',
        approving_body: editForm.approving_body || '-',
        topic: editForm.topic || '',
        status: editForm.status,
      })
      setDoc(updated)
      setEditing(false)
      toast.success(
        updated.reindex_pending
          ? 'ذخیره شد؛ بازسازی ایندکس/متادیتای موتور لازم است'
          : 'فراداده ذخیره شد',
      )
      loadList()
    } catch (error) {
      toast.error(error?.response?.data?.detail || 'ذخیرهٔ فراداده ناموفق بود')
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <PageHeader
        title="پایگاه دانش"
        description="مرور ۱۸۳ سند رسمی، درخت ماده/تبصره، متن کامل و فایل اصلی"
      />
      <ContentContainer>
        <div className="mb-4 grid gap-3 rounded-xl border border-borderSubtle bg-surface p-3 md:grid-cols-[1fr_150px_170px_130px_auto]">
          <form
            className="flex gap-2"
            onSubmit={(event) => {
              event.preventDefault()
              setFilters((prev) => ({ ...prev, q: qInput, page: 1 }))
            }}
          >
            <Input
              icon={MagnifyingGlassIcon}
              value={qInput}
              onChange={(event) => setQInput(event.target.value)}
              placeholder="جستجو در عنوان، نوع، موضوع…"
              aria-label="جستجو در پایگاه دانش"
            />
            <button
              type="submit"
              className="h-11 shrink-0 rounded-lg bg-kntu-navy px-4 text-sm font-medium text-white dark:bg-kntu-navyLight dark:text-night-950"
            >
              جستجو
            </button>
          </form>
          <Select
            value={filters.degree}
            onChange={(event) => setFilters((prev) => ({ ...prev, degree: event.target.value, page: 1 }))}
            aria-label="فیلتر مقطع"
          >
            <option value="">همهٔ مقاطع</option>
            {(list.facets?.degrees || []).map((degree) => (
              <option key={degree} value={degree}>{DEGREE_LABELS[degree] || degree}</option>
            ))}
          </Select>
          <Select
            value={filters.doc_type}
            onChange={(event) => setFilters((prev) => ({ ...prev, doc_type: event.target.value, page: 1 }))}
            aria-label="فیلتر نوع سند"
          >
            <option value="">همهٔ انواع</option>
            {(list.facets?.doc_types || []).map((type) => (
              <option key={type} value={type}>{TYPE_LABELS[type] || type}</option>
            ))}
          </Select>
          <Select
            value={filters.year}
            onChange={(event) => setFilters((prev) => ({ ...prev, year: event.target.value, page: 1 }))}
            aria-label="فیلتر سال"
          >
            <option value="">همهٔ سال‌ها</option>
            {(list.facets?.years || []).map((year) => (
              <option key={year} value={year}>{fa(year)}</option>
            ))}
          </Select>
          <div className="flex items-center justify-end gap-2 text-meta text-muted">
            <BookOpenIcon className="h-5 w-5" aria-hidden="true" />
            <span><b className="text-ink">{fa(list.total)}</b> سند</span>
          </div>
        </div>

        <div className="grid min-h-[70vh] gap-4 lg:grid-cols-[340px_1fr]">
          <aside className="max-h-[78vh] overflow-y-auto rounded-xl border border-borderSubtle bg-surface">
            <div className="sticky top-0 z-10 flex items-center justify-between border-b border-borderSubtle bg-surfaceSubtle px-3 py-2">
              <span className="text-xs font-semibold text-ink">فهرست اسناد</span>
              <button
                type="button"
                onClick={loadList}
                className="rounded-lg p-1.5 text-muted ui-hover-surface"
                aria-label="بارگذاری دوباره"
              >
                <ArrowPathIcon className="h-4 w-4" />
              </button>
            </div>
            {listLoading ? (
              <div className="space-y-2 p-3">
                {[1, 2, 3, 4, 5].map((item) => <Skeleton key={item} className="h-16 w-full" />)}
              </div>
            ) : list.items.length === 0 ? (
              <EmptyState
                compact
                icon={DocumentMagnifyingGlassIcon}
                title="سندی پیدا نشد"
                description="فیلترها را تغییر دهید یا جستجو را پاک کنید."
              />
            ) : (
              <div className="divide-y divide-borderSubtle">
                {list.items.map((item) => (
                  <button
                    type="button"
                    key={item.doc_id}
                    onClick={() => setSelectedId(item.doc_id)}
                    className={`block w-full px-3 py-2.5 text-start transition-colors ${
                      selectedId === item.doc_id
                        ? 'bg-kntu-navy/10 dark:bg-kntu-navyLight/15'
                        : 'ui-hover-row'
                    }`}
                  >
                    <div className="line-clamp-2 text-sm font-medium leading-relaxed text-ink">
                      {item.title}
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5 text-meta text-muted">
                      <span>{DEGREE_LABELS[item.degree] || item.degree}</span>
                      <span>·</span>
                      <span>{TYPE_LABELS[item.doc_type] || item.doc_type}</span>
                      {item.year && item.year !== '-' && <><span>·</span><span>{fa(item.year)}</span></>}
                      {item.duplicate_of && <Badge variant="warning">تکراری</Badge>}
                    </div>
                  </button>
                ))}
              </div>
            )}
            {pages > 1 && (
              <div className="flex items-center justify-between border-t border-borderSubtle px-3 py-2">
                <button
                  type="button"
                  disabled={filters.page <= 1}
                  onClick={() => setFilters((prev) => ({ ...prev, page: prev.page - 1 }))}
                  className="rounded-lg p-1.5 text-muted disabled:opacity-40"
                  aria-label="صفحهٔ قبل"
                >
                  <ChevronRightIcon className="h-4 w-4" />
                </button>
                <span className="text-meta text-muted">صفحهٔ {fa(filters.page)} از {fa(pages)}</span>
                <button
                  type="button"
                  disabled={filters.page >= pages}
                  onClick={() => setFilters((prev) => ({ ...prev, page: prev.page + 1 }))}
                  className="rounded-lg p-1.5 text-muted disabled:opacity-40"
                  aria-label="صفحهٔ بعد"
                >
                  <ChevronLeftIcon className="h-4 w-4" />
                </button>
              </div>
            )}
          </aside>

          <section className="min-w-0 rounded-xl border border-borderSubtle bg-surface">
            {docLoading ? (
              <div className="space-y-3 p-5">
                <Skeleton className="h-8 w-2/3" />
                <Skeleton className="h-4 w-1/2" />
                <Skeleton className="h-40 w-full" />
              </div>
            ) : !doc ? (
              <EmptyState
                icon={DocumentTextIcon}
                title="یک سند انتخاب کنید"
                description="فراداده، درخت ماده‌ها و متن کامل در این ستون نمایش داده می‌شود."
              />
            ) : (
              <div className="flex h-full flex-col">
                <header className="border-b border-borderSubtle p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <h2 className="text-lg font-bold leading-relaxed text-ink">{doc.title}</h2>
                      <div className="mt-2 flex flex-wrap items-center gap-2 text-meta text-muted">
                        <Badge variant="info">{DEGREE_LABELS[doc.degree] || doc.degree}</Badge>
                        <Badge variant="neutral">{TYPE_LABELS[doc.doc_type] || doc.doc_type}</Badge>
                        <span>سال: {doc.year && doc.year !== '-' ? fa(doc.year) : '-'}</span>
                        <span>· مرجع تصویب: {doc.approving_body || '-'}</span>
                        <Badge variant={doc.status === 'current' ? 'success' : 'warning'}>
                          {STATUS_LABELS[doc.status] || doc.status}
                        </Badge>
                        {doc.has_overrides && <Badge variant="warning">ویرایش‌شده</Badge>}
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={openOriginalFile}
                        disabled={fileLoading}
                        className="inline-flex h-10 items-center gap-1.5 rounded-lg border border-borderSubtle px-3 text-sm text-ink ui-hover-surface disabled:opacity-50"
                      >
                        <ArrowDownTrayIcon className="h-4 w-4" />
                        {fileLoading ? 'در حال دریافت…' : fileLabel}
                      </button>
                      <button
                        type="button"
                        onClick={loadFullMarkdown}
                        disabled={fullLoading}
                        className="inline-flex h-10 items-center gap-1.5 rounded-lg border border-borderSubtle px-3 text-sm text-ink ui-hover-surface disabled:opacity-50"
                      >
                        <DocumentTextIcon className="h-4 w-4" />
                        {fullLoading ? 'در حال بارگذاری…' : 'متن کامل'}
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditing((value) => !value)}
                        className="inline-flex h-10 items-center gap-1.5 rounded-lg border border-borderSubtle px-3 text-sm text-ink ui-hover-surface"
                      >
                        <PencilSquareIcon className="h-4 w-4" />
                        ویرایش فراداده
                      </button>
                    </div>
                  </div>
                  {doc.duplicate_of && (
                    <p className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-meta text-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
                      این سند نسخهٔ تکراری <b>{doc.duplicate_of}</b> است و در ایندکس بازیابی نمی‌آید.
                    </p>
                  )}
                  {doc.outline_source === 'chunks' && (
                    <p className="mt-2 rounded-lg bg-surfaceMuted px-3 py-2 text-meta text-muted">
                      سرفصل این سند در داده کامل نیست؛ متن از واحدهای استخراج‌شده نمایش داده می‌شود.
                      برای جدول اصلی از دکمهٔ «متن کامل» استفاده کنید.
                    </p>
                  )}
                  {editing && (
                    <div className="mt-3 grid gap-3 rounded-xl border border-borderSubtle bg-surfaceSubtle p-3 md:grid-cols-2">
                      <Field label="سال">
                        <Input value={editForm.year} onChange={(e) => setEditForm((p) => ({ ...p, year: e.target.value }))} placeholder="۱۴۰۲ یا -" />
                      </Field>
                      <Field label="مرجع تصویب">
                        <Input value={editForm.approving_body} onChange={(e) => setEditForm((p) => ({ ...p, approving_body: e.target.value }))} />
                      </Field>
                      <Field label="موضوع">
                        <Input value={editForm.topic} onChange={(e) => setEditForm((p) => ({ ...p, topic: e.target.value }))} />
                      </Field>
                      <Field label="وضعیت">
                        <Select value={editForm.status} onChange={(e) => setEditForm((p) => ({ ...p, status: e.target.value }))}>
                          {Object.entries(STATUS_LABELS).map(([value, label]) => (
                            <option key={value} value={value}>{label}</option>
                          ))}
                        </Select>
                      </Field>
                      <div className="flex gap-2 md:col-span-2">
                        <button
                          type="button"
                          disabled={saving}
                          onClick={saveMetadata}
                          className="h-10 rounded-lg bg-kntu-navy px-4 text-sm font-medium text-white disabled:opacity-50 dark:bg-kntu-navyLight dark:text-night-950"
                        >
                          {saving ? 'در حال ذخیره…' : 'ذخیره'}
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditing(false)}
                          className="h-10 rounded-lg border border-borderSubtle px-4 text-sm ui-hover-surface"
                        >
                          انصراف
                        </button>
                      </div>
                    </div>
                  )}
                </header>

                <div className="grid min-h-0 flex-1 lg:grid-cols-[280px_1fr]">
                  <div className="max-h-[60vh] overflow-y-auto border-b border-borderSubtle p-3 lg:border-b-0 lg:border-e">
                    <form onSubmit={runInDocSearch} className="mb-3 flex gap-1.5">
                      <Input
                        value={inDocQ}
                        onChange={(e) => setInDocQ(e.target.value)}
                        placeholder="جستجو در این سند…"
                        aria-label="جستجوی درون‌سندی"
                      />
                      <button
                        type="submit"
                        className="h-11 shrink-0 rounded-lg border border-borderSubtle px-2 text-muted ui-hover-surface"
                        aria-label="جستجو"
                      >
                        <MagnifyingGlassIcon className="h-4 w-4" />
                      </button>
                    </form>
                    {matches.length > 0 && (
                      <div className="mb-3 space-y-1 rounded-lg bg-surfaceMuted p-2">
                        <div className="flex items-center justify-between text-meta text-muted">
                          <span>{fa(matches.length)} نتیجه</span>
                          <button type="button" onClick={() => setMatches([])} aria-label="بستن نتایج">
                            <XMarkIcon className="h-3.5 w-3.5" />
                          </button>
                        </div>
                        {matches.slice(0, 12).map((match, index) => (
                          <button
                            key={index}
                            type="button"
                            onClick={() => {
                              if (match.article_no != null) setActiveArticle(match.article_no)
                            }}
                            className="block w-full rounded px-2 py-1 text-start text-meta ui-hover-row"
                          >
                            <b>{match.kind === 'note' ? 'تبصره' : match.kind === 'article' ? 'ماده' : 'سرفصل'}</b>
                            {match.article_no != null ? ` ${fa(match.article_no)}` : ''}
                            <span className="block line-clamp-2 text-muted">{match.snippet}</span>
                          </button>
                        ))}
                      </div>
                    )}

                    {groups.length > 0 ? (
                      <div className="space-y-3">
                        {groups.map((group) => (
                          <div key={group.title}>
                            <div className="mb-1 text-meta font-semibold text-muted">{group.title}</div>
                            <div className="space-y-0.5">
                              {group.articles.map((item) => (
                                <button
                                  type="button"
                                  key={item.article_no}
                                  onClick={() => {
                                    setFullMarkdown(null)
                                    setOutlineText(null)
                                    setActiveArticle(item.article_no)
                                    setSentences(null)
                                  }}
                                  className={`flex w-full items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-start text-sm ${
                                    activeArticle === item.article_no
                                      ? 'bg-kntu-navy/10 text-kntu-navy dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight'
                                      : 'text-ink ui-hover-row'
                                  }`}
                                >
                                  <span className="line-clamp-1">ماده {fa(item.article_no)}{item.title ? ` — ${item.title}` : ''}</span>
                                  {item.note_count > 0 && <span className="shrink-0 text-meta text-muted">{fa(item.note_count)} تبصره</span>}
                                </button>
                              ))}
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="space-y-1.5">
                        {doc.outline?.length ? doc.outline.map((section, index) => (
                          <button
                            type="button"
                            key={section.chunk_id || index}
                            onClick={() => {
                              setOutlineText(section)
                              setArticle(null)
                              setFullMarkdown(null)
                            }}
                            className={`block w-full rounded-lg border p-2 text-start transition-colors ${
                              outlineText === section
                                ? 'border-kntu-navy/40 bg-kntu-navy/10 dark:bg-kntu-navyLight/15'
                                : 'border-borderSubtle ui-hover-row'
                            }`}
                          >
                            <div className="line-clamp-2 text-xs font-semibold text-ink">
                              {section.title || `بخش ${fa(index + 1)}`}
                            </div>
                            <p className="mt-1 line-clamp-3 text-meta leading-relaxed text-muted">
                              {section.text}
                            </p>
                          </button>
                        )) : <p className="text-meta text-muted">ساختار ماده‌ای برای این سند ثبت نشده است.</p>}
                      </div>
                    )}
                  </div>

                  <div className="max-h-[60vh] overflow-y-auto p-4">
                    {fullLoading ? (
                      <Skeleton className="h-48 w-full" />
                    ) : fullMarkdown ? (
                      <div className="space-y-3">
                        <div className="flex items-center justify-between gap-2">
                          <h3 className="text-base font-bold text-ink">متن کامل سند</h3>
                          <button
                            type="button"
                            onClick={() => setFullMarkdown(null)}
                            className="rounded-lg border border-borderSubtle px-2 py-1 text-meta ui-hover-surface"
                          >
                            بستن
                          </button>
                        </div>
                        <Markdown content={fullMarkdown} className="text-sm leading-8" />
                      </div>
                    ) : articleLoading ? (
                      <Skeleton className="h-48 w-full" />
                    ) : article ? (
                      <div className="space-y-4">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <h3 className="text-base font-bold text-ink">
                            ماده {fa(article.article_no)}{article.title ? ` — ${article.title}` : ''}
                          </h3>
                          <div className="flex items-center gap-2">
                            {article.page != null && <Badge variant="neutral">صفحه {fa(article.page)}</Badge>}
                            <button
                              type="button"
                              onClick={loadSentences}
                              className="rounded-lg border border-borderSubtle px-2 py-1 text-meta ui-hover-surface"
                            >
                              تقسیم جمله
                            </button>
                          </div>
                        </div>
                        <Markdown content={article.text} className="text-sm leading-8" />

                        {article.notes?.length > 0 && (
                          <div className="space-y-2">
                            <h4 className="text-sm font-semibold text-ink">تبصره‌ها</h4>
                            {article.notes.map((note, index) => (
                              <div key={index} className="rounded-lg bg-surfaceMuted p-3">
                                <div className="mb-1 flex items-center gap-2 text-meta text-muted">
                                  <b className="text-ink">تبصره {note.note_no != null ? fa(note.note_no) : ''}</b>
                                  {note.page != null && <span>صفحه {fa(note.page)}</span>}
                                </div>
                                <Markdown content={note.text} className="text-sm leading-7" />
                              </div>
                            ))}
                          </div>
                        )}

                        {article.clauses?.length > 0 && (
                          <div className="space-y-2">
                            <h4 className="text-sm font-semibold text-ink">بندها</h4>
                            {article.clauses.map((clause, index) => (
                              <div key={index} className="rounded-lg border border-borderSubtle p-3 text-sm text-subtle">
                                <b className="text-ink">بند {clause.clause_no != null ? fa(clause.clause_no) : index + 1}:</b>
                                <Markdown content={clause.text} className="mt-1 text-sm leading-7" />
                              </div>
                            ))}
                          </div>
                        )}

                        {article.cross_refs?.length > 0 && (
                          <div className="flex flex-wrap items-center gap-2 text-meta">
                            <span className="text-muted">ارجاع‌ها:</span>
                            {article.cross_refs.map((ref, index) => (
                              <button
                                type="button"
                                key={index}
                                onClick={() => ref.article_no != null && setActiveArticle(ref.article_no)}
                                className="rounded-full bg-kntu-navy/10 px-2 py-0.5 text-kntu-navy dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight"
                              >
                                ماده {ref.article_no != null ? fa(ref.article_no) : ref.raw}
                              </button>
                            ))}
                          </div>
                        )}

                        {sentences && (
                          <div className="rounded-xl border border-borderSubtle p-3">
                            <div className="mb-2 flex items-center justify-between text-sm font-semibold text-ink">
                              <span>جمله‌ها ({fa(sentences.count)})</span>
                              <button type="button" onClick={() => setSentences(null)} aria-label="بستن جمله‌ها">
                                <XMarkIcon className="h-4 w-4 text-muted" />
                              </button>
                            </div>
                            <ol className="space-y-1 text-sm leading-7 text-subtle">
                              {sentences.sentences.map((item, index) => (
                                <li key={index} className="flex gap-2">
                                  <span className="shrink-0 text-meta text-muted">{fa(index + 1)}.</span>
                                  <span>{item.text}</span>
                                </li>
                              ))}
                            </ol>
                          </div>
                        )}
                      </div>
                    ) : outlineText ? (
                      <div className="space-y-4">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <h3 className="text-base font-bold text-ink">
                            {outlineText.title || 'بخش سند'}
                          </h3>
                          {outlineText.page != null && (
                            <Badge variant="neutral">صفحه {fa(outlineText.page)}</Badge>
                          )}
                        </div>
                        <Markdown content={outlineText.text} className="text-sm leading-8" />
                      </div>
                    ) : (
                      <EmptyState
                        compact
                        icon={DocumentMagnifyingGlassIcon}
                        title="بخشی انتخاب نشده"
                        description="از فهرست سمت راست یک بخش یا متن انتخاب کنید، یا «متن کامل» را بزنید."
                      />
                    )}
                  </div>
                </div>
              </div>
            )}
          </section>
        </div>
      </ContentContainer>
    </>
  )
}
