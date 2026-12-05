/**
 * Loading placeholders (roadmap 0.4). Skeletons mirror the shape of the real
 * content, so the page does not jump when data arrives.
 */
export default function Skeleton({ className = '' }) {
  return <div className={`skeleton ${className}`} aria-hidden="true" />
}

export function SkeletonText({ lines = 3, className = '' }) {
  return (
    <div className={`space-y-2 ${className}`} aria-hidden="true">
      {Array.from({ length: lines }).map((_, i) => (
        <Skeleton key={i} className={`h-3 ${i === lines - 1 ? 'w-2/3' : 'w-full'}`} />
      ))}
    </div>
  )
}

export function SkeletonCard({ className = '' }) {
  return (
    <div
      className={`rounded-xl border border-borderSubtle bg-surface p-5 ${className}`}
      aria-hidden="true"
    >
      <div className="flex items-center gap-4">
        <Skeleton className="h-12 w-12 rounded-lg" />
        <div className="flex-1 space-y-2">
          <Skeleton className="h-3 w-1/3" />
          <Skeleton className="h-5 w-1/4" />
        </div>
      </div>
    </div>
  )
}

/** Table-shaped skeleton: header + rows with a few columns. */
export function SkeletonTable({ rows = 5, columns = 4, className = '' }) {
  return (
    <div
      className={`overflow-hidden rounded-xl border border-borderSubtle bg-surface ${className}`}
      aria-hidden="true"
    >
      <div className="flex gap-4 border-b border-borderSubtle bg-surfaceSubtle px-4 py-3">
        {Array.from({ length: columns }).map((_, c) => (
          <Skeleton key={c} className="h-3 flex-1" />
        ))}
      </div>
      {Array.from({ length: rows }).map((_, r) => (
        <div key={r} className="flex items-center gap-4 border-b border-borderSubtle px-4 py-4 last:border-0">
          {Array.from({ length: columns }).map((_, c) => (
            <Skeleton key={c} className={`h-4 flex-1 ${c === 0 ? 'max-w-[30%]' : ''}`} />
          ))}
        </div>
      ))}
    </div>
  )
}

/** Chat-shaped skeleton: alternating assistant/user bubbles. */
export function SkeletonChat({ messages = 3, className = '' }) {
  return (
    <div className={`space-y-4 ${className}`} aria-hidden="true">
      {Array.from({ length: messages }).map((_, i) => {
        const isUser = i % 2 === 1
        return (
          <div key={i} className={`flex ${isUser ? 'justify-start' : 'justify-end'}`}>
            <div
              className={`w-full max-w-[80%] rounded-xl border border-borderSubtle bg-surface p-4 space-y-2 ${
                isUser ? 'ms-0' : ''
              }`}
            >
              <Skeleton className={`h-3 ${isUser ? 'w-1/3' : 'w-1/4'}`} />
              <Skeleton className="h-3 w-full" />
              <Skeleton className="h-3 w-4/5" />
            </div>
          </div>
        )
      })}
    </div>
  )
}
