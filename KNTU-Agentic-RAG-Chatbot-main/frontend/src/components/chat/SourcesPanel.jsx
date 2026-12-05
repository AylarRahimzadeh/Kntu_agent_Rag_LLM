import { DocumentMagnifyingGlassIcon, XMarkIcon } from '@heroicons/react/24/outline'
import EmptyState from '../ui/EmptyState'
import Num from '../ui/Num'
import { SourceList } from './SourceCard'

/**
 * Desktop "شواهد و منابع" rail / drawer body (roadmap 1.1).
 *
 * Shows the citations of the message the student is currently looking at.
 * At xl it is a permanent third column; below xl the same body is rendered
 * inside <Modal placement="bottom">.
 */
export default function SourcesPanel({ sources = [], highlight, onClose, showHeader = true, className = '' }) {
  return (
    <section aria-label="شواهد و منابع" className={`flex h-full min-h-0 flex-col bg-surface ${className}`}>
      {showHeader && (
        <header className="flex min-h-[56px] items-center justify-between gap-3 border-b border-borderSubtle px-4">
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-ink">شواهد و منابع</h2>
            <p className="text-meta text-muted">
              {sources.length ? (
                <>
                  <Num value={sources.length} /> منبع استنادی
                </>
              ) : (
                'هنوز منبعی برای این گفتگو ثبت نشده'
              )}
            </p>
          </div>
          {onClose && (
            <button
              type="button"
              onClick={onClose}
              aria-label="بستن پنل منابع"
              className="inline-flex h-11 w-11 flex-shrink-0 items-center justify-center rounded-lg text-muted ui-hover-icon ui-press"
            >
              <XMarkIcon className="h-5 w-5" aria-hidden="true" />
            </button>
          )}
        </header>
      )}

      <div className="min-h-0 flex-1 overflow-y-auto">
        {sources.length ? (
          <SourceList sources={sources} highlight={highlight} />
        ) : (
          <EmptyState
            compact
            icon={DocumentMagnifyingGlassIcon}
            title="منبعی برای نمایش نیست"
            description="پس از دریافت پاسخ مستند، متن مواد و آیین‌نامه‌های استنادشده اینجا نمایش داده می‌شود."
            className="px-4"
          />
        )}
      </div>

      <footer className="border-t border-borderSubtle px-4 py-3 text-meta leading-relaxed text-muted">
        منابع از پایگاه دانش رسمی بازیابی می‌شوند؛ برای تصمیم نهایی به متن مصوبه مراجعه کنید.
      </footer>
    </section>
  )
}
