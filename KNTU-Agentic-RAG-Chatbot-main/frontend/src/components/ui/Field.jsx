import { createContext, forwardRef, useContext, useId } from 'react'
import { ChevronDownIcon, ExclamationCircleIcon } from '@heroicons/react/24/outline'

/**
 * Form primitives (roadmap 0.4).
 *
 * <Field label="عنوان" hint="..." error="...">
 *   <Input value={...} onChange={...} />
 * </Field>
 *
 * Field owns the id and wires `htmlFor`, `aria-describedby` and
 * `aria-invalid` into Input/Textarea/Select through context, so every form
 * gets accessible labels without repeating boilerplate.
 */
const FieldContext = createContext(null)

const CONTROL_BASE =
  'w-full rounded-lg border bg-surface text-ink placeholder:text-muted transition-colors ' +
  'focus:outline-none focus-visible:outline-none focus:ring-2 ' +
  'disabled:cursor-not-allowed disabled:opacity-60'

const controlState = (invalid) =>
  invalid
    ? 'border-danger focus:border-danger focus:ring-red-500/20'
    : 'border-border focus:border-primary focus:ring-kntu-navy/20 dark:focus:ring-kntu-navyLight/30'

function useFieldProps(explicitId, explicitDescribedBy, explicitInvalid, explicitRequired) {
  const ctx = useContext(FieldContext)
  return {
    id: explicitId ?? ctx?.id,
    'aria-describedby':
      [ctx?.describedBy, explicitDescribedBy].filter(Boolean).join(' ') || undefined,
    'aria-invalid': explicitInvalid ?? ctx?.invalid ?? undefined,
    required: explicitRequired ?? ctx?.required ?? undefined,
  }
}

export function Field({
  id,
  label,
  hint,
  error,
  required = false,
  labelAction,
  errorTestId,
  children,
  className = '',
}) {
  const autoId = useId()
  const fieldId = id || `field-${autoId.replace(/:/g, '')}`
  const hintId = hint ? `${fieldId}-hint` : undefined
  const errorId = error ? `${fieldId}-error` : undefined
  const describedBy = [hintId, errorId].filter(Boolean).join(' ') || undefined
  const invalid = Boolean(error)

  return (
    <div className={`space-y-1.5 ${className}`}>
      {label && (
        <div className="flex items-baseline justify-between gap-2">
          <label htmlFor={fieldId} className="text-xs font-medium text-subtle dark:text-night-muted">
            {label}
            {required && (
              <span className="text-danger ms-1" aria-hidden="true">
                *
              </span>
            )}
          </label>
          {labelAction}
        </div>
      )}

      <FieldContext.Provider value={{ id: fieldId, describedBy, invalid, required }}>
        {children}
      </FieldContext.Provider>

      {hint && (
        <p id={hintId} className="text-meta text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} data-testid={errorTestId} className="flex items-center gap-1 text-meta text-danger">
          <ExclamationCircleIcon className="h-4 w-4 shrink-0" aria-hidden="true" />
          {error}
        </p>
      )}
    </div>
  )
}

export const Input = forwardRef(function Input(
  { className = '', icon: Icon, endAdornment, id, describedBy, invalid, required, ...props },
  ref
) {
  const field = useFieldProps(id, describedBy, invalid, required)
  return (
    <div className="relative">
      {Icon && (
        <Icon
          className="pointer-events-none absolute start-3 top-1/2 h-[18px] w-[18px] -translate-y-1/2 text-muted"
          aria-hidden="true"
        />
      )}
      <input
        ref={ref}
        {...field}
        className={`h-11 text-sm ${CONTROL_BASE} ${controlState(field['aria-invalid'])} ${
          Icon ? 'ps-10 pe-3' : 'px-3'
        } ${endAdornment ? 'pe-11' : ''} ${className}`}
        {...props}
      />
      {endAdornment && (
        <span className="absolute end-2 top-1/2 -translate-y-1/2">{endAdornment}</span>
      )}
    </div>
  )
})

export const Textarea = forwardRef(function Textarea(
  { className = '', rows = 4, id, describedBy, invalid, required, ...props },
  ref
) {
  const field = useFieldProps(id, describedBy, invalid, required)
  return (
    <textarea
      ref={ref}
      rows={rows}
      {...field}
      className={`resize-y px-3 py-2.5 text-sm leading-relaxed ${CONTROL_BASE} ${controlState(
        field['aria-invalid']
      )} ${className}`}
      {...props}
    />
  )
})

export const Select = forwardRef(function Select(
  { className = '', children, id, describedBy, invalid, required, ...props },
  ref
) {
  const field = useFieldProps(id, describedBy, invalid, required)
  return (
    <div className="relative">
      <select
        ref={ref}
        {...field}
        className={`appearance-none h-11 ps-3 pe-9 text-sm ${CONTROL_BASE} ${controlState(
          field['aria-invalid']
        )} ${className}`}
        {...props}
      >
        {children}
      </select>
      <ChevronDownIcon
        className="pointer-events-none absolute end-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted"
        aria-hidden="true"
      />
    </div>
  )
})

export default Field
