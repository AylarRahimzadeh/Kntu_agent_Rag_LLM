import { useCallback } from 'react'
import { useSearchParams } from 'react-router-dom'

/**
 * URL-backed tab state (roadmap 0.4).
 *
 * Keeps the selected tab in the query string so refresh, back/forward and
 * deep links all preserve it. An empty value removes the parameter.
 *
 *   const [tab, setTab] = useUrlTab('tab', 'overview')
 */
export default function useUrlTab(param = 'tab', fallback = '') {
  const [params, setParams] = useSearchParams()
  const value = params.get(param) ?? fallback

  const setValue = useCallback(
    (next, { replace = true } = {}) => {
      const nextParams = new URLSearchParams(params)
      if (next == null || next === '') nextParams.delete(param)
      else nextParams.set(param, String(next))
      setParams(nextParams, { replace })
    },
    [params, param, setParams]
  )

  return [value, setValue]
}
