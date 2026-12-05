import { test, expect } from '@playwright/test'

// Roadmap 2.6 — /admin/settings. Every RAG endpoint is stubbed so the suite can
// cover URL-backed navigation/mode, the dirty save bar, full-payload saves,
// simple/advanced values, validation, engine test, reindex warnings, events
// filters/clear, reset and independent loading/empty/error states.
const current = {
  username: 'supervisor',
  name: 'مدیر سامانه',
  role: 'admin',
  admin_level: 'super',
  token: 'test-token',
}

const baseSettings = {
  chunking_strategy: 'adaptive',
  chunking_mode: 'manual',
  max_chunk_tokens: 512,
  min_chunk_tokens: 384,
  overlap_tokens: 64,
  retrieval_top_k: 12,
  rerank_enabled: true,
  rerank_top_k: 4,
  dense_weight: 0.5,
  sparse_weight: 0.5,
  reranker_model: 'safora/reranker-xlm-roberta-large',
  embedding_model: 'HooshvareLab/bert-fa-base-uncased',
  agent_mode_default: 'rag',
  temperature: 0.7,
  max_tokens: 1024,
  agentic_v2_enabled: true,
}

const defaults = {
  ...baseSettings,
  chunking_mode: 'auto',
  retrieval_top_k: 8,
  rerank_top_k: 4,
  temperature: 0,
  max_tokens: 1024,
}

const baseModels = {
  embedding: {
    'HooshvareLab/bert-fa-base-uncased': {
      label: 'ParsBERT (bert-fa-base)',
      max_tokens: 512,
    },
    'BAAI/bge-m3': { label: 'BGE-M3 (چندزبانه)', max_tokens: 8192 },
  },
  reranker: {
    'safora/reranker-xlm-roberta-large': {
      label: 'SaforA XLM-R Large (فارسی)',
    },
    'BAAI/bge-reranker-v2-m3': { label: 'BGE Reranker v2-m3' },
  },
}

const NOW = Date.now()
const iso = (offset) => new Date(NOW + offset).toISOString()

const baseHealth = {
  configured: true,
  reachable: true,
  mode: 'live',
  agentic_v2_enabled: true,
  reindex_pending: false,
  collection: 'persian_rag__hooshvarelab_bert_fa_base_uncased',
  indexed_chunks: 128,
  embedding_model: 'HooshvareLab/bert-fa-base-uncased',
  reranker_model: 'safora/reranker-xlm-roberta-large',
  boot_id: 'boot-1',
  last_indexed_at: iso(-60 * 60 * 1000),
  settings_updated_at: iso(-2 * 60 * 60 * 1000),
  fallback_events: { count_24h: 3, count_total: 3, last: null },
}

const baseEvents = [
  {
    ts: iso(-5 * 60 * 1000),
    level: 'warning',
    code: 'rerank_fallback_rrf',
    message: 'بازرتبه‌بند در دسترس نبود؛ نتایج با RRF ترکیب شد.',
  },
  {
    ts: iso(-15 * 60 * 1000),
    level: 'error',
    code: 'embedding_timeout',
    message: 'درخواست بُرداری‌سازی با تایم‌اوت مواجه شد.',
  },
  {
    ts: iso(-40 * 60 * 1000),
    level: 'warning',
    code: 'fusion_dead_arm',
    message: 'یکی از بازوهای ترکیب نتایج پاسخ نداد.',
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
    settings: { ...(options.settings ?? baseSettings) },
    models: options.models ?? baseModels,
    health: { ...baseHealth, ...(options.health ?? {}) },
    events: options.events ? options.events.map((event) => ({ ...event })) : baseEvents.map((event) => ({ ...event })),
    reindex: options.reindex ?? { pending_reindex: false, document_count: 5 },
    puts: [],
    healthCalls: 0,
    clears: 0,
  }

  const delay = options.delay ?? 0
  const settingsDelay = options.settingsDelay ?? delay
  const modelsDelay = options.modelsDelay ?? delay
  const healthDelay = options.healthDelay ?? delay
  const eventsDelay = options.eventsDelay ?? delay

  await page.addInitScript(
    (user) => localStorage.setItem('kntu_user', JSON.stringify(user)),
    current,
  )
  await page.route('**/api/auth/me', (route) => json(route, 200, current))

  await page.route('**/api/admin/settings/reset', async (route) => {
    if (settingsDelay) await sleep(settingsDelay)
    state.settings = { ...defaults }
    state.reindex = {
      pending_reindex: true,
      document_count: 5,
    }
    return json(route, 200, state.settings)
  })

  await page.route('**/api/admin/settings', async (route) => {
    if (settingsDelay) await sleep(settingsDelay)
    const method = route.request().method()
    if (method === 'GET') {
      if (options.settingsStatus && options.settingsStatus !== 200) {
        return json(route, options.settingsStatus, { detail: 'settings error' })
      }
      return json(route, 200, state.settings)
    }
    if (method === 'PUT') {
      const body = route.request().postDataJSON()
      const previous = state.settings
      state.puts.push(body)
      const embeddingChanged = body.embedding_model !== previous.embedding_model
      const chunkingChanged = [
        'chunking_strategy',
        'chunking_mode',
        'max_chunk_tokens',
        'min_chunk_tokens',
        'overlap_tokens',
      ].some((key) => body[key] !== previous[key])
      state.settings = { ...body }
      if (embeddingChanged || chunkingChanged) {
        state.reindex = { ...state.reindex, pending_reindex: true }
      }
      return json(route, 200, state.settings)
    }
    return json(route, 405, { detail: 'method not allowed' })
  })

  await page.route('**/api/admin/models', async (route) => {
    if (modelsDelay) await sleep(modelsDelay)
    if (options.modelsStatus && options.modelsStatus !== 200) {
      return json(route, options.modelsStatus, { detail: 'models error' })
    }
    return json(route, 200, state.models)
  })

  await page.route('**/api/admin/engine-health', async (route) => {
    state.healthCalls += 1
    if (healthDelay) await sleep(healthDelay)
    if (
      options.healthStatus === 'error' ||
      (options.healthTestFail && state.healthCalls > 1)
    ) {
      return json(route, 503, { detail: 'engine unreachable' })
    }
    return json(route, 200, state.health)
  })

  await page.route('**/api/admin/system-events/clear', async (route) => {
    state.clears += 1
    const cleared = state.events.length
    state.events = []
    return json(route, 200, { cleared })
  })

  await page.route('**/api/admin/system-events', async (route) => {
    if (eventsDelay) await sleep(eventsDelay)
    if (options.eventsStatus && options.eventsStatus !== 200) {
      return json(route, options.eventsStatus, { detail: 'events error' })
    }
    return json(route, 200, { events: state.events })
  })

  await page.route('**/api/admin/agentic-mode', async (route) => {
    const body = route.request().postDataJSON()
    return json(route, 200, { agentic_v2_enabled: Boolean(body?.enabled) })
  })

  await page.route('**/api/documents/reindex-status', async (route) => {
    return json(route, 200, state.reindex)
  })

  await page.route('**/api/documents/reindex', async (route) => {
    state.reindex = { pending_reindex: false, document_count: 5 }
    return json(route, 200, { message: 'reindex started' })
  })

  return state
}

async function openPage(page, query = '') {
  await page.goto(`/admin/settings${query}`)
  await expect(page.getByTestId('settings-section-core')).toBeVisible()
}

function modeButton(page, label) {
  return page.getByTestId('settings-mode').getByRole('button', { name: label })
}

test.describe('Roadmap 2.6 — /admin/settings', () => {
  test('section navigation and simple/advanced mode survive refresh and back/forward', async ({
    page,
  }) => {
    await installMocks(page)
    await openPage(page)

    await expect(page.getByTestId('settings-section-core')).toBeVisible()
    await page.getByTestId('settings-nav-retrieval').click()
    await expect(page).toHaveURL(/section=retrieval/)
    await expect(page.getByTestId('settings-section-retrieval')).toBeVisible()

    await modeButton(page, 'پیشرفته').click()
    await expect(page).toHaveURL(/mode=advanced/)
    await expect(modeButton(page, 'پیشرفته')).toHaveAttribute('aria-pressed', 'true')

    await page.reload()
    await expect(page.getByTestId('settings-section-retrieval')).toBeVisible()
    await expect(modeButton(page, 'پیشرفته')).toHaveAttribute('aria-pressed', 'true')

    await page.goBack()
    await expect(page).toHaveURL(/section=retrieval/)
    await expect(modeButton(page, 'ساده')).toHaveAttribute('aria-pressed', 'true')
    await page.goForward()
    await expect(modeButton(page, 'پیشرفته')).toHaveAttribute('aria-pressed', 'true')
  })

  test('dirty save bar, full-payload save, discard and validation', async ({ page }) => {
    const state = await installMocks(page)
    await openPage(page)

    await page.getByRole('switch', { name: 'خط لولهٔ عامل‌محور (Evidence-First)' }).click()
    await expect(page.getByTestId('settings-dirty-count')).toContainText('۱ تغییر')
    await expect(page.getByTestId('settings-save')).toBeEnabled()

    await page.getByTestId('settings-discard').click()
    await expect(page.getByTestId('settings-dirty-count')).toContainText('همهٔ تغییرات ذخیره شده')

    await page.getByTestId('settings-nav-retrieval').click()
    const topK = page.getByTestId('retrieval-top-k-number')
    await topK.fill('25')
    await expect(page.getByTestId('settings-validation')).toContainText('تعداد نتایج بازیابی')
    await expect(page.getByTestId('settings-save')).toBeDisabled()
    await expect(page.getByTestId('retrieval-top-k-error')).toBeVisible()

    await topK.fill('10')
    await expect(page.getByTestId('settings-save')).toBeEnabled()
    await page.getByTestId('settings-save').click()

    await expect.poll(() => state.puts.length).toBe(1)
    expect(state.puts[0]).toMatchObject({
      retrieval_top_k: 10,
      chunking_strategy: 'adaptive',
      embedding_model: 'HooshvareLab/bert-fa-base-uncased',
      temperature: 0.7,
      max_tokens: 1024,
    })
    expect(Object.keys(state.puts[0]).sort()).toEqual(Object.keys(baseSettings).sort())
    await expect(page.getByTestId('settings-dirty-count')).toContainText('همهٔ تغییرات ذخیره شده')
    await expect(page.getByText('تنظیمات با موفقیت ذخیره شد').first()).toBeVisible()
  })

  test('simple mode hides advanced controls but keeps their values in the payload', async ({
    page,
  }) => {
    const state = await installMocks(page)
    await page.goto('/admin/settings?section=chunking&mode=advanced')
    await expect(page.getByTestId('settings-section-chunking')).toBeVisible()

    await page.getByLabel('حالت تکه‌بندی').selectOption('manual')
    await page.getByTestId('min-chunk-tokens-number').fill('300')
    await expect(page.getByTestId('settings-dirty-count')).toContainText('تغییر')

    await modeButton(page, 'ساده').click()
    await expect(page.getByTestId('min-chunk-tokens-number')).toHaveCount(0)
    await expect(page.getByTestId('max-chunk-tokens-number')).toBeVisible()

    await page.getByTestId('settings-save').click()
    await expect.poll(() => state.puts.length).toBe(1)
    expect(state.puts[0].min_chunk_tokens).toBe(300)
    expect(state.puts[0].chunking_mode).toBe('manual')
  })

  test('engine connection test reports success then failure without saving settings', async ({
    page,
  }) => {
    const state = await installMocks(page)
    await page.goto('/admin/settings?section=health')
    await expect(page.getByTestId('current-config')).toBeVisible()

    await page.getByTestId('engine-test').click()
    await expect(page.getByTestId('engine-test-result')).toContainText('اتصال برقرار است')
    await expect(page.getByText('اتصال موتور برقرار است').first()).toBeVisible()
    expect(state.puts).toHaveLength(0)

    await page.unroute('**/api/admin/engine-health')
    await page.route('**/api/admin/engine-health', (route) =>
      json(route, 503, { detail: 'engine unreachable' }),
    )
    await page.getByTestId('engine-test').click()
    await expect(page.getByTestId('engine-test-result')).toContainText('تست اتصال ناموفق بود')
    await expect(page.getByText('تست اتصال موتور ناموفق بود').first()).toBeVisible()
    expect(state.puts).toHaveLength(0)
  })

  test('embedding change warns and raises the reindex banner; reranker does not', async ({
    page,
  }) => {
    await installMocks(page)
    await openPage(page)

    await page.getByTestId('settings-nav-reranking').click()
    await page.getByLabel('مدل بازرتبه‌بند').selectOption('BAAI/bge-reranker-v2-m3')
    await expect(page.getByTestId('embedding-reindex-warning')).toHaveCount(0)
    await expect(page.getByTestId('chunking-reindex-warning')).toHaveCount(0)
    await expect(page.getByTestId('reindex-banner')).toHaveCount(0)

    await page.getByTestId('settings-nav-retrieval').click()
    await page.getByLabel('مدل بُرداری‌سازی (Embedding)').selectOption('BAAI/bge-m3')
    await expect(page.getByTestId('embedding-reindex-warning')).toBeVisible()

    await page.getByTestId('settings-save').click()
    await expect(page.getByTestId('reindex-banner')).toBeVisible()
    await expect(page.getByTestId('reindex-banner')).toContainText('بازسازی کل ایندکس')
  })

  test('events filter by severity/search and clear only after ConfirmDialog', async ({
    page,
  }) => {
    const state = await installMocks(page)
    await page.goto('/admin/settings?section=health')
    await expect(page.getByTestId('event-row')).toHaveCount(3)

    await page.getByLabel('سطح رویداد').selectOption('error')
    await expect(page.getByTestId('event-row')).toHaveCount(1)
    await expect(page.getByTestId('event-row')).toContainText('embedding_timeout')
    await expect(page.getByTestId('event-row')).not.toContainText('rerank_fallback_rrf')

    await page.getByLabel('سطح رویداد').selectOption('all')
    await page.getByLabel('جستجو در رویدادها').fill('rerank')
    await expect(page.getByTestId('event-row')).toHaveCount(1)
    await expect(page.getByTestId('event-row')).toContainText('rerank_fallback_rrf')

    await page.getByLabel('جستجو در رویدادها').fill('')
    await page.getByTestId('events-clear').click()
    await expect(page.getByRole('dialog')).toContainText('پاک‌سازی رویدادهای سلامت')
    await page.getByRole('button', { name: 'انصراف' }).click()
    await expect(page.getByTestId('event-row')).toHaveCount(3)
    expect(state.clears).toBe(0)

    await page.getByTestId('events-clear').click()
    await page.getByRole('button', { name: 'پاک‌کردن رویدادها' }).click()
    await expect(page.getByTestId('events-clear-result')).toContainText('۳ رویداد پاک شد')
    await expect(page.getByTestId('events-empty')).toBeVisible()
    expect(state.clears).toBe(1)
  })

  test('numeric slider values are editable and every documented range is validated', async ({
    page,
  }) => {
    await installMocks(page)
    await page.goto('/admin/settings?section=chunking&mode=advanced')
    await expect(page.getByTestId('settings-section-chunking')).toBeVisible()

    const maxChunk = page.getByTestId('max-chunk-tokens-number')
    await maxChunk.fill('9999')
    await expect(page.getByTestId('max-chunk-tokens-error')).toContainText('ظرفیت مدل')
    await expect(page.getByTestId('settings-save')).toBeDisabled()
    await maxChunk.fill('512')
    await expect(page.getByTestId('max-chunk-tokens-error')).toHaveCount(0)

    const minChunk = page.getByTestId('min-chunk-tokens-number')
    await minChunk.fill('600')
    await expect(page.getByTestId('min-chunk-tokens-error')).toContainText('کمتر از حداکثر')
    await minChunk.fill('200')
    await expect(page.getByTestId('min-chunk-tokens-error')).toHaveCount(0)

    const overlap = page.getByTestId('overlap-tokens-number')
    await overlap.fill('300')
    await expect(page.getByTestId('overlap-tokens-error')).toContainText('کمتر از حداقل')
    await overlap.fill('32')

    await page.getByTestId('settings-nav-retrieval').click()
    await page.getByTestId('retrieval-top-k-number').fill('21')
    await expect(page.getByTestId('retrieval-top-k-error')).toContainText('بین ۱ و ۲۰')
    await page.getByTestId('retrieval-top-k-number').fill('8')

    await page.getByTestId('settings-nav-reranking').click()
    await page.getByTestId('rerank-top-k-number').fill('11')
    await expect(page.getByTestId('rerank-top-k-error')).toContainText('بین ۱ و ۱۰')
    await page.getByTestId('rerank-top-k-number').fill('4')

    await page.getByTestId('settings-nav-generation').click()
    await page.getByTestId('temperature-number').fill('2.5')
    await expect(page.getByTestId('temperature-error')).toContainText('بین ۰ و ۲')
    await page.getByTestId('temperature-number').fill('1.5')
    await expect(page.getByTestId('temperature-number')).toHaveValue('1.5')
    await expect(page.getByTestId('temperature-range')).toHaveValue('1.5')

    await page.getByTestId('max-tokens-number').fill('5000')
    await expect(page.getByTestId('max-tokens-error')).toContainText('بین ۲۵۶ و ۴۰۹۶')
    await page.getByTestId('max-tokens-number').fill('1024')
    await expect(page.getByTestId('settings-save')).toBeEnabled()
  })

  test('reset uses ConfirmDialog, supports cancel and updates the form', async ({ page }) => {
    await installMocks(page)
    await page.goto('/admin/settings?section=generation&mode=simple')
    await expect(page.getByTestId('settings-section-generation')).toBeVisible()
    await expect(page.getByTestId('temperature-number')).toHaveValue('0.7')

    await page.getByTestId('settings-reset').click()
    await expect(page.getByRole('dialog')).toContainText('بازنشانی تنظیمات به پیش‌فرض')
    await page.getByRole('button', { name: 'انصراف' }).click()
    await expect(page.getByTestId('temperature-number')).toHaveValue('0.7')

    await page.getByTestId('settings-reset').click()
    await page.getByRole('button', { name: 'بازنشانی به پیش‌فرض' }).click()
    await expect(page.getByText('تنظیمات به پیش‌فرض بازگشت').first()).toBeVisible()
    await expect(page.getByTestId('temperature-number')).toHaveValue('0')
  })

  test('settings, models, health and events expose independent loading/empty/error states', async ({
    page,
  }) => {
    // settings error
    await installMocks(page, { settingsStatus: 500 })
    await page.goto('/admin/settings')
    await expect(page.getByTestId('settings-error')).toBeVisible()
    await expect(page.getByTestId('settings-error-retry')).toBeVisible()

    await page.unroute('**/api/admin/settings')
    await page.unroute('**/api/admin/models')
    await page.unroute('**/api/admin/engine-health')
    await page.unroute('**/api/admin/system-events')
    await page.unroute('**/api/documents/reindex-status')
    await page.unroute('**/api/admin/settings/reset')

    // models error while the rest of the form is usable
    await installMocks(page, { modelsStatus: 500 })
    await page.goto('/admin/settings?section=retrieval')
    await expect(page.getByTestId('models-error')).toBeVisible()
    await expect(page.getByTestId('settings-section-retrieval')).toBeVisible()

    await page.unroute('**/api/admin/settings')
    await page.unroute('**/api/admin/models')
    await page.unroute('**/api/admin/engine-health')
    await page.unroute('**/api/admin/system-events')
    await page.unroute('**/api/documents/reindex-status')
    await page.unroute('**/api/admin/settings/reset')

    // health error, events still render
    await installMocks(page, { healthStatus: 'error' })
    await page.goto('/admin/settings?section=health')
    await expect(page.getByTestId('health-error')).toBeVisible()
    await expect(page.getByTestId('event-row')).toHaveCount(3)

    await page.unroute('**/api/admin/settings')
    await page.unroute('**/api/admin/models')
    await page.unroute('**/api/admin/engine-health')
    await page.unroute('**/api/admin/system-events')
    await page.unroute('**/api/documents/reindex-status')
    await page.unroute('**/api/admin/settings/reset')

    // events error, health cards still render
    await installMocks(page, { eventsStatus: 500 })
    await page.goto('/admin/settings?section=health')
    await expect(page.getByTestId('events-error')).toBeVisible()
    await expect(page.getByTestId('current-config')).toBeVisible()

    await page.unroute('**/api/admin/settings')
    await page.unroute('**/api/admin/models')
    await page.unroute('**/api/admin/engine-health')
    await page.unroute('**/api/admin/system-events')
    await page.unroute('**/api/documents/reindex-status')
    await page.unroute('**/api/admin/settings/reset')

    // empty events + empty model registry
    await installMocks(page, {
      events: [],
      models: { embedding: {}, reranker: {} },
    })
    await page.goto('/admin/settings?section=health')
    await expect(page.getByTestId('events-empty')).toBeVisible()
    await page.getByTestId('settings-nav-chunking').click()
    await expect(page.getByTestId('models-empty')).toBeVisible()

    await page.unroute('**/api/admin/settings')
    await page.unroute('**/api/admin/models')
    await page.unroute('**/api/admin/engine-health')
    await page.unroute('**/api/admin/system-events')
    await page.unroute('**/api/documents/reindex-status')
    await page.unroute('**/api/admin/settings/reset')

    // loading: settings skeleton then independent models skeleton
    await installMocks(page, { settingsDelay: 700, modelsDelay: 1500, eventsDelay: 1500, healthDelay: 1500 })
    await page.goto('/admin/settings')
    await expect(page.getByTestId('settings-skeleton')).toBeVisible()
    await expect(page.getByTestId('settings-section-core')).toBeVisible({ timeout: 5000 })
    await page.getByTestId('settings-nav-chunking').click()
    await expect(page.getByTestId('models-skeleton')).toBeVisible()
    await expect(page.getByLabel('استراتژی تکه‌بندی')).toBeVisible({ timeout: 5000 })
  })

  test('no horizontal overflow at 360/768/1024/1280/1440 across all sections', async ({
    page,
  }) => {
    await installMocks(page)
    await page.goto('/admin/settings')

    for (const width of [360, 768, 1024, 1280, 1440]) {
      await page.setViewportSize({ width, height: 900 })
      for (const section of ['core', 'chunking', 'retrieval', 'reranking', 'generation', 'health']) {
        await page.getByTestId(`settings-nav-${section}`).click()
        await expect(page.getByTestId(`settings-section-${section}`)).toBeVisible()
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
        )
        expect(overflow, `${section} at ${width}px`).toBeLessThanOrEqual(1)
      }
    }
  })
})
