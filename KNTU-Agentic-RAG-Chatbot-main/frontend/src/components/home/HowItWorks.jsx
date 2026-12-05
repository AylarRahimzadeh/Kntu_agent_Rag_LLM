import {
  ChatBubbleLeftRightIcon,
  DocumentCheckIcon,
  MagnifyingGlassIcon,
  ShieldCheckIcon,
  InformationCircleIcon,
} from '@heroicons/react/24/outline'
import { useInView } from '../../hooks/useInView'

const STEPS = [
  {
    number: '۰۱',
    title: 'پرسش را می‌پرسید',
    body:
      'پرسش آموزشی خود را به زبان طبیعی بنویسید؛ لازم نیست شمارهٔ ماده یا اصطلاح حقوقی را بدانید.',
    tag: 'ورودی: زبان طبیعی',
    icon: ChatBubbleLeftRightIcon,
  },
  {
    number: '۰۲',
    title: 'شواهد بازیابی می‌شود',
    body:
      'جستجوی ترکیبی، متن مصوبات را در سطح فصل، ماده و تبصره می‌گردد تا بافت قانونی حفظ شود.',
    tag: 'بازیابی سلسله‌مراتبی',
    icon: MagnifyingGlassIcon,
  },
  {
    number: '۰۳',
    title: 'شواهد رتبه‌بندی و بررسی می‌شود',
    body:
      'بازرتبه‌بند، مرتبط‌ترین بندها را جدا می‌کند و کفایت شواهد پیش از تولید پاسخ بررسی می‌شود.',
    tag: 'اعتبارسنجی شواهد',
    icon: ShieldCheckIcon,
  },
  {
    number: '۰۴',
    title: 'پاسخ با ارجاع می‌گیرید',
    body:
      'پاسخ فقط بر پایهٔ شواهد تأییدشده نوشته می‌شود؛ شمارهٔ ماده و متن منبع کنار آن می‌آید.',
    tag: 'پاسخ قابل بررسی',
    icon: DocumentCheckIcon,
  },
]

/**
 * Four-stage timeline (roadmap 1.4).
 *
 * A horizontal connected line on `lg`, a vertical one on mobile. Entrance is
 * staggered only once and remains a CSS animation, so reduced-motion users get
 * the same content without movement.
 */
export default function HowItWorks() {
  const [timelineRef, inView] = useInView({ threshold: 0.12 })

  return (
    <section
      id="how-it-works"
      aria-labelledby="how-it-works-title"
      className="scroll-mt-24 border-y border-borderSubtle bg-surface py-16 transition-colors sm:py-24"
    >
      <div className="mx-auto w-full max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="mx-auto max-w-2xl text-center">
          <h2 id="how-it-works-title" className="text-xl font-bold text-ink sm:text-2xl">
            از پرسش تا پاسخ مستند، در چهار مرحله
          </h2>
          <p className="mt-3 text-body text-muted">
            مسیر بازیابی و تولید پاسخ شفاف است؛ در هر مرحله می‌توانید ببینید پاسخ از کدام
            بخش مصوبه آمده است.
          </p>
        </div>

        <ol
          ref={timelineRef}
          className="relative mt-10 grid gap-8 sm:mt-12 lg:grid-cols-4 lg:gap-6"
        >
          <li
            aria-hidden="true"
            className="absolute inset-x-[22px] top-[22px] hidden h-px bg-borderSubtle lg:block"
          />

          {STEPS.map((step, index) => {
            const Icon = step.icon
            return (
              <li
                key={step.number}
                className={`relative ${inView ? 'animate-fadeInUp' : 'opacity-0'}`}
                style={{ animationDelay: `${Math.min(index * 60, 360)}ms` }}
              >
                <div className="flex gap-4 lg:block">
                  <div className="relative z-10 flex h-11 w-11 shrink-0 items-center justify-center rounded-full border-2 border-primary bg-surface text-sm font-bold text-primary">
                    <span className="sr-only">مرحله </span>
                    {step.number}
                  </div>

                  <div className="lg:mt-5">
                    <div className="flex items-center gap-2">
                      <Icon
                        className="h-[18px] w-[18px] shrink-0 text-primary"
                        aria-hidden="true"
                      />
                      <h3 className="text-base font-bold text-ink">{step.title}</h3>
                    </div>
                    <p className="mt-2 text-body text-muted">{step.body}</p>
                    <p className="mt-3 text-meta font-medium text-primary">{step.tag}</p>
                  </div>
                </div>

                {index < STEPS.length - 1 && (
                  <span
                    aria-hidden="true"
                    className="absolute bottom-0 start-[21px] top-11 w-px bg-borderSubtle lg:hidden"
                  />
                )}
              </li>
            )
          })}
        </ol>

        <p className="mx-auto mt-10 flex max-w-2xl items-start justify-center gap-2 text-center text-meta leading-relaxed text-muted">
          <InformationCircleIcon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          اگر شاهدی برای پرسش پیدا نشود، سامانه صریح اعلام می‌کند و پاسخ حدسی نمی‌سازد.
        </p>
      </div>
    </section>
  )
}
