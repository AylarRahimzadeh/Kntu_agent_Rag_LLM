import { useCallback } from 'react'
import { useInView } from '../../hooks/useInView'

/**
 * Small, shared primitives for the preview landing.
 * Everything is scoped under `.lp-*` classes (see design/landing-preview.css),
 * so none of it leaks into the rest of the application.
 */

export function Reveal({ as: Tag = 'div', delay = 0, className = '', style, children, ...props }) {
  const [ref, inView] = useInView({ threshold: 0.12 })

  return (
    <Tag
      ref={ref}
      className={`lp-reveal ${inView ? 'is-in' : ''} ${className}`}
      style={{ '--d': `${delay}ms`, ...style }}
      {...props}
    >
      {children}
    </Tag>
  )
}

export function SpotlightCard({
  as: Tag = 'div',
  className = '',
  invert = false,
  children,
  ...props
}) {
  const handlePointerMove = useCallback((event) => {
    if (event.pointerType !== 'mouse') return
    const el = event.currentTarget
    const rect = el.getBoundingClientRect()
    el.style.setProperty('--mx', `${event.clientX - rect.left}px`)
    el.style.setProperty('--my', `${event.clientY - rect.top}px`)
  }, [])

  return (
    <Tag
      onPointerMove={handlePointerMove}
      className={`lp-card lp-spot ${invert ? 'lp-card-invert lp-spot-invert' : ''} ${className}`}
      {...props}
    >
      {children}
    </Tag>
  )
}

export function SectionHead({
  eyebrow,
  title,
  description,
  icon: Icon,
  align = 'center',
  className = '',
  titleClassName = '',
}) {
  const centered = align === 'center'

  return (
    <div
      className={`${centered ? 'mx-auto max-w-3xl text-center' : 'max-w-3xl text-start'} ${className}`}
    >
      {eyebrow && (
        <span className={`lp-pill ${centered ? '' : ''}`}>
          {Icon && <Icon className="h-3.5 w-3.5 text-[color:var(--lp-accent)]" aria-hidden="true" />}
          {eyebrow}
        </span>
      )}
      <h2
        className={`lp-display mt-5 text-[clamp(1.65rem,3.4vw,2.65rem)] text-[color:var(--lp-ink)] ${titleClassName}`}
      >
        {title}
      </h2>
      {description && (
        <p
          className={`mt-4 text-[0.9rem] leading-[1.95] text-[color:var(--lp-muted)] sm:text-[0.98rem] ${
            centered ? 'mx-auto max-w-2xl' : 'max-w-2xl'
          }`}
        >
          {description}
        </p>
      )}
    </div>
  )
}

/** Four tiny corner crosses — a quiet drafting-table detail from the lab. */
export function Crosses({ className = '' }) {
  return (
    <span aria-hidden="true" className={className}>
      <span className="lp-corner start-3 top-2.5">+</span>
      <span className="lp-corner end-3 top-2.5">+</span>
      <span className="lp-corner bottom-2.5 start-3">+</span>
      <span className="lp-corner bottom-2.5 end-3">+</span>
    </span>
  )
}
