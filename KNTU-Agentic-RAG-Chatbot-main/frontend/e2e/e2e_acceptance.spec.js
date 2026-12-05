import { test, expect } from '@playwright/test'
import { installMocks } from './phase5_mocks.js'

// =============================================================================
// Phase 15.1: Product QA & E2E Acceptance Suite
// Covers:
//  - Roles: student, education officer (admin), supervisor
//  - Hamburger navigation on mobile (360px), tablet (768px), and desktop (1280px)
//  - Phase 13 Acceptance: Landing page, login redirection, ?next=, top-right button
//  - Phase 14 Acceptance: Ingestion wizard entry, intro page, stepper flow, role gate
// =============================================================================

test.describe('Phase 15 — Product QA & Acceptance Suite', () => {
  test.beforeEach(async ({ page }) => {
    // The acceptance suite must stay deterministic with the backend offline:
    // auth, ingestion, chat, and admin endpoints all come from the shared stubs.
    await installMocks(page)
    // Clear localStorage before each test run
    await page.goto('/')
    await page.evaluate(() => localStorage.clear())
  })

  // ---------------------------------------------------------------------------
  // 1. Role-based Route Protection & Access Control (14.2 / 15.1)
  // ---------------------------------------------------------------------------
  test('Role Gate: Student is forbidden from accessing the Ingestion Wizard', async ({
    page,
  }) => {
    // Log in as student
    await page.goto('/login')
    await page.fill('[data-testid="login-username-input"]', 'student')
    await page.fill('[data-testid="login-password-input"]', 'student123')
    await page.check('[data-testid="login-terms-checkbox"]')
    await page.click('[data-testid="login-submit-button"]')
    await page.waitForURL('**/chat')

    // Attempt direct navigation to officer ingestion routes
    await page.goto('/officer/ingest')
    // Student must be bounced back to their dashboard or chat (role-based bounce)
    await page.waitForURL((url) => !url.pathname.includes('/officer/ingest'))
    expect(page.url()).not.toContain('/officer/ingest')
  })

  test('Role Gate: Education Officer can access /officer/ingest and Intro Page', async ({
    page,
  }) => {
    // Log in as admin (education officer)
    await page.goto('/login')
    await page.fill('[data-testid="login-username-input"]', 'admin')
    await page.fill('[data-testid="login-password-input"]', 'admin123')
    await page.check('[data-testid="login-terms-checkbox"]')
    await page.click('[data-testid="login-submit-button"]')
    await page.waitForURL('**/admin')

    // Navigate to /officer/ingest
    await page.goto('/officer/ingest')
    await expect(
      page.getByRole('heading', { level: 1, name: 'بارگذاری آیین‌نامه' })
    ).toBeVisible()
    await expect(page.getByTestId('ingest-start-cta')).toBeVisible()
    await expect(page.getByTestId('ingest-start-cta')).toContainText('شروع فرایند بارگذاری')
  })

  // ---------------------------------------------------------------------------
  // 2. Hamburger Drawer Responsiveness & RTL drawer slide (12.3 / 15.1)
  // ---------------------------------------------------------------------------
  test('Hamburger menu functions with drawer opening, nav items, and escape/outside close', async ({
    page,
  }) => {
    // Log in as admin
    await page.goto('/login')
    await page.fill('[data-testid="login-username-input"]', 'admin')
    await page.fill('[data-testid="login-password-input"]', 'admin123')
    await page.check('[data-testid="login-terms-checkbox"]')
    await page.click('[data-testid="login-submit-button"]')
    await page.waitForURL('**/admin')

    // At < lg the top-bar hamburger opens the overlay drawer; at lg+ the
    // desktop sidebar is the primary navigation (the hamburger is hidden).
    const viewport = page.viewportSize()
    if (viewport.width < 1024) {
      // Find and click the hamburger toggle button
      const hamburgerBtn = page.getByRole('button', { name: 'باز کردن منوی ناوبری' })
      await expect(hamburgerBtn).toBeVisible()
      await hamburgerBtn.click()

      // NavDrawer must appear
      const drawer = page.locator('#app-nav-drawer')
      await expect(drawer).toHaveAttribute('aria-hidden', 'false')
      await expect(drawer).toBeVisible()

      // Must contain officer items including 'بارگذاری آیین‌نامه'
      await expect(drawer.getByRole('link', { name: 'بارگذاری آیین‌نامه' })).toBeVisible()
      await expect(drawer.getByRole('link', { name: 'مدیریت اسناد' })).toBeVisible()

      // Press Escape to close
      await page.keyboard.press('Escape')
      await expect(drawer).toHaveAttribute('aria-hidden', 'true')
    } else {
      const sidebar = page.getByRole('complementary', { name: 'ناوبری کناری' })
      await expect(sidebar).toBeVisible()
      await expect(sidebar.getByRole('link', { name: 'بارگذاری آیین‌نامه' })).toBeVisible()
      await expect(sidebar.getByRole('link', { name: 'مدیریت اسناد' })).toBeVisible()
    }
  })

  // ---------------------------------------------------------------------------
  // 3. Wizard Flow: Start button transitions from Intro to Wizard Step 1 (14.2 / 14.5)
  // ---------------------------------------------------------------------------
  test('Ingestion flow: Intro page "Start" leads to Wizard Step 1 dropzone', async ({
    page,
  }) => {
    // Log in as admin
    await page.goto('/login')
    await page.fill('[data-testid="login-username-input"]', 'admin')
    await page.fill('[data-testid="login-password-input"]', 'admin123')
    await page.check('[data-testid="login-terms-checkbox"]')
    await page.click('[data-testid="login-submit-button"]')
    await page.waitForURL('**/admin')

    // Go to intro page
    await page.goto('/officer/ingest')
    const startBtn = page.getByTestId('ingest-start-cta')
    await startBtn.click()

    // Must arrive at wizard
    await page.waitForURL(/\/officer\/ingest\/wizard/)
    // Timeline / Stepper must be visible
    const stepper = page.locator('nav[aria-label="مراحل پیشرفت"]')
    await expect(stepper).toBeVisible()
    await expect(stepper.getByRole('button', { name: /بارگذاری و تبدیل PDF/ })).toBeVisible()
    await expect(stepper.getByRole('button', { name: /بازبینی ساختار درختی/ })).toBeVisible()
    await expect(stepper.getByRole('button', { name: /تأیید و انتشار/ })).toBeVisible()

    // Dropzone must be visible
    await expect(
      page.getByRole('button', { name: 'انتخاب فایل PDF آیین‌نامه' })
    ).toBeVisible()
  })
})
