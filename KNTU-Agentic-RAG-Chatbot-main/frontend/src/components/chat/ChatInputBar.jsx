import { useRef, useState } from 'react'
import { PaperAirplaneIcon, StopIcon } from '@heroicons/react/24/solid'

/**
 * Composer for the chat workspace (roadmap 1.1).
 *
 * - `streaming` swaps the send button for a real "stop generating" control
 *   (the AbortController lives in ChatContext).
 * - The answering-core status lives in the conversation header, so the
 *   composer stays compact and focused on typing.
 * - The textarea stays editable while an answer streams; only sending is
 *   blocked, so the student can draft the next question.
 */
export default function ChatInputBar({ onSend, disabled, streaming = false, onStop }) {
  const [text, setText] = useState('')
  const textareaRef = useRef(null)

  const handleSend = () => {
    const question = text.trim()
    if (!question || disabled || streaming) return
    onSend(question)
    setText('')
    if (textareaRef.current) textareaRef.current.style.height = 'auto'
  }

  const handleKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      handleSend()
    }
  }

  const handleInput = (event) => {
    setText(event.target.value)
    const textarea = textareaRef.current
    if (textarea) {
      textarea.style.height = 'auto'
      textarea.style.height = Math.min(textarea.scrollHeight, 160) + 'px'
    }
  }

  return (
    <div className="border-t border-borderSubtle bg-surface p-3 sm:p-4">
      <div className="mx-auto max-w-3xl">
        <div className="flex items-end gap-2 sm:gap-3">
          <textarea
            ref={textareaRef}
            value={text}
            onChange={handleInput}
            onKeyDown={handleKeyDown}
            disabled={disabled}
            rows={1}
            aria-label="متن پرسش"
            placeholder="پرسش خود را دربارهٔ آیین‌نامه‌ها و مقررات آموزشی بنویسید..."
            className="flex-1 resize-none overflow-hidden rounded-xl border border-border bg-surfaceSubtle px-4 py-3 text-chat text-ink placeholder:text-muted transition-colors focus:border-transparent focus:outline-none focus:ring-2 focus:ring-kntu-navy disabled:opacity-60 dark:focus:ring-kntu-navyLight"
            style={{ minHeight: '48px', maxHeight: '160px' }}
          />

          {streaming ? (
            <button
              type="button"
              onClick={() => {
                onStop?.()
                textareaRef.current?.focus()
              }}
              className="flex h-12 w-12 flex-shrink-0 items-center justify-center rounded-xl bg-dangerSolid shadow-sm ui-hover-danger-solid ui-press"
              aria-label="توقف تولید پاسخ"
              title="توقف تولید پاسخ"
            >
              <StopIcon className="h-5 w-5 text-white" aria-hidden="true" />
            </button>
          ) : (
            <button
              type="button"
              onClick={handleSend}
              disabled={!text.trim() || disabled}
              className="flex h-12 w-12 flex-shrink-0 items-center justify-center rounded-xl bg-primarySolid shadow-sm ui-hover-primary ui-press disabled:cursor-not-allowed disabled:opacity-40"
              aria-label="ارسال پرسش"
            >
              <PaperAirplaneIcon className="h-5 w-5 rotate-180 text-white" aria-hidden="true" />
            </button>
          )}
        </div>

        <p className="mt-2 text-meta leading-relaxed text-muted">
          پاسخ‌ها مستند به منابع رسمی است؛ برای تصمیم نهایی به متن مصوبه مراجعه کنید.
        </p>
      </div>
    </div>
  )
}
