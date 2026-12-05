import { useEffect, useId, useState } from 'react'

/**
 * Range input with an optional editable numeric field (roadmap 2.6).
 *
 * Existing call sites keep working: without `editable` the current value is
 * rendered as plain text. Pass `editable` + `suffix` to expose a number input
 * next to the label (e.g. «۵۱۲ توکن»). `error` renders an inline validation
 * message and wires `aria-invalid`/`aria-describedby`.
 */
export default function Slider({
  label,
  value,
  min = 0,
  max = 100,
  step = 1,
  onChange,
  displayValue,
  hint,
  editable = false,
  suffix,
  error,
  disabled = false,
  testId,
}) {
  const inputId = useId()
  const numberId = `${inputId}-number`
  const hintId = hint ? `${inputId}-hint` : undefined
  const errorId = error ? `${inputId}-error` : undefined
  const describedBy = [hintId, errorId].filter(Boolean).join(' ') || undefined
  const pct = max === min ? 0 : Math.min(100, Math.max(0, ((value - min) / (max - min)) * 100))

  const [text, setText] = useState(String(value))
  const [focused, setFocused] = useState(false)

  // Slider moves / parent resets → mirror the new value unless the admin is
  // mid-typing a decimal (e.g. "0." must not collapse to "0").
  useEffect(() => {
    if (!focused) setText(String(value))
  }, [value, focused])

  const commit = (raw) => {
    const rawText = String(raw).trim()
    if (rawText === '') return
    const parsed = Number(rawText)
    if (Number.isFinite(parsed)) onChange?.(parsed)
  }

  return (
    <div data-testid={testId}>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <label htmlFor={inputId} className="text-sm font-medium text-kntu-gray-900 dark:text-night-text">
          {label}
        </label>
        {editable ? (
          <span className="flex items-center gap-1.5">
            <input
              id={numberId}
              data-testid={testId ? `${testId}-number` : undefined}
              type="number"
              inputMode="decimal"
              value={text}
              min={min}
              max={max}
              step={step}
              disabled={disabled}
              aria-label={`${label} (مقدار عددی)`}
              aria-invalid={error ? true : undefined}
              aria-describedby={describedBy}
              onChange={(event) => {
                const raw = event.target.value
                setText(raw)
                commit(raw)
              }}
              onFocus={() => setFocused(true)}
              onBlur={() => {
                setFocused(false)
                commit(text)
                if (String(text).trim() === '') setText(String(value))
              }}
              onKeyDown={(event) => {
                if (event.key === 'Enter') {
                  event.preventDefault()
                  event.currentTarget.blur()
                }
              }}
              className={`h-11 w-24 rounded-lg border bg-surface px-2 text-center text-sm font-bold tabular-nums text-kntu-navy outline-none transition-colors focus:ring-2 dark:text-kntu-navyLight ${
                error
                  ? 'border-danger focus:border-danger focus:ring-red-500/20'
                  : 'border-border focus:border-primary focus:ring-kntu-navy/20 dark:focus:ring-kntu-navyLight/30'
              } disabled:cursor-not-allowed disabled:opacity-60`}
            />
            {suffix && (
              <span className="text-meta text-muted dark:text-night-muted">{suffix}</span>
            )}
          </span>
        ) : (
          <span className="text-sm font-bold tabular-nums text-kntu-navy dark:text-kntu-navyLight">
            {displayValue ?? value}
          </span>
        )}
      </div>
      <input
        id={inputId}
        data-testid={testId ? `${testId}-range` : undefined}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        disabled={disabled}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        onChange={(event) => onChange?.(Number(event.target.value))}
        className="kntu-range h-2 w-full cursor-pointer appearance-none rounded-full disabled:cursor-not-allowed disabled:opacity-60"
        style={{
          background: `linear-gradient(to left, #1B3A6B 0%, #1B3A6B ${pct}%, var(--track) ${pct}%, var(--track) 100%)`,
        }}
      />
      {hint && (
        <p id={hintId} className="mt-1.5 text-meta text-kntu-gray-600 dark:text-night-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} role="alert" data-testid={testId ? `${testId}-error` : undefined} className="mt-1.5 text-meta text-danger">
          {error}
        </p>
      )}
    </div>
  )
}
