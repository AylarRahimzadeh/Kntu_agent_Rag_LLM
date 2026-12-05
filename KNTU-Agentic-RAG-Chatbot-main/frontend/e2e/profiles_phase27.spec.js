import { test, expect } from '@playwright/test'

// Roadmap 2.7 — /profile and /admin/profile.
// Every auth/memory/admin endpoint is stubbed so the suite can cover URL-backed
// sections, role-aware identity editing, grouped memory with source/why,
// searchable saved answers, the local strength meter, the admin access matrix
// and independent loading/empty/error states.

const student = {
  username: 'student',
  name: 'سارا محمدی',
  role: 'student',
  token: 'test-token',
  email: 's.mohammadi@kntu.ac.ir',
  id_code: '40123456',
  faculty: 'دانشکده مهندسی کامپیوتر',
  last_login_at: '2026-10-29T08:15:00',
  terms_accepted_at: '2026-10-20T10:30:00',
}

const superAdmin = {
  username: 'supervisor',
  name: 'مدیر سامانه',
  role: 'admin',
  admin_level: 'super',
  token: 'test-token',
  email: 'supervisor@kntu.ac.ir',
  id_code: '9001',
  faculty: 'معاونت آموزشی',
  last_login_at: '2026-10-30T07:45:00',
}

const facultyAdmin = {
  username: 'faculty1',
  name: 'مسئول دانشکده',
  role: 'admin',
  admin_level: 'faculty',
  token: 'test-token',
  email: 'faculty1@kntu.ac.ir',
  id_code: '9002',
  faculty: 'دانشکده علوم ریاضی',
  last_login_at: '2026-10-28T12:00:00',
}

const baseFacts = [
  {
    id: 1,
    username: 'student',
    key: 'student.term',
    value: 'ترم ۵',
    source: 'admin',
    expires_term: '1405-1',
    updated_at: '2026-10-01T10:00:00',
  },
  {
    id: 2,
    username: 'student',
    key: 'student.major',
    value: 'مهندسی کامپیوتر',
    source: 'admin',
    expires_term: null,
    updated_at: '2026-10-02T10:00:00',
  },
  {
    id: 3,
    username: 'student',
    key: 'course.math2',
    value: 'ریاضی ۲ — استاد رضایی',
    source: 'inferred',
    expires_term: '1405-2',
    updated_at: '2026-10-12T09:00:00',
  },
  {
    id: 4,
    username: 'student',
    key: 'preference.study_time',
    value: 'مطالعه در ساعات شب',
    source: 'declared',
    expires_term: null,
    updated_at: '2026-10-18T21:00:00',
  },
]

const baseAnswers = [
  {
    id: 11,
    username: 'student',
    question: 'شرایط مشروطی در مقطع کارشناسی چیست؟',
    answer: 'اگر معدل ترم کمتر از **۱۲** باشد، دانشجو مشروط محسوب می‌شود.\n\nبرای جزئیات به مادهٔ ۱۵ مراجعه کنید.',
    sources: [
      {
        regulation_title: 'آیین‌نامهٔ آموزشی دورهٔ کارشناسی',
        regulation_year: 1403,
        doc_version: 'v3',
      },
    ],
    doc_version: 'v3',
    created_at: '2026-10-15T11:20:00',
  },
  {
    id: 12,
    username: 'student',
    question: 'مهلت حذف اضطراری درس کدام است؟',
    answer: 'حذف اضطراری تا پایان هفتهٔ سیزدهم امکان‌پذیر است.',
    sources: [
      {
        regulation_title: 'آیین‌نامهٔ آموزشی دورهٔ کارشناسی',
        regulation_year: 1403,
      },
    ],
    doc_version: null,
    created_at: '2026-10-20T14:00:00',
  },
]

const baseActivity = {
  username: superAdmin.username,
  question_count: 4,
  last_login_at: superAdmin.last_login_at,
  joined: '1402-07-01',
  events: [
    {
      id: 'message-1',
      type: 'question',
      title: 'شرایط مهمانی و انتقالی چیست؟',
      detail: 'گفتگو با دستیار',
      ts: '2026-10-30T07:50:00',
    },
    {
      id: 'message-2',
      type: 'question',
      title: 'مهلت اعتراض به نمره',
      detail: 'گفتگو با دستیار',
      ts: '2026-10-29T18:10:00',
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

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

async function installMocks(page, options = {}) {
  const state = {
    user: { ...(options.user || student) },
    facts: (options.facts ?? baseFacts).map((item) => ({ ...item })),
    answers: (options.answers ?? baseAnswers).map((item) => ({ ...item })),
    activity: options.activity ?? baseActivity,
    patches: [],
    passwords: [],
    deletedFacts: [],
    cleared: 0,
    deletedAnswers: [],
    factsFail: Boolean(options.factsFail),
    answersFail: Boolean(options.answersFail),
    activityFail: Boolean(options.activityFail),
    meFail: Boolean(options.meFail),
    passwordFail: Boolean(options.passwordFail),
    factsDelay: options.factsDelay ?? 0,
    answersDelay: options.answersDelay ?? 0,
    activityDelay: options.activityDelay ?? 0,
  }

  await page.addInitScript(
    (user) => localStorage.setItem('kntu_user', JSON.stringify(user)),
    state.user
  )

  await page.route('**/api/auth/me', async (route) => {
    const method = route.request().method()
    if (method === 'GET') {
      if (options.meDelay) await sleep(options.meDelay)
      if (state.meFail) return json(route, 500, { detail: 'me error' })
      return json(route, 200, state.user)
    }
    if (method === 'PATCH') {
      const body = route.request().postDataJSON()
      state.patches.push(body)
      state.user = { ...state.user, ...body, token: state.user.token }
      return json(route, 200, state.user)
    }
    return json(route, 405, { detail: 'method not allowed' })
  })

  await page.route('**/api/auth/facts**', async (route) => {
    const method = route.request().method()
    const parts = new URL(route.request().url()).pathname.split('/').filter(Boolean)
    const id = parts[3] ? Number(parts[3]) : null
    if (state.factsDelay) await sleep(state.factsDelay)
    if (method === 'GET' && id == null) {
      if (state.factsFail) return json(route, 500, { detail: 'facts error' })
      return json(route, 200, state.facts)
    }
    if (method === 'DELETE' && id == null) {
      const before = state.facts.length
      state.facts = state.facts.filter((item) => item.source === 'admin')
      state.cleared += before - state.facts.length
      return json(route, 200, { message: `${before - state.facts.length} مورد از حافظه پاک شد` })
    }
    if (method === 'DELETE' && id != null) {
      const target = state.facts.find((item) => item.id === id)
      if (!target || target.source === 'admin') {
        return json(route, 400, { detail: 'امکان حذف این مورد وجود ندارد' })
      }
      state.deletedFacts.push(id)
      state.facts = state.facts.filter((item) => item.id !== id)
      return json(route, 200, { message: 'مورد با موفقیت حذف شد' })
    }
    if (method === 'POST') {
      const body = route.request().postDataJSON()
      const created = {
        id: 90 + state.facts.length,
        username: state.user.username,
        key: body.key,
        value: body.value,
        source: body.source || 'declared',
        expires_term: body.expires_term || null,
        updated_at: '2026-10-30T09:00:00',
      }
      state.facts.push(created)
      return json(route, 200, created)
    }
    return json(route, 405, { detail: 'method not allowed' })
  })

  await page.route('**/api/auth/saved-answers**', async (route) => {
    const method = route.request().method()
    const parts = new URL(route.request().url()).pathname.split('/').filter(Boolean)
    const id = parts[3] ? Number(parts[3]) : null
    if (state.answersDelay) await sleep(state.answersDelay)
    if (method === 'GET' && id == null) {
      if (state.answersFail) return json(route, 500, { detail: 'saved error' })
      return json(route, 200, state.answers)
    }
    if (method === 'DELETE' && id != null) {
      state.deletedAnswers.push(id)
      state.answers = state.answers.filter((item) => item.id !== id)
      return json(route, 200, { message: 'پاسخ از لیست نشان‌شده‌ها حذف شد' })
    }
    return json(route, 200, {})
  })

  await page.route('**/api/auth/change-password', async (route) => {
    const body = route.request().postDataJSON()
    if (state.passwordFail) {
      return json(route, 400, { detail: 'گذرواژه فعلی نادرست است' })
    }
    state.passwords.push(body)
    return json(route, 200, { message: 'گذرواژه با موفقیت تغییر کرد' })
  })

  await page.route('**/api/admin/users/*/activity**', async (route) => {
    if (state.activityDelay) await sleep(state.activityDelay)
    if (state.activityFail) return json(route, 500, { detail: 'activity error' })
    return json(route, 200, state.activity)
  })

  return state
}

async function openStudent(page, query = '') {
  await page.goto(`/profile${query}`)
  await expect(page.getByTestId('profile-nav-identity')).toBeVisible()
}

async function openAdmin(page, query = '') {
  await page.goto(`/admin/profile${query}`)
  await expect(page.getByTestId('profile-nav-identity')).toBeVisible()
}

test.describe('Roadmap 2.7 — student profile', () => {
  test('section navigation is URL-backed and survives refresh and back/forward', async ({ page }) => {
    await installMocks(page)
    await openStudent(page, '?section=identity')

    await expect(page.getByTestId('profile-section-identity')).toBeVisible()

    await page.getByTestId('profile-nav-memory').click()
    await expect(page).toHaveURL(/section=memory/)
    await expect(page.getByTestId('profile-memory')).toBeVisible()

    await page.reload()
    await expect(page.getByTestId('profile-memory')).toBeVisible()

    await page.goBack()
    await expect(page).toHaveURL(/section=identity/)
    await expect(page.getByTestId('profile-section-identity')).toBeVisible()

    await page.goForward()
    await expect(page.getByTestId('profile-memory')).toBeVisible()

    await page.getByTestId('profile-nav-security').click()
    await expect(page).toHaveURL(/section=security/)
    await expect(page.getByTestId('profile-section-security')).toBeVisible()
  })

  test('identity shows academic fields as read-only and edits only the name', async ({ page }) => {
    const state = await installMocks(page)
    await openStudent(page)

    await expect(page.getByTestId('profile-name')).toHaveText('سارا محمدی')
    await expect(page.getByText('40123456')).toBeVisible()
    await expect(page.getByText('دانشکده مهندسی کامپیوتر')).toBeVisible()
    await expect(page.getByText('s.mohammadi@kntu.ac.ir')).toBeVisible()
    await expect(page.getByText('مالکیت اداره آموزش')).toBeVisible()

    // Academic inputs never become editable for a student.
    await expect(page.getByTestId('identity-email-input')).toHaveCount(0)
    await expect(page.getByTestId('identity-idcode-input')).toHaveCount(0)

    await page.getByTestId('identity-edit-name').click()
    await page.getByTestId('identity-name-input').fill('سارا محمدی‌نژاد')
    await page.getByTestId('identity-name-save').click()

    await expect(page.getByTestId('profile-name')).toHaveText('سارا محمدی‌نژاد')
    expect(state.patches).toHaveLength(1)
    expect(state.patches[0]).toEqual({ name: 'سارا محمدی‌نژاد' })
  })

  test('memory groups by key, explains the source and deletes with ConfirmDialog', async ({
    page,
  }) => {
    const state = await installMocks(page)
    await openStudent(page, '?section=memory')

    await expect(page.getByTestId('memory-group-student')).toBeVisible()
    await expect(page.getByTestId('memory-group-course')).toBeVisible()
    await expect(page.getByTestId('memory-group-preference')).toBeVisible()

    await expect(page.getByText('ثبت‌شده توسط مدیر').first()).toBeVisible()
    await expect(page.getByText('از گفتگو استنباط شده').first()).toBeVisible()
    await expect(page.getByText('خودتان اعلام کرده‌اید').first()).toBeVisible()
    await expect(page.getByTestId('fact-why-3')).toContainText('چرا این را می‌داند؟')

    // Admin-owned row has no delete button.
    await expect(page.getByTestId('fact-delete-1')).toHaveCount(0)
    await expect(page.getByTestId('fact-delete-3')).toBeVisible()

    await page.getByTestId('fact-delete-3').click()
    await expect(page.getByRole('dialog')).toContainText('حذف از حافظهٔ دانشجو')
    await page.getByRole('button', { name: 'حذف مورد' }).click()
    await expect(page.getByTestId('fact-item-3')).toHaveCount(0)
    await expect(page.getByTestId('memory-result')).toContainText('حذف شد')
    expect(state.deletedFacts).toEqual([3])

    // Clear-all explains that admin facts are preserved.
    await page.getByTestId('memory-clear-all').click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText('ثبت‌شده توسط مدیر آموزش دست‌نخورده می‌مانند')
    await dialog.getByRole('button', { name: 'پاک‌سازی حافظه' }).click()

    await expect(page.getByTestId('fact-item-1')).toBeVisible()
    await expect(page.getByTestId('fact-item-2')).toBeVisible()
    await expect(page.getByTestId('fact-item-4')).toHaveCount(0)
    expect(state.cleared).toBe(1)
  })

  test('saved answers support search, modal reading and confirmed deletion', async ({ page }) => {
    const state = await installMocks(page)
    await openStudent(page, '?section=saved')

    await expect(page.getByTestId('saved-item-11')).toBeVisible()
    await expect(page.getByTestId('saved-item-12')).toBeVisible()

    await page.getByTestId('saved-search').fill('مشروطی')
    await expect(page.getByTestId('saved-item-11')).toBeVisible()
    await expect(page.getByTestId('saved-item-12')).toHaveCount(0)

    await page.getByTestId('saved-search').fill('')
    await page.getByTestId('saved-open-11').click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText('شرایط مشروطی')
    await expect(dialog).toContainText('مادهٔ ۱۵')
    await expect(dialog).toContainText('آیین‌نامهٔ آموزشی دورهٔ کارشناسی')
    await page.getByRole('button', { name: 'بستن پاسخ' }).click()

    await page.getByTestId('saved-delete-12').click()
    const deleteDialog = page.getByRole('dialog')
    await expect(deleteDialog).toContainText('حذف پاسخ ذخیره‌شده')
    await deleteDialog.getByRole('button', { name: 'حذف پاسخ', exact: true }).click()
    await expect(page.getByTestId('saved-item-12')).toHaveCount(0)
    expect(state.deletedAnswers).toEqual([12])
  })

  test('security validates inline, shows a strength meter and reports backend errors', async ({
    page,
  }) => {
    const state = await installMocks(page)
    await openStudent(page, '?section=security')

    await expect(page.getByTestId('student-password-strength')).toBeVisible()
    await expect(page.getByText('در این نسخه در دسترس نیست')).toBeVisible()

    await page.getByTestId('student-password-submit').click()
    await expect(page.getByTestId('student-password-current-error')).toBeVisible()

    await page.getByTestId('student-password-current').fill('student123')
    await page.getByTestId('student-password-new').fill('abcd')
    await page.getByTestId('student-password-confirm').fill('abcd')
    await expect(page.getByTestId('student-password-strength')).toHaveAttribute('data-score', '0')
    await page.getByTestId('student-password-submit').click()
    await expect(page.getByTestId('student-password-next-error')).toContainText('حداقل ۸')

    await page.getByTestId('student-password-new').fill('StrongPass1!')
    await page.getByTestId('student-password-confirm').fill('StrongPass2!')
    await expect(page.getByTestId('student-password-strength')).toHaveAttribute('data-score', '4')
    await page.getByTestId('student-password-submit').click()
    await expect(page.getByTestId('student-password-confirm-error')).toContainText('مطابقت ندارد')

    await page.getByTestId('student-password-confirm').fill('StrongPass1!')
    await page.getByTestId('student-password-submit').click()
    await expect(page.getByTestId('student-password-current')).toHaveValue('')
    expect(state.passwords).toEqual([
      { current_password: 'student123', new_password: 'StrongPass1!' },
    ])

    state.passwordFail = true
    await page.getByTestId('student-password-current').fill('student123')
    await page.getByTestId('student-password-new').fill('AnotherPass1!')
    await page.getByTestId('student-password-confirm').fill('AnotherPass1!')
    await page.getByTestId('student-password-submit').click()
    await expect(page.getByTestId('student-password-backend-error')).toContainText(
      'گذرواژه فعلی نادرست است'
    )
  })

  test('memory and saved answers expose independent empty/error/loading states', async ({ page }) => {
    const state = await installMocks(page, {
      factsFail: true,
      answers: [],
      factsDelay: 800,
    })
    await openStudent(page, '?section=identity')

    // Identity is unaffected by a broken memory endpoint.
    await expect(page.getByTestId('profile-name')).toHaveText('سارا محمدی')

    await page.getByTestId('profile-nav-memory').click()
    await expect(page.getByTestId('memory-loading')).toBeVisible()
    await expect(page.getByTestId('memory-error')).toBeVisible()
    await expect(page.getByTestId('memory-retry')).toBeVisible()

    state.factsFail = false
    await page.getByTestId('memory-retry').click()
    await expect(page.getByTestId('memory-group-student')).toBeVisible()

    await page.getByTestId('profile-nav-saved').click()
    await expect(page.getByText('هنوز پاسخی ذخیره نکرده‌اید')).toBeVisible()
  })
})

test.describe('Roadmap 2.7 — admin profile', () => {
  test('super-admin edits every administrative field', async ({ page }) => {
    const state = await installMocks(page, { user: superAdmin })
    await openAdmin(page)

    await expect(page.getByTestId('profile-name')).toHaveText('مدیر سامانه')
    await expect(
      page.getByTestId('profile-section-identity').getByText('مدیر کل سامانه').first()
    ).toBeVisible()

    await page.getByTestId('identity-edit').click()
    await page.getByTestId('identity-name-input').fill('مدیر کل آموزش')
    await page.getByTestId('identity-email-input').fill('new-super@kntu.ac.ir')
    await page.getByTestId('identity-idcode-input').fill('9010')
    await page.getByTestId('identity-faculty-input').fill('معاونت آموزش')
    await page.getByTestId('identity-save').click()

    await expect(page.getByTestId('profile-name')).toHaveText('مدیر کل آموزش')
    expect(state.patches).toHaveLength(1)
    expect(state.patches[0]).toEqual({
      name: 'مدیر کل آموزش',
      email: 'new-super@kntu.ac.ir',
      id_code: '9010',
      faculty: 'معاونت آموزش',
    })
  })

  test('faculty-admin edits only the name and sees locked fields', async ({ page }) => {
    const state = await installMocks(page, { user: facultyAdmin })
    await openAdmin(page)

    await expect(page.getByTestId('profile-name')).toHaveText('مسئول دانشکده')
    await expect(page.getByText('فقط نام نمایشی در اختیار شماست')).toBeVisible()

    await page.getByTestId('identity-edit').click()
    await expect(page.getByTestId('identity-name-input')).toBeVisible()
    await expect(page.getByTestId('identity-email-input')).toHaveCount(0)
    await expect(page.getByTestId('identity-idcode-input')).toHaveCount(0)
    await expect(page.getByText('فقط توسط مدیر کل سامانه قابل تغییر')).toBeVisible()

    await page.getByTestId('identity-name-input').fill('مسئول آموزش ریاضی')
    await page.getByTestId('identity-save').click()
    expect(state.patches).toEqual([{ name: 'مسئول آموزش ریاضی' }])
  })

  test('access matrix reflects the tier and activity log loads from the existing endpoint', async ({
    page,
  }) => {
    await installMocks(page, { user: superAdmin })
    await openAdmin(page, '?section=access')

    await expect(page.getByTestId('access-matrix')).toBeVisible()
    await expect(page.getByLabel('مدیر کل: تنظیمات سامانه مجاز')).toBeVisible()
    await expect(page.getByLabel('مسئول دانشکده: تنظیمات سامانه غیرمجاز')).toBeVisible()
    await expect(page.getByText('تنظیمات سامانه').first()).toBeVisible()

    await page.getByTestId('profile-nav-activity').click()
    await expect(page.getByTestId('activity-list')).toBeVisible()
    await expect(page.getByTestId('activity-item-message-1')).toContainText(
      'شرایط مهمانی و انتقالی چیست؟'
    )
    await expect(page.getByTestId('activity-item-message-2')).toContainText('مهلت اعتراض به نمره')
  })

  test('faculty matrix denies super-only settings', async ({ page }) => {
    await installMocks(page, { user: facultyAdmin })
    await openAdmin(page, '?section=access')

    await expect(page.getByTestId('access-matrix')).toBeVisible()
    await expect(page.getByLabel('مسئول دانشکده: تنظیمات سامانه غیرمجاز')).toBeVisible()
    await expect(page.getByText('شما: مسئول آموزش دانشکده')).toBeVisible()
  })

  test('activity and identity expose independent loading/empty/error states', async ({ page }) => {
    const state = await installMocks(page, {
      user: superAdmin,
      activity: { ...baseActivity, question_count: 0, events: [] },
      activityFail: true,
      meFail: true,
      activityDelay: 800,
    })
    await openAdmin(page)

    // Identity still renders from the cached session while /auth/me fails.
    await expect(page.getByTestId('identity-error')).toBeVisible()
    await expect(page.getByTestId('profile-name')).toHaveText('مدیر سامانه')

    await page.getByTestId('profile-nav-activity').click()
    await expect(page.getByTestId('activity-loading')).toBeVisible()
    await expect(page.getByTestId('activity-error')).toBeVisible()

    state.activityFail = false
    await page.getByTestId('activity-retry').click()
    await expect(page.getByText('فعالیتی ثبت نشده است')).toBeVisible()

    await page.getByTestId('profile-nav-security').click()
    await expect(page.getByTestId('admin-password-form')).toBeVisible()
  })
})

test.describe('Roadmap 2.7 — responsive', () => {
  test('no horizontal overflow at 360/768/1024/1280/1440', async ({ page }) => {
    await installMocks(page)
    for (const width of [360, 768, 1024, 1280, 1440]) {
      await page.setViewportSize({ width, height: 900 })
      for (const section of ['identity', 'memory', 'saved', 'security']) {
        await page.goto(`/profile?section=${section}`)
        await expect(page.getByTestId(`profile-nav-${section}`)).toBeVisible()
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth - document.documentElement.clientWidth
        )
        expect(overflow, `student ${section} at ${width}px`).toBeLessThanOrEqual(1)
      }
    }

    await installMocks(page, { user: superAdmin })
    for (const width of [360, 768, 1024, 1280, 1440]) {
      await page.setViewportSize({ width, height: 900 })
      for (const section of ['identity', 'access', 'activity', 'security']) {
        await page.goto(`/admin/profile?section=${section}`)
        await expect(page.getByTestId(`profile-nav-${section}`)).toBeVisible()
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth - document.documentElement.clientWidth
        )
        expect(overflow, `admin ${section} at ${width}px`).toBeLessThanOrEqual(1)
      }
    }
  })
})
