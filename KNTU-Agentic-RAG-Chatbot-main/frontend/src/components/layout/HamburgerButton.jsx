// Animated hamburger ↔ close control (Phase 12.3).
// Three bars morph into a close mark; keyboard-focusable with a visible ring.

export default function HamburgerButton({ open, onToggle, controlsId = 'app-nav-drawer' }) {
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-expanded={open}
      aria-controls={controlsId}
      aria-label={open ? 'بستن منوی ناوبری' : 'باز کردن منوی ناوبری'}
      className="h-11 w-11 flex items-center justify-center rounded-lg text-kntu-gray-600 dark:text-night-muted ui-hover-icon ui-press focus-visible:outline-none"
    >
      <span aria-hidden="true" className="relative block h-5 w-6">
        <span
          className="ham-bar absolute right-0 left-0 top-0 h-0.5 rounded-full bg-current"
          style={open ? { transform: 'translateY(9px) rotate(45deg)' } : undefined}
        />
        <span
          className="ham-bar absolute right-0 left-0 top-[9px] h-0.5 rounded-full bg-current"
          style={open ? { opacity: 0 } : undefined}
        />
        <span
          className="ham-bar absolute right-0 left-0 top-[18px] h-0.5 rounded-full bg-current"
          style={open ? { transform: 'translateY(-9px) rotate(-45deg)' } : undefined}
        />
      </span>
    </button>
  )
}
