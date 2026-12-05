import {
  ArrowDownIcon,
  ArrowLeftIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  ShieldCheckIcon,
} from '@heroicons/react/24/outline'
import HeroBackdrop from './HeroBackdrop'
import AstrolabeOrbit from './AstrolabeOrbit'

const HEADLINE_WORDS = ['پاسخ', 'مستند', 'به', 'پرسش‌های', 'آموزشی']

const TRUST = [
  { label: 'استناد به ماده و تبصره', icon: CheckCircleIcon, tone: 'text-lp-green-soft' },
  { label: 'اعلام صریح نبودِ شاهد', icon: CheckCircleIcon, tone: 'text-lp-green-soft' },
  { label: 'بازبینی انسانی پیش از انتشار', icon: ShieldCheckIcon, tone: 'text-lp-mint' },
]

export default function PreviewHero({ authedTarget, currentUser }) {
  const ctaTarget = currentUser ? authedTarget : '/login'
  const ctaLabel = currentUser ? 'ادامه در پنل کاربری' : 'شروع گفتگو'

  return (
    <section className="lp-hero pb-16 pt-[100px] sm:pb-20 sm:pt-[128px] md:pt-[136px]">
      <HeroBackdrop />
      <AstrolabeOrbit className="lp-hero-astrolabe" />

      <div className="lp-hero-copy-rail relative z-30 mx-auto w-full max-w-[1320px] px-4 sm:px-6 lg:px-8">
        <div className="lp-hero-copy mx-auto flex max-w-[64rem] flex-col items-center text-center">
          <h1 className="lp-display lp-headline mt-6 text-[clamp(2rem,5.2vw,4rem)] lp-hero-ink">
            <span className="block">
              {HEADLINE_WORDS.map((word, index) => (
                <span key={word} className="lp-word" style={{ '--i': index }}>
                  {word}
                </span>
              ))}
            </span>
            <span className="lp-line-reveal mt-2 block">
              <span className="lp-text-hero block">از متن مصوبات دانشگاه</span>
            </span>
          </h1>

          <p
            className="lp-seq mt-6 max-w-[40rem] text-[0.95rem] leading-[2] lp-hero-muted sm:text-[1.05rem]"
            style={{ '--d': '480ms' }}
          >
            برای دانشجویان دانشگاه صنعتی خواجه نصیرالدین طوسی؛ پرسش را به زبان طبیعی بپرسید و
            پاسخ را همراه با شمارهٔ ماده، تبصره و متن منبع دریافت کنید — بدون حدس‌زدن.
          </p>

          <div
            className="lp-seq mt-7 flex w-full flex-col items-center justify-center gap-2.5 sm:w-auto sm:flex-row"
            style={{ '--d': '560ms' }}
          >
            <a href={ctaTarget} className="lp-btn lp-btn-hero w-full sm:w-auto">
              <ChatBubbleLeftRightIcon className="h-[18px] w-[18px]" aria-hidden="true" />
              {ctaLabel}
              <ArrowLeftIcon className="h-4 w-4 opacity-60" aria-hidden="true" />
            </a>

            <a href="#sample-answer" className="lp-btn lp-btn-ghost w-full sm:w-auto">
              <ArrowDownIcon className="h-[18px] w-[18px] text-lp-mint" aria-hidden="true" />
              مشاهدهٔ نمونه پاسخ
            </a>
          </div>

          <ul
            className="lp-seq mt-5 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-[11px] lp-hero-muted"
            style={{ '--d': '640ms' }}
          >
            {TRUST.map(({ label, icon: Icon, tone }) => (
              <li key={label} className="inline-flex items-center gap-1.5">
                <Icon className={`h-3.5 w-3.5 ${tone}`} aria-hidden="true" />
                {label}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  )
}
