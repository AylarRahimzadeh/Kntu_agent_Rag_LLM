import { useEffect, useRef } from 'react'
import { useReducedMotion } from 'motion/react'

/**
 * Radial "signal fan" behind the stats band.
 *
 * Three layers of thin rays are born, swell, thin out and fade on their own
 * cycles; a pointer nearby only nudges the local rays. The palette is KNTU
 * blue/teal (light) and mint/blue (dark), so it belongs to this page.
 */
const LIGHT_PALETTE = [
  [27, 58, 107],
  [17, 79, 150],
  [14, 124, 134],
  [43, 90, 156],
]

const DARK_PALETTE = [
  [94, 234, 212],
  [127, 179, 232],
  [155, 224, 122],
  [255, 178, 122],
]

const LAYERS = [
  {
    count: 40,
    reach: 0.82,
    alpha: [0.10, 0.18],
    width: [1.2, 2.0],
    cycle: [0.07, 0.14],
    lean: 0.45,
    dots: false,
    glow: false,
  },
  {
    count: 22,
    reach: 0.92,
    alpha: [0.18, 0.32],
    width: [1.8, 2.8],
    cycle: [0.09, 0.17],
    lean: 0.75,
    dots: true,
    glow: false,
  },
  {
    count: 11,
    reach: 1,
    alpha: [0.34, 0.52],
    width: [2.6, 4.2],
    cycle: [0.11, 0.19],
    lean: 1,
    dots: true,
    glow: true,
  },
]

const TAU = Math.PI * 2

function angleDelta(a, b) {
  let diff = (a - b + Math.PI) % TAU
  if (diff < 0) diff += TAU
  return diff - Math.PI
}

function sampleColor(t, palette) {
  const clamped = Math.min(0.999, Math.max(0, t))
  const scaled = clamped * (palette.length - 1)
  const index = Math.floor(scaled)
  const mix = scaled - index
  const a = palette[index]
  const b = palette[Math.min(index + 1, palette.length - 1)]
  return [
    Math.round(a[0] + (b[0] - a[0]) * mix),
    Math.round(a[1] + (b[1] - a[1]) * mix),
    Math.round(a[2] + (b[2] - a[2]) * mix),
  ]
}

const randomBetween = (min, max) => min + Math.random() * (max - min)

export default function StatsFan({ paletteLight = LIGHT_PALETTE, paletteDark = DARK_PALETTE }) {
  const canvasRef = useRef(null)
  const reduce = useReducedMotion()

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return undefined
    const ctx = canvas.getContext('2d')
    if (!ctx) return undefined

    let width = 0
    let height = 0
    let bars = []
    let frame = 0
    let visible = true
    let disposed = false

    let presence = 0
    let presenceTarget = 0
    let pointer = 0
    let pointerTarget = 0
    let pointerV = 0
    let pointerVTarget = 0

    const readPalette = () =>
      document.documentElement.classList.contains('dark') ? paletteDark : paletteLight
    let palette = readPalette()

    const build = () => {
      const rect = canvas.getBoundingClientRect()
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      width = Math.max(1, Math.floor(rect.width))
      height = Math.max(1, Math.floor(rect.height))
      canvas.width = Math.floor(width * dpr)
      canvas.height = Math.floor(height * dpr)
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)

      const density = Math.min(Math.max(width / 900, 0.5), 1.4)
      const spread = Math.PI
      const center = -Math.PI / 2
      const reach = Math.min(width * 0.5, height * 1.5)

      const next = []

      LAYERS.forEach((layer, layerIndex) => {
        const count = Math.round(layer.count * density)
        for (let index = 0; index < count; index += 1) {
          const ratio = count === 1 ? 0.5 : index / (count - 1)
          const offset = (ratio - 0.5) * spread
          const focus = Math.cos(offset * 0.96)

          next.push({
            angle: center + offset + (Math.random() - 0.5) * 0.035,
            position: (ratio - 0.5) * 2,
            base:
              reach *
              layer.reach *
              (0.5 + focus * 0.4) *
              randomBetween(0.85, 1.15) *
              (Math.random() < 0.34 ? randomBetween(0.35, 0.68) : 1),
            amplitude: randomBetween(6, 26) * (0.7 + layer.reach * 0.4),
            phase: (ratio * 7.3 + layerIndex * 0.37 + Math.random() * 0.22) % 1,
            cycle: randomBetween(layer.cycle[0], layer.cycle[1]),
            alpha: randomBetween(layer.alpha[0], layer.alpha[1]),
            width: randomBetween(layer.width[0], layer.width[1]),
            lean: layer.lean,
            dot: layer.dots,
            glow: layer.glow,
            bright: (index + layerIndex) % 2 === 0,
            color: sampleColor(ratio, palette),
          })
        }
      })

      bars = next
    }

    const draw = (time) => {
      const seconds = time / 1000
      ctx.clearRect(0, 0, width, height)
      ctx.lineCap = 'round'

      const originX = width / 2
      const originY = height * 1.04

      const cursorX = ((pointer + 1) / 2) * width
      const cursorY = ((pointerV + 1) / 2) * height
      const cursorAngle = Math.atan2(cursorY - originY, cursorX - originX)
      const cursorDist = Math.hypot(cursorX - originX, cursorY - originY)

      for (const bar of bars) {
        const rate = bar.cycle
        const u = (((seconds * rate + bar.phase) % 1) + 1) % 1

        const rise = Math.min(1, u / 0.12)
        const smoothRise = rise * rise * (3 - 2 * rise)

        let envelope
        let thickness

        if (bar.bright) {
          const decay = Math.pow(1 - u, 1.4)
          envelope = smoothRise * (0.2 + 0.8 * decay)
          thickness = bar.width * (0.8 + 1.35 * decay)
        } else {
          const swell = Math.sin(Math.PI * u)
          envelope = 0.1 + 0.9 * Math.pow(swell, 1.4) * smoothRise
          thickness = bar.width * (0.6 + 0.85 * swell)
        }

        // A small floor keeps the fan legible at every phase of the cycle.
        const alpha = Math.min(0.95, bar.alpha * (0.3 + 0.7 * envelope))

        const swing = Math.sin(u * Math.PI * 2 + bar.phase * 6) * (bar.bright ? 0.05 : 0.032)
        const angle = bar.angle + swing

        const length = bar.base + Math.sin(u * Math.PI * 2 + bar.phase * 4) * bar.amplitude

        const angular = angleDelta(angle, cursorAngle)
        const angularFalloff = Math.exp(-(angular * angular) / 0.05)
        const radialFalloff = Math.exp(-Math.pow((length - cursorDist) / (height * 0.5), 2))
        const local = presence * angularFalloff * (0.4 + 0.6 * radialFalloff)

        const nudge = local * (5 + Math.sin(seconds * 1.5 + bar.phase * 5) * 3.5)
        const tilt = local * 0.03 * Math.sin(seconds * 1.2 + bar.phase * 4)
        const finalAngle = angle + tilt

        const tipX =
          originX + Math.cos(finalAngle) * length + Math.cos(finalAngle + Math.PI / 2) * nudge
        const tipY =
          originY + Math.sin(finalAngle) * length + Math.sin(finalAngle + Math.PI / 2) * nudge

        // The front layer gets a soft halo behind the solid stroke, so the fan
        // reads as a deliberate chart instead of a faint haze.
        if (bar.glow) {
          ctx.strokeStyle = `rgba(${bar.color[0]}, ${bar.color[1]}, ${bar.color[2]}, ${(alpha * 0.16).toFixed(3)})`
          ctx.lineWidth = thickness * 2.2
          ctx.beginPath()
          ctx.moveTo(originX, originY)
          ctx.lineTo(tipX, tipY)
          ctx.stroke()
        }

        ctx.strokeStyle = `rgba(${bar.color[0]}, ${bar.color[1]}, ${bar.color[2]}, ${alpha.toFixed(3)})`
        ctx.lineWidth = thickness
        ctx.beginPath()
        ctx.moveTo(originX, originY)
        ctx.lineTo(tipX, tipY)
        ctx.stroke()

        if (bar.dot && alpha > 0.06) {
          const dotAlpha = Math.min(0.95, alpha * 1.35)
          if (bar.glow) {
            ctx.fillStyle = `rgba(${bar.color[0]}, ${bar.color[1]}, ${bar.color[2]}, ${(dotAlpha * 0.25).toFixed(3)})`
            ctx.beginPath()
            ctx.arc(tipX, tipY, thickness * 2.0 + 1.4, 0, Math.PI * 2)
            ctx.fill()
          }
          ctx.fillStyle = `rgba(${bar.color[0]}, ${bar.color[1]}, ${bar.color[2]}, ${dotAlpha.toFixed(3)})`
          ctx.beginPath()
          ctx.arc(tipX, tipY, thickness * 1.15 + 0.6, 0, Math.PI * 2)
          ctx.fill()
        }
      }
    }

    const tick = (time) => {
      if (disposed) return
      presence += (presenceTarget - presence) * 0.07
      pointer += (pointerTarget - pointer) * 0.06
      pointerV += (pointerVTarget - pointerV) * 0.06
      draw(reduce ? 900 : time)
      if (!visible) return
      frame = requestAnimationFrame(tick)
    }

    const start = () => {
      if (disposed) return
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(tick)
    }

    build()
    draw(reduce ? 900 : 0)

    if (!reduce) start()

    const observer = new ResizeObserver(() => {
      build()
      draw(reduce ? 900 : 0)
    })
    observer.observe(canvas)

    const onPointer = (event) => {
      const rect = canvas.getBoundingClientRect()
      const pad = 32
      const inside =
        event.clientX >= rect.left - pad &&
        event.clientX <= rect.right + pad &&
        event.clientY >= rect.top - pad &&
        event.clientY <= rect.bottom + pad

      presenceTarget = inside ? 1 : 0
      if (inside) {
        pointerTarget = Math.max(
          -1,
          Math.min(1, ((event.clientX - rect.left) / Math.max(1, rect.width)) * 2 - 1),
        )
        pointerVTarget = Math.max(
          -1,
          Math.min(1, ((event.clientY - rect.top) / Math.max(1, rect.height)) * 2 - 1),
        )
      }
    }
    window.addEventListener('pointermove', onPointer, { passive: true })

    const visibility = new IntersectionObserver(
      (entries) => {
        const entry = entries[0]
        if (!entry) return
        visible = entry.isIntersecting
        if (visible && !reduce) start()
        else cancelAnimationFrame(frame)
      },
      { rootMargin: '120px' },
    )
    visibility.observe(canvas)

    const themeWatcher = new MutationObserver(() => {
      palette = readPalette()
      build()
      draw(reduce ? 900 : 0)
    })
    themeWatcher.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['class'],
    })

    return () => {
      disposed = true
      cancelAnimationFrame(frame)
      observer.disconnect()
      visibility.disconnect()
      themeWatcher.disconnect()
      window.removeEventListener('pointermove', onPointer)
    }
  }, [reduce, paletteLight, paletteDark])

  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0">
      <canvas ref={canvasRef} className="h-full w-full" />
    </div>
  )
}
