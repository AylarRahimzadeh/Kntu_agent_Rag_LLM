export default function IconButton({ icon: Icon, label, onClick, active = false, danger = false, className = '', ...props }) {
  return (
    <button
      type="button"
      onClick={onClick}
      title={label}
      aria-label={label}
      className={`inline-flex items-center justify-center h-11 w-11 rounded-lg ui-press ${
        danger
          ? 'text-kntu-gray-600 dark:text-night-muted ui-hover-danger'
          : active
          ? 'text-kntu-navy dark:text-kntu-navyLight bg-kntu-navy/10 dark:bg-kntu-navyLight/10'
          : 'text-kntu-gray-600 dark:text-night-muted ui-hover-icon'
      } ${className}`}
      {...props}
    >
      <Icon className="h-[18px] w-[18px]" />
    </button>
  )
}
