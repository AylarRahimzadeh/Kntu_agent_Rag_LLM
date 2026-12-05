# UI audit (Phase 12.1) — KNTU-Agentic-RAG-Chatbot frontend

Date: 2026-10-12. Stack: React 18 + Vite 5 + Tailwind 3.4 + React Router 6 + Axios + Heroicons.
No animation library (CSS keyframes in `tailwind.config.js`). No test runner.

## Routes (from `frontend/src/App.jsx`)

| Route | Page | Guard |
|---|---|---|
| `/login` | `pages/LoginPage.jsx` | public; authed users bounce to role home |
| `/` | redirect | authed → `/admin` or `/dashboard` |
| `/dashboard` | student `DashboardPage` | student |
| `/chat`, `/chat/:sessionId` | student `ChatPage` | student |
| `/profile` | student `ProfilePage` | student |
| `/admin` | `AdminDashboardPage` | admin |
| `/admin/documents` | `DocumentsPage` | admin |
| `/admin/settings` | `SettingsPage` (super-only) | admin + `admin_level === 'super'` |
| `/admin/users` | `UsersPage` | admin |
| `/admin/profile` | `AdminProfilePage` | admin |
| `/dev/styleguide` | `pages/dev/StyleguidePage` (NEW, Phase 12) | public dev-only, unlinked |

No public landing page yet (`/` redirects to role home) — that is Phase 13.

## App shell

- `components/layout/AppLayout.jsx` — Phase 12: full-width `<main>`, `NavDrawer` overlay on **every** breakpoint. (Replaced the old fixed `Sidebar`, deleted.)
- `components/layout/NavDrawer.jsx` (NEW) — items from `config/nav.js`, slides from RTL start side, focus trap, Escape, scroll lock, `aria-modal`.
- `components/layout/TopBar.jsx` — sticky; `HamburgerButton` (animated bars↔close) is the primary nav control on all breakpoints.
- Contexts: `AuthContext` (localStorage session + `/auth/me` refresh), `ChatContext`, `ThemeContext` (class-toggle dark, persisted), `ToastContext`.

## Tailwind / theme

- `tailwind.config.js`: `kntu` palette (navy `#1B3A6B`, navyDark, navyLight, green, orange, gray scale) + `night` dark surfaces; keyframes: fadeIn, fadeInUp, scaleIn, slideInRight, slideDown, shimmer, dot, growBar.
- Phase 12 additions: semantic token colors mapped to CSS vars (`surface`, `primary`, `accent`, …) in `src/design/tokens.css`; motion utilities (`.motion-card`, `.motion-expand`, `.ham-bar`) and reduced-motion guard in `src/index.css`.
- Hard-coded hex in components is limited to SVG chart internals (`LineChart`, `DonutChart` data colors, `Slider` gradient) — accepted, documented in `docs/ui/12_contrast.md`.

## RTL

- `index.html`: `<html lang="fa" dir="rtl">`; `main.jsx` enforces it; `index.css` sets global `direction: rtl` + Vazirmatn stack.
- Logical utilities (`ms-`, `me-`, `ps-`, `pe-`) are used in newer code (141 hits); ~21 physical `ml-/mr-/pl-/pr-/left-/right-` hits remain in older files — most are genuinely physical (icon insets, absolute dots, LTR numeric runs) and were left alone. New code (drawer, stepper, styleguide) uses logical/physical-correct patterns.
- `text-left` occurrences are all LTR numeric/code runs with `.ltr` — correct.

## Fonts

- Was: Google Fonts CDN `<link>` for Vazirmatn (external-network dependency). Phase 12: link removed; `@font-face` slot in `tokens.css` reads `src/assets/fonts/*.woff2` (see `fonts/README.md` for where to drop the OFL files); fallback stack `Vazirmatn, Tahoma, Segoe UI, Arial` renders Persian offline.

## Screenshots

Scripted Playwright capture was not runnable in this sandbox (npm registry blocked, Windows-installed native binaries). Manual capture checklist replaces it — see `docs/ui/12_screenshots.md` (360 / 768 / 1280 px, light + dark, Persian copy).

## Component inventory (`components/`)

- `ui/`: Badge, Button, Card, **MotionCard (NEW)**, **Stepper (NEW)**, ConfirmDialog, Modal, Skeleton(+Text/Card), Spinner, Slider, Toggle, Tooltip, ThemeToggle, EmptyState, IconButton, Markdown, Bar/Line/DonutChart.
- `chat/`: AgentSteps, ChatInputBar, ChatWindow, GenerationStepper, MessageBubble, ProcessingIndicator, SourceCard, SuggestedQuestions.
- `admin/`: DocumentPreviewModal, DocumentTable, DocumentUploadZone, PasswordResetDialog, ReindexBanner, UserFormModal.

## Services / backend contract

- `services/`: authService, chatService, documentService, adminService → Axios `/api` + `X-Demo-User` header, 401 → `/login`.
- Backend routers: `auth`, `chat`, `documents`, `admin`. No ingestion endpoints yet — Phase 14.
- Demo passwords are hard-coded (`backend/config.py::DEMO_USERS`) and quick-login buttons are always visible — both gated in Phase 13 (`VITE_DEMO_MODE`, env passwords).
