# Frontend Evidence Report

Scope: `frontend/` of `KNTU-Agentic-RAG-Chatbot-main`. All paths are relative to that
frontend root unless prefixed. `node_modules/` and `dist/` exist and were ignored by
instruction. No file was modified; this is the only file created.

Legend: **VERIFIED** = read directly in code at the cited line. **INFERRED** = a
conclusion drawn from code but not literally stated.

---

## 1. Route table (`src/App.jsx`)

| Path | Component | Gating | Notes |
|---|---|---|---|
| `/` | `LandingPage` | public | App.jsx:42; always public even when authed |
| `/login` | `LoginPage` or `<Navigate>` | public | App.jsx:45-49; authed users are bounced (admin→`/admin`, else `/chat`) |
| `/dashboard` | `student/DashboardPage` | student | App.jsx:57-59, `requiredRole="student"` |
| `/chat` | `student/ChatPage` | student | App.jsx:60-62 |
| `/chat/:sessionId` | `student/ChatPage` | student | App.jsx:63-65 |
| `/profile` | `student/ProfilePage` | student | App.jsx:66-68 |
| `/admin` | `admin/AdminDashboardPage` | admin | App.jsx:71-73 |
| `/admin/documents` | `admin/DocumentsPage` | admin | App.jsx:74-76 |
| `/admin/settings` | `admin/SettingsPage` | admin **+ super** | App.jsx:77-79, `requiresSuper` |
| `/admin/users` | `admin/UsersPage` | admin | App.jsx:80-82 |
| `/admin/profile` | `admin/AdminProfilePage` | admin | App.jsx:83-85 |
| `/officer/ingest` | `admin/IngestionIntroPage` | admin | App.jsx:88-90 |
| `/officer/ingest/wizard` | `IngestionWizardPage` | admin | App.jsx:91-93 |
| `/officer/ingest/wizard/:jobId` | `IngestionWizardPage` | admin | App.jsx:94-96 |
| `/admin/ingest` | **redirect** → `/officer/ingest` | admin | App.jsx:97-99 (compat redirect) |
| `/admin/ingest/wizard` | **redirect** → `/officer/ingest/wizard` | admin | App.jsx:100-102 |
| `/dev/styleguide` | `dev/StyleguidePage` | **none** | App.jsx:106; not linked from nav (App.jsx:105 comment) |
| `*` | **redirect** → `/` | public | App.jsx:108 |

`ProtectedRoute` (App.jsx:19-35) is the single gate: no `currentUser` → `/login?next=<encoded>`
(:22-24); wrong role → role-appropriate bounce (:26-28); `requiresSuper` and
`admin_level !== 'super'` → `/admin` (:29-33). **VERIFIED**

The wizard page reads the job id from either the route param `:jobId` or the query
`?job_id=` (`src/features/ingestion/IngestionWizardPage.jsx:20-23`). Note the nav and
intro links use the *query* form (`IngestionIntroPage.jsx:200`,
`DocumentsPage.jsx:229`), while the match-all route also exposes the param form.

---

## 2. Backend calls

All non-streaming calls go through one axios instance (`src/config/api.js:3-6`,
`baseURL:'/api'`). Every endpoint below maps to a `frontend/src/services/*.js` wrapper.
The only raw `fetch` is the SSE stream.

| Method + path | Caller file:line |
|---|---|
| POST `/auth/login` | services/authService.js:4 |
| POST `/auth/logout` | services/authService.js:9 |
| GET `/auth/me` | services/authService.js:13 |
| PATCH `/auth/me` | services/authService.js:18 |
| POST `/auth/change-password` | services/authService.js:23 |
| GET `/admin/analytics` | services/adminService.js:4 |
| GET `/admin/settings` | services/adminService.js:9 |
| PUT `/admin/settings` | services/adminService.js:14 |
| POST `/admin/settings/reset` | services/adminService.js:19 |
| GET `/admin/models` | services/adminService.js:25 |
| POST `/admin/agentic-mode` | services/adminService.js:32 |
| GET `/admin/system-events` | services/adminService.js:38 |
| POST `/admin/system-events/clear` | services/adminService.js:43 |
| GET `/admin/users` | services/adminService.js:48 |
| POST `/admin/users` | services/adminService.js:53 |
| PATCH `/admin/users/{username}` | services/adminService.js:58 |
| POST `/admin/users/{username}/password` | services/adminService.js:63 |
| DELETE `/admin/users/{username}` | services/adminService.js:70 |
| POST `/chat/query` | services/chatService.js:4 (**wrapper unused**, see §9) |
| POST `/api/chat/stream` (SSE, raw `fetch`) | services/chatService.js:41 |
| GET `/chat/sessions` | services/chatService.js:92 |
| GET `/chat/sessions/{id}/messages` | services/chatService.js:97 |
| PATCH `/chat/sessions/{id}` | services/chatService.js:102 |
| DELETE `/chat/sessions/{id}` | services/chatService.js:107 |
| POST `/chat/messages/{id}/feedback` | services/chatService.js:111 |
| GET `/chat/suggested` | services/chatService.js:116 |
| GET `/chat/stats` | services/chatService.js:121 |
| GET `/chat/mode` | services/chatService.js:127 |
| POST `/documents/upload` | services/documentService.js:6 (**wrapper unused**) |
| POST `/documents/upload/batch` | services/documentService.js:15 |
| GET `/documents/` | services/documentService.js:22 |
| DELETE `/documents/{id}` | services/documentService.js:27 |
| POST `/documents/bulk-delete` | services/documentService.js:31 |
| PATCH `/documents/{id}/status` | services/documentService.js:36 (**wrapper unused**) |
| POST `/documents/{id}/reprocess` | services/documentService.js:41 |
| POST `/documents/reindex` | services/documentService.js:47 |
| GET `/documents/reindex-status` | services/documentService.js:53 |
| POST `/ingestion/jobs` | services/ingestionService.js:6 |
| GET `/ingestion/jobs` | services/ingestionService.js:13 |
| GET `/ingestion/jobs/{id}` | services/ingestionService.js:18 |
| GET `/ingestion/jobs/{id}/preview` | services/ingestionService.js:23 |
| PUT `/ingestion/jobs/{id}/markdown` | services/ingestionService.js:28 |
| POST `/ingestion/jobs/{id}/approve` | services/ingestionService.js:33 |
| POST `/ingestion/jobs/{id}/cancel` | services/ingestionService.js:38 (**wrapper unused**) |

Vite dev proxy forwards `/api` → `http://localhost:8888` (`vite.config.js:6-12`). **VERIFIED**

---

## 3. Auth & state

- **AuthContext** (`src/context/AuthContext.jsx`): `currentUser` initialised from
  `localStorage.getItem('kntu_user')` (:7-13); `login`/`logout`/`refreshUser` write back
  to the same key (:19, :26, :35). On mount it re-fetches `GET /auth/me` and merges, so
  stale `admin_level` fields are refreshed (:45-57). No in-memory token — persistence is
  entirely `localStorage`.
- **X-Demo-User header**: attached by the axios request interceptor from
  `localStorage.kntu_user.username` (`src/config/api.js:9-20`). The SSE path attaches it
  manually: `'X-Demo-User': currentUsername()` (`chatService.js:41-46`, helper at :12-18).
  **VERIFIED**
- **No bearer token is ever sent.** Grep for `Authorization|Bearer|demo-token` in `src/`
  returns nothing in request code. The backend's fixed `"demo-token"` is **not** present
  frontend-side — auth is purely the `X-Demo-User` header. **VERIFIED (absence)**
- 401 handling: axios response interceptor clears `kntu_user` and hard-redirects to
  `/login` (`api.js:23-32`); the SSE path does the same inline (`chatService.js:51-55`).
- **ChatContext** (`src/context/ChatContext.jsx`): all chat state is in-memory React
  state — `messages`, `sessions`, `currentSessionId`, `streamingId`, `pendingMode`,
  `suggested` (:7-17). Nothing is persisted; sessions are re-fetched from the backend
  (`getSessions` on `onDone` :152). `agentMode` is a frozen constant `'rag'` (:14).
  Streaming uses `AbortController` (:58, `streamAbort`).
- **ThemeContext** (:5-31): persists to `localStorage.kntu_theme`, toggles the `dark`
  class on `<html>`; falls back to `prefers-color-scheme` (:10).
- **ToastContext** (:23-43): pure in-memory toast array with `setTimeout` auto-dismiss;
  no persistence.

---

## 4. Design system

- Theming is CSS-variable based. `src/design/tokens.css` defines `:root` (light) and
  `.dark` overrides for every semantic colour (`--color-primary`, `-accent`, `-surface`,
  `-border`, `-text`, etc., tokens.css:6-46). `tailwind.config.js:10-25` maps Tailwind
  colour names (`surface`, `primary`, `accent`, `ink`, `muted`, …) to those vars; the
  `kntu.*` (navy/green/orange/gray) and `night.*` scales are literal hex (tailwind.config.js:26-55).
- Dark mode is **class-based** (`darkMode: 'class'`, tailwind.config.js:4) driven by
  ThemeContext toggling `.dark` on `<html>`.
- **No animation library.** `package.json:12-18` lists only `@heroicons/react`, `axios`,
  `react`, `react-dom`, `react-router-dom`; no `framer-motion`/`react-spring`/`gsap`.
  Grep for those names in `src/` returns nothing. Motion is CSS-only: `src/design/motion.js`
  explicitly says "CSS-only (no animation library)" (:1-2) and exports only `MOTION`
  durations, `staggerStyle`, `usePrefersReducedMotion`. Keyframes/animations live in
  `tailwind.config.js:62-80` and `src/index.css` (`fadeInUp`, `shimmer`, `motion-card`,
  `ham-bar`, reduced-motion media query at :62-69). **VERIFIED**
- Fonts: Vazirmatn self-hosted via `@font-face` (tokens.css:52-67); the woff2 files are
  **absent** (`src/assets/fonts/` contains only `README.md`), so the system fallback
  stack renders. `index.html:7-8` deliberately omits any CDN font.

---

## 5. Per-page status

- **LandingPage** (`pages/LandingPage.jsx`): **UI-only**. All content is hard-coded
  Persian copy; no service import. Only state is `useAuth().currentUser` for the CTA
  target (:23, :28-31). Metric tiles are literals ("۹+ سند", :152-166).
- **LoginPage** (`pages/LoginPage.jsx`): **fully backend-wired**. Calls
  `useAuth().login` → `POST /auth/login` (:39). Demo quick-login buttons are gated behind
  `VITE_DEMO_MODE` (:24-25, :155-191).
- **student/DashboardPage**: **fully backend-wired**. Fetches `getChatStats` and
  `listDocuments` and `getSessions` (:52-54).
- **student/ChatPage**: **fully backend-wired**. Delegates to ChatContext (streamed
  `POST /chat/stream`, sessions CRUD, suggested, feedback) via `useChat` (:54-58).
- **student/ProfilePage**: **fully backend-wired**. `authService.updateMe` (:54) and
  `changePassword` (:76).
- **admin/AdminDashboardPage**: **fully backend-wired**. `adminService.getAnalytics()`
  (:41). Chart colour literals at :116-133 are read from the analytics payload.
- **admin/DocumentsPage**: **fully backend-wired**. `listDocuments`, `getReindexStatus`,
  `reprocessDocument`, `reindexAll`, `deleteDocument`, `deleteDocuments` (:45-201).
- **admin/UsersPage**: **fully backend-wired**. `getUsers` (:76), `deleteUser` (:124);
  modal does create/update/reset.
- **admin/AdminProfilePage**: **fully backend-wired**. `updateMe` (:93, :116),
  `changePassword` (:137).
- **admin/SettingsPage**: **fully backend-wired**. `getSettings`/`getModels` (:127-135),
  `updateSettings` (:152), `resetSettings` (:173), `getSystemEvents`/`clearSystemEvents`
  (:120-124, :275).
- **admin/IngestionIntroPage**: **fully backend-wired**. `listJobs()` (:38); status badge
  map is a literal (:21-30).
- **dev/StyleguidePage**: **UI-only / dev showcase**. Renders static swatches and
  components; not linked from nav (App.jsx:105).

---

## 6. Ingestion wizard (`src/features/ingestion/`)

Flow is Stepper-driven (`IngestionWizardPage.jsx:12-16`, :106-110). Job resume from URL
maps backend status → step index (:32-52): INDEXED→2, CONVERTED/REVIEWING/APPROVED→1,
else 0.

- `IngestionWizardPage.jsx`: orchestrator. `getJob` (:34), `approveJob` (:63).
- `ConverterStep.jsx` (step 0): `createJob(file)` → `POST /ingestion/jobs` (:48).
  Client-side guards `.pdf` only and ≤15 MB (:23-30).
- `StructureReviewStep.jsx` (step 1): `getJobPreview(jobId)` → `GET /ingestion/jobs/{id}/preview`
  (:119); `updateMarkdown(jobId, md)` → `PUT .../markdown` (:137). Renders tree + inspector
  and a Markdown editor (mode switch, :240-367).
- `PublishStep.jsx` (step 2): **pure display** of the approved job (no API call),
  links to `/admin/documents` and `/chat` (:58-69).

**Completeness**: convert → structure review → approve/publish is wired end-to-end
(create → preview/edit → approve). `cancelJob` exists in the service but the wizard only
navigates away (`handleCancel`, IngestionWizardPage.jsx:79-81); **no cancel API call is
made**. **VERIFIED**
**Inconsistency (VERIFIED)**: `StructureReviewStep.jsx:405-413` passes `confirmText`,
`cancelText`, `variant`, and `onCancel` to `ConfirmDialog`, but the component only accepts
`confirmLabel`/`cancelLabel`/`danger`/`onClose` (:4-14). So the confirm button shows the
default "تأیید" and the cancel button calls `undefined` (`Button onClick={onClose}` is
`undefined`) — the dialog cannot be dismissed via Cancel. Dismissing via the X/overlay
still works because `onClose` is not passed either.

---

## 7. Tests

`playwright.config.js`: testDir `./e2e`, `baseURL http://localhost:5173`, channel
`chrome`, `webServer` runs `npm run preview` (:36-41), three RTL viewport projects
(Mobile 360 / Tablet 768 / Desktop 1280, :16-35). Tests are **not** decorated per-project,
so each runs three times.

**`e2e/landing_flow.spec.js` — 6 `test(` blocks** (describe "Phase 13 — Landing Page &
Sign-in Flow"):
1. "Login button is in top-right of the viewport at current width" (:9)
2. "Unauthenticated visit to protected route redirects to login and returns after login" (:32)
3. "Each demo role lands on its designated page when logging in without ?next=" (:54)
4. "Logout returns to /" (:89)
5. "Quick-login buttons are absent when VITE_DEMO_MODE is off" (:111)
6. "Authenticated visitor on / sees ورود به پنل کاربری instead of ورود به سامانه" (:125)

**`e2e/e2e_acceptance.spec.js` — 4 `test(` blocks** (describe "Phase 15 — Product QA &
Acceptance Suite"):
1. "Role Gate: Student is forbidden from accessing the Ingestion Wizard" (:22)
2. "Role Gate: Education Officer can access /officer/ingest and Intro Page" (:39)
3. "Hamburger menu functions with drawer opening, nav items, and escape/outside close" (:58)
4. "Ingestion flow: Intro page Start leads to Wizard Step 1 dropzone" (:89)

**Backend dependency**: **No `page.route(...)` interception anywhere** in `e2e/`
(grep returns zero hits). Every test logs in through the real `/login` form and waits on
real navigation, so **all 10 tests require the backend to be running** at
`localhost:8888` (proxied) — including the "role gate" tests, which need valid
`student/student123` and `admin/admin123` credentials. Test 5 still hits `/login`
rendering only, but the file as a whole is backend-coupled.
**Selector drift (VERIFIED, likely failures)**: `e2e_acceptance.spec.js:51` expects
`h1` text "بارگذاری و پردازش هوشمند آییننامه", but `IngestionIntroPage` renders
"بارگذاری و الحاق آییننامه" (:47). `:114` expects "انتخاب فایل آییننامه" but
`ConverterStep` renders "فایل PDF آییننامه را اینجا بکشید یا کلیک کنید" (:88). `:107`
expects `nav[aria-label="پیشرفت مراحل"]` but `Stepper` sets `aria-label="مراحل پیشرفت"`
(Stepper.jsx:17). `landing_flow.spec.js:102` clicks text "خروج از حساب" but NavDrawer
renders "خروج از سیستم" (NavDrawer.jsx:154). The `waitForURL('**/chat')` after student
login (:30, :62, :95, :148) may also be affected because `ChatPage` re-mounts on a
session-id navigate — INFERRED, untested here.

**`scripts/check-contrast.mjs`** (:1-30): pure-Node WCAG contrast calculator. It runs a
fixed table of 8 fg/bg pairs in both modes (body/muted/button/accent/primary) and asserts
body ≥4.5:1 and large/accent ≥3:1, exiting non-zero on any failure.

**`scripts/check-no-hardcoded-colors.mjs`** (:1-38): walks `src/**/*.{jsx,js}`, greps for
`#hex` literals, and fails any file not in the explicit allowlist
(LineChart/DonutChart/BarChart/Slider, AdminDashboardPage, StyleguidePage — :8-15).

Neither script is wired into `package.json` (`scripts` only exposes `dev/build/preview/test:e2e`,
package.json:6-11) — INFERRED they are run manually.

---

## 8. Placeholders / mock / TODO

- **No `TODO`/`FIXME`/`HACK`/`XXX`** anywhere in `src/` (grep confirms). **VERIFIED**
- Hard-coded data arrays (all intentional UI chrome, not mock backend data):
  - `src/components/layout/TopBar.jsx:17-27` — `ADMIN_NOTIFICATIONS` and
    `STUDENT_NOTIFICATIONS`: fabricated notification feeds (these are demo placeholders;
    there is no notifications API).
  - `src/components/chat/ProcessingIndicator.jsx:6-12` `STEPS` (5-step agent checklist).
  - `src/features/ingestion/IngestionWizardPage.jsx:12-16` `WIZARD_STEPS`.
  - `src/config/nav.js:6-22` `STUDENT_NAV`/`ADMIN_NAV`.
  - `src/pages/admin/DocumentsPage.jsx:21-26` `STATUS_TABS`; `UsersPage.jsx:24-28`
    `ROLE_TABS`; `SettingsPage.jsx:25-43` `CHUNKING` + `FALLBACK_MODELS` (explicit "second
    safety net" if `GET /admin/models` fails, :30-31); `StyleguidePage.jsx:21-30` `SWATCHES`.
  - `src/components/admin/DocumentUploadZone.jsx:11` `ALLOWED` extensions.
- **Fake/symbolic UI state**: `GenerationStepper.jsx:22-30` ticks steps 1 and 2 on
  `setTimeout(500/1100ms)` — the comment admits "Symbolic stages 1 & 2 … Real
  intent/rewrite logic comes later" (:23-24). `ProcessingIndicator.jsx:24-29` is a
  similarly synthetic progress animation (component appears unused, §9).
- **Mock-mode surfacing**: `message.mock` drives `MockBanner.jsx` and the per-message
  badge (`MessageBubble.jsx:64-67`; banner mounted `ChatPage.jsx:217`). This is a
  deliberate honesty feature (Phase 7.4), not a placeholder.
- Hard-coded hex outside the allowlist: `src/index.css:89-104` (`.kntu-range` thumb
  `#1B3A6B`/`#5B8AC9`, allowed only for `Slider.jsx` in the script) and
  `src/components/ui/Slider.jsx:20` inline `#1B3A6B` gradient. The CSS file is not
  scanned by `check-no-hardcoded-colors.mjs` (it only walks `.jsx/.js`). **VERIFIED**

---

## 9. Notable gaps / inconsistencies

1. **Orphaned service functions** (defined, never imported): `chatService.sendMessage`
   (POST `/chat/query`), `documentService.uploadDocument` (singular, `/documents/upload`),
   `documentService.updateDocumentStatus`, `ingestionService.cancelJob`. The live chat
   path is exclusively the SSE stream. **VERIFIED** (grep shows only the definitions).
2. **Orphaned components**: `ProcessingIndicator.jsx`, `ui/BarChart.jsx`,
   `ui/IconButton.jsx` are never imported in `src/` (grep). `ui/EmptyState.jsx` is used
   only by the dev StyleguidePage. **VERIFIED**
3. **E2E selector/text drift** — see §7; at least four assertions reference strings that
   no longer exist in the components. These tests would fail against the current build.
4. **`ConfirmDialog` prop mismatch** in `StructureReviewStep` (§6) breaks the dialog's
   cancel button.
5. `src/config/nav.js:1-4` header comment still says the Phase-14 upload entry is
   "intentionally absent"/"does not exist yet", but the entry is present at :15-16 — a
   stale comment.
6. The e2e logins hard-code demo passwords (`student123`/`admin123`/`super123`) in the
   spec files (`landing_flow.spec.js:45-46,61-62,80-82`; `e2e_acceptance.spec.js:27-28,44-45`)
   even though the UI gates demo credentials behind `VITE_DEMO_MODE`. Credentials are
   effectively public in the repo. INFERRED risk.
7. Frontend expects several backend fields not independently confirmed here (e.g.
   `job.md_sha256`, `job.doc_id` in `PublishStep.jsx:37-52`; `agent_mode_usage`,
   `top_questions`, `positive_feedback` in `AdminDashboardPage`). Whether the backend
   emits these exactly is outside this frontend-only audit. INFERRED dependency.

---

### Confidence & gaps

High confidence on routes, endpoint inventory, auth/state storage, design system, page
wiring, wizard completeness, and the test counts/backend dependency — all read directly
from source at cited lines. The main gaps: (a) I could not execute the Playwright suite
or the two `scripts/*.mjs` checks, so the selector-drift failures in §7 are a static
reading of text/aria attributes, not observed red tests; (b) I did not run the backend,
so the *shape* of every response (field names consumed by the pages) is taken on faith
from the frontend's destructuring and is flagged as an inferred contract; (c) `node_modules/`
and `dist/` were intentionally not inspected, so I cannot confirm the installed
dependency tree matches `package.json` or what the built bundle contains.