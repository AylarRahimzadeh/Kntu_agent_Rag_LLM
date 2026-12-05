import { useId } from 'react'

/**
 * Lightweight area/line chart (no dependency).
 *
 * Visual design:
 *   - The line itself is a smooth Catmull-Rom-style Bezier (tension 0.2) so
 *     transitions between points feel organic, not jagged.
 *   - The area fill uses a 3-stop vertical gradient that fades to fully
 *     transparent at the baseline — softer than the original 2-stop ramp.
 *   - Each data point has a translucent "halo" + a white ring + the dot,
 *     for a chip-like look that reads well over the gradient.
 *   - Labels render in HTML beneath the SVG so they keep their real font size
 *     regardless of how aggressively the SVG is stretched (the previous SVG
 *     <text> elements got distorted with preserveAspectRatio="none").
 *
 * Roadmap 1.3:
 *   - RTL time axis by default: the oldest point is on the right, the newest on
 *     the left, matching Persian reading direction.
 *   - Dense series (10/13 buckets) only print every Nth label so a month or a
 *     quarter never becomes a wall of overlapping dates; the full series is
 *     still available to screen readers through the caller's alt table.
 *   - Each dot carries a native tooltip (`<title>`) with the formatted value.
 *
 * Data: [{ label, value, date? }]
 */
export default function LineChart({
  data = [],
  height = 240,
  rtl = true,
  formatValue = (value) => String(value),
  ariaLabel = 'نمودار روند',
}) {
  const gradientId = `lc-fill-${useId().replace(/:/g, '')}`
  const W = 600
  const H = height
  const padX = 28
  const padY = 36 // breathing room top + bottom
  const max = Math.max(1, ...data.map((d) => d.value))
  const n = data.length

  // RTL: index 0 (oldest) sits on the right edge; LTR keeps the classic order.
  const x = (i) =>
    rtl
      ? W - padX - (i * (W - padX * 2)) / Math.max(1, n - 1)
      : padX + (i * (W - padX * 2)) / Math.max(1, n - 1)
  const y = (v) => H - padY - (v / max) * (H - padY * 2)
  const baseY = H - padY

  const points = data.map((d, i) => [x(i), y(d.value)])

  // Catmull-Rom → Bezier conversion: control points sit 1/6 of the chord
  // between the *neighbours* of each endpoint, which gives a smooth pass
  // through every data point without overshoot.
  const tension = 0.18
  const smoothLine = (() => {
    if (points.length === 0) return ''
    if (points.length === 1) return `M ${points[0][0]},${points[0][1]}`
    let d = `M ${points[0][0]},${points[0][1]}`
    for (let i = 0; i < points.length - 1; i++) {
      const p0 = points[i - 1] || points[i]
      const p1 = points[i]
      const p2 = points[i + 1]
      const p3 = points[i + 2] || p2
      const c1x = p1[0] + (p2[0] - p0[0]) * tension
      const c1y = p1[1] + (p2[1] - p0[1]) * tension
      const c2x = p2[0] - (p3[0] - p1[0]) * tension
      const c2y = p2[1] - (p3[1] - p1[1]) * tension
      d += ` C ${c1x},${c1y} ${c2x},${c2y} ${p2[0]},${p2[1]}`
    }
    return d
  })()

  const areaPath =
    points.length > 0
      ? `${smoothLine} L ${points[points.length - 1][0]},${baseY} L ${points[0][0]},${baseY} Z`
      : ''

  const labelStep = Math.ceil(n / 8)

  return (
    <div className="w-full">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="block w-full overflow-visible"
        style={{ height }}
        preserveAspectRatio="none"
        role="img"
        aria-label={ariaLabel}
      >
        <defs>
          <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#5B8AC9" stopOpacity="0.42" />
            <stop offset="55%" stopColor="#5B8AC9" stopOpacity="0.12" />
            <stop offset="100%" stopColor="#5B8AC9" stopOpacity="0" />
          </linearGradient>
        </defs>

        {/* baseline + gridlines */}
        {[0.25, 0.5, 0.75, 1].map((g, i) => (
          <line
            key={i}
            x1={padX}
            x2={W - padX}
            y1={H - padY - g * (H - padY * 2)}
            y2={H - padY - g * (H - padY * 2)}
            stroke="currentColor"
            className="text-kntu-gray-200 dark:text-night-700"
            strokeWidth="1"
            strokeDasharray="3 5"
            vectorEffect="non-scaling-stroke"
          />
        ))}

        {areaPath && <path d={areaPath} fill={`url(#${gradientId})`} />}

        {smoothLine && (
          <path
            d={smoothLine}
            fill="none"
            stroke="#1B3A6B"
            className="dark:[stroke:#5B8AC9]"
            strokeWidth="3"
            strokeLinejoin="round"
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
          />
        )}

        {/* Dots: outer halo + white ring + filled core for a clean chip look */}
        {points.map((p, i) => (
          <g key={i}>
            <title>{`${data[i].label} — ${formatValue(data[i].value)}`}</title>
            <circle
              cx={p[0]}
              cy={p[1]}
              r="9"
              fill="#1B3A6B"
              className="dark:[fill:#5B8AC9]"
              fillOpacity="0.12"
              vectorEffect="non-scaling-stroke"
            />
            <circle
              cx={p[0]}
              cy={p[1]}
              r="5"
              fill="white"
              className="dark:[fill:#0B1220]"
              vectorEffect="non-scaling-stroke"
            />
            <circle
              cx={p[0]}
              cy={p[1]}
              r="3.2"
              fill="#1B3A6B"
              className="dark:[fill:#5B8AC9]"
              vectorEffect="non-scaling-stroke"
            />
          </g>
        ))}
      </svg>

      {/* X-axis labels rendered in HTML so they don't stretch with the SVG.
          RTL order matches the reversed x mapping above. Labels are spread with
          `justify-between` and only the meaningful ones are rendered, so Persian
          weekday names keep their natural width instead of being truncated to
          the width of a 1/7 grid cell on a phone. */}
      <div
        className="mt-3 flex justify-between gap-2 px-[4%] text-xs text-kntu-gray-600 dark:text-night-muted"
        dir={rtl ? 'rtl' : 'ltr'}
      >
        {data.map((d, i) => {
          const shown = i % labelStep === 0 || i === n - 1
          if (!shown) return null
          // On a phone, printing every visible label makes Persian weekdays
          // collide; keep every second one (the full series stays in the alt
          // table and every label keeps its native tooltip).
          const mobileHidden = n > 4 && Math.floor(i / labelStep) % 2 === 1
          return (
            <span
              key={i}
              className={`whitespace-nowrap text-center ${mobileHidden ? 'hidden sm:inline' : ''}`}
              title={d.label}
            >
              {d.label}
            </span>
          )
        })}
      </div>
    </div>
  )
}
