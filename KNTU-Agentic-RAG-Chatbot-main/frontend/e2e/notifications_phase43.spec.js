import { test, expect } from '@playwright/test'

// Roadmap 4.3 — real role-aware notification center in TopBar. The API is
// stubbed with real-shaped items so the suite covers unread state, navigation,
// independent states and the unchanged student/admin shells.

const admin = {
  username: 'supervisor',
  name: 'مدیر سامانه',
  role: 'admin',
  admin_level: 'super',
  token: 'test-token',
}

const student = {
  username: 'student',
  name: 'دانشجوی نمونه',
  role: 'student',
  token: 'test-token',
}

const MINUTE = 60 * 1000
const iso = (offset) => new Date(Date.now() + offset).toISOString()

const adminItems = [
  {
    id: 'system-rerank_fallback-1',
    kind: 'system',
    severity: 'warning',
    title: 'رتبه‌بندی به روش جایگزین بازگشت',
    detail: 'rerank_fallback_rrf',
    ts: iso(-2 * MINUTE),
    href: '/admin/settings?section=health',
  },
  {
    id: 'job-43',
    kind: 'job',
    severity: 'error',
    title: 'پردازش «آیین‌نامهٔ نمونه» ناموفق بود',
    detail: 'FAILED',
    ts: iso(-5 * MINUTE),
    href: '/officer/ingest/wizard/43',
  },
  {
    id: 'document-11',
    kind: 'document',
    severity: 'success',
    title: 'سند «آیین‌نامهٔ آموزشی.md» با موفقیت ایندکس شد',
    detail: 'بارگذاری سند',
    ts: iso(-8 * MINUTE),
    href: '/admin/documents?search=%D8%A2%DB%8C%DB%8C%D9%86',
  },
  {
    id: 'feedback-99',
    kind: 'feedback',
    severity: 'warning',
    title: 'بازخورد منفی جدید به یک پاسخ',
    detail: 'ثبت بازخورد منفی در بخش گفتگو',
    ts: iso(-12 * MINUTE),
    href: '/admin#feedback-heading',
  },
  {
    id: 'announcement-1',
    kind: 'announcement',
    severity: 'info',
    title: 'شروع ثبت‌نام اینترنتی ورودی‌های جدید',
    detail: 'فوری',
    ts: iso(-30 * MINUTE),
    href: '/admin/announcements',
  },
]

const studentItems = [
  {
    id: 'answer-501',
    kind: 'answer',
    severity: 'info',
    title: 'پاسخ جدید در «شرایط مرخصی تحصیلی»',
    detail: 'پاسخ سامانه آماده است',
    ts: iso(-3 * MINUTE),
    href: '/chat/12',
  },
  {
    id: 'announcement-2',
    kind: 'announcement',
    severity: 'warning',
    title: 'مهلت انتخاب واحد نیمسال جاری',
    detail: 'تقویم آموزشی',
    ts: iso(-20 * MINUTE),
    href: '/dashboard',
  },
]

function json(route, status, body) {
  return route
    .fulfill({
      status,
      contentType: 'application/json',
      body: JSON.stringify(body),
    })
    .catch(() => {})
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

async function installMocks(page, user, options = {}) {
  const counters = { notifications: 0 }
  const items = options.items ?? (user.role === 'admin' ? adminItems : studentItems)
  const delay = options.delay ?? 0
  const fail = options.fail ?? false
  const empty = options.empty ?? false

  await page.addInitScript(
    (payload) => {
      localStorage.setItem('kntu_user', JSON.stringify(payload.user))
      localStorage.setItem('kntu_theme', 'light')
    },
    { user }
  )

  // Narrow fallback first; specific routes registered later win.
  await page.route('**/api/**', (route) => json(route, 200, {}))

  await page.route('**/api/auth/me', (route) => json(route, 200, user))
  await page.route('**/api/auth/logout', (route) => json(route, 200, { ok: true }))

  await page.route('**/api/chat/**', (route) => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/chat/mode')) return json(route, 200, { agentic_v2_enabled: true })
    if (path.endsWith('/chat/sessions') || path.endsWith('/chat/suggested')) {
      return json(route, 200, [])
    }
    return json(route, 200, {})
  })

  await page.route('**/api/notifications**', async (route) => {
    counters.notifications += 1
    if (delay) await sleep(delay)
    if (fail) return json(route, 500, { detail: 'notifications error' })
    return json(route, 200, {
      items: empty ? [] : items,
      generated_at: new Date().toISOString(),
    })
  })

  await page.route('**/api/documents/**', (route) => {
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

  await page.route('**/api/admin/announcements**', (route) => json(route, 200, []))
  await page.route('**/api/announcements/active', (route) => json(route, 200, []))

  return counters
}

async function gotoPage(page, path) {
  await page.goto(path)
  await expect(page.locator('h1').first()).toBeVisible()
}

async function openPanel(page) {
  const trigger = page.getByTestId('topbar-notifications-trigger')
  await trigger.click()
  await expect(page.getByTestId('topbar-notifications-panel')).toBeVisible()
  return trigger
}

test.describe('notification center', () => {
  test('admin sees real grouped items and the legacy fake feed is gone', async ({ page }) => {
    await installMocks(page, admin)
    await gotoPage(page, '/admin/profile')
    const trigger = await openPanel(page)

    await expect(trigger).toHaveAttribute('aria-expanded', 'true')
    await expect(page.getByTestId('notification-item-system-rerank_fallback-1')).toBeVisible()
    await expect(page.getByTestId('notification-item-job-43')).toBeVisible()
    await expect(page.getByTestId('notification-item-document-11')).toBeVisible()
    await expect(page.getByTestId('notification-item-feedback-99')).toBeVisible()
    await expect(page.getByTestId('notification-item-announcement-1')).toBeVisible()

    await expect(page.getByText('یک دانشجوی جدید به سامانه پیوست')).toHaveCount(0)
    await expect(page.getByText('حالت چند-عاملی برای پاسخ‌های دقیق‌تر فعال است')).toHaveCount(0)
    await expect(page.getByTestId('notification-unread-dot')).toBeVisible()
    await expect(page.getByTestId('notification-mark-all')).toBeVisible()
  })

  test('reading one item persists per user after reload', async ({ page }) => {
    await installMocks(page, admin)
    await gotoPage(page, '/admin/profile')
    await openPanel(page)

    await expect(page.getByTestId('notification-dot-document-11')).toBeVisible()
    await page.getByTestId('notification-item-document-11').click()

    await expect(page.getByTestId('topbar-notifications-panel')).toHaveCount(0)
    await expect(page).toHaveURL(/\/admin\/documents/)

    await page.reload()
    await openPanel(page)
    await expect(page.getByTestId('notification-dot-document-11')).toHaveCount(0)
    await expect(page.getByTestId('notification-dot-job-43')).toBeVisible()
  })

  test('mark all read clears the unread badge and survives reload', async ({ page }) => {
    await installMocks(page, admin)
    await gotoPage(page, '/admin/profile')
    const trigger = await openPanel(page)

    await page.getByTestId('notification-mark-all').click()
    await expect(page.getByTestId('notification-unread-dot')).toHaveCount(0)
    await expect(page.getByTestId('notification-mark-all')).toHaveCount(0)

    await page.reload()
    const reopened = page.getByTestId('topbar-notifications-trigger')
    await expect(reopened.locator('[data-testid="notification-unread-dot"]')).toHaveCount(0)
    await openPanel(page)
    await expect(page.getByTestId('notification-mark-all')).toHaveCount(0)
  })

  test('loading, empty and error are independent and retry works', async ({ page }) => {
    await installMocks(page, admin, { delay: 700 })
    await gotoPage(page, '/admin/profile')
    await page.getByTestId('topbar-notifications-trigger').click()
    await expect(page.getByTestId('notification-loading')).toBeVisible()
    await expect(page.getByTestId('notification-item-job-43')).toBeVisible({ timeout: 5000 })

    await page.unroute('**/api/notifications**')
    await installMocks(page, admin, { empty: true })
    await page.reload()
    await openPanel(page)
    await expect(page.getByTestId('notification-empty')).toBeVisible()
    await expect(page.getByTestId('notification-empty')).toContainText('اعلان تازه‌ای ندارید')

    await page.unroute('**/api/notifications**')
    const counter = await installMocks(page, admin, { fail: true })
    await page.reload()
    await openPanel(page)
    await expect(page.getByTestId('notification-error')).toBeVisible()
    const before = counter.notifications
    await page.getByRole('button', { name: 'تلاش دوباره' }).click()
    await expect.poll(() => counter.notifications).toBeGreaterThan(before)
  })

  test('student gets only announcements and their own answers', async ({ page }) => {
    await installMocks(page, student)
    await gotoPage(page, '/profile')
    await openPanel(page)

    await expect(page.getByTestId('notification-item-answer-501')).toBeVisible()
    await expect(page.getByTestId('notification-item-announcement-2')).toBeVisible()
    await expect(page.getByTestId('notification-item-job-43')).toHaveCount(0)
    await expect(page.getByTestId('notification-item-feedback-99')).toHaveCount(0)
    await expect(page.getByText('پردازش «آیین‌نامهٔ نمونه» ناموفق بود')).toHaveCount(0)
  })

  test('Escape and outside click close the panel and restore focus', async ({ page }) => {
    await installMocks(page, admin)
    await gotoPage(page, '/admin/profile')
    const trigger = await openPanel(page)

    await page.keyboard.press('Escape')
    await expect(page.getByTestId('topbar-notifications-panel')).toHaveCount(0)
    await expect(trigger).toBeFocused()

    await openPanel(page)
    // Click a point outside the popover (the mobile panel covers the page H1).
    await page.mouse.click(4, page.viewportSize().height - 4)
    await expect(page.getByTestId('topbar-notifications-panel')).toHaveCount(0)
  })

  test('panel never causes horizontal overflow', async ({ page }) => {
    await installMocks(page, admin)
    await gotoPage(page, '/admin/profile')
    await openPanel(page)

    for (const width of [360, 768, 1024, 1280, 1440]) {
      await page.setViewportSize({ width, height: 800 })
      await page.waitForTimeout(120)
      await expect(page.getByTestId('topbar-notifications-panel')).toBeVisible()
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth
      )
      expect(overflow, `horizontal overflow at ${width}px`).toBeLessThanOrEqual(0)
    }
  })
})
