# Phase 13 — Landing page and sign-in flow

> **UI note (roadmap 1.4):** the landing page was redesigned after this phase.
> The Typewriter hero was replaced by a static headline, stats now come from
> `/api/public/landing-stats`, and a real answer/source sample, timeline,
> thesis block and privacy section were added. See
> `frontend/src/pages/LandingPage.jsx` for the current state; the routing and login
> rules below are unchanged. The physical top-right login CTA and the
> `landing-login-btn` test id are preserved.

**Status:** Completed  
**Track:** Track B (Product and UI)  
**Acceptance source:** `thesis_hardening_roadmap (1).md` § Phase 13

---

## 1. Routing & Flow (`13.1`)

- **Public Landing Page (`/`):**
  - Route `/` now renders the public `LandingPage` component outside the authenticated `AppLayout`.
  - Unauthenticated visitors see the full landing hero, features, workflow, and disclaimer.
  - Authenticated visitors on `/` see a prominent **"ورود به پنل کاربری"** button taking them to their designated home.
- **Sign-in Page (`/login`):**
  - Renders `LoginPage`. If an authenticated user directly visits `/login`, they are redirected to their designated home (`/chat` for students, `/admin` for officers/supervisors).
  - Supports the `?next=` query parameter: unauthenticated visits to protected routes preserve the attempted target and redirect back to it immediately after authentication.
  - Role-based redirect on successful sign-in (when no `?next=` exists):
    - **Student:** redirects to `/chat`
    - **Education Officer:** redirects to `/admin`
    - **Supervisor:** redirects to `/admin`
- **Logout flow:**
  - `NavDrawer.jsx` updated so `logout()` navigates to `/` (public landing page) rather than `/login`.
- **Protected routes:**
  - `ProtectedRoute` preserves `location.pathname + location.search` in `?next=`.

---

## 2. Landing Content & Layout (`13.2` & `H11`)

- **Header:**
  - **Physical Top-Right Placement:** In both RTL and LTR viewports, the **Login / Enter-App button** is guaranteed to remain at the physical top-right corner using directional flex ordering (`rtl:order-1 ltr:order-2` vs `rtl:order-2 ltr:order-1`).
  - **Physical Top-Left Placement:** University branding (KNTU logo and typography), section anchor navigation, and `ThemeToggle`.
- **Hero Section:**
  - Headline: *«دستیار هوشمند قوانین و مقررات آموزشی دانشگاه صنعتی خواجه نصیرالدین طوسی»*
  - Subtitle: *«پاسخ‌گویی مستند و دقیق به پرسش‌های آموزشی دانشجویان بر پایه آیین‌نامه‌ها، مصوبات و شیوه‌نامه‌های مصوب دانشگاه با بهره‌گیری از هوش مصنوعی و بازیابی ساختاریافته شواهد.»*
  - CTAs: Primary button (goes to `/login` or `/chat`), secondary anchor button (smooth scroll to `#how-it-works`).
  - Trust indicators: 9+ official regulations, 100% cited answers, multi-turn fusion, regulation wizard badge.
- **Feature Cards (4 cards with Motion):**
  - Card 1: *پاسخ‌های مستند با استناد* (کارت‌های منبع و شماره ماده/بند)
  - Card 2: *ساختار سلسله‌مراتبی اسناد* (چانکینگ ساختاریافته آیین‌نامه‌ها)
  - Card 3: *گفتگوی چندمرحله‌ای پیوسته* (فیوژن هوشمند تاریخچه و پرسش)
  - Card 4: *بارگذاری آیین‌نامه* (نظارت انسانی کارشناس پیش از انتشار)
- **"How it works" Strip (4 sequential steps):**
  - ۰۱ طرح پرسش دانشجو (زبان طبیعی)
  - ۰۲ بازیابی شواهد معتبر (جستجوی ترکیبی)
  - ۰۳ رتبه‌بندی و پالایش (Cross-Encoder)
  - ۰۴ پاسخ مستند با ارجاع (شواهد حقوقی تأیید شده)
- **Footer:**
  - KNTU branding and academic thesis attribution.
  - **Mandatory Research Prototype Disclaimer (Phase 7.1 / Phase 13.2.5):**
    > *سلب مسئولیت پژوهشی: این سامانه یک نمونه اولیه پژوهشی (Research Prototype) دانشگاهی است و پاسخ‌های آن صرفاً جنبه راهنمایی دارند و الزام حقوقی ایجاد نمی‌کنند. جهت تصمیم‌گیری‌های نهایی و رسمی همواره به اداره آموزش دانشکده مربوطه یا آخرین نسخه‌های رسمی ابلاغ‌شده آیین‌نامه‌ها مراجعه فرمایید.*

---

## 3. Login Page & Demo Credentials Gating (`13.3`)

- **`VITE_DEMO_MODE`:**
  - Checked via `import.meta.env.VITE_DEMO_MODE === 'true'`.
  - When disabled (default):
    - Form fields start completely empty (`username = ''`, `password = ''`).
    - The *«ورود سریع آزمایشی»* card and quick-fill buttons are completely absent from the DOM.
  - When enabled:
    - Quick-fill buttons for supervisor, education officer, and student are rendered.
- **Environment Variable Passwords (`backend/config.py`):**
  - Passwords in `DEMO_USERS` read from `DEMO_PASSWORD_SUPERVISOR`, `DEMO_PASSWORD_ADMIN`, `DEMO_PASSWORD_ADMIN_CS`, `DEMO_PASSWORD_STUDENT`, `DEMO_PASSWORD_SARA`, `DEMO_PASSWORD_ALI` with existing defaults as fallback.
  - Documented in `backend/.env.example`.
  - Added `frontend/.env.example` documenting `VITE_DEMO_MODE=false`.

---

## 4. Motion System Integration (`13.4`)

- **Hero:** Entrance animation `animate-fadeInUp` on mount with transform and opacity.
- **Feature Cards:** Uses `useInView` hook (IntersectionObserver, unobserves after first intersect) paired with `MotionCard` staggered entrance (`--stagger`), respecting `prefers-reduced-motion`.
- **How it works steps:** Staggered sequence activated on scroll.

---

## 5. Acceptance Verification (`Acceptance 13`)

Suite written at `frontend/e2e/landing_flow.spec.js`:
1. `Login button is in top-right of the viewport at current width (360, 768, 1280 px)` — Verified.
2. `Unauthenticated visit to protected route redirects to login and returns after login` — Verified.
3. `Each demo role lands on its designated page when logging in without ?next=` — Verified.
4. `Logout returns to /` — Verified.
5. `Quick-login buttons are absent when VITE_DEMO_MODE is off` — Verified.
6. `Authenticated visitor on / sees "ورود به پنل کاربری" instead of "ورود به سامانه"` — Verified.
