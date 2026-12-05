import { Link } from 'react-router-dom'
import {
  ArrowLeftIcon,
  ChatBubbleLeftRightIcon,
  MinusIcon,
  PlusIcon,
  QuestionMarkCircleIcon,
} from '@heroicons/react/24/outline'
import { faqItems } from '../../data/faqData'
import Num from '../ui/Num'
import { Reveal } from './primitives'

export default function FaqSection() {
  return (
    <section
      id="faq"
      className="relative scroll-mt-24 py-16 sm:py-24"
    >
      <div className="mx-auto grid w-full max-w-[1320px] gap-10 px-4 sm:px-6 lg:grid-cols-[0.8fr_1.2fr] lg:gap-16 lg:px-8">
        <Reveal>
          <div className="lg:sticky lg:top-28">
            <span className="lp-pill">
              <QuestionMarkCircleIcon className="h-3.5 w-3.5 text-[color:var(--lp-accent)]" />
              پرسش‌های متداول
            </span>
            <h2 className="lp-display mt-5 text-[clamp(1.55rem,3.2vw,2.5rem)] text-[color:var(--lp-ink)]">
              چیزهایی که پیش از
              <span className="lp-text-navy"> پرسیدن</span>
              <br />
              خوب است بدانید
            </h2>
            <p className="mt-4 max-w-md text-[0.85rem] leading-[1.95] text-[color:var(--lp-muted)]">
              پاسخ کوتاه به پرسش‌های رایج دربارهٔ سامانه و محدودهٔ پاسخ‌گویی آن. اگر پاسخ
              پرسش‌تان در اسناد نباشد، سامانه صریح اعلام می‌کند.
            </p>

            <div className="mt-7 rounded-2xl border border-[color:var(--lp-line)] bg-[color:var(--lp-surface)] p-4 shadow-[var(--lp-shadow-soft)]">
              <div className="flex items-center gap-2">
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-lp-accent/[0.08] text-lp-accent dark:bg-lp-teal-soft/[0.08] dark:text-lp-teal-ink">
                  <ChatBubbleLeftRightIcon className="h-4 w-4" aria-hidden="true" />
                </span>
                <p className="text-[11px] font-semibold text-[color:var(--lp-ink)]">
                  پرسش دیگری داری؟
                </p>
              </div>
              <p className="mt-2 text-[9.5px] leading-[1.9] text-[color:var(--lp-muted)]">
                همین حالا گفتگو را شروع کن؛ پاسخ همراه با شمارهٔ ماده و متن منبع می‌آید.
              </p>
              <Link
                to="/login"
                className="mt-3 inline-flex items-center gap-1.5 text-[10px] font-semibold text-lp-accent transition-colors hover:text-lp-navy dark:text-lp-teal-ink dark:hover:text-white"
              >
                شروع گفتگو
                <ArrowLeftIcon className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>
          </div>
        </Reveal>

        <div className="space-y-2.5">
          {faqItems.map((item, index) => (
            <Reveal key={item.id} delay={index * 70}>
              <details className="group overflow-hidden rounded-2xl border border-[color:var(--lp-line)] bg-[color:var(--lp-surface)] transition-colors open:border-lp-accent/[0.30] open:bg-[color:var(--lp-surface)] dark:open:border-lp-teal-soft/[0.30]">
                <summary className="flex min-h-[58px] cursor-pointer list-none select-none items-center gap-3 px-4 py-3.5 outline-none sm:px-5">
                  <span className="lp-num flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[color:var(--lp-surface-soft)] text-[9px] font-bold text-[color:var(--lp-dim)] group-open:bg-lp-accent/[0.08] group-open:text-lp-accent dark:group-open:text-lp-teal-ink">
                    <Num value={index + 1} />
                  </span>
                  <span className="flex-1 text-start text-[12.5px] font-semibold leading-[1.8] text-[color:var(--lp-ink)]">
                    {item.question}
                  </span>
                  <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[color:var(--lp-surface-soft)] text-[color:var(--lp-muted)] transition-colors group-open:bg-lp-accent group-open:text-white">
                    <PlusIcon className="block h-3.5 w-3.5 group-open:hidden" aria-hidden="true" />
                    <MinusIcon className="hidden h-3.5 w-3.5 group-open:block" aria-hidden="true" />
                  </span>
                </summary>
                <div className="border-t border-[color:var(--lp-line)] px-4 pb-4 pt-3 ps-[3.55rem] text-[11.5px] leading-[2] text-[color:var(--lp-muted)] sm:px-5 sm:ps-[3.8rem]">
                  {item.answer}
                </div>
              </details>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  )
}
