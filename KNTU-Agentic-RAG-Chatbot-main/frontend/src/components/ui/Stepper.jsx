import { CheckIcon } from '@heroicons/react/24/outline'

// Timeline stepper (Phase 12.5 kit, specified in 14.4). Horizontal, RTL-aware.
// Each step: completed (check) | current (accent pulse) | upcoming (muted) |
// failed (danger). Completed steps are clickable to go back; future steps are
// not. Reads state from props (job status), never from local state.

const STATE_STYLE = {
  completed: 'bg-kntu-green text-white border-kntu-green',
  current: 'bg-kntu-navy text-white border-kntu-navy dark:bg-kntu-navyLight dark:border-kntu-navyLight',
  upcoming: 'bg-transparent text-kntu-gray-600 dark:text-night-muted border-kntu-gray-300 dark:border-night-border',
  failed: 'bg-red-600 text-white border-red-600',
}

export default function Stepper({ steps = [], currentIndex = 0, failedIndex = -1, onStepClick }) {
  return (
    <nav aria-label="مراحل پیشرفت" className="w-full">
      {/* Narrow screens: icons + current step name */}
      <p aria-live="polite" className="sm:hidden text-sm font-medium text-kntu-gray-900 dark:text-night-text mb-2">
        مرحله {Math.min(currentIndex + 1, steps.length)} از {steps.length}: {steps[currentIndex]?.label}
      </p>
      <ol className="flex items-start gap-1 sm:gap-2" dir="rtl">
        {steps.map((step, i) => {
          const state = i === failedIndex ? 'failed' : i < currentIndex ? 'completed' : i === currentIndex ? 'current' : 'upcoming'
          const clickable = i < currentIndex && onStepClick
          const label = state === 'failed' ? `${step.label} (ناموفق)` : state === 'completed' ? `${step.label} (تکمیل‌شده)` : state === 'current' ? `${step.label} (مرحله فعلی)` : step.label
          return (
            <li key={step.key || i} className="flex-1 min-w-0">
              <button
                type="button"
                disabled={!clickable}
                onClick={() => clickable && onStepClick(i)}
                aria-current={state === 'current' ? 'step' : undefined}
                aria-label={label}
                title={label}
                className={`w-full min-h-11 flex flex-col items-center justify-center gap-1.5 group ${clickable ? 'cursor-pointer' : 'cursor-default'}`}
              >
                <span className="flex items-center w-full">
                  <span className={`h-px flex-1 ${i === 0 ? 'invisible' : state === 'completed' || state === 'current' ? 'bg-kntu-green' : 'bg-kntu-gray-200 dark:bg-night-border'}`} />
                  <span
                    data-step-state={state}
                    className={`flex-shrink-0 h-8 w-8 rounded-full border-2 flex items-center justify-center text-sm font-bold transition-all ${STATE_STYLE[state]} ${state === 'current' ? 'animate-pulse' : ''}`}
                  >
                    {state === 'completed' ? <CheckIcon className="h-4 w-4" /> : state === 'failed' ? '!' : <span className="tabular-nums">{i + 1}</span>}
                  </span>
                  <span className={`h-px flex-1 ${i === steps.length - 1 ? 'invisible' : i < currentIndex ? 'bg-kntu-green' : 'bg-kntu-gray-200 dark:bg-night-border'}`} />
                </span>
                <span className={`hidden sm:block text-xs leading-tight text-center ${state === 'current' ? 'font-bold text-kntu-navy dark:text-kntu-navyLight' : state === 'failed' ? 'font-medium text-red-600' : 'text-kntu-gray-600 dark:text-night-muted'}`}>
                  {step.label}
                </span>
              </button>
            </li>
          )
        })}
      </ol>
    </nav>
  )
}
