import { useEffect, useRef, useState } from 'react'

// Lightweight IntersectionObserver hook for scroll-triggered entrance animations (Phase 13.4).
// Fires once when the element enters the viewport, then unobserves.
export function useInView(options = { threshold: 0.15 }) {
  const ref = useRef(null)
  const [isInView, setIsInView] = useState(false)

  useEffect(() => {
    if (typeof IntersectionObserver === 'undefined') {
      setIsInView(true)
      return
    }
    const elem = ref.current
    if (!elem) return

    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        setIsInView(true)
        observer.unobserve(elem)
      }
    }, options)

    observer.observe(elem)
    return () => observer.disconnect()
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  return [ref, isInView]
}
