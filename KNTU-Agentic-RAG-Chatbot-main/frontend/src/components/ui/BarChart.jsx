/**
 * Lightweight vertical bar chart (no dependency). data: [{ label, value }].
 */
export default function BarChart({ data = [], height = 180, color = 'bg-kntu-navy', accent = 'group-hover:bg-kntu-navyLight' }) {
  const max = Math.max(1, ...data.map((d) => d.value))

  return (
    <div className="w-full" style={{ height }}>
      <div className="flex items-end justify-between gap-2 h-full">
        {data.map((d, i) => {
          const pct = (d.value / max) * 100
          return (
            <div key={i} className="group flex-1 flex flex-col items-center justify-end h-full gap-2 min-w-0">
              <span className="text-xs font-bold text-kntu-gray-900 dark:text-night-text opacity-0 group-hover:opacity-100 transition-opacity tabular-nums">
                {d.value}
              </span>
              <div className="w-full flex items-end justify-center h-full">
                <div
                  className={`w-full max-w-[2.5rem] rounded-t-md ${color} ${accent} transition-colors origin-bottom animate-growBar`}
                  style={{ height: `${pct}%`, animationDelay: `${i * 60}ms` }}
                  title={`${d.label}: ${d.value}`}
                />
              </div>
              <span className="text-xs text-kntu-gray-600 dark:text-night-muted truncate w-full text-center">
                {d.label}
              </span>
            </div>
          )
        })}
      </div>
    </div>
  )
}
