import { useEffect, useMemo, useRef, useState } from 'react'
import {
  MegaphoneIcon,
  PauseIcon,
  PlayIcon,
} from '@heroicons/react/24/outline'
import * as announcementService from '../../services/announcementService'
import { usePrefersReducedMotion } from '../../hooks/usePrefersReducedMotion'

// One half of the marquee should always be wider than the biggest supported
// viewport; otherwise the loop exposes a gap. Announcements are short, so a
// small unique set is repeated inside the half.
const MIN_ITEMS_PER_HALF = 9

/**
 * Active announcements as a floating editorial ticker.
 *
 * The visual track is a continuous, edge-masked marquee borrowed from the
 * Meridian logo rail: dim grid, soft aura, drifting items. The same data is
 * also exposed as a static list for assistive tech, and motion can be paused
 * with the control in the header (or stopped entirely under reduced motion).
 */
export default function PreviewAnnouncements() {
  const [items, setItems] = useState([])
  const [paused, setPaused] = useState(false)
  const [duration, setDuration] = useState(56)
  const trackRef = useRef(null)
  const reduceMotion = usePrefersReducedMotion()

  useEffect(() => {
    let alive = true
    announcementService
      .getActiveAnnouncements()
      .then((data) => {
        if (alive) setItems(Array.isArray(data) ? data : [])
      })
      .catch(() => {
        if (alive) setItems([])
      })
    return () => {
      alive = false
    }
  }, [])

  // The demo seed contains several copies of the same notice. A ticker would
  // make those repeats obvious, so collapse identical rows first.
  const unique = useMemo(() => {
    const seen = new Set()
    return items.filter((item) => {
      const key = [item.title, item.content, item.badge_text].join('|')
      if (seen.has(key)) return false
      seen.add(key)
      return true
    })
  }, [items])

  const half = useMemo(() => {
    if (!unique.length) return []
    const repeats = Math.max(1, Math.ceil(MIN_ITEMS_PER_HALF / unique.length))
    return Array.from({ length: repeats }, () => unique).flat()
  }, [unique])

  // Keep the pixels-per-second constant even when an announcement is unusually
  // long: derive the duration from the actual width of one half of the track.
  useEffect(() => {
    const el = trackRef.current
    if (!el) return undefined
    const measure = () => {
      const halfWidth = el.scrollWidth / 2
      if (halfWidth > 0) setDuration(Math.max(34, Math.round(halfWidth / 68)))
    }
    measure()
    if (typeof ResizeObserver === 'undefined') return undefined
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    return () => observer.disconnect()
  }, [half.length])

  if (!unique.length) return null

  const loop = [...half, ...half]
  const isPaused = paused || reduceMotion

  return (
    <section
      className={`lp-notice${isPaused ? ' is-paused' : ''}`}
      aria-labelledby="lp-notice-title"
    >
      <div className="lp-notice-aura" aria-hidden="true" />

      <div className="mx-auto w-full max-w-[1320px] px-4 sm:px-6 lg:px-8">
        <div className="lp-notice-head">
          <h2 id="lp-notice-title" className="lp-notice-kicker">
            <span className="lp-notice-live" aria-hidden="true" />
            اطلاعیه‌های دانشگاه
          </h2>

          {!reduceMotion && (
            <button
              type="button"
              onClick={() => setPaused((value) => !value)}
              aria-pressed={paused}
              aria-label={paused ? 'پخش حرکت اطلاعیه‌ها' : 'توقف حرکت اطلاعیه‌ها'}
              className="lp-notice-toggle"
            >
              {paused ? (
                <PlayIcon className="h-3 w-3" aria-hidden="true" />
              ) : (
                <PauseIcon className="h-3 w-3" aria-hidden="true" />
              )}
              {paused ? 'پخش' : 'توقف'}
            </button>
          )}
        </div>
      </div>

      <div className="lp-notice-viewport">
        <div
          ref={trackRef}
          className="lp-notice-track"
          style={{ '--lp-notice-duration': `${duration}s` }}
          aria-hidden="true"
        >
          {loop.map((item, index) => (
            <article
              key={`${item.id}-${index}`}
              className="lp-notice-item"
              style={{ '--lp-notice-i': index }}
            >
              <span className="lp-notice-icon">
                <MegaphoneIcon className="h-[17px] w-[17px]" aria-hidden="true" />
              </span>

              <span className="lp-notice-copy">
                <span className="lp-notice-meta">
                  {item.badge_text && (
                    <span className="lp-notice-badge">{item.badge_text}</span>
                  )}
                  <span className="lp-notice-title">{item.title}</span>
                </span>
                <span className="lp-notice-desc">{item.content}</span>
              </span>
            </article>
          ))}
        </div>
      </div>

      <ul className="sr-only">
        {unique.map((item) => (
          <li key={`sr-${item.id}`}>
            {item.badge_text ? `${item.badge_text}: ` : ''}
            {item.title} — {item.content}
          </li>
        ))}
      </ul>
    </section>
  )
}
