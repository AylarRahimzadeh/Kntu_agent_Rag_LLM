// Single horizontal rhythm for every in-app page (roadmap 0.3).
// Pages must not invent their own max-width / padding again:
//   size="default" (1280px) — forms, dashboards, detail pages
//   size="wide"    (1536px) — chat, tables, calendar, document lists
//   size="narrow"  (768px)  — settings/profile style single-column forms
// `bare` drops the frame for pages embedded inside another page.
const SIZES = {
  default: 'max-w-[1280px]',
  wide: 'max-w-[1536px]',
  narrow: 'max-w-3xl',
}

export default function ContentContainer({
  children,
  size = 'default',
  bare = false,
  className = '',
  ...props
}) {
  const frame = bare
    ? ''
    : `mx-auto w-full px-4 sm:px-6 lg:px-8 py-6 ${SIZES[size] || SIZES.default}`

  return (
    <div className={`${frame} ${className}`.trim()} {...props}>
      {children}
    </div>
  )
}
