import { useState } from 'react'
import { CpuChipIcon, ChevronDownIcon, ChevronUpIcon, CheckCircleIcon } from '@heroicons/react/24/outline'

export default function AgentSteps({ steps }) {
  const [open, setOpen] = useState(false)
  if (!steps?.length) return null

  return (
    <div className="mt-2 border border-kntu-navyLight/30 dark:border-kntu-navyLight/20 rounded-lg overflow-hidden text-sm bg-kntu-navyLight/5 dark:bg-kntu-navyLight/5">
      <button
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-center justify-between px-3 py-2 hover:bg-kntu-navyLight/10 transition-colors text-kntu-navy dark:text-kntu-navyLight"
      >
        <span className="flex items-center gap-1.5 font-medium text-xs">
          <CpuChipIcon className="h-4 w-4" />
          مراحل پردازش چند-عاملی ({steps.length} گام)
        </span>
        {open ? <ChevronUpIcon className="h-4 w-4" /> : <ChevronDownIcon className="h-4 w-4" />}
      </button>

      {open && (
        <ol className="px-3 pb-3 pt-1 space-y-2.5 relative animate-slideDown">
          {steps.map((s, i) => (
            <li key={i} className="flex gap-2.5">
              <div className="flex flex-col items-center">
                <CheckCircleIcon className="h-4 w-4 text-kntu-green flex-shrink-0 mt-0.5" />
                {i < steps.length - 1 && <span className="w-px flex-1 bg-kntu-navyLight/30 mt-1" />}
              </div>
              <div className="min-w-0 pb-0.5">
                <p className="text-xs font-medium text-kntu-gray-900 dark:text-night-text">{s.name}</p>
                <p className="text-xs text-kntu-gray-600 dark:text-night-muted leading-relaxed">{s.detail}</p>
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}
