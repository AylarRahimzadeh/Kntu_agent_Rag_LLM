import { useEffect, useState } from 'react'
import { motion, AnimatePresence } from 'motion/react'
import { MegaphoneIcon, ChevronRightIcon, ChevronLeftIcon } from '@heroicons/react/24/outline'
import * as announcementService from '../../services/announcementService'
import { usePrefersReducedMotion } from '../../hooks/usePrefersReducedMotion'
import Badge from '../ui/Badge'
import Num from '../ui/Num'

/**
 * Active announcements strip (roadmap 0.5 + restyled in 1.4).
 *
 * Auto-slide pauses on hover/focus and stops entirely under reduced motion
 * (WCAG 2.2.2). The old gradient/shadow-heavy banner now uses the same surface,
 * border and shadow tokens as the rest of the product.
 */
export default function AnnouncementsBanner() {
  const [announcements, setAnnouncements] = useState([])
  const [loading, setLoading] = useState(true)
  const [currentIndex, setCurrentIndex] = useState(0)
  const [paused, setPaused] = useState(false)
  const reduceMotion = usePrefersReducedMotion()

  useEffect(() => {
    announcementService
      .getActiveAnnouncements()
      .then((data) => setAnnouncements(data || []))
      .catch(() => setAnnouncements([]))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    if (reduceMotion || paused || announcements.length <= 1) return undefined

    const timer = setInterval(() => {
      setCurrentIndex((prev) => (prev + 1) % announcements.length)
    }, 4500)

    return () => clearInterval(timer)
  }, [announcements.length, reduceMotion, paused])

  if (loading || !announcements.length) return null

  const activeItem = announcements[currentIndex] || announcements[0]

  return (
    <div
      role="region"
      aria-label="اطلاعیه‌های سامانه"
      className="mx-auto w-full max-w-7xl px-4 pb-2 pt-8 sm:px-6 lg:px-8"
    >
      <div
        className="relative overflow-hidden rounded-xl border border-borderSubtle bg-surface p-5 shadow-card sm:p-6"
        onMouseEnter={() => setPaused(true)}
        onMouseLeave={() => setPaused(false)}
        onFocusCapture={() => setPaused(true)}
        onBlurCapture={() => setPaused(false)}
      >
        <AnimatePresence mode="wait">
          <motion.div
            key={activeItem.id || currentIndex}
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -20 }}
            transition={{ duration: 0.22, ease: 'easeInOut' }}
            className="flex flex-col items-start justify-between gap-5 sm:flex-row sm:items-center"
          >
            <div className="flex flex-1 items-start gap-4">
              <span className="mt-0.5 flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-surfaceMuted text-primary sm:mt-0">
                <MegaphoneIcon
                  className="h-5 w-5 motion-safe:animate-bounce"
                  aria-hidden="true"
                />
              </span>

              <div className="flex-1 space-y-2 text-start">
                <div className="flex flex-wrap items-center gap-2.5">
                  <span className="text-base font-bold text-ink sm:text-lg">
                    {activeItem.title}
                  </span>
                  {activeItem.badge_text && (
                    <Badge variant="info">{activeItem.badge_text}</Badge>
                  )}
                </div>
                <p className="whitespace-pre-wrap text-body text-muted">{activeItem.content}</p>
              </div>
            </div>

            {announcements.length > 1 && (
              <div className="flex items-center gap-0.5 self-end sm:self-center">
                <button
                  type="button"
                  onClick={() =>
                    setCurrentIndex((prev) => (prev - 1 + announcements.length) % announcements.length)
                  }
                  aria-label="اطلاعیهٔ قبلی"
                  className="flex h-11 w-11 items-center justify-center rounded-lg text-subtle ui-hover-icon"
                >
                  <ChevronRightIcon className="h-5 w-5" aria-hidden="true" />
                </button>
                <span className="min-w-[58px] text-center text-meta text-muted">
                  <Num value={currentIndex + 1} /> از <Num value={announcements.length} />
                </span>
                <button
                  type="button"
                  onClick={() => setCurrentIndex((prev) => (prev + 1) % announcements.length)}
                  aria-label="اطلاعیهٔ بعدی"
                  className="flex h-11 w-11 items-center justify-center rounded-lg text-subtle ui-hover-icon"
                >
                  <ChevronLeftIcon className="h-5 w-5" aria-hidden="true" />
                </button>
              </div>
            )}
          </motion.div>
        </AnimatePresence>
      </div>
    </div>
  )
}
