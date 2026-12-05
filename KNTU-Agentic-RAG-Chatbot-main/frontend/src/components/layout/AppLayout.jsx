import { useCallback, useEffect, useState } from 'react'
import { Outlet } from 'react-router-dom'
import NavDrawer from './NavDrawer'
import AppSidebar from './AppSidebar'
import SkipLink from './SkipLink'
import TopBar from './TopBar'
import CommandPalette from '../command/CommandPalette'

// Authenticated app shell (roadmap 0.3):
// - lg+ : a fixed 260px desktop sidebar (collapsible to 72px) + main column.
// - < lg: the existing overlay drawer remains the primary navigation.
// The top bar is global chrome (mobile menu, date, theme, notifications, user);
// page titles and page actions belong to <PageHeader> inside each page.
//
// Roadmap 0.5: a skip link is the first focusable element and <main> is a
// focusable landmark (tabIndex=-1) so keyboard users can jump past navigation.
export default function AppLayout() {
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [paletteOpen, setPaletteOpen] = useState(false)
  const toggleDrawer = useCallback(() => setDrawerOpen((v) => !v), [])
  const closePalette = useCallback(() => setPaletteOpen(false), [])

  // Roadmap 4.1: one global shortcut, one palette. Ctrl/Cmd+K toggles it, but
  // never opens it on top of another Modal (the palette itself toggles closed).
  useEffect(() => {
    const onKeyDown = (event) => {
      if (event.repeat) return
      if (event.altKey || event.shiftKey) return
      if (event.key?.toLowerCase() !== 'k') return
      if (!event.ctrlKey && !event.metaKey) return

      event.preventDefault()
      setPaletteOpen((wasOpen) => {
        if (wasOpen) return false
        // The navigation drawer always exists (translated off-screen) and marks
        // itself aria-hidden when closed, so only count a visible dialog.
        const otherDialog = document.querySelector(
          '[role="dialog"][aria-modal="true"]:not([aria-hidden="true"])'
        )
        return otherDialog ? false : true
      })
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [])

  return (
    <div className="min-h-screen bg-page transition-colors duration-200">
      <SkipLink />
      <NavDrawer open={drawerOpen} onClose={() => setDrawerOpen(false)} />
      <div className="lg:flex">
        <AppSidebar />
        <div className="min-w-0 flex-1 flex flex-col min-h-screen">
          <TopBar
            drawerOpen={drawerOpen}
            onToggleDrawer={toggleDrawer}
            onOpenCommandPalette={() => setPaletteOpen(true)}
          />
          <main
            id="main"
            tabIndex={-1}
            aria-label="محتوای اصلی"
            className="min-w-0 flex-1 focus:outline-none"
          >
            <Outlet context={{ openSidebar: () => setDrawerOpen(true), drawerOpen, toggleDrawer }} />
          </main>
        </div>
      </div>
      <CommandPalette open={paletteOpen} onClose={closePalette} />
    </div>
  )
}
