// Roadmap 0.5: first focusable element on public and in-app pages.
// Hidden visually until focused, then pinned to the top-start corner. Moving
// focus to <main tabIndex={-1}> makes "skip to content" work with screen
// readers as well as sighted keyboard users.
export default function SkipLink({ target = 'main', children = 'رفتن به محتوای اصلی' }) {
  const handleClick = (event) => {
    const el = document.getElementById(target)
    if (!el) return
    event.preventDefault()
    el.focus({ preventScroll: true })
    el.scrollIntoView({ block: 'start' })
  }

  return (
    <a href={`#${target}`} className="skip-link" onClick={handleClick}>
      {children}
    </a>
  )
}
