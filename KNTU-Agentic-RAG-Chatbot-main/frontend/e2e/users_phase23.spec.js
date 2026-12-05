import { test, expect } from '@playwright/test'

// Roadmap 2.3 — /admin/users. The Python API is stubbed so this suite covers
// URL state, mobile cards, the details drawer, the create/edit drawer, bulk
// actions with partial failure and the independent empty/error states.
const current = {
  username: 'supervisor',
  name: 'مدیر سامانه',
  role: 'admin',
  admin_level: 'super',
  token: 'test-token',
}

const baseUsers = [
  {
    username: 'supervisor',
    name: 'مدیر سامانه',
    role: 'admin',
    admin_level: 'super',
    email: 'system.admin@kntu.ac.ir',
    id_code: 'STAFF-1000',
    faculty: 'ستاد مرکزی',
    active: true,
    joined: '1403-06-15',
    last_login_at: '2026-10-29T08:30:00Z',
    question_count: 3,
  },
  {
    username: 'admin',
    name: 'مسئول آموزش — دانشکده برق',
    role: 'admin',
    admin_level: 'faculty',
    email: 'education.ee@kntu.ac.ir',
    id_code: 'STAFF-1001',
    faculty: 'مهندسی برق',
    active: true,
    joined: '1403-07-01',
    last_login_at: '2026-10-28T12:00:00Z',
    question_count: 0,
  },
  {
    username: 'student',
    name: 'دانشجو نمونه',
    role: 'student',
    admin_level: null,
    email: 'student@email.kntu.ac.ir',
    id_code: '40012345',
    faculty: 'مهندسی کامپیوتر',
    active: true,
    joined: '1403-07-10',
    last_login_at: '2026-10-27T09:15:00Z',
    question_count: 18,
  },
  {
    username: 'sara',
    name: 'سارا محمدی',
    role: 'student',
    admin_level: null,
    email: 's.mohammadi@email.kntu.ac.ir',
    id_code: '40067890',
    faculty: 'مهندسی برق',
    active: true,
    joined: '1403-08-02',
    last_login_at: '2026-10-26T18:40:00Z',
    question_count: 7,
  },
  {
    username: 'ali',
    name: 'علی رضایی',
    role: 'student',
    admin_level: null,
    email: 'a.rezaei@email.kntu.ac.ir',
    id_code: '40054321',
    faculty: 'مهندسی کامپیوتر',
    active: false,
    joined: '1403-08-20',
    last_login_at: null,
    question_count: 2,
  },
  {
    username: 'maria',
    name: 'مریم احمدی',
    role: 'student',
    admin_level: null,
    email: 'maria@email.kntu.ac.ir',
    id_code: '40011111',
    faculty: 'مهندسی مکانیک',
    active: true,
    joined: '1403-09-01',
    last_login_at: '2026-10-25T08:00:00Z',
    question_count: 5,
  },
  {
    username: 'reza',
    name: 'رضا کریمی',
    role: 'student',
    admin_level: null,
    email: 'reza@email.kntu.ac.ir',
    id_code: '40022222',
    faculty: 'مهندسی کامپیوتر',
    active: true,
    joined: '1403-09-03',
    last_login_at: '2026-10-24T08:00:00Z',
    question_count: 4,
  },
  {
    username: 'narges',
    name: 'نرگس موسوی',
    role: 'student',
    admin_level: null,
    email: 'narges@email.kntu.ac.ir',
    id_code: '40033333',
    faculty: 'مهندسی عمران',
    active: true,
    joined: '1403-09-05',
    last_login_at: '2026-10-23T08:00:00Z',
    question_count: 1,
  },
  {
    username: 'hossein',
    name: 'حسین نوری',
    role: 'student',
    admin_level: null,
    email: 'hossein@email.kntu.ac.ir',
    id_code: '40044444',
    faculty: 'مهندسی صنایع',
    active: false,
    joined: '1403-09-07',
    last_login_at: null,
    question_count: 0,
  },
]

const activity = {
  username: 'ali',
  question_count: 2,
  last_login_at: null,
  joined: '1403-08-20',
  events: [
    {
      id: 'message-2',
      type: 'question',
      title: 'شرایط مرخصی تحصیلی چیست؟',
      detail: 'گفتگو با دستیار',
      ts: '2026-10-20T10:20:00Z',
    },
    {
      id: 'message-1',
      type: 'question',
      title: 'حداقل واحد فارغ‌التحصیلی چند است؟',
      detail: 'گفتگو با دستیار',
      ts: '2026-10-19T09:10:00Z',
    },
  ],
}

function json(route, status, body) {
  return route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  })
}

async function installMocks(page, options = {}) {
  const store = (options.users ?? baseUsers).map((user) => ({ ...user }))
  const listStatus = options.listStatus ?? 200
  const activityStatus = options.activityStatus ?? 200
  const failPatch = new Set(options.failPatch ?? [])

  await page.addInitScript(
    (user) => localStorage.setItem('kntu_user', JSON.stringify(user)),
    current
  )
  await page.route('**/api/auth/me', (route) => json(route, 200, current))

  await page.route('**/api/admin/users**', (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname
    const method = request.method()

    if (path.endsWith('/activity')) {
      if (activityStatus !== 200) return json(route, activityStatus, { detail: 'activity error' })
      const username = decodeURIComponent(path.split('/').slice(-2)[0])
      const profile = store.find((user) => user.username === username)
      return json(route, 200, {
        ...activity,
        username,
        question_count: profile?.question_count ?? activity.question_count,
        joined: profile?.joined ?? activity.joined,
        last_login_at: profile?.last_login_at ?? activity.last_login_at,
      })
    }

    if (path.endsWith('/password')) {
      return json(route, 200, { message: 'گذرواژه با موفقیت بازنشانی شد' })
    }

    if (method === 'GET' && path.endsWith('/api/admin/users')) {
      if (listStatus !== 200) return json(route, listStatus, { detail: 'error' })
      return json(route, 200, store)
    }

    if (method === 'POST' && path.endsWith('/api/admin/users')) {
      const body = request.postDataJSON()
      const created = {
        username: body.username,
        name: body.name,
        role: body.role,
        admin_level: body.admin_level,
        email: body.email,
        id_code: body.id_code,
        faculty: body.faculty,
        active: body.active ?? true,
        joined: '1404-01-01',
        last_login_at: null,
        question_count: 0,
      }
      store.unshift(created)
      return json(route, 201, created)
    }

    if (method === 'PATCH') {
      const username = decodeURIComponent(path.split('/').pop())
      if (failPatch.has(username)) return json(route, 403, { detail: 'تغییر این حساب مجاز نیست' })
      const body = request.postDataJSON()
      const index = store.findIndex((user) => user.username === username)
      if (index < 0) return json(route, 404, { detail: 'کاربر یافت نشد' })
      store[index] = { ...store[index], ...body }
      return json(route, 200, store[index])
    }

    if (method === 'DELETE') {
      const username = decodeURIComponent(path.split('/').pop())
      const index = store.findIndex((user) => user.username === username)
      if (index < 0) return json(route, 404, { detail: 'کاربر یافت نشد' })
      store.splice(index, 1)
      return json(route, 200, { message: 'کاربر حذف شد' })
    }

    return json(route, 404, { detail: 'not mocked' })
  })
}

test.describe('Roadmap 2.3 — /admin/users', () => {
  test('filters, search and page live in the URL and survive refresh/back', async ({ page }) => {
    await installMocks(page)
    await page.goto(
      '/admin/users?q=%D8%B3%D8%A7%D8%B1%D8%A7&role=student&faculty=%D9%85%D9%87%D9%86%D8%AF%D8%B3%DB%8C%20%D8%A8%D8%B1%D9%82&status=active&page=1'
    )

    await expect(page.getByTestId('users-search')).toHaveValue('سارا')
    await expect(page.getByTestId('users-filter-role')).toHaveValue('student')
    await expect(page.getByTestId('users-filter-faculty')).toHaveValue('مهندسی برق')
    await expect(page.getByTestId('users-filter-status')).toHaveValue('active')
    await expect(page.getByTestId('users-row-sara')).toBeVisible()
    await expect(page.getByTestId('users-row-ali')).toHaveCount(0)

    await page.reload()
    await expect(page.getByTestId('users-search')).toHaveValue('سارا')
    await expect(page.getByTestId('users-filter-role')).toHaveValue('student')
    await expect(page).toHaveURL(/faculty=/)
    await expect(page).toHaveURL(/status=active/)

    await page.getByTestId('users-filter-role').selectOption('admin')
    await expect(page).toHaveURL(/role=admin/)
    await page.goBack()
    await expect(page.getByTestId('users-filter-role')).toHaveValue('student')
  })

  test('no horizontal overflow at 360/768/1024/1280/1440', async ({ page }) => {
    await installMocks(page)
    for (const width of [360, 768, 1024, 1280, 1440]) {
      await page.setViewportSize({ width, height: width <= 768 ? 900 : 800 })
      await page.goto('/admin/users')
      await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)
      await expect(page.getByTestId('users-row-supervisor')).toBeVisible()
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth
      )
      expect(overflow, `overflow at ${width}px`).toBeLessThanOrEqual(0)
    }
  })

  test('mobile table becomes usable cards', async ({ page }) => {
    await installMocks(page)
    await page.setViewportSize({ width: 360, height: 780 })
    await page.goto('/admin/users')
    await expect(page.getByTestId('users-row-student')).toBeVisible()

    const theadDisplay = await page
      .locator('[data-testid="users-row-student"]')
      .locator('xpath=ancestor::table/thead')
      .evaluate((node) => getComputedStyle(node).display)
    expect(theadDisplay).toBe('none')
    await expect(page.locator('[data-testid="users-row-student"] td[data-label="دانشکده"]')).toBeVisible()
    await expect(page.locator('[data-testid="users-row-student"] td[data-label="پرسش"]')).toContainText('۱۸')

    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth
    )
    expect(overflow).toBeLessThanOrEqual(0)
  })

  test('details drawer shows profile facts and real activity', async ({ page }) => {
    await installMocks(page)
    await page.setViewportSize({ width: 1280, height: 800 })
    await page.goto('/admin/users')
    await page.getByTestId('users-row-ali').click()

    await expect(page.getByTestId('users-details-drawer')).toBeVisible()
    await expect(page.getByTestId('users-details-drawer')).toContainText('علی رضایی')
    await expect(page.getByTestId('users-details-drawer')).toContainText('مهندسی کامپیوتر')
    await expect(page.getByTestId('users-details-drawer')).toContainText('۱۴۰۳/۰۸/۲۰')
    await expect(page.getByTestId('users-activity')).toContainText('شرایط مرخصی تحصیلی چیست؟')
    await expect(page.getByTestId('users-activity')).toContainText('حداقل واحد فارغ‌التحصیلی چند است؟')
  })

  test('create and edit drawers use the faculty Select and validate input', async ({ page }) => {
    await installMocks(page)
    await page.setViewportSize({ width: 1280, height: 800 })
    await page.goto('/admin/users')

    await page.getByRole('button', { name: 'کاربر جدید' }).click()
    await expect(page.getByTestId('user-form')).toBeVisible()
    await page.getByTestId('user-form-submit').click()
    await expect(page.getByTestId('user-form')).toContainText('نام کاربری الزامی است.')

    await page.getByLabel('نام کاربری').fill('new_student')
    await page.getByLabel('نام و نام خانوادگی').fill('کاربر تازه')
    await page.getByLabel('گذرواژه اولیه').fill('newpass123')
    await page.getByTestId('user-form-faculty').selectOption('مهندسی کامپیوتر')
    await expect(page.getByTestId('user-form-faculty')).toHaveValue('مهندسی کامپیوتر')
    await page.getByTestId('user-form-submit').click()

    await expect(page.getByTestId('users-row-new_student')).toBeVisible()

    await page.getByTestId('users-row-new_student').click()
    await page.getByRole('button', { name: 'ویرایش', exact: true }).click()
    await expect(page.getByTestId('user-form')).toBeVisible()
    await expect(page.getByTestId('user-form-faculty')).toHaveValue('مهندسی کامپیوتر')
    await page.getByLabel('نام و نام خانوادگی').fill('کاربر ویرایش‌شده')
    await page.getByTestId('user-form-submit').click()
    await expect(page.getByTestId('users-row-new_student')).toContainText('کاربر ویرایش‌شده')
  })

  test('bulk deactivate confirms and reports partial failure per user', async ({ page }) => {
    await installMocks(page, { failPatch: ['sara'] })
    await page.setViewportSize({ width: 1280, height: 800 })
    await page.goto('/admin/users')

    await page.getByTestId('users-select-student').check()
    await page.getByTestId('users-select-sara').check()
    await expect(page.getByTestId('users-bulk-bar')).toContainText('۲')

    await page.getByTestId('users-bulk-deactivate').click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText('غیرفعال کردن گروهی کاربران')
    await dialog.getByRole('button', { name: 'غیرفعال کردن', exact: true }).click()

    await expect(page.getByTestId('users-bulk-result')).toBeVisible()
    await expect(page.getByTestId('users-bulk-result-item-student')).toContainText('غیرفعال شد')
    await expect(page.getByTestId('users-bulk-result-item-sara')).toContainText('ناموفق')
  })

  test('empty and error states keep the page understandable', async ({ page }) => {
    await installMocks(page, { users: [] })
    await page.goto('/admin/users')
    await expect(page.getByTestId('users-empty')).toContainText('هنوز کاربری ثبت نشده')

    await page.unroute('**/api/admin/users**')
    await installMocks(page, { listStatus: 500 })
    await page.goto('/admin/users')
    await expect(page.getByTestId('users-error')).toContainText('فهرست کاربران دریافت نشد')
    await expect(page.getByTestId('users-stats-error')).toContainText('آمار کاربران دریافت نشد')
  })
})
