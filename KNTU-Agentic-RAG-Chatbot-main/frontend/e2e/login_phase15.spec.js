import { test, expect } from '@playwright/test'

// Roadmap 1.5 — login page. Every request to the auth API is stubbed so the
// suite does not need the Python backend; the page itself is the subject.
const student = { username: 'student', name: 'دانشجوی نمونه', role: 'student', token: 't' }
const admin = { username: 'admin', name: 'کارشناس نمونه', role: 'admin', token: 't' }
const supervisor = {
  username: 'supervisor',
  name: 'مدیر نمونه',
  role: 'admin',
  admin_level: 'super',
  token: 't',
}

function json(route, status, body) {
  return route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  })
}

test.describe('Roadmap 1.5 — /login', () => {
  test('layout has no horizontal overflow and exactly one h1 at 360–1440', async ({ page }) => {
    for (const width of [360, 768, 1024, 1280, 1440]) {
      await page.setViewportSize({ width, height: width <= 768 ? 900 : 800 })
      await page.goto('/login')
      await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)

      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth
      )
      expect(overflow, `overflow at ${width}px`).toBeLessThanOrEqual(0)
    }
  })

  test('Persian text is at least 12px', async ({ page }) => {
    await page.goto('/login')
    const tooSmall = await page.evaluate(() => {
      return [...document.querySelectorAll('body *')]
        .filter((el) => {
          const style = getComputedStyle(el)
          const hasDirectText = [...el.childNodes].some(
            (node) => node.nodeType === Node.TEXT_NODE && node.textContent.trim().length > 0
          )
          return (
            hasDirectText &&
            style.display !== 'none' &&
            style.visibility !== 'hidden' &&
            el.getClientRects().length > 0
          )
        })
        .filter((el) => parseFloat(getComputedStyle(el).fontSize) < 12)
        .map((el) => `${el.tagName}.${el.className}: ${getComputedStyle(el).fontSize}`)
    })
    expect(tooSmall).toEqual([])
  })

  test('labels, aria-describedby and aria-invalid are wired', async ({ page }) => {
    await page.route('**/api/auth/login', (route) => json(route, 401, { detail: 'invalid' }))
    await page.goto('/login')

    const username = page.getByLabel('شناسه کاربری')
    const password = page.getByLabel('گذرواژه')
    await expect(username).toHaveAttribute('data-testid', 'login-username-input')
    await expect(password).toHaveAttribute('data-testid', 'login-password-input')
    await expect(password).toHaveAttribute('autocomplete', 'current-password')

    await username.fill('student')
    await password.fill('wrong')
    await page.getByTestId('login-terms-checkbox').check()
    await page.getByTestId('login-submit-button').click()

    const error = page.getByTestId('login-error-message')
    await expect(error).toBeVisible()
    await expect(error).toHaveText('شناسه کاربری یا گذرواژه نادرست است.')
    await expect(password).toHaveAttribute('aria-invalid', 'true')
    await expect(password).toHaveAttribute('aria-describedby', /login-password-error/)
    await expect(page).toHaveURL(/\/login$/)
  })

  test('empty submit shows inline errors and focuses the first invalid field', async ({ page }) => {
    await page.goto('/login')
    await page.getByTestId('login-submit-button').click()

    await expect(page.getByTestId('login-username-error')).toHaveText('شناسه کاربری را وارد کنید.')
    await expect(page.getByTestId('login-error-message')).toHaveText('گذرواژه را وارد کنید.')
    await expect(page.getByTestId('login-terms-error')).toContainText('شرایط استفاده')
    await expect(page.getByTestId('login-username-input')).toBeFocused()
  })

  test('terms acceptance is required before the API is called', async ({ page }) => {
    let calls = 0
    await page.route('**/api/auth/login', (route) => {
      calls += 1
      return json(route, 401, { detail: 'invalid' })
    })
    await page.goto('/login')
    await page.fill('[data-testid="login-username-input"]', 'student')
    await page.fill('[data-testid="login-password-input"]', 'student123')

    await page.getByTestId('login-submit-button').click()
    await expect(page.getByTestId('login-terms-error')).toBeVisible()
    await expect(page.getByTestId('login-terms-checkbox')).toHaveAttribute(
      'aria-invalid',
      'true'
    )
    await expect(page.getByTestId('login-terms-checkbox')).toBeFocused()
    expect(calls).toBe(0)

    await page.getByTestId('login-terms-checkbox').check()
    await expect(page.getByTestId('login-terms-error')).toHaveCount(0)
    await page.getByTestId('login-submit-button').click()
    await expect(page.getByTestId('login-error-message')).toBeVisible()
    expect(calls).toBe(1)
  })

  test('remember me prefills the fields and can be cleared', async ({ page }) => {
    let body = null
    await page.route('**/api/auth/login', (route) => {
      body = route.request().postDataJSON()
      return json(route, 200, student)
    })
    await page.goto('/login')
    await page.fill('[data-testid="login-username-input"]', 'student')
    await page.fill('[data-testid="login-password-input"]', 'student123')
    await page.getByTestId('login-terms-checkbox').check()
    await page.getByTestId('login-remember-checkbox').check()
    await page.getByTestId('login-submit-button').click()
    await page.waitForURL('**/chat')

    expect(body).toMatchObject({
      username: 'student',
      accept_terms: true,
      remember_me: true,
    })

    // Keep the remembered login, drop only the active session.
    await page.evaluate(() => localStorage.removeItem('kntu_user'))
    await page.goto('/login')
    await expect(page.getByTestId('login-username-input')).toHaveValue('student')
    await expect(page.getByTestId('login-password-input')).toHaveValue('student123')
    await expect(page.getByTestId('login-remember-checkbox')).toBeChecked()

    await page.getByTestId('login-remember-checkbox').uncheck()
    await page.goto('/login')
    await expect(page.getByTestId('login-username-input')).toHaveValue('')
    await expect(page.getByTestId('login-password-input')).toHaveValue('')
  })

  test('Tab reaches the fields in order and the password can be revealed', async ({ page }) => {
    await page.goto('/login')

    await page.keyboard.press('Tab')
    await expect(page.locator('.skip-link')).toBeFocused()

    let guard = 0
    while (
      (await page.evaluate(() => document.activeElement?.dataset?.testid)) !==
        'login-username-input' &&
      guard < 10
    ) {
      await page.keyboard.press('Tab')
      guard += 1
    }
    await expect(page.getByTestId('login-username-input')).toBeFocused()

    await page.keyboard.type('student')
    await page.keyboard.press('Tab')
    await expect(page.getByTestId('login-password-input')).toBeFocused()
    await page.keyboard.type('student123')

    await page.keyboard.press('Tab')
    await expect(page.getByRole('button', { name: 'نمایش رمز عبور' })).toBeFocused()
    await expect(page.getByTestId('login-password-input')).toHaveAttribute('type', 'password')
    await page.keyboard.press('Enter')
    await expect(page.getByTestId('login-password-input')).toHaveAttribute('type', 'text')
    await expect(page.getByRole('button', { name: 'مخفی‌کردن رمز عبور' })).toBeVisible()
  })

  test('Caps Lock hint appears while the key is on', async ({ page }) => {
    await page.goto('/login')
    const password = page.getByTestId('login-password-input')
    await password.focus()

    await page.evaluate(() => {
      const input = document.querySelector('[data-testid="login-password-input"]')
      const original = KeyboardEvent.prototype.getModifierState
      window.__restoreCaps = () => {
        KeyboardEvent.prototype.getModifierState = original
      }
      KeyboardEvent.prototype.getModifierState = function (key) {
        return key === 'CapsLock' ? true : original.call(this, key)
      }
      input.dispatchEvent(new KeyboardEvent('keydown', { key: 'A', bubbles: true }))
    })

    const hint = page.getByText('Caps Lock روشن است.')
    await expect(hint).toBeVisible()
    await expect(password).toHaveAttribute('aria-describedby', /login-password-hint/)

    await page.evaluate(() => window.__restoreCaps())
  })

  test('successful login uses ?next= first, then role defaults', async ({ page }) => {
    await page.route('**/api/auth/login', async (route) => {
      const body = route.request().postDataJSON()
      if (body.username === 'student') return json(route, 200, student)
      if (body.username === 'admin') return json(route, 200, admin)
      if (body.username === 'supervisor') return json(route, 200, supervisor)
      return json(route, 401, { detail: 'invalid' })
    })

    // ?next= wins even for a supervisor (which would otherwise land on /admin).
    await page.goto('/login?next=%2Fchat')
    await page.fill('[data-testid="login-username-input"]', 'supervisor')
    await page.fill('[data-testid="login-password-input"]', 'super123')
    await page.getByTestId('login-terms-checkbox').check()
    await page.click('[data-testid="login-submit-button"]')
    await page.waitForURL('**/chat')
    expect(new URL(page.url()).pathname).toBe('/chat')

    await page.evaluate(() => localStorage.clear())
    await page.goto('/login')
    await page.fill('[data-testid="login-username-input"]', 'student')
    await page.fill('[data-testid="login-password-input"]', 'student123')
    await page.getByTestId('login-terms-checkbox').check()
    await page.click('[data-testid="login-submit-button"]')
    await page.waitForURL('**/chat')
    expect(new URL(page.url()).pathname).toBe('/chat')

    await page.evaluate(() => localStorage.clear())
    await page.goto('/login')
    await page.fill('[data-testid="login-username-input"]', 'admin')
    await page.fill('[data-testid="login-password-input"]', 'admin123')
    await page.getByTestId('login-terms-checkbox').check()
    await page.click('[data-testid="login-submit-button"]')
    await page.waitForURL('**/admin')
    expect(new URL(page.url()).pathname).toBe('/admin')

    await page.evaluate(() => localStorage.clear())
    await page.goto('/login')
    await page.fill('[data-testid="login-username-input"]', 'supervisor')
    await page.fill('[data-testid="login-password-input"]', 'super123')
    await page.getByTestId('login-terms-checkbox').check()
    await page.click('[data-testid="login-submit-button"]')
    await page.waitForURL('**/admin')
    expect(new URL(page.url()).pathname).toBe('/admin')
  })

  test('dark mode keeps the brand panel and a readable form', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('kntu_theme', 'dark'))
    await page.goto('/login')
    await expect(page.locator('html')).toHaveClass(/dark/)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    await expect(page.getByLabel('گذرواژه')).toBeVisible()
  })

  test('demo role picker fills the same fields and is absent when the build is not demo', async ({
    page,
  }) => {
    await page.goto('/login')
    const card = page.getByTestId('demo-credentials-card')

    if ((await card.count()) === 0) {
      await expect(page.getByTestId('login-username-input')).toHaveValue('')
      await expect(page.getByTestId('login-password-input')).toHaveValue('')
      test.skip(true, 'demo mode is off in this build')
    }

    await expect(card).toBeVisible()
    const group = page.getByRole('group', { name: 'انتخاب نقش آزمایشی' })
    await expect(group).toBeVisible()
    await expect(page.getByTestId('login-username-input')).toHaveValue('supervisor')

    await group.getByRole('button', { name: 'دانشجو' }).click()
    await expect(page.getByTestId('login-username-input')).toHaveValue('student')
    await expect(page.getByTestId('login-password-input')).toHaveValue('student123')

    await group.getByRole('button', { name: 'مسئول' }).click()
    await expect(page.getByTestId('login-username-input')).toHaveValue('admin')
    await expect(page.getByTestId('login-password-input')).toHaveValue('admin123')

    await page.route('**/api/auth/login', (route) => json(route, 200, admin))
    await page.getByTestId('login-terms-checkbox').check()
    await page.getByTestId('login-submit-button').click()
    await page.waitForURL('**/admin')
    expect(new URL(page.url()).pathname).toBe('/admin')
  })
})
