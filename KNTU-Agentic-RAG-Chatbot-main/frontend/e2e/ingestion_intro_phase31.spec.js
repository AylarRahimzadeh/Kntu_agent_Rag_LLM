import { test, expect } from '@playwright/test'

// Roadmap 3.1 — /officer/ingest intro page. Only /api/auth/me and
// /api/ingestion/jobs are stubbed; every number and timeline state on the page
// is derived from the job list in the browser.
const current = {
  username: 'supervisor',
  name: 'مدیر سامانه',
  role: 'admin',
  admin_level: 'super',
  token: 'test-token',
}

const jobs = [
  {
    id: 11,
    original_filename: 'regulation-1404.pdf',
    status: 'INDEXED',
    created_at: '2026-10-20T08:00:00',
    metadata: { regulation_title: 'آیین‌نامه آموزشی ۱۴۰۴', regulation_year: 1404 },
  },
  {
    id: 12,
    original_filename: 'research-rules.pdf',
    status: 'FAILED',
    created_at: '2026-10-22T09:00:00',
    metadata: { regulation_title: 'آیین‌نامه پژوهشی' },
  },
  {
    id: 13,
    original_filename: 'student-rules.pdf',
    status: 'INDEXED',
    created_at: '2026-10-24T10:00:00',
    metadata: { regulation_title: 'آیین‌نامه دانشجویی', regulation_year: 1403 },
  },
  {
    id: 14,
    original_filename: 'exam-rules.pdf',
    status: 'CREATED',
    created_at: '2026-10-25T11:00:00',
    metadata: {},
  },
  {
    id: 15,
    original_filename: 'faculty-review.pdf',
    status: 'REVIEWING',
    created_at: '2026-10-26T12:00:00',
    metadata: { regulation_title: 'آیین‌نامه هیئت علمی', regulation_year: 1405 },
  },
]

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

function json(route, status, body) {
  return route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  })
}

async function installMocks(page, options = {}) {
  const state = {
    jobs: options.jobs ? options.jobs.map((job) => ({ ...job })) : jobs.map((job) => ({ ...job })),
    fail: Boolean(options.fail),
    delay: options.delay ?? 0,
    calls: 0,
  }

  await page.addInitScript(
    (user) => localStorage.setItem('kntu_user', JSON.stringify(user)),
    current,
  )
  await page.route('**/api/auth/me', (route) => json(route, 200, current))
  await page.route('**/api/ingestion/jobs', async (route) => {
    state.calls += 1
    if (state.delay) await sleep(state.delay)
    if (state.fail) return json(route, 500, { detail: 'jobs unavailable' })
    return json(route, 200, state.jobs)
  })

  return state
}

async function open(page) {
  await page.goto('/officer/ingest', { waitUntil: 'networkidle' })
}

test.describe('ingestion intro (3.1)', () => {
  test('timeline and stats are derived from real job statuses', async ({ page }) => {
    await installMocks(page)
    await open(page)

    await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('بارگذاری آیین‌نامه')

    await expect(page.getByTestId('timeline-step-1')).toHaveAttribute('data-state', 'done')
    await expect(page.getByTestId('timeline-step-2')).toHaveAttribute('data-state', 'current')
    await expect(page.getByTestId('timeline-step-3')).toHaveAttribute('data-state', 'pending')

    // Latest created_at is 2026-10-26 (Jalali year 1405).
    await expect(page.getByTestId('stat-last-upload')).toContainText('۱۴۰۵')
    // INDEXED 2 / (INDEXED 2 + FAILED 1) = 67%.
    await expect(page.getByTestId('stat-success-rate')).toHaveText('۶۷٪')
    // REVIEWING + CREATED.
    await expect(page.getByTestId('stat-pending')).toHaveText('۲')

    await expect(page.getByTestId('job-row')).toHaveCount(5)
    await expect(page.getByTestId('job-row').first()).toContainText('آیین‌نامه هیئت علمی')
    await expect(page.getByTestId('job-row').first()).toContainText('در حال بازبینی')
  })

  test('search/status filters live in the URL and survive refresh and back', async ({ page }) => {
    await installMocks(page)
    await open(page)

    await page.getByTestId('jobs-filter-status').selectOption('FAILED')
    await expect(page).toHaveURL(/status=FAILED/)
    await expect(page.getByTestId('job-row')).toHaveCount(1)
    await expect(page.getByTestId('job-row')).toContainText('research-rules.pdf')

    await page.reload({ waitUntil: 'networkidle' })
    await expect(page.getByTestId('jobs-filter-status')).toHaveValue('FAILED')
    await expect(page.getByTestId('job-row')).toHaveCount(1)

    await page.goBack()
    await expect(page).not.toHaveURL(/status=FAILED/)
    await expect(page.getByTestId('job-row')).toHaveCount(5)

    await page.getByTestId('jobs-search').fill('دانشجویی')
    await expect(page).toHaveURL(/q=/)
    await expect(page.getByTestId('job-row')).toHaveCount(1)
    await expect(page.getByTestId('job-row')).toContainText('student-rules.pdf')

    await page.reload({ waitUntil: 'networkidle' })
    await expect(page.getByTestId('jobs-search')).toHaveValue('دانشجویی')
    await expect(page.getByTestId('job-row')).toHaveCount(1)
  })

  test('desktop table and mobile cards both expose the continue link', async ({ page }) => {
    await installMocks(page)
    await page.setViewportSize({ width: 1280, height: 800 })
    await open(page)

    const continueLink = page.getByTestId('job-continue-15')
    await expect(continueLink).toBeVisible()
    await expect(continueLink).toHaveAttribute('href', /\/officer\/ingest\/wizard\?job_id=15/)

    await page.setViewportSize({ width: 360, height: 780 })
    await expect(page.getByTestId('job-row').first()).toBeVisible()
    await expect(page.getByTestId('job-continue-15')).toBeVisible()
    await expect(page.getByTestId('jobs-table')).toBeVisible()
  })

  test('empty list and empty filter result use different states', async ({ page }) => {
    await installMocks(page, { jobs: [] })
    await open(page)

    await expect(page.getByTestId('jobs-empty')).toBeVisible()
    await expect(page.getByTestId('jobs-filter-empty')).toHaveCount(0)
    await expect(page.getByTestId('timeline-step-1')).toHaveAttribute('data-state', 'current')
    await expect(page.getByTestId('stat-last-upload')).toHaveText('—')
    await expect(page.getByTestId('stat-success-rate')).toHaveText('—')
    await expect(page.getByTestId('stat-pending')).toHaveText('۰')

    await page.unroute('**/api/ingestion/jobs')
    const state = await installMocks(page)
    await page.reload({ waitUntil: 'networkidle' })
    expect(state.jobs).toHaveLength(5)

    await page.getByTestId('jobs-search').fill('چیزی که وجود ندارد')
    await expect(page.getByTestId('jobs-filter-empty')).toBeVisible()
    await expect(page.getByTestId('jobs-empty')).toHaveCount(0)

    await page.getByTestId('jobs-clear-filters-empty').click()
    await expect(page.getByTestId('job-row')).toHaveCount(5)
    await expect(page).not.toHaveURL(/q=/)
  })

  test('job list has its own error state with retry and stats fall back to dashes', async ({
    page,
  }) => {
    const state = await installMocks(page, { fail: true })
    await open(page)

    await expect(page.getByTestId('jobs-error')).toBeVisible()
    await expect(page.getByTestId('stat-last-upload')).toHaveText('—')
    await expect(page.getByTestId('stat-success-rate')).toHaveText('—')
    await expect(page.getByTestId('stat-pending')).toHaveText('—')
    // The rest of the page is not blanked.
    await expect(page.getByTestId('ingestion-timeline')).toBeVisible()
    await expect(page.getByTestId('ingestion-checklist')).toBeVisible()

    state.fail = false
    await page.getByTestId('jobs-error-retry').click()
    await expect(page.getByTestId('job-row')).toHaveCount(5)
    await expect(page.getByTestId('jobs-error')).toHaveCount(0)
  })

  test('loading keeps the page visible and then renders the table', async ({ page }) => {
    await installMocks(page, { delay: 1200 })
    await page.goto('/officer/ingest', { waitUntil: 'domcontentloaded' })

    await expect(page.getByTestId('jobs-loading')).toBeVisible()
    await expect(page.getByTestId('ingestion-checklist')).toBeVisible()
    await expect(page.getByTestId('job-row')).toHaveCount(5, { timeout: 5000 })
  })

  test('primary CTA opens the untouched ingestion wizard', async ({ page }) => {
    await installMocks(page)
    await open(page)

    await page.getByTestId('ingest-start-cta').click()
    await expect(page).toHaveURL(/\/officer\/ingest\/wizard$/)
  })

  test('no horizontal overflow at 360/768/1024/1280/1440', async ({ page }) => {
    await installMocks(page)
    for (const width of [360, 768, 1024, 1280, 1440]) {
      await page.setViewportSize({ width, height: 900 })
      await open(page)
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      )
      expect(overflow, `overflow at ${width}px`).toBeLessThanOrEqual(1)
    }
  })
})
