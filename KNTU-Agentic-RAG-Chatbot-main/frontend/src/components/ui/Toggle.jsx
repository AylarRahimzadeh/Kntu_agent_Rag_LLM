export default function Toggle({
  checked,
  onChange,
  disabled = false,
  label,
  description,
  ariaLabel,
}) {
  return (
    <div
      className={`flex items-center justify-between gap-4 ${disabled ? "opacity-60" : ""}`}
    >
      {(label || description) && (
        <span className="min-w-0 select-text">
          {label && (
            <span className="block text-sm font-medium text-kntu-gray-900 dark:text-night-text">
              {label}
            </span>
          )}
          {description && (
            <span className="block text-xs text-kntu-gray-600 dark:text-night-muted mt-0.5">
              {description}
            </span>
          )}
        </span>
      )}
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={ariaLabel || label}
        disabled={disabled}
        onClick={() => !disabled && onChange?.(!checked)}
        className={`relative inline-flex h-11 w-11 flex-shrink-0 items-center justify-center rounded-lg focus:outline-none focus:ring-2 focus:ring-kntu-navyLight/50 ${
          disabled ? "cursor-not-allowed" : "cursor-pointer"
        }`}
      >
        {/* 44×44 target (Phase 5.1); the visual track stays 44×24. */}
        <span
          className={`relative block h-6 w-11 rounded-full transition-colors duration-200 ${
            checked ? "bg-kntu-navy" : "bg-kntu-gray-300 dark:bg-night-700"
          }`}
        >
          {/* RTL: off → thumb at start (right); on → thumb at end (left) */}
          <span
            className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all duration-200 ${
              checked ? "left-0.5" : "right-0.5"
            }`}
          />
        </span>
      </button>
    </div>
  );
}
