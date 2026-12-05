import { useRef, useState } from 'react'
import {
  CheckCircleIcon,
  DocumentTextIcon,
  LinkIcon,
} from '@heroicons/react/24/outline'
import {
  motion,
  useMotionValue,
  useReducedMotion,
  useSpring,
  useTransform,
} from 'motion/react'
import ChatMock from './ChatMock'
import { useInView } from '../../hooks/useInView'

/**
 * The living chat window, lifted out of the hero and placed after the
 * four-step explanation. It behaves like a product demo: the window is laid
 * out immediately (so the page never jumps), but its choreography waits until
 * the section is actually on screen. The replay control stays in the header.
 */
export default function ChatShowcase() {
  const reduceMotion = useReducedMotion()
  const windowRef = useRef(null)
  const [demoKey, setDemoKey] = useState(0)
  const [sectionRef, inView] = useInView({ threshold: 0.2 })

  // Pointer-driven tilt. The spring keeps the motion soft and the values stay
  // inside ±3.6° so the window still reads as a document, not a toy.
  const rawX = useMotionValue(0)
  const rawY = useMotionValue(0)
  const springX = useSpring(rawX, { stiffness: 90, damping: 20, mass: 0.6 })
  const springY = useSpring(rawY, { stiffness: 90, damping: 20, mass: 0.6 })
  const rotateX = useTransform(springY, [-0.5, 0.5], [3.6, -3.6])
  const rotateY = useTransform(springX, [-0.5, 0.5], [-3.6, 3.6])

  const handleWindowPointer = (event) => {
    if (reduceMotion || event.pointerType !== 'mouse') return
    const el = windowRef.current
    if (!el) return
    const rect = el.getBoundingClientRect()
    const nx = Math.max(-0.5, Math.min(0.5, (event.clientX - rect.left) / rect.width - 0.5))
    const ny = Math.max(-0.5, Math.min(0.5, (event.clientY - rect.top) / rect.height - 0.5))
    rawX.set(nx)
    rawY.set(ny)
    el.style.setProperty('--gx', `${event.clientX - rect.left}px`)
    el.style.setProperty('--gy', `${event.clientY - rect.top}px`)
  }

  const resetWindow = () => {
    rawX.set(0)
    rawY.set(0)
  }

  return (
    <section
      ref={sectionRef}
      id="live-demo"
      className={`lp-showcase relative scroll-mt-24 py-16 sm:py-24${inView ? ' is-live' : ''}`}
    >
      <div className="relative mx-auto w-full max-w-[1320px] px-4 sm:px-6 lg:px-8">
        <div className="lp-showcase-motto">
          <div className="lp-showcase-motto-line">
            <span className="lp-showcase-motto-rule" aria-hidden="true" />
            <p className="lp-showcase-motto-title lp-latin">NASIR’S ORBIT</p>
            <span className="lp-showcase-motto-rule" aria-hidden="true" />
          </div>
          <p className="lp-showcase-motto-sub lp-latin">TRANSFORMING UNIVERSITY SUPPORT</p>
        </div>

        <div
          className="relative mx-auto max-w-[920px]"
          onPointerMove={handleWindowPointer}
          onPointerLeave={resetWindow}
        >
          <div
            aria-hidden="true"
            className="absolute inset-x-[12%] -top-8 h-24 rounded-[100%] bg-[radial-gradient(closest-side,rgba(94,234,212,0.28),transparent)] blur-2xl"
          />
          <div
            aria-hidden="true"
            className="absolute inset-x-[18%] -bottom-10 h-28 rounded-[100%] bg-[radial-gradient(closest-side,rgba(17,79,150,0.55),transparent)] blur-3xl"
          />

          <motion.div
            className="relative"
            initial={reduceMotion ? false : { opacity: 0, y: 40, scale: 0.98 }}
            whileInView={{ opacity: 1, y: 0, scale: 1 }}
            viewport={{ once: true, amount: 0.2 }}
            transition={{ duration: 0.85, ease: [0.22, 1, 0.36, 1] }}
            style={{ transformPerspective: 1200 }}
          >
            <motion.div
              ref={windowRef}
              className="lp-window"
              style={
                reduceMotion
                  ? { transformPerspective: 1200 }
                  : { rotateX, rotateY, transformPerspective: 1200 }
              }
            >
              <div className="lp-window-breathe">
                <ChatMock
                  key={demoKey}
                  replay={demoKey > 0}
                  onReplay={() => setDemoKey((value) => value + 1)}
                />
                <div className="lp-window-glare" aria-hidden="true" />
              </div>
            </motion.div>
          </motion.div>

          <span className="lp-citation-comet" aria-hidden="true">
            ۱
          </span>

          {/* Floating proof cards */}
          <div className="absolute -start-[195px] top-[22%] hidden w-[175px] min-[1360px]:block">
            <div className="lp-seq" style={{ '--d': '700ms' }}>
              <div className="lp-float">
                <div className="lp-glass lp-arrival rounded-2xl p-3.5 shadow-[0_28px_60px_-30px_rgba(0,0,0,0.9)]">
                  <div className="flex items-center justify-between">
                    <span className="text-[8.5px] text-white/40">منبع استنادی</span>
                    <DocumentTextIcon className="h-3.5 w-3.5 text-lp-mint" />
                  </div>
                  <p className="mt-1.5 text-[12px] font-semibold text-white">ماده ۱ · آیین‌نامه</p>
                  <p className="mt-1 text-[9px] leading-relaxed text-white/40">
                    متن عیناً از سند استخراج شده است
                  </p>
                  <div className="mt-2 flex items-center gap-1.5 rounded-lg border border-lp-teal-soft/[0.20] bg-lp-teal-soft/[0.06] px-2 py-1 text-[8px] text-lp-mint">
                    <CheckCircleIcon className="h-3 w-3" />
                    نسخهٔ جاری
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="absolute -end-[195px] bottom-[18%] hidden w-[180px] min-[1360px]:block">
            <div className="lp-seq" style={{ '--d': '820ms' }}>
              <div className="lp-float-slow">
                <div className="lp-glass lp-arrival-late rounded-2xl p-3.5 shadow-[0_28px_60px_-30px_rgba(0,0,0,0.9)]">
                  <div className="flex items-center gap-2">
                    <span className="flex h-7 w-7 items-center justify-center rounded-full border border-lp-teal-soft/[0.25] bg-lp-teal-soft/[0.10] text-lp-mint">
                      <LinkIcon className="h-3.5 w-3.5" />
                    </span>
                    <div>
                      <p className="text-[10.5px] font-semibold text-white">۲ منبع استنادی</p>
                      <p className="text-[8.5px] text-white/40">ماده ۱ و تبصره ۲</p>
                    </div>
                  </div>
                  <div className="mt-3 h-1 overflow-hidden rounded-full bg-white/10">
                    <div className="h-full w-[72%] rounded-full bg-gradient-to-l from-lp-teal-soft/[0.80] to-lp-blue-200" />
                  </div>
                  <p className="mt-2 flex items-center justify-between text-[8px] text-white/[0.35]">
                    <span>اعتبارسنجی شواهد</span>
                    <span className="text-lp-mint/[0.80]">کافی</span>
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>

        <p
          className="lp-seq mt-5 flex items-center justify-center gap-2 text-[8.5px] tracking-[0.02em] text-[color:var(--lp-muted)]"
          style={{ '--d': '1100ms' }}
        >
          <span className="relative flex h-1.5 w-1.5">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-lp-teal-soft/[0.60]" />
            <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-lp-teal-soft" />
          </span>
          <span className="lp-latin text-[9px] font-semibold tracking-[0.08em]">NOTUS</span>
          <span className="h-2.5 w-px bg-[color:var(--lp-line-2)]" />
          یک فضای زندهٔ پرسش و پاسخ بر پایهٔ مصوبات جاری
        </p>
      </div>
    </section>
  )
}
