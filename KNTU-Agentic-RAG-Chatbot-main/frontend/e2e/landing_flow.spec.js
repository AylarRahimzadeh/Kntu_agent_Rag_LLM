import { test, expect } from '@playwright/test'
import { installMocks } from './phase5_mocks.js'

// =============================================================================
// Phase 13 Acceptance Tests: Landing Page & Sign-in Flow
// =============================================================================

test.describe('Phase 13 — Landing Page & Sign-in Flow', () => {
  test.beforeEach(async ({ page }) => {
    // Auth endpoints are mocked so sign-in/logout stay deterministic offline.
    await installMocks(page)
  })

  // Test 1: Bounding box of Login button at physical top-right in RTL
  test('Login button is in top-right of the viewport at current width (360, 768, 1280 px)', async ({
    page,
  }) => {
    await page.goto('/')

    const loginBtn = page.locator('[data-testid="landing-login-btn"]')
    await expect(loginBtn).toBeVisible()

    const box = await loginBtn.boundingBox()
    expect(box).not.toBeNull()

    const viewport = page.viewportSize()
    expect(viewport).not.toBeNull()

    // Top: must be within the sticky top header (y < 80px)
    expect(box.y).toBeLessThan(80)

    // Right: center of the button must sit in the right half of the viewport (x > width / 2)
    const btnCenter = box.x + box.width / 2
    expect(btnCenter).toBeGreaterThan(viewport.width / 2)
  })

  // Test 2: Unauthenticated visit to protected URL redirects to /login?next=... and returns to it after login
  test('Unauthenticated visit to protected route redirects to login and returns after login', async ({
    page,
  }) => {
    // Attempt visiting a protected route directly
    await page.goto('/chat')
    await page.waitForURL(/\/login\?next=/)

    const url = new URL(page.url())
    expect(url.pathname).toBe('/login')
    expect(decodeURIComponent(url.searchParams.get('next'))).toBe('/chat')

    // Fill credentials and submit
    await page.fill('[data-testid="login-username-input"]', 'student')
    await page.fill('[data-testid="login-password-input"]', 'student123')
    await page.check('[data-testid="login-terms-checkbox"]')
    await page.click('[data-testid="login-submit-button"]')

    // Should redirect back to the preserved ?next= target (/chat)
    await page.waitForURL('**/chat')
    expect(page.url()).toContain('/chat')
  })

  // Test 3: Each demo role lands on its default page
  test('Each demo role lands on its designated page when logging in without ?next=', async ({
    page,
  }) => {
    // 3a. Student -> /chat
    await page.goto('/login')
    await page.fill('[data-testid="login-username-input"]', 'student')
    await page.fill('[data-testid="login-password-input"]', 'student123')
    await page.check('[data-testid="login-terms-checkbox"]')
    await page.click('[data-testid="login-submit-button"]')
    await page.waitForURL('**/chat')
    expect(page.url()).toContain('/chat')

    // Clear session for next test
    await page.evaluate(() => localStorage.clear())

    // 3b. Admin / Education officer -> /admin
    await page.goto('/login')
    await page.fill('[data-testid="login-username-input"]', 'admin')
    await page.fill('[data-testid="login-password-input"]', 'admin123')
    await page.check('[data-testid="login-terms-checkbox"]')
    await page.click('[data-testid="login-submit-button"]')
    await page.waitForURL('**/admin')
    expect(page.url()).toContain('/admin')

    // Clear session for next test
    await page.evaluate(() => localStorage.clear())

    // 3c. Supervisor -> /admin
    await page.goto('/login')
    await page.fill('[data-testid="login-username-input"]', 'supervisor')
    await page.fill('[data-testid="login-password-input"]', 'super123')
    await page.check('[data-testid="login-terms-checkbox"]')
    await page.click('[data-testid="login-submit-button"]')
    await page.waitForURL('**/admin')
    expect(page.url()).toContain('/admin')
  })

  // Test 4: Logout returns to / (public landing page)
  test('Logout returns to /', async ({ page }) => {
    // Log in as student
    await page.goto('/login')
    await page.fill('[data-testid="login-username-input"]', 'student')
    await page.fill('[data-testid="login-password-input"]', 'student123')
    await page.check('[data-testid="login-terms-checkbox"]')
    await page.click('[data-testid="login-submit-button"]')
    await page.waitForURL('**/chat')

    // At < lg open the hamburger drawer; at lg+ logout lives in the sidebar.
    const viewport = page.viewportSize()
    if (viewport.width < 1024) {
      const hamburgerBtn = page.getByRole('button', { name: 'باز کردن منوی ناوبری' })
      await hamburgerBtn.click()

      const drawer = page.locator('#app-nav-drawer')
      await expect(drawer).toHaveAttribute('aria-hidden', 'false')
    }

    // Click logout (drawer on mobile/tablet, sidebar on desktop)
    const logoutBtn = page.getByRole('button', { name: 'خروج از سیستم' })
    await expect(logoutBtn).toBeVisible()
    await logoutBtn.click()

    // Must return to /
    await page.waitForURL((url) => url.pathname === '/')
    expect(new URL(page.url()).pathname).toBe('/')
  })

  // Test 5: Quick-login buttons are absent when VITE_DEMO_MODE is off
  test('Quick-login buttons are absent when VITE_DEMO_MODE is off', async ({ page }) => {
    await page.goto('/login')

    const demoCard = page.locator('[data-testid="demo-credentials-card"]')
    await expect(demoCard).toHaveCount(0)

    const usernameInput = page.locator('[data-testid="login-username-input"]')
    await expect(usernameInput).toHaveValue('')

    const passwordInput = page.locator('[data-testid="login-password-input"]')
    await expect(passwordInput).toHaveValue('')
  })

  // Test 6: Authenticated visitor on / sees "ورود به پنل کاربری"
  test('Authenticated visitor on / sees "ورود به پنل کاربری" instead of "ورود به سامانه"', async ({
    page,
  }) => {
    // Set authenticated student session in localStorage
    await page.goto('/')
    await page.evaluate(() => {
      localStorage.setItem(
        'kntu_user',
        JSON.stringify({
          username: 'student',
          name: 'دانشجو نمونه',
          role: 'student',
          token: 'mock-token',
        })
      )
    })
    await page.reload()

    const enterAppBtn = page.locator('[data-testid="landing-login-btn"]')
    await expect(enterAppBtn).toContainText('ورود به پنل کاربری')

    // Clicking it takes the student to /chat
    await enterAppBtn.click()
    await page.waitForURL('**/chat')
    expect(page.url()).toContain('/chat')
  })
})
