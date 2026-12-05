import { Link } from 'react-router-dom'
import { ArrowUpIcon } from '@heroicons/react/24/outline'
import { landingAnchors } from '../../data/landingNav'
import kntuLogo from '../../assets/kntu-logo.svg'

const FOOTER_ANCHORS = landingAnchors.filter((item) =>
  ['#sample-answer', '#features', '#about', '#privacy', '#faq'].includes(item.href)
)

const jalaliYear = new Intl.DateTimeFormat('fa-IR', { year: 'numeric' }).format(new Date())

export default function LandingFooter({ authedTarget, currentUser }) {
  return (
    <footer className="border-t border-borderSubtle bg-surface py-10 transition-colors sm:py-12">
      <div className="mx-auto w-full max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="flex flex-col gap-8 md:flex-row md:items-start md:justify-between">
          <div className="flex items-start gap-3">
            <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border border-borderSubtle bg-surfaceSubtle p-2">
              <img src={kntuLogo} alt="نشان دانشگاه صنعتی خواجه نصیرالدین طوسی" className="h-full w-full object-contain" />
            </span>
            <div>
              <p className="text-sm font-bold leading-snug text-ink">
                دانشگاه صنعتی خواجه نصیرالدین طوسی
              </p>
              <p className="mt-1 text-meta text-muted">
                دانشکدهٔ مهندسی کامپیوتر • سامانهٔ هوشمند پاسخگویی آموزشی
              </p>
              <p className="mt-1 text-meta text-muted">
                نمونهٔ اولیهٔ پژوهشی؛ پاسخ‌ها جایگزین نظر رسمی نیستند.
              </p>
            </div>
          </div>

          <nav aria-label="پیوندهای پانوشت" className="grid grid-cols-2 gap-x-8 gap-y-1 sm:grid-cols-3">
            {FOOTER_ANCHORS.map((item) => (
              <a
                key={item.href}
                href={item.href}
                className="inline-flex min-h-[44px] items-center rounded-lg px-2 text-sm text-subtle ui-hover-row"
              >
                {item.label}
              </a>
            ))}
            <Link
              to={authedTarget}
              className="inline-flex min-h-[44px] items-center rounded-lg px-2 text-sm font-medium text-primary ui-hover-row"
            >
              {currentUser ? 'پنل کاربری' : 'شروع گفتگو'}
            </Link>
          </nav>
        </div>

        <div className="mt-8 flex flex-col-reverse items-start justify-between gap-3 border-t border-borderSubtle pt-6 text-meta text-muted sm:flex-row sm:items-center">
          <p>© {jalaliYear} دانشگاه صنعتی خواجه نصیرالدین طوسی — برای پروژهٔ پژوهشی.</p>
          <a
            href="#main"
            className="inline-flex min-h-[44px] items-center gap-1.5 rounded-lg px-2 font-medium text-subtle ui-hover-row"
          >
            <ArrowUpIcon className="h-4 w-4" aria-hidden="true" />
            بازگشت به بالای صفحه
          </a>
        </div>
      </div>
    </footer>
  )
}
