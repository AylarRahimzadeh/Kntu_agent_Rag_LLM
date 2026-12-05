import {
  ChatBubbleLeftRightIcon,
  DocumentCheckIcon,
  InformationCircleIcon,
  MagnifyingGlassIcon,
  ShieldCheckIcon,
} from '@heroicons/react/24/outline'
import { Reveal, SectionHead } from './primitives'

const STEPS = [
  {
    number: '۰۱',
    title: 'پرسش را می‌پرسید',
    body: 'پرسش آموزشی خود را به زبان طبیعی بنویسید؛ لازم نیست شمارهٔ ماده یا اصطلاح حقوقی را بدانید.',
    tag: 'ورودی: زبان طبیعی',
    icon: ChatBubbleLeftRightIcon,
  },
  {
    number: '۰۲',
    title: 'شواهد بازیابی می‌شود',
    body: 'جستجوی ترکیبی، متن مصوبات را در سطح فصل، ماده و تبصره می‌گردد تا بافت قانونی حفظ شود.',
    tag: 'بازیابی سلسله‌مراتبی',
    icon: MagnifyingGlassIcon,
  },
  {
    number: '۰۳',
    title: 'شواهد بررسی می‌شود',
    body: 'بازرتبه‌بند، مرتبط‌ترین بندها را جدا می‌کند و کفایت شواهد پیش از تولید پاسخ بررسی می‌شود.',
    tag: 'اعتبارسنجی شواهد',
    icon: ShieldCheckIcon,
  },
  {
    number: '۰۴',
    title: 'پاسخ با ارجاع می‌گیرید',
    body: 'پاسخ فقط بر پایهٔ شواهد تأییدشده نوشته می‌شود؛ شمارهٔ ماده و متن منبع کنار آن می‌آید.',
    tag: 'پاسخ قابل بررسی',
    icon: DocumentCheckIcon,
  },
]

export default function HowItWorksSection() {
  return (
    <section
      id="how-it-works"
      className="relative scroll-mt-24 py-16 sm:py-24"
    >
      <div className="mx-auto w-full max-w-[1320px] px-4 sm:px-6 lg:px-8">
        <Reveal>
          <SectionHead
            eyebrow="مسیر شفاف"
            icon={MagnifyingGlassIcon}
            title="از پرسش تا پاسخ مستند، در چهار مرحله"
            description="در هر مرحله می‌توانید ببینید پاسخ از کدام بخش مصوبه آمده است؛ هیچ مرحله‌ای پشت پرده نمی‌ماند."
          />
        </Reveal>

        <div className="lp-steps-card relative mt-12 overflow-hidden rounded-[28px] border border-[color:var(--lp-line)] bg-[color:var(--lp-surface)] px-5 py-8 shadow-[var(--lp-shadow-soft)] sm:px-8 sm:py-10">
          <div
            aria-hidden="true"
            className="lp-grid pointer-events-none absolute inset-0 opacity-40 [mask-image:radial-gradient(ellipse_70%_70%_at_50%_0%,black,transparent_80%)]"
          />

          <div className="relative">
            <div className="mb-8 flex items-center justify-between gap-3 border-b border-[color:var(--lp-line)] pb-3 text-[9.5px] text-[color:var(--lp-dim)]">
              <span className="flex items-center gap-1.5">
                <span className="h-1 w-1 rounded-full bg-lp-accent dark:bg-lp-teal-soft" />
                مسیر بازیابی و استناد
              </span>
              <span className="lp-num tracking-[0.08em]">۰۱ ← ۰۴</span>
            </div>

            <div className="relative">
              {/* Desktop rail */}
              <div aria-hidden="true" className="lp-timeline-line hidden lg:block" />
              <div aria-hidden="true" className="lp-timeline-comet hidden lg:block" />

              <ol className="relative grid gap-8 lg:grid-cols-4 lg:gap-6">
                {STEPS.map((step, index) => {
                  const Icon = step.icon
                  return (
                    <Reveal
                      as="li"
                      key={step.number}
                      delay={index * 90}
                      className="relative min-w-0"
                    >
                      <div className="flex gap-4 lg:block">
                        <div className="relative z-10 flex flex-col items-center">
                          <span className="lp-node">{step.number}</span>
                          {index < STEPS.length - 1 && (
                            <span
                              aria-hidden="true"
                              className="mt-2 h-full w-px bg-[color:var(--lp-line-2)] lg:hidden"
                            />
                          )}
                        </div>

                        <div className="pb-2 lg:mt-5">
                          <div className="flex items-center gap-2">
                            <Icon
                              className="h-4 w-4 shrink-0 text-lp-accent dark:text-lp-teal-ink"
                              strokeWidth={1.7}
                              aria-hidden="true"
                            />
                            <h3 className="text-[14px] font-bold text-[color:var(--lp-ink)]">
                              {step.title}
                            </h3>
                          </div>
                          <p className="mt-2 text-[11.5px] leading-[1.95] text-[color:var(--lp-muted)]">
                            {step.body}
                          </p>
                          <p className="mt-3 inline-flex items-center gap-1.5 rounded-full bg-lp-accent/[0.06] px-2 py-0.5 text-[9.5px] font-medium text-lp-accent dark:bg-lp-teal-soft/[0.07] dark:text-lp-teal-ink">
                            {step.tag}
                          </p>
                        </div>
                      </div>
                    </Reveal>
                  )
                })}
              </ol>
            </div>
          </div>
        </div>

        <Reveal delay={120}>
          <p className="mx-auto mt-8 flex max-w-2xl items-start justify-center gap-2 text-center text-[9.5px] leading-[1.9] text-[color:var(--lp-dim)]">
            <InformationCircleIcon className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            اگر شاهدی برای پرسش پیدا نشود، سامانه صریح اعلام می‌کند و پاسخ حدسی نمی‌سازد.
          </p>
        </Reveal>
      </div>
    </section>
  )
}
