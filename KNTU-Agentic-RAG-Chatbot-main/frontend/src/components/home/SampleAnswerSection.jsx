import { useRef, useState } from 'react'
import {
  CheckCircleIcon,
  DocumentTextIcon,
  ExclamationTriangleIcon,
  LinkIcon,
  SparklesIcon,
  UserIcon,
} from '@heroicons/react/24/outline'
import Badge from '../ui/Badge'
import Card from '../ui/Card'
import Num from '../ui/Num'
import { usePrefersReducedMotion } from '../../hooks/usePrefersReducedMotion'
import { landingSample } from '../../data/landingSample'

/**
 * Real answer + verifiable source cards (roadmap 1.4).
 *
 * Trust in a RAG product comes from showing the citation, not from a bigger
 * headline. Clicking a citation chip scrolls to the matching source card and
 * highlights it; the source excerpt and node path are copied verbatim from the
 * stored regulation.
 */
export default function SampleAnswerSection() {
  const [activeSource, setActiveSource] = useState(null)
  const sourceRefs = useRef({})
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

  return (
    <section
      id="sample-answer"
      aria-labelledby="sample-answer-title"
      className="scroll-mt-24 border-y border-borderSubtle bg-surface py-16 transition-colors sm:py-24"
    >
      <div className="mx-auto w-full max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="max-w-3xl">
          <p className="tone-accent inline-flex items-center gap-2 rounded-full border px-3 py-1 text-meta font-medium text-accent">
            <LinkIcon className="h-4 w-4" aria-hidden="true" />
            نمونهٔ قابل بررسی
          </p>
          <h2 id="sample-answer-title" className="mt-4 text-xl font-bold text-ink sm:text-2xl">
            یک پاسخ، همراه با شمارهٔ ماده و متن منبع
          </h2>
          <p className="mt-3 text-body text-muted">
            دانشجو فقط پاسخ نمی‌بیند؛ می‌تواند بند قانونی، مسیر آن در سند و متن اصلی را
            بررسی کند. این نمونه از یک گفتگوی واقعی با سامانه گرفته شده است.
          </p>
        </div>

        <div className="mt-10 grid items-start gap-6 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)]">
          {/* Question + answer */}
          <Card className="overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-borderSubtle px-5 py-4">
              <div className="flex items-center gap-3">
                <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-surfaceMuted text-primary">
                  <SparklesIcon className="h-5 w-5" aria-hidden="true" />
                </span>
                <div>
                  <p className="text-sm font-semibold text-ink">پاسخ سامانه</p>
                  <p className="text-meta text-muted">بر پایهٔ ۲ قطعهٔ بازیابی‌شده</p>
                </div>
              </div>
              <Badge variant="info">نمونهٔ پاسخ واقعی</Badge>
            </div>

            <div className="p-5 sm:p-6">
              <div className="rounded-xl border border-borderSubtle bg-surfaceSubtle p-4">
                <p className="flex items-center gap-1.5 text-meta font-medium text-muted">
                  <UserIcon className="h-4 w-4" aria-hidden="true" />
                  پرسش دانشجو
                </p>
                <p className="mt-1.5 text-body font-semibold text-ink">
                  {landingSample.question}
                </p>
              </div>

              <p className="mt-5 text-body text-ink">{landingSample.lead}</p>

              <ul className="mt-3 space-y-2.5">
                {landingSample.points.map((point) => (
                  <li key={point.text} className="flex items-start gap-2.5 text-body text-ink">
                    <CheckCircleIcon
                      className="mt-1 h-[18px] w-[18px] shrink-0 text-success"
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
                            aria-pressed={activeSource === point.source}
                            aria-label={`نمایش منبع ${point.source}`}
                            className="tone-accent tap-target inline-flex h-6 min-w-6 items-center justify-center rounded-md border px-1 align-middle text-meta font-bold text-accent ui-press"
                          >
                            <Num value={point.source} />
                          </button>
                        </>
                      )}
                    </span>
                  </li>
                ))}
              </ul>

              <div className="tone-warning mt-5 flex items-start gap-2.5 rounded-xl border p-3.5">
                <ExclamationTriangleIcon
                  className="mt-0.5 h-[18px] w-[18px] shrink-0 text-warning"
                  aria-hidden="true"
                />
                <p className="text-sm leading-relaxed text-ink">{landingSample.caution}</p>
              </div>

              <p className="mt-5 border-t border-borderSubtle pt-4 text-meta leading-relaxed text-muted">
                {landingSample.provenance}
              </p>
            </div>
          </Card>

          {/* Source cards */}
          <div>
            <div className="mb-3 flex items-center justify-between gap-3">
              <h3 className="text-base font-semibold text-ink">منابع این پاسخ</h3>
              <span className="text-meta text-muted">۲ منبع</span>
            </div>

            <div className="space-y-4">
              {landingSample.sources.map((source) => {
                const highlighted = activeSource === source.id
                return (
                  <article
                    key={source.id}
                    id={`landing-source-${source.id}`}
                    ref={(node) => {
                      sourceRefs.current[source.id] = node
                    }}
                    tabIndex={-1}
                    aria-labelledby={`landing-source-title-${source.id}`}
                    className={`scroll-mt-28 rounded-xl border bg-surface p-5 shadow-card outline-none transition-colors ${
                      highlighted
                        ? 'border-accent ring-2 ring-accent'
                        : 'border-borderSubtle'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-center gap-2.5">
                        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-surfaceMuted text-primary">
                          <DocumentTextIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                        </span>
                        <div>
                          <p className="text-meta text-muted">
                            منبع <Num value={source.id} />
                          </p>
                          <p
                            id={`landing-source-title-${source.id}`}
                            className="text-sm font-semibold leading-snug text-ink"
                          >
                            {source.title}
                          </p>
                        </div>
                      </div>
                      <Badge variant="info">{source.article}</Badge>
                    </div>

                    <blockquote className="mt-4 border-s-2 border-accent bg-surfaceSubtle px-4 py-3 text-body leading-relaxed text-ink">
                      «{source.excerpt}»
                    </blockquote>

                    <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3">
                      <div>
                        <dt className="text-meta text-muted">مسیر در سند</dt>
                        <dd className="mt-0.5 text-sm font-medium text-ink">{source.nodePath}</dd>
                      </div>
                      <div>
                        <dt className="text-meta text-muted">تاریخ تصویب</dt>
                        <dd className="mt-0.5 text-sm font-medium text-ink">{source.approvedAt}</dd>
                      </div>
                      <div className="col-span-2">
                        <dt className="text-meta text-muted">مرجع تصویب</dt>
                        <dd className="mt-0.5 text-sm font-medium text-ink">{source.issuedBy}</dd>
                      </div>
                    </dl>

                    <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-borderSubtle pt-3">
                      {source.isCurrent ? (
                        <Badge variant="success" dot>
                          نسخهٔ جاری
                        </Badge>
                      ) : (
                        <Badge variant="warning" dot>
                          نسخهٔ بایگانی
                        </Badge>
                      )}
                      <span className="text-meta text-muted">متن عیناً از سند استخراج شده است</span>
                    </div>
                  </article>
                )
              })}
            </div>

            <p className="mt-4 text-meta leading-relaxed text-muted">
              شمارهٔ ماده و تبصره از ساختار سلسله‌مراتبی سند (فصل ← ماده ← تبصره) می‌آید،
              نه از حدس مدل زبانی.
            </p>
          </div>
        </div>
      </div>
    </section>
  )
}
