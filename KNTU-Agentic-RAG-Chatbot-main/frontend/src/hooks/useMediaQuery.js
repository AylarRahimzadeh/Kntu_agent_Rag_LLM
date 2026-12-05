import { useCallback, useSyncExternalStore } from 'react'

// Reactive `window.matchMedia` wrapper (roadmap 1.1).
//
// The chat workspace needs to know whether it is at `xl` (inline sources
// panel) or below it (sources drawer/sheet). CSS already hides the right
// surface, but click behaviour must differ, so JS needs the same breakpoint.
function subscribe(query, onChange) {
  if (typeof window === 'undefined' || !window.matchMedia) return () => {}
  const mql = window.matchMedia(query)
  if (mql.addEventListener) {
    mql.addEventListener('change', onChange)
    return () => mql.removeEventListener('change', onChange)
  }
  mql.addListener(onChange)
  return () => mql.removeListener(onChange)
}

export function useMediaQuery(query) {
  const subscribeToQuery = useCallback((onChange) => subscribe(query, onChange), [query])
  const getSnapshot = useCallback(
    () => (typeof window === 'undefined' || !window.matchMedia ? false : window.matchMedia(query).matches),
    [query]
  )
  return useSyncExternalStore(subscribeToQuery, getSnapshot, () => false)
}

export default useMediaQuery
