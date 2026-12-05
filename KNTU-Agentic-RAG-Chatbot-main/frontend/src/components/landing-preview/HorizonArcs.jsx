import { useEffect, useRef } from 'react'
import {
  motion,
  useMotionValue,
  useReducedMotion,
  useSpring,
  useTransform,
} from 'motion/react'

/**
 * Warm horizon arcs above the closing CTA.
 *
 * Each ring answers the cursor with its own lag, rotation and drift, so the
 * group reads as one slow breathing surface. The ring gradient lives in CSS
 * (`.lp-arc-ring`) so the light/dark palettes stay in one place.
 */
const RING_COUNT = 22
const WEIGHTS = [1, 1.3, 1.7, 1.4]

const ARCS = Array.from({ length: RING_COUNT }, (_, index) => {
  const progress = index / (RING_COUNT - 1)
  return {
    size: 220 + index * 40,
    thickness: WEIGHTS[index % WEIGHTS.length],
    opacity: 0.9 - progress * 0.5,
    rotate: 2 + progress * 2.8,
    shift: 6 + progress * 14,
    pulse: 4.6 + (index % 5) * 0.9,
    delay: -index * 0.32,
  }
})

function ArcRing({ size, thickness, opacity, rotate, shift, pulse, delay, index, sx, sy }) {
  const direction = index % 2 === 0 ? 1 : -0.72
  const rotation = useTransform(sx, (value) => value * rotate * direction)
  const translateX = useTransform(sx, (value) => value * shift * direction)
  const translateY = useTransform(sy, (value) => value * shift * 0.4)
  const scale = useTransform(sy, (value) => 1 + value * 0.02)

  const mask = `radial-gradient(closest-side, transparent calc(100% - ${thickness}px), black calc(100% - ${thickness}px))`

  return (
    <motion.div
      aria-hidden="true"
      className="absolute bottom-0 left-1/2 rounded-full"
      style={{
        width: size,
        height: size,
        marginLeft: -size / 2,
        marginBottom: -size / 2,
        rotate: rotation,
        x: translateX,
        y: translateY,
        scale,
      }}
    >
      <div
        className="lp-arc-ring h-full w-full rounded-full"
        style={{
          WebkitMaskImage: mask,
          maskImage: mask,
          opacity,
          '--arc-min': `${(opacity * 0.18).toFixed(2)}`,
          '--arc-max': `${Math.min(1, opacity * 1.18).toFixed(2)}`,
          animation: `lp-arc-pulse ${pulse}s ease-in-out ${delay}s infinite, lp-arc-breathe ${(pulse * 1.55).toFixed(1)}s ease-in-out ${(delay * 0.8).toFixed(2)}s infinite`,
        }}
      />
    </motion.div>
  )
}

export default function HorizonArcs() {
  const reduce = useReducedMotion()
  const sectionRef = useRef(null)

  const rawX = useMotionValue(0)
  const rawY = useMotionValue(0)
  const sx = useSpring(rawX, { stiffness: 42, damping: 20, mass: 0.7 })
  const sy = useSpring(rawY, { stiffness: 38, damping: 22, mass: 0.8 })

  useEffect(() => {
    if (reduce) return undefined
    const node = sectionRef.current
    if (!node) return undefined

    const update = (event) => {
      const rect = node.getBoundingClientRect()
      const clamp = (value) => Math.max(-1, Math.min(1, value))
      rawX.set(clamp(((event.clientX - (rect.left + rect.width / 2)) / rect.width) * 2))
      rawY.set(clamp(((event.clientY - (rect.top + rect.height / 2)) / rect.height) * 2))
    }

    const reset = () => {
      rawX.set(0)
      rawY.set(0)
    }

    node.addEventListener('pointermove', update, { passive: true })
    node.addEventListener('pointerleave', reset, { passive: true })

    return () => {
      node.removeEventListener('pointermove', update)
      node.removeEventListener('pointerleave', reset)
    }
  }, [rawX, rawY, reduce])

  return (
    <div ref={sectionRef} aria-hidden="true" className="relative overflow-hidden">
      <div className="lp-assurance-glow pointer-events-none absolute inset-x-0 bottom-0 h-[70%]" />
      <div className="relative h-[210px] sm:h-[300px]">
        {ARCS.map((arc, index) => (
          <ArcRing
            key={arc.size}
            {...arc}
            index={index}
            sx={reduce ? rawX : sx}
            sy={reduce ? rawY : sy}
          />
        ))}
        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-px bg-gradient-to-r from-transparent via-lp-warm-soft/40 to-transparent" />
      </div>
    </div>
  )
}
