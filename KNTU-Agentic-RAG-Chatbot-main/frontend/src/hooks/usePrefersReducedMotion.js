import { useSyncExternalStore } from 'react'

// Roadmap 0.5: a real, reactive prefers-reduced-motion hook.
// - Subscribes to the media query, so toggling the OS setting updates live
//   without a reload (the previous helper only read the value once).
// - SSR-safe: the server snapshot is always `false`.
//
// Use this for JS-driven motion (Typewriter, GSAP timelines, auto-rotating
// carousels). CSS animations already honor the media query in index.css and
// motion/react honors it globally via <MotionConfig reducedMotion="user">.
const QUERY = '(prefers-reduced-motion: reduce)'

function subscribe(onChange) {
  if (typeof window === 'undefined' || !window.matchMedia) return () => {}
  const mql = window.matchMedia(QUERY)
  if (mql.addEventListener) {
    mql.addEventListener('change', onChange)
    return () => mql.removeEventListener('change', onChange)
  }
  // Safari < 14 fallback
  mql.addListener(onChange)
  return () => mql.removeListener(onChange)
}

function getSnapshot() {
  if (typeof window === 'undefined' || !window.matchMedia) return false
  return window.matchMedia(QUERY).matches
}

export function usePrefersReducedMotion() {
  return useSyncExternalStore(subscribe, getSnapshot, () => false)
}

export default usePrefersReducedMotion
