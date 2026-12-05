import {
  CircleStackIcon,
  ExclamationTriangleIcon,
  ShieldExclamationIcon,
} from '@heroicons/react/24/outline'
import { Crosses, Reveal, SectionHead, SpotlightCard } from './primitives'

const BLOCKS = [
  {
    title: 'چه چیزی ذخیره می‌شود',
    icon: CircleStackIcon,
    tone: 'text-lp-navy dark:text-lp-blue-soft',
    bg: 'border-lp-navy/[0.12] bg-lp-navy/[0.05] dark:border-lp-blue-soft/[0.20] dark:bg-lp-blue-soft/[0.07]',
    items: [
      'پرسش‌ها و پاسخ‌ها برای نمایش سابقهٔ گفتگو و ارائهٔ پاسخ‌های شخصی‌سازی‌شده در پایگاه دادهٔ داخلی سامانه نگه داشته می‌شوند.',
      'حافظهٔ آموزشی (مانند ترم و سال ورود) فقط برای دقیق‌ترشدن پاسخ استفاده می‌شود و در پروفایل دانشجو قابل مشاهده است.',
      'پاسخ‌های ذخیره‌شده و گفتگوهای حذف‌شده از دید دانشجو پنهان می‌شوند.',
    ],
  },
  {
    title: 'چه چیزی ادعا نمی‌کنیم',
    icon: ShieldExclamationIcon,
    tone: 'text-lp-warm-ink dark:text-lp-warm-soft',
    bg: 'border-lp-warm/[0.20] bg-lp-warm/[0.06] dark:border-lp-warm/[0.25] dark:bg-lp-warm/[0.08]',
    items: [
      'پاسخ‌ها جایگزین نظر رسمی ادارهٔ آموزش یا متن ابلاغ‌شدهٔ مصوبه نیستند.',
      'اگر سند مرتبطی پیدا نشود، سامانه به‌جای حدس‌زدن، نبود شاهد را اعلام می‌کند.',
      'خروجی ممکن است ناقص یا قدیمی باشد؛ همیشه شمارهٔ ماده و متن منبع را بررسی کنید.',
    ],
  },
]

export default function PrivacySection() {
  return (
    <section
      id="privacy"
      className="relative scroll-mt-24 lp-band-soft py-16 sm:py-24"
    >
      <div className="mx-auto w-full max-w-[1320px] px-4 sm:px-6 lg:px-8">
        <Reveal>
          <SectionHead
            eyebrow="شفافیت"
            icon={ShieldExclamationIcon}
            align="start"
            title="حریم خصوصی و محدودیت‌ها"
            description="این سامانه یک ابزار پژوهشی است؛ مرزهای آن را صریح می‌گوییم تا انتظار شما از پاسخ‌ها واقعی باشد."
          />
        </Reveal>

        <div className="mt-10 grid gap-4 md:grid-cols-2">
          {BLOCKS.map((block, index) => {
            const Icon = block.icon
            return (
              <Reveal key={block.title} delay={index * 80}>
                <SpotlightCard className="h-full p-5 sm:p-6">
                  <Crosses />
                  <div className="relative">
                    <div className="flex items-center gap-2.5">
                      <span className={`flex h-10 w-10 items-center justify-center rounded-xl border ${block.bg}`}>
                        <Icon className={`h-5 w-5 ${block.tone}`} aria-hidden="true" />
                      </span>
                      <h3 className="text-[14px] font-bold text-[color:var(--lp-ink)]">{block.title}</h3>
                    </div>

                    <ul className="mt-4 space-y-2.5">
                      {block.items.map((item) => (
                        <li
                          key={item}
                          className="flex items-start gap-2.5 text-[11.5px] leading-[1.95] text-[color:var(--lp-muted)]"
                        >
                          <span
                            aria-hidden="true"
                            className="mt-[7px] h-1 w-1 shrink-0 rounded-full bg-lp-accent dark:bg-lp-teal-soft"
                          />
                          <span>{item}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </SpotlightCard>
              </Reveal>
            )
          })}
        </div>

        <Reveal delay={120}>
          <div className="mt-5 flex items-start gap-3 rounded-2xl border border-lp-warm/[0.25] bg-lp-warm/[0.055] p-4 sm:p-5">
            <ExclamationTriangleIcon
              className="mt-0.5 h-5 w-5 shrink-0 text-lp-warm-ink2 dark:text-lp-warm-soft"
              aria-hidden="true"
            />
            <div className="text-[11.5px] leading-[1.95] text-[color:var(--lp-ink)]">
              <strong className="mb-1 block text-[11px] font-bold">سلب مسئولیت پژوهشی</strong>
              این سامانه یک نمونهٔ اولیه پژوهشی (Research Prototype) دانشگاهی است و پاسخ‌های آن
              صرفاً جنبهٔ راهنمایی دارند و الزام حقوقی ایجاد نمی‌کنند. برای تصمیم‌گیری‌های نهایی و
              رسمی، همواره به ادارهٔ آموزش دانشکدهٔ مربوطه یا آخرین نسخه‌های رسمی ابلاغ‌شدهٔ
              آیین‌نامه‌ها مراجعه فرمایید.
            </div>
          </div>
        </Reveal>
      </div>
    </section>
  )
}
