export default function Card({ children, className = '', hover = false, ...props }) {
  return (
    <div
      className={`bg-white dark:bg-night-850 rounded-xl shadow-card border border-kntu-gray-200 dark:border-night-border ${
        hover ? 'ui-hover-lift' : ''
      } ${className}`}
      {...props}
    >
      {children}
    </div>
  )
}
