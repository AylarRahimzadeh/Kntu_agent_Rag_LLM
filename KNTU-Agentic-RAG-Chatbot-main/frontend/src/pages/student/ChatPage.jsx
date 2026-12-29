import { useEffect, useMemo, useRef, useState } from 'react'
import { useParams, useNavigate, useLocation } from 'react-router-dom'
import {
  PlusIcon,
  PencilSquareIcon,
  TrashIcon,
  BookmarkIcon,
  ChatBubbleLeftRightIcon,
  MagnifyingGlassIcon,
  EllipsisHorizontalIcon,
  DocumentTextIcon,
  ArrowDownTrayIcon,
  PrinterIcon,
  ClipboardDocumentIcon,
  InformationCircleIcon,
} from '@heroicons/react/24/outline'
import { useChat } from '../../context/ChatContext'
import { useToast } from '../../context/ToastContext'
import ChatWindow from '../../components/chat/ChatWindow'
import ChatInputBar from '../../components/chat/ChatInputBar'
import MockBanner from '../../components/chat/MockBanner'
import SourcesPanel from '../../components/chat/SourcesPanel'
import ConversationTranscript from '../../components/chat/ConversationTranscript'
import ConfirmDialog from '../../components/ui/ConfirmDialog'
import Modal from '../../components/ui/Modal'
import Button from '../../components/ui/Button'
import DropdownMenu from '../../components/ui/DropdownMenu'
import Num from '../../components/ui/Num'
import Field, { Input } from '../../components/ui/Field'
import { useMediaQuery } from '../../hooks/useMediaQuery'
import { toPersianDigits } from '../../utils/jalali'
import {
  conversationToMarkdown,
  conversationToText,
  copyText,
  downloadTextFile,
  safeFilename,
} from '../../utils/chatExport'

const PIN_KEY = 'kntu_pinned_sessions'
const HISTORY_COLLAPSED_KEY = 'kntu_chat_history_collapsed'

function readPinned() {
  try {
    const raw = JSON.parse(localStorage.getItem(PIN_KEY) || '[]')
    return new Set(Array.isArray(raw) ? raw.map(String) : [])
  } catch {
    return new Set()
  }
}

function readHistoryCollapsed() {
  try {
    return localStorage.getItem(HISTORY_COLLAPSED_KEY) === '1'
  } catch {
    return false
  }
}

function timeAgo(iso) {
  if (!iso) return ''
  const minutes = Math.floor((Date.now() - new Date(iso).getTime()) / 60000)
  if (minutes < 1) return 'همین الان'
  if (minutes < 60) return `${toPersianDigits(minutes)} دقیقه پیش`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${toPersianDigits(hours)} ساعت پیش`
  return `${toPersianDigits(Math.floor(hours / 24))} روز پیش`
}

function groupSessions(sessions, pinned, query) {
  const needle = query.trim()
  const visible = needle
    ? sessions.filter((session) => (session.title || 'گفتگوی بدون عنوان').includes(needle))
    : sessions

  const byDate = (session) =>
    new Date(session.updated_at || session.created_at || 0).getTime()

  const pinnedItems = visible
    .filter((session) => pinned.has(String(session.id)))
    .sort((a, b) => byDate(b) - byDate(a))

  const rest = visible
    .filter((session) => !pinned.has(String(session.id)))
    .sort((a, b) => byDate(b) - byDate(a))

  const now = new Date()
  const startToday = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const groups = { today: [], yesterday: [], week: [], older: [] }

  rest.forEach((session) => {
    const date = new Date(session.updated_at || session.created_at)
    const day = new Date(date.getFullYear(), date.getMonth(), date.getDate())
    const diff = Math.round((startToday - day) / 86400000)
    if (diff <= 0) groups.today.push(session)
    else if (diff === 1) groups.yesterday.push(session)
    else if (diff <= 7) groups.week.push(session)
    else groups.older.push(session)
  })

  return [
    { key: 'pinned', label: 'سنجاق‌شده', items: pinnedItems },
    { key: 'today', label: 'امروز', items: groups.today },
    { key: 'yesterday', label: 'دیروز', items: groups.yesterday },
    { key: 'week', label: '۷ روز گذشته', items: groups.week },
    { key: 'older', label: 'قدیمی‌تر', items: groups.older },
  ].filter((group) => group.items.length)
}

export default function ChatPage({ basePath = '/chat', adminMode = false }) {
  const { sessionId } = useParams()
  const navigate = useNavigate()
  const location = useLocation()
  const toast = useToast()
  const {
    messages, isLoading, currentSessionId, streamingId, pendingMode, suggested,
    sessions, chatMode, sendMessage, stopGeneration, loadSession, startNewSession,
    loadSessions, renameSession, deleteSession, loadSuggested, loadChatMode,
  } = useChat()

  const isXl = useMediaQuery('(min-width: 1280px)')
  const isLg = useMediaQuery('(min-width: 1024px)')
  const isSm = useMediaQuery('(min-width: 640px)')

  const [panelOpen, setPanelOpen] = useState(false)
  const [historyCollapsed, setHistoryCollapsed] = useState(readHistoryCollapsed)
  const [search, setSearch] = useState('')
  const [pinned, setPinned] = useState(readPinned)
  const [renameTarget, setRenameTarget] = useState(null)
  const [renameValue, setRenameValue] = useState('')
  const [renameLoading, setRenameLoading] = useState(false)
  const [deleteId, setDeleteId] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [sourcesOpen, setSourcesOpen] = useState(false)   // sheet below xl
  const [showSources, setShowSources] = useState(true)    // inline rail at xl
  const [sourcesMessageId, setSourcesMessageId] = useState(null)
  const [sourcesHighlight, setSourcesHighlight] = useState(null)
  // After sending from a brand-new chat, the route is updated to
  // `${basePath}/:id` while the in-memory turn is already live (or was just
  // stopped). Reloading the session at that moment would replace the
  // streamed/stopped turn with the server's older history, so skip exactly one
  // load for that id.
  const skipLoadRef = useRef(null)
  // A dashboard suggestion can open /chat with `state.prefill`. Send it once,
  // then clear the router state so a refresh or back-navigation never submits
  // the same question twice (StrictMode re-runs the effect once in dev).
  const prefillSentRef = useRef(false)
  // Guards the post-send navigation: if the user starts a new chat, opens
  // another session or deletes the active one while a turn is streaming, the
  // finished send must not yank them back to the old session.
  const chatEpochRef = useRef(0)
  const routeSessionRef = useRef(sessionId)
  routeSessionRef.current = sessionId

  useEffect(() => {
    loadSessions().catch(() => { /* sidebar keeps its last known list */ })
    loadSuggested()
    loadChatMode()
    // The answering-core toggle is an admin setting; refresh it while the
    // workspace is open so the badge can never drift from the live engine.
    const timer = setInterval(loadChatMode, 15000)
    return () => clearInterval(timer)
  }, [loadSessions, loadSuggested, loadChatMode])

  useEffect(() => {
    if (sessionId) {
      const id = Number(sessionId)
      if (skipLoadRef.current === id) {
        skipLoadRef.current = null
        return
      }
      loadSession(id).catch(() => {
        toast.error('بارگذاری گفتگو ناموفق بود')
      })
    } else {
      startNewSession()
    }
  }, [sessionId, loadSession, startNewSession, toast])

  // Keep only the surface that matches the current breakpoint: the inline rail
  // at xl, the bottom sheet below it.
  useEffect(() => {
    if (isXl) setSourcesOpen(false)
  }, [isXl])

  const activeId = sessionId ? Number(sessionId) : currentSessionId
  const activeSession = sessions.find((session) => String(session.id) === String(activeId))

  const latestAssistant = useMemo(
    () => [...messages].reverse().find((message) => message.role === 'assistant'),
    [messages]
  )
  const panelMessage = messages.find((message) => message.id === sourcesMessageId)
  const panelSources = (panelMessage || latestAssistant)?.sources || []

  const title = activeSession?.title || (messages.length ? 'گفتگوی بدون عنوان' : 'گفتگوی جدید')
  const streaming = streamingId != null
  const sourceCount = latestAssistant?.sources?.length || 0
  const agenticOn = chatMode == null ? null : !!chatMode.agentic_v2_enabled

  const grouped = groupSessions(sessions, pinned, search)

  const handleSend = async (question) => {
    const epoch = chatEpochRef.current
    try {
      const newId = await sendMessage(question)
      if (
        !sessionId &&
        newId &&
        epoch === chatEpochRef.current &&
        !routeSessionRef.current
      ) {
        skipLoadRef.current = Number(newId)
        navigate(`${basePath}/${newId}`, { replace: true })
      }
    } catch {
      toast.error('ارسال پرسش ناموفق بود. دوباره تلاش کنید.')
    }
  }

  const handleNewChat = () => {
    chatEpochRef.current += 1
    startNewSession()
    setPanelOpen(false)
    navigate(basePath, { replace: true })
  }

  const toggleHistory = () => {
    setHistoryCollapsed((previous) => {
      const next = !previous
      try { localStorage.setItem(HISTORY_COLLAPSED_KEY, next ? '1' : '0') } catch { /* ignore */ }
      return next
    })
  }

  // Dashboard → chat hand-off (roadmap 1.2): a suggested question arrives in
  // router state instead of the URL, is sent once, and the state is cleared.
  // The send is deferred one tick on purpose: the mount effect above calls
  // startNewSession(), and React StrictMode runs effects twice in dev — sending
  // synchronously would let the second clear wipe the bubbles we just appended.
  useEffect(() => {
    const question =
      typeof location.state?.prefill === 'string' ? location.state.prefill.trim() : ''
    if (!question || prefillSentRef.current) return
    prefillSentRef.current = true
    navigate(basePath, { replace: true, state: null })
    // No cleanup on purpose: StrictMode's simulated unmount must not cancel
    // the hand-off, and a real unmount within one tick is not a scenario worth
    // keeping a pending question for.
    window.setTimeout(() => handleSend(question), 0)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.state])

  const togglePin = (session) => {
    const key = String(session.id)
    setPinned((previous) => {
      const next = new Set(previous)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      try { localStorage.setItem(PIN_KEY, JSON.stringify([...next])) } catch { /* ignore */ }
      return next
    })
  }

  const askRename = (session) => {
    setRenameTarget(session)
    setRenameValue(session.title || '')
  }

  const saveRename = async () => {
    if (!renameTarget) return
    const nextTitle = renameValue.trim()
    if (!nextTitle) return
    setRenameLoading(true)
    try {
      await renameSession(renameTarget.id, nextTitle)
      toast.success('عنوان گفتگو تغییر کرد')
      setRenameTarget(null)
    } catch {
      toast.error('تغییر عنوان ناموفق بود')
    } finally {
      setRenameLoading(false)
    }
  }

  const confirmDelete = async () => {
    setDeleting(true)
    try {
      await deleteSession(deleteId)
      toast.success('گفتگو حذف شد')
      if (String(deleteId) === String(activeId)) {
        chatEpochRef.current += 1
        navigate(basePath, { replace: true })
      }
    } catch {
      toast.error('حذف ناموفق بود')
    } finally {
      setDeleting(false)
      setDeleteId(null)
    }
  }

  const handleSourcesToggle = () => {
    setSourcesHighlight(null)
    setSourcesMessageId(latestAssistant?.id || null)
    if (isXl) setShowSources((value) => !value)
    else setSourcesOpen(true)
  }

  const handleCitation = (number, message) => {
    setSourcesMessageId(message.id)
    setSourcesHighlight({ n: number, ts: Date.now() })
    if (isXl) setShowSources(true)
    else setSourcesOpen(true)
  }

  const handleCopyLastAnswer = async () => {
    if (!latestAssistant?.content) return
    try {
      await copyText(latestAssistant.content)
      toast.success('آخرین پاسخ کپی شد')
    } catch {
      toast.error('کپی ناموفق بود')
    }
  }

  const handleDownload = (format) => {
    if (!messages.length) return
    const base = safeFilename(title, 'goftogo')
    if (format === 'md') {
      downloadTextFile(`${base}.md`, conversationToMarkdown(title, messages), 'text/markdown;charset=utf-8')
    } else {
      downloadTextFile(`${base}.txt`, conversationToText(title, messages))
    }
    toast.success('فایل گفتگو دانلود شد')
  }

  const exportMenu = [
    {
      label: 'کپی آخرین پاسخ',
      icon: ClipboardDocumentIcon,
      disabled: !latestAssistant?.content,
      onClick: handleCopyLastAnswer,
    },
    {
      label: 'دانلود گفتگو (Markdown)',
      icon: ArrowDownTrayIcon,
      disabled: !messages.length,
      onClick: () => handleDownload('md'),
    },
    {
      label: 'دانلود گفتگو (متن ساده)',
      icon: DocumentTextIcon,
      disabled: !messages.length,
      onClick: () => handleDownload('txt'),
    },
    { separator: true },
    {
      label: 'چاپ / PDF',
      icon: PrinterIcon,
      disabled: !messages.length,
      onClick: () => window.print(),
    },
  ]

  const moreMenu = [
    // On phones the dedicated export button is hidden; keep the same actions
    // reachable from the more menu so nothing is desktop-only.
    ...(isSm ? [] : exportMenu),
    ...(isSm ? [] : [{ separator: true }]),
    { label: 'گفتگوی جدید', icon: PlusIcon, onClick: handleNewChat },
    {
      label: 'تغییر نام گفتگو',
      icon: PencilSquareIcon,
      disabled: !activeSession,
      onClick: () => activeSession && askRename(activeSession),
    },
    { separator: true },
    {
      label: 'حذف گفتگو',
      icon: TrashIcon,
      danger: true,
      disabled: !activeSession,
      onClick: () => activeSession && setDeleteId(activeSession.id),
    },
  ]

  const sessionList = (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="space-y-2 border-b border-borderSubtle p-3">
        <Button fullWidth icon={PlusIcon} onClick={handleNewChat}>
          گفتگوی جدید
        </Button>
        <div className="relative">
          <MagnifyingGlassIcon
            className="pointer-events-none absolute start-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted"
            aria-hidden="true"
          />
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            aria-label="جستجوی گفتگوها"
            placeholder="جستجوی گفتگو…"
            data-autofocus
            className="h-11 w-full rounded-lg border border-border bg-surfaceSubtle ps-9 pe-3 text-sm text-ink placeholder:text-muted focus:border-transparent focus:outline-none focus:ring-2 focus:ring-kntu-navy dark:focus:ring-kntu-navyLight"
          />
        </div>
      </div>

      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-2">
        {grouped.length === 0 && (
          <p className="px-2 py-8 text-center text-meta leading-relaxed text-muted">
            {search.trim() ? 'گفتگویی با این عنوان پیدا نشد.' : 'هنوز گفتگویی ندارید. اولین پرسش خود را بپرسید.'}
          </p>
        )}

        {grouped.map((group) => (
          <div key={group.key}>
            <p className="mb-1 flex items-center gap-1 px-2 text-meta font-medium text-muted">
              {group.key === 'pinned' && <BookmarkIcon className="h-3 w-3" aria-hidden="true" />}
              {group.label}
            </p>
            <div className="space-y-1">
              {group.items.map((session) => {
                const active = String(session.id) === String(activeId)
                const isPinned = pinned.has(String(session.id))
                return (
                  <div
                    key={session.id}
                    className={`flex items-center gap-0.5 rounded-lg ${
                      active ? 'bg-kntu-navy text-white' : 'text-ink'
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => {
                        chatEpochRef.current += 1
                        navigate(`${basePath}/${session.id}`)
                        setPanelOpen(false)
                      }}
                      className={`flex min-h-[44px] min-w-0 flex-1 flex-col items-start justify-center rounded-lg px-3 py-1.5 text-start ${
                        active ? '' : 'ui-hover-row'
                      }`}
                    >
                      <span className="flex w-full items-center gap-1">
                        {isPinned && (
                          <BookmarkIcon className="h-3 w-3 flex-shrink-0" aria-hidden="true" />
                        )}
                        <span className="truncate text-sm font-medium">
                          {session.title || 'گفتگوی بدون عنوان'}
                        </span>
                      </span>
                      <span className={`text-meta ${active ? 'text-white/70' : 'text-muted'}`}>
                        {timeAgo(session.updated_at || session.created_at)}
                      </span>
                    </button>

                    <DropdownMenu
                      label={`گزینه‌های گفتگو «${session.title || 'بدون عنوان'}»`}
                      icon={EllipsisHorizontalIcon}
                      className={active ? '!text-white/80 hover:!bg-white/10 hover:!text-white' : ''}
                      items={[
                        {
                          label: 'تغییر نام',
                          icon: PencilSquareIcon,
                          onClick: () => askRename(session),
                        },
                        {
                          label: isPinned ? 'برداشتن از سنجاق' : 'سنجاق به بالا',
                          icon: BookmarkIcon,
                          onClick: () => togglePin(session),
                        },
                        { separator: true },
                        {
                          label: 'حذف گفتگو',
                          icon: TrashIcon,
                          danger: true,
                          onClick: () => setDeleteId(session.id),
                        },
                      ]}
                    />
                  </div>
                )
              })}
            </div>
          </div>
        ))}
      </div>
    </div>
  )

  return (
    <div className="flex h-[calc(100vh-4rem)] flex-col print:h-auto">
      <h1 className="sr-only">
        {adminMode ? 'گفتگوی آزمایشی با دستیار آموزشی' : 'گفتگوی هوشمند با دستیار آموزشی'}
      </h1>

      <div className="flex min-h-0 flex-1 overflow-hidden print:hidden">
        {/* Session rail — desktop lg+ */}
        {!historyCollapsed && (
          <aside className="hidden w-60 flex-shrink-0 flex-col border-e border-borderSubtle bg-surface lg:flex">
            {sessionList}
          </aside>
        )}

        {/* Conversation column */}
        <div className="flex min-w-0 flex-1 flex-col overflow-hidden bg-page">
          <header className="flex min-h-[56px] items-center gap-2 border-b border-borderSubtle bg-surface px-2 sm:px-3">
            <button
              type="button"
              onClick={() => (isLg ? toggleHistory() : setPanelOpen(true))}
              aria-label={
                isLg
                  ? historyCollapsed ? 'بازکردن تاریخچهٔ گفتگوها' : 'جمع‌کردن تاریخچهٔ گفتگوها'
                  : 'گفتگوهای پیشین'
              }
              aria-expanded={isLg ? !historyCollapsed : undefined}
              title={
                isLg
                  ? historyCollapsed ? 'بازکردن تاریخچهٔ گفتگوها' : 'جمع‌کردن تاریخچهٔ گفتگوها'
                  : 'گفتگوهای پیشین'
              }
              className="inline-flex h-11 w-11 flex-shrink-0 items-center justify-center rounded-lg text-muted ui-hover-icon ui-press"
            >
              <ChatBubbleLeftRightIcon className="h-5 w-5" aria-hidden="true" />
            </button>

            <div className="min-w-0 flex-1">
              <h2 className="truncate text-base font-semibold text-ink">{title}</h2>
              <div className="flex items-center gap-1.5 whitespace-nowrap text-meta text-muted">
                {agenticOn != null && (
                  <>
                    <span className="inline-flex items-center gap-1">
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${agenticOn ? 'bg-success' : 'bg-muted'}`}
                        aria-hidden="true"
                      />
                      <span className="hidden sm:inline">{agenticOn ? 'عامل‌محور (V2)' : 'کلاسیک'}</span>
                    </span>
                    <span className="hidden sm:inline" aria-hidden="true">·</span>
                  </>
                )}
                <span><Num value={messages.length} /> پیام</span>
              </div>
            </div>

            <button
              type="button"
              onClick={handleSourcesToggle}
              aria-label={`منابع استنادی${sourceCount ? ` — ${toPersianDigits(sourceCount)} منبع` : ''}`}
              aria-expanded={isXl ? showSources : sourcesOpen}
              className="inline-flex h-11 min-w-11 items-center justify-center gap-1.5 rounded-lg border border-border px-2.5 text-sm text-ink ui-hover-surface ui-press sm:px-3"
            >
              <DocumentTextIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              <span className="hidden sm:inline">منابع</span>
              {sourceCount > 0 && (
                <span className="rounded-full bg-kntu-navy/10 px-1.5 text-meta font-bold text-kntu-navy dark:bg-kntu-navyLight/15 dark:text-kntu-navyLight">
                  <Num value={sourceCount} />
                </span>
              )}
            </button>

            <div className="hidden sm:inline-flex">
              <DropdownMenu
                items={exportMenu}
                label="خروجی گفتگو"
                icon={ArrowDownTrayIcon}
              />
            </div>
            <DropdownMenu items={moreMenu} label="گزینه‌های بیشتر گفتگو" />
          </header>

          {adminMode && (
            <div
              data-testid="admin-chat-notice"
              className="flex items-start gap-2 border-b border-borderSubtle bg-surfaceSubtle px-3 py-2 text-meta leading-relaxed text-muted sm:px-4"
            >
              <InformationCircleIcon
                className="mt-0.5 h-4 w-4 flex-shrink-0 text-info"
                aria-hidden="true"
              />
              <span>
                این گفتگو با همان موتور پاسخ‌دهی دانشجویان اجرا می‌شود؛ تغییراتی که در اسناد،
                تنظیمات یا پرسش‌های متداول می‌دهید، اینجا قابل آزمایش و مشاهده است.
              </span>
            </div>
          )}

          {latestAssistant?.mock === true && <MockBanner />}

          <ChatWindow
            key={sessionId || 'new'}
            messages={messages}
            isLoading={isLoading}
            suggested={suggested}
            onPick={handleSend}
            onCitation={handleCitation}
          />

          <ChatInputBar
            onSend={handleSend}
            disabled={isLoading}
            streaming={streaming || pendingMode != null}
            onStop={stopGeneration}
          />
        </div>

        {/* Sources rail — desktop xl+ */}
        {showSources && (
          <aside className="hidden w-80 flex-shrink-0 flex-col border-s border-borderSubtle bg-surface xl:flex">
            <SourcesPanel
              sources={panelSources}
              highlight={sourcesHighlight}
              onClose={() => setShowSources(false)}
            />
          </aside>
        )}
      </div>

      {/* Sessions drawer — below lg */}
      <Modal
        open={panelOpen}
        onClose={() => setPanelOpen(false)}
        title="گفتگوهای پیشین"
        placement="start"
        size="sm"
        maxWidth="max-w-xs"
        closeOnBackdrop
        bodyClassName="flex min-h-0 flex-1 flex-col !p-0"
      >
        {sessionList}
      </Modal>

      {/* Sources sheet — below xl */}
      <Modal
        open={sourcesOpen}
        onClose={() => setSourcesOpen(false)}
        title="شواهد و منابع"
        description={panelSources.length
          ? `${toPersianDigits(panelSources.length)} منبع برای پاسخ انتخاب‌شده`
          : 'هنوز منبعی برای این گفتگو ثبت نشده'}
        placement={isLg ? 'end' : 'bottom'}
        size="lg"
        maxWidth={isLg ? 'max-w-md' : undefined}
        className={isLg ? '' : 'h-[75vh]'}
        bodyClassName="min-h-0 flex-1 overflow-hidden !p-0"
      >
        <SourcesPanel sources={panelSources} highlight={sourcesHighlight} showHeader={false} />
      </Modal>

      <Modal
        open={renameTarget != null}
        onClose={() => setRenameTarget(null)}
        title="تغییر نام گفتگو"
        footer={
          <>
            <Button variant="ghost" onClick={() => setRenameTarget(null)}>انصراف</Button>
            <Button onClick={saveRename} loading={renameLoading} disabled={!renameValue.trim()}>
              ذخیره
            </Button>
          </>
        }
      >
        <Field label="عنوان گفتگو" hint="عنوان کوتاه و گویا انتخاب کنید.">
          <Input
            value={renameValue}
            onChange={(event) => setRenameValue(event.target.value)}
            data-autofocus
            onKeyDown={(event) => { if (event.key === 'Enter') saveRename() }}
          />
        </Field>
      </Modal>

      <ConfirmDialog
        open={deleteId != null}
        onClose={() => setDeleteId(null)}
        onConfirm={confirmDelete}
        title="حذف گفتگو"
        message="آیا از حذف این گفتگو مطمئن هستید؟ این عملیات قابل بازگشت نیست."
        confirmLabel="حذف"
        danger
        loading={deleting}
      />

      {/* Print/PDF output — the only block rendered by window.print() */}
      <ConversationTranscript title={title} messages={messages} />
    </div>
  )
}
