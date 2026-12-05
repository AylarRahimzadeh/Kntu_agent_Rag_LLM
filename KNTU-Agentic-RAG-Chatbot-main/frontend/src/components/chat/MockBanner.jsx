import { ExclamationTriangleIcon } from '@heroicons/react/24/outline'

/**
 * Persistent mock-mode banner (Roadmap Phase 7.4).
 *
 * Rendered whenever the active turn was served by the built-in keyword mock
 * fallback instead of the GPU-backed RAG engine (engine tunnel down or
 * unconfigured). The banner stays visible as long as a mock turn is the
 * latest assistant message — it must be impossible to mistake a mock answer
 * for a real grounded answer during a demo or the thesis defense.
 *
 * The `mock` flag arrives on the SSE `meta`/`done` frames and is persisted
 * per message, so reloaded history renders the same banner/badge.
 */
export default function MockBanner() {
  return (
    <div
      role="alert"
      aria-live="polite"
      className="flex items-start gap-2 bg-kntu-orange/10 border-b border-kntu-orange/40 px-4 sm:px-6 py-2.5 text-sm text-kntu-orange leading-relaxed"
    >
      <ExclamationTriangleIcon className="h-5 w-5 flex-shrink-0 mt-0.5" aria-hidden="true" />
      <span>
        <strong>حالت نمایشی (Mock):</strong> موتور بازیابی در دسترس نیست — این پاسخ
        از پاسخ‌دهنده کلیدواژه‌ای محلی تولید شده و مستند به آیین‌نامه نیست.
      </span>
    </div>
  )
}
