import { AcademicCapIcon, CheckCircleIcon } from '@heroicons/react/24/outline'
import kntuLogo from '../../assets/kntu-logo.svg'
import { Reveal, SpotlightCard } from './primitives'

const POINTS = [
  'تمرکز بر صحت استناد، نه فقط روان‌بودن پاسخ',
  'ساختار سلسله‌مراتبی اسناد: فصل، ماده و تبصره',
  'بازبینی انسانی پیش از انتشار هر آیین‌نامه',
]

export default function AboutSection() {
  return (
    <section id="about" className="relative scroll-mt-24 py-16 sm:py-24">
      <div className="mx-auto w-full max-w-[1320px] px-4 sm:px-6 lg:px-8">
        <Reveal>
          <div className="lp-dark relative overflow-hidden rounded-[30px] bg-[linear-gradient(150deg,rgb(var(--lp-c-panel-a)),#081524_58%,rgb(var(--lp-c-panel-b)))] px-6 py-10 text-white sm:rounded-[38px] sm:px-10 sm:py-14 lg:px-14">
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-0"
              style={{
                background:
                  'radial-gradient(60% 80% at 15% 0%, rgba(17,79,150,0.5), transparent 60%)',
              }}
            />
            <div className="lp-grid pointer-events-none absolute inset-0 opacity-35 [mask-image:radial-gradient(ellipse_70%_70%_at_30%_20%,black,transparent_80%)]" />
            <div className="pointer-events-none absolute -end-20 -top-24 h-[360px] w-[360px] rounded-full bg-[radial-gradient(closest-side,rgba(14,124,134,0.35),transparent)] blur-3xl" />
            <div className="pointer-events-none absolute -start-24 bottom-[-140px] h-[380px] w-[380px] rounded-full bg-[radial-gradient(closest-side,rgba(90,154,46,0.18),transparent)] blur-3xl" />
            <div className="lp-noise" />

            <div className="relative grid gap-10 lg:grid-cols-[1.08fr_0.92fr] lg:items-center lg:gap-14">
              <div>
                <span className="lp-pill">
                  <AcademicCapIcon className="h-3.5 w-3.5 text-lp-mint" />
                  دربارهٔ پروژه
                  <span className="h-2.5 w-px bg-white/[0.15]" />
                  <span className="lp-latin text-[9px] font-semibold tracking-[0.08em] text-white/[0.55]">
                    NOTUS
                  </span>
                </span>

                <h2 className="lp-display mt-5 text-[clamp(1.55rem,3.2vw,2.5rem)] text-white">
                  یک نمونهٔ پژوهشی برای
                  <span className="lp-text-hero"> پاسخ‌گویی مستند</span>
                  <br />
                  به مقررات آموزشی
                </h2>

                <p className="mt-4 max-w-xl text-[0.85rem] leading-[1.95] text-white/[0.55]">
                  این سامانه حاصل پایان‌نامهٔ کارشناسی مهندسی کامپیوتر دانشگاه صنعتی خواجه
                  نصیرالدین طوسی است؛ با تمرکز بر ارزیابی و مقاوم‌سازی سامانه‌های تولید پاسخ
                  مبتنی بر بازیابی (RAG) در حوزهٔ آیین‌نامه‌های آموزشی.
                </p>

                <ul className="mt-6 space-y-3">
                  {POINTS.map((point) => (
                    <li key={point} className="flex items-start gap-2.5 text-[11.5px] leading-[1.9] text-white/75">
                      <CheckCircleIcon
                        className="mt-[3px] h-4 w-4 shrink-0 text-lp-green-soft"
                        aria-hidden="true"
                      />
                      {point}
                    </li>
                  ))}
                </ul>

                <p className="mt-7 border-t border-white/10 pt-4 text-[9px] text-white/[0.35]">
                  پاسخ باید قابل بررسی باشد، نه فقط روان؛ همین اصل، معماری سامانه را شکل داده
                  است.
                </p>
              </div>

              <SpotlightCard
                invert
                className="border-white/10 bg-white/[0.045] p-5 shadow-[0_40px_100px_-40px_rgba(0,0,0,0.9)] backdrop-blur-md sm:p-6"
              >
                <div className="flex items-center gap-3 border-b border-white/10 pb-5">
                  <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl border border-white/[0.15] bg-white p-2">
                    <img
                      src={kntuLogo}
                      alt="نشان دانشگاه صنعتی خواجه نصیرالدین طوسی"
                      className="h-full w-full object-contain"
                    />
                  </span>
                  <div>
                    <p className="text-[12.5px] font-bold leading-snug text-white">
                      دانشگاه صنعتی خواجه نصیرالدین طوسی
                    </p>
                    <p className="mt-0.5 text-[9.5px] text-white/[0.45]">دانشکدهٔ مهندسی کامپیوتر</p>
                  </div>
                </div>

                <dl className="mt-5 space-y-4">
                  <div>
                    <dt className="text-[8.5px] text-white/40">عنوان پژوهش</dt>
                    <dd className="mt-1 text-[11.5px] font-medium leading-[1.85] text-white/[0.85]">
                      ارزیابی و مقاوم‌سازی سامانه‌های RAG چندعاملی برای آیین‌نامه‌های آموزشی
                    </dd>
                  </div>

                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <dt className="text-[8.5px] text-white/40">مقطع</dt>
                      <dd className="mt-1 text-[11.5px] font-medium text-white/[0.85]">کارشناسی</dd>
                    </div>
                    <div>
                      <dt className="text-[8.5px] text-white/40">رشته</dt>
                      <dd className="mt-1 text-[11.5px] font-medium text-white/[0.85]">
                        مهندسی کامپیوتر
                      </dd>
                    </div>
                  </div>

                  <div>
                    <dt className="text-[8.5px] text-white/40">وضعیت</dt>
                    <dd className="mt-1 flex items-center gap-2 text-[11.5px] font-medium text-white/[0.85]">
                      <span className="inline-flex items-center gap-1.5 rounded-full border border-lp-warm/[0.25] bg-lp-warm/[0.10] px-2 py-0.5 text-[8.5px] font-semibold text-lp-warm-soft">
                        <span className="h-1 w-1 rounded-full bg-current" />
                        نمونهٔ اولیهٔ پژوهشی
                      </span>
                    </dd>
                  </div>
                </dl>

                <p className="mt-5 border-t border-white/10 pt-3 text-[8px] leading-relaxed text-white/30">
                  Research Prototype · برای ارزیابی دانشگاهی، نه تصمیم‌گیری رسمی.
                </p>
              </SpotlightCard>
            </div>
          </div>
        </Reveal>
      </div>
    </section>
  )
}
