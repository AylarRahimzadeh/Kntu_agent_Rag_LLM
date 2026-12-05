// Shared API stubs for the Phase 5 quality suite and capture script.
// The app still talks to its real service layer; only HTTP is mocked here.
// Shapes follow the backend contracts used by the existing phase suites.

export const USERS = {
  student: {
    username: 'student',
    name: 'دانشجوی نمونه',
    role: 'student',
    admin_level: null,
    token: 'test-token',
  },
  admin: {
    username: 'admin',
    name: 'مسئول آموزش',
    role: 'admin',
    admin_level: 'faculty',
    token: 'test-token',
  },
  supervisor: {
    username: 'supervisor',
    name: 'مدیر سامانه',
    role: 'admin',
    admin_level: 'super',
    token: 'test-token',
  },
}

export const CREDENTIALS = {
  student: { username: 'student', password: 'student123' },
  admin: { username: 'admin', password: 'admin123' },
  supervisor: { username: 'supervisor', password: 'super123' },
}

const USER_ROWS = [
  {
    username: 'supervisor',
    name: 'مدیر سامانه',
    role: 'admin',
    admin_level: 'super',
    email: 'system.admin@kntu.ac.ir',
    id_code: 'STAFF-1000',
    faculty: 'ستاد مرکزی',
    active: true,
    joined: '1403-06-15',
    last_login_at: '2026-10-29T08:30:00Z',
    question_count: 3,
  },
  {
    username: 'student',
    name: 'دانشجوی نمونه',
    role: 'student',
    admin_level: null,
    email: 'student@email.kntu.ac.ir',
    id_code: '40012345',
    faculty: 'مهندسی کامپیوتر',
    active: true,
    joined: '1403-07-10',
    last_login_at: '2026-10-27T09:15:00Z',
    question_count: 18,
  },
]

const AUDIT_ITEMS = [
  {
    id: 101,
    document_id: 11,
    document_name: 'آیین‌نامهٔ آموزشی.md',
    document_type: 'markdown',
    action: 'upload',
    action_label: 'بارگذاری سند',
    status: 'indexed',
    detail: 'بارگذاری اولیه و ایندکس کامل',
    actor: 'supervisor',
    created_at: new Date(Date.now() - 5 * 60 * 1000).toISOString(),
  },
]

const ANALYTICS = {
  range_days: 7,
  total_questions: 124,
  total_sessions: 38,
  active_users: 12,
  total_documents: 9,
  range_counts: { questions: 18, sessions: 6, active_users: 4, documents: 1 },
  previous_counts: { questions: 15, sessions: 5, active_users: 3, documents: 2 },
  trends: {
    questions: { current: 18, previous: 15, change_pct: 20 },
    sessions: { current: 6, previous: 5, change_pct: 20 },
    active_users: { current: 4, previous: 3, change_pct: 33 },
    documents: { current: 1, previous: 2, change_pct: -50 },
  },
  sparklines: {
    questions: [2, 3, 1, 5, 4, 2, 1],
    sessions: [1, 1, 0, 2, 1, 1, 0],
    active_users: [1, 2, 1, 2, 1, 2, 1],
    documents: [0, 0, 1, 0, 0, 0, 0],
  },
  questions_over_time: [
    { date: '2026-10-25', label: '۳ آبان', value: 2 },
    { date: '2026-10-26', label: '۴ آبان', value: 4 },
    { date: '2026-10-27', label: '۵ آبان', value: 3 },
    { date: '2026-10-28', label: '۶ آبان', value: 5 },
    { date: '2026-10-29', label: '۷ آبان', value: 4 },
  ],
  documents_by_status: [
    { key: 'indexed', label: 'ایندکس‌شده', value: 7 },
    { key: 'pending', label: 'در انتظار', value: 1 },
    { key: 'error', label: 'خطا', value: 1 },
  ],
  agent_mode_usage: [{ mode: 'agentic', label: 'عامل‌محور', value: 12 }],
  top_questions: [
    { question: 'شرایط انتقال از رشتهٔ دیگر چیست؟', count: 6, previous_count: 4 },
  ],
  feedback: { positive: 8, negative: 1 },
  sample_fields: [],
}

const OPERATIONS = {
  tasks: {
    pending_documents: 1,
    error_documents: 1,
    unconfirmed_documents: 0,
    unfinished_jobs: 0,
    negative_feedback: 1,
  },
  activity: [
    {
      id: 'a1',
      kind: 'document',
      title: 'آیین‌نامهٔ آموزشی.md',
      detail: 'ایندکس شد',
      ts: new Date(Date.now() - 10 * 60 * 1000).toISOString(),
    },
  ],
}

const HEALTH = {
  configured: true,
  reachable: true,
  mode: 'mock',
  collection: 'kntu_regulations',
  indexed_chunks: 128,
  embedding_model: 'local',
  reranker_model: 'local',
  agentic_v2_enabled: true,
  reindex_pending: false,
  last_indexed_at: new Date(Date.now() - 60 * 60 * 1000).toISOString(),
  settings_updated_at: new Date(Date.now() - 2 * 60 * 60 * 1000).toISOString(),
}

const DOCUMENT_STATS = {
  total: 9,
  indexed: 7,
  pending: 1,
  error: 1,
  current: 9,
  metadata_complete: 8,
  years: [1403, 1404],
  types: ['pdf', 'markdown'],
}

const CHAT_STREAM = [
  { type: 'meta', session_id: 's-phase5', message_id: 'm-phase5', sources: [], agent_steps: [] },
  { type: 'token', text: 'پاسخ آزمایشی از آیین‌نامهٔ آموزشی.' },
  { type: 'done', answer: 'پاسخ آزمایشی از آیین‌نامهٔ آموزشی.', sources: [], mock: false },
]
  .map((event) => `data: ${JSON.stringify(event)}\n\n`)
  .join('')

export function json(route, status, body) {
  return route
    .fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })
    .catch(() => {})
}

export async function installMocks(page, options = {}) {
  const user = options.user || null
  const theme = options.theme || 'light'
  const fail = options.fail || {}

  await page.addInitScript(
    (payload) => {
      // Do not clear on every navigation: login sets the session in this same
      // test, and a later page.goto must keep it (public tests start empty).
      if (payload.user) localStorage.setItem('kntu_user', JSON.stringify(payload.user))
      localStorage.setItem('kntu_theme', payload.theme)
    },
    { user, theme }
  )

  // Narrow fallback first; later, more specific routes win.
  await page.route('**/api/**', (route) => json(route, 200, {}))

  await page.route('**/api/auth/login', async (route) => {
    const body = route.request().postDataJSON?.() || {}
    const match = Object.values(CREDENTIALS).find((item) => item.username === body.username)
    if (!match || match.password !== body.password) {
      return json(route, 401, { detail: 'شناسه یا گذرواژه نادرست است' })
    }
    return json(route, 200, USERS[body.username === 'supervisor' ? 'supervisor' : body.username])
  })
  await page.route('**/api/auth/me', (route) => json(route, 200, user || {}))
  await page.route('**/api/auth/logout', (route) => json(route, 200, { ok: true }))
  await page.route('**/api/auth/facts', (route) => json(route, 200, { facts: [] }))
  await page.route('**/api/auth/saved-answers', (route) => json(route, 200, []))

  // Broad chat fallback first; the specific streaming route must be registered
  // last so it wins (Playwright resolves routes last-registered-first).
  await page.route('**/api/chat/**', (route) => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/chat/mode')) return json(route, 200, { agentic_v2_enabled: true })
    if (path.endsWith('/chat/sessions') || path.endsWith('/chat/suggested')) return json(route, 200, [])
    if (path.endsWith('/chat/stats')) return json(route, 200, { sessions: 0, messages: 0 })
    return json(route, 200, {})
  })
  await page.route('**/api/chat/stream', (route) =>
    route
      .fulfill({ status: 200, contentType: 'text/event-stream', body: CHAT_STREAM })
      .catch(() => {})
  )

  await page.route('**/api/notifications**', (route) =>
    json(route, 200, { items: [], generated_at: new Date().toISOString() })
  )
  await page.route('**/api/public/landing-stats', (route) =>
    json(route, 200, { regulations: 4, documents: 9, faqs: 12, steps: 4 })
  )
  await page.route('**/api/announcements/active', (route) => json(route, 200, []))
  await page.route('**/api/admin/announcements**', (route) => json(route, 200, []))

  await page.route('**/api/admin/analytics**', (route) => json(route, 200, ANALYTICS))
  await page.route('**/api/admin/operations**', (route) => json(route, 200, OPERATIONS))
  await page.route('**/api/admin/engine-health**', (route) => json(route, 200, HEALTH))
  await page.route('**/api/admin/settings**', (route) => json(route, 200, {}))
  await page.route('**/api/admin/models**', (route) => json(route, 200, []))
  await page.route('**/api/admin/system-events**', (route) => json(route, 200, { events: [] }))
  await page.route('**/api/admin/users**', (route) => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/activity')) {
      return json(route, 200, {
        username: 'student',
        question_count: 18,
        joined: '1403-07-10',
        last_login_at: '2026-10-27T09:15:00Z',
        sessions: [],
        saved_answers: [],
      })
    }
    return json(route, 200, USER_ROWS)
  })
  await page.route('**/api/admin/prompts**', (route) => json(route, 200, []))
  await page.route('**/api/admin/calendar**', (route) => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/notes')) return json(route, 200, { date: '', note: '' })
    return json(route, 200, { events: [], notes: [] })
  })
  await page.route('**/api/calendar/upcoming**', (route) => json(route, 200, []))

  await page.route('**/api/admin/audit**', (route) => {
    if (fail.audit) return json(route, 500, { detail: 'audit error' })
    return json(route, 200, {
      items: AUDIT_ITEMS,
      total: 1,
      page: 1,
      page_size: 20,
      pages: 1,
      facets: {
        actors: ['supervisor'],
        actions: [{ value: 'upload', label: 'بارگذاری سند' }],
        statuses: ['indexed'],
      },
    })
  })

  await page.route('**/api/documents**', (route) => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/documents/stats')) return json(route, 200, DOCUMENT_STATS)
    if (path.endsWith('/documents/reindex-status')) {
      return json(route, 200, { pending_reindex: false, document_count: 0 })
    }
    if (path.endsWith('/documents/ids')) return json(route, 200, [])
    return json(route, 200, { items: [], total: 0, page: 1, pages: 1 })
  })

  await page.route('**/api/ingestion/**', (route) => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/ingestion/jobs')) return json(route, 200, { items: [] })
    return json(route, 200, {})
  })
}

export async function loginAs(page, role) {
  const credentials = CREDENTIALS[role]
  await page.goto('/login')
  await page.getByLabel('شناسه کاربری').fill(credentials.username)
  await page.getByLabel('گذرواژه').fill(credentials.password)
  await page.getByTestId('login-terms-checkbox').check()
  await page.getByTestId('login-submit-button').click()
  await page.waitForURL((url) => !url.pathname.startsWith('/login'))
}

// Shared in-page audit used by the spec and by the capture script.
export async function auditPage(page, rootSelector = null) {
  return page.evaluate((selector) => {
    const visible = (el) => {
      if (el.closest('[aria-hidden="true"]')) return false
      const s = getComputedStyle(el)
      const r = el.getBoundingClientRect()
      if (s.display === 'none' || s.visibility === 'hidden' || r.width <= 0 || r.height <= 0) return false
      if (r.right <= 0 || r.left >= innerWidth + 1) return false
      return true
    }
    const nameOf = (el) =>
      (el.getAttribute('aria-label') || el.getAttribute('title') || el.textContent || '').trim()

    const hasLabel = (el) => {
      if (el.getAttribute('aria-label') || el.getAttribute('aria-labelledby')) return true
      if (el.id && document.querySelector(`label[for="${CSS.escape(el.id)}"]`)) return true
      return Boolean(el.closest('label'))
    }

    // A modal audit must only inspect the dialog itself; the page behind it is
    // dimmed by the backdrop and would otherwise produce false contrast noise.
    const scope = selector ? document.querySelector(selector) : document.body
    if (!scope) {
      return { h1: [], mainCount: 0, overflow: 0, smallTargets: [], smallText: [], unlabeledInputs: [], unnamedButtons: [], missingAlt: [], contrast: [], dark: false, bodyBg: '' }
    }
    const controlSelector =
      'button, a[href], input:not([type="hidden"]), select, textarea, [role="button"], [role="switch"], [role="tab"], [role="menuitem"]'
    const controls = [...scope.querySelectorAll(controlSelector)].filter(visible)
    const smallTargets = controls
      .filter((el) => {
        // Inline prose links (e.g. "view terms" inside a sentence) are exempt;
        // block/flex links and all buttons still need a 44px target.
        if (el.tagName === 'A' && getComputedStyle(el).display === 'inline') return false
        if (el.matches('input[type="checkbox"], input[type="radio"]')) return false
        // `.tap-target` documents a 44×44 pseudo-element hit area (citation chips)
        // while keeping the visible chip 24px; exclude it from box measurement.
        if (el.classList.contains('tap-target')) return false
        const r = el.getBoundingClientRect()
        return r.height < 44 - 0.5 || r.width < 44 - 0.5
      })
      .map((el) => {
        const r = el.getBoundingClientRect()
        return {
          tag: el.tagName,
          name: nameOf(el).slice(0, 50),
          size: `${Math.round(r.width)}x${Math.round(r.height)}`,
        }
      })

    const leafText = [...scope.querySelectorAll('*')].filter(
      (el) => el.children.length === 0 && visible(el) && el.textContent.trim().length > 1
    )
    const smallText = leafText
      .map((el) => ({
        text: el.textContent.trim().slice(0, 40),
        size: parseFloat(getComputedStyle(el).fontSize),
      }))
      .filter((item) => item.size < 12)

    const inputs = [...scope.querySelectorAll('input:not([type="hidden"]), select, textarea')].filter(visible)
    const unlabeledInputs = inputs
      .filter((el) => !hasLabel(el))
      .map((el) => el.outerHTML.slice(0, 120))

    const unnamedButtons = [...scope.querySelectorAll('button')]
      .filter(visible)
      .filter((el) => !nameOf(el))
      .map((el) => el.outerHTML.slice(0, 100))

    const missingAlt = [...scope.querySelectorAll('img')]
      .filter(visible)
      .filter((el) => !el.hasAttribute('alt'))
      .map((el) => el.getAttribute('src'))

    const parse = (value) => {
      const match = value.match(/rgba?\(([^)]+)\)/)
      if (!match) return null
      const parts = match[1].split(',').map((x) => parseFloat(x))
      return { r: parts[0], g: parts[1], b: parts[2], a: parts[3] ?? 1 }
    }
    const lum = ({ r, g, b }) => {
      const v = [r, g, b].map((x) => {
        x /= 255
        return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4)
      })
      return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    }
    const ratio = (a, b) => {
      const x = lum(a)
      const y = lum(b)
      return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)
    }
    const bgOf = (el) => {
      let node = el
      while (node && node !== document.documentElement) {
        const c = parse(getComputedStyle(node).backgroundColor)
        if (c && c.a >= 0.99) return c
        node = node.parentElement
      }
      const c = parse(getComputedStyle(document.body).backgroundColor)
      return c && c.a >= 0.99 ? c : { r: 255, g: 255, b: 255, a: 1 }
    }
    const contrast = []
    for (const el of leafText) {
      if (el.closest('[disabled], .skeleton')) continue
      const s = getComputedStyle(el)
      if (parseFloat(s.opacity) < 0.6) continue
      const fg = parse(s.color)
      if (!fg || fg.a < 0.99) continue
      const size = parseFloat(s.fontSize)
      const bold = parseInt(s.fontWeight, 10) >= 700
      const large = size >= 24 || (size >= 18.66 && bold)
      const need = large ? 3 : 4.5
      const value = ratio(fg, bgOf(el))
      if (value < need) {
        contrast.push({
          text: el.textContent.trim().slice(0, 35),
          ratio: Math.round(value * 100) / 100,
          needs: need,
        })
      }
    }

    return {
      h1: [...document.querySelectorAll('h1')].filter(visible).map((el) => el.textContent.trim()),
      mainCount: [...document.querySelectorAll('main')].filter(visible).length,
      overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      smallTargets,
      smallText,
      unlabeledInputs,
      unnamedButtons,
      missingAlt,
      contrast: contrast.slice(0, 20),
      dark: document.documentElement.classList.contains('dark'),
      bodyBg: getComputedStyle(document.body).backgroundColor,
    }
  }, rootSelector)
}
