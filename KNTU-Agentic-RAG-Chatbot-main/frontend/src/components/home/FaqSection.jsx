import { PlusIcon, MinusIcon } from '@heroicons/react/24/outline'
import { faqItems } from '../../data/faqData'

export default function FaqSection() {
  return (
    <section
      id="faq"
      aria-labelledby="faq-title"
      className="scroll-mt-24 border-t border-borderSubtle bg-surface py-16 transition-colors sm:py-24"
    >
      <div className="mx-auto w-full max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="mx-auto max-w-2xl text-center">
          <h2 id="faq-title" className="text-xl font-bold text-ink sm:text-2xl">
            پرسش‌های متداول
          </h2>
          <p className="mt-3 text-body text-muted">
            پاسخ کوتاه به پرسش‌های رایج دربارهٔ سامانه و محدودهٔ پاسخ‌گویی آن.
          </p>
        </div>

        <div className="mx-auto mt-8 max-w-[760px] space-y-3 sm:mt-10">
          {faqItems.map((item) => (
            <details
              key={item.id}
              className="group rounded-xl border border-borderSubtle bg-surface shadow-card transition-colors focus-within:ring-2 focus-within:ring-primary ui-hover-border"
            >
              <summary className="flex min-h-[56px] cursor-pointer list-none select-none items-center justify-between gap-4 rounded-xl px-4 py-3.5 outline-none sm:px-5">
                <span className="flex-1 text-start text-body font-semibold text-ink">
                  {item.question}
                </span>

                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-surfaceMuted text-primary transition-colors group-open:bg-primarySolid group-open:text-white">
                  <PlusIcon className="h-4 w-4 block group-open:hidden" aria-hidden="true" />
                  <MinusIcon className="h-4 w-4 hidden group-open:block" aria-hidden="true" />
                </span>
              </summary>

              <div className="border-t border-borderSubtle px-4 pb-4 pt-3 text-body leading-[1.9] text-muted sm:px-5 sm:pb-5">
                {item.answer}
              </div>
            </details>
          ))}
        </div>
      </div>
    </section>
  )
}
