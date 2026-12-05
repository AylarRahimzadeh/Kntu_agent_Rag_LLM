import { useCallback, useEffect, useRef, useState } from 'react'

/**
 * One independent, retryable resource (roadmap 1.2/1.3).
 *
 * Every dashboard section owns its own request so a slow or broken endpoint
 * cannot blank the rest of the page. A sequence counter discards stale
 * responses after a retry (the second response must not be overwritten by the
 * first one arriving late).
 *
 *   const analytics = useResource(() => getAnalytics(days), [days])
 *   analytics.loading / .error / .data / .updatedAt / .reload()
 *
 * `deps` re-runs the loader when they change (e.g. the selected date range);
 * keep the loader inline and list its inputs in `deps`.
 */
export default function useResource(loader, deps = []) {
  const [state, setState] = useState({
    data: null,
    loading: true,
    error: false,
    updatedAt: null,
  })
  const seq = useRef(0)
  const loaderRef = useRef(loader)
  loaderRef.current = loader
  const depsRef = useRef(deps)

  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(() => {
    const id = seq.current + 1
    seq.current = id
    setState((previous) => ({
      data: previous.data,
      loading: true,
      error: false,
      updatedAt: previous.updatedAt,
    }))
    loaderRef.current()
      .then((data) => {
        if (seq.current === id) {
          setState({ data, loading: false, error: false, updatedAt: Date.now() })
        }
      })
      .catch(() => {
        if (seq.current === id) {
          setState((previous) => ({
            data: previous.data,
            loading: false,
            error: true,
            updatedAt: previous.updatedAt,
          }))
        }
      })
  }, deps)

  useEffect(() => {
    // A reload (same inputs) may keep the old data on screen while it refreshes;
    // a *different* input (e.g. 7→90 days) must not keep data that belongs to
    // the previous range, or the new labels would describe stale numbers.
    const changed =
      deps.length !== depsRef.current.length ||
      deps.some((value, index) => !Object.is(value, depsRef.current[index]))
    depsRef.current = deps
    if (changed) {
      setState({ data: null, loading: true, error: false, updatedAt: null })
    }
    run()
    // Invalidate in-flight responses when the resource unmounts or reloads.
    return () => {
      seq.current += 1
    }
  }, [run])

  return { ...state, reload: run }
}
