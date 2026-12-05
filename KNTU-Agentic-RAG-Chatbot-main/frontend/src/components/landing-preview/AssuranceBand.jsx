import HorizonArcs from './HorizonArcs'
import { Reveal } from './primitives'

/**
 * The closing assurance band: one factual sentence about the system's
 * guarantees, a quiet link into the FAQ, and the warm horizon arcs.
 */
export default function AssuranceBand() {
  return (
    <section
      id="assurance"
      className="lp-assurance-band relative overflow-hidden"
    >
      <div
        aria-hidden="true"
        className="lp-assurance-bg pointer-events-none absolute inset-0 [mask-image:linear-gradient(to_bottom,transparent_0%,black_10%,black_90%,transparent_100%)]"
      />
      <div className="relative z-10 mx-auto w-full max-w-[1320px] px-4 pt-10 sm:px-6 sm:pt-12 lg:px-8">
        <Reveal>
          <div className="flex flex-col items-center justify-center gap-4 text-center sm:flex-row">
            <div className="flex shrink-0 items-center gap-3">
              <span className="text-[8.5px] font-semibold tracking-[0.1em] text-[color:var(--lp-dim)]">
                دسترسی پژوهشی
              </span>
              <a
                href="#faq"
                className="border-b border-[color:var(--lp-line-2)] pb-0.5 text-[10.5px] font-medium text-[color:var(--lp-ink)] transition-colors hover:border-[color:var(--lp-ink)]"
              >
                پرسش دیگری داری؟
              </a>
            </div>
          </div>
        </Reveal>
      </div>

      <HorizonArcs />
    </section>
  )
}
