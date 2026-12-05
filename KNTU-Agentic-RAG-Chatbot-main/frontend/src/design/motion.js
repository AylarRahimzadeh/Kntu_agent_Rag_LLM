// Motion system — one file of durations, easings, reusable variants (Phase 12.4).
// CSS-only (no animation library): keeps the bundle small and works offline.
// Rules enforced here: transform + opacity only; entrance once; streaming chat
// tokens and long lists are never animated beyond the first screenful.

export const MOTION = {
  // Roadmap 0.5: every interaction lasts 150–250ms; hover is a fixed 180ms
  // (--hover-duration in tokens.css). Slow is capped at 250ms, never 300+.
  durationMs: { fast: 150, base: 200, slow: 250 },
  hoverMs: 180,
  easing: {
    standard: 'cubic-bezier(0.22, 1, 0.36, 1)',
    hover: 'ease',
  },
  // Stagger step for card grids; capped so long lists finish quickly.
  staggerStepMs: 60,
  staggerCapMs: 360,
  // Roadmap 0.5: no stagger after the first screenful. Lists longer than this
  // must not use MotionCard / entrance staggering at all.
  staggerLimit: 8,
}

/**
 * Stagger delay for card grids.
 * @param {number} index position in the grid
 * @param {number} limit items beyond this index appear immediately (default 8)
 * @returns {{ '--stagger': string } | undefined}
 */
export function staggerStyle(index = 0, limit = MOTION.staggerLimit) {
  if (!Number.isFinite(index) || index < 0 || index >= limit) return undefined
  const ms = Math.min(index * MOTION.staggerStepMs, MOTION.staggerCapMs)
  return { '--stagger': `${ms}ms` }
}

// Re-exported for backward compatibility; the real hook lives in hooks/.
export { usePrefersReducedMotion } from '../hooks/usePrefersReducedMotion'
