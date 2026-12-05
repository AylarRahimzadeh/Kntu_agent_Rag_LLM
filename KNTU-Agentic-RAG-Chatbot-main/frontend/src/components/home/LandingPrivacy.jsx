import {
  CircleStackIcon,
  ExclamationTriangleIcon,
  ShieldExclamationIcon,
} from '@heroicons/react/24/outline'

const BLOCKS = [
  {
    title: 'چه چیزی ذخیره می‌شود',
    icon: CircleStackIcon,
    items: [
      'پرسش‌ها و پاسخ‌ها برای نمایش سابقهٔ گفتگو و ارائهٔ پاسخ‌های شخصی‌سازی‌شده در پایگاه دادهٔ داخلی سامانه نگه داشته می‌شوند.',
      'حافظهٔ آموزشی (مانند ترم و سال ورود) فقط برای دقیق‌ترشدن پاسخ استفاده می‌شود و در پروفایل دانشجو قابل مشاهده است.',
      'پاسخ‌های ذخیره‌شده و گفتگوهای حذف‌شده از دید دانشجو پنهان می‌شوند.',
    ],
  },
  {
    title: 'چه چیزی ادعا نمی‌کنیم',
    icon: ShieldExclamationIcon,
    items: [
      'پاسخ‌ها جایگزین نظر رسمی ادارهٔ آموزش یا متن ابلاغ‌شدهٔ مصوبه نیستند.',
      'اگر سند مرتبطی پیدا نشود، سامانه به‌جای حدس‌زدن، نبود شاهد را اعلام می‌کند.',
      'خروجی ممکن است ناقص یا قدیمی باشد؛ همیشه شمارهٔ ماده و متن منبع را بررسی کنید.',
    ],
  },
]

/**
 * Privacy, scope and the mandatory research disclaimer (roadmap 1.4).
 * The disclaimer text is the same one required by the thesis (Phase 7.1).
 */
export default function LandingPrivacy() {
  return (
    <section
      id="privacy"
      aria-labelledby="privacy-title"
      className="scroll-mt-24 py-16 transition-colors sm:py-24"
    >
      <div className="mx-auto w-full max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="max-w-3xl">
          <h2 id="privacy-title" className="text-xl font-bold text-ink sm:text-2xl">
            حریم خصوصی و محدودیت‌ها
          </h2>
          <p className="mt-3 text-body text-muted">
            این سامانه یک ابزار پژوهشی است؛ مرزهای آن را صریح می‌گوییم تا انتظار شما از
            پاسخ‌ها واقعی باشد.
          </p>
        </div>

        <div className="mt-8 grid gap-4 md:grid-cols-2">
          {BLOCKS.map((block) => {
            const Icon = block.icon
            return (
              <div
                key={block.title}
                className="rounded-xl border border-borderSubtle bg-surface p-5 shadow-card sm:p-6"
              >
                <div className="flex items-center gap-2.5">
                  <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-surfaceMuted text-primary">
                    <Icon className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <h3 className="text-base font-bold text-ink">{block.title}</h3>
                </div>
                <ul className="mt-4 space-y-2.5">
                  {block.items.map((item) => (
                    <li key={item} className="flex items-start gap-2.5 text-body text-muted">
                      <span
                        aria-hidden="true"
                        className="mt-2.5 h-1.5 w-1.5 shrink-0 rounded-full bg-primary"
                      />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )
          })}
        </div>

        {/* Mandatory research-prototype disclaimer (Phase 7.1 / 13.2.5) */}
        <div className="tone-warning mt-6 flex items-start gap-3 rounded-xl border p-4 sm:p-5">
          <ExclamationTriangleIcon
            className="mt-0.5 h-5 w-5 shrink-0 text-warning"
            aria-hidden="true"
          />
          <div className="text-sm leading-relaxed text-ink">
            <strong className="mb-1 block font-semibold">سلب مسئولیت پژوهشی</strong>
            این سامانه یک نمونهٔ اولیه پژوهشی (Research Prototype) دانشگاهی است و
            پاسخ‌های آن صرفاً جنبهٔ راهنمایی دارند و الزام حقوقی ایجاد نمی‌کنند. برای
            تصمیم‌گیری‌های نهایی و رسمی، همواره به ادارهٔ آموزش دانشکدهٔ مربوطه یا آخرین
            نسخه‌های رسمی ابلاغ‌شدهٔ آیین‌نامه‌ها مراجعه فرمایید.
          </div>
        </div>
      </div>
    </section>
  )
}
