import { test, expect } from '@playwright/test'

// Roadmap 3.2 — /officer/ingest/wizard.
// Only the ingestion endpoints the wizard actually calls are stubbed; every
// screen is driven by those responses, never by fixture text baked into the UI.
const current = {
  username: 'supervisor',
  name: 'مدیر سامانه',
  role: 'admin',
  admin_level: 'super',
  token: 'test-token',
}

const metadata = {
  regulation_title: 'آیین‌نامه آموزشی دوره کارشناسی',
  regulation_year: 1404,
  approval_date: '1404/02/15',
  issued_by: 'شورای آموزشی دانشگاه',
  is_current: true,
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
const clone = (value) => JSON.parse(JSON.stringify(value))

function json(route, status, body) {
  return route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  })
}

function makeTree(approved = false) {
  return {
    id: 'job_21-root',
    title: 'آیین‌نامه آموزشی دوره کارشناسی',
    type: 'Document',
    depth: 0,
    content: '',
    warnings: [],
    children: [
      {
        id: 'job_21-node-0001',
        title: 'فصل اول — مقررات عمومی',
        type: 'Heading',
        heading_level: 1,
        depth: 1,
        content: '',
        warnings: [],
        review_approved: false,
        children: [
          {
            id: 'job_21-node-0002',
            title: 'ماده ۱ — شرایط عمومی',
            type: 'Heading',
            heading_level: 2,
            depth: 2,
            is_article: true,
            legal_type: 'article',
            legal_number: '1',
            legal_source: 'heading',
            review_approved: approved,
            direct_tokens: 34,
            content: 'دانشجو باید دارای مدرک دیپلم و شرایط عمومی ثبت‌نام باشد.',
            breadcrumb: 'آیین‌نامه › فصل اول › ماده ۱',
            warnings: [],
            chunks: [
              {
                chunk_id: 'job_21-node-0002-c1',
                text: 'دانشجو باید دارای مدرک دیپلم و شرایط عمومی ثبت‌نام باشد.',
                rule: 'normal',
                token_count: 34,
                approximate: true,
              },
            ],
            children: [],
          },
          {
            id: 'job_21-node-0003',
            title: 'ماده ۲ — ثبت‌نام',
            type: 'Heading',
            heading_level: 2,
            depth: 2,
            is_article: true,
            legal_type: 'article',
            legal_number: '2',
            legal_source: 'heading',
            review_approved: approved,
            direct_tokens: 22,
            content: 'ثبت‌نام در هر نیمسال طبق تقویم آموزشی انجام می‌شود.',
            breadcrumb: 'آیین‌نامه › فصل اول › ماده ۲',
            warnings: [
              {
                type: 'article_number_gap',
                message: 'بین ماده ۲ و ماده بعدی فاصله شماره‌گذاری وجود دارد.',
                line: 18,
              },
            ],
            chunks: [],
            children: [],
          },
          {
            id: 'job_21-node-0004',
            title: 'تبصره ۱ — مهلت ثبت‌نام',
            type: 'Heading',
            heading_level: 3,
            depth: 3,
            is_note: true,
            legal_type: 'note',
            legal_number: '1',
            legal_source: 'text_line',
            review_approved: approved,
            direct_tokens: 18,
            content: 'مهلت ثبت‌نام با نظر معاونت آموزشی قابل تمدید است.',
            breadcrumb: 'آیین‌نامه › فصل اول › ماده ۲ › تبصره ۱',
            warnings: [],
            chunks: [],
            children: [],
          },
        ],
      },
    ],
  }
}

function makePreview({ approved = false } = {}) {
  return {
    job_id: 21,
    status: 'REVIEWING',
    current_step: 2,
    original_filename: 'regulation-1404.pdf',
    markdown: '# آیین‌نامه آموزشی\n\n## ماده ۱\nدانشجو باید دارای مدرک دیپلم باشد.',
    tree: makeTree(approved),
    summary: {
      total_nodes: 5,
      articles_count: 2,
      notes_count: 1,
      chunks_count: 3,
      tables_count: 0,
      warnings_count: 2,
      warnings: [
        {
          type: 'article_number_gap',
          message: 'بین ماده ۲ و ماده بعدی فاصله شماره‌گذاری وجود دارد.',
          line: 18,
        },
        {
          type: 'note_without_article_parent',
          message: 'تبصره ۱ رابطه مستقیم با ماده دارد اما بازبینی شود.',
          line: 24,
        },
      ],
      chunks_approximate: true,
      tokens_approximate: true,
      text_coverage_ok: true,
    },
    metadata,
    metadata_confirmed: true,
    metadata_warning: null,
    metadata_candidates: {
      date_candidates: [],
      year_candidates: [],
      title_candidates: [],
    },
    review_summary: { total: 3, approved: approved ? 3 : 0, pending: approved ? 0 : 3 },
  }
}

function collectReviewable(node, out = []) {
  if (!node) return out
  if (node.is_article || node.is_note) out.push(node)
  for (const child of node.children || []) collectReviewable(child, out)
  return out
}

function findNode(node, nodeId) {
  if (!node) return null
  if (node.id === nodeId) return node
  for (const child of node.children || []) {
    const found = findNode(child, nodeId)
    if (found) return found
  }
  return null
}

function refreshReviewSummary(preview) {
  const list = collectReviewable(preview.tree)
  const approved = list.filter((node) => node.review_approved).length
  preview.review_summary = { total: list.length, approved, pending: list.length - approved }
}

async function installMocks(page, options = {}) {
  const state = {
    job: {
      id: 21,
      original_filename: 'regulation-1404.pdf',
      status: 'REVIEWING',
      current_step: 2,
      metadata,
      metadata_confirmed: true,
      metadata_warning: null,
      doc_id: null,
      md_sha256: 'f'.repeat(64),
      created_at: '2026-10-30T08:00:00',
      updated_at: '2026-10-30T08:05:00',
    },
    preview: makePreview({ approved: Boolean(options.allApproved) }),
    failJob: Boolean(options.failJob),
    failPreview: Boolean(options.failPreview),
    delayJob: options.delayJob || 0,
    delayPreview: options.delayPreview || 0,
    delayUpload: options.delayUpload || 0,
    delayNode: options.delayNode || 0,
    calls: { create: 0, cancel: 0, approve: 0, review: 0, node: 0, metadata: 0 },
    uploads: [],
  }

  await page.addInitScript(
    (user) => localStorage.setItem('kntu_user', JSON.stringify(user)),
    current,
  )
  await page.route('**/api/auth/me', (route) => json(route, 200, current))

  await page.route('**/api/ingestion/**', async (route) => {
    const request = route.request()
    const method = request.method()
    const path = new URL(request.url()).pathname
    const body = (() => {
      try {
        return request.postDataJSON() || {}
      } catch {
        return {}
      }
    })()

    if (path === '/api/ingestion/jobs' && method === 'GET') {
      return json(route, 200, [state.job])
    }

    if (path === '/api/ingestion/jobs' && method === 'POST') {
      state.calls.create += 1
      if (state.delayUpload) await sleep(state.delayUpload)
      state.job = {
        ...state.job,
        id: 99,
        original_filename: 'fresh-regulation.pdf',
        status: 'CONVERTED',
        current_step: 1,
        doc_id: null,
      }
      state.preview.job_id = 99
      state.preview.status = 'CONVERTED'
      return json(route, 200, state.job)
    }

    const match = path.match(/^\/api\/ingestion\/jobs\/(\d+)(?:\/(.*))?$/)
    if (!match) return json(route, 404, { detail: 'not mocked' })
    const [, jobId, rest = ''] = match

    if (!rest && method === 'GET') {
      if (state.delayJob) await sleep(state.delayJob)
      if (state.failJob) return json(route, 500, { detail: 'job unavailable' })
      return json(route, 200, { ...state.job, id: Number(jobId) })
    }

    if (rest === 'preview' && method === 'GET') {
      if (state.delayPreview) await sleep(state.delayPreview)
      if (state.failPreview) return json(route, 500, { detail: 'preview unavailable' })
      return json(route, 200, state.preview)
    }

    if (rest === 'metadata' && method === 'PUT') {
      state.calls.metadata += 1
      state.preview.metadata = {
        ...state.preview.metadata,
        ...body,
        regulation_year: body.regulation_year,
      }
      state.preview.metadata_confirmed = true
      state.job.metadata = state.preview.metadata
      state.job.metadata_confirmed = true
      return json(route, 200, state.preview)
    }

    if (rest.startsWith('nodes/') && method === 'PUT') {
      state.calls.node += 1
      if (state.delayNode) await sleep(state.delayNode)
      const nodeId = rest.slice('nodes/'.length)
      const node = findNode(state.preview.tree, nodeId)
      if (node) {
        node.title = body.title ?? node.title
        node.content = body.content ?? node.content
        node.review_approved = false
      }
      refreshReviewSummary(state.preview)
      return json(route, 200, state.preview)
    }

    if (rest.startsWith('nodes/') && method === 'DELETE') {
      const nodeId = rest.slice('nodes/'.length)
      const strip = (node) => {
        if (!node) return node
        node.children = (node.children || []).filter((child) => child.id !== nodeId)
        node.children.forEach(strip)
        return node
      }
      strip(state.preview.tree)
      refreshReviewSummary(state.preview)
      return json(route, 200, state.preview)
    }

    if (rest === 'review' && method === 'POST') {
      state.calls.review += 1
      for (const nodeId of body.node_ids || []) {
        const node = findNode(state.preview.tree, nodeId)
        if (node) node.review_approved = Boolean(body.approved)
      }
      refreshReviewSummary(state.preview)
      return json(route, 200, state.preview)
    }

    if (rest === 'approve' && method === 'POST') {
      state.calls.approve += 1
      state.job = { ...state.job, status: 'INDEXED', current_step: 3, doc_id: 'local-77' }
      state.preview.status = 'INDEXED'
      return json(route, 200, state.job)
    }

    if (rest === 'cancel' && method === 'POST') {
      state.calls.cancel += 1
      state.job = { ...state.job, status: 'CANCELLED' }
      return json(route, 200, state.job)
    }

    return json(route, 404, { detail: 'not mocked' })
  })

  return state
}

async function openJob(page, jobId = 21, query = true) {
  const url = query
    ? `/officer/ingest/wizard?job_id=${jobId}`
    : `/officer/ingest/wizard/${jobId}`
  await page.goto(url, { waitUntil: 'domcontentloaded' })
  await expect(page.getByTestId('structure-tree')).toBeVisible({ timeout: 6000 })
}

test.describe('ingestion wizard (3.2)', () => {
  test('both wizard routes open the same review workspace', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 })
    await installMocks(page)
    await openJob(page, 21, true)

    await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('بارگذاری آیین‌نامه')
    await expect(page.getByTestId('inspector-panel')).toBeVisible()

    await openJob(page, 21, false)
    await expect(page.getByTestId('tree-node-job_21-node-0002')).toBeVisible()
    await expect(page.getByTestId('validation-summary')).toContainText('خلاصهٔ اعتبارسنجی')
  })

  test('step 1 validates size, shows the file card, real upload progress and creates a job', async ({
    page,
  }) => {
    const state = await installMocks(page, { delayUpload: 900 })
    await page.goto('/officer/ingest/wizard', { waitUntil: 'domcontentloaded' })
    await expect(page.getByTestId('upload-dropzone')).toBeVisible()

    const input = page.getByTestId('upload-input')
    const tooLarge = Buffer.alloc(15 * 1024 * 1024 + 1)
    await input.setInputFiles({ name: 'huge.pdf', mimeType: 'application/pdf', buffer: tooLarge })
    await expect(page.getByTestId('upload-error')).toContainText('حجم فایل')

    await input.setInputFiles({
      name: 'small-regulation.pdf',
      mimeType: 'application/pdf',
      buffer: Buffer.from('%PDF-1.4\n1 0 obj\n<<>>\nendobj\n'),
    })
    await expect(page.getByTestId('upload-error')).toHaveCount(0)
    await expect(page.getByTestId('selected-file-card')).toContainText('small-regulation.pdf')
    await expect(page.getByTestId('selected-file-card')).toContainText('PDF')

    await page.getByTestId('start-conversion').click()
    await expect(page.getByTestId('upload-progress')).toBeVisible()
    await expect(page.getByRole('progressbar')).toBeVisible()

    await expect(page.getByTestId('structure-tree')).toBeVisible({ timeout: 8000 })
    expect(state.calls.create).toBe(1)
    await expect(page).toHaveURL(/\/officer\/ingest\/wizard\/99$/)
  })

  test('desktop has two full-height panels and mobile switches with tabs', async ({ page }) => {
    await installMocks(page)

    await page.setViewportSize({ width: 1280, height: 900 })
    await openJob(page)
    const treePanel = page.locator('section[aria-label="درخت ساختار سند"]')
    const inspector = page.getByTestId('inspector-panel')
    await expect(treePanel).toBeVisible()
    await expect(inspector).toBeVisible()
    const treeBox = await treePanel.boundingBox()
    const inspectorBox = await inspector.boundingBox()
    expect(treeBox.height).toBeGreaterThan(400)
    expect(inspectorBox.height).toBeGreaterThan(400)
    expect(Math.abs(treeBox.height - inspectorBox.height)).toBeLessThan(2)

    await page.setViewportSize({ width: 360, height: 780 })
    await expect(page.getByTestId('mobile-review-tabs')).toBeVisible()
    await expect(treePanel).toBeVisible()
    await expect(inspector).toBeHidden()
    await page.getByRole('tab', { name: 'بازرس' }).click()
    await expect(inspector).toBeVisible()
    await expect(treePanel).toBeHidden()
  })

  test('warning/unapproved filters prune the tree but keep the path', async ({ page }) => {
    await installMocks(page)
    await openJob(page)

    await page.getByTestId('tree-filter-warnings').click()
    await expect(page.getByTestId('tree-node-job_21-node-0003')).toBeVisible()
    await expect(page.getByTestId('tree-node-job_21-node-0001')).toBeVisible()
    await expect(page.getByTestId('tree-node-job_21-node-0002')).toHaveCount(0)
    await expect(page.getByTestId('tree-node-job_21-node-0004')).toHaveCount(0)

    await page.getByTestId('tree-filter-warnings').click()
    await page.getByTestId('tree-filter-unapproved').click()
    await expect(page.getByTestId('tree-node-job_21-node-0002')).toBeVisible()
    await expect(page.getByTestId('tree-node-job_21-node-0004')).toBeVisible()

    await page.getByTestId('tree-filter-unapproved').click()
    await expect(page.getByTestId('tree-node-job_21-node-0003')).toBeVisible()
  })

  test('A/E/D navigate and approve only while the tree owns focus', async ({ page }) => {
    const state = await installMocks(page)
    await page.setViewportSize({ width: 1280, height: 900 })
    await openJob(page)

    const tree = page.getByTestId('structure-tree')
    await tree.focus()
    const inspectorTitle = page.getByTestId('inspector-panel').getByRole('heading', { level: 3 })

    await expect(inspectorTitle).toContainText('ماده ۱')
    await page.keyboard.press('e')
    await expect(inspectorTitle).toContainText('ماده ۲')
    await page.keyboard.press('e')
    await expect(inspectorTitle).toContainText('تبصره ۱')
    await page.keyboard.press('a')
    await expect(inspectorTitle).toContainText('ماده ۲')

    await page.keyboard.press('d')
    await expect(page.getByTestId('autosave-indicator')).toHaveCount(0)
    await expect(page.getByTestId('tree-node-job_21-node-0003')).toContainText('تأیید شده')
    expect(state.calls.review).toBe(1)

    // Typing in a field must not trigger the A/E/D shortcuts.
    await page.getByTestId('tree-node-job_21-node-0002').click()
    await page.getByTestId('inspector-panel').getByRole('button', { name: 'ویرایش متن' }).click()
    const titleInput = page.getByLabel('عنوان (سرتیتر)')
    await titleInput.fill('ماده ۲ — ثبت‌نام ویرایش‌شده')
    await titleInput.press('e')
    // The character is typed into the field; the tree shortcut did not fire.
    await expect(titleInput).toHaveValue('ماده ۲ — ثبت‌نام ویرایش‌شدهe')
    await expect(inspectorTitle).toContainText('ماده ۲')
  })

  test('node editing autosaves after 800ms and shows saving/saved states', async ({ page }) => {
    const state = await installMocks(page, { delayNode: 250 })
    await page.setViewportSize({ width: 1280, height: 900 })
    await openJob(page)

    await page.getByTestId('inspector-panel').getByRole('button', { name: 'ویرایش متن' }).click()
    const titleInput = page.getByLabel('عنوان (سرتیتر)')
    await titleInput.fill('ماده ۱ — شرایط عمومی (بازبینی‌شده)')

    await expect(page.getByTestId('autosave-indicator')).toHaveAttribute('data-state', 'saving')
    await expect(page.getByTestId('autosave-indicator')).toHaveAttribute('data-state', 'saved', {
      timeout: 4000,
    })
    expect(state.calls.node).toBeGreaterThanOrEqual(1)

    await page.getByRole('button', { name: 'ذخیره و پایان ویرایش' }).click()
    await expect(page.getByTestId('inspector-panel')).toContainText('ماده ۱ — شرایط عمومی (بازبینی‌شده)')
  })

  test('step 3 shows the real checklist, confirms and lands on success summary', async ({ page }) => {
    const state = await installMocks(page, { allApproved: true })
    await openJob(page)

    await page.getByTestId('continue-to-publish').click()
    await expect(page.getByTestId('publish-checklist')).toBeVisible()
    await expect(page.locator('[data-ok="true"]')).toHaveCount(4)

    await page.getByTestId('open-final-confirm').click()
    const dialog = page.getByRole('dialog')
    await expect(dialog.getByTestId('final-confirm-checklist')).toBeVisible()
    await dialog.getByRole('button', { name: 'تأیید و انتشار قطعی' }).click()

    await expect(page.getByTestId('publish-success')).toBeVisible()
    await expect(page.getByTestId('publish-success')).toContainText('local-77')
    await expect(page.getByTestId('publish-success')).toContainText('آیین‌نامه آموزشی دوره کارشناسی')
    await expect(page.getByTestId('publish-success')).toContainText('۵')
    await expect(page.getByRole('button', { name: 'مشاهدهٔ سند در اسناد' })).toBeVisible()
    await expect(page.getByRole('button', { name: 'آزمایش در چت' })).toBeVisible()
    await expect(page.getByTestId('upload-next')).toBeVisible()
    expect(state.calls.approve).toBe(1)
  })

  test('cancel really calls cancelJob and returns to the intro list', async ({ page }) => {
    const state = await installMocks(page)
    await openJob(page)

    await page.getByRole('button', { name: 'انصراف' }).first().click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText('لغو عملیات بارگذاری')
    await dialog.getByRole('button', { name: 'بله، لغو کن' }).click()

    await expect(page).toHaveURL(/\/officer\/ingest$/)
    expect(state.calls.cancel).toBe(1)
  })

  test('exit with unsaved edit asks for confirmation first', async ({ page }) => {
    await installMocks(page, { delayNode: 5000 })
    await page.setViewportSize({ width: 1280, height: 900 })
    await openJob(page)

    await page.getByTestId('inspector-panel').getByRole('button', { name: 'ویرایش متن' }).click()
    await page.getByLabel('عنوان (سرتیتر)').fill('تغییر ذخیره‌نشده')
    await page.getByRole('button', { name: 'خروج از ویزارد' }).click()

    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText('تغییرات ذخیره‌نشده')
    await dialog.getByRole('button', { name: 'بله، خارج شو' }).click()
    await expect(page).toHaveURL(/\/officer\/ingest$/)
  })

  test('initial load has an independent error/retry and loading state', async ({ page }) => {
    const state = await installMocks(page, { failJob: true })
    await page.goto('/officer/ingest/wizard/21', { waitUntil: 'domcontentloaded' })
    await expect(page.getByTestId('wizard-error')).toBeVisible()
    state.failJob = false
    await page.getByRole('button', { name: 'تلاش دوباره' }).click()
    await expect(page.getByTestId('structure-tree')).toBeVisible({ timeout: 6000 })

    await page.unroute('**/api/ingestion/**')
    await page.unroute('**/api/auth/me')
    await installMocks(page, { delayJob: 1600 })
    await page.goto('/officer/ingest/wizard/21', { waitUntil: 'domcontentloaded' })
    await expect(page.getByTestId('wizard-loading')).toBeVisible()
    await expect(page.getByTestId('structure-tree')).toBeVisible({ timeout: 8000 })
  })

  test('no horizontal overflow at 360/768/1024/1280/1440', async ({ page }) => {
    await installMocks(page)
    for (const width of [360, 768, 1024, 1280, 1440]) {
      await page.setViewportSize({ width, height: 900 })
      await openJob(page)
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      )
      expect(overflow, `overflow at ${width}px`).toBeLessThanOrEqual(1)
    }
  })
})
