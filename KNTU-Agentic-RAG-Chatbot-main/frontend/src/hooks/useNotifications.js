import { useCallback, useEffect, useRef, useState } from 'react'
import { listNotifications } from '../services/notificationService'

// Roadmap 4.3 — one fetch per open (plus the initial badge fetch). A sequence
// guard and AbortController keep a slow response from overwriting a newer one.
export default function useNotifications({ limit = 12, days = 7 } = {}) {
  const [state, setState] = useState({
    items: [],
    loading: false,
    error: false,
    loaded: false,
  })
  const seqRef = useRef(0)
  const controllerRef = useRef(null)

  const reload = useCallback(async () => {
    seqRef.current += 1
    const requestId = seqRef.current
    controllerRef.current?.abort()
    const controller = new AbortController()
    controllerRef.current = controller

    setState((previous) => ({ ...previous, loading: true, error: false }))
    try {
      const data = await listNotifications({ limit, days, signal: controller.signal })
      if (requestId !== seqRef.current || controller.signal.aborted) return
      setState({
        items: Array.isArray(data?.items) ? data.items : [],
        loading: false,
        error: false,
        loaded: true,
      })
    } catch {
      if (requestId !== seqRef.current || controller.signal.aborted) return
      setState((previous) => ({
        ...previous,
        loading: false,
        error: true,
        loaded: true,
      }))
    }
  }, [limit, days])

  useEffect(() => {
    reload()
    return () => {
      seqRef.current += 1
      controllerRef.current?.abort()
    }
  }, [reload])

  return { ...state, reload }
}
