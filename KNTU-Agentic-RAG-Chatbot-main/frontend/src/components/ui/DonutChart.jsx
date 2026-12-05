/**
 * Lightweight SVG donut chart (no dependency).
 * data: [{ label, value, color }] where color is any CSS color (token var or
 * hex inside the chart allowlist). `formatValue` localises the legend digits.
 */
export default function DonutChart({
  data = [],
  size = 160,
  thickness = 20,
  centerLabel,
  centerValue,
  ariaLabel = 'نمودار سهم وضعیت‌ها',
  formatValue = (value) => value,
}) {
  const total = data.reduce((s, d) => s + d.value, 0) || 1
  const radius = (size - thickness) / 2
  const circ = 2 * Math.PI * radius
  let offset = 0

  return (
    <div className="flex items-center gap-5" role="group" aria-label={ariaLabel}>
      <div className="relative flex-shrink-0" style={{ width: size, height: size }}>
        <svg viewBox={`0 0 ${size} ${size}`} className="w-full h-full -rotate-90" aria-hidden="true">
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="currentColor"
            className="text-kntu-gray-100 dark:text-night-700"
            strokeWidth={thickness}
          />
          {data.map((d, i) => {
            const len = (d.value / total) * circ
            const seg = (
              <circle
                key={i}
                cx={size / 2}
                cy={size / 2}
                r={radius}
                fill="none"
                stroke={d.color}
                strokeWidth={thickness}
                strokeDasharray={`${len} ${circ - len}`}
                strokeDashoffset={-offset}
                strokeLinecap="butt"
              >
                <title>{`${d.label}: ${formatValue(d.value)}`}</title>
              </circle>
            )
            offset += len
            return seg
          })}
        </svg>
        {(centerValue != null || centerLabel) && (
          <div className="absolute inset-0 flex flex-col items-center justify-center">
            {centerValue != null && (
              <span className="text-2xl font-bold text-kntu-gray-900 dark:text-night-text tabular-nums">{centerValue}</span>
            )}
            {centerLabel && <span className="text-xs text-kntu-gray-600 dark:text-night-muted">{centerLabel}</span>}
          </div>
        )}
      </div>

      <div className="space-y-2 min-w-0">
        {data.map((d, i) => (
          <div key={i} className="flex items-center gap-2 text-sm">
            <span className="h-3 w-3 rounded-sm flex-shrink-0" style={{ background: d.color }} />
            <span className="text-kntu-gray-700 dark:text-night-muted truncate">{d.label}</span>
            <span className="font-bold text-kntu-gray-900 dark:text-night-text tabular-nums mr-auto">{formatValue(d.value)}</span>
          </div>
        ))}
      </div>
    </div>
  )
}
