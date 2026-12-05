import {
  ArrowPathRoundedSquareIcon,
  ArrowUpTrayIcon,
  ChatBubbleLeftRightIcon,
  CheckIcon,
  DocumentCheckIcon,
  FolderIcon,
  ShieldCheckIcon,
  SparklesIcon,
} from '@heroicons/react/24/outline'
import { Crosses, Reveal, SectionHead, SpotlightCard } from './primitives'
import MovingGrid from './MovingGrid'

function CitationVisual() {
  return (
    <div className="relative mt-5 rounded-2xl border border-[color:var(--lp-line)] bg-[color:var(--lp-surface-soft)] p-3.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[8.5px] text-[color:var(--lp-dim)]">پاسخ · بند دوم</span>
        <span className="inline-flex items-center gap-1 rounded-full bg-lp-green/[0.10] px-1.5 py-0.5 text-[7.5px] font-semibold text-lp-green-ink dark:text-lp-green-soft">
          <CheckIcon className="h-2.5 w-2.5" strokeWidth={3} />
          راستی‌آزمایی‌شده
        </span>
      </div>
      <p className="mt-2 text-[10.5px] leading-[1.9] text-[color:var(--lp-ink)]">
        حداقل واحد لازم برای فارغ‌التحصیلی ۱۳۰ واحد است
        <span className="ms-1 inline-flex h-4 min-w-4 items-center justify-center rounded border border-lp-accent/[0.25] bg-lp-accent/[0.07] px-1 align-middle text-[7.5px] font-bold text-lp-accent dark:border-lp-teal-soft/[0.25] dark:bg-lp-teal-soft/[0.08] dark:text-lp-teal-ink">
          ۱
        </span>
      </p>
      <div className="mt-2.5 border-t border-[color:var(--lp-line)] pt-2.5">
        <p className="text-[10.5px] leading-[1.9] text-[color:var(--lp-ink)]">
          میانگین کل نباید کمتر از ۱۲ باشد
          <span className="ms-1 inline-flex h-4 min-w-4 items-center justify-center rounded border border-lp-accent/[0.25] bg-lp-accent/[0.07] px-1 align-middle text-[7.5px] font-bold text-lp-accent dark:border-lp-teal-soft/[0.25] dark:bg-lp-teal-soft/[0.08] dark:text-lp-teal-ink">
            ۲
          </span>
        </p>
        <p className="mt-1.5 flex items-center gap-1.5 text-[7.5px] text-[color:var(--lp-dim)]">
          <DocumentCheckIcon className="h-3 w-3 text-lp-accent dark:text-lp-teal-ink" />
          تبصره ۲ · ماده ۱ · آیین‌نامهٔ آموزشی دورهٔ کارشناسی
        </p>
      </div>
    </div>
  )
}

function HierarchyVisual() {
  const nodes = [
    { label: 'فصل ۱', tone: 'primary' },
    { label: 'ماده ۱', tone: 'accent' },
    { label: 'تبصره ۲', tone: 'muted' },
  ]

  return (
    <div className="mt-5 rounded-2xl border border-[color:var(--lp-line)] bg-[color:var(--lp-surface-soft)] p-3.5">
      <div className="flex items-center justify-between text-[8px] text-[color:var(--lp-dim)]">
        <span>ساختار سند</span>
        <span>۳ سطح</span>
      </div>
      <div className="mt-2.5 space-y-2 ps-2">
        {nodes.map((node, index) => (
          <div key={node.label} className="relative flex items-center gap-2">
            {index > 0 && (
              <span
                aria-hidden="true"
                className="absolute -top-2 start-[7px] h-2 w-px bg-[color:var(--lp-line-2)]"
              />
            )}
            <span
              className={`h-[7px] w-[7px] shrink-0 rounded-full ${
                index === 0
                  ? 'bg-lp-navy dark:bg-lp-blue-soft'
                  : index === 1
                    ? 'bg-lp-accent dark:bg-lp-teal-soft'
                    : 'bg-lp-warm dark:bg-lp-warm-soft'
              }`}
            />
            <span className="rounded-md border border-[color:var(--lp-line)] bg-[color:var(--lp-surface)] px-2 py-1 text-[9px] font-medium text-[color:var(--lp-ink)]">
              {node.label}
            </span>
            {index === 2 && (
              <span className="text-[7.5px] text-[color:var(--lp-dim)]">← بافت حفظ می‌شود</span>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}

function MultiTurnVisual() {
  return (
    <div className="mt-5 space-y-2 rounded-2xl border border-[color:var(--lp-line)] bg-[color:var(--lp-surface-soft)] p-3.5">
      <div className="flex justify-start">
        <p className="max-w-[90%] rounded-xl rounded-se-sm bg-lp-navy px-2.5 py-1.5 text-[8.5px] leading-relaxed text-white">
          شرایط فارغ‌التحصیلی چیست؟
        </p>
      </div>
      <div className="flex justify-end">
        <p className="max-w-[90%] rounded-xl rounded-ss-sm border border-[color:var(--lp-line)] bg-[color:var(--lp-surface)] px-2.5 py-1.5 text-[8.5px] leading-relaxed text-[color:var(--lp-ink)]">
          ۱۳۰ واحد، معدل ۱۲، و دروس اجباری.
        </p>
      </div>
      <div className="flex justify-start">
        <p className="max-w-[90%] rounded-xl rounded-se-sm bg-lp-accent px-2.5 py-1.5 text-[8.5px] leading-relaxed text-white">
          و اگر معدلم کمتر باشد؟
        </p>
      </div>
      <p className="flex items-center justify-end gap-1 text-[7.5px] text-[color:var(--lp-dim)]">
        <ArrowPathRoundedSquareIcon className="h-3 w-3 text-lp-accent dark:text-lp-teal-ink" />
        «معدلم» به پرسش قبلی وصل شد
      </p>
    </div>
  )
}

function IngestionVisual() {
  const steps = ['بارگذاری سند', 'استخراج فصل و ماده', 'بازبینی کارشناس', 'انتشار در پایگاه دانش']
  return (
    <div className="mt-5 rounded-2xl border border-[color:var(--lp-line)] bg-[color:var(--lp-surface-soft)] p-3.5">
      <div className="flex items-center justify-between text-[8px] text-[color:var(--lp-dim)]">
        <span>مسیر ورود آیین‌نامه</span>
        <span className="text-lp-green-ink dark:text-lp-green-soft">۴ / ۴</span>
      </div>
      <div className="mt-2 space-y-1.5">
        {steps.map((step) => (
          <div key={step} className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 text-[8.5px] text-[color:var(--lp-ink)]">
              <span className="flex h-3.5 w-3.5 items-center justify-center rounded-full bg-lp-green/[0.12] text-lp-green-ink dark:text-lp-green-soft">
                <CheckIcon className="h-2 w-2" strokeWidth={3} />
              </span>
              {step}
            </span>
            <span className="h-px flex-1 bg-[color:var(--lp-line)]" />
          </div>
        ))}
      </div>
      <div className="mt-2.5 h-1 overflow-hidden rounded-full bg-[color:var(--lp-line)]">
        <div className="h-full w-full rounded-full bg-gradient-to-l from-lp-green to-lp-accent" />
      </div>
    </div>
  )
}

const FEATURES = [
  {
    icon: DocumentCheckIcon,
    title: 'پاسخ مستند با استناد',
    body: 'شمارهٔ ماده، بند و تبصره همراه پاسخ می‌آید تا دانشجو بتواند متن اصلی مصوبه را بررسی کند.',
    tag: 'قابل راستی‌آزمایی',
    visual: CitationVisual,
    span: 'lg:col-span-7',
  },
  {
    icon: FolderIcon,
    title: 'ساختار سلسله‌مراتبی اسناد',
    body: 'قطعه‌بندی بر اساس فصل، ماده و تبصره انجام می‌شود تا بافت قانونی از دست نرود و پاسخ ناقص نماند.',
    tag: 'حفظ بافت قانونی',
    visual: HierarchyVisual,
    span: 'lg:col-span-5',
  },
  {
    icon: ChatBubbleLeftRightIcon,
    title: 'گفتگوی چندمرحله‌ای',
    body: 'پرسش‌های وابسته به ادامهٔ گفتگو فهمیده می‌شود؛ لازم نیست هر بار تمام جزئیات را تکرار کنید.',
    tag: 'حافظهٔ زمینه',
    visual: MultiTurnVisual,
    span: 'lg:col-span-5',
  },
  {
    icon: ArrowUpTrayIcon,
    title: 'ورود آیین‌نامه با بازبینی',
    body: 'کارشناس آموزش ساختار سند را پیش از انتشار بررسی می‌کند؛ ایندکس بدون نظارت انسانی انجام نمی‌شود.',
    tag: 'نظارت انسانی',
    visual: IngestionVisual,
    span: 'lg:col-span-7',
  },
]

export default function FeaturesSection() {
  return (
    <section
      id="features"
      className="relative scroll-mt-24 overflow-hidden lp-band-soft py-16 sm:py-24"
    >
      <div aria-hidden="true" className="lp-grid absolute inset-0 opacity-40 [mask-image:radial-gradient(ellipse_70%_60%_at_50%_0%,black,transparent_80%)]" />

      <div className="relative mx-auto w-full max-w-[1320px] px-4 sm:px-6 lg:px-8">
        <Reveal>
          <SectionHead
            eyebrow="چرا قابل اعتماد است"
            icon={ShieldCheckIcon}
            title="قابلیت‌هایی که به اعتماد پاسخ کمک می‌کنند"
            description="طراحی سامانه بر پایهٔ ساختار حقوقی و سلسله‌مراتبی مقررات آموزشی دانشگاه انجام شده است؛ نه بر پایهٔ روان‌بودن متن."
          />
        </Reveal>

        <div className="mt-12 grid gap-4 lg:grid-cols-12">
          {FEATURES.map((feature, index) => {
            const Icon = feature.icon
            const Visual = feature.visual
            return (
              <Reveal key={feature.title} delay={index * 80} className={`min-w-0 ${feature.span}`}>
                <SpotlightCard className="h-full p-5 sm:p-6">
                  <Crosses />
                  <MovingGrid seed={index * 7 + 5} count={4} />
                  <div className="relative flex h-full flex-col">
                    <div className="flex items-start justify-between gap-3">
                      <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-lp-navy/[0.12] bg-lp-navy/[0.05] text-lp-navy dark:border-lp-blue-soft/[0.20] dark:bg-lp-blue-soft/[0.07] dark:text-lp-blue-soft">
                        <Icon className="h-5 w-5" strokeWidth={1.6} aria-hidden="true" />
                      </span>
                      <span className="text-[8.5px] font-medium text-[color:var(--lp-dim)]">
                        0{index + 1}
                      </span>
                    </div>

                    <h3 className="mt-4 text-[15px] font-bold text-[color:var(--lp-ink)]">
                      {feature.title}
                    </h3>
                    <p className="mt-1.5 max-w-[34rem] text-[12.5px] leading-[1.95] text-[color:var(--lp-muted)]">
                      {feature.body}
                    </p>

                    <Visual />

                    <div className="mt-auto flex items-center gap-1.5 border-t border-[color:var(--lp-line)] pt-3 text-[9.5px] font-semibold text-lp-accent dark:text-lp-teal-ink">
                      <SparklesIcon className="h-3 w-3" aria-hidden="true" />
                      {feature.tag}
                    </div>
                  </div>
                </SpotlightCard>
              </Reveal>
            )
          })}
        </div>
      </div>
    </section>
  )
}
