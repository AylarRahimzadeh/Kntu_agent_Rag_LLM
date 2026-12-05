import { useState, useEffect } from 'react'
import { usePrefersReducedMotion } from '../../hooks/usePrefersReducedMotion'

// Visual typewriter for the landing hero (kept intentionally — roadmap 0.5 does
// not remove entrance animations).
// - With prefers-reduced-motion, the full phrase is rendered immediately and
//   no timers/loops run.
// - For screen readers the animated glyphs are aria-hidden and the complete
//   phrase is exposed once as sr-only text, so the H1 is never read as a
//   half-typed word.
export default function TypewriterText({
  text,
  phrases,
  speed = 60,
  delay = 200,
  eraseSpeed = 35,
  pauseDelay = 2200,
  loop = true,
  className = '',
}) {
  const phraseList = phrases && phrases.length ? phrases : [text]
  const firstPhrase = phraseList[0] || ''
  const reduceMotion = usePrefersReducedMotion()
  const [phraseIndex, setPhraseIndex] = useState(0)
  const [displayText, setDisplayText] = useState('')
  const [isDeleting, setIsDeleting] = useState(false)

  const currentPhrase = phraseList[phraseIndex] || ''

  useEffect(() => {
    if (reduceMotion) return undefined

    let timer

    const handleTick = () => {
      const currentLength = displayText.length

      if (!isDeleting) {
        if (currentLength < currentPhrase.length) {
          setDisplayText(currentPhrase.slice(0, currentLength + 1))
          timer = setTimeout(handleTick, speed)
        } else if (loop) {
          timer = setTimeout(() => setIsDeleting(true), pauseDelay)
        }
      } else {
        if (currentLength > 0) {
          setDisplayText(currentPhrase.slice(0, currentLength - 1))
          timer = setTimeout(handleTick, eraseSpeed)
        } else {
          setIsDeleting(false)
          setPhraseIndex((prev) => (prev + 1) % phraseList.length)
          timer = setTimeout(handleTick, delay)
        }
      }
    }

    timer = setTimeout(
      handleTick,
      displayText === '' && !isDeleting ? delay : isDeleting ? eraseSpeed : speed
    )

    return () => clearTimeout(timer)
  }, [displayText, isDeleting, phraseIndex, currentPhrase, phraseList, speed, eraseSpeed, pauseDelay, delay, loop, reduceMotion])

  const visibleText = reduceMotion ? firstPhrase : displayText

  return (
    <span className={className}>
      <span aria-hidden="true">
        {visibleText}
        {!reduceMotion && (
          <span className="inline-block w-[3px] h-[0.9em] bg-kntu-navy dark:bg-kntu-navyLight mr-1 align-baseline animate-pulse rounded-full" />
        )}
      </span>
      <span className="sr-only">{firstPhrase}</span>
    </span>
  )
}
