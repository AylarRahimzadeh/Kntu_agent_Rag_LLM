import { test, expect } from '@playwright/test'

// Roadmap 4.1 — global Command Palette. No backend is required: auth, documents,
// chat and ingestion calls are stubbed so the suite focuses on the palette,
// role gating, keyboard behaviour and the ?upload=1 deep link.
const student = {
  username: 'student',
  name: 'دانشجوی نمونه',
  role: 'student',
  token: 'test-token',
}

const faculty = {
  username: 'admin',
  name: 'کارشناس آموزش',
  role: 'admin',
  admin_level: 'faculty',
  token: 'test-token',
}

const superAdmin = {
  username: 'supervisor',
  name: 'مدیر سامانه',
  role: 'admin',
  admin_level: 'super',
  token: 'test-token',
}

function json(route, status, body) {
  return route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  })
}

async function installMocks(page, user) {
  await page.addInitScript(
    (payload) => {
      localStorage.setItem('kntu_user', JSON.stringify(payload.user))
      localStorage.setItem('kntu_theme', 'light')
    },
    { user }
  )

  // Auth: broad catch-all first, then the specific endpoints (last wins).
  await page.route('**/api/auth/**', (route) => json(route, 200, {}))
  await page.route('**/api/auth/me', (route) => json(route, 200, user))
  await page.route('**/api/auth/logout', (route) => json(route, 200, { ok: true }))

  await page.route('**/api/chat/**', (route) => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/chat/mode')) {
      return json(route, 200, { agentic_v2_enabled: true })
    }
    if (path.endsWith('/chat/sessions') || path.endsWith('/chat/suggested')) {
      return json(route, 200, [])
    }
    return json(route, 200, {})
  })

  await page.route('**/api/documents**', (route) => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/documents/stats')) {
      return json(route, 200, {
        total: 0,
        indexed: 0,
        pending: 0,
        error: 0,
        current: 0,
        metadata_complete: 0,
        years: [],
        types: [],
      })
    }
    if (path.endsWith('/documents/reindex-status')) {
      return json(route, 200, { pending_reindex: false, document_count: 0 })
    }
    return json(route, 200, { items: [], total: 0, page: 1, pages: 1 })
  })

  await page.route('**/api/ingestion/**', (route) => json(route, 200, {}))
}

async function gotoPage(page, path) {
  await page.goto(path)
  await expect(page.locator('h1').first()).toBeVisible()
}

async function triggerFor(page) {
  const desktop = page.getByTestId('command-palette-trigger')
  if (await desktop.isVisible()) return desktop
  return page.getByTestId('command-palette-trigger-mobile')
}

async function openWithShortcut(page, keys = 'Control+k') {
  await page.keyboard.press(keys)
  await expect(page.getByTestId('command-palette')).toBeVisible()
}

test.describe('command palette', () => {
  test('Ctrl+K opens exactly one dialog and leaves the page H1 intact', async ({ page }) => {
    await installMocks(page, student)
    await gotoPage(page, '/profile')

    const heading = page.locator('h1').first()
    const before = await heading.textContent()

    await openWithShortcut(page)
    await expect(page.getByRole('dialog')).toHaveCount(1)
    await expect(page.getByRole('heading', { name: 'پالت دستورها' })).toBeVisible()
    await expect(heading).toHaveText(before)

    await page.keyboard.press('Escape')
    await expect(page.getByTestId('command-palette')).toHaveCount(0)
  })

  test('Meta+K opens; TopBar trigger opens and Escape restores focus', async ({ page }) => {
    await installMocks(page, student)
    await gotoPage(page, '/profile')

    await openWithShortcut(page, 'Meta+k')
    await expect(page.getByRole('dialog')).toHaveCount(1)
    await page.keyboard.press('Escape')
    await expect(page.getByTestId('command-palette')).toHaveCount(0)

    const trigger = await triggerFor(page)
    await trigger.click()
    const input = page.getByRole('combobox', { name: 'جستجوی دستورها' })
    await expect(input).toBeFocused()

    await page.keyboard.press('Escape')
    await expect(page.getByTestId('command-palette')).toHaveCount(0)
    await expect(trigger).toBeFocused()
  })

  test('filters with Arabic/Persian normalization, moves and navigates', async ({ page }) => {
    await installMocks(page, faculty)
    await gotoPage(page, '/admin/documents')

    await openWithShortcut(page)
    const input = page.getByRole('combobox', { name: 'جستجوی دستورها' })

    // Arabic kaf/yeh still match the Persian labels.
    await input.fill('كاربران')
    await expect(page.getByTestId('command-item-nav-admin-users')).toBeVisible()
    const options = page.getByRole('listbox', { name: 'دستورها' }).getByRole('option')
    await expect(options).toHaveCount(1)

    await input.fill('')
    const firstId = await options.first().getAttribute('id')
    const lastId = await options.last().getAttribute('id')

    await page.keyboard.press('ArrowUp')
    await expect(input).toHaveAttribute('aria-activedescendant', lastId)
    await page.keyboard.press('ArrowDown')
    await expect(input).toHaveAttribute('aria-activedescendant', firstId)
    await page.keyboard.press('End')
    await expect(input).toHaveAttribute('aria-activedescendant', lastId)
    await page.keyboard.press('Home')
    await expect(input).toHaveAttribute('aria-activedescendant', firstId)

    await input.fill('حساب کاربری')
    await expect(page.getByTestId('command-item-nav-admin-profile')).toBeVisible()
    await page.keyboard.press('Enter')

    await expect(page).toHaveURL(/\/admin\/profile$/)
    await expect(page.getByTestId('command-palette')).toHaveCount(0)
  })

  test('shows the compact empty state without results', async ({ page }) => {
    await installMocks(page, student)
    await gotoPage(page, '/profile')

    await openWithShortcut(page)
    const input = page.getByRole('combobox', { name: 'جستجوی دستورها' })
    await input.fill('دستور-ناموجود-۱۲۳')

    await expect(page.getByTestId('command-empty')).toBeVisible()
    await expect(
      page.getByRole('listbox', { name: 'دستورها' }).getByRole('option')
    ).toHaveCount(0)
  })

  test('student sees only student commands', async ({ page }) => {
    await installMocks(page, student)
    await gotoPage(page, '/profile')

    await openWithShortcut(page)
    await expect(page.getByTestId('command-item-action-new-chat')).toBeVisible()
    await expect(page.getByTestId('command-item-action-profile')).toBeVisible()
    await expect(page.getByTestId('command-item-action-theme')).toBeVisible()

    await expect(page.getByTestId('command-item-action-quick-upload')).toHaveCount(0)
    await expect(page.getByTestId('command-item-action-ingest-wizard')).toHaveCount(0)
    await expect(page.getByTestId('command-item-action-logout')).toHaveCount(0)
    await expect(page.getByTestId('command-item-nav-admin-users')).toHaveCount(0)
    await expect(page.getByTestId('command-item-nav-admin-settings')).toHaveCount(0)
  })

  test('faculty admin sees admin actions but not super-admin settings', async ({ page }) => {
    await installMocks(page, faculty)
    await gotoPage(page, '/admin/documents')

    await openWithShortcut(page)
    await expect(page.getByTestId('command-item-nav-admin-chat')).toBeVisible()
    await expect(page.getByTestId('command-item-action-admin-new-chat')).toBeVisible()
    await expect(page.getByTestId('command-item-nav-admin-users')).toBeVisible()
    await expect(page.getByTestId('command-item-action-quick-upload')).toBeVisible()
    await expect(page.getByTestId('command-item-action-ingest-wizard')).toBeVisible()
    await expect(page.getByTestId('command-item-action-logout')).toBeVisible()
    await expect(page.getByTestId('command-item-nav-admin-settings')).toHaveCount(0)
  })

  test('super-admin sees settings from nav.js', async ({ page }) => {
    await installMocks(page, superAdmin)
    await gotoPage(page, '/admin/documents')

    await openWithShortcut(page)
    await expect(page.getByTestId('command-item-nav-admin-settings')).toBeVisible()
    await expect(page.getByTestId('command-item-nav-admin-chat')).toBeVisible()
  })

  test('theme action closes the palette and toggles the dark class', async ({ page }) => {
    await installMocks(page, student)
    await gotoPage(page, '/profile')
    const html = page.locator('html')
    await expect(html).not.toHaveClass(/dark/)

    await openWithShortcut(page)
    await page.getByTestId('command-item-action-theme').click()

    await expect(page.getByTestId('command-palette')).toHaveCount(0)
    await expect(html).toHaveClass(/dark/)
    expect(await page.evaluate(() => localStorage.getItem('kntu_theme'))).toBe('dark')
  })

  test('quick-upload action opens the existing upload modal and clears ?upload=1', async ({ page }) => {
    await installMocks(page, faculty)
    await gotoPage(page, '/admin/documents')

    await openWithShortcut(page)
    await page.getByTestId('command-item-action-quick-upload').click()

    await expect(page.getByTestId('document-upload-modal')).toBeVisible()
    await expect(page.getByRole('heading', { name: 'بارگذاری سریع' })).toBeVisible()
    await expect(page).not.toHaveURL(/upload=1/)
  })

  test('?upload=1 deep link opens quick upload and keeps other filters', async ({ page }) => {
    await installMocks(page, faculty)
    await gotoPage(page, '/admin/documents?status=indexed&upload=1')

    await expect(page.getByTestId('document-upload-modal')).toBeVisible()
    await expect(page.getByRole('heading', { name: 'بارگذاری سریع' })).toBeVisible()
    await expect(page).toHaveURL(/status=indexed/)
    await expect(page).not.toHaveURL(/upload=1/)
  })

  test('ingestion-wizard action navigates to the existing wizard', async ({ page }) => {
    await installMocks(page, faculty)
    await gotoPage(page, '/admin/documents')

    await openWithShortcut(page)
    await page.getByTestId('command-item-action-ingest-wizard').click()

    await expect(page).toHaveURL(/\/officer\/ingest\/wizard$/)
    await expect(page.getByTestId('command-palette')).toHaveCount(0)
  })

  test('new-chat action resets the session surface and navigates to /chat', async ({ page }) => {
    await installMocks(page, student)
    await gotoPage(page, '/profile')

    await openWithShortcut(page)
    await page.getByTestId('command-item-action-new-chat').click()

    await expect(page).toHaveURL(/\/chat$/)
    await expect(page.getByTestId('command-palette')).toHaveCount(0)
  })

  test('logout action lets ProtectedRoute redirect to /login', async ({ page }) => {
    await installMocks(page, faculty)
    await gotoPage(page, '/admin/documents')

    await openWithShortcut(page)
    await page.getByTestId('command-item-action-logout').click()

    await expect(page).toHaveURL(/\/login/)
  })

  test('Ctrl+K does not open on top of another modal', async ({ page }) => {
    await installMocks(page, faculty)
    await gotoPage(page, '/admin/documents?upload=1')
    await expect(page.getByTestId('document-upload-modal')).toBeVisible()

    await page.keyboard.press('Control+k')
    await expect(page.getByTestId('command-palette')).toHaveCount(0)
    await expect(page.getByRole('dialog')).toHaveCount(1)
  })

  test('typing in a normal input is not hijacked and Ctrl+K still opens the palette', async ({ page }) => {
    await installMocks(page, faculty)
    await gotoPage(page, '/admin/documents')

    const search = page.getByTestId('documents-search')
    await search.click()
    await search.type('abc', { delay: 20 })
    await expect(search).toHaveValue('abc')

    await page.keyboard.press('Control+k')
    await expect(page.getByTestId('command-palette')).toBeVisible()
    await expect(page.getByRole('combobox', { name: 'جستجوی دستورها' })).toBeFocused()
  })

  test('palette never causes horizontal overflow', async ({ page }) => {
    await installMocks(page, faculty)
    await gotoPage(page, '/admin/documents')
    await openWithShortcut(page)

    for (const width of [360, 768, 1024, 1280, 1440]) {
      await page.setViewportSize({ width, height: 800 })
      await page.waitForTimeout(120)
      await expect(page.getByTestId('command-palette')).toBeVisible()
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth
      )
      expect(overflow, `horizontal overflow at ${width}px`).toBeLessThanOrEqual(0)
    }
  })
})
