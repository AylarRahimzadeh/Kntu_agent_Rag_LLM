import { SunIcon, MoonIcon } from '@heroicons/react/24/outline'
import { useTheme } from '../../context/ThemeContext'

export default function ThemeToggle({ className = '' }) {
  const { isDark, toggleTheme } = useTheme()
  return (
    <button
      onClick={toggleTheme}
      title={isDark ? 'حالت روشن' : 'حالت تاریک'}
      aria-label="تغییر تم"
      className={`relative h-11 w-11 flex items-center justify-center rounded-lg text-kntu-gray-600 dark:text-night-muted ui-hover-icon ui-press ${className}`}
    >
      {isDark ? <SunIcon className="h-5 w-5" /> : <MoonIcon className="h-5 w-5" />}
    </button>
  )
}
