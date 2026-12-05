import { avatarTone, initialOf } from '../../utils/profile'

const SIZES = {
  md: 'h-14 w-14 text-xl rounded-2xl',
  lg: 'h-20 w-20 text-3xl rounded-2xl',
}

/**
 * Deterministic initial avatar. The colour is derived from the username so a
 * student keeps the same avatar across refreshes and devices without storing
 * an image (roadmap 2.7).
 */
export default function Avatar({ name, username, size = 'lg', className = '', testId }) {
  return (
    <div
      data-testid={testId}
      role="img"
      aria-label={`آواتار ${name || username || 'کاربر'}`}
      className={`flex flex-shrink-0 items-center justify-center font-bold shadow-sm ${avatarTone(
        username || name
      )} ${SIZES[size] || SIZES.lg} ${className}`}
    >
      <span aria-hidden="true">{initialOf(name || username)}</span>
    </div>
  )
}
