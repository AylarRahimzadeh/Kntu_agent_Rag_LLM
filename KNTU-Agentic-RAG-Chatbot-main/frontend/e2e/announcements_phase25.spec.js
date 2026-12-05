import { test, expect } from '@playwright/test'

// Roadmap 2.5 — /admin/announcements. The API is stubbed so the suite covers
// master-detail selection, the live landing-banner preview, scheduling/status,
// audience/priority, validation, duplicate/archive/delete and independent
// loading/empty/error states.
const current = {
  username: 'supervisor',
  name: 'مدیر سامانه',
  role: 'admin',
  admin_level: 'super',
  token: 'test-token',
}

const DAY = 24 * 60 * 60 * 1000
const NOW = Date.now()
const iso = (offset) => new Date(NOW + offset).toISOString()

const baseAnnouncements = [
  {
    id: 1,
    title: 'شروع ثبت‌نام اینترنتی ورودی‌های جدید',
    content: 'ثبت‌نام از امروز آغاز شده و تا پایان هفته ادامه دارد.',
    badge_text: 'فوری',
    priority: 'high',
    display_order: 0,
    is_active: true,
    starts_at: iso(-2 * DAY),
    ends_at: iso(5 * DAY),
    audience: 'students',
    is_archived: false,
    created_at: iso(-3 * DAY),
    updated_at: iso(-DAY),
  },
  {
    id: 2,
    title: 'مهلت انتخاب واحد نیمسال جاری',
    content: 'انتخاب واحد از هفتهٔ آینده در سامانهٔ آموزشی فعال می‌شود.',
    badge_text: 'تقویم آموزشی',
    priority: 'medium',
    display_order: 1,
    is_active: true,
    starts_at: iso(3 * DAY),
    ends_at: iso(10 * DAY),
    audience: 'all',
    is_archived: false,
    created_at: iso(-2 * DAY),
    updated_at: iso(-DAY),
  },
  {
    id: 3,
    title: 'برنامهٔ امتحانات پایان نیمسال',
    content: 'برنامهٔ امتحانات هفتهٔ گذشته منتشر شد.',
    badge_text: 'امتحانات',
    priority: 'low',
    display_order: 2,
    is_active: true,
    starts_at: iso(-20 * DAY),
    ends_at: iso(-5 * DAY),
    audience: 'all',
    is_archived: false,
    created_at: iso(-30 * DAY),
    updated_at: iso(-10 * DAY),
  },
  {
    id: 4,
    title: 'اطلاعیهٔ قدیمی پذیرش',
    content: 'این اطلاعیه بایگانی شده است.',
    badge_text: 'آرشیو',
    priority: 'low',
    display_order: 3,
    is_active: false,
    starts_at: null,
    ends_at: null,
    audience: 'admins',
    is_archived: true,
    created_at: iso(-60 * DAY),
    updated_at: iso(-20 * DAY),
  },
]

function isPublic(item, now = Date.now()) {
  if (!item.is_active || item.is_archived) return false
  if (item.starts_at && new Date(item.starts_at).getTime() > now) return false
  if (item.ends_at && new Date(item.ends_at).getTime() < now) return false
  return true
}

function json(route, status, body) {
  return route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  })
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

async function installMocks(page, options = {}) {
  const store = (options.announcements ?? baseAnnouncements).map((item) => ({ ...item }))
  const listStatus = options.listStatus ?? 200
  const activeStatus = options.activeStatus ?? 200
  const delay = options.delay ?? 0

  await page.addInitScript(
    (user) => localStorage.setItem('kntu_user', JSON.stringify(user)),
    current
  )
  await page.route('**/api/auth/me', (route) => json(route, 200, current))

  await page.route('**/api/announcements/active', async (route) => {
    if (delay) await sleep(delay)
    if (activeStatus !== 200) return json(route, activeStatus, { detail: 'active error' })
    return json(route, 200, store.filter((item) => isPublic(item)))
  })

  await page.route('**/api/admin/announcements**', async (route) => {
    if (delay) await sleep(delay)
    const request = route.request()
    const path = new URL(request.url()).pathname
    const method = request.method()

    if (method === 'GET' && path.endsWith('/api/admin/announcements')) {
      if (listStatus !== 200) return json(route, listStatus, { detail: 'list error' })
      return json(route, 200, [...store].sort((a, b) => a.display_order - b.display_order))
    }

    if (method === 'POST' && path.endsWith('/api/admin/announcements')) {
      const body = request.postDataJSON()
      const created = {
        id: Math.max(0, ...store.map((item) => item.id)) + 1,
        title: body.title,
        content: body.content,
        badge_text: body.badge_text || 'اطلاعیه',
        priority: body.priority || 'medium',
        display_order: body.display_order ?? 0,
        is_active: body.is_active ?? true,
        starts_at: body.starts_at ?? null,
        ends_at: body.ends_at ?? null,
        audience: body.audience || 'all',
        is_archived: body.is_archived ?? false,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      }
      store.push(created)
      return json(route, 200, created)
    }

    if (method === 'PATCH') {
      const id = Number(path.split('/').pop())
      const index = store.findIndex((item) => item.id === id)
      if (index < 0) return json(route, 404, { detail: 'اطلاعیه یافت نشد' })
      store[index] = {
        ...store[index],
        ...request.postDataJSON(),
        updated_at: new Date().toISOString(),
      }
      return json(route, 200, store[index])
    }

    if (method === 'DELETE') {
      const id = Number(path.split('/').pop())
      const index = store.findIndex((item) => item.id === id)
      if (index < 0) return json(route, 404, { detail: 'اطلاعیه یافت نشد' })
      store.splice(index, 1)
      return json(route, 200, { message: 'اطلاعیه حذف شد' })
    }

    return json(route, 404, { detail: 'not mocked' })
  })
}

function itemButton(page, id) {
  return page.getByTestId(`announcement-item-${id}`).locator('button[aria-pressed]')
}

async function openMenu(page, id, title) {
  await page
    .getByTestId(`announcement-item-${id}`)
    .getByRole('button', { name: `گزینه‌های «${title}»` })
    .click()
}

test.describe('Roadmap 2.5 — /admin/announcements', () => {
  test('master-detail selection and the live banner preview', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 })
    await installMocks(page)
    await page.goto('/admin/announcements')

    await expect(page.getByRole('heading', { level: 1 })).toHaveText('مدیریت اطلاعیه‌ها')
    await expect(page.getByTestId('announcements-preview-title')).toContainText(
      'شروع ثبت‌نام اینترنتی'
    )
    await expect(page.getByTestId('announcements-preview-note')).toContainText(
      'همین حالا در بنر'
    )

    await itemButton(page, 2).click()
    await expect(page.getByTestId('announcements-preview-title')).toContainText(
      'مهلت انتخاب واحد'
    )
    await expect(page.getByTestId('announcement-status-2')).toContainText('زمان‌بندی‌شده')
    await expect(page.getByTestId('announcements-preview-note')).toContainText(
      'هنوز زمان انتشار فرا نرسیده'
    )

    // Unsaved edits are mirrored into the preview while the modal is open.
    await openMenu(page, 2, 'مهلت انتخاب واحد نیمسال جاری')
    await page.getByRole('menuitem', { name: 'ویرایش' }).click()
    await page.getByTestId('announcement-form-title').fill('مهلت انتخاب واحد ترم جدید')
    await expect(page.getByTestId('announcements-preview-title')).toContainText(
      'مهلت انتخاب واحد ترم جدید'
    )
    await page.getByRole('button', { name: 'انصراف' }).click()

    // A brand-new unsaved draft also updates the preview.
    await page.getByRole('button', { name: 'اطلاعیهٔ جدید' }).click()
    await page.getByTestId('announcement-form-title').fill('پیش‌نویس اطلاعیهٔ آزمایشی')
    await page.getByTestId('announcement-form-content').fill('متن پیش‌نویس ذخیره‌نشده.')
    await expect(page.getByTestId('announcements-preview-title')).toContainText(
      'پیش‌نویس اطلاعیهٔ آزمایشی'
    )
    await expect(page.getByTestId('announcements-preview-content')).toContainText(
      'متن پیش‌نویس ذخیره‌نشده.'
    )
    await page.getByRole('button', { name: 'انصراف' }).click()
  })

  test('no horizontal overflow at 360/768/1024/1280/1440', async ({ page }) => {
    await installMocks(page)
    for (const width of [360, 768, 1024, 1280, 1440]) {
      await page.setViewportSize({ width, height: width <= 768 ? 900 : 800 })
      await page.goto('/admin/announcements')
      await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)
      await expect(page.getByTestId('announcement-item-1')).toBeVisible()
      await expect(page.getByTestId('announcements-preview')).toBeVisible()
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth
      )
      expect(overflow, `overflow at ${width}px`).toBeLessThanOrEqual(0)
    }
  })

  test('create/edit validates title/content/window and keeps audience', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 950 })
    await installMocks(page)
    await page.goto('/admin/announcements')

    await page.getByRole('button', { name: 'اطلاعیهٔ جدید' }).click()
    await page.getByRole('button', { name: 'ثبت اطلاعیه' }).click()
    await expect(page.getByTestId('announcement-form-title-error')).toContainText('عنوان')
    await expect(page.getByTestId('announcement-form-content-error')).toContainText('متن')

    await page.getByTestId('announcement-form-title').fill('اطلاعیهٔ آزمایشی زمان‌بندی')
    await page.getByRole('button', { name: 'ثبت اطلاعیه' }).click()
    await expect(page.getByTestId('announcement-form-content-error')).toContainText('متن')

    await page.getByTestId('announcement-form-content').fill('متن کافی برای ثبت اطلاعیه.')
    await page.getByTestId('announcement-form-starts').fill('2026-11-02T10:00')
    await page.getByTestId('announcement-form-ends').fill('2026-11-01T10:00')
    await page.getByRole('button', { name: 'ثبت اطلاعیه' }).click()
    await expect(page.getByTestId('announcement-form-ends-error')).toContainText(
      'بعد از زمان شروع'
    )

    await page.getByTestId('announcement-form-ends').fill('2026-11-03T10:00')
    await page.getByTestId('announcement-form-audience').selectOption('admins')
    await page.getByRole('button', { name: 'ثبت اطلاعیه' }).click()

    await expect(page.getByTestId('announcement-form')).toHaveCount(0)
    await expect(page.getByTestId('announcement-item-5')).toContainText('اطلاعیهٔ آزمایشی زمان‌بندی')
    await expect(page.getByTestId('announcement-item-5')).toContainText('مدیران')
    await expect(page.getByTestId('announcement-status-5')).toContainText('زمان‌بندی‌شده')
    await expect(page.getByTestId('announcements-preview-title')).toContainText(
      'اطلاعیهٔ آزمایشی زمان‌بندی'
    )

    await openMenu(page, 5, 'اطلاعیهٔ آزمایشی زمان‌بندی')
    await page.getByRole('menuitem', { name: 'ویرایش' }).click()
    await page.getByTestId('announcement-form-title').fill('اطلاعیهٔ ویرایش‌شده')
    await page.getByRole('button', { name: 'ذخیره تغییرات' }).click()
    await expect(page.getByTestId('announcement-item-5')).toContainText('اطلاعیهٔ ویرایش‌شده')
    await expect(page.getByTestId('announcements-preview-title')).toContainText(
      'اطلاعیهٔ ویرایش‌شده'
    )

    await openMenu(page, 5, 'اطلاعیهٔ ویرایش‌شده')
    await page.getByRole('menuitem', { name: 'حذف' }).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText('اطلاعیهٔ ویرایش‌شده')
    await dialog.getByRole('button', { name: 'حذف', exact: true }).click()
    await expect(page.getByTestId('announcement-item-5')).toHaveCount(0)
    await expect(page.getByText('اطلاعیه با موفقیت حذف شد.')).toBeVisible()
  })

  test('scheduling statuses are active/scheduled/expired/archive', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 })
    await installMocks(page)
    await page.goto('/admin/announcements')

    await expect(page.getByTestId('announcement-status-1')).toContainText('فعال')
    await expect(page.getByTestId('announcement-status-2')).toContainText('زمان‌بندی‌شده')
    await expect(page.getByTestId('announcement-status-3')).toContainText('منقضی')
    await expect(page.getByTestId('announcement-status-4')).toContainText('آرشیو')
    await expect(page.getByTestId('announcements-stat-active')).toHaveText('1')
    await expect(page.getByTestId('announcements-stat-scheduled')).toHaveText('1')
    await expect(page.getByTestId('announcements-stat-archived')).toHaveText('1')

    // Archiving an active item removes it from the public banner mock.
    await openMenu(page, 1, 'شروع ثبت‌نام اینترنتی ورودی‌های جدید')
    await page.getByRole('menuitem', { name: 'آرشیو', exact: true }).click()
    await expect(page.getByTestId('announcement-status-1')).toContainText('آرشیو')
    await expect(page.getByTestId('announcements-stat-active')).toHaveText('0')

    await openMenu(page, 1, 'شروع ثبت‌نام اینترنتی ورودی‌های جدید')
    await page.getByRole('menuitem', { name: 'بازگردانی از آرشیو' }).click()
    await expect(page.getByTestId('announcement-status-1')).toContainText('فعال')
    await expect(page.getByTestId('announcements-stat-active')).toHaveText('1')
  })

  test('duplicate creates an inactive draft and delete uses ConfirmDialog', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 })
    await installMocks(page)
    await page.goto('/admin/announcements')

    await openMenu(page, 1, 'شروع ثبت‌نام اینترنتی ورودی‌های جدید')
    await page.getByRole('menuitem', { name: 'تکثیر' }).click()
    await expect(page.getByTestId('announcement-item-5')).toContainText('(کپی)')
    await expect(page.getByTestId('announcement-status-5')).toContainText('غیرفعال')
    await expect(page.getByText('نسخهٔ کپی به‌صورت پیش‌نویس و غیرفعال ساخته شد.')).toBeVisible()

    await openMenu(page, 5, 'شروع ثبت‌نام اینترنتی ورودی‌های جدید (کپی)')
    await page.getByRole('menuitem', { name: 'حذف' }).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText('این عملیات قابل بازگشت نیست')
    await dialog.getByRole('button', { name: 'حذف', exact: true }).click()
    await expect(page.getByTestId('announcement-item-5')).toHaveCount(0)
  })

  test('empty, list-error, preview-error and loading states are independent', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 })

    await installMocks(page, { announcements: [] })
    await page.goto('/admin/announcements')
    await expect(page.getByTestId('announcements-empty')).toContainText('هنوز اطلاعیه‌ای ثبت نشده')
    await expect(page.getByTestId('announcements-preview-empty')).toContainText(
      'کارتی برای نمایش نیست'
    )

    await page.unroute('**/api/admin/announcements**')
    await page.unroute('**/api/announcements/active')
    await installMocks(page, { listStatus: 500, activeStatus: 200 })
    await page.goto('/admin/announcements')
    await expect(page.getByTestId('announcements-list-error')).toContainText(
      'فهرست اطلاعیه‌ها دریافت نشد'
    )
    await expect(page.getByTestId('announcements-stats-error')).toContainText(
      'آمار اطلاعیه‌ها دریافت نشد'
    )
    // The preview still works from the public endpoint when the admin list fails.
    await expect(page.getByTestId('announcements-preview-title')).toContainText(
      'شروع ثبت‌نام اینترنتی'
    )

    await page.unroute('**/api/admin/announcements**')
    await page.unroute('**/api/announcements/active')
    await installMocks(page, { listStatus: 500, activeStatus: 500 })
    await page.goto('/admin/announcements')
    await expect(page.getByTestId('announcements-preview-error')).toContainText(
      'پیش‌نمایش دریافت نشد'
    )

    await page.unroute('**/api/admin/announcements**')
    await page.unroute('**/api/announcements/active')
    await installMocks(page, { delay: 450 })
    await page.goto('/admin/announcements')
    await expect(page.getByTestId('announcements-list-loading')).toBeVisible()
    await expect(page.getByTestId('announcements-stats-loading')).toBeVisible()
    await expect(page.getByTestId('announcements-preview-loading')).toBeVisible()
    await expect(page.getByTestId('announcement-item-1')).toBeVisible({ timeout: 5000 })
  })
})
