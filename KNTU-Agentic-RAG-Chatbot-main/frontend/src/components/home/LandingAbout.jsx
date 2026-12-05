import { AcademicCapIcon, CheckCircleIcon } from '@heroicons/react/24/outline'
import kntuLogo from '../../assets/kntu-logo.svg'

const POINTS = [
  'تمرکز بر صحت استناد، نه فقط روان‌بودن پاسخ',
  'ساختار سلسله‌مراتبی اسناد: فصل، ماده و تبصره',
  'بازبینی انسانی پیش از انتشار هر آیین‌نامه',
]

/**
 * Thesis + university attribution (roadmap 1.4).
 *
 * Previously this lived as two small lines in the footer. The project identity
 * is part of the trust story, so it gets a dedicated, serious block before the
 * limitations section instead of being buried at the bottom.
 */
export default function LandingAbout() {
  return (
    <section
      id="about"
      aria-labelledby="about-title"
      className="scroll-mt-24 bg-primarySolid py-16 text-white sm:py-24"
    >
      <div className="mx-auto grid w-full max-w-7xl gap-10 px-4 sm:px-6 lg:grid-cols-[1.1fr_0.9fr] lg:items-center lg:gap-14 lg:px-8">
        <div>
          <p className="inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/10 px-3 py-1 text-meta font-medium">
            <AcademicCapIcon className="h-4 w-4" aria-hidden="true" />
            دربارهٔ پروژه
          </p>
          <h2 id="about-title" className="mt-4 text-xl font-bold leading-snug sm:text-2xl">
            یک نمونهٔ پژوهشی برای پاسخ‌گویی مستند به مقررات آموزشی
          </h2>
          <p className="mt-4 text-body leading-relaxed text-white/80">
            این سامانه حاصل پایان‌نامهٔ کارشناسی مهندسی کامپیوتر دانشگاه صنعتی خواجه
            نصیرالدین طوسی است؛ با تمرکز بر ارزیابی و مقاوم‌سازی سامانه‌های تولید پاسخ
            مبتنی بر بازیابی (RAG) در حوزهٔ آیین‌نامه‌های آموزشی.
          </p>

          <ul className="mt-6 space-y-3">
            {POINTS.map((point) => (
              <li key={point} className="flex items-start gap-2.5 text-body text-white/90">
                <CheckCircleIcon className="mt-1 h-[18px] w-[18px] shrink-0 text-white" aria-hidden="true" />
                <span>{point}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="rounded-xl bg-surface p-6 text-ink shadow-float sm:p-7">
          <div className="flex items-center gap-3 border-b border-borderSubtle pb-5">
            <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-xl border border-borderSubtle bg-surfaceSubtle p-2">
              <img src={kntuLogo} alt="نشان دانشگاه صنعتی خواجه نصیرالدین طوسی" className="h-full w-full object-contain" />
            </span>
            <div>
              <p className="text-sm font-bold leading-snug">
                دانشگاه صنعتی خواجه نصیرالدین طوسی
              </p>
              <p className="mt-0.5 text-meta text-muted">دانشکدهٔ مهندسی کامپیوتر</p>
            </div>
          </div>

          <dl className="mt-5 space-y-3.5">
            <div>
              <dt className="text-meta text-muted">عنوان پژوهش</dt>
              <dd className="mt-0.5 text-sm font-medium leading-relaxed text-ink">
                ارزیابی و مقاوم‌سازی سامانه‌های RAG چندعاملی برای آیین‌نامه‌های آموزشی
              </dd>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <dt className="text-meta text-muted">مقطع</dt>
                <dd className="mt-0.5 text-sm font-medium text-ink">کارشناسی</dd>
              </div>
              <div>
                <dt className="text-meta text-muted">رشته</dt>
                <dd className="mt-0.5 text-sm font-medium text-ink">مهندسی کامپیوتر</dd>
              </div>
            </div>
            <div>
              <dt className="text-meta text-muted">وضعیت</dt>
              <dd className="mt-0.5 text-sm font-medium text-ink">
                نمونهٔ اولیهٔ پژوهشی (Research Prototype)
              </dd>
            </div>
          </dl>
        </div>
      </div>
    </section>
  )
}
