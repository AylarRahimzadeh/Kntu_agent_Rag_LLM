/**
 * Tiny trend line for KPI cards (roadmap 1.3).
 *
 * Values are chronological; the newest point sits on the **left** (RTL time
 * axis, matching LineChart). Colour comes from the parent's `currentColor`, so
 * the caller sets the semantic tone with a text utility and no hex value is
 * hard-coded here. The numeric value is always rendered as text next to it,
 * which is why the SVG itself is hidden from assistive tech.
 */
export default function Sparkline({ values = [], className = '', strokeWidth = 2 }) {
  if (!values.length) return null

  const W = 120
  const H = 32
  const padX = 2
  const padY = 5
  const max = Math.max(1, ...values)
  const min = Math.min(0, ...values)
  const span = max - min || 1

  const x = (index) => W - padX - (index * (W - padX * 2)) / Math.max(1, values.length - 1)
  const y = (value) => H - padY - ((value - min) / span) * (H - padY * 2)

  const points = values.map((value, index) => [x(index), y(value)])
  const line = points.map(([px, py], index) => `${index === 0 ? 'M' : 'L'} ${px},${py}`).join(' ')
  const area = `${line} L ${points[points.length - 1][0]},${H - padY} L ${points[0][0]},${H - padY} Z`
  const last = points[points.length - 1]
  const peak = points.reduce((best, point) => (point[1] < best[1] ? point : best), points[0])

  return (
    <svg
      viewBox={`0 0 ${W} ${H}`}
      preserveAspectRatio="none"
      className={`h-8 w-full ${className}`}
      aria-hidden="true"
      focusable="false"
    >
      <path d={area} fill="currentColor" opacity="0.14" />
      <path
        d={line}
        fill="none"
        stroke="currentColor"
        strokeWidth={strokeWidth}
        strokeLinecap="round"
        strokeLinejoin="round"
        vectorEffect="non-scaling-stroke"
      />
      {peak && <circle cx={peak[0]} cy={peak[1]} r="1.6" fill="currentColor" />}
      {last && <circle cx={last[0]} cy={last[1]} r="2.2" fill="currentColor" />}
    </svg>
  )
}
