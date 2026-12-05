import { ExclamationTriangleIcon } from '@heroicons/react/24/outline'

/**
 * Persistent warning shown on BOTH the settings and documents pages when a full
 * re-index is pending (e.g. the admin switched the embedding model but hasn't
 * rebuilt yet — the new model's collection is still empty).
 */
export default function ReindexBanner({ show, children }) {
  if (!show) return null
  return (
    <div className="flex items-start gap-2 bg-kntu-orange/10 border border-kntu-orange/40 rounded-xl p-4 text-sm text-kntu-orange leading-relaxed">
      <ExclamationTriangleIcon className="h-5 w-5 flex-shrink-0 mt-0.5" />
      <span>{children}</span>
    </div>
  )
}
