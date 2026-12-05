import { useInView } from '../../hooks/useInView'
import GalaxyOrbit from './GalaxyOrbit'

/**
 * The brand pause after the four-step explanation.
 *
 * A spiral-galaxy canvas sits behind the copy. When the section scrolls into
 * view, "نوطوس" simply appears, dissolves, and hands the stage to the Persian
 * motto. Reduced-motion visitors get the final sentence immediately.
 */
export default function OrbitMotto() {
  const [sectionRef, inView] = useInView({ threshold: 0.35 })

  return (
    <section
      ref={sectionRef}
      id="motto"
      className={`lp-motto relative overflow-hidden py-20 sm:py-28${inView ? ' is-playing' : ''}`}
    >
      <GalaxyOrbit className="lp-motto-galaxy" particleCount={620} rotationSpeed={0.9} />
      <div aria-hidden="true" className="lp-motto-veil pointer-events-none absolute inset-0" />

      <div className="relative z-10 mx-auto w-full max-w-[1040px] px-4 text-center sm:px-6">
        <div className="lp-motto-stage">
          <span className="lp-motto-intro" aria-hidden="true">
            <span className="lp-motto-intro-word">نوطوس</span>
          </span>

          <p className="lp-motto-fa lp-display">
            نشانِ <span className="lp-motto-accent">وقت‌شناس</span>، تکیه‌گاهِ واقعیِ سوال‌ها
          </p>
        </div>
      </div>
    </section>
  )
}
