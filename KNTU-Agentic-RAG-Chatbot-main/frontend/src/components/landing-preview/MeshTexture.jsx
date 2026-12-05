import { useEffect, useRef } from 'react'
import { useReducedMotion } from 'motion/react'

/**
 * Silk / mesh gradient for the top-right of the hero.
 *
 * A low-resolution buffer is repainted from a slowly rotating, twice-warped
 * noise field and sampled anisotropically, so it reads as stretched fibres
 * instead of a flat blur. The palette is the KNTU navy → blue → teal → green
 * spectrum, so it belongs to this product rather than the design lab.
 *
 * Integer hashing (no Math.sin) keeps a ~360×200 field at a few milliseconds,
 * and the draw loop is capped at ~30fps.
 */
const STOPS = [
  [0, [8, 22, 42]],
  [0.3, [17, 79, 150]],
  [0.55, [14, 124, 134]],
  [0.8, [43, 90, 156]],
  [1, [127, 179, 232]],
]

const clamp01 = (value) => (value < 0 ? 0 : value > 1 ? 1 : value)
const smoothstep = (t) => t * t * (3 - 2 * t)

function hash2(x, y) {
  let h = Math.imul(x, 374761393) + Math.imul(y, 668265263)
  h = Math.imul(h ^ (h >>> 13), 1274126177)
  h ^= h >>> 16
  return (h >>> 0) / 4294967296
}

function noise2(x, y) {
  const xi = Math.floor(x)
  const yi = Math.floor(y)
  const xf = smoothstep(x - xi)
  const yf = smoothstep(y - yi)
  const a = hash2(xi, yi)
  const b = hash2(xi + 1, yi)
  const c = hash2(xi, yi + 1)
  const d = hash2(xi + 1, yi + 1)
  return a * (1 - xf) * (1 - yf) + b * xf * (1 - yf) + c * (1 - xf) * yf + d * xf * yf
}

function fbm(x, y) {
  return noise2(x, y) * 0.66 + noise2(x * 2.07 + 13.1, y * 2.07 + 7.3) * 0.34
}

function ramp(value) {
  const v = clamp01(value)
  for (let i = 0; i < STOPS.length - 1; i += 1) {
    const [at, color] = STOPS[i]
    const [nextAt, nextColor] = STOPS[i + 1]
    if (v <= nextAt) {
      const span = nextAt - at || 1
      const mix = smoothstep(clamp01((v - at) / span))
      return [
        color[0] + (nextColor[0] - color[0]) * mix,
        color[1] + (nextColor[1] - color[1]) * mix,
        color[2] + (nextColor[2] - color[2]) * mix,
      ]
    }
  }
  return STOPS[STOPS.length - 1][1]
}

export default function MeshTexture({ className = '' }) {
  const canvasRef = useRef(null)
  const reduce = useReducedMotion()

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return undefined
    const ctx = canvas.getContext('2d')
    if (!ctx) return undefined

    let buffer = document.createElement('canvas')
    let bufferCtx = buffer.getContext('2d')
    let image = null
    let width = 0
    let height = 0
    let frame = 0
    let visible = true
    let disposed = false
    let lastDraw = 0
    let clock = 0

    const build = () => {
      const rect = canvas.getBoundingClientRect()
      width = Math.max(1, Math.floor(rect.width))
      height = Math.max(1, Math.floor(rect.height))

      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      canvas.width = Math.floor(width * dpr)
      canvas.height = Math.floor(height * dpr)
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.imageSmoothingEnabled = true

      buffer = document.createElement('canvas')
      buffer.width = Math.max(120, Math.min(420, Math.round(width / 3)))
      buffer.height = Math.max(90, Math.min(260, Math.round(height / 3)))
      bufferCtx = buffer.getContext('2d')
      image = bufferCtx ? bufferCtx.createImageData(buffer.width, buffer.height) : null
    }

    const draw = (seconds) => {
      if (!bufferCtx || !image) return
      const bw = buffer.width
      const bh = buffer.height
      const data = image.data

      const time = seconds * 0.2
      const angle = seconds * 0.04
      const cos = Math.cos(angle)
      const sin = Math.sin(angle)

      for (let y = 0; y < bh; y += 1) {
        const ny = y / (bh - 1) - 0.5
        for (let x = 0; x < bw; x += 1) {
          const nx = x / (bw - 1) - 0.5

          const rx = nx * cos - ny * sin
          const ry = nx * sin + ny * cos

          const warpX = fbm(rx * 2.3 + time * 0.8, ry * 1.7 - time * 0.55) - 0.5
          const warpY = fbm(rx * 2.3 + 8.3 - time * 0.5, ry * 1.7 + 3.1 + time * 0.7) - 0.5

          const fibre = fbm(
            rx * 10.5 + warpX * 7 + time * 2.6,
            ry * 2.1 + warpY * 3 + time * 0.9,
          )
          const detail = noise2(
            rx * 26 + warpX * 5 + time * 3.4,
            ry * 4.4 + warpY * 2 + time * 1.2,
          )

          const flow = 0.52 + rx * 0.95 - ry * 0.42 + warpX * 0.55 + warpY * 0.22
          const value = clamp01(flow + (fibre - 0.5) * 0.3 + (detail - 0.5) * 0.1)

          const [r, g, b] = ramp(value)

          const sheenX = nx - 0.24
          const sheenY = ny + 0.26
          const sheen = Math.exp(-(sheenX * sheenX * 5.5 + sheenY * sheenY * 7.5))
          const grain = 0.93 + fibre * 0.16 + detail * 0.08 + sheen * 0.1
          const dither = (hash2(x * 3 + 1, y * 5 + 7) - 0.5) * 3.2

          const index = (y * bw + x) * 4
          data[index] = Math.min(255, r * grain + dither)
          data[index + 1] = Math.min(255, g * grain + dither)
          data[index + 2] = Math.min(255, b * grain + dither)
          data[index + 3] = 255
        }
      }

      bufferCtx.putImageData(image, 0, 0)
      ctx.clearRect(0, 0, width, height)
      ctx.drawImage(buffer, 0, 0, width, height)
    }

    const tick = (time) => {
      if (disposed) return
      if (time - lastDraw > 32) {
        clock += Math.min(64, time - (lastDraw || time)) / 1000
        draw(clock)
        lastDraw = time
      }
      if (!visible) return
      frame = requestAnimationFrame(tick)
    }

    const start = () => {
      if (disposed) return
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(tick)
    }

    build()
    draw(reduce ? 3.5 : 0)

    if (!reduce) start()

    const observer = new ResizeObserver(() => {
      build()
      draw(clock)
    })
    observer.observe(canvas)

    const visibility = new IntersectionObserver(
      (entries) => {
        const entry = entries[0]
        if (!entry) return
        visible = entry.isIntersecting
        if (visible && !reduce) start()
        else cancelAnimationFrame(frame)
      },
      { rootMargin: '160px' },
    )
    visibility.observe(canvas)

    return () => {
      disposed = true
      cancelAnimationFrame(frame)
      observer.disconnect()
      visibility.disconnect()
    }
  }, [reduce])

  return (
    <div aria-hidden="true" className={`lp-mesh ${className}`}>
      <canvas ref={canvasRef} />
      <div className="lp-mesh-striations" />
    </div>
  )
}
