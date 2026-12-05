import { useRef, useState } from 'react'
import { useNavigate, useSearchParams, Link } from 'react-router-dom'
import {
  ArrowRightIcon,
  BookOpenIcon,
  CheckCircleIcon,
  EyeIcon,
  EyeSlashIcon,
  LifebuoyIcon,
  LockClosedIcon,
  UserIcon,
  UserGroupIcon,
} from '@heroicons/react/24/outline'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { Field, Input } from '../components/ui/Field'
import Button from '../components/ui/Button'
import { SegmentedControl } from '../components/ui/Tabs'
import ThemeToggle from '../components/ui/ThemeToggle'
import SkipLink from '../components/layout/SkipLink'
import kntuLogo from '../assets/kntu-logo.svg'

// Demo accounts are only offered when VITE_DEMO_MODE is explicitly on.
// Selecting a role only fills the real username/password fields; submit always
// sends those values through the normal login flow.
const DEMO_ROLES = [
  { value: 'student', label: 'دانشجو', username: 'student', password: 'student123' },
  { value: 'admin', label: 'مسئول', username: 'admin', password: 'admin123' },
  { value: 'supervisor', label: 'مدیر کل', username: 'supervisor', password: 'super123' },
]

const BRAND_POINTS = [
  { icon: BookOpenIcon, text: 'پاسخ مستند از آیین‌نامه‌ها و مصوبه‌های آموزشی' },
  { icon: CheckCircleIcon, text: 'ارجاع به منبع در هر پاسخ، برای بررسی دقیق' },
  { icon: UserGroupIcon, text: 'دسترسی یکپارچه برای دانشجو، مسئول آموزش و مدیر' },
]

const REMEMBER_KEY = 'kntu_remembered_login'

function readRememberedLogin() {
  try {
    const raw = localStorage.getItem(REMEMBER_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (
      parsed &&
      typeof parsed.username === 'string' &&
      typeof parsed.password === 'string' &&
      parsed.username.trim() &&
      parsed.password
    ) {
      return parsed
    }
  } catch {
    /* ignore malformed storage */
  }
  return null
}

export default function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const toast = useToast()

  const isDemoMode =
    import.meta.env.VITE_DEMO_MODE === 'true' || import.meta.env.VITE_DEMO_MODE === '1'

  const nextParam = searchParams.get('next')
  const defaultDemoRole = isDemoMode ? 'supervisor' : ''
  const defaultDemoCredentials = DEMO_ROLES.find((role) => role.value === defaultDemoRole)

  // Remembered credentials take precedence over the demo prefill. The demo card
  // still fills the same fields when the user picks a role.
  const [rememberedLogin] = useState(readRememberedLogin)
  const initialCredentials = rememberedLogin ?? defaultDemoCredentials
  const rememberedRole =
    DEMO_ROLES.find((role) => role.username === initialCredentials?.username)?.value ?? ''

  const [username, setUsername] = useState(initialCredentials?.username ?? '')
  const [password, setPassword] = useState(initialCredentials?.password ?? '')
  const [selectedRole, setSelectedRole] = useState(rememberedRole || defaultDemoRole)
  const [rememberMe, setRememberMe] = useState(Boolean(rememberedLogin))
  const [acceptTerms, setAcceptTerms] = useState(false)
  const [termsError, setTermsError] = useState('')
  const [errors, setErrors] = useState({})
  const [loading, setLoading] = useState(false)
  const [showPassword, setShowPassword] = useState(false)
  const [capsLock, setCapsLock] = useState(false)

  const usernameRef = useRef(null)
  const passwordRef = useRef(null)
  const termsRef = useRef(null)

  const clearError = (field) => {
    setErrors((current) => {
      if (!current[field]) return current
      const next = { ...current }
      delete next[field]
      return next
    })
  }

  const handleRoleChange = (role) => {
    const credentials = DEMO_ROLES.find((item) => item.value === role)
    setSelectedRole(role)
    if (!credentials) return
    setUsername(credentials.username)
    setPassword(credentials.password)
    setErrors({})
  }

  const handleRememberChange = (event) => {
    const checked = event.target.checked
    setRememberMe(checked)
    if (!checked) {
      try {
        localStorage.removeItem(REMEMBER_KEY)
      } catch {
        /* ignore */
      }
    }
  }

  const handleTermsChange = (event) => {
    const checked = event.target.checked
    setAcceptTerms(checked)
    if (checked) setTermsError('')
  }

  const updateCapsLock = (event) => {
    if (typeof event.getModifierState === 'function') {
      setCapsLock(event.getModifierState('CapsLock'))
    }
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    if (loading) return

    const nextErrors = {}
    if (!username.trim()) nextErrors.username = 'شناسه کاربری را وارد کنید.'
    if (!password) nextErrors.password = 'گذرواژه را وارد کنید.'

    const termsMissing = !acceptTerms
    setTermsError(termsMissing ? 'برای ورود، پذیرش شرایط استفاده الزامی است.' : '')

    if (Object.keys(nextErrors).length > 0 || termsMissing) {
      setErrors(nextErrors)
      if (nextErrors.username) usernameRef.current?.focus()
      else if (nextErrors.password) passwordRef.current?.focus()
      else termsRef.current?.focus()
      return
    }

    setErrors({})
    setLoading(true)
    try {
      const user = await login(username.trim(), password, {
        acceptTerms,
        rememberMe,
      })

      try {
        if (rememberMe) {
          localStorage.setItem(
            REMEMBER_KEY,
            JSON.stringify({ username: username.trim(), password })
          )
        } else {
          localStorage.removeItem(REMEMBER_KEY)
        }
      } catch {
        /* storage can be unavailable in private browsing */
      }

      toast.success(`خوش آمدید، ${user.name}`)

      // Redirect priority (Phase 13.1):
      // 1. ?next= preserved from a protected route
      // 2. student -> /chat
      // 3. admin / supervisor -> /admin
      let nextTarget = null
      if (nextParam) {
        try {
          nextTarget = decodeURIComponent(nextParam)
        } catch {
          nextTarget = nextParam
        }
      }

      if (nextTarget && nextTarget.startsWith('/') && !nextTarget.startsWith('//')) {
        navigate(nextTarget, { replace: true })
      } else {
        const target =
          user.role === 'admin' || user.role === 'supervisor' ? '/admin' : '/chat'
        navigate(target, { replace: true })
      }
    } catch (error) {
      const status = error?.response?.status
      const detail = error?.response?.data?.detail
      if (status === 400 && typeof detail === 'string' && detail.includes('شرایط استفاده')) {
        setTermsError(detail)
        termsRef.current?.focus()
      } else {
        setErrors({
          password:
            status === 400 || status === 401
              ? 'شناسه کاربری یا گذرواژه نادرست است.'
              : 'ورود انجام نشد؛ اتصال را بررسی کنید و دوباره تلاش کنید.',
        })
        passwordRef.current?.focus()
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-page transition-colors duration-200">
      <SkipLink />

      <div className="mx-auto grid min-h-screen w-full max-w-[1440px] lg:grid-cols-2">
        {/* Brand panel: full story on desktop, compact header on mobile. */}
        <aside className="relative isolate overflow-hidden bg-primarySolid text-white">
          <div className="auth-brand-grid pointer-events-none absolute inset-0" aria-hidden="true" />
          <div className="relative flex h-full flex-col gap-5 px-5 py-6 sm:px-8 sm:py-8 lg:gap-8 lg:px-10 lg:py-12">
            <Link
              to="/"
              className="inline-flex w-fit items-center gap-3 rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/70 focus-visible:ring-offset-2 focus-visible:ring-offset-primarySolid"
            >
              <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-white ring-1 ring-white/20">
                <img src={kntuLogo} alt="" className="h-8 w-8" aria-hidden="true" />
              </span>
              <span className="min-w-0">
                <span className="block text-sm font-semibold leading-6">
                  دانشگاه صنعتی خواجه نصیرالدین طوسی
                </span>
                <span className="block text-meta text-white/80">
                  سامانه هوشمند پاسخگویی آموزشی
                </span>
              </span>
            </Link>

            <div className="max-w-lg lg:mt-6">
              <h1 className="text-lg font-bold leading-snug sm:text-2xl lg:text-3xl">
                پاسخ روشن به پرسش‌های آموزشی
              </h1>
              <p className="mt-2 hidden max-w-md text-sm leading-7 text-white/80 sm:mt-3 sm:block lg:text-body">
                پاسخ‌ها را از متن آیین‌نامه‌ها و مصوبه‌های آموزشی بگیرید و منبع هر جمله را
                خودتان بررسی کنید.
              </p>
            </div>

            <ul className="mt-2 hidden space-y-3 lg:block">
              {BRAND_POINTS.map((point) => {
                const Icon = point.icon
                return (
                  <li key={point.text} className="flex items-start gap-3 text-sm leading-7 text-white/85">
                    <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white/10 ring-1 ring-white/15">
                      <Icon className="h-[18px] w-[18px]" aria-hidden="true" />
                    </span>
                    <span>{point.text}</span>
                  </li>
                )
              })}
            </ul>

            <p className="mt-auto hidden border-t border-white/15 pt-5 text-meta leading-6 text-white/70 lg:block">
              این سامانه ابزار پژوهشی است و جایگزین نظر رسمی ادارهٔ آموزش نیست.
            </p>
          </div>
        </aside>

        {/* Form column */}
        <main
          id="main"
          tabIndex={-1}
          className="flex flex-1 items-start justify-center px-4 py-6 focus:outline-none sm:px-6 sm:py-8 lg:items-center lg:px-10 lg:py-12"
        >
          <div className="w-full max-w-md animate-fadeInUp">
            <div className="mb-4 flex items-center justify-between gap-3">
              <ThemeToggle />
              <Link
                to="/"
                className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-borderSubtle bg-surface px-3 text-xs font-medium text-subtle ui-hover-surface ui-press"
              >
                <ArrowRightIcon className="h-4 w-4" aria-hidden="true" />
                صفحه اصلی
              </Link>
            </div>

            <div className="rounded-2xl border border-borderSubtle bg-surface p-5 shadow-card sm:p-8">
              <div className="mb-6">
                <h2 className="text-lg font-bold text-ink sm:text-xl">ورود به حساب کاربری</h2>
                <p className="mt-1.5 text-sm leading-6 text-muted">
                  برای ادامه، شناسه کاربری و گذرواژهٔ خود را وارد کنید.
                </p>
              </div>

              <form onSubmit={handleSubmit} aria-busy={loading} noValidate className="space-y-4">
                <Field
                  id="login-username"
                  label="شناسه کاربری"
                  required
                  error={errors.username}
                  errorTestId="login-username-error"
                >
                  <Input
                    ref={usernameRef}
                    name="username"
                    type="text"
                    value={username}
                    onChange={(event) => {
                      setUsername(event.target.value)
                      clearError('username')
                    }}
                    placeholder="نام کاربری را وارد کنید"
                    autoComplete="username"
                    autoCapitalize="none"
                    spellCheck="false"
                    icon={UserIcon}
                    disabled={loading}
                    data-testid="login-username-input"
                  />
                </Field>

                <Field
                  id="login-password"
                  label="گذرواژه"
                  required
                  error={errors.password}
                  errorTestId="login-error-message"
                  hint={capsLock ? 'Caps Lock روشن است.' : undefined}
                >
                  <Input
                    ref={passwordRef}
                    name="password"
                    type={showPassword ? 'text' : 'password'}
                    value={password}
                    onChange={(event) => {
                      setPassword(event.target.value)
                      clearError('password')
                      updateCapsLock(event)
                    }}
                    onKeyDown={updateCapsLock}
                    onKeyUp={updateCapsLock}
                    onBlur={() => setCapsLock(false)}
                    placeholder="رمز عبور را وارد کنید"
                    autoComplete="current-password"
                    icon={LockClosedIcon}
                    disabled={loading}
                    data-testid="login-password-input"
                    endAdornment={
                      <button
                        type="button"
                        onClick={() => setShowPassword((visible) => !visible)}
                        aria-label={showPassword ? 'مخفی‌کردن رمز عبور' : 'نمایش رمز عبور'}
                        aria-pressed={showPassword}
                        title={showPassword ? 'مخفی‌کردن رمز عبور' : 'نمایش رمز عبور'}
                        className="flex h-11 w-11 items-center justify-center rounded-lg text-muted ui-hover-icon ui-press"
                      >
                        {showPassword ? (
                          <EyeSlashIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                        ) : (
                          <EyeIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                        )}
                      </button>
                    }
                  />
                </Field>

                <label
                  htmlFor="login-remember"
                  className="flex min-h-11 cursor-pointer items-center gap-2.5 text-sm text-subtle"
                  title="شناسه و گذرواژه در همین مرورگر ذخیره می‌شود"
                >
                  <input
                    id="login-remember"
                    name="remember"
                    type="checkbox"
                    checked={rememberMe}
                    onChange={handleRememberChange}
                    disabled={loading}
                    data-testid="login-remember-checkbox"
                    className="h-5 w-5 shrink-0 cursor-pointer rounded border-border accent-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-kntu-navy/40 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60 dark:border-night-border dark:focus-visible:ring-kntu-navyLight/40 dark:focus-visible:ring-offset-night-950"
                  />
                  <span>به خاطر بسپار</span>
                </label>

                <div className="space-y-1">
                  <div className="flex min-h-11 items-start gap-2.5">
                    <input
                      ref={termsRef}
                      id="login-terms"
                      name="terms"
                      type="checkbox"
                      checked={acceptTerms}
                      onChange={handleTermsChange}
                      disabled={loading}
                      aria-invalid={termsError ? 'true' : undefined}
                      aria-describedby={termsError ? 'login-terms-error' : undefined}
                      data-testid="login-terms-checkbox"
                      className="mt-0.5 h-5 w-5 shrink-0 cursor-pointer rounded border-border accent-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-kntu-navy/40 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60 dark:border-night-border dark:focus-visible:ring-kntu-navyLight/40 dark:focus-visible:ring-offset-night-950"
                    />
                    <div className="text-meta leading-6 text-muted">
                      <label htmlFor="login-terms" className="cursor-pointer">
                        با ورود، شرایط استفاده را می‌پذیرم.
                      </label>{' '}
                      <Link
                        to="/#privacy"
                        className="font-medium text-primary underline decoration-primary/40 underline-offset-4 dark:text-kntu-navyLight"
                      >
                        مشاهدهٔ متن شرایط
                      </Link>
                    </div>
                  </div>
                  {termsError && (
                    <p
                      id="login-terms-error"
                      data-testid="login-terms-error"
                      role="alert"
                      className="ps-7 text-meta text-danger"
                    >
                      {termsError}
                    </p>
                  )}
                </div>

                <Button
                  type="submit"
                  size="lg"
                  fullWidth
                  loading={loading}
                  loadingText="در حال ورود…"
                  data-testid="login-submit-button"
                  className="mt-1"
                >
                  ورود به سامانه
                </Button>

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <a
                    href="mailto:education@kntu.ac.ir?subject=%D8%B1%D8%A7%D9%87%D9%86%D9%85%D8%A7%DB%8C%20%D9%88%D8%B1%D9%88%D8%AF"
                    className="inline-flex min-h-11 items-center gap-1.5 rounded-lg px-1 text-xs font-medium text-primary ui-hover-surface dark:text-kntu-navyLight"
                  >
                    <LifebuoyIcon className="h-4 w-4" aria-hidden="true" />
                    راهنمای ورود / تماس با آموزش
                  </a>
                  <span className="text-meta text-muted">پاسخگویی در ساعات اداری</span>
                </div>
              </form>
            </div>

            {/* Demo-only role picker. It fills the same fields the form submits. */}
            {isDemoMode && (
              <div
                data-testid="demo-credentials-card"
                className="mt-4 rounded-xl border border-borderSubtle bg-surfaceSubtle p-4 animate-fadeIn"
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="text-xs font-medium text-ink">ورود سریع آزمایشی</p>
                  <span className="rounded-full bg-surfaceMuted px-2 py-0.5 text-meta font-medium text-muted">
                    Demo
                  </span>
                </div>
                <p className="mt-1 text-meta leading-6 text-muted">
                  نقش را انتخاب کنید تا شناسه و گذرواژهٔ همان نقش پر شود.
                </p>
                <SegmentedControl
                  options={DEMO_ROLES.map(({ value, label }) => ({ value, label }))}
                  value={selectedRole}
                  onChange={handleRoleChange}
                  ariaLabel="انتخاب نقش آزمایشی"
                  size="sm"
                  fullWidth
                  className="mt-3"
                />
              </div>
            )}
          </div>
        </main>
      </div>
    </div>
  )
}
