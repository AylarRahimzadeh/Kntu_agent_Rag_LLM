import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CommandLineIcon, MagnifyingGlassIcon } from '@heroicons/react/24/outline'
import Modal from '../ui/Modal'
import Field, { Input } from '../ui/Field'
import EmptyState from '../ui/EmptyState'
import { useAuth } from '../../context/AuthContext'
import { useChat } from '../../context/ChatContext'
import { useTheme } from '../../context/ThemeContext'
import useGlobalSearch from '../../hooks/useGlobalSearch'
import {
  buildCommands,
  buildEntityCommands,
  filterCommands,
  groupCommands,
} from '../../utils/commands'

// Roadmap 4.1 — one global command palette, mounted by AppLayout.
// Modal own focus trap/Escape/focus restore; this component owns search,
// roving selection and command execution.
export default function CommandPalette({ open, onClose }) {
  const { currentUser, logout } = useAuth()
  const { startNewSession } = useChat()
  const { toggleTheme, isDark } = useTheme()
  const navigate = useNavigate()

  const [query, setQuery] = useState('')
  const [activeIndex, setActiveIndex] = useState(0)
  const listRef = useRef(null)
  const rawId = useId().replace(/:/g, '')
  const listId = `command-list-${rawId}`
  const inputId = `command-input-${rawId}`

  const commands = useMemo(
    () =>
      buildCommands({
        user: currentUser,
        navigate,
        startNewSession,
        toggleTheme,
        logout,
        isDark,
      }),
    [currentUser, navigate, startNewSession, toggleTheme, logout, isDark]
  )

  const filtered = useMemo(() => filterCommands(commands, query), [commands, query])

  const globalSearch = useGlobalSearch({
    query,
    role: currentUser?.role,
    enabled: open,
  })

  const entityCommands = useMemo(
    () =>
      buildEntityCommands({
        ...globalSearch.results,
        navigate,
      }),
    [globalSearch.results, navigate]
  )

  const results = useMemo(() => [...filtered, ...entityCommands], [filtered, entityCommands])
  const groups = useMemo(() => groupCommands(results), [results])
  const flat = useMemo(() => groups.flatMap((group) => group.items), [groups])
  const safeIndex = flat.length ? Math.min(activeIndex, flat.length - 1) : -1
  const activeCommand = safeIndex >= 0 ? flat[safeIndex] : null
  const searching = globalSearch.active && globalSearch.loading
  const showEmpty = flat.length === 0 && !searching

  // Flattened rendering index per group keeps arrow navigation in visual order.
  const indexedGroups = useMemo(() => {
    let cursor = 0
    return groups.map((group) => ({
      ...group,
      items: group.items.map((command) => ({ command, index: cursor++ })),
    }))
  }, [groups])

  useEffect(() => {
    if (!open) return
    setQuery('')
    setActiveIndex(0)
  }, [open])

  // Roadmap 4.1 behaviour: a new query starts from the first row.
  useEffect(() => {
    setActiveIndex(0)
  }, [query])

  // Async entity results may replace the list while it is loading. Keep the
  // current row when it still exists; otherwise fall back to the first result.
  const flatSignature = useMemo(() => flat.map((item) => item.id).join('|'), [flat])
  useEffect(() => {
    setActiveIndex((previous) => (previous < flat.length ? previous : 0))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [flat.length])

  useEffect(() => {
    if (!open || safeIndex < 0) return
    const node = listRef.current?.querySelector(`[data-command-index="${safeIndex}"]`)
    node?.scrollIntoView({ block: 'nearest' })
  }, [open, safeIndex, query, flatSignature])

  const runCommand = (command) => {
    if (!command) return
    // Close first (Modal restores focus); then navigate or run the action.
    onClose?.()
    window.setTimeout(() => {
      command.run?.()
    }, 0)
  }

  const move = (delta) => {
    if (!flat.length) return
    const base = Math.min(Math.max(activeIndex, 0), flat.length - 1)
    setActiveIndex((base + delta + flat.length) % flat.length)
  }

  const onInputKeyDown = (event) => {
    if (event.nativeEvent?.isComposing) return
    switch (event.key) {
      case 'ArrowDown':
        event.preventDefault()
        move(1)
        break
      case 'ArrowUp':
        event.preventDefault()
        move(-1)
        break
      case 'Home':
        event.preventDefault()
        if (flat.length) setActiveIndex(0)
        break
      case 'End':
        event.preventDefault()
        if (flat.length) setActiveIndex(flat.length - 1)
        break
      case 'Enter':
        if (activeCommand) {
          event.preventDefault()
          runCommand(activeCommand)
        }
        break
      case 'Escape':
        event.preventDefault()
        event.stopPropagation()
        onClose?.()
        break
      default:
        break
    }
  }

  const optionId = (command) => `command-option-${rawId}-${command.id}`

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="پالت دستورها"
      description="برای پرش سریع، جستجو کنید یا با کلیدهای جهت حرکت کنید."
      size="lg"
      className="max-w-2xl"
    >
      <div data-testid="command-palette" className="space-y-3">
        <Field id={inputId} label="جستجوی دستورها">
          <Input
            data-autofocus
            data-testid="command-input"
            type="text"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={onInputKeyDown}
            placeholder="نام صفحه یا دستور را بنویسید…"
            autoComplete="off"
            spellCheck={false}
            icon={MagnifyingGlassIcon}
            role="combobox"
            aria-expanded={open}
            aria-controls={listId}
            aria-autocomplete="list"
            aria-activedescendant={activeCommand ? optionId(activeCommand) : undefined}
          />
        </Field>

        {searching && (
          <p
            role="status"
            data-testid="global-search-loading"
            className="px-1 text-xs text-muted"
          >
            در حال جستجو…
          </p>
        )}

        {globalSearch.active && globalSearch.error && (
          <p
            data-testid="global-search-error"
            className="px-1 text-xs text-danger"
          >
            بخشی از نتایج سراسری دریافت نشد؛ دستورهای محلی همچنان در دسترس‌اند.
          </p>
        )}

        {showEmpty ? (
          <div data-testid="command-empty">
            <EmptyState
              compact
              icon={MagnifyingGlassIcon}
              title="دستوری پیدا نشد"
              description={
                globalSearch.active
                  ? 'برای جستجوی سراسری حداقل دو کاراکتر بنویسید یا عبارت دیگری را امتحان کنید.'
                  : 'عبارت دیگری را جستجو کنید یا فیلتر را پاک کنید.'
              }
            />
          </div>
        ) : (
          <div
            ref={listRef}
            id={listId}
            role="listbox"
            aria-label="دستورها"
            className="max-h-[min(48vh,360px)] space-y-1 overflow-y-auto overscroll-contain pe-1"
          >
            {indexedGroups.map((group) => (
              <div key={group.label} role="group" aria-label={group.label}>
                <div className="flex items-center justify-between gap-2 px-2 pb-1 pt-2">
                  <span className="text-xs font-semibold text-muted">{group.label}</span>
                  <span className="text-xs text-muted">
                    {group.items.length.toLocaleString('fa-IR')}
                  </span>
                </div>
                {group.items.map(({ command, index }) => {
                  const Icon = command.icon || CommandLineIcon
                  const isActive = activeCommand?.id === command.id
                  return (
                    <button
                      key={command.id}
                      id={optionId(command)}
                      type="button"
                      role="option"
                      aria-selected={isActive}
                      tabIndex={-1}
                      data-command-index={index}
                      data-testid={command.testId || `command-item-${command.id}`}
                      onMouseEnter={() => setActiveIndex(index)}
                      onClick={() => runCommand(command)}
                      className={`flex min-h-11 w-full items-center gap-3 rounded-lg px-3 py-2 text-start text-sm ui-hover-row ui-press ${
                        isActive
                          ? 'bg-kntu-navy/10 text-kntu-navy dark:bg-kntu-navyLight/10 dark:text-kntu-navyLight'
                          : 'text-ink'
                      }`}
                    >
                      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-md bg-surfaceMuted text-muted">
                        <Icon className="h-[18px] w-[18px]" aria-hidden="true" />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate">{command.label}</span>
                        {command.meta && (
                          <span className="mt-0.5 block truncate text-xs text-muted">
                            {command.meta}
                          </span>
                        )}
                      </span>
                    </button>
                  )
                })}
              </div>
            ))}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-borderSubtle pt-2 text-xs text-muted">
          <span className="inline-flex items-center gap-1">
            <kbd className="rounded border border-border bg-surfaceMuted px-1.5 py-0.5">↑</kbd>
            <kbd className="rounded border border-border bg-surfaceMuted px-1.5 py-0.5">↓</kbd>
            حرکت
          </span>
          <span className="inline-flex items-center gap-1">
            <kbd className="rounded border border-border bg-surfaceMuted px-1.5 py-0.5">Enter</kbd>
            اجرا
          </span>
          <span className="inline-flex items-center gap-1">
            <kbd className="rounded border border-border bg-surfaceMuted px-1.5 py-0.5">Esc</kbd>
            بستن
          </span>
        </div>
      </div>
    </Modal>
  )
}
