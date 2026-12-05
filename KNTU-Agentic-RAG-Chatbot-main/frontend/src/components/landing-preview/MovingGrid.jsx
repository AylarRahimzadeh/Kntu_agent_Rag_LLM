/**
 * Graph-paper grid with short colour runs travelling along the lines, ported
 * from the reference design. Deterministic hashing keeps the layout stable
 * between renders.
 */
const CELL = 24

function hash(seed, salt) {
  let h = Math.imul(seed + 1, 374761393) + Math.imul(salt + 1, 668265263)
  h = Math.imul(h ^ (h >>> 13), 1274126177)
  h ^= h >>> 16
  return (h >>> 0) / 4294967296
}

function buildTicks(seed, count) {
  return Array.from({ length: count }, (_, index) => {
    const vertical = index % 2 === 0
    const duration = 5.5 + hash(seed, index + 13) * 3.5
    return {
      vertical,
      cellX: 1 + Math.floor(hash(seed, index + 1) * 11),
      cellY: 1 + Math.floor(hash(seed, index + 4) * 4),
      length: CELL * (2 + Math.floor(hash(seed, index + 7) * 2)),
      travel: 220 + hash(seed, index + 11) * 130,
      alpha: 0.35 + hash(seed, index + 9) * 0.3,
      duration,
      delay: hash(seed, index + 17) * duration,
    }
  })
}

export default function MovingGrid({ seed = 0, count = 4, className = '' }) {
  const ticks = buildTicks(seed, count)

  return (
    <div aria-hidden="true" className={`pointer-events-none absolute inset-0 overflow-hidden ${className}`}>
      <div
        className="absolute inset-0"
        style={{
          opacity: 0.6,
          backgroundImage:
            'linear-gradient(to right, var(--lp-line) 1px, transparent 1px), linear-gradient(to bottom, var(--lp-line) 1px, transparent 1px)',
          backgroundSize: `${CELL}px ${CELL}px`,
          WebkitMaskImage:
            'radial-gradient(ellipse 92% 90% at 64% 26%, black 12%, rgba(0,0,0,0.55) 58%, transparent 88%)',
          maskImage:
            'radial-gradient(ellipse 92% 90% at 64% 26%, black 12%, rgba(0,0,0,0.55) 58%, transparent 88%)',
        }}
      />

      {ticks.map((tick, index) => (
        <span
          key={index}
          className="lp-grid-run"
          style={{
            left: tick.vertical ? tick.cellX * CELL : undefined,
            bottom: tick.vertical ? tick.cellY * CELL : undefined,
            top: tick.vertical ? undefined : tick.cellY * CELL,
            right: tick.vertical ? undefined : tick.cellX * CELL,
            width: tick.vertical ? 1 : tick.length,
            height: tick.vertical ? tick.length : 1,
            backgroundImage: tick.vertical
              ? 'linear-gradient(to top, color-mix(in oklab, var(--run-color) var(--run-pct), transparent), transparent)'
              : 'linear-gradient(to left, color-mix(in oklab, var(--run-color) var(--run-pct), transparent), transparent)',
            animationName: tick.vertical ? 'lp-grid-run-up, lp-grid-hue' : 'lp-grid-run-left, lp-grid-hue',
            animationDuration: `${tick.duration.toFixed(2)}s, ${(tick.duration * 1.8).toFixed(2)}s`,
            animationDelay: `-${tick.delay.toFixed(2)}s, -${(tick.delay * 1.3).toFixed(2)}s`,
            '--travel': `${Math.round(tick.travel)}px`,
            '--run-base': 'rgb(var(--lp-c-accent))',
            '--run-pct': `${Math.round(tick.alpha * 100)}%`,
          }}
        />
      ))}
    </div>
  )
}
