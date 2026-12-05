import { Link } from 'react-router-dom'
import { ArrowUpIcon, ArrowLeftIcon } from '@heroicons/react/24/outline'
import { useAuth } from '../../context/AuthContext'
import { landingAnchors } from '../../data/landingNav'
import kntuLogo from '../../assets/kntu-logo.svg'

const jalaliYear = new Intl.DateTimeFormat('fa-IR', { year: 'numeric' }).format(new Date())

const GROUPS = [
  {
    title: 'بخش‌های صفحه',
    links: landingAnchors.slice(0, 5).map((item) => ({ label: item.label, href: item.href })),
  },
  {
    title: 'دسترسی',
    links: [
      { label: 'شروع گفتگو', to: '/login' },
      { label: 'حریم خصوصی', href: '#privacy' },
      { label: 'پرسش‌های متداول', href: '#faq' },
    ],
  },
]

export default function PreviewFooter() {
  const { currentUser } = useAuth()
  const target = currentUser ? (currentUser.role === 'admin' ? '/admin' : '/chat') : '/login'

  return (
    <footer className="relative overflow-hidden bg-[color:var(--lp-canvas-2)]">
      <div className="mx-auto w-full max-w-[1320px] px-4 pt-12 sm:px-6 sm:pt-16 lg:px-8">
        <div className="grid gap-10 lg:grid-cols-[1.4fr_1fr_1fr_auto] lg:gap-12">
          <div>
            <Link to="/" className="inline-flex items-center gap-3">
              <span className="flex h-12 w-12 items-center justify-center rounded-2xl border border-[color:var(--lp-line)] bg-[color:var(--lp-surface)] p-2 shadow-[var(--lp-shadow-soft)]">
                <img
                  src={kntuLogo}
                  alt="نشان دانشگاه صنعتی خواجه نصیرالدین طوسی"
                  className="h-full w-full object-contain"
                />
              </span>
              <span>
                <span className="block text-[12.5px] font-bold leading-snug text-[color:var(--lp-ink)]">
                  دانشگاه صنعتی خواجه نصیرالدین طوسی
                </span>
                <span className="mt-0.5 flex items-center gap-1.5 text-[9.5px] text-[color:var(--lp-dim)]">
                  <span className="lp-latin text-[9px] font-semibold tracking-[0.07em] text-lp-accent dark:text-lp-teal-ink">
                    NOTUS
                  </span>
                  <span className="h-0.5 w-0.5 rounded-full bg-current" />
                  دانشکدهٔ مهندسی کامپیوتر
                </span>
              </span>
            </Link>

            <p className="mt-4 max-w-[19rem] text-[9.5px] leading-[1.95] text-[color:var(--lp-muted)]">
              نمونهٔ اولیهٔ پژوهشی برای پاسخ‌گویی مستند به مقررات آموزشی؛ پاسخ‌ها جایگزین نظر
              رسمی نیستند.
            </p>

            <a
              href={target}
              className="mt-5 inline-flex items-center gap-2 rounded-full border border-lp-accent/[0.25] bg-lp-accent/[0.06] px-3 py-1.5 text-[9.5px] font-semibold text-lp-accent transition-colors hover:bg-lp-accent/[0.12] dark:border-lp-teal-soft/[0.25] dark:bg-lp-teal-soft/[0.07] dark:text-lp-teal-ink dark:hover:bg-lp-teal-soft/[0.14]"
            >
              {currentUser ? 'ورود به پنل کاربری' : 'شروع گفتگو'}
              <ArrowLeftIcon className="h-3.5 w-3.5" aria-hidden="true" />
            </a>
          </div>

          {GROUPS.map((group) => (
            <nav key={group.title} aria-label={group.title}>
              <h3 className="text-[9px] font-bold tracking-[0.04em] text-[color:var(--lp-dim)]">
                {group.title}
              </h3>
              <ul className="mt-3.5 space-y-1.5">
                {group.links.map((link) => (
                  <li key={link.label}>
                    {link.to ? (
                      <Link
                        to={link.to}
                        className="inline-flex text-[10px] text-[color:var(--lp-muted)] transition-colors hover:text-[color:var(--lp-ink)]"
                      >
                        {link.label}
                      </Link>
                    ) : (
                      <a
                        href={link.href}
                        className="inline-flex text-[10px] text-[color:var(--lp-muted)] transition-colors hover:text-[color:var(--lp-ink)]"
                      >
                        {link.label}
                      </a>
                    )}
                  </li>
                ))}
              </ul>
            </nav>
          ))}

          <div className="lg:text-end">
            <h3 className="text-[9px] font-bold tracking-[0.04em] text-[color:var(--lp-dim)]">پروژه</h3>
            <p className="mt-3.5 max-w-[13rem] text-[9.5px] leading-[1.9] text-[color:var(--lp-muted)] lg:ms-auto">
              پایان‌نامهٔ کارشناسی مهندسی کامپیوتر
              <br />
              ارزیابی و مقاوم‌سازی سامانه‌های RAG چندعاملی
            </p>
            <span className="mt-3 inline-flex items-center gap-1.5 rounded-full border border-lp-warm/[0.20] bg-lp-warm/[0.06] px-2 py-0.5 text-[8px] font-medium text-lp-warm-ink dark:text-lp-warm-soft">
              <span className="h-1 w-1 rounded-full bg-current" />
              Research Prototype
            </span>
          </div>
        </div>

        <div className="mt-10 flex flex-col-reverse items-start justify-between gap-3 border-t border-[color:var(--lp-line)] py-5 text-[9.5px] text-[color:var(--lp-dim)] sm:flex-row sm:items-center">
          <p>© {jalaliYear} دانشگاه صنعتی خواجه نصیرالدین طوسی — برای پروژهٔ پژوهشی.</p>
          <div className="flex items-center gap-4">
            <span className="hidden sm:inline">طراحی آزمایشی · نسخهٔ پیش‌نمایش</span>
            <a
              href="#main"
              className="inline-flex items-center gap-1.5 font-medium text-[color:var(--lp-muted)] transition-colors hover:text-[color:var(--lp-ink)]"
            >
              <ArrowUpIcon className="h-3.5 w-3.5" aria-hidden="true" />
              بازگشت به بالای صفحه
            </a>
          </div>
        </div>
      </div>

      <div aria-hidden="true" className="relative select-none overflow-hidden px-3">
        <p className="lp-watermark lp-latin">NOTUS</p>
      </div>
    </footer>
  )
}
