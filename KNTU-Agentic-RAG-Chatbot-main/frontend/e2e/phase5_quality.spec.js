import { test, expect } from '@playwright/test'
import { USERS, auditPage, installMocks, loginAs } from './phase5_mocks.js'

// Roadmap 5.1–5.5 — stability, accessibility, responsive, dark mode and the
// three-role demo path. Every network call is stubbed with backend-shaped data;
// the assertions below run against the real rendered app.
//
// The 5-width matrix is deliberately executed once (desktop project) because
// it drives its own viewports; the role/smoke/keyboard tests run in all three
// configured projects so mobile and tablet get the same coverage.

const WIDTHS = [360, 768, 1024, 1280, 1440]

const STUDENT_ROUTES = ['/dashboard', '/chat', '/profile']
const ADMIN_ROUTES = [
  '/admin',
  '/admin/chat',
  '/admin/calendar',
  '/admin/documents',
  '/admin/prompts',
  '/admin/announcements',
  '/admin/users',
  '/admin/audit',
  '/admin/profile',
  '/officer/ingest',
  '/officer/ingest/wizard',
]
const PUBLIC_ROUTES = ['/', '/login']

function assertClean(label, audit) {
  const problems = []
  if (audit.h1.length !== 1) problems.push(`expected 1 H1, got ${audit.h1.length}: ${audit.h1.join(' | ')}`)
  if (audit.mainCount < 1) problems.push('missing <main> landmark')
  if (audit.overflow > 0) problems.push(`horizontal overflow: ${audit.overflow}px`)
  if (audit.unlabeledInputs.length) problems.push(`unlabeled inputs: ${audit.unlabeledInputs.join(' ; ')}`)
  if (audit.unnamedButtons.length) problems.push(`unnamed buttons: ${audit.unnamedButtons.join(' ; ')}`)
  if (audit.missingAlt.length) problems.push(`images without alt: ${audit.missingAlt.join(' ; ')}`)
  if (audit.smallText.length) {
    problems.push(
      `text < 12px: ${audit.smallText.map((item) => `${item.size}px "${item.text}"`).join(' ; ')}`
    )
  }
  if (audit.smallTargets.length) {
    problems.push(
      `targets < 44px: ${audit.smallTargets
        .map((item) => `${item.size} ${item.tag} "${item.name}"`)
        .join(' ; ')}`
    )
  }
  expect(problems, `${label}\n${problems.join('\n')}`).toEqual([])
}

async function waitForPage(page) {
  await page.locator('h1').first().waitFor({ state: 'attached', timeout: 10000 })
  await page.waitForTimeout(250)
}

test.describe('Phase 5 — three-role access', () => {
  test('student login lands on chat; admin routes are blocked', async ({ page }) => {
    await installMocks(page, { user: null })
    await loginAs(page, 'student')
    await expect(page).toHaveURL(/\/chat/)
    await expect(page.locator('h1')).toHaveCount(1)

    await page.goto('/admin/documents')
    await expect(page).toHaveURL(/\/chat/)
    await expect(page.locator('h1')).toHaveCount(1)

    await page.goto('/admin/chat')
    await expect(page).toHaveURL(/\/chat/)
    await expect(page.locator('h1')).toHaveCount(1)
  })

  test('faculty admin login lands on dashboard; super-only settings is blocked', async ({ page }) => {
    await installMocks(page, { user: null })
    await loginAs(page, 'admin')
    await expect(page).toHaveURL(/\/admin$/)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()

    await page.goto('/admin/settings')
    await expect(page).toHaveURL(/\/admin$/)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  })

  test('supervisor login reaches settings; student chat is blocked', async ({ page }) => {
    await installMocks(page, { user: null })
    await loginAs(page, 'supervisor')
    await expect(page).toHaveURL(/\/admin$/)

    await page.goto('/admin/settings')
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    await expect(page).toHaveURL(/\/admin\/settings/)

    await page.goto('/chat')
    await expect(page).toHaveURL(/\/admin$/)

    // The supervisor gets an equivalent chat workspace inside the admin panel.
    await page.goto('/admin/chat')
    await expect(page).toHaveURL(/\/admin\/chat$/)
    await expect(page.getByTestId('admin-chat-notice')).toBeVisible()
  })
})

test.describe('Phase 5 — smoke: chat, upload, wizard', () => {
  test('student signs in and completes one chat turn', async ({ page }) => {
    await installMocks(page, { user: null })
    await loginAs(page, 'student')
    await page.getByLabel('متن پرسش').fill('شرایط انتقال به رشتهٔ دیگر چیست؟')
    await page.getByRole('button', { name: 'ارسال پرسش' }).click()
    await expect(page.getByText('پاسخ آزمایشی از آیین‌نامهٔ آموزشی.').first()).toBeVisible({ timeout: 10000 })
    await expect(page.getByLabel('متن پرسش')).toBeVisible()
  })

  test('education officer signs in and completes one admin chat turn', async ({ page }) => {
    await installMocks(page, { user: null })
    await loginAs(page, 'admin')
    await page.goto('/admin/chat')
    await expect(page).toHaveURL(/\/admin\/chat$/)
    await expect(page.getByTestId('admin-chat-notice')).toBeVisible()
    await page.getByLabel('متن پرسش').fill('شرایط انتقال به رشتهٔ دیگر چیست؟')
    await page.getByRole('button', { name: 'ارسال پرسش' }).click()
    await expect(page.getByText('پاسخ آزمایشی از آیین‌نامهٔ آموزشی.').first()).toBeVisible({ timeout: 10000 })
    await expect(page.getByLabel('متن پرسش')).toBeVisible()
  })

  test('admin opens the document upload dialog and the 3.2 wizard', async ({ page }) => {
    await installMocks(page, { user: USERS.admin })
    await page.goto('/admin/documents?upload=1')
    await expect(page.getByTestId('document-upload-modal')).toBeVisible()
    // Wait for Modal's focus frame before sending Escape; otherwise the key can
    // land before the document listener is attached on very fast mobile runs.
    await expect
      .poll(() =>
        page.evaluate(() =>
          document
            .querySelector('[role="dialog"][aria-modal="true"]:not([aria-hidden="true"])')
            ?.contains(document.activeElement)
        )
      )
      .toBe(true)
    await page.keyboard.press('Escape')
    await expect(page.getByTestId('document-upload-modal')).toHaveCount(0)

    await page.goto('/officer/ingest/wizard')
    await expect(page.getByRole('heading', { level: 1, name: 'بارگذاری آیین‌نامه' })).toBeVisible()
    const steps = page.getByRole('navigation', { name: 'مراحل پیشرفت' })
    await expect(steps.getByRole('button', { name: /بارگذاری و تبدیل PDF/ })).toHaveCount(1)
    await expect(steps.getByRole('button', { name: /بازبینی ساختار درختی/ })).toHaveCount(1)
    await expect(steps.getByRole('button', { name: /تأیید و انتشار/ })).toHaveCount(1)
  })
})

test.describe('Phase 5 — responsive matrix', () => {
  test('five widths: one H1, landmarks, labels, 12px text, 44px targets, zero overflow', async ({
    browser,
    viewport,
  }) => {
    test.skip(viewport.width !== 1280, 'the matrix drives its own viewports and runs once')
    test.setTimeout(300000)

    const groups = [
      { role: null, paths: PUBLIC_ROUTES },
      { role: 'student', paths: STUDENT_ROUTES },
      { role: 'admin', paths: ADMIN_ROUTES },
      { role: 'supervisor', paths: ['/admin/settings'] },
    ]
    const failures = []

    for (const group of groups) {
      const context = await browser.newContext({ viewport: { width: 1280, height: 900 } })
      const page = await context.newPage()
      await installMocks(page, { user: group.role ? USERS[group.role] : null })
      for (const width of WIDTHS) {
        await page.setViewportSize({ width, height: 900 })
        for (const path of group.paths) {
          await page.goto(path)
          await waitForPage(page)
          const audit = await auditPage(page)
          try {
            assertClean(`${group.role || 'public'} ${path} @${width}`, audit)
          } catch (error) {
            failures.push(error.message)
          }
        }
      }
      await context.close()
    }

    expect(failures, failures.join('\n\n')).toEqual([])
  })

  test('tables become cards on mobile and stay tables on desktop', async ({ page }) => {
    await installMocks(page, { user: USERS.admin })

    await page.setViewportSize({ width: 360, height: 800 })
    await page.goto('/admin/users')
    await waitForPage(page)
    await expect(page.locator('table.table-to-cards')).toBeVisible()
    const mobile = await page.evaluate(() => {
      const table = document.querySelector('table.table-to-cards')
      const head = table.querySelector('thead')
      const row = table.querySelector('tbody tr')
      return {
        head: head ? getComputedStyle(head).display : null,
        row: row ? getComputedStyle(row).display : null,
        overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      }
    })
    expect(mobile.head).toBe('none')
    expect(mobile.row).toBe('block')
    expect(mobile.overflow).toBe(0)

    await page.setViewportSize({ width: 1280, height: 800 })
    const desktop = await page.evaluate(() => {
      const table = document.querySelector('table.table-to-cards')
      return getComputedStyle(table.querySelector('thead')).display
    })
    expect(desktop).not.toBe('none')
  })

  test('mobile upload dialog stays inside the viewport', async ({ page }) => {
    await installMocks(page, { user: USERS.admin })
    await page.setViewportSize({ width: 360, height: 740 })
    await page.goto('/admin/documents?upload=1')
    const dialog = page.getByTestId('document-upload-modal')
    await expect(dialog).toBeVisible()
    const box = await dialog.boundingBox()
    expect(box.x).toBeGreaterThanOrEqual(0)
    expect(box.y).toBeGreaterThanOrEqual(0)
    expect(box.x + box.width).toBeLessThanOrEqual(361)
    expect(box.y + box.height).toBeLessThanOrEqual(741)
  })
})

test.describe('Phase 5 — keyboard and focus', () => {
  test('skip link is first, focus is visible, and Escape restores focus', async ({ page, viewport }) => {
    test.setTimeout(60000)
    await installMocks(page, { user: USERS.admin })
    await page.goto('/admin')
    await waitForPage(page)

    await page.keyboard.press('Tab')
    const first = await page.evaluate(() => ({
      className: document.activeElement?.className || '',
      outline: getComputedStyle(document.activeElement).outlineWidth,
    }))
    expect(first.className).toContain('skip-link')
    expect(first.outline).not.toBe('0px')

    await page.keyboard.press('Enter')
    await expect
      .poll(() => page.evaluate(() => document.activeElement?.id))
      .toBe('main')

    if (viewport.width < 1024) {
      const hamburger = page.getByRole('button', { name: 'باز کردن منوی ناوبری' })
      await hamburger.click()
      await expect(page.locator('#app-nav-drawer')).toHaveAttribute('aria-hidden', 'false')
      await page.keyboard.press('Escape')
      await expect(page.locator('#app-nav-drawer')).toHaveAttribute('aria-hidden', 'true')
      await expect
        .poll(() => page.evaluate(() => document.activeElement?.getAttribute('aria-label')))
        .toBe('باز کردن منوی ناوبری')
    }

    await page.goto('/admin/documents')
    await waitForPage(page)
    const desktop = viewport.width >= 640
    if (desktop) {
      await page.getByRole('button', { name: 'بارگذاری سند' }).first().click()
    } else {
      await page.getByRole('button', { name: 'اکشن‌های صفحه' }).click()
      await page.getByRole('menuitem', { name: 'بارگذاری سند' }).click()
    }
    const dialog = page.getByRole('dialog')
    await expect(dialog).toBeVisible()
    await expect(page.getByTestId('document-upload-modal')).toBeVisible()

    const focusInside = () =>
      page.evaluate(() =>
        document
          .querySelector('[role="dialog"][aria-modal="true"]:not([aria-hidden="true"])')
          ?.contains(document.activeElement)
      )
    await expect.poll(focusInside).toBe(true)

    await page.keyboard.press('Tab')
    expect(await focusInside()).toBe(true)

    await page.keyboard.press('Escape')
    await expect(dialog).toHaveCount(0)
    const restored = await page.evaluate(() => ({
      label: document.activeElement?.getAttribute('aria-label'),
      text: (document.activeElement?.textContent || '').trim(),
    }))
    expect(
      restored.label === 'اکشن‌های صفحه' || restored.text === 'بارگذاری سند'
    ).toBe(true)
  })
})

test.describe('Phase 5 — dark mode and contrast', () => {
  test('dark surfaces and text meet contrast on key pages', async ({ browser, viewport }) => {
    test.skip(viewport.width !== 1280, 'dark audit runs once')
    test.setTimeout(180000)
    const context = await browser.newContext({ viewport: { width: 1280, height: 900 } })
    const page = await context.newPage()
    await installMocks(page, { user: USERS.supervisor, theme: 'dark' })

    const paths = ['/', '/chat', '/dashboard', '/admin', '/admin/audit', '/admin/settings']
    const failures = []
    for (const path of paths) {
      await page.goto(path)
      await waitForPage(page)
      const audit = await auditPage(page)
      if (!audit.dark) failures.push(`${path}: dark class missing`)
      const darkBg = await page.evaluate(() => {
        const value = getComputedStyle(document.body).backgroundColor
        const match = value.match(/rgba?\(([^)]+)\)/)
        if (!match) return false
        const [r, g, b] = match[1].split(',').map(Number)
        return r < 60 && g < 60 && b < 80
      })
      if (!darkBg) failures.push(`${path}: body background is not dark (${audit.bodyBg})`)
      if (audit.contrast.length) {
        failures.push(
          `${path}: contrast ${audit.contrast
            .map((item) => `${item.ratio}:1 "${item.text}"`)
            .join(' ; ')}`
        )
      }
    }

    // Dark modal: surface must be dark and its title must stay legible.
    await page.goto('/admin/documents?upload=1')
    await expect(page.getByTestId('document-upload-modal')).toBeVisible()
    const modalAudit = await auditPage(
      page,
      '[role="dialog"][aria-modal="true"]:not([aria-hidden="true"])'
    )
    if (modalAudit.contrast.length) {
      failures.push(
        `modal contrast ${modalAudit.contrast
          .map((item) => `${item.ratio}:1 "${item.text}"`)
          .join(' ; ')}`
      )
    }
    const modalDark = await page.evaluate(() => {
      const dialog = document.querySelector(
        '[role="dialog"][aria-modal="true"]:not([aria-hidden="true"])'
      )
      const value = getComputedStyle(dialog).backgroundColor
      const match = value.match(/rgba?\(([^)]+)\)/)
      if (!match) return false
      const [r, g, b] = match[1].split(',').map(Number)
      return r < 80 && g < 80 && b < 100
    })
    if (!modalDark) failures.push('modal surface is not dark')

    await context.close()
    expect(failures, failures.join('\n')).toEqual([])
  })
})
