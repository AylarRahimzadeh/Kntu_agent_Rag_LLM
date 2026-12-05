import { useCallback, useEffect, useRef, useState } from 'react'
import {
  ChatBubbleLeftRightIcon,
  ArrowDownIcon,
  CheckCircleIcon,
  XCircleIcon,
  InformationCircleIcon,
} from '@heroicons/react/24/outline'
import MessageBubble from './MessageBubble'
import SuggestedQuestions from './SuggestedQuestions'
import { SkeletonChat } from '../ui/Skeleton'
import { usePrefersReducedMotion } from '../../hooks/usePrefersReducedMotion'

// How close to the bottom (px) the user must be for auto-scroll to "stick".
const STICK_THRESHOLD = 80

// Shown only when the suggested-questions endpoint returns nothing, so the
// empty state always has a useful starting point (no fake statistics).
const FALLBACK_SUGGESTIONS = [
  { prompt_text: 'شرایط مهمانی و انتقال به دانشگاه دیگر در مقطع کارشناسی چیست؟', category: 'انتقال' },
  { prompt_text: 'حداقل و حداکثر واحدهای مجاز در هر نیمسال چقدر است؟', category: 'انتخاب واحد' },
  { prompt_text: 'شرایط حذف اضطراری درس و بازگشت شهریه چگونه است؟', category: 'شهریه' },
  { prompt_text: 'آیین‌نامهٔ تشویق دانشجویان نمونه چگونه اجرا می‌شود؟', category: 'دانشجوی نمونه' },
]

const GOOD_EXAMPLE = 'شرایط مهمانی و انتقال به دانشگاه دیگر در مقطع کارشناسی چیست؟'
const VAGUE_EXAMPLE = 'انتقال؟'

function EmptyWorkspace({ suggested, onPick }) {
  const items = Array.isArray(suggested) && suggested.length ? suggested : FALLBACK_SUGGESTIONS

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-5 px-4 py-6 sm:px-6">
      <div className="flex flex-col items-center text-center">
        <div className="mb-3 flex h-16 w-16 items-center justify-center rounded-2xl bg-kntu-navy/5 dark:bg-kntu-navyLight/10">
          <ChatBubbleLeftRightIcon className="h-8 w-8 text-kntu-navy dark:text-kntu-navyLight" aria-hidden="true" />
        </div>
        <h2 className="text-page-title text-ink">سلام! چه چیزی دربارهٔ مقررات آموزشی می‌خواهید بدانید؟</h2>
        <p className="mt-2 max-w-xl text-body text-muted">
          پاسخ‌ها از آیین‌نامه‌ها و مصوبات رسمی دانشگاه استخراج و همراه با منبع ارائه می‌شوند.
        </p>
      </div>

      <SuggestedQuestions questions={items} onPick={onPick} max={4} />

      <section aria-labelledby="how-to-ask" className="space-y-3">
        <h3 id="how-to-ask" className="text-section text-ink">چطور بپرسیم؟</h3>
        <div className="grid gap-3 sm:grid-cols-2">
          <button
            type="button"
            onClick={() => onPick?.(GOOD_EXAMPLE)}
            className="rounded-xl border border-success/30 bg-success/5 p-3 text-start ui-hover-border ui-press"
          >
            <span className="flex items-center gap-1.5 text-meta font-semibold text-success">
              <CheckCircleIcon className="h-4 w-4" aria-hidden="true" />
              پرسش دقیق
            </span>
            <span className="mt-1 block text-sm leading-relaxed text-subtle">{GOOD_EXAMPLE}</span>
            <span className="mt-1 block text-meta text-muted">موضوع، مقطع و سال را مشخص کنید؛ برای ارسال کلیک کنید.</span>
          </button>

          <div className="rounded-xl border border-border bg-surfaceSubtle p-3 text-start">
            <span className="flex items-center gap-1.5 text-meta font-semibold text-muted">
              <XCircleIcon className="h-4 w-4" aria-hidden="true" />
              پرسش مبهم
            </span>
            <span className="mt-1 block text-sm leading-relaxed text-muted line-through decoration-border">{VAGUE_EXAMPLE}</span>
            <span className="mt-1 block text-meta text-muted">پرسش کوتاه و بی‌جزئیات، منبع نامرتبط برمی‌گرداند.</span>
          </div>
        </div>
      </section>

      <p className="flex items-start gap-2 rounded-xl border border-borderSubtle bg-surface px-3 py-2.5 text-meta leading-relaxed text-muted">
        <InformationCircleIcon className="mt-0.5 h-4 w-4 flex-shrink-0" aria-hidden="true" />
        این دستیار فقط دربارهٔ آیین‌نامه‌ها و مقررات آموزشی پاسخ می‌دهد. پاسخ‌ها راهنمای شماست و جایگزین
        متن رسمی مصوبه یا نظر آموزش دانشکده نیست.
      </p>
    </div>
  )
}

export default function ChatWindow({ messages, isLoading, suggested, onPick, onCitation }) {
  const scrollRef = useRef(null)
  const reduceMotion = usePrefersReducedMotion()
  // Whether new content should auto-scroll. True while the user is near the
  // bottom; flips to false as soon as they scroll up, so a streaming answer
  // never yanks them back down. Resumes when they scroll near the bottom again.
  const stickRef = useRef(true)
  const [showJump, setShowJump] = useState(false)

  const handleScroll = useCallback(() => {
    const element = scrollRef.current
    if (!element) return
    const distance = element.scrollHeight - element.scrollTop - element.clientHeight
    const stuck = distance < STICK_THRESHOLD
    stickRef.current = stuck
    setShowJump(!stuck)
  }, [])

  useEffect(() => {
    const element = scrollRef.current
    if (!element) return
    if (!messages.length) {
      // Never auto-scroll the empty workspace to its bottom.
      element.scrollTop = 0
      stickRef.current = true
      setShowJump(false)
      return
    }
    if (!stickRef.current) return
    element.scrollTop = element.scrollHeight
  }, [messages, isLoading])

  const jumpToBottom = () => {
    const element = scrollRef.current
    if (!element) return
    stickRef.current = true
    setShowJump(false)
    element.scrollTo({ top: element.scrollHeight, behavior: reduceMotion ? 'auto' : 'smooth' })
  }

  if (!messages.length && isLoading) {
    return (
      <div className="min-h-0 flex-1 overflow-y-auto p-4 sm:p-6">
        <SkeletonChat className="mx-auto max-w-3xl" messages={3} />
      </div>
    )
  }

  if (!messages.length && !isLoading) {
    return (
      <div ref={scrollRef} onScroll={handleScroll} data-chat-scroll className="min-h-0 flex-1 overflow-y-auto">
        <EmptyWorkspace suggested={suggested} onPick={onPick} />
      </div>
    )
  }

  // Attach the question that produced each answer, so "save answer" stores a
  // meaningful title instead of a generic placeholder.
  let lastQuestion = ''
  const rows = messages.map((message, index) => {
    if (message.role === 'user') lastQuestion = message.content
    return (
      <MessageBubble
        key={message.id}
        message={message}
        isLast={index === messages.length - 1}
        question={message.role === 'assistant' ? lastQuestion : undefined}
        onCitation={onCitation}
      />
    )
  })

  return (
    <div className="relative min-h-0 flex-1 overflow-hidden">
      <div ref={scrollRef} onScroll={handleScroll} data-chat-scroll className="h-full overflow-y-auto p-4 sm:p-6">
        <div className="mx-auto max-w-3xl space-y-4">
          {rows}
        </div>
      </div>

      {showJump && (
        <button
          type="button"
          onClick={jumpToBottom}
          className="absolute bottom-4 left-1/2 z-10 inline-flex min-h-[44px] -translate-x-1/2 items-center gap-1.5 rounded-full border border-border bg-surface px-4 py-2 text-meta font-medium text-ink shadow-cardHover ui-hover-surface ui-press"
        >
          <ArrowDownIcon className="h-4 w-4" aria-hidden="true" />
          برو به آخر
        </button>
      )}
    </div>
  )
}
