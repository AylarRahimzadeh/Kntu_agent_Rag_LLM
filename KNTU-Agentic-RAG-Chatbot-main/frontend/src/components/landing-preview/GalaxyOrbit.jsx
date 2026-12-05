import { useEffect, useRef } from 'react'

/**
 * Ambient spiral-galaxy canvas for the brand pause under the four-step card.
 *
 * Adapted to this project's React + Vite + JavaScript stack (there is no
 * Next.js runtime and no Three.js/R3F dependency). Canvas 2D keeps it light:
 * a warm core, four logarithmic arms, dust, orbit rings and a few satellites,
 * all rendered at device-pixel ratio and cleaned up on unmount.
 */

const TAU = Math.PI * 2

const DEFAULT_PALETTE = {
  light: {
    core: '208, 132, 42',
    coreHot: '255, 246, 224',
    arms: ['18, 48, 94', '10, 104, 114', '35, 78, 140', '92, 72, 135'],
    star: '190, 120, 40',
    dust: '96, 116, 142',
    ring: '43, 90, 156',
  },
  dark: {
    core: '255, 201, 132',
    coreHot: '255, 251, 238',
    arms: ['94, 234, 212', '127, 179, 232', '155, 224, 122', '203, 170, 255'],
    star: '255, 235, 190',
    dust: '190, 212, 238',
    ring: '94, 234, 212',
  },
}

const gaussian = () => {
  let u = 0
  let v = 0
  while (u === 0) u = Math.random()
  while (v === 0) v = Math.random()
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(TAU * v)
}

export default function GalaxyOrbit({
  className = '',
  particleCount = 560,
  rotationSpeed = 1,
  tilt = 0.56,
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
    let maxR = 1
    let centerX = 0
    let centerY = 0
    let particles = []
    let stars = []
    let satellites = []
    let frame = 0
    let visible = true
    let disposed = false
    let startedAt = performance.now()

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
      centerY = height / 2
      maxR = Math.max(80, Math.min(width * 0.44, height * 0.9))
      const colors = readPalette()
      const coreR = maxR * 0.055
      const arms = 4

      particles = []
      stars = []
      satellites = []

      for (let index = 0; index < particleCount; index += 1) {
        const arm = index % arms
        const spread = Math.pow(Math.random(), 0.68)
        const radius = coreR + spread * (maxR - coreR)
        const ratio = radius / maxR
        const jitterR = gaussian() * maxR * 0.028 * (0.35 + ratio)
        const r = Math.max(coreR * 0.35, radius + jitterR)
        const spiral = Math.log(r / coreR) * 2.15
        const scatter = gaussian() * (0.08 + ratio * 0.28)
        const theta = arm * (TAU / arms) + spiral + scatter
        const armColor = colors.arms[arm % colors.arms.length]
        const size = 0.6 + Math.random() * (ratio > 0.55 ? 1.45 : 2.3)
        const alpha = (0.24 + Math.random() * 0.4) * (1.08 - ratio * 0.42)
        const glow = Math.random() < 0.1

        particles.push({
          r,
          theta,
          omega: rotationSpeed * (0.015 + 0.045 / (0.3 + ratio)),
          color: armColor,
          size,
          alpha,
          glow,
          twinkle: 0.5 + Math.random() * 1.6,
          phase: Math.random() * TAU,
        })
      }

      for (let index = 0; index < Math.round(particleCount * 0.4); index += 1) {
        const angle = Math.random() * TAU
        const radius = Math.sqrt(Math.random()) * maxR * 1.06
        const bright = Math.random()
        stars.push({
          x: Math.cos(angle) * radius,
          y: Math.sin(angle) * radius,
          size: bright < 0.8 ? 0.6 + Math.random() * 0.9 : 1.4 + Math.random() * 1.2,
          alpha: 0.3 + Math.random() * 0.55,
          twinkle: 0.6 + Math.random() * 2,
          phase: Math.random() * TAU,
          color: bright < 0.22 ? colors.coreHot : colors.star,
        })
      }

      const satelliteRadii = [0.42, 0.64, 0.86]
      satellites = satelliteRadii.map((fraction, index) => ({
        radius: maxR * fraction,
        angle: index * 2.1 + 0.4,
        omega: rotationSpeed * (0.018 + 0.018 / (0.5 + fraction)),
        size: index === 1 ? 2.8 : 2.2,
        color: index === 2 ? colors.core : colors.ring,
      }))
    }

    const draw = (now) => {
      const time = reduce ? 7.5 : (now - startedAt) / 1000
      const colors = readPalette()

      ctx.clearRect(0, 0, width, height)
      ctx.save()
      ctx.translate(centerX, centerY)
      ctx.rotate(-0.18)
      ctx.scale(1, tilt)

      // Outer warm halo around the whole disc.
      const halo = ctx.createRadialGradient(0, 0, maxR * 0.02, 0, 0, maxR * 1.06)
      halo.addColorStop(0, `rgba(${colors.core}, ${isDark ? 0.3 : 0.16})`)
      halo.addColorStop(0.32, `rgba(${colors.core}, ${isDark ? 0.12 : 0.07})`)
      halo.addColorStop(0.72, `rgba(${colors.arms[1]}, ${isDark ? 0.07 : 0.035})`)
      halo.addColorStop(1, 'rgba(0, 0, 0, 0)')
      ctx.fillStyle = halo
      ctx.fillRect(-maxR * 1.1, -maxR * 1.1, maxR * 2.2, maxR * 2.2)

      // Orbital trajectories.
      ctx.lineWidth = 1
      for (let index = 0; index < 4; index += 1) {
        const radius = maxR * (0.3 + index * 0.21)
        ctx.beginPath()
        ctx.arc(0, 0, radius, 0, TAU)
        ctx.strokeStyle = `rgba(${colors.ring}, ${isDark ? 0.12 : 0.07})`
        ctx.stroke()
      }

      // Continuous logarithmic arms give the disc its spiral structure; the
      // star particles alone were too faint on the light canvas.
      ctx.globalCompositeOperation = isDark ? 'lighter' : 'source-over'
      ctx.lineCap = 'round'
      ctx.lineJoin = 'round'

      const coreR = maxR * 0.055
      const armCount = 4
      const pattern = time * 0.045

      for (let arm = 0; arm < armCount; arm += 1) {
        const armColor = colors.arms[arm % colors.arms.length]
        const path = new Path2D()
        const dustPath = new Path2D()

        for (let segment = 0; segment <= 110; segment += 1) {
          const t = segment / 110
          const radius = coreR + t * (maxR - coreR)
          const angle = arm * (TAU / armCount) + Math.log(radius / coreR) * 2.15 + pattern
          const x = Math.cos(angle) * radius
          const y = Math.sin(angle) * radius
          if (segment === 0) path.moveTo(x, y)
          else path.lineTo(x, y)

          const dustAngle = angle + 0.13
          const dx = Math.cos(dustAngle) * radius * 0.985
          const dy = Math.sin(dustAngle) * radius * 0.985
          if (segment === 0) dustPath.moveTo(dx, dy)
          else dustPath.lineTo(dx, dy)
        }

        const gradient = ctx.createRadialGradient(0, 0, coreR * 0.5, 0, 0, maxR)
        gradient.addColorStop(0, `rgba(${colors.coreHot}, 1)`)
        gradient.addColorStop(0.16, `rgba(${colors.core}, 1)`)
        gradient.addColorStop(0.46, `rgba(${armColor}, 1)`)
        gradient.addColorStop(1, `rgba(${armColor}, 0)`)
        ctx.strokeStyle = gradient

        ctx.globalAlpha = isDark ? 0.1 : 0.12
        ctx.lineWidth = Math.max(26, maxR * 0.11)
        ctx.stroke(path)

        ctx.globalAlpha = isDark ? 0.2 : 0.24
        ctx.lineWidth = Math.max(8, maxR * 0.034)
        ctx.stroke(path)

        ctx.globalAlpha = isDark ? 0.52 : 0.46
        ctx.lineWidth = Math.max(1.2, maxR * 0.004)
        ctx.stroke(path)

        if (!isDark) {
          ctx.globalCompositeOperation = 'source-over'
          ctx.globalAlpha = 0.09
          ctx.strokeStyle = `rgba(${colors.arms[0]}, 1)`
          ctx.lineWidth = Math.max(3, maxR * 0.014)
          ctx.stroke(dustPath)
          ctx.globalCompositeOperation = 'source-over'
        }
      }

      ctx.globalAlpha = 1

      // Dust and spiral stars.

      for (const star of stars) {
        const twinkle = 0.66 + 0.34 * Math.sin(time * star.twinkle + star.phase)
        ctx.beginPath()
        ctx.arc(star.x, star.y, star.size, 0, TAU)
        ctx.fillStyle = `rgba(${star.color}, ${(star.alpha * twinkle).toFixed(3)})`
        ctx.fill()
      }

      for (const particle of particles) {
        const angle = particle.theta + particle.omega * time
        const x = Math.cos(angle) * particle.r
        const y = Math.sin(angle) * particle.r
        const twinkle = 0.72 + 0.28 * Math.sin(time * particle.twinkle + particle.phase)
        const alpha = Math.min(0.9, particle.alpha * twinkle)

        if (particle.glow) {
          ctx.beginPath()
          ctx.arc(x, y, particle.size * 3.2, 0, TAU)
          ctx.fillStyle = `rgba(${particle.color}, ${(alpha * 0.13).toFixed(3)})`
          ctx.fill()
        }

        ctx.beginPath()
        ctx.arc(x, y, particle.size, 0, TAU)
        ctx.fillStyle = `rgba(${particle.color}, ${alpha.toFixed(3)})`
        ctx.fill()
      }

      // A few bright nodes travelling on the rings.
      for (const node of satellites) {
        const angle = node.angle + node.omega * time
        const x = Math.cos(angle) * node.radius
        const y = Math.sin(angle) * node.radius
        ctx.beginPath()
        ctx.arc(x, y, node.size * 3.4, 0, TAU)
        ctx.fillStyle = `rgba(${node.color}, ${isDark ? 0.14 : 0.09})`
        ctx.fill()
        ctx.beginPath()
        ctx.arc(x, y, node.size, 0, TAU)
        ctx.fillStyle = `rgba(${node.color}, ${isDark ? 0.95 : 0.7})`
        ctx.fill()
      }

      // Luminous core, built from a soft halo to a hot center.
      const coreHalo = ctx.createRadialGradient(0, 0, 0, 0, 0, maxR * 0.4)
      coreHalo.addColorStop(0, `rgba(${colors.coreHot}, ${isDark ? 0.95 : 0.88})`)
      coreHalo.addColorStop(0.1, `rgba(${colors.core}, ${isDark ? 0.72 : 0.62})`)
      coreHalo.addColorStop(0.42, `rgba(${colors.core}, ${isDark ? 0.2 : 0.16})`)
      coreHalo.addColorStop(1, 'rgba(0, 0, 0, 0)')
      ctx.fillStyle = coreHalo
      ctx.fillRect(-maxR * 0.42, -maxR * 0.42, maxR * 0.84, maxR * 0.84)

      ctx.beginPath()
      ctx.arc(0, 0, maxR * 0.032, 0, TAU)
      ctx.fillStyle = `rgba(${colors.coreHot}, ${isDark ? 1 : 0.95})`
      ctx.fill()

      // Thin cross flare in the galactic plane.
      const flare = ctx.createLinearGradient(-maxR * 0.5, 0, maxR * 0.5, 0)
      flare.addColorStop(0, 'rgba(0, 0, 0, 0)')
      flare.addColorStop(0.5, `rgba(${colors.coreHot}, ${isDark ? 0.45 : 0.34})`)
      flare.addColorStop(1, 'rgba(0, 0, 0, 0)')
      ctx.fillStyle = flare
      ctx.fillRect(-maxR * 0.5, -0.7, maxR, 1.4)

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

    const stop = () => {
      cancelAnimationFrame(frame)
    }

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
      { rootMargin: '180px' },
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
  }, [particleCount, rotationSpeed, tilt, palette])

  return (
    <div aria-hidden="true" className={`pointer-events-none select-none absolute inset-0 ${className}`}>
      <canvas ref={canvasRef} className="h-full w-full" />
    </div>
  )
}
