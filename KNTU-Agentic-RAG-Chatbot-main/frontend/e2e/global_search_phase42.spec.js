import { test, expect } from '@playwright/test'

// Roadmap 4.2 — admin global entity search inside the 4.1 Command Palette.
// No backend is required: every list endpoint is stubbed with real-shaped data
// so this suite covers grouping, limits, debounce/abort/stale-safety, states,
// keyboard + mouse navigation and the unchanged student palette.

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

const NOW = Date.now()
const iso = (offset) => new Date(NOW + offset).toISOString()
const DAY = 24 * 60 * 60 * 1000

const baseDocuments = Array.from({ length: 7 }, (_, index) => ({
  id: 11 + index,
  filename: `uuid-${11 + index}.md`,
  original_name: `آزمون آیین‌نامه ${index + 1}.md`,
  file_type: index % 2 === 0 ? 'markdown' : 'pdf',
  uploaded_at: '2026-09-01T10:00:00Z',
  uploaded_by: 'supervisor',
  status: 'indexed',
  size_bytes: 12000,
  regulation_title: `آزمون آیین‌نامه ${index + 1}`,
  regulation_year: 1402 - index,
  approval_date: '1402/05/10',
  issued_by: 'شورای آموزشی',
  is_current: index === 0,
  metadata_confirmed: true,
  metadata_complete: true,
  remote_doc_id: `remote-${11 + index}`,
})).concat([
  {
    id: 30,
    filename: 'other.md',
    original_name: 'دستورالعمل متفاوت.md',
    file_type: 'markdown',
    uploaded_at: '2026-08-01T10:00:00Z',
    uploaded_by: 'supervisor',
    status: 'indexed',
    size_bytes: 1000,
    regulation_title: 'دستورالعمل متفاوت',
    regulation_year: 1401,
    approval_date: null,
    issued_by: null,
    is_current: false,
    metadata_confirmed: true,
    metadata_complete: true,
    remote_doc_id: null,
  },
])

const baseUsers = Array.from({ length: 6 }, (_, index) => ({
  username: `azmoon${index + 1}`,
  name: `آزمون کاربر ${index + 1}`,
  role: 'student',
  admin_level: null,
  email: `azmoon${index + 1}@email.kntu.ac.ir`,
  id_code: `4001234${index}`,
  faculty: index % 2 === 0 ? 'مهندسی کامپیوتر' : 'مهندسی برق',
  active: true,
  joined: '1403-07-10',
  last_login_at: '2026-10-27T09:15:00Z',
  question_count: 3,
})).concat([
  {
    username: 'azade',
    name: 'آزاده تست',
    role: 'student',
    admin_level: null,
    email: 'azade@email.kntu.ac.ir',
    id_code: '40099999',
    faculty: 'مهندسی کامپیوتر',
    active: true,
    joined: '1403-07-10',
    last_login_at: null,
    question_count: 0,
  },
  {
    username: 'ali',
    name: 'علی رضایی',
    role: 'student',
    admin_level: null,
    email: 'ali@email.kntu.ac.ir',
    id_code: '40088888',
    faculty: 'مهندسی برق',
    active: true,
    joined: '1403-07-10',
    last_login_at: null,
    question_count: 0,
  },
])

const basePrompts = Array.from({ length: 6 }, (_, index) => ({
  id: 101 + index,
  prompt_text: `آزمون پرسش متداول ${index + 1} چیست؟`,
  category: index % 2 === 0 ? 'آیین‌نامه آموزشی' : 'ثبت‌نام و انتخاب واحد',
  display_order: index,
  is_active: true,
  created_at: iso(-10 * DAY),
  updated_at: iso(-DAY),
})).concat([
  {
    id: 120,
    prompt_text: 'شرایط مرخصی تحصیلی چیست؟',
    category: 'آیین‌نامه آموزشی',
    display_order: 10,
    is_active: true,
    created_at: iso(-10 * DAY),
    updated_at: iso(-DAY),
  },
])

const baseAnnouncements = Array.from({ length: 6 }, (_, index) => ({
  id: 201 + index,
  title: `آزمون اطلاعیه ${index + 1}`,
  content: `متن آزمون اطلاعیه ${index + 1}`,
  badge_text: 'آزمون',
  priority: 'medium',
  display_order: index,
  is_active: true,
  starts_at: iso(-2 * DAY),
  ends_at: iso(5 * DAY),
  audience: 'all',
  is_archived: false,
  created_at: iso(-3 * DAY),
  updated_at: iso(-DAY),
})).concat([
  {
    id: 220,
    title: 'اطلاعیه متفاوت',
    content: 'متن دیگر',
    badge_text: 'عمومی',
    priority: 'low',
    display_order: 10,
    is_active: true,
    starts_at: iso(-1 * DAY),
    ends_at: iso(2 * DAY),
    audience: 'all',
    is_archived: false,
    created_at: iso(-3 * DAY),
    updated_at: iso(-DAY),
  },
])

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

function matches(value, query) {
  const tokens = String(query ?? '')
    .replace(/[\u064A\u0649]/g, 'ی')
    .replace(/\u0643/g, 'ک')
    .replace(/[\u200C\u200D\u200E\u200F\uFEFF]/g, '')
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean)
  const haystack = String(value ?? '').toLowerCase()
  return tokens.every((token) => haystack.includes(token))
}

async function installMocks(page, user, options = {}) {
  const counters = { documents: 0, users: 0, prompts: 0, announcements: 0 }
  const delay = options.delay ?? {}
  const fail = options.fail ?? {}
  const userDelay = options.userDelay

  await page.addInitScript(
    (payload) => {
      localStorage.setItem('kntu_user', JSON.stringify(payload.user))
      localStorage.setItem('kntu_theme', 'light')
    },
    { user }
  )

  // Broad fallback first; specific routes registered later win in Playwright.
  await page.route('**/api/**', (route) => json(route, 200, {}))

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

  await page.route('**/api/documents/**', async (route) => {
    const url = new URL(route.request().url())
    const path = url.pathname
    if (path.endsWith('/documents/stats')) {
      return json(route, 200, {
        total: baseDocuments.length,
        indexed: baseDocuments.length,
        pending: 0,
        error: 0,
        current: 1,
        metadata_complete: baseDocuments.length,
        years: [1402, 1401],
        types: ['markdown', 'pdf'],
      })
    }
    if (path.endsWith('/documents/reindex-status')) {
      return json(route, 200, { pending_reindex: false, document_count: baseDocuments.length })
    }
    if (path.endsWith('/documents/ids')) {
      return json(route, 200, baseDocuments.map((doc) => doc.id))
    }
    if (path.endsWith('/documents/')) {
      counters.documents += 1
      if (delay.documents) await sleep(delay.documents)
      if (fail.documents) return json(route, fail.documents, { detail: 'documents error' })
      const search = url.searchParams.get('search') || ''
      const items = search
        ? baseDocuments.filter(
            (doc) =>
              matches(doc.original_name, search) || matches(doc.regulation_title, search)
          )
        : baseDocuments
      return json(route, 200, {
        items,
        total: items.length,
        page: 1,
        pages: 1,
      })
    }
    return json(route, 200, {})
  })

  await page.route('**/api/admin/users**', async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    if (request.method() !== 'GET' || !path.endsWith('/admin/users')) {
      return json(route, 200, {})
    }
    counters.users += 1
    const wait = userDelay ? userDelay(counters.users) : delay.users
    if (wait) await sleep(wait)
    if (fail.users) return json(route, fail.users, { detail: 'users error' })
    return json(route, 200, baseUsers)
  })

  await page.route('**/api/admin/prompts**', async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    if (request.method() !== 'GET' || !path.endsWith('/admin/prompts')) {
      return json(route, 200, {})
    }
    counters.prompts += 1
    if (delay.prompts) await sleep(delay.prompts)
    if (fail.prompts) return json(route, fail.prompts, { detail: 'prompts error' })
    return json(route, 200, basePrompts)
  })

  await page.route('**/api/admin/announcements**', async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    if (request.method() !== 'GET' || !path.endsWith('/admin/announcements')) {
      return json(route, 200, {})
    }
    counters.announcements += 1
    if (delay.announcements) await sleep(delay.announcements)
    if (fail.announcements) {
      return json(route, fail.announcements, { detail: 'announcements error' })
    }
    return json(route, 200, baseAnnouncements)
  })

  await page.route('**/api/announcements/active', (route) => json(route, 200, []))

  return counters
}

async function gotoPage(page, path) {
  await page.goto(path)
  await expect(page.locator('h1').first()).toBeVisible()
}

async function openPalette(page) {
  await page.keyboard.press('Control+k')
  await expect(page.getByTestId('command-palette')).toBeVisible()
  return page.getByRole('combobox', { name: 'جستجوی دستورها' })
}

async function waitForResults(page) {
  await expect(page.getByTestId('global-search-loading')).toHaveCount(0)
  await expect(page.locator('[data-testid^="global-search-item-"]').first()).toBeVisible()
}

test.describe('global entity search', () => {
  test('admin gets four grouped entity sections with 5-per-group and 20 total', async ({
    page,
  }) => {
    await installMocks(page, admin)
    await gotoPage(page, '/admin/profile')
    const input = await openPalette(page)

    await input.fill('آزمون')
    await waitForResults(page)

    const listbox = page.getByRole('listbox', { name: 'دستورها' })
    await expect(listbox.getByRole('option')).toHaveCount(20)

    for (const label of ['اسناد', 'کاربران', 'پرسش‌های متداول', 'اطلاعیه‌ها']) {
      const group = listbox.getByRole('group', { name: label })
      await expect(group).toBeVisible()
      await expect(group.getByRole('option')).toHaveCount(5)
    }

    await expect(page.getByTestId('global-search-item-document-11')).toBeVisible()
    await expect(page.getByTestId('global-search-item-document-16')).toHaveCount(0)
    await expect(page.getByTestId('global-search-item-user-azmoon1')).toBeVisible()
    await expect(page.getByTestId('global-search-item-user-azmoon6')).toHaveCount(0)
    await expect(page.getByTestId('global-search-item-faq-101')).toBeVisible()
    await expect(page.getByTestId('global-search-item-faq-106')).toHaveCount(0)
    await expect(page.getByTestId('global-search-item-announcement-201')).toBeVisible()
    await expect(page.getByTestId('global-search-item-announcement-206')).toHaveCount(0)
  })

  test('debounce sends one request per endpoint for fast typing', async ({ page }) => {
    const counters = await installMocks(page, admin)
    await gotoPage(page, '/admin/profile')
    const input = await openPalette(page)

    await input.pressSequentially('آزمون', { delay: 20 })
    await waitForResults(page)
    await page.waitForTimeout(150)

    expect(counters.documents).toBe(1)
    expect(counters.users).toBe(1)
    expect(counters.prompts).toBe(1)
    expect(counters.announcements).toBe(1)
  })

  test('a stale response cannot overwrite a newer query', async ({ page }) => {
    await installMocks(page, admin, {
      userDelay: (index) => (index === 1 ? 900 : 30),
      delay: { documents: 40, prompts: 40, announcements: 40 },
    })
    await gotoPage(page, '/admin/profile')
    const input = await openPalette(page)

    await input.fill('آز')
    await page.waitForTimeout(380)
    await input.fill('آزمون')
    await waitForResults(page)
    await page.waitForTimeout(1000)

    await expect(page.getByTestId('global-search-item-user-azmoon1')).toBeVisible()
    await expect(page.getByTestId('global-search-item-user-azade')).toHaveCount(0)
  })

  test('Arrow/Home/End/Enter move across commands and entity results', async ({ page }) => {
    await installMocks(page, admin)
    await gotoPage(page, '/admin/profile')
    const input = await openPalette(page)

    await input.fill('آزمون')
    await waitForResults(page)

    const options = page.getByRole('listbox', { name: 'دستورها' }).getByRole('option')
    const firstId = await options.first().getAttribute('id')
    const lastId = await options.last().getAttribute('id')

    await expect(input).toHaveAttribute('aria-activedescendant', firstId)
    await page.keyboard.press('ArrowUp')
    await expect(input).toHaveAttribute('aria-activedescendant', lastId)
    await page.keyboard.press('ArrowDown')
    await expect(input).toHaveAttribute('aria-activedescendant', firstId)

    await page.keyboard.press('End')
    await expect(input).toHaveAttribute('aria-activedescendant', lastId)
    await page.keyboard.press('Home')
    await expect(input).toHaveAttribute('aria-activedescendant', firstId)

    await page.keyboard.press('Enter')
    await expect(page.getByTestId('command-palette')).toHaveCount(0)
    await expect(page).toHaveURL(/\/admin\/documents\?/)
    expect(new URL(page.url()).searchParams.get('search')).toBe('آزمون آیین‌نامه 1.md')
  })

  test('mouse click navigates users, FAQs and announcements', async ({ page }) => {
    await installMocks(page, admin)
    await gotoPage(page, '/admin/profile')
    let input = await openPalette(page)

    await input.fill('آزمون')
    await waitForResults(page)
    await page.getByTestId('global-search-item-user-azmoon1').click()
    await expect(page).toHaveURL(/\/admin\/users\?/)
    expect(new URL(page.url()).searchParams.get('q')).toBe('azmoon1')

    await gotoPage(page, '/admin/profile')
    input = await openPalette(page)
    await input.fill('آزمون')
    await waitForResults(page)
    await page.getByTestId('global-search-item-faq-101').click()
    await expect(page).toHaveURL(/\/admin\/prompts\?/)
    expect(new URL(page.url()).searchParams.get('q')).toBe(
      'آزمون پرسش متداول 1 چیست؟'
    )

    await gotoPage(page, '/admin/profile')
    input = await openPalette(page)
    await input.fill('آزمون')
    await waitForResults(page)
    await page.getByTestId('global-search-item-announcement-201').click()
    await expect(page).toHaveURL(/\/admin\/announcements$/)
  })

  test('loading keeps the previous result list and empty is independent', async ({ page }) => {
    await installMocks(page, admin, {
      delay: { documents: 650, users: 650, prompts: 650, announcements: 650 },
    })
    await gotoPage(page, '/admin/profile')
    const input = await openPalette(page)

    await input.fill('آزمون')
    await expect(page.getByTestId('global-search-loading')).toBeVisible()
    await expect(page.getByTestId('global-search-loading')).toHaveAttribute('role', 'status')

    await page.waitForTimeout(800)
    await expect(page.getByTestId('global-search-item-document-11')).toBeVisible()
    await expect(page.getByTestId('global-search-loading')).toHaveCount(0)

    // A new query keeps the old rows until the new answer arrives.
    await input.fill('آزمون آیین')
    await expect(page.getByTestId('global-search-item-document-11')).toBeVisible()
    await page.waitForTimeout(900)

    await input.fill('هیچ-نتیجه-ای-نیست')
    await page.waitForTimeout(800)
    await expect(page.getByTestId('command-empty')).toBeVisible()
    await expect(page.getByTestId('global-search-loading')).toHaveCount(0)
  })

  test('a failing endpoint shows an inline error without breaking local commands', async ({
    page,
  }) => {
    await installMocks(page, admin, { fail: { users: 500 } })
    await gotoPage(page, '/admin/profile')
    const input = await openPalette(page)

    await input.fill('آزمون')
    await waitForResults(page)
    await expect(page.getByTestId('global-search-error')).toBeVisible()
    await expect(page.getByTestId('global-search-item-document-11')).toBeVisible()
    await expect(page.getByTestId('global-search-item-user-azmoon1')).toHaveCount(0)

    await input.fill('کاربران')
    await expect(page.getByTestId('command-item-nav-admin-users')).toBeVisible()
    await page.waitForTimeout(450)
    await expect(page.getByTestId('command-item-nav-admin-users')).toBeVisible()
  })

  test('student palette stays 4.1: zero entity requests and zero entity groups', async ({
    page,
  }) => {
    const counters = await installMocks(page, student)
    await gotoPage(page, '/profile')
    const input = await openPalette(page)

    await input.fill('آزمون')
    await page.waitForTimeout(700)

    expect(counters.documents).toBe(0)
    expect(counters.users).toBe(0)
    expect(counters.prompts).toBe(0)
    expect(counters.announcements).toBe(0)
    await expect(page.getByTestId('global-search-loading')).toHaveCount(0)
    await expect(page.locator('[data-testid^="global-search-item-"]')).toHaveCount(0)
    await expect(page.getByTestId('command-empty')).toBeVisible()

    await input.fill('')
    await expect(page.getByTestId('command-item-action-new-chat')).toBeVisible()
    await expect(page.getByTestId('command-item-action-profile')).toBeVisible()
  })

  test('clearing the query removes entity results and aborts the request', async ({ page }) => {
    const failures = []
    page.on('requestfailed', (request) => failures.push(request.url()))

    await installMocks(page, admin, { delay: { documents: 1200 } })
    await gotoPage(page, '/admin/profile')
    const input = await openPalette(page)

    await input.fill('آزمون')
    await page.waitForTimeout(420)
    await input.fill('')

    await expect(page.locator('[data-testid^="global-search-item-"]')).toHaveCount(0)
    await expect(page.getByTestId('global-search-loading')).toHaveCount(0)
    await expect
      .poll(() => failures.some((url) => url.includes('/api/documents/')), {
        timeout: 2500,
      })
      .toBe(true)

    await page.waitForTimeout(1000)
    await expect(page.locator('[data-testid^="global-search-item-"]')).toHaveCount(0)
  })

  test('Escape cancels in-flight requests without console errors', async ({ page }) => {
    const failures = []
    const consoleErrors = []
    page.on('requestfailed', (request) => failures.push(request.url()))
    page.on('console', (message) => {
      if (message.type() === 'error') consoleErrors.push(message.text())
    })

    await installMocks(page, admin, {
      delay: { documents: 1500, users: 1500, prompts: 1500, announcements: 1500 },
    })
    await gotoPage(page, '/admin/profile')
    const input = await openPalette(page)

    await input.fill('آزمون')
    await page.waitForTimeout(420)
    await page.keyboard.press('Escape')
    await expect(page.getByTestId('command-palette')).toHaveCount(0)

    await expect
      .poll(() => failures.filter((url) => url.includes('/api/')).length, {
        timeout: 2500,
      })
      .toBeGreaterThanOrEqual(4)
    expect(consoleErrors).toEqual([])
  })

  test('Ctrl+K from an input and on top of another modal keep the 4.1 rules', async ({
    page,
  }) => {
    await installMocks(page, admin)
    await gotoPage(page, '/admin/documents')

    const search = page.getByTestId('documents-search')
    await search.click()
    await search.type('abc', { delay: 20 })
    await expect(search).toHaveValue('abc')

    await page.keyboard.press('Control+k')
    await expect(page.getByTestId('command-palette')).toBeVisible()
    await expect(page.getByRole('combobox', { name: 'جستجوی دستورها' })).toBeFocused()
    await page.keyboard.press('Escape')

    await page.goto('/admin/documents?upload=1')
    await expect(page.getByTestId('document-upload-modal')).toBeVisible()
    await page.keyboard.press('Control+k')
    await expect(page.getByTestId('command-palette')).toHaveCount(0)
    await expect(page.getByRole('dialog')).toHaveCount(1)
  })

  test('search results never cause horizontal overflow', async ({ page }) => {
    await installMocks(page, admin)
    await gotoPage(page, '/admin/profile')
    const input = await openPalette(page)

    await input.fill('آزمون')
    await waitForResults(page)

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
