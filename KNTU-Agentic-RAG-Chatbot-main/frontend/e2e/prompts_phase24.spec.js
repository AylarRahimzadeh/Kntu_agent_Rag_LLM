import { test, expect } from '@playwright/test'

// Roadmap 2.4 — /admin/prompts. The Python API is stubbed so the suite covers
// URL state, drag/keyboard ordering, optimistic toggle + rollback, the
// create/edit/delete modal, the live student preview and independent states.
const current = {
  username: 'supervisor',
  name: 'مدیر سامانه',
  role: 'admin',
  admin_level: 'super',
  token: 'test-token',
}

const basePrompts = [
  {
    id: 1,
    prompt_text: 'حداقل واحد لازم برای فارغ‌التحصیلی چقدر است؟',
    category: 'آیین‌نامه آموزشی',
    display_order: 0,
    is_active: true,
    created_at: '2026-10-01T08:00:00Z',
    updated_at: '2026-10-01T08:00:00Z',
  },
  {
    id: 2,
    prompt_text: 'مهلت انتخاب واحد در نیمسال جاری چه زمانی است؟',
    category: 'ثبت‌نام و انتخاب واحد',
    display_order: 1,
    is_active: true,
    created_at: '2026-10-02T08:00:00Z',
    updated_at: '2026-10-02T08:00:00Z',
  },
  {
    id: 3,
    prompt_text: 'شرایط حذف ترم اضطراری چیست؟',
    category: 'آیین‌نامه آموزشی',
    display_order: 2,
    is_active: false,
    created_at: '2026-10-03T08:00:00Z',
    updated_at: '2026-10-03T08:00:00Z',
  },
  {
    id: 4,
    prompt_text: 'برنامهٔ امتحانات پایان نیمسال کی منتشر می‌شود؟',
    category: 'امتحانات و نمرات',
    display_order: 3,
    is_active: true,
    created_at: '2026-10-04T08:00:00Z',
    updated_at: '2026-10-04T08:00:00Z',
  },
  {
    id: 5,
    prompt_text: 'نحوهٔ اعتراض به نمره چگونه است؟',
    category: 'امتحانات و نمرات',
    display_order: 4,
    is_active: true,
    created_at: '2026-10-05T08:00:00Z',
    updated_at: '2026-10-05T08:00:00Z',
  },
]

function sortPrompts(prompts) {
  return [...prompts].sort(
    (a, b) => (a.display_order ?? 0) - (b.display_order ?? 0) || (a.id ?? 0) - (b.id ?? 0)
  )
}

function json(route, status, body) {
  return route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  })
}

async function installMocks(page, options = {}) {
  const store = (options.prompts ?? basePrompts).map((prompt) => ({ ...prompt }))
  const listStatus = options.listStatus ?? 200
  const suggestedStatus = options.suggestedStatus ?? 200
  const failPatch = new Set(options.failPatch ?? [])
  const failReorder = Boolean(options.failReorder)

  await page.addInitScript(
    (user) => localStorage.setItem('kntu_user', JSON.stringify(user)),
    current
  )
  await page.route('**/api/auth/me', (route) => json(route, 200, current))

  await page.route('**/api/chat/suggested', (route) => {
    if (suggestedStatus !== 200) return json(route, suggestedStatus, { detail: 'suggested error' })
    const active = sortPrompts(store.filter((prompt) => prompt.is_active))
    return json(route, 200, {
      questions: active.map((prompt) => prompt.prompt_text),
      prompts: active,
    })
  })

  await page.route('**/api/admin/prompts**', (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    const method = request.method()

    if (method === 'GET' && path.endsWith('/api/admin/prompts')) {
      if (listStatus !== 200) return json(route, listStatus, { detail: 'list error' })
      return json(route, 200, sortPrompts(store))
    }

    if (method === 'PATCH' && path.endsWith('/reorder')) {
      if (failReorder) return json(route, 500, { detail: 'ذخیرهٔ ترتیب ناموفق بود' })
      const body = request.postDataJSON()
      for (const item of body.items) {
        const prompt = store.find((entry) => entry.id === item.id)
        if (prompt) prompt.display_order = item.display_order
      }
      return json(route, 200, { message: 'ترتیب پرسش‌ها به‌روزرسانی شد' })
    }

    if (method === 'POST' && path.endsWith('/api/admin/prompts')) {
      const body = request.postDataJSON()
      const created = {
        id: Math.max(0, ...store.map((prompt) => prompt.id)) + 1,
        prompt_text: body.prompt_text,
        category: body.category,
        display_order: body.display_order ?? 0,
        is_active: body.is_active ?? true,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      }
      store.push(created)
      return json(route, 200, created)
    }

    if (method === 'PATCH') {
      const id = Number(path.split('/').pop())
      if (failPatch.has(id)) return json(route, 500, { detail: 'تغییر وضعیت ناموفق بود' })
      const index = store.findIndex((prompt) => prompt.id === id)
      if (index < 0) return json(route, 404, { detail: 'پرسش یافت نشد' })
      store[index] = { ...store[index], ...request.postDataJSON(), updated_at: new Date().toISOString() }
      return json(route, 200, store[index])
    }

    if (method === 'DELETE') {
      const id = Number(path.split('/').pop())
      const index = store.findIndex((prompt) => prompt.id === id)
      if (index < 0) return json(route, 404, { detail: 'پرسش یافت نشد' })
      store.splice(index, 1)
      return json(route, 200, { message: 'پرسش حذف شد' })
    }

    return json(route, 404, { detail: 'not mocked' })
  })
}

function cardOrder(page) {
  return page
    .locator('[data-testid^="prompt-card-"]')
    .evaluateAll((nodes) => nodes.map((node) => node.getAttribute('data-testid')))
}

test.describe('Roadmap 2.4 — /admin/prompts', () => {
  test('search/category live in the URL and survive refresh/back', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 })
    await installMocks(page)
    await page.goto(
      '/admin/prompts?q=%D8%A7%D9%86%D8%AA%D8%AE%D8%A7%D8%A8&category=%D8%AB%D8%A8%D8%AA%E2%80%8C%D9%86%D8%A7%D9%85%20%D9%88%20%D8%A7%D9%86%D8%AA%D8%AE%D8%A7%D8%A8%20%D9%88%D8%A7%D8%AD%D8%AF'
    )

    await expect(page.getByTestId('prompts-search')).toHaveValue('انتخاب')
    await expect(page.getByTestId('prompts-filter-category')).toHaveValue(
      'ثبت‌نام و انتخاب واحد'
    )
    await expect(page.getByTestId('prompt-card-2')).toBeVisible()
    await expect(page.getByTestId('prompt-card-1')).toHaveCount(0)

    await page.reload()
    await expect(page.getByTestId('prompts-search')).toHaveValue('انتخاب')
    await expect(page.getByTestId('prompts-filter-category')).toHaveValue(
      'ثبت‌نام و انتخاب واحد'
    )
    await expect(page).toHaveURL(/q=/)
    await expect(page).toHaveURL(/category=/)

    await page.getByTestId('prompts-filter-category').selectOption('آیین‌نامه آموزشی')
    await expect(page).toHaveURL(/category=/)
    await page.goBack()
    await expect(page.getByTestId('prompts-filter-category')).toHaveValue(
      'ثبت‌نام و انتخاب واحد'
    )
    await expect(page.getByTestId('prompts-search')).toHaveValue('انتخاب')
  })

  test('no horizontal overflow at 360/768/1024/1280/1440', async ({ page }) => {
    await installMocks(page)
    for (const width of [360, 768, 1024, 1280, 1440]) {
      await page.setViewportSize({ width, height: width <= 768 ? 900 : 800 })
      await page.goto('/admin/prompts')
      await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)
      await expect(page.getByTestId('prompt-card-1')).toBeVisible()
      await expect(page.getByTestId('prompts-preview')).toBeVisible()
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth
      )
      expect(overflow, `overflow at ${width}px`).toBeLessThanOrEqual(0)
    }
  })

  test('keyboard buttons and drag reorder persist, and failures roll back', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 })
    await installMocks(page)
    await page.goto('/admin/prompts')

    await expect.poll(() => cardOrder(page)).toEqual([
      'prompt-card-1',
      'prompt-card-2',
      'prompt-card-3',
      'prompt-card-4',
      'prompt-card-5',
    ])

    await page.getByTestId('prompt-down-1').click()
    await expect(page.getByText('ترتیب پرسش‌ها ذخیره شد.')).toBeVisible()
    await expect.poll(() => cardOrder(page)).toEqual([
      'prompt-card-2',
      'prompt-card-1',
      'prompt-card-3',
      'prompt-card-4',
      'prompt-card-5',
    ])

    await page.reload()
    await expect.poll(() => cardOrder(page)).toEqual([
      'prompt-card-2',
      'prompt-card-1',
      'prompt-card-3',
      'prompt-card-4',
      'prompt-card-5',
    ])

    const handle = page.getByTestId('prompt-drag-5')
    const target = page.getByTestId('prompt-card-3')
    const dataTransfer = await page.evaluateHandle(() => new DataTransfer())
    await handle.dispatchEvent('dragstart', { dataTransfer })
    await page.waitForTimeout(60)
    await target.dispatchEvent('dragover', { dataTransfer })
    await page.waitForTimeout(60)
    await target.dispatchEvent('drop', { dataTransfer })
    await page.waitForTimeout(60)
    await expect(page.getByText('ترتیب پرسش‌ها ذخیره شد.').first()).toBeVisible()
    await expect.poll(() => cardOrder(page)).toEqual([
      'prompt-card-2',
      'prompt-card-1',
      'prompt-card-5',
      'prompt-card-3',
      'prompt-card-4',
    ])

    await page.reload()
    await expect.poll(() => cardOrder(page)).toEqual([
      'prompt-card-2',
      'prompt-card-1',
      'prompt-card-5',
      'prompt-card-3',
      'prompt-card-4',
    ])
  })

  test('reorder failure restores the previous order', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 })
    await installMocks(page, { failReorder: true })
    await page.goto('/admin/prompts')

    await page.getByTestId('prompt-down-1').click()
    await expect(page.getByText('ذخیرهٔ ترتیب ناموفق بود', { exact: false })).toBeVisible()
    await expect.poll(() => cardOrder(page)).toEqual([
      'prompt-card-1',
      'prompt-card-2',
      'prompt-card-3',
      'prompt-card-4',
      'prompt-card-5',
    ])
  })

  test('toggle updates optimistically, syncs the preview and rolls back on error', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 })
    await installMocks(page)
    await page.goto('/admin/prompts')

    const switch1 = page.getByTestId('prompt-toggle-1').getByRole('switch')
    await expect(switch1).toHaveAttribute('aria-checked', 'true')
    await expect(page.getByTestId('prompt-preview-1')).toBeVisible()

    await switch1.click()
    await expect(switch1).toHaveAttribute('aria-checked', 'false')
    await expect(page.getByTestId('prompt-preview-1')).toHaveCount(0)
    await expect(page.getByTestId('prompts-stat-active')).toContainText('۳')

    await switch1.click()
    await expect(switch1).toHaveAttribute('aria-checked', 'true')
    await expect(page.getByTestId('prompt-preview-1')).toBeVisible()

    await page.unroute('**/api/admin/prompts**')
    await installMocks(page, { failPatch: [1] })
    await page.reload()
    const failingSwitch = page.getByTestId('prompt-toggle-1').getByRole('switch')
    await expect(failingSwitch).toHaveAttribute('aria-checked', 'true')

    await failingSwitch.click()
    await expect(page.getByText('تغییر وضعیت ناموفق بود', { exact: false })).toBeVisible()
    await expect(failingSwitch).toHaveAttribute('aria-checked', 'true')
    await expect(page.getByTestId('prompt-preview-1')).toBeVisible()
  })

  test('create/edit validates text and category, then deletes with confirmation', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 })
    await installMocks(page)
    await page.goto('/admin/prompts')

    await page.getByRole('button', { name: 'پرسش جدید' }).click()
    await expect(page.getByTestId('prompt-form')).toBeVisible()

    await page.getByTestId('prompt-form-submit').click()
    await expect(page.getByTestId('prompt-form-text-error')).toContainText('متن پرسش')

    await page.getByTestId('prompt-form-text').fill('آیا امکان مهمانی در دانشگاه دیگر وجود دارد؟')
    await page.getByTestId('prompt-form-category').selectOption('دیگر')
    await page.getByTestId('prompt-form-submit').click()
    await expect(page.getByTestId('prompt-form-custom-category-error')).toContainText('نام دسته')

    await page.getByTestId('prompt-form-custom-category').fill('مهمانی و انتقال')
    await page.getByTestId('prompt-form-order').fill('0')
    await page.getByTestId('prompt-form-submit').click()

    await expect(page.getByTestId('prompt-form')).toHaveCount(0)
    await expect(page.getByTestId('prompt-card-6')).toContainText('مهمانی در دانشگاه دیگر')
    await expect(page.getByTestId('prompt-card-6')).toContainText('مهمانی و انتقال')

    await page.getByRole('button', { name: /گزینه‌های «آیا امکان مهمانی/ }).click()
    await page.getByRole('menuitem', { name: 'ویرایش' }).click()
    await expect(page.getByTestId('prompt-form')).toBeVisible()
    await page.getByTestId('prompt-form-text').fill('شرایط مهمانی و انتقال بین دانشگاه‌ها چیست؟')
    await page.getByTestId('prompt-form-submit').click()
    await expect(page.getByTestId('prompt-card-6')).toContainText(
      'شرایط مهمانی و انتقال بین دانشگاه‌ها چیست؟'
    )
    await expect(page.getByTestId('prompt-preview-6')).toContainText('مهمانی و انتقال')

    await page.getByRole('button', { name: /گزینه‌های «شرایط مهمانی/ }).click()
    await page.getByRole('menuitem', { name: 'حذف' }).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText('شرایط مهمانی')
    await dialog.getByRole('button', { name: 'حذف', exact: true }).click()
    await expect(page.getByTestId('prompt-card-6')).toHaveCount(0)
    await expect(page.getByText('پرسش متداول با موفقیت حذف شد.')).toBeVisible()
  })

  test('live preview, empty state and independent error states', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 })
    await installMocks(page)
    await page.goto('/admin/prompts')

    await expect(page.getByTestId('prompt-preview-1')).toContainText('حداقل واحد لازم')
    await expect(page.getByTestId('prompt-preview-1')).toContainText('آیین‌نامه آموزشی')
    await expect(page.getByTestId('prompt-preview-3')).toHaveCount(0)
    await expect(page.getByTestId('prompts-preview-empty')).toHaveCount(0)

    await page.getByRole('button', { name: /گزینه‌های «حداقل واحد/ }).click()
    await page.getByRole('menuitem', { name: 'ویرایش' }).click()
    await page.getByTestId('prompt-form-text').fill('حداقل واحد برای فارغ‌التحصیلی چند واحد است؟')
    await page.getByTestId('prompt-form-submit').click()
    await expect(page.getByTestId('prompt-preview-1')).toContainText(
      'حداقل واحد برای فارغ‌التحصیلی چند واحد است؟'
    )

    await page.unroute('**/api/admin/prompts**')
    await page.unroute('**/api/chat/suggested')
    await installMocks(page, { prompts: [] })
    await page.goto('/admin/prompts')
    await expect(page.getByTestId('prompts-empty')).toContainText('هنوز پرسشی ثبت نشده')
    await expect(page.getByTestId('prompts-preview-empty')).toContainText('کارتی برای نمایش نیست')

    await page.unroute('**/api/admin/prompts**')
    await page.unroute('**/api/chat/suggested')
    await installMocks(page, { listStatus: 500, suggestedStatus: 200 })
    await page.goto('/admin/prompts')
    await expect(page.getByTestId('prompts-list-error')).toContainText('فهرست پرسش‌ها دریافت نشد')
    await expect(page.getByTestId('prompts-stats-error')).toContainText('آمار پرسش‌ها دریافت نشد')
    await expect(page.getByTestId('prompt-preview-1')).toBeVisible()

    await page.unroute('**/api/admin/prompts**')
    await page.unroute('**/api/chat/suggested')
    await installMocks(page, { listStatus: 500, suggestedStatus: 500 })
    await page.goto('/admin/prompts')
    await expect(page.getByTestId('prompts-list-error')).toBeVisible()
    await expect(page.getByTestId('prompts-preview-error')).toContainText('پیش‌نمایش دریافت نشد')
  })
})
