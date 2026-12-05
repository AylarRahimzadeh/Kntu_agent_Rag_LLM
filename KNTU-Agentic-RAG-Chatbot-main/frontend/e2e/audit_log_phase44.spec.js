import { test, expect } from '@playwright/test'

// Roadmap 4.4 — admin-only audit log. The API is stubbed with real-shaped
// rows and the mock applies the same filters/pagination as the backend so the
// suite verifies URL state, refresh/back, empty variants and retry.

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

const ACTION_LABELS = {
  upload: 'بارگذاری سند',
  publish: 'انتشار از ویزارد',
  reprocess: 'بازایندکس سند',
  reindex: 'بازسازی ایندکس',
  metadata: 'ویرایش شناسنامه',
  status: 'تغییر وضعیت',
}

const ACTOR_OPTIONS = ['admin', 'admin_cs', 'supervisor']
const STATUS_OPTIONS = ['indexed', 'error', 'pending']

const DAY = 24 * 60 * 60 * 1000
const MINUTE = 60 * 1000

const ALL_ITEMS = Array.from({ length: 25 }, (_, index) => {
  const action = index === 0 ? 'upload' : index === 1 ? 'metadata' : ['publish', 'reindex', 'status'][index % 3]
  const status = index === 0 ? 'indexed' : index === 1 ? 'error' : STATUS_OPTIONS[index % 3]
  const actor = index === 2 ? null : ACTOR_OPTIONS[index % ACTOR_OPTIONS.length]
  const isPdf = index % 2 === 1
  const created = new Date(Date.now() - (index >= 20 ? 40 * DAY : index * MINUTE))
  return {
    id: 101 + index,
    document_id: isPdf ? 22 : 11,
    document_name: isPdf ? 'دستورالعمل آزمون.pdf' : 'آیین‌نامهٔ آموزشی.md',
    document_type: isPdf ? 'pdf' : 'markdown',
    action,
    action_label: ACTION_LABELS[action],
    status,
    detail: `توضیح واقعی رویداد ${index + 1}`,
    actor,
    created_at: created.toISOString(),
  }
})

const FACETS = {
  actors: ACTOR_OPTIONS,
  actions: Object.entries(ACTION_LABELS).map(([value, label]) => ({ value, label })),
  statuses: STATUS_OPTIONS,
}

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
  const counters = { audit: 0 }
  const items = options.empty ? [] : ALL_ITEMS
  const delay = options.delay ?? 0
  const fail = options.fail ?? false

  await page.addInitScript(
    (payload) => {
      localStorage.setItem('kntu_user', JSON.stringify(payload.user))
      localStorage.setItem('kntu_theme', payload.theme)
    },
    { user, theme: options.theme || 'light' }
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

  await page.route('**/api/notifications**', (route) =>
    json(route, 200, { items: [], generated_at: new Date().toISOString() })
  )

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

  await page.route('**/api/admin/announcements**', (route) => json(route, 200, []))
  await page.route('**/api/announcements/active', (route) => json(route, 200, []))

  await page.route('**/api/admin/audit**', async (route) => {
    counters.audit += 1
    if (delay) await sleep(delay)
    if (fail) return json(route, 500, { detail: 'audit error' })

    const url = new URL(route.request().url())
    const actor = url.searchParams.get('actor') || ''
    const action = url.searchParams.get('action') || ''
    const status = url.searchParams.get('status') || ''
    const days = Number(url.searchParams.get('days') || 0)
    const pageSize = Math.max(1, Number(url.searchParams.get('page_size') || 20))
    const cutoff = days ? Date.now() - days * DAY : null

    let filtered = items.filter((item) => {
      if (actor && !(item.actor || '').toLowerCase().includes(actor.toLowerCase())) return false
      if (action && item.action !== action) return false
      if (status && item.status !== status) return false
      if (cutoff && new Date(item.created_at).getTime() < cutoff) return false
      return true
    })
    filtered = [...filtered].sort(
      (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
    )

    const total = filtered.length
    const pages = Math.max(1, Math.ceil(total / pageSize))
    const requested = Math.max(1, Number(url.searchParams.get('page') || 1))
    const current = Math.min(requested, pages)
    return json(route, 200, {
      items: filtered.slice((current - 1) * pageSize, current * pageSize),
      total,
      page: current,
      page_size: pageSize,
      pages,
      facets: options.empty ? { actors: [], actions: [], statuses: [] } : FACETS,
    })
  })

  return counters
}

async function gotoPage(page, path) {
  await page.goto(path)
  await expect(page.locator('h1').first()).toBeVisible()
}

test.describe('audit log', () => {
  test('admin sees the real audit table, facets and document links', async ({ page }) => {
    await installMocks(page, admin)
    await gotoPage(page, '/admin/audit')

    await expect(page.locator('h1').first()).toHaveText('گزارش فعالیت‌ها')
    await expect(page.getByTestId('audit-row-101')).toBeVisible()
    await expect(page.getByTestId('audit-row-101')).toContainText('بارگذاری سند')
    await expect(page.getByTestId('audit-row-101')).toContainText('admin')
    await expect(page.getByTestId('audit-row-101')).toContainText('آیین‌نامهٔ آموزشی.md')
    await expect(page.getByTestId('audit-row-101')).toContainText('ایندکس شد')
    await expect(page.getByTestId('audit-row-102')).toContainText('ویرایش شناسنامه')
    await expect(page.getByTestId('audit-row-102')).toContainText('خطا')
    // The missing actor is shown honestly, not replaced by a fake name.
    await expect(page.getByTestId('audit-row-103')).toContainText('نامشخص')
    await expect(page.getByTestId('audit-total')).toContainText('۲۵ رویداد')
    await expect(page.getByTestId('audit-doc-link-101')).toHaveAttribute(
      'href',
      /\/admin\/documents\?search=/
    )
  })

  test('student is redirected away and never sees audit rows', async ({ page }) => {
    const counters = await installMocks(page, student)
    await page.goto('/admin/audit')
    await expect(page).toHaveURL(/\/chat$/)
    await expect(page.getByTestId('audit-page')).toHaveCount(0)
    await expect(page.getByTestId('audit-row-101')).toHaveCount(0)
    expect(counters.audit).toBe(0)
  })

  test('filters stay in the URL across refresh and back', async ({ page }) => {
    await installMocks(page, admin)
    await gotoPage(page, '/admin/audit')

    await page.getByTestId('audit-filter-action').selectOption('metadata')
    await expect(page).toHaveURL(/action=metadata/)
    await expect(page.getByTestId('audit-row-102')).toBeVisible()
    await expect(page.getByTestId('audit-row-101')).toHaveCount(0)

    await page.getByTestId('audit-filter-status').selectOption('error')
    await expect(page).toHaveURL(/status=error/)
    await expect(page).toHaveURL(/action=metadata/)

    await page.getByTestId('audit-filter-days').selectOption('30')
    await expect(page).toHaveURL(/days=30/)

    await page.getByTestId('audit-filter-actor').fill('admin')
    await expect(page).toHaveURL(/actor=admin/)

    await page.reload()
    await expect(page.getByTestId('audit-filter-actor')).toHaveValue('admin')
    await expect(page.getByTestId('audit-filter-action')).toHaveValue('metadata')
    await expect(page.getByTestId('audit-filter-status')).toHaveValue('error')
    await expect(page.getByTestId('audit-filter-days')).toHaveValue('30')
    await expect(page.getByTestId('audit-row-102')).toBeVisible()

    await page.goBack()
    await expect(page).not.toHaveURL(/actor=admin/)
    await expect(page).toHaveURL(/action=metadata/)
    await expect(page).toHaveURL(/status=error/)
    await expect(page).not.toHaveURL(/days=30/)
    await expect(page.getByTestId('audit-filter-actor')).toHaveValue('')
  })

  test('pagination is server-side and survives reload', async ({ page }) => {
    await installMocks(page, admin)
    await gotoPage(page, '/admin/audit')

    await expect(page.getByTestId('audit-row-101')).toBeVisible()
    await expect(page.getByTestId('audit-next')).toBeEnabled()
    await page.getByTestId('audit-next').click()

    await expect(page).toHaveURL(/page=2/)
    await expect(page.getByTestId('audit-row-121')).toBeVisible()
    await expect(page.getByTestId('audit-row-101')).toHaveCount(0)
    await expect(page.getByTestId('audit-total')).toContainText('۲۵ رویداد')

    await page.reload()
    await expect(page.getByTestId('audit-row-121')).toBeVisible()
    await expect(page.getByTestId('audit-prev')).toBeEnabled()
  })

  test('loading, empty, filtered-empty and error are independent with retry', async ({ page }) => {
    await installMocks(page, admin, { delay: 700 })
    await gotoPage(page, '/admin/audit')
    await expect(page.getByTestId('audit-loading')).toBeVisible()
    await expect(page.getByTestId('audit-row-101')).toBeVisible({ timeout: 5000 })

    await page.unroute('**/api/admin/audit**')
    await installMocks(page, admin, { empty: true })
    await page.reload()
    await expect(page.getByTestId('audit-empty')).toBeVisible()
    await expect(page.getByTestId('audit-empty')).toContainText('هنوز رویدادی ثبت نشده')

    await page.unroute('**/api/admin/audit**')
    await installMocks(page, admin)
    await page.goto('/admin/audit?actor=nobody')
    await expect(page.getByTestId('audit-empty-filtered')).toBeVisible()
    await expect(page.getByTestId('audit-empty-filtered')).toContainText(
      'رویدادی با این فیلترها پیدا نشد'
    )
    await page.getByTestId('audit-clear-filters').click()
    await expect(page.getByTestId('audit-row-101')).toBeVisible()

    await page.unroute('**/api/admin/audit**')
    const counter = await installMocks(page, admin, { fail: true })
    await page.reload()
    await expect(page.getByTestId('audit-error')).toBeVisible()
    const before = counter.audit
    await page.getByRole('button', { name: 'تلاش دوباره' }).click()
    await expect.poll(() => counter.audit).toBeGreaterThan(before)
  })

  test('mobile cards, keyboard link, RTL/dark and zero overflow', async ({ page }) => {
    await installMocks(page, admin, { theme: 'dark' })
    await gotoPage(page, '/admin/audit')

    await expect(page.locator('html')).toHaveAttribute('dir', 'rtl')
    await expect(page.locator('html')).toHaveClass(/dark/)

    for (const width of [360, 768, 1024, 1280, 1440]) {
      await page.setViewportSize({ width, height: 800 })
      await page.waitForTimeout(100)
      await expect(page.getByTestId('audit-row-101')).toBeVisible()
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth
      )
      expect(overflow, `horizontal overflow at ${width}px`).toBeLessThanOrEqual(0)
    }

    // The same table becomes stacked cards below md.
    await page.setViewportSize({ width: 360, height: 800 })
    const headDisplay = await page
      .getByTestId('audit-row-101')
      .locator('xpath=ancestor::table')
      .locator('thead')
      .evaluate((element) => getComputedStyle(element).display)
    expect(headDisplay).toBe('none')

    const link = page.getByTestId('audit-doc-link-101')
    await link.focus()
    await expect(link).toBeFocused()
    await page.keyboard.press('Enter')
    await expect(page).toHaveURL(/\/admin\/documents\?search=/)
  })
})
