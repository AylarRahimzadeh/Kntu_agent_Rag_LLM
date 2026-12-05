import {
  ArrowLeftIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  SparklesIcon,
} from '@heroicons/react/24/outline'
import { Reveal } from './primitives'

export default function FinalCta({ authedTarget, currentUser }) {
  const target = currentUser ? authedTarget : '/login'
  const label = currentUser ? 'ادامه در پنل کاربری' : 'شروع گفتگو'

  return (
    <section id="final-cta" className="relative pb-16 pt-4 sm:pb-24 sm:pt-8">
      <div className="mx-auto w-full max-w-[1320px] px-4 sm:px-6 lg:px-8">
        <Reveal>
          <div className="lp-dark relative overflow-hidden rounded-[30px] border border-white/10 bg-[linear-gradient(155deg,rgb(var(--lp-c-panel-e)),#06101f_60%,rgb(var(--lp-c-panel-f)))] px-5 py-16 text-center text-white sm:rounded-[40px] sm:px-10 sm:py-24">
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-0"
              style={{
                background:
                  'radial-gradient(58% 55% at 50% 40%, rgba(17,79,150,0.55), rgba(14,124,134,0.12) 55%, transparent 72%)',
              }}
            />
            <div className="lp-beam left-1/2 top-1/2 h-[760px] w-[760px] -translate-x-1/2 -translate-y-1/2 opacity-35" />

            <div aria-hidden="true" className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2">
              <div className="lp-orbit h-[460px] w-[460px] sm:h-[620px] sm:w-[620px]" />
              <div className="lp-orbit absolute left-1/2 top-1/2 h-[700px] w-[700px] -translate-x-1/2 -translate-y-1/2 sm:h-[900px] sm:w-[900px]" />
              <div className="lp-orbit lp-orbit-accent absolute left-1/2 top-1/2 h-[900px] w-[900px] -translate-x-1/2 -translate-y-1/2 sm:h-[1180px] sm:w-[1180px]" />
            </div>

            <div className="pointer-events-none absolute -start-24 bottom-[-140px] h-[360px] w-[360px] rounded-full bg-[radial-gradient(closest-side,rgba(90,154,46,0.18),transparent)] blur-3xl" />
            <div className="pointer-events-none absolute -end-20 top-[-120px] h-[340px] w-[340px] rounded-full bg-[radial-gradient(closest-side,rgba(224,120,32,0.14),transparent)] blur-3xl" />
            <div className="lp-noise" />

            <span aria-hidden="true" className="lp-corner start-6 top-5 hidden sm:block">+</span>
            <span aria-hidden="true" className="lp-corner end-6 top-5 hidden sm:block">+</span>
            <span aria-hidden="true" className="lp-corner bottom-5 start-6 hidden sm:block">+</span>
            <span aria-hidden="true" className="lp-corner bottom-5 end-6 hidden sm:block">+</span>

            <div className="relative mx-auto flex max-w-[42rem] flex-col items-center">
              <span className="lp-pill">
                <SparklesIcon className="h-3.5 w-3.5 text-lp-mint" />
                شروع از یک پرسش
              </span>

              <h2 className="lp-display mt-6 text-[clamp(1.9rem,4.8vw,3.6rem)] text-white">
                پرسشت را بپرس،
                <br />
                <span className="lp-text-hero">منبعش را ببین.</span>
              </h2>

              <p className="mt-5 max-w-[30rem] text-[0.85rem] leading-[2] text-white/[0.55]">
                پاسخ مستند، شمارهٔ ماده و متن اصلی مصوبه — همه در یک گفتگو. اگر شاهدی نباشد،
                سامانه همان را صریح می‌گوید.
              </p>

              <div className="mt-8 flex w-full flex-col items-center justify-center gap-2.5 sm:w-auto sm:flex-row">
                <a href={target} className="lp-btn lp-btn-hero w-full sm:w-auto">
                  <ChatBubbleLeftRightIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                  {label}
                  <ArrowLeftIcon className="h-4 w-4 opacity-60" aria-hidden="true" />
                </a>
                <a href="#sample-answer" className="lp-btn lp-btn-ghost w-full sm:w-auto">
                  مشاهدهٔ نمونه پاسخ
                </a>
              </div>

              <div className="mt-7 flex flex-wrap items-center justify-center gap-x-4 gap-y-2 text-[9px] text-white/50">
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircleIcon className="h-3.5 w-3.5 text-lp-green-soft" />
                  استناد به ماده و تبصره
                </span>
                <span className="hidden h-2.5 w-px bg-white/[0.15] sm:block" />
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircleIcon className="h-3.5 w-3.5 text-lp-green-soft" />
                  اعلام صریح نبودِ شاهد
                </span>
                <span className="hidden h-2.5 w-px bg-white/[0.15] sm:block" />
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircleIcon className="h-3.5 w-3.5 text-lp-mint" />
                  نمونهٔ پژوهشی دانشگاهی
                </span>
              </div>
            </div>
          </div>
        </Reveal>
      </div>
    </section>
  )
}
