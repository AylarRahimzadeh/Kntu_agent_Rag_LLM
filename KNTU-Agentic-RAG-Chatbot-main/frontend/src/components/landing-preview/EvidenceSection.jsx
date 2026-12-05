import { useEffect, useRef, useState } from 'react'
import {
  CheckCircleIcon,
  DocumentTextIcon,
  ExclamationTriangleIcon,
  LinkIcon,
  SparklesIcon,
  UserIcon,
} from '@heroicons/react/24/outline'
import Num from '../ui/Num'
import { usePrefersReducedMotion } from '../../hooks/usePrefersReducedMotion'
import { landingSample } from '../../data/landingSample'
import { Crosses, Reveal, SectionHead, SpotlightCard } from './primitives'
import MovingGrid from './MovingGrid'

export default function EvidenceSection() {
  const [activeSource, setActiveSource] = useState(null)
  const sourceRefs = useRef({})
  const gridRef = useRef(null)
  const [threads, setThreads] = useState([])
  const reduceMotion = usePrefersReducedMotion()

  const focusSource = (id) => {
    setActiveSource(id)
    const node = sourceRefs.current[id]
    if (!node) return
    node.scrollIntoView({
      behavior: reduceMotion ? 'auto' : 'smooth',
      block: 'center',
    })
  }

  const handleSpotlight = (event) => {
    if (event.pointerType !== 'mouse') return
    const el = event.currentTarget
    const rect = el.getBoundingClientRect()
    el.style.setProperty('--mx', `${event.clientX - rect.left}px`)
    el.style.setProperty('--my', `${event.clientY - rect.top}px`)
  }

  useEffect(() => {
    const grid = gridRef.current
    if (!grid) return undefined

    let timer = 0

    const measure = () => {
      const answer = document.getElementById('lp-answer-card')
      if (!answer) return
      const gr = grid.getBoundingClientRect()
      const ar = answer.getBoundingClientRect()
      const x1 = ar.left - gr.left

      const next = [1, 2]
        .map((id) => {
          const el = sourceRefs.current[id]
          if (!el) return null
          const sr = el.getBoundingClientRect()
          return {
            id,
            x1,
            x2: sr.right - gr.left,
            y: sr.top + sr.height / 2 - gr.top,
          }
        })
        .filter(Boolean)

      setThreads(next)
    }

    timer = window.setTimeout(measure, 900)
    const observer = new ResizeObserver(measure)
    observer.observe(grid)
    window.addEventListener('resize', measure)

    return () => {
      window.clearTimeout(timer)
      observer.disconnect()
      window.removeEventListener('resize', measure)
    }
  }, [])

  return (
    <section
      id="sample-answer"
      className="relative scroll-mt-24 py-16 sm:py-24"
    >
      <div className="mx-auto w-full max-w-[1320px] px-4 sm:px-6 lg:px-8">
        <Reveal>
          <SectionHead
            eyebrow="نمونهٔ قابل بررسی"
            icon={LinkIcon}
            align="center"
            title={
              <>
                یک پاسخ، همراه با شمارهٔ ماده
                <span className="lp-text-navy"> و متن منبع</span>
              </>
            }
            description="دانشجو فقط پاسخ نمی‌بیند؛ می‌تواند بند قانونی، مسیر آن در سند و متن اصلی را بررسی کند. این نمونه از یک گفتگوی واقعی با سامانه گرفته شده است."
          />
        </Reveal>

        <div ref={gridRef} className="relative mt-10 grid items-start gap-6 lg:grid-cols-[minmax(0,1.12fr)_minmax(0,0.88fr)] lg:gap-10">
          <svg
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 z-10 hidden h-full w-full lg:block"
          >
            {threads.map((thread) => (
              <g
                key={thread.id}
                className={`lp-thread ${activeSource === thread.id ? 'is-active' : ''}`}
              >
                <path
                  d={`M ${thread.x1} ${thread.y} C ${thread.x1 - 14} ${thread.y}, ${thread.x2 + 14} ${thread.y}, ${thread.x2} ${thread.y}`}
                />
                <circle cx={thread.x1} cy={thread.y} r="3" />
                <circle cx={thread.x2} cy={thread.y} r="3" />
              </g>
            ))}
          </svg>

          {/* Answer */}
          <Reveal className="min-w-0">
            <SpotlightCard id="lp-answer-card" className="lp-answer-card overflow-hidden">
              <div aria-hidden="true" className="lp-answer-wash" />
              <Crosses />

              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[color:var(--lp-line)] px-5 py-4 sm:px-6">
                <div className="flex items-center gap-3">
                  <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-lp-accent/[0.15] bg-lp-accent/[0.07] text-lp-accent dark:border-lp-teal-soft/[0.20] dark:bg-lp-teal-soft/[0.07] dark:text-lp-teal-ink">
                    <SparklesIcon className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <div>
                    <p className="text-[13px] font-bold text-[color:var(--lp-ink)]">پاسخ سامانه</p>
                    <p className="text-[9.5px] text-[color:var(--lp-dim)]">
                      بر پایهٔ ۲ قطعهٔ بازیابی‌شده
                    </p>
                  </div>
                </div>
                <span className="rounded-full border border-lp-accent/[0.20] bg-lp-accent/[0.06] px-2.5 py-1 text-[9.5px] font-semibold text-lp-accent dark:border-lp-teal-soft/[0.20] dark:bg-lp-teal-soft/[0.07] dark:text-lp-teal-ink">
                  نمونهٔ پاسخ واقعی
                </span>
              </div>

              <div className="p-5 sm:p-6">
                <div className="rounded-2xl border border-[color:var(--lp-line)] bg-[color:var(--lp-surface-soft)] p-4">
                  <p className="flex items-center gap-1.5 text-[9px] font-medium text-[color:var(--lp-dim)]">
                    <UserIcon className="h-3.5 w-3.5" aria-hidden="true" />
                    پرسش دانشجو
                  </p>
                  <p className="mt-1.5 text-[13.5px] font-semibold leading-[1.9] text-[color:var(--lp-ink)]">
                    {landingSample.question}
                  </p>
                </div>

                <p className="mt-5 text-[13px] leading-[2] text-[color:var(--lp-ink)]">
                  {landingSample.lead}
                </p>

                <ul className="mt-3 space-y-2.5">
                  {landingSample.points.map((point) => (
                    <li
                      key={point.text}
                      className="flex items-start gap-2.5 text-[12.5px] leading-[1.9] text-[color:var(--lp-ink)]"
                    >
                      <CheckCircleIcon
                        className="mt-[3px] h-4 w-4 shrink-0 text-lp-green"
                        aria-hidden="true"
                      />
                      <span>
                        {point.text}
                        {point.source && (
                          <>
                            {' '}
                            <button
                              type="button"
                              onClick={() => focusSource(point.source)}
                              onMouseEnter={() => setActiveSource(point.source)}
                              aria-pressed={activeSource === point.source}
                              aria-label={`نمایش منبع ${point.source}`}
                              className="tap-target inline-flex h-5 min-w-5 items-center justify-center rounded-md border border-lp-accent/[0.25] bg-lp-accent/[0.07] px-1 align-middle text-[9px] font-bold text-lp-accent transition-colors hover:bg-lp-accent/[0.14] dark:border-lp-teal-soft/[0.25] dark:bg-lp-teal-soft/[0.08] dark:text-lp-teal-ink dark:hover:bg-lp-teal-soft/[0.15]"
                            >
                              <Num value={point.source} />
                            </button>
                          </>
                        )}
                      </span>
                    </li>
                  ))}
                </ul>

                <div className="mt-5 flex items-start gap-2.5 rounded-2xl border border-lp-warm/[0.25] bg-lp-warm/[0.06] p-3.5">
                  <ExclamationTriangleIcon
                    className="mt-0.5 h-4 w-4 shrink-0 text-lp-warm-ink2 dark:text-lp-warm-soft"
                    aria-hidden="true"
                  />
                  <p className="text-[11.5px] leading-[1.9] text-[color:var(--lp-ink)]">
                    {landingSample.caution}
                  </p>
                </div>

                <p className="mt-5 border-t border-[color:var(--lp-line)] pt-4 text-[9.5px] leading-[1.9] text-[color:var(--lp-dim)]">
                  {landingSample.provenance}
                </p>
              </div>
            </SpotlightCard>
          </Reveal>

          {/* Sources */}
          <Reveal delay={90} className="min-w-0">
            <div className="mb-3 flex items-center justify-between gap-3">
              <h3 className="text-[13px] font-bold text-[color:var(--lp-ink)]">منابع این پاسخ</h3>
              <span className="text-[9.5px] text-[color:var(--lp-dim)]">۲ منبع</span>
            </div>

            <div className="space-y-4">
              {landingSample.sources.map((source) => {
                const highlighted = activeSource === source.id
                return (
                  <div
                    key={source.id}
                    className="lp-source-float"
                    style={{ animationDelay: `${-source.id * 3}s` }}
                  >
                    <article
                      id={`lp-source-${source.id}`}
                      ref={(node) => {
                        sourceRefs.current[source.id] = node
                      }}
                      tabIndex={-1}
                      aria-labelledby={`lp-source-title-${source.id}`}
                      onPointerMove={handleSpotlight}
                      onMouseEnter={() => setActiveSource(source.id)}
                      onFocus={() => setActiveSource(source.id)}
                      onClick={() => setActiveSource(source.id)}
                      className={`lp-card lp-spot lp-source-card scroll-mt-28 overflow-hidden rounded-[20px] p-4 outline-none transition-[border-color,box-shadow,transform] duration-300 sm:p-5 ${
                        highlighted
                          ? '!border-lp-accent/[0.45] !shadow-[0_0_0_3px_rgba(14,124,134,0.12)] dark:!border-lp-teal-soft/[0.45] dark:!shadow-[0_0_0_3px_rgba(94,234,212,0.10)]'
                          : ''
                      }`}
                    >
                      <MovingGrid seed={source.id * 5 + 3} count={3} className="opacity-60" />
                      <div className="relative">
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-center gap-2.5">
                        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-[color:var(--lp-line)] bg-[color:var(--lp-surface-soft)] text-lp-navy dark:text-lp-blue-soft">
                          <DocumentTextIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                        </span>
                        <div>
                          <p className="text-[9.5px] text-[color:var(--lp-dim)]">
                            منبع <Num value={source.id} />
                          </p>
                          <p
                            id={`lp-source-title-${source.id}`}
                            className="text-[12.5px] font-semibold leading-[1.7] text-[color:var(--lp-ink)]"
                          >
                            {source.title}
                          </p>
                        </div>
                      </div>
                      <span className="shrink-0 rounded-full bg-[color:var(--lp-surface-soft)] px-2 py-0.5 text-[9.5px] font-semibold text-[color:var(--lp-primary-2)] dark:text-lp-blue-soft">
                        {source.article}
                      </span>
                    </div>

                    <blockquote className="mt-4 border-s-2 border-lp-accent/[0.40] bg-[color:var(--lp-surface-soft)] px-3.5 py-3 text-[12px] leading-[2] text-[color:var(--lp-ink)] dark:border-lp-teal-soft/[0.40]">
                      «{source.excerpt}»
                    </blockquote>

                    <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3">
                      <div>
                        <dt className="text-[9.5px] text-[color:var(--lp-dim)]">مسیر در سند</dt>
                        <dd className="mt-0.5 text-[11.5px] font-medium text-[color:var(--lp-ink)]">
                          {source.nodePath}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[9.5px] text-[color:var(--lp-dim)]">تاریخ تصویب</dt>
                        <dd className="mt-0.5 text-[11.5px] font-medium text-[color:var(--lp-ink)]">
                          {source.approvedAt}
                        </dd>
                      </div>
                      <div className="col-span-2">
                        <dt className="text-[9.5px] text-[color:var(--lp-dim)]">مرجع تصویب</dt>
                        <dd className="mt-0.5 text-[11.5px] font-medium text-[color:var(--lp-ink)]">
                          {source.issuedBy}
                        </dd>
                      </div>
                    </dl>

                    <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-[color:var(--lp-line)] pt-3">
                      {source.isCurrent ? (
                        <span className="inline-flex items-center gap-1.5 rounded-full bg-lp-green/[0.10] px-2 py-0.5 text-[9.5px] font-semibold text-lp-green-ink dark:bg-lp-green/[0.16] dark:text-lp-green-soft">
                          <span className="h-1 w-1 rounded-full bg-current" />
                          نسخهٔ جاری
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1.5 rounded-full bg-lp-warm/[0.10] px-2 py-0.5 text-[9.5px] font-semibold text-lp-warm-ink dark:text-lp-warm-soft">
                          نسخهٔ بایگانی
                        </span>
                      )}
                      <span className="text-[9.5px] text-[color:var(--lp-dim)]">
                        متن عیناً از سند استخراج شده است
                      </span>
                    </div>
                      </div>
                    </article>
                  </div>
                )
              })}
            </div>

            <p className="mt-4 text-[9px] leading-[1.9] text-[color:var(--lp-dim)]">
              شمارهٔ ماده و تبصره از ساختار سلسله‌مراتبی سند (فصل ← ماده ← تبصره) می‌آید، نه از
              حدس مدل زبانی.
            </p>
          </Reveal>
        </div>
      </div>
    </section>
  )
}
