import EmptyState from './EmptyState'

/**
 * Table primitives (roadmap 0.4).
 *
 * - Sticky header, 56px rows on desktop.
 * - `selected` rows tint; hover uses the shared row language.
 * - `mobileCards` turns the same markup into stacked cards below md; each
 *   `TD` needs a `label` so the card shows «برچسب: مقدار».
 *
 * <Table mobileCards ariaLabel="اسناد">
 *   <THead><TR><TH>نام</TH>…</TR></THead>
 *   <TBody>
 *     <TR selected={...}><TD label="نام">…</TD></TR>
 *   </TBody>
 * </Table>
 */
export default function Table({ children, mobileCards = false, ariaLabel, className = '' }) {
  // Keep the scroll container until `xl`: document/user tables have more
  // columns than a 1024px viewport. From `xl` it is visible so row
  // DropdownMenus are not clipped by the scroll box.
  return (
    <div
      className={`w-full overflow-x-auto rounded-xl border border-borderSubtle bg-surface xl:overflow-visible ${className}`}
    >
      <table
        aria-label={ariaLabel}
        className={`w-full text-right text-sm ${mobileCards ? 'table-to-cards' : ''}`}
      >
        {children}
      </table>
    </div>
  )
}

export function THead({ children }) {
  return (
    <thead className="sticky top-0 z-10 bg-surfaceSubtle">
      {children}
    </thead>
  )
}

export function TBody({ children }) {
  return <tbody className="divide-y divide-borderSubtle">{children}</tbody>
}

export function TR({ children, selected = false, onClick, className = '', ...props }) {
  return (
    <tr
      onClick={onClick}
      onKeyDown={
        onClick
          ? (event) => {
              if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault()
                onClick(event)
              }
            }
          : undefined
      }
      tabIndex={onClick ? 0 : undefined}
      aria-selected={selected || undefined}
      className={`h-auto transition-colors md:h-14 ${
        selected ? 'bg-kntu-navy/5 dark:bg-kntu-navyLight/10' : ''
      } ${onClick ? 'cursor-pointer ui-hover-row' : ''} ${className}`}
      {...props}
    >
      {children}
    </tr>
  )
}

export function TH({ children, numeric = false, className = '', ...props }) {
  return (
    <th
      scope="col"
      className={`whitespace-nowrap px-4 py-3 text-meta font-medium text-muted ${
        numeric ? 'text-center' : 'text-start'
      } ${className}`}
      {...props}
    >
      {children}
    </th>
  )
}

export function TD({ children, label, numeric = false, className = '', ...props }) {
  return (
    <td
      data-label={label}
      className={`px-4 py-3 align-middle ${numeric ? 'text-center' : 'text-start'} ${className}`}
      {...props}
    >
      {children}
    </td>
  )
}

export function TableEmpty({ colSpan = 1, title = 'موردی یافت نشد', description, icon, action }) {
  return (
    <tr>
      <td colSpan={colSpan} className="p-0">
        <EmptyState compact icon={icon} title={title} description={description} action={action} />
      </td>
    </tr>
  )
}
