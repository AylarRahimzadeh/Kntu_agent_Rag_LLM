import { useEffect, useRef } from 'react'

/**
 * Autonomous astrolabe + spiral-arm atmosphere for the hero.
 *
 * No pointer listeners, hover states or cursor parallax: it simply drifts at
 * 60fps. Layering is absolute below the hero copy (content sits above it), so
 * the headline and CTAs stay crisp. Canvas 2D is deliberate here because the
 * project is Vite + React + JavaScript (no Three.js installed).
 */

const TAU = Math.PI * 2

const DEFAULT_PALETTE = {
  light: {
    nebula: ['99, 102, 241', '14, 165, 190', '224, 160, 70'],
    arms: ['56, 189, 248', '129, 110, 247', '224, 160, 70'],
    rings: ['27, 58, 107', '14, 124, 134', '99, 102, 241', '43, 90, 156'],
    tick: '27, 58, 107',
    core: '125, 211, 252',
    coreAlt: '196, 181, 253',
    coreHot: '255, 246, 226',
    gold: '214, 146, 58',
    star: '99, 102, 241',
    glow: '186, 230, 253',
  },
  dark: {
    nebula: ['99, 102, 241', '34, 211, 238', '255, 201, 132'],
    arms: ['34, 211, 238', '196, 181, 253', '255, 201, 132'],
    rings: ['94, 234, 212', '127, 179, 232', '196, 181, 253', '155, 224, 122'],
    tick: '127, 232, 216',
    core: '165, 243, 252',
    coreAlt: '199, 210, 254',
    coreHot: '255, 252, 240',
    gold: '255, 201, 132',
    star: '199, 210, 254',
    glow: '94, 234, 212',
  },
}

export default function AstrolabeOrbit({
  className = '',
  ringCount = 6,
  speed = 1,
  palette = DEFAULT_PALETTE,
}) {
  const canvasRef = useRef(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return undefined
    const ctx = canvas.getContext('2d')
    if (!ctx) return undefined

    let width = 0
    let height = 0
    let radius = 1
    let centerX = 0
    let centerY = 0
    let density = 1
    let frame = 0
    let visible = true
    let disposed = false
    let startedAt = performance.now()
    let dust = []
    let spiralStars = []

    const motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)')
    let reduce = motionQuery.matches
    let isDark = document.documentElement.classList.contains('dark')

    const readPalette = () => (isDark ? palette.dark : palette.light) || DEFAULT_PALETTE.light

    const build = () => {
      const rect = canvas.getBoundingClientRect()
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      width = Math.max(1, Math.floor(rect.width))
      height = Math.max(1, Math.floor(rect.height))
      canvas.width = Math.floor(width * dpr)
      canvas.height = Math.floor(height * dpr)
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      centerX = width / 2
      centerY = height * 0.5
      radius = Math.max(120, Math.min(width * 0.46, height * 0.58))
      density = Math.min(1, Math.max(0.42, width / 1200))

      const colors = readPalette()

      dust = Array.from({ length: Math.round(170 * density) }, (_, index) => {
        const seed = index * 12.9898
        return {
          angle: (seed * 78.233) % TAU,
          distance: Math.sqrt(((seed * 43.17) % 1 + 1) % 1) * radius * 0.98,
          size: index % 11 === 0 ? 1.35 : 0.65,
          twinkle: 0.5 + (index % 7) * 0.17,
          phase: seed,
          color: index % 5 === 0 ? colors.glow : colors.star,
        }
      })

      spiralStars = Array.from({ length: Math.round(120 * density) }, (_, index) => {
        const arm = index % 3
        const ratio = 0.08 + Math.pow(Math.random(), 0.7) * 0.9
        return {
          radiusRatio: ratio,
          theta: arm * (TAU / 3) + Math.log(ratio * 12 + 0.4) * 2.1 + (Math.random() - 0.5) * 0.35,
          size: 0.55 + Math.random() * 1.5,
          alpha: 0.2 + Math.random() * 0.45,
          twinkle: 0.5 + Math.random() * 1.7,
          phase: Math.random() * TAU,
          color: index % 4 === 0 ? colors.gold : colors.arms[arm % colors.arms.length],
          omega: speed * (0.012 + 0.045 / (0.3 + ratio)),
        }
      })
    }

    const drawNebula = (time, colors) => {
      const blobs = [
        { x: -0.26, y: -0.16, r: 0.52, color: colors.nebula[0], phase: 0.2 },
        { x: 0.3, y: 0.18, r: 0.48, color: colors.nebula[1], phase: 2.1 },
        { x: 0.08, y: -0.32, r: 0.42, color: colors.nebula[2], phase: 4.2 },
      ]
      for (const blob of blobs) {
        const driftX = Math.sin(time * 0.06 + blob.phase) * radius * 0.05
        const driftY = Math.cos(time * 0.045 + blob.phase) * radius * 0.04
        const gradient = ctx.createRadialGradient(
          blob.x * radius + driftX,
          blob.y * radius + driftY,
          0,
          blob.x * radius + driftX,
          blob.y * radius + driftY,
          radius * blob.r,
        )
        gradient.addColorStop(0, `rgba(${blob.color}, ${isDark ? 0.13 : 0.1})`)
        gradient.addColorStop(0.55, `rgba(${blob.color}, ${isDark ? 0.055 : 0.045})`)
        gradient.addColorStop(1, 'rgba(0, 0, 0, 0)')
        ctx.fillStyle = gradient
        ctx.fillRect(-radius, -radius, radius * 2, radius * 2)
      }
    }

    const drawArms = (time, colors) => {
      ctx.lineCap = 'round'
      ctx.lineJoin = 'round'
      const pattern = time * 0.035 * speed
      const coreR = radius * 0.08

      for (let arm = 0; arm < 3; arm += 1) {
        const color = colors.arms[arm % colors.arms.length]
        const path = new Path2D()
        for (let segment = 0; segment <= 92; segment += 1) {
          const t = segment / 92
          const r = coreR + t * (radius * 0.97 - coreR)
          const angle = arm * (TAU / 3) + Math.log(r / coreR) * 2.05 + pattern
          const x = Math.cos(angle) * r
          const y = Math.sin(angle) * r
          if (segment === 0) path.moveTo(x, y)
          else path.lineTo(x, y)
        }

        const gradient = ctx.createRadialGradient(0, 0, coreR * 0.4, 0, 0, radius)
        gradient.addColorStop(0, `rgba(${colors.gold}, 1)`)
        gradient.addColorStop(0.22, `rgba(${color}, 1)`)
        gradient.addColorStop(0.72, `rgba(${color}, 0.35)`)
        gradient.addColorStop(1, `rgba(${color}, 0)`)
        ctx.strokeStyle = gradient

        ctx.globalAlpha = isDark ? 0.1 : 0.1
        ctx.lineWidth = Math.max(20, radius * 0.1)
        ctx.stroke(path)
        ctx.globalAlpha = isDark ? 0.17 : 0.18
        ctx.lineWidth = Math.max(6, radius * 0.028)
        ctx.stroke(path)
        ctx.globalAlpha = isDark ? 0.34 : 0.34
        ctx.lineWidth = Math.max(1, radius * 0.0035)
        ctx.stroke(path)
      }
      ctx.globalAlpha = 1
    }

    const drawRing = (time, colors, index, tickTotal) => {
      const fraction = 0.3 + (index / Math.max(1, ringCount - 1)) * 0.64
      const r = radius * fraction
      const color = colors.rings[index % colors.rings.length]
      const baseAlpha = (isDark ? 0.24 : 0.14) + (1 - fraction) * (isDark ? 0.14 : 0.07)

      ctx.beginPath()
      ctx.arc(0, 0, r, 0, TAU)
      ctx.strokeStyle = `rgba(${color}, ${baseAlpha.toFixed(3)})`
      ctx.lineWidth = 1
      ctx.stroke()

      const step = TAU / tickTotal
      const rotation = time * speed * (0.026 + 0.05 / (0.3 + fraction)) + index * 0.37
      const longEvery = tickTotal >= 60 ? 6 : 4

      for (let tick = 0; tick < tickTotal; tick += 1) {
        const angle = tick * step + rotation
        const long = tick % longEvery === 0
        const len = long ? 5.5 : 2.4
        const alpha = long
          ? (isDark ? 0.4 : 0.22)
          : (isDark ? 0.19 : 0.11)
        const cos = Math.cos(angle)
        const sin = Math.sin(angle)
        ctx.beginPath()
        ctx.moveTo(cos * (r - len), sin * (r - len))
        ctx.lineTo(cos * (r + len), sin * (r + len))
        ctx.strokeStyle = `rgba(${colors.tick}, ${alpha.toFixed(3)})`
        ctx.lineWidth = long ? 1 : 0.75
        ctx.stroke()
      }

      if (index === ringCount - 1 && width > 680) {
        ctx.font = '7px Vazirmatn, Arial, sans-serif'
        ctx.textAlign = 'center'
        ctx.textBaseline = 'middle'
        ctx.fillStyle = `rgba(${colors.tick}, ${isDark ? 0.34 : 0.2})`
        for (let label = 0; label < 12; label += 1) {
          const angle = (label / 12) * TAU - Math.PI / 2
          const x = Math.cos(angle) * (r + 16)
          const y = Math.sin(angle) * (r + 16)
          ctx.fillText(`${label * 30}°`, x, y)
        }
      }
    }

    const draw = (now) => {
      const time = reduce ? 6 : (now - startedAt) / 1000
      const colors = readPalette()
      const pulse = 1 + 0.055 * Math.sin(time * 0.72)

      ctx.clearRect(0, 0, width, height)
      ctx.save()
      ctx.translate(centerX, centerY)
      ctx.rotate(-0.05)

      drawNebula(time, colors)

      ctx.globalCompositeOperation = isDark ? 'lighter' : 'source-over'
      drawArms(time, colors)

      const tickTotal = Math.max(36, Math.round((width > 680 ? 72 : 48) * (0.72 + density * 0.28)))
      for (let index = 0; index < ringCount; index += 1) {
        drawRing(time, colors, index, tickTotal)
      }

      // Soft radial pulses travelling out through the rings.
      for (let pulseIndex = 0; pulseIndex < 2; pulseIndex += 1) {
        const phase = ((time * 0.115 + pulseIndex * 0.5) % 1 + 1) % 1
        const r = radius * (0.22 + phase * 0.78)
        const alpha = (1 - phase) * (isDark ? 0.17 : 0.12)
        ctx.beginPath()
        ctx.arc(0, 0, r, 0, TAU)
        ctx.strokeStyle = `rgba(${colors.glow}, ${alpha.toFixed(3)})`
        ctx.lineWidth = 1.4
        ctx.stroke()
      }

      // Inner spiral stars.
      for (const star of spiralStars) {
        const angle = star.theta + star.omega * time
        const r = radius * star.radiusRatio
        const x = Math.cos(angle) * r
        const y = Math.sin(angle) * r
        const twinkle = 0.65 + 0.35 * Math.sin(time * star.twinkle + star.phase)
        ctx.beginPath()
        ctx.arc(x, y, star.size, 0, TAU)
        ctx.fillStyle = `rgba(${star.color}, ${(star.alpha * twinkle).toFixed(3)})`
        ctx.fill()
      }

      // Ambient dust.
      for (const particle of dust) {
        const twinkle = 0.55 + 0.45 * Math.sin(time * particle.twinkle + particle.phase)
        const x = Math.cos(particle.angle) * particle.distance
        const y = Math.sin(particle.angle) * particle.distance
        ctx.beginPath()
        ctx.arc(x, y, particle.size, 0, TAU)
        ctx.fillStyle = `rgba(${particle.color}, ${((isDark ? 0.4 : 0.28) * twinkle).toFixed(3)})`
        ctx.fill()
      }

      // Orbiting nodes with smooth trails.
      const satellites = [
        { fraction: 0.44, speed: 0.07, phase: 0.3, size: 1.9, color: colors.glow },
        { fraction: 0.62, speed: 0.052, phase: 2.1, size: 2.2, color: colors.arms[0] },
        { fraction: 0.8, speed: 0.036, phase: 4.2, size: 2.5, color: colors.gold },
        { fraction: 0.94, speed: 0.025, phase: 1.2, size: 1.7, color: colors.arms[1] },
      ]
      for (const node of satellites) {
        const angle = node.phase + time * node.speed * speed
        const r = radius * node.fraction
        const trailCount = Math.round(22 * (0.65 + density * 0.35))
        for (let trail = 0; trail < trailCount; trail += 1) {
          const trailAngle = angle - trail * 0.016
          const alpha = (isDark ? 0.32 : 0.22) * (1 - trail / trailCount)
          ctx.beginPath()
          ctx.arc(
            Math.cos(trailAngle) * r,
            Math.sin(trailAngle) * r,
            node.size * (1 - trail / (trailCount * 1.8)),
            0,
            TAU,
          )
          ctx.fillStyle = `rgba(${node.color}, ${alpha.toFixed(3)})`
          ctx.fill()
        }
        const x = Math.cos(angle) * r
        const y = Math.sin(angle) * r
        ctx.beginPath()
        ctx.arc(x, y, node.size * 3.2, 0, TAU)
        ctx.fillStyle = `rgba(${node.color}, ${isDark ? 0.15 : 0.08})`
        ctx.fill()
        ctx.beginPath()
        ctx.arc(x, y, node.size, 0, TAU)
        ctx.fillStyle = `rgba(${node.color}, ${isDark ? 0.94 : 0.8})`
        ctx.fill()
      }

      // Radiant, gently pulsing core.
      const coreR = radius * 0.3 * pulse
      const core = ctx.createRadialGradient(0, 0, 0, 0, 0, coreR)
      core.addColorStop(0, `rgba(${colors.coreHot}, ${isDark ? 0.62 : 0.55})`)
      core.addColorStop(0.12, `rgba(${colors.gold}, ${isDark ? 0.46 : 0.42})`)
      core.addColorStop(0.38, `rgba(${colors.core}, ${isDark ? 0.17 : 0.13})`)
      core.addColorStop(0.7, `rgba(${colors.coreAlt}, ${isDark ? 0.06 : 0.045})`)
      core.addColorStop(1, 'rgba(0, 0, 0, 0)')
      ctx.fillStyle = core
      ctx.fillRect(-coreR, -coreR, coreR * 2, coreR * 2)

      ctx.beginPath()
      ctx.arc(0, 0, radius * 0.013 * pulse, 0, TAU)
      ctx.fillStyle = `rgba(${colors.coreHot}, ${isDark ? 0.95 : 0.78})`
      ctx.fill()

      const flare = ctx.createLinearGradient(-radius * 0.34, 0, radius * 0.34, 0)
      flare.addColorStop(0, 'rgba(0, 0, 0, 0)')
      flare.addColorStop(0.5, `rgba(${colors.gold}, ${isDark ? 0.3 : 0.24})`)
      flare.addColorStop(1, 'rgba(0, 0, 0, 0)')
      ctx.fillStyle = flare
      ctx.fillRect(-radius * 0.34, -0.7, radius * 0.68, 1.4)

      ctx.restore()
      ctx.globalCompositeOperation = 'source-over'
    }

    const tick = (now) => {
      if (disposed) return
      draw(now)
      if (!visible) return
      frame = requestAnimationFrame(tick)
    }

    const start = () => {
      if (disposed || reduce) return
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(tick)
    }

    const stop = () => cancelAnimationFrame(frame)

    const onMotionChange = () => {
      reduce = motionQuery.matches
      if (reduce) {
        stop()
        draw(performance.now())
      } else {
        startedAt = performance.now()
        start()
      }
    }

    const themeWatcher = new MutationObserver(() => {
      isDark = document.documentElement.classList.contains('dark')
      build()
      if (reduce) draw(performance.now())
    })
    themeWatcher.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['class'],
    })

    build()
    draw(performance.now())
    if (!reduce) start()

    const resizeObserver = new ResizeObserver(() => {
      build()
      if (reduce) draw(performance.now())
    })
    resizeObserver.observe(canvas)

    const visibility = new IntersectionObserver(
      (entries) => {
        const entry = entries[0]
        if (!entry) return
        visible = entry.isIntersecting
        if (visible && !reduce) start()
        else stop()
      },
      { rootMargin: '160px' },
    )
    visibility.observe(canvas)

    motionQuery.addEventListener('change', onMotionChange)

    return () => {
      disposed = true
      cancelAnimationFrame(frame)
      resizeObserver.disconnect()
      visibility.disconnect()
      themeWatcher.disconnect()
      motionQuery.removeEventListener('change', onMotionChange)
    }
  }, [ringCount, speed, palette])

  return (
    <div
      aria-hidden="true"
      className={`lp-astrolabe pointer-events-none select-none ${className}`}
    >
      <div className="lp-astrolabe-canvas pointer-events-none absolute inset-0">
        <canvas ref={canvasRef} className="h-full w-full" />
      </div>
    </div>
  )
}
