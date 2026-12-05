import {
  ArrowPathIcon,
  CheckIcon,
  DocumentCheckIcon,
  DocumentTextIcon,
  EllipsisHorizontalIcon,
  LinkIcon,
  MagnifyingGlassIcon,
  PaperAirplaneIcon,
  ShieldCheckIcon,
  SparklesIcon,
} from '@heroicons/react/24/outline'
import Num from '../ui/Num'
import { landingSample } from '../../data/landingSample'

const STEPS = [
  { short: 'تحلیل', label: 'تحلیل پرسش و تشخیص نیت', icon: SparklesIcon },
  { short: 'بازیابی', label: 'بازیابی سلسله‌مراتبی در مصوبات', icon: MagnifyingGlassIcon },
  { short: 'اعتبار', label: 'اعتبارسنجی شواهد پیش از پاسخ', icon: ShieldCheckIcon },
  { short: 'پاسخ', label: 'نوشتن پاسخ با استناد', icon: DocumentCheckIcon },
]

/**
 * A live-looking chat window built from the *real* sample answer that the
 * system produced (data/landingSample.js). The opening act is choreographed:
 * the question types in, the four retrieval stages tick, the answer lines
 * arrive with their citations, and a citation comet leaves for the source card.
 */
export default function ChatMock({ onReplay, replay = false }) {
  const { question, lead, points, caution, sources } = landingSample
  const questionWords = question.split(' ')

  // The whole act is anchored to the moment the chat card has settled, so the
  // replay button (which remounts this component) follows the same rhythm
  // instead of jumping straight to the answer.
  const t0 = replay ? 350 : 1350
  const stepBase = t0 + 1790
  const chipBase = t0 + 2990
  const fillDelay = t0 + 1730
  const pipelineAt = t0 + 1680
  const answerAt = t0 + 2400
  const leadAt = t0 + 2500
  const pointAt = t0 + 2600
  const cautionAt = t0 + 3020
  const sourcesAt = t0 + 3100
  const composerAt = t0 + 3350

  return (
    <div
      className="lp-chat text-start"
      style={{
        '--intro-delay': `${t0}ms`,
        '--step-base': `${stepBase}ms`,
        '--chip-base': `${chipBase}ms`,
        '--fill-delay': `${fillDelay}ms`,
      }}
    >
      {/* Window header */}
      <div className="lp-chat-head">
        <div className="flex items-center gap-2.5">
          <span className="lp-agent-avatar" aria-hidden="true">
            N
          </span>
          <div className="leading-tight">
            <p className="flex items-center gap-2 text-[12.5px] font-semibold text-white">
              دستیار آموزشی NOTUS
              <span className="hidden items-center gap-1 rounded-full border border-lp-teal-soft/[0.25] bg-lp-teal-soft/[0.10] px-1.5 py-px text-[8px] font-medium text-lp-mint sm:inline-flex">
                <span className="h-1 w-1 rounded-full bg-lp-teal-soft" />
                آنلاین
              </span>
            </p>
            <p className="mt-0.5 text-[9.5px] text-white/[0.45]">
              پاسخ بر پایهٔ آیین‌نامه‌های جاری دانشگاه
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <span className="hidden items-center gap-1 rounded-full border border-white/10 bg-white/[0.04] px-2 py-1 text-[8.5px] text-white/50 md:inline-flex">
            <ShieldCheckIcon className="h-3 w-3 text-lp-mint" />
            استناد اجباری
          </span>
          {onReplay && (
            <>
              <button
                type="button"
                onClick={onReplay}
                aria-label="پخش دوبارهٔ دموی چت"
                title="پخش دوبارهٔ دموی چت"
                className="flex h-7 w-7 items-center justify-center rounded-lg text-white/40 transition-colors hover:bg-white/[0.06] hover:text-white md:hidden"
              >
                <ArrowPathIcon className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
              <button
                type="button"
                onClick={onReplay}
                className="hidden items-center gap-1 rounded-full border border-white/10 bg-white/[0.04] px-2 py-1 text-[8.5px] text-white/50 transition-colors hover:border-white/20 hover:text-white md:inline-flex"
              >
                <ArrowPathIcon className="h-3 w-3" aria-hidden="true" />
                پخش دوباره
              </button>
            </>
          )}
          <span className="flex h-7 w-7 items-center justify-center rounded-lg text-white/40">
            <EllipsisHorizontalIcon className="h-4 w-4" />
          </span>
        </div>
      </div>

      <div className="lp-chat-body">
        {/* Student question, typed word by word */}
        <div className="lp-bubble lp-bubble-user lp-seq" style={{ '--d': `${t0}ms` }}>
          <p className="flex items-center gap-1.5 text-[9px] font-medium text-white/[0.55]">
            <span className="h-1 w-1 rounded-full bg-white/[0.45]" />
            پرسش دانشجو
          </p>
          <p className="mt-1 text-[13px] font-semibold leading-[1.75] text-white">
            {questionWords.map((word, index) => (
              <span key={`${word}-${index}`} className="lp-type-word" style={{ '--i': index }}>
                {word}
              </span>
            ))}
          </p>
        </div>

        {/* Retrieval pipeline, compacted into one strip */}
        <div className="lp-pipeline lp-seq" style={{ '--d': `${pipelineAt}ms` }}>
          <div className="flex items-center justify-between text-[8px] text-white/40">
            <span>مسیر بازیابی و تولید پاسخ</span>
            <span className="text-lp-mint/[0.80]">۴ مرحله</span>
          </div>

          <div className="mt-2 flex items-start justify-between gap-1">
            {STEPS.map((step, index) => {
              const Icon = step.icon
              return (
                <div
                  key={step.short}
                  className="lp-pipeline-step"
                  style={{ '--i': index }}
                  title={step.label}
                >
                  <span className="lp-pipeline-dot">
                    <Icon className="h-[10px] w-[10px]" aria-hidden="true" />
                    <span className="lp-pipeline-check" aria-hidden="true">
                      <CheckIcon className="h-2.5 w-2.5" strokeWidth={3} />
                    </span>
                  </span>
                  <span className="lp-pipeline-label">{step.short}</span>
                </div>
              )
            })}
          </div>

          <div className="lp-pipeline-track" aria-hidden="true">
            <span className="lp-pipeline-fill" />
          </div>
        </div>

        {/* Answer */}
        <div className="lp-bubble lp-bubble-bot lp-seq" style={{ '--d': `${answerAt}ms` }}>
          <div className="mb-2 flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 text-[9px] text-white/[0.45]">
              <SparklesIcon className="h-3 w-3 text-lp-mint" />
              پاسخ سامانه · بر پایهٔ ۲ قطعهٔ بازیابی‌شده
            </span>
            <span className="rounded-full border border-lp-teal-soft/[0.20] bg-lp-teal-soft/[0.07] px-2 py-0.5 text-[8px] text-lp-mint">
              نمونهٔ واقعی
            </span>
          </div>

          <p className="lp-answer-line text-[12px] leading-[1.9] text-white/[0.85]" style={{ '--d': `${leadAt}ms` }}>
            {lead}
          </p>

          <ul className="mt-2 space-y-1.5">
            {points.map((point, index) => (
              <li
                key={point.text}
                className="lp-answer-line flex items-start gap-1.5 text-[11.5px] leading-[1.8] text-white/80"
                style={{ '--d': `${pointAt + index * 140}ms` }}
              >
                <span className="mt-[7px] h-1 w-1 shrink-0 rounded-full bg-lp-mint/[0.70]" />
                <span>
                  {point.text}
                  {point.source && (
                    <span
                      className="lp-cite lp-chip-pop ms-1.5"
                      style={{ '--i': point.source }}
                      title={`منبع ${point.source}`}
                    >
                      <Num value={point.source} />
                    </span>
                  )}
                </span>
              </li>
            ))}
          </ul>

          <div
            className="lp-answer-line mt-2.5 flex items-start gap-1.5 rounded-xl border border-lp-warm/[0.25] bg-lp-warm/[0.07] p-2"
            style={{ '--d': `${cautionAt}ms` }}
          >
            <span className="mt-0.5 text-[10px] text-lp-warm-soft">!</span>
            <p className="text-[10px] leading-[1.8] text-white/[0.65]">{caution}</p>
          </div>

          <div className="lp-answer-line mt-2.5 flex flex-wrap gap-1.5" style={{ '--d': `${sourcesAt}ms` }}>
            {sources.map((source) => (
              <span key={source.id} className="lp-mini-source">
                <DocumentTextIcon className="h-3 w-3 text-lp-mint/[0.80]" />
                <span className="font-medium text-white/80">{source.article}</span>
                <span className="text-white/[0.35]">·</span>
                <span className="text-white/[0.45]">{source.nodePath}</span>
              </span>
            ))}
          </div>
        </div>

        {/* Composer */}
        <div
          className="lp-seq mt-0.5 flex items-center gap-2 rounded-2xl border border-white/10 bg-white/[0.04] p-1.5 ps-3"
          style={{ '--d': `${composerAt}ms` }}
        >
          <LinkIcon className="h-3.5 w-3.5 shrink-0 text-white/30" aria-hidden="true" />
          <span className="flex-1 truncate text-[10.5px] text-white/[0.35]">
            پرسش خود را دربارهٔ آیین‌نامه‌ها بنویسید…
          </span>
          <span className="hidden items-center gap-1 pe-1 text-[8px] text-white/25 sm:flex">
            <span className="lp-kbd !border-white/10 !bg-white/[0.05] !text-white/40">Enter</span>
            ارسال
          </span>
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-lp-blue2 to-lp-accent text-white shadow-[0_8px_18px_-10px_rgba(14,124,134,0.9)]">
            <PaperAirplaneIcon className="h-3.5 w-3.5 -scale-x-100" aria-hidden="true" />
          </span>
        </div>
      </div>
    </div>
  )
}
