import { test, expect } from '@playwright/test'

// Roadmap 2.1 — /admin/documents. The backend is stubbed so this suite tests
// URL state, mobile cards, the details drawer, bulk actions and the two upload
// entry points without needing the Python server.
const admin = {
  username: 'admin',
  name: 'کارشناس آموزش',
  role: 'admin',
  admin_level: 'faculty',
  token: 'test-token',
}

const items = [
  {
    id: 1,
    filename: 'uuid-1.md',
    original_name: 'آیین‌نامهٔ نمونه یک.md',
    file_type: 'markdown',
    uploaded_at: '2026-09-01T10:00:00Z',
    uploaded_by: 'admin',
    status: 'indexed',
    size_bytes: 12000,
    regulation_title: 'آیین‌نامهٔ آموزشی نمونه',
    regulation_year: 1402,
    approval_date: '1402/05/10',
    issued_by: 'شورای آموزشی',
    is_current: true,
    metadata_confirmed: true,
    metadata_complete: true,
    remote_doc_id: 'remote-1',
  },
  {
    id: 2,
    filename: 'uuid-2.pdf',
    original_name: 'دستورالعمل نمونه دو.pdf',
    file_type: 'pdf',
    uploaded_at: '2026-08-20T10:00:00Z',
    uploaded_by: 'admin',
    status: 'error',
    size_bytes: 82000,
    regulation_title: null,
    regulation_year: 1401,
    approval_date: null,
    issued_by: null,
    is_current: false,
    metadata_confirmed: false,
    metadata_complete: false,
    remote_doc_id: null,
  },
]

const detail = {
  document: items[0],
  preview: '# فصل اول\nمتن پیش‌نمایش سند برای آزمون جزئیات.',
  preview_kind: 'markdown',
  content_chars: 900,
  content_chunks: 2,
  chunks: [
    { id: 'chunk-1', index: 1, heading: 'فصل اول', preview: 'متن تکهٔ اول', chars: 400 },
    { id: 'chunk-2', index: 2, heading: 'ماده ۱', preview: 'متن تکهٔ دوم', chars: 500 },
  ],
  index_history: [
    {
      id: 1,
      action: 'upload',
      status: 'indexed',
      detail: 'بارگذاری مستقیم فایل',
      actor: 'admin',
      created_at: '2026-09-01T10:00:00Z',
      synthetic: false,
    },
    {
      id: 2,
      action: 'reindex',
      status: 'indexed',
      detail: 'بازسازی کامل ایندکس',
      actor: 'admin',
      created_at: '2026-09-02T10:00:00Z',
      synthetic: false,
    },
  ],
  notes: [],
}

function json(route, status, body) {
  return route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  })
}

async function installMocks(page, overrides = {}) {
  const docs = overrides.items ?? items
  const listStatus = overrides.listStatus ?? 200
  const statsStatus = overrides.statsStatus ?? 200

  await page.addInitScript(
    (user) => localStorage.setItem('kntu_user', JSON.stringify(user)),
    admin
  )
  await page.route('**/api/auth/me', (route) => json(route, 200, admin))

  await page.route('**/api/documents/**', (route) => {
    const url = new URL(route.request().url())
    const path = url.pathname
    if (path.endsWith('/api/documents/stats')) {
      if (statsStatus !== 200) return json(route, statsStatus, { detail: 'error' })
      return json(route, 200, {
        total: docs.length,
        indexed: docs.filter((doc) => doc.status === 'indexed').length,
        pending: docs.filter((doc) => doc.status === 'pending').length,
        error: docs.filter((doc) => doc.status === 'error').length,
        current: docs.filter((doc) => doc.is_current).length,
        metadata_complete: docs.filter((doc) => doc.metadata_complete).length,
        years: [...new Set(docs.map((doc) => doc.regulation_year).filter(Boolean))],
        types: [...new Set(docs.map((doc) => doc.file_type))],
      })
    }
    if (path.endsWith('/api/documents/reindex-status')) {
      return json(route, 200, { pending_reindex: false, document_count: docs.length })
    }
    if (path.endsWith('/api/documents/ids')) {
      return json(
        route,
        200,
        docs.map((doc) => doc.id)
      )
    }
    if (/\/api\/documents\/\d+\/detail$/.test(path)) {
      return json(route, 200, detail)
    }
    if (path.endsWith('/api/documents/')) {
      if (listStatus !== 200) return json(route, listStatus, { detail: 'error' })
      const status = url.searchParams.get('status')
      const type = url.searchParams.get('type')
      const year = url.searchParams.get('year')
      const search = url.searchParams.get('search') || ''
      const filtered = docs.filter(
        (doc) =>
          (!status || doc.status === status) &&
          (!type || doc.file_type === type) &&
          (!year || String(doc.regulation_year) === year) &&
          (!search ||
            doc.original_name.includes(search) ||
            (doc.regulation_title || '').includes(search))
      )
      const pageNumber = Number(url.searchParams.get('page') || 1)
      const pageSize = Number(url.searchParams.get('page_size') || 10)
      return json(route, 200, {
        items: filtered.slice((pageNumber - 1) * pageSize, pageNumber * pageSize),
        total: filtered.length,
        page: pageNumber,
        page_size: pageSize,
        pages: Math.max(1, Math.ceil(filtered.length / pageSize)),
      })
    }
    return json(route, 404, { detail: 'not mocked' })
  })
}

test.describe('Roadmap 2.1 — /admin/documents', () => {
  test('filters live in the URL and survive refresh', async ({ page }) => {
    await installMocks(page)
    await page.goto('/admin/documents?status=indexed&type=markdown&year=1402&sort=name_asc&search=آیین')

    await expect(page.getByTestId('documents-search')).toHaveValue('آیین')
    await expect(page.getByTestId('documents-filter-status')).toHaveValue('indexed')
    await expect(page.getByTestId('documents-filter-type')).toHaveValue('markdown')
    await expect(page.getByTestId('documents-filter-year')).toHaveValue('1402')
    await expect(page.getByTestId('documents-filter-sort')).toHaveValue('name_asc')

    await page.reload()
    await expect(page.getByTestId('documents-search')).toHaveValue('آیین')
    await expect(page.getByTestId('documents-filter-status')).toHaveValue('indexed')
    await expect(page.getByTestId('documents-filter-type')).toHaveValue('markdown')
    await expect(page.getByTestId('documents-filter-year')).toHaveValue('1402')
    await expect(page).toHaveURL(/status=indexed/)
  })

  test('no horizontal overflow at 360–1440', async ({ page }) => {
    await installMocks(page)
    for (const width of [360, 768, 1024, 1280, 1440]) {
      await page.setViewportSize({ width, height: width <= 768 ? 900 : 800 })
      await page.goto('/admin/documents')
      await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth
      )
      expect(overflow, `overflow at ${width}px`).toBeLessThanOrEqual(0)
    }
  })

  test('mobile table becomes cards', async ({ page }) => {
    await installMocks(page)
    await page.setViewportSize({ width: 360, height: 780 })
    await page.goto('/admin/documents')
    await expect(page.getByTestId('document-row-1')).toBeVisible()
    const theadDisplay = await page
      .locator('[data-testid="document-row-1"]')
      .locator('xpath=ancestor::table/thead')
      .evaluate((node) => getComputedStyle(node).display)
    expect(theadDisplay).toBe('none')
    await expect(page.locator('[data-testid="document-row-1"] td[data-label="وضعیت"]')).toBeVisible()
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth
    )
    expect(overflow).toBeLessThanOrEqual(0)
  })

  test('details drawer shows preview, chunks and index history', async ({ page }) => {
    await installMocks(page)
    await page.setViewportSize({ width: 1280, height: 800 })
    await page.goto('/admin/documents')
    await page.getByText('آیین‌نامهٔ نمونه یک.md').click()
    await expect(page.getByTestId('document-details-drawer')).toBeVisible()
    await expect(page.getByText('تکه‌ها (Chunks)')).toBeVisible()
    await expect(page.getByTestId('document-chunks')).toBeVisible()
    await expect(page.getByTestId('document-index-history')).toContainText('بازسازی ایندکس')
  })

  test('single upload entry exposes the wizard and quick upload modal', async ({ page }) => {
    await installMocks(page)
    await page.setViewportSize({ width: 1280, height: 800 })
    await page.goto('/admin/documents')
    await page.getByRole('button', { name: 'بارگذاری سند' }).click()
    await expect(page.getByTestId('document-upload-modal')).toBeVisible()
    await expect(page.getByTestId('upload-open-wizard')).toBeVisible()
    await page.getByTestId('upload-open-quick').click()
    await expect(page.getByText('فایل‌ها را اینجا رها کنید')).toBeVisible()
  })

  test('bulk bar shows the selected count and delete-all requires the typed phrase', async ({ page }) => {
    await installMocks(page)
    await page.setViewportSize({ width: 1280, height: 800 })
    await page.goto('/admin/documents')

    await page.locator('[data-testid="document-row-1"] input[type="checkbox"]').check()
    await expect(page.getByTestId('documents-bulk-bar')).toBeVisible()
    await expect(page.getByTestId('documents-bulk-bar')).toContainText('۱')

    await page.getByRole('button', { name: 'حذف همه' }).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText('حذف همهٔ اسناد')
    const confirm = dialog.getByRole('button', { name: 'حذف', exact: true })
    await expect(confirm).toBeDisabled()
    await page.getByPlaceholder('حذف همه').fill('حذف همه')
    await expect(confirm).toBeEnabled()
  })

  test('empty and error states keep the page understandable', async ({ page }) => {
    await installMocks(page, { items: [] })
    await page.goto('/admin/documents')
    await expect(page.getByText('هنوز سندی بارگذاری نشده')).toBeVisible()

    await page.unroute('**/api/documents/**')
    await installMocks(page, { listStatus: 500, statsStatus: 500 })
    await page.goto('/admin/documents')
    await expect(page.getByText('فهرست اسناد دریافت نشد')).toBeVisible()
    await expect(page.getByText('آمار اسناد دریافت نشد؛ فهرست پایین مستقل از این بخش است.')).toBeVisible()
  })
})
