import { useState } from 'react'
import {
  ChatBubbleLeftRightIcon,
  CheckBadgeIcon,
  CircleStackIcon,
  LockClosedIcon,
} from '@heroicons/react/24/outline'
import { Reveal } from './primitives'

const SHOTS = [
  {
    id: 'chat',
    label: 'گفتگوی دانشجو',
    icon: ChatBubbleLeftRightIcon,
    src: '/landing/chat-sources.png',
    alt: 'پاسخ سامانه همراه با کارت‌های منبع و شمارهٔ ماده',
    width: 1259,
    height: 840,
    chrome: 'پنل دانشجو · گفتگو',
    note: 'پاسخ، استناد و متن منبع در یک صفحه',
  },
  {
    id: 'admin',
    label: 'پنل کارشناس',
    icon: CircleStackIcon,
    src: '/landing/admin-documents.png',
    alt: 'فهرست اسناد و وضعیت ایندکس در پنل کارشناس آموزش',
    width: 1920,
    height: 1020,
    chrome: 'پنل کارشناس · اسناد',
    note: 'چرخهٔ ورود، بازبینی و انتشار آیین‌نامه',
  },
]

export default function ProductShot() {
  const [activeId, setActiveId] = useState('chat')
  const active = SHOTS.find((shot) => shot.id === activeId) || SHOTS[0]

  return (
    <section id="product-shot" className="relative scroll-mt-24 py-16 sm:py-24">
      <div className="mx-auto w-full max-w-[1320px] px-4 sm:px-6 lg:px-8">
        <Reveal>
          <div className="lp-product-card lp-dark relative overflow-hidden rounded-[30px] border border-white/10 bg-[linear-gradient(160deg,rgb(var(--lp-c-panel-c)),#06101f_58%,rgb(var(--lp-c-panel-g)))] px-4 py-10 text-white sm:rounded-[38px] sm:px-8 sm:py-14 lg:px-12">
            <div
              aria-hidden="true"
              className="lp-product-aura pointer-events-none absolute inset-0"
              style={{
                background:
                  'radial-gradient(70% 60% at 50% -10%, rgba(17,79,150,0.55), transparent 62%)',
              }}
            />
            <div className="lp-product-grid lp-grid pointer-events-none absolute inset-0 opacity-40 [mask-image:radial-gradient(ellipse_65%_65%_at_50%_30%,black,transparent_80%)]" />
            <div className="lp-product-orb lp-product-orb-a pointer-events-none absolute -start-24 bottom-[-120px] h-[360px] w-[360px] rounded-full bg-[radial-gradient(closest-side,rgba(14,124,134,0.35),transparent)] blur-3xl" />
            <div className="lp-product-orb lp-product-orb-b pointer-events-none absolute -end-24 top-[-100px] h-[340px] w-[340px] rounded-full bg-[radial-gradient(closest-side,rgba(224,120,32,0.16),transparent)] blur-3xl" />
            <div className="lp-product-sheen" aria-hidden="true" />
            <div className="lp-noise" />

            <div className="relative flex flex-col items-start justify-between gap-6 lg:flex-row lg:items-end">
              <div className="max-w-xl">
                <span className="lp-pill">
                  <CheckBadgeIcon className="h-3.5 w-3.5 text-lp-mint" />
                  مستقیم از محصول، بدون بازسازی
                </span>
                <h2 className="lp-display mt-5 text-[clamp(1.55rem,3.2vw,2.5rem)] text-white">
                  همان چیزی که دانشجو
                  <span className="lp-text-hero"> می‌بیند</span>
                </h2>
                <p className="mt-3 text-[0.9rem] leading-[1.95] text-white/[0.55]">
                  تصاویر زیر از نسخهٔ جاری سامانه گرفته شده‌اند: پاسخ، کارت منبع، و چرخهٔ
                  بازبینی سند. هیچ داده‌ای برای زیباتر شدن صحنه ساخته نشده است.
                </p>
              </div>

              <div
                className="flex w-full shrink-0 items-center gap-1 rounded-full border border-white/10 bg-white/[0.04] p-1 backdrop-blur-md sm:w-auto"
                role="tablist"
                aria-label="تصاویر محصول"
              >
                {SHOTS.map((shot) => {
                  const Icon = shot.icon
                  return (
                    <button
                      key={shot.id}
                      type="button"
                      role="tab"
                      id={`lp-tab-${shot.id}`}
                      aria-controls="lp-product-panel"
                      aria-selected={activeId === shot.id}
                      onClick={() => setActiveId(shot.id)}
                      className={`lp-tab flex-1 justify-center sm:flex-none ${
                        activeId === shot.id
                          ? '!bg-white !text-lp-panel-d'
                          : '!text-white/[0.55] hover:!text-white'
                      }`}
                    >
                      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                      {shot.label}
                    </button>
                  )
                })}
              </div>
            </div>

            <div className="relative mt-8 sm:mt-10">
              <div
                aria-hidden="true"
                className="absolute inset-x-[10%] -top-4 h-20 rounded-[100%] bg-[radial-gradient(closest-side,rgba(94,234,212,0.22),transparent)] blur-2xl"
              />
              <div
                className="lp-shot relative mx-auto max-w-[1080px] overflow-hidden"
                id="lp-product-panel"
                role="tabpanel"
                aria-labelledby={`lp-tab-${active.id}`}
              >
                <div className="lp-shot-chrome">
                  <span className="flex items-center gap-1.5">
                    <span className="lp-shot-dot" />
                    <span className="lp-shot-dot" />
                    <span className="lp-shot-dot" />
                  </span>
                  <span className="lp-shot-pill">
                    <LockClosedIcon className="h-2.5 w-2.5" aria-hidden="true" />
                    {active.chrome}
                  </span>
                  <span className="ms-auto hidden rounded-full bg-lp-accent/[0.08] px-2 py-0.5 text-[7.5px] font-semibold text-lp-accent dark:bg-lp-teal-soft/[0.10] dark:text-lp-teal-ink sm:inline-flex">
                    نسخهٔ جاری
                  </span>
                </div>

                <img
                  key={active.id}
                  src={active.src}
                  alt={active.alt}
                  width={active.width}
                  height={active.height}
                  loading="lazy"
                  decoding="async"
                  className="lp-seq lp-shot-img"
                  style={{ '--d': '40ms' }}
                />
              </div>

              <p className="mt-4 flex flex-wrap items-center justify-between gap-2 text-[8.5px] text-white/[0.35]">
                <span className="flex items-center gap-1.5">
                  <span className="h-1 w-1 rounded-full bg-lp-teal-soft" />
                  {active.note}
                </span>
                <span>کیفیت نمایش برای وب بهینه شده است</span>
              </p>
            </div>
          </div>
        </Reveal>
      </div>
    </section>
  )
}
