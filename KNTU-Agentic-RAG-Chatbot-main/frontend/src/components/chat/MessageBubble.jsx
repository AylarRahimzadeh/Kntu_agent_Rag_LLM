import { useEffect, useState } from 'react'
import { motion } from 'motion/react'
import {
  ClipboardDocumentIcon,
  CheckIcon,
  ArrowPathIcon,
  HandThumbUpIcon,
  HandThumbDownIcon,
  BookmarkIcon,
  FlagIcon,
  PencilSquareIcon,
  ArrowDownTrayIcon,
  StopIcon,
  InformationCircleIcon,
  BookOpenIcon,
} from '@heroicons/react/24/outline'
import {
  HandThumbUpIcon as ThumbUpSolid,
  HandThumbDownIcon as ThumbDownSolid,
} from '@heroicons/react/24/solid'
import Markdown from '../ui/Markdown'
import SourceCard from './SourceCard'
import FormAttachments from './FormAttachments'
import AgentSteps from './AgentSteps'
import GenerationStepper from './GenerationStepper'
import DropdownMenu from '../ui/DropdownMenu'
import Modal from '../ui/Modal'
import Button from '../ui/Button'
import Num from '../ui/Num'
import Field, { Textarea } from '../ui/Field'
import { useChat } from '../../context/ChatContext'
import { useToast } from '../../context/ToastContext'
import * as authService from '../../services/authService'
import { copyText, downloadTextFile, safeFilename } from '../../utils/chatExport'

const FEEDBACK_REASONS = [
  { id: 'incomplete', label: 'ناقص است' },
  { id: 'irrelevant-source', label: 'منبع نامربوط' },
  { id: 'outdated', label: 'قدیمی است' },
  { id: 'unclear', label: 'نامفهوم است' },
]

const reasonKey = (messageId) => `kntu_feedback_reason_${messageId}`
const reportKey = (messageId) => `kntu_reported_${messageId}`

function readReason(messageId) {
  try {
    return localStorage.getItem(reasonKey(messageId)) || null
  } catch {
    return null
  }
}

function buildBasis(sources) {
  const seen = new Set()
  const basis = []
  for (const source of sources || []) {
    const title = source.regulation_title || source.doc_name
    const year = source.regulation_year
    const key = `${title}|${year || ''}`
    if (!title || seen.has(key)) continue
    seen.add(key)
    basis.push({ title, year, isCurrent: source.is_current !== false })
  }
  return basis
}

export default function MessageBubble({ message, isLast, question, onCitation }) {
  const isUser = message.role === 'user'
  const { setFeedback, regenerate, streamingId, editAndResend } = useChat()
  const toast = useToast()
  const [copied, setCopied] = useState(false)
  // Collapsed by default: the answer must be the first thing visible when a
  // turn completes. The source counter and the dedicated sources rail keep
  // citations one click away.
  const [sourcesOpen, setSourcesOpen] = useState(false)
  const [highlight, setHighlight] = useState(null) // { n, ts } for clicked citation
  const [reasonOpen, setReasonOpen] = useState(false)
  const [feedbackReason, setFeedbackReason] = useState(() => readReason(message.id))
  const [editOpen, setEditOpen] = useState(false)
  const [editText, setEditText] = useState('')
  const [editLoading, setEditLoading] = useState(false)

  const isStreaming = message.streaming
  const busy = streamingId != null
  const turnStatus = message.status || message.turn_status || 'complete'
  const hasContent = Boolean((message.content || '').trim())
  const canFeedback = !isStreaming && turnStatus === 'complete' && hasContent

  // The temporary assistant id is replaced by the server id after `meta`;
  // re-read any stored reason so the UI stays consistent.
  useEffect(() => {
    setFeedbackReason(readReason(message.id))
  }, [message.id])

  const handleCopy = async () => {
    try {
      await copyText(message.content)
      setCopied(true)
      toast.success('پاسخ کپی شد')
      setTimeout(() => setCopied(false), 1500)
    } catch {
      toast.error('کپی ناموفق بود')
    }
  }

  const handleCitation = (n) => {
    setSourcesOpen(true)
    setHighlight({ n, ts: Date.now() }) // ts forces re-trigger on repeat clicks
    onCitation?.(n, message)
  }

  const handleFeedback = (value) => {
    if (!canFeedback) return
    if (message.feedback === value) {
      setFeedback(message.id, value)
      setReasonOpen(false)
      return
    }
    setFeedback(message.id, value)
    setReasonOpen(value === 'down')
  }

  const saveReason = (reason) => {
    try {
      localStorage.setItem(reasonKey(message.id), reason)
    } catch { /* storage may be unavailable */ }
    setFeedbackReason(reason)
    setReasonOpen(false)
    toast.success('دلیل شما ثبت شد. ممنون از بازخوردتان.')
  }

  const handleSave = async () => {
    try {
      await authService.saveAnswer({
        question: question || 'پرسش دانشجو',
        answer: message.content,
        sources: message.sources,
      })
      toast.success('پاسخ در «پاسخ‌های ذخیره‌شده» نشان شد.')
    } catch {
      toast.error('نشان‌کردن پاسخ با خطا مواجه شد.')
    }
  }

  const handleReport = () => {
    try {
      localStorage.setItem(reportKey(message.id), new Date().toISOString())
    } catch { /* storage may be unavailable */ }
    toast.success('گزارش این پاسخ ثبت شد و برای بررسی در دسترس است.')
  }

  const handleDownload = () => {
    downloadTextFile(`${safeFilename(question || 'پاسخ', 'پاسخ')}.md`, message.content || '', 'text/markdown;charset=utf-8')
    toast.success('فایل پاسخ دانلود شد')
  }

  const submitEdit = async () => {
    const text = editText.trim()
    if (!text) return
    setEditLoading(true)
    try {
      await editAndResend(message.id, text)
      setEditOpen(false)
      toast.success('پرسش ویرایش و دوباره ارسال شد')
    } catch {
      toast.error('ارسال دوباره ناموفق بود')
    } finally {
      setEditLoading(false)
    }
  }

  if (isUser) {
    return (
      <>
        <motion.div
          initial={{ opacity: 0, y: 10, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 0.2, ease: 'easeOut' }}
          className="flex justify-start"
        >
          <div className="max-w-[90%] sm:max-w-[80%]">
            <div className="whitespace-pre-wrap rounded-2xl rounded-tl-sm bg-kntu-navy px-4 py-3 text-chat text-white shadow-sm dark:bg-kntu-navy">
              {message.content}
            </div>
            <div className="mt-1.5 flex items-center gap-1 px-1" role="group" aria-label="اکشن‌های پرسش">
              <button
                type="button"
                onClick={handleCopy}
                title="کپی پرسش"
                aria-label="کپی پرسش"
                className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-muted ui-hover-icon ui-press"
              >
                {copied
                  ? <CheckIcon className="h-[18px] w-[18px] text-success" aria-hidden="true" />
                  : <ClipboardDocumentIcon className="h-[18px] w-[18px]" aria-hidden="true" />}
              </button>
              <button
                type="button"
                onClick={() => { setEditText(message.content); setEditOpen(true) }}
                title="ویرایش و ارسال دوباره"
                aria-label="ویرایش و ارسال دوبارهٔ پرسش"
                className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-muted ui-hover-icon ui-press"
              >
                <PencilSquareIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              </button>
            </div>
          </div>
        </motion.div>

        <Modal
          open={editOpen}
          onClose={() => setEditOpen(false)}
          title="ویرایش پرسش"
          description="پرسش اصلاح‌شده جای پاسخ‌های بعد از این پرسش را در نمای فعلی می‌گیرد."
          footer={
            <>
              <Button variant="ghost" onClick={() => setEditOpen(false)}>انصراف</Button>
              <Button onClick={submitEdit} loading={editLoading} disabled={!editText.trim()}>
                ارسال دوباره
              </Button>
            </>
          }
        >
          <Field label="متن پرسش" hint="هر چه دقیق‌تر بپرسید، منبع مرتبط‌تری بازیابی می‌شود.">
            <Textarea
              value={editText}
              onChange={(event) => setEditText(event.target.value)}
              rows={4}
              data-autofocus
              onKeyDown={(event) => {
                if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) submitEdit()
              }}
            />
          </Field>
        </Modal>
      </>
    )
  }

  // Never render an empty assistant bubble after reload (Phase 3).
  if (!hasContent && !isStreaming) return null

  const hasSources = message.sources?.length > 0
  const noSources = Array.isArray(message.sources) && message.sources.length === 0
  const basis = buildBasis(message.sources)

  const messageMenu = [
    {
      label: 'ذخیره در پاسخ‌های نشان‌شده',
      icon: BookmarkIcon,
      onClick: handleSave,
    },
    {
      label: 'دانلود پاسخ (Markdown)',
      icon: ArrowDownTrayIcon,
      onClick: handleDownload,
    },
    { separator: true },
    {
      label: 'گزارش پاسخ',
      icon: FlagIcon,
      onClick: handleReport,
    },
  ]

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
      className="flex justify-end"
    >
      <div className="w-full min-w-0 max-w-[95%] sm:max-w-[85%]">
        <div className="rounded-2xl rounded-tr-sm border border-borderSubtle border-s-4 border-s-kntu-navy bg-surface px-4 py-3 text-ink shadow-sm dark:border-s-kntu-navyLight">
          {/* Per-message mock badge — persisted per turn, so reloaded history
              is as unmistakable as the live banner on ChatPage. */}
          {message.mock === true && (
            <p className="mb-2 inline-block rounded-lg border border-kntu-orange/40 bg-kntu-orange/10 px-2 py-0.5 text-meta font-medium text-kntu-orange">
              حالت نمایشی (Mock) — پاسخ موتور واقعی نیست
            </p>
          )}

          {turnStatus === 'cancelled' && (
            <p className="mb-2 inline-flex items-center gap-1.5 rounded-lg bg-surfaceMuted px-2 py-0.5 text-meta font-medium text-muted">
              <StopIcon className="h-3.5 w-3.5" aria-hidden="true" />
              تولید پاسخ متوقف شد؛ متن بالا ناقص است
            </p>
          )}

          {turnStatus === 'partial' && (
            <p className="mb-2 inline-flex items-center gap-1.5 rounded-lg border border-warning/40 bg-warning/10 px-2 py-0.5 text-meta font-medium text-warning">
              <InformationCircleIcon className="h-3.5 w-3.5" aria-hidden="true" />
              پاسخ ناقص است (تولید با خطا متوقف شد)
            </p>
          )}

          {message.truncated === true && (
            <p className="mb-2 inline-flex items-center gap-1.5 rounded-lg border border-warning/40 bg-warning/10 px-2 py-0.5 text-meta font-medium text-warning">
              <InformationCircleIcon className="h-3.5 w-3.5" aria-hidden="true" />
              پاسخ ممکن است ناقص باشد (به سقف طول پاسخ رسید)
            </p>
          )}

          {turnStatus === 'failed' && (
            <p className="mb-2 inline-flex items-center gap-1.5 rounded-lg border border-danger/40 bg-danger/10 px-2 py-0.5 text-meta font-medium text-danger">
              <InformationCircleIcon className="h-3.5 w-3.5" aria-hidden="true" />
              تولید پاسخ ناموفق بود
            </p>
          )}

          {turnStatus === 'unknown' && (
            <p className="mb-2 inline-flex items-center gap-1.5 rounded-lg bg-surfaceMuted px-2 py-0.5 text-meta font-medium text-muted">
              <InformationCircleIcon className="h-3.5 w-3.5" aria-hidden="true" />
              وضعیت این پاسخ در تاریخچه ثبت نشده است
            </p>
          )}

          {/* 1) Live processing stages — only while the answer is being produced. */}
          {isStreaming && <GenerationStepper phase={message.phase} sources={message.sources} />}

          {/* 2) Answer — ALWAYS above the sources, so expanding the sources never
                 pushes the answer down out of view. */}
          {isStreaming ? (
            message.phase === 'streaming' ? (
              <div className="mt-3 border-t border-borderSubtle pt-3">
                <Markdown content={message.content} className="text-chat" onCitation={handleCitation} />
                <span className="mr-0.5 inline-block h-4 w-2 animate-pulse rounded-sm bg-kntu-navy align-text-bottom dark:bg-kntu-navyLight" />
              </div>
            ) : message.phase === 'synthesizing' ? (
              <div className="mt-3 space-y-2 border-t border-borderSubtle pt-3" aria-hidden="true">
                <div className="h-3 w-[92%] animate-pulse rounded bg-surfaceMuted" />
                <div className="h-3 w-[78%] animate-pulse rounded bg-surfaceMuted" />
                <div className="h-3 w-[85%] animate-pulse rounded bg-surfaceMuted" />
              </div>
            ) : null
          ) : (
            <Markdown content={message.content} className="text-chat" onCitation={handleCitation} />
          )}

          {/* 2.5) Deterministic form attachments / offers for this answer. */}
          {!isStreaming && (
            <FormAttachments
              attachments={message.attachments || []}
              offers={message.form_offers || []}
            />
          )}

          {/* 3) Guaranteed regulation basis — a compact one-line bar. */}
          {!isStreaming && basis.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-x-2 gap-y-1 rounded-lg bg-surfaceSubtle px-2.5 py-1.5 text-meta text-muted">
              <span className="inline-flex items-center gap-1 font-semibold text-kntu-navy dark:text-kntu-navyLight">
                <BookOpenIcon className="h-3.5 w-3.5" aria-hidden="true" />
                مبنای پاسخ
              </span>
              <span aria-hidden="true">·</span>
              {basis.map((item, index) => (
                <span key={`${item.title}-${item.year}-${index}`} className="inline-flex items-center gap-1">
                  <span className="text-subtle">{item.title}</span>
                  {item.year ? <span>(مصوب <Num value={item.year} />)</span> : <span>(سال نامشخص)</span>}
                  {item.isCurrent === false && <span className="text-warning">— نسخه قدیمی</span>}
                  {index < basis.length - 1 && <span aria-hidden="true">،</span>}
                </span>
              ))}
            </div>
          )}

          {/* 4) No-source state: an explicit answer, not a silent empty card. */}
          {!isStreaming && noSources && !(message.attachments?.length > 0) && (
            <div className="mt-3 flex gap-2 rounded-lg border border-dashed border-border bg-surfaceSubtle px-3 py-2 text-meta leading-relaxed text-muted">
              <InformationCircleIcon className="mt-0.5 h-4 w-4 flex-shrink-0" aria-hidden="true" />
              <p>
                برای این پرسش منبع رسمی قابل استنادی پیدا نشد؛ پاسخ بالا جایگزین متن مصوبه نیست.
                پرسش را با جزئیات بیشتری (نام آیین‌نامه، سال، مقطع یا دانشکده) دوباره مطرح کنید.
              </p>
            </div>
          )}

          {/* 5) Retrieved sources — below the answer, default open for the latest turn. */}
          {hasSources && (
            <div className="mt-3 border-t border-borderSubtle pt-3">
              <SourceCard
                sources={message.sources}
                open={sourcesOpen}
                onToggle={() => setSourcesOpen((value) => !value)}
                highlight={highlight}
              />
            </div>
          )}
        </div>

        {!isStreaming && (
          <>
            <AgentSteps steps={message.agent_steps} />

            {/* Action toolbar — always visible (never hover-only on touch). */}
            <div className="mt-1.5 flex flex-wrap items-center gap-1 px-1" role="group" aria-label="اکشن‌های پاسخ">
              <button
                type="button"
                onClick={handleCopy}
                title="کپی پاسخ"
                aria-label="کپی پاسخ"
                className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-muted ui-hover-icon ui-press"
              >
                {copied
                  ? <CheckIcon className="h-[18px] w-[18px] text-success" aria-hidden="true" />
                  : <ClipboardDocumentIcon className="h-[18px] w-[18px]" aria-hidden="true" />}
              </button>

              {isLast && (
                <button
                  type="button"
                  onClick={() => !busy && regenerate()}
                  disabled={busy}
                  title="تولید دوباره"
                  aria-label="تولید دوبارهٔ پاسخ"
                  className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-muted ui-hover-icon ui-press disabled:opacity-40"
                >
                  <ArrowPathIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                </button>
              )}

              {canFeedback && (
                <>
                  <div className="mx-1 h-4 w-px bg-borderSubtle" aria-hidden="true" />

                  <button
                    type="button"
                    onClick={() => handleFeedback('up')}
                    title="پاسخ مفید بود"
                    aria-label="پاسخ مفید بود"
                    aria-pressed={message.feedback === 'up'}
                    className={`inline-flex h-11 w-11 items-center justify-center rounded-lg transition-colors ${
                      message.feedback === 'up'
                        ? 'bg-success/10 text-success'
                        : 'text-muted ui-hover-row'
                    }`}
                  >
                    {message.feedback === 'up'
                      ? <ThumbUpSolid className="h-[18px] w-[18px]" aria-hidden="true" />
                      : <HandThumbUpIcon className="h-[18px] w-[18px]" aria-hidden="true" />}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleFeedback('down')}
                    title="پاسخ مفید نبود"
                    aria-label="پاسخ مفید نبود"
                    aria-pressed={message.feedback === 'down'}
                    className={`inline-flex h-11 w-11 items-center justify-center rounded-lg transition-colors ${
                      message.feedback === 'down'
                        ? 'bg-danger/10 text-danger'
                        : 'text-muted ui-hover-danger'
                    }`}
                  >
                    {message.feedback === 'down'
                      ? <ThumbDownSolid className="h-[18px] w-[18px]" aria-hidden="true" />
                      : <HandThumbDownIcon className="h-[18px] w-[18px]" aria-hidden="true" />}
                  </button>
                </>
              )}

              <DropdownMenu items={messageMenu} label="اکشن‌های بیشتر پاسخ" />
            </div>

            {reasonOpen && message.feedback === 'down' && (
              <div
                role="group"
                aria-label="دلیل نارضایتی از پاسخ"
                className="mt-1 rounded-lg border border-borderSubtle bg-surfaceSubtle p-2"
              >
                <p className="mb-1.5 text-meta text-muted">چه چیزی خوب نبود؟</p>
                <div className="flex flex-wrap gap-1.5">
                  {FEEDBACK_REASONS.map((reason) => (
                    <button
                      key={reason.id}
                      type="button"
                      aria-pressed={feedbackReason === reason.id}
                      onClick={() => saveReason(reason.id)}
                      className={`inline-flex min-h-[44px] items-center rounded-full border px-3 py-2 text-meta ui-press ${
                        feedbackReason === reason.id
                          ? 'border-danger/40 bg-danger/10 text-danger'
                          : 'border-border bg-surface text-subtle ui-hover-border'
                      }`}
                    >
                      {reason.label}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </motion.div>
  )
}
