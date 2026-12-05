import { test, expect } from '@playwright/test'

// Roadmap 2.2 — /admin/calendar. The Python API is stubbed so these checks
// focus on URL state, continuous multi-day bars, responsive layout, the event
// drawer and note autosave.
const admin = {
  username: 'admin',
  name: 'کارشناس آموزش',
  role: 'admin',
  admin_level: 'faculty',
  token: 'test-token',
}

const events = [
  {
    id: 101,
    title: 'بازهٔ انتخاب واحد ارشد',
    description: 'از طریق سامانهٔ گلستان انجام می‌شود.',
    event_type: 'exam',
    audience: 'master',
    start_date: '2026-11-02',
    end_date: '2026-11-04',
    created_by: 'admin',
    created_at: '2026-10-01T08:00:00Z',
    updated_at: '2026-10-02T09:00:00Z',
  },
  {
    id: 102,
    title: 'حذف و اضافه کارشناسی',
    description: null,
    event_type: 'add_drop',
    audience: 'bachelor',
    start_date: '2026-11-05',
    end_date: null,
    created_by: 'admin',
    created_at: '2026-10-01T08:00:00Z',
    updated_at: '2026-10-01T08:00:00Z',
  },
  {
    id: 103,
    title: 'تعطیل رسمی',
    description: null,
    event_type: 'holiday',
    audience: 'all',
    start_date: '2026-11-06',
    end_date: null,
    created_by: 'admin',
    created_at: '2026-10-01T08:00:00Z',
    updated_at: '2026-10-01T08:00:00Z',
  },
  {
    id: 104,
    title: 'جلسهٔ دکترا',
    description: null,
    event_type: 'other',
    audience: 'phd',
    start_date: '2026-11-15',
    end_date: null,
    created_by: 'admin',
    created_at: '2026-10-01T08:00:00Z',
    updated_at: '2026-10-01T08:00:00Z',
  },
]

const initialNotes = {
  '2026-11-05': 'یادداشت اولیه',
}

function json(route, status, body) {
  return route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  })
}

function eventsInRange(start, end) {
  return events.filter(
    (event) => event.start_date <= end && (event.end_date || event.start_date) >= start
  )
}

async function installMocks(page, { empty = false, fail = false, notes = initialNotes } = {}) {
  await page.addInitScript(
    (user) => localStorage.setItem('kntu_user', JSON.stringify(user)),
    admin
  )
  await page.route('**/api/auth/me', (route) => json(route, 200, admin))
  await page.route('**/api/admin/calendar**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname
    const method = request.method()

    if (method === 'GET' && path.endsWith('/api/admin/calendar')) {
      if (fail) return json(route, 500, { detail: 'خطای آزمایشی سرور' })
      const start = url.searchParams.get('start') || '2000-01-01'
      const end = url.searchParams.get('end') || '2100-01-01'
      const scopedNotes = Object.entries(notes)
        .filter(([date]) => date >= start && date <= end)
        .map(([date, content]) => ({
          note_date: date,
          content,
          updated_at: '2026-11-05T10:00:00Z',
        }))
      return json(route, 200, {
        month: `${start}..${end}`,
        events: empty ? [] : eventsInRange(start, end),
        notes: scopedNotes,
      })
    }

    if (method === 'PUT' && path.endsWith('/api/admin/calendar/notes')) {
      const date = url.searchParams.get('date')
      const body = request.postDataJSON()
      notes[date] = body.content
      return json(route, 200, {
        note_date: date,
        content: body.content,
        updated_at: new Date().toISOString(),
      })
    }

    if (method === 'POST' && path.endsWith('/api/admin/calendar/events')) {
      const body = request.postDataJSON()
      return json(route, 201, {
        id: 999,
        created_by: 'admin',
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        ...body,
      })
    }

    if (method === 'PATCH' && /\/api\/admin\/calendar\/events\/\d+$/.test(path)) {
      const body = request.postDataJSON()
      return json(route, 200, {
        ...events[0],
        ...body,
        updated_at: new Date().toISOString(),
      })
    }

    if (method === 'DELETE' && /\/api\/admin\/calendar\/events\/\d+$/.test(path)) {
      return route.fulfill({ status: 204, body: '' })
    }

    return json(route, 404, { detail: 'not mocked' })
  })
}

async function overflow(page) {
  return page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth
  )
}

test.describe('Roadmap 2.2 — /admin/calendar', () => {
  test('view, date and filters live in the URL and survive refresh', async ({ page }) => {
    await installMocks(page)
    await page.goto('/admin/calendar?view=week&date=2026-11-02&audience=master&type=exam')

    await expect(page.getByTestId('calendar-view-switch').getByRole('button', { name: 'هفته' })).toHaveAttribute('aria-pressed', 'true')
    await expect(page.getByTestId('calendar-audience-filter')).toHaveValue('master')
    await expect(page.getByTestId('calendar-type-filter')).toHaveValue('exam')
    await expect(page.getByTestId('calendar-heading')).toContainText('آبان')

    await page.reload()
    await expect(page).toHaveURL(/view=week/)
    await expect(page).toHaveURL(/date=2026-11-02/)
    await expect(page.getByTestId('calendar-audience-filter')).toHaveValue('master')
    await expect(page.getByTestId('calendar-type-filter')).toHaveValue('exam')
    await expect(page.getByTestId('calendar-week-view')).toBeVisible()
  })

  test('a multi-day event is one continuous bar, not one card per day', async ({ page }) => {
    await installMocks(page)
    await page.setViewportSize({ width: 1280, height: 800 })
    await page.goto('/admin/calendar?view=month&date=2026-11-02')

    const bars = page.getByTestId('calendar-event-bar-101')
    await expect(bars).toHaveCount(1)
    await expect(bars).toBeVisible()
    await expect(bars).toContainText('بازهٔ انتخاب واحد ارشد')

    const box = await bars.boundingBox()
    const oneColumn = await page.getByTestId('calendar-day-2026-11-02').boundingBox()
    expect(box.width).toBeGreaterThan(oneColumn.width * 2)

    await bars.click()
    await expect(page.getByTestId('calendar-event-drawer')).toBeVisible()
    await expect(page.getByTestId('calendar-event-range')).toContainText('آبان')
    await expect(page.getByTestId('calendar-event-drawer')).toContainText('توضیحات')
  })

  test('month, week and day switches update the URL', async ({ page }) => {
    await installMocks(page)
    await page.setViewportSize({ width: 1280, height: 800 })
    await page.goto('/admin/calendar?view=month&date=2026-11-02')
    await expect(page.getByTestId('calendar-month-view')).toBeVisible()

    await page.getByTestId('calendar-view-switch').getByRole('button', { name: 'هفته' }).click()
    await expect(page.getByTestId('calendar-week-view')).toBeVisible()
    await expect(page).toHaveURL(/view=week/)

    await page.getByTestId('calendar-view-switch').getByRole('button', { name: 'روز' }).click()
    await expect(page.getByTestId('calendar-day-view')).toBeVisible()
    await expect(page).toHaveURL(/view=day/)
  })

  test('mobile opens the day view and has no horizontal overflow', async ({ page }) => {
    await installMocks(page)
    await page.setViewportSize({ width: 360, height: 760 })
    await page.goto('/admin/calendar')
    await page.waitForURL(/view=day/)
    await expect(page.getByTestId('calendar-day-view')).toBeVisible()
    expect(await overflow(page)).toBeLessThanOrEqual(0)
    await expect(page.getByTestId('calendar-day-panel')).toBeVisible()
  })

  test('zero horizontal overflow at 360–1440 in month view', async ({ page }) => {
    await installMocks(page)
    for (const width of [360, 768, 1024, 1280, 1440]) {
      await page.setViewportSize({ width, height: width <= 768 ? 900 : 800 })
      await page.goto('/admin/calendar?view=month&date=2026-11-02')
      await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)
      expect(await overflow(page), `overflow at ${width}px`).toBeLessThanOrEqual(0)
    }
  })

  test('filters and legend show holiday events', async ({ page }) => {
    await installMocks(page)
    await page.setViewportSize({ width: 1280, height: 800 })
    await page.goto('/admin/calendar?view=month&date=2026-11-02')
    await expect(page.getByText('راهنما')).toBeVisible()

    await page.getByTestId('calendar-type-filter').selectOption('holiday')
    await expect(page).toHaveURL(/type=holiday/)
    await expect(page.getByTestId('calendar-event-bar-103')).toBeVisible()
    await expect(page.getByTestId('calendar-event-bar-101')).toHaveCount(0)
  })

  test('day note autosaves with a visible indicator', async ({ page }) => {
    await installMocks(page)
    await page.setViewportSize({ width: 1280, height: 800 })
    await page.goto('/admin/calendar?view=day&date=2026-11-05')

    const input = page.getByTestId('calendar-note-input')
    await expect(input).toHaveValue('یادداشت اولیه')

    const saved = page.waitForResponse(
      (response) =>
        response.url().includes('/api/admin/calendar/notes') &&
        response.request().method() === 'PUT'
    )
    await input.fill('یادداشت تازه برای پیگیری')
    await saved
    await expect(page.getByTestId('calendar-note-status')).toContainText('ذخیره شد')
  })

  test('empty and error states keep the page understandable', async ({ page }) => {
    await installMocks(page, { empty: true })
    await page.setViewportSize({ width: 1280, height: 800 })
    await page.goto('/admin/calendar?view=day&date=2026-11-05')
    await expect(page.getByTestId('calendar-empty')).toBeVisible()
    await expect(page.getByText('رویدادی در این روز نیست')).toBeVisible()

    await page.unroute('**/api/admin/calendar**')
    await installMocks(page, { fail: true })
    await page.goto('/admin/calendar?view=day&date=2026-11-05')
    await expect(page.getByTestId('calendar-error')).toBeVisible()
    await expect(page.getByTestId('calendar-error')).toContainText('تقویم بارگذاری نشد')
    await expect(page.getByRole('button', { name: 'تلاش دوباره' }).first()).toBeVisible()
  })

  test('creating an event posts the form payload', async ({ page }) => {
    await installMocks(page)
    await page.setViewportSize({ width: 1280, height: 800 })
    await page.goto('/admin/calendar?view=day&date=2026-11-05')

    await page.getByRole('button', { name: 'رویداد جدید' }).click()
    await expect(page.getByTestId('calendar-event-form')).toBeVisible()
    await page.getByTestId('calendar-event-title').fill('رویداد آزمایشی')
    await page.getByTestId('calendar-event-type').selectOption('holiday')

    const posted = page.waitForRequest(
      (request) =>
        request.method() === 'POST' && request.url().endsWith('/api/admin/calendar/events')
    )
    await page.getByRole('button', { name: 'ذخیره', exact: true }).click()
    const request = await posted
    const body = request.postDataJSON()
    expect(body.title).toBe('رویداد آزمایشی')
    expect(body.event_type).toBe('holiday')
    expect(body.start_date).toBe('2026-11-05')
  })

  test('print button calls window.print', async ({ page }) => {
    await installMocks(page)
    await page.setViewportSize({ width: 1280, height: 800 })
    await page.goto('/admin/calendar?view=month&date=2026-11-02')
    await page.evaluate(() => {
      window.__printed = false
      window.print = () => {
        window.__printed = true
      }
    })
    await page.getByRole('button', { name: 'چاپ تقویم' }).click()
    expect(await page.evaluate(() => window.__printed)).toBe(true)
  })
})
