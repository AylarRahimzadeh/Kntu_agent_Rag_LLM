/**
 * Curated example on the public landing page (roadmap 1.4).
 *
 * This is not invented marketing copy: the question, answer points, source
 * excerpts and node paths are taken from a real answer produced by this system
 * (backend `chat_messages` row for the question below), with the student-memory
 * prefix removed. The source metadata comes from the regulation's front-matter.
 *
 * If the corpus changes, update this file together with the "آیین‌نامه آموزشی"
 * sample and keep the wording of `excerpt` identical to the stored document —
 * the whole point of this section is that a visitor can verify the citation.
 */
export const landingSample = {
  question: 'شرایط فارغ‌التحصیلی در دورهٔ کارشناسی چیست؟',
  lead: 'بر اساس آیین‌نامهٔ آموزشی دورهٔ کارشناسی، شرایط فراغت از تحصیل به شرح زیر است:',
  points: [
    {
      text: 'گذراندن حداقل ۱۳۰ واحد درسی طبق برنامهٔ مصوب شورای آموزشی',
      source: 1,
    },
    {
      text: 'کسب میانگین کل حداقل ۱۲ از ۲۰',
      source: 2,
    },
    {
      text: 'گذراندن تمام دروس اجباری رشته',
      source: null,
    },
  ],
  caution:
    'اگر میانگین کل دانشجو در پایان دوره کمتر از ۱۲ باشد، مطابق تبصره‌ها امکان گذراندن درس‌های جبرانی بررسی می‌شود.',
  provenance:
    'برگرفته از پاسخ واقعی سامانه به همین پرسش. متن پاسخ و منابع، عیناً از خروجی بازیابی‌شده آمده و ویرایش محتوایی نشده است.',
  sources: [
    {
      id: 1,
      article: 'ماده ۱',
      title: 'آیین‌نامهٔ آموزشی دورهٔ کارشناسی',
      nodePath: 'فصل ۱ ‹ ماده ۱',
      excerpt:
        'ماده ۱: حداقل واحد لازم برای فارغ‌التحصیلی دانشجویان کارشناسی ۱۳۰ واحد می‌باشد.',
      approvedAt: '۱۳۹۲/۰۶/۱۲',
      issuedBy: 'شورای آموزشی دانشگاه',
      isCurrent: true,
    },
    {
      id: 2,
      article: 'تبصره ۲',
      title: 'آیین‌نامهٔ آموزشی دورهٔ کارشناسی',
      nodePath: 'فصل ۱ ‹ ماده ۱ ‹ تبصره ۲',
      excerpt: 'تبصره ۲: میانگین کل دانشجو در هنگام فراغت از تحصیل نباید کمتر از ۱۲ باشد.',
      approvedAt: '۱۳۹۲/۰۶/۱۲',
      issuedBy: 'شورای آموزشی دانشگاه',
      isCurrent: true,
    },
  ],
}
