import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  ArrowPathIcon,
  BuildingLibraryIcon,
  CheckIcon,
  ClockIcon,
  EnvelopeIcon,
  ExclamationTriangleIcon,
  IdentificationIcon,
  InformationCircleIcon,
  LockClosedIcon,
  PencilSquareIcon,
  ShieldCheckIcon,
  UserCircleIcon,
  XMarkIcon,
} from '@heroicons/react/24/outline'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import PageHeader from '../../components/layout/PageHeader'
import ContentContainer from '../../components/layout/ContentContainer'
import Badge from '../../components/ui/Badge'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import { Field, Input } from '../../components/ui/Field'
import Skeleton from '../../components/ui/Skeleton'
import AdminAccessMatrix from '../../components/profile/AdminAccessMatrix'
import AdminActivitySection from '../../components/profile/AdminActivitySection'
import Avatar from '../../components/profile/Avatar'
import PasswordForm from '../../components/profile/PasswordForm'
import SectionHeading from '../../components/profile/SectionHeading'
import SectionNav from '../../components/profile/SectionNav'
import useResource from '../../hooks/useResource'
import * as authService from '../../services/authService'
import { formatFaDateTime } from '../../utils/profile'

const SECTIONS = [
  { id: 'identity', label: 'هویت', icon: UserCircleIcon },
  { id: 'access', label: 'نقش و دسترسی', icon: ShieldCheckIcon },
  { id: 'activity', label: 'فعالیت اخیر', icon: ClockIcon },
  { id: 'security', label: 'امنیت', icon: LockClosedIcon },
]

const SECTION_IDS = SECTIONS.map((item) => item.id)

const TIERS = {
  super: { label: 'مدیر کل سامانه', variant: 'warning' },
  faculty: { label: 'مسئول آموزش دانشکده', variant: 'info' },
}

function InfoField({ icon: Icon, label, value, locked }) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-kntu-gray-200 bg-kntu-gray-50/60 p-3 dark:border-night-border dark:bg-night-900/40">
      <span className="mt-0.5 grid h-9 w-9 flex-shrink-0 place-items-center rounded-lg bg-kntu-gray-100 text-kntu-gray-600 dark:bg-night-800 dark:text-night-muted">
        <Icon className="h-[18px] w-[18px]" aria-hidden="true" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="text-xs text-kntu-gray-600 dark:text-night-muted">{label}</p>
        <p className="mt-0.5 break-words text-sm font-medium text-kntu-gray-900 dark:text-night-text">
          {value || '—'}
        </p>
      </div>
      {locked && (
        <span
          className="mt-0.5 inline-flex h-8 w-8 items-center justify-center text-kntu-gray-500 dark:text-night-muted"
          title="این اطلاعات از طرف مدیر کل سامانه مدیریت می‌شود"
        >
          <LockClosedIcon className="h-4 w-4" aria-hidden="true" />
        </span>
      )}
    </div>
  )
}

function AdminIdentitySection({ identity, user, isSuper, onSaved }) {
  const { refreshUser } = useAuth()
  const toast = useToast()
  const tier = TIERS[user?.admin_level] || TIERS.faculty
  const [editing, setEditing] = useState(false)
  const [form, setForm] = useState({ name: '', email: '', id_code: '', faculty: '' })
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)

  const startEdit = () => {
    setForm({
      name: user?.name || '',
      email: user?.email || '',
      id_code: user?.id_code || '',
      faculty: user?.faculty || '',
    })
    setErrors({})
    setEditing(true)
  }

  const cancelEdit = () => {
    setErrors({})
    setEditing(false)
  }

  const save = async (event) => {
    event.preventDefault()
    const nextErrors = {}
    if (!form.name.trim()) nextErrors.name = 'نام نمی‌تواند خالی باشد.'
    if (isSuper && form.email.trim() && !/^\S+@\S+\.\S+$/.test(form.email.trim())) {
      nextErrors.email = 'قالب پست الکترونیک معتبر نیست.'
    }
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return

    const payload = { name: form.name.trim() }
    if (isSuper) {
      payload.email = form.email.trim() || null
      payload.id_code = form.id_code.trim() || null
      payload.faculty = form.faculty.trim() || null
    }

    setSaving(true)
    try {
      const updated = await authService.updateMe(payload)
      refreshUser(updated)
      onSaved(updated)
      toast.success('اطلاعات حساب به‌روزرسانی شد')
      setEditing(false)
    } catch (err) {
      const detail = err?.response?.data?.detail || 'ذخیرهٔ اطلاعات ناموفق بود'
      setErrors({ form: detail })
      toast.error(detail)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div data-testid="profile-section-identity" className="space-y-5">
      {identity.loading && (
        <p
          data-testid="identity-loading"
          className="flex items-center gap-2 text-xs text-kntu-gray-600 dark:text-night-muted"
        >
          <Skeleton className="h-3 w-3 rounded-full" />
          در حال تازه‌سازی اطلاعات حساب…
        </p>
      )}

      {identity.error && (
        <div
          data-testid="identity-error"
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300"
        >
          <span className="flex items-center gap-2">
            <ExclamationTriangleIcon className="h-4 w-4 flex-shrink-0" aria-hidden="true" />
            اطلاعات از حافظهٔ نشست نمایش داده می‌شود؛ تازه‌سازی ناموفق بود.
          </span>
          <Button variant="ghost" size="md" icon={ArrowPathIcon} onClick={identity.reload}>
            تلاش دوباره
          </Button>
        </div>
      )}

      <Card className="p-4 sm:p-5">
        <SectionHeading
          icon={UserCircleIcon}
          title="کارت هویت"
          description={
            isSuper
              ? 'به‌عنوان مدیر کل، نام و اطلاعات اداری حساب خود را می‌توانید ویرایش کنید.'
              : 'نام نمایشی قابل ویرایش است؛ سایر اطلاعات اداری را مدیر کل سامانه مدیریت می‌کند.'
          }
          action={
            !editing && (
              <Button
                variant="outline"
                size="md"
                icon={PencilSquareIcon}
                onClick={startEdit}
                data-testid="identity-edit"
              >
                ویرایش اطلاعات
              </Button>
            )
          }
        />

        <div className="flex flex-wrap items-start gap-4">
          <Avatar name={user?.name} username={user?.username} testId="profile-avatar" />
          <div className="min-w-0 flex-1">
            {editing ? (
              <form onSubmit={save} className="space-y-3" data-testid="identity-form">
                <div className="grid gap-3 sm:grid-cols-2">
                  <Field label="نام نمایشی" error={errors.name} errorTestId="identity-name-error">
                    <Input
                      value={form.name}
                      onChange={(event) => setForm((prev) => ({ ...prev, name: event.target.value }))}
                      autoFocus
                      data-testid="identity-name-input"
                    />
                  </Field>
                  {isSuper && (
                    <Field label="پست الکترونیک" error={errors.email} errorTestId="identity-email-error">
                      <Input
                        type="email"
                        dir="ltr"
                        value={form.email}
                        onChange={(event) =>
                          setForm((prev) => ({ ...prev, email: event.target.value }))
                        }
                        data-testid="identity-email-input"
                      />
                    </Field>
                  )}
                  {isSuper && (
                    <Field label="شناسه پرسنلی">
                      <Input
                        dir="ltr"
                        value={form.id_code}
                        onChange={(event) =>
                          setForm((prev) => ({ ...prev, id_code: event.target.value }))
                        }
                        data-testid="identity-idcode-input"
                      />
                    </Field>
                  )}
                  {isSuper && (
                    <Field label="دانشکده">
                      <Input
                        value={form.faculty}
                        onChange={(event) =>
                          setForm((prev) => ({ ...prev, faculty: event.target.value }))
                        }
                        data-testid="identity-faculty-input"
                      />
                    </Field>
                  )}
                </div>

                {!isSuper && (
                  <p className="flex items-start gap-2 rounded-lg border border-kntu-gray-200 bg-kntu-gray-50 px-3 py-2 text-xs leading-relaxed text-kntu-gray-700 dark:border-night-border dark:bg-night-800 dark:text-night-muted">
                    <InformationCircleIcon className="mt-0.5 h-4 w-4 flex-shrink-0" aria-hidden="true" />
                    پست الکترونیک، شناسهٔ پرسنلی و دانشکده فقط توسط مدیر کل سامانه قابل تغییر
                    است؛ برای اصلاح با ایشان هماهنگ کنید.
                  </p>
                )}

                {errors.form && (
                  <p role="alert" data-testid="identity-backend-error" className="text-xs text-red-600 dark:text-red-400">
                    {errors.form}
                  </p>
                )}

                <div className="flex flex-wrap gap-2">
                  <Button type="submit" size="md" icon={CheckIcon} loading={saving} data-testid="identity-save">
                    ذخیرهٔ تغییرات
                  </Button>
                  <Button
                    variant="ghost"
                    size="md"
                    icon={XMarkIcon}
                    onClick={cancelEdit}
                    disabled={saving}
                    data-testid="identity-cancel"
                  >
                    انصراف
                  </Button>
                </div>
              </form>
            ) : (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <h2
                    data-testid="profile-name"
                    className="break-words text-lg font-bold text-kntu-gray-900 dark:text-night-text"
                  >
                    {user?.name || 'بدون نام'}
                  </h2>
                  <Badge variant={tier.variant} label={tier.label} />
                </div>
                <p className="mt-0.5 break-all text-xs text-kntu-gray-600 dark:text-night-muted" dir="ltr">
                  {user?.username ? `@${user.username}` : ''}
                </p>
                <p className="mt-1 text-xs text-kntu-gray-600 dark:text-night-muted">
                  سطح دسترسی: {tier.label}
                </p>
              </>
            )}
          </div>
        </div>

        <div className="mt-5 grid gap-3 sm:grid-cols-2">
          <InfoField icon={UserCircleIcon} label="نام کاربری" value={user?.username} locked />
          <InfoField icon={EnvelopeIcon} label="پست الکترونیک" value={user?.email} locked={!isSuper} />
          <InfoField icon={IdentificationIcon} label="شناسه پرسنلی" value={user?.id_code} locked={!isSuper} />
          <InfoField icon={BuildingLibraryIcon} label="دانشکده" value={user?.faculty} locked={!isSuper} />
          <InfoField
            icon={ClockIcon}
            label="آخرین ورود"
            value={formatFaDateTime(user?.last_login_at) || 'ثبت نشده'}
          />
          <InfoField
            icon={ShieldCheckIcon}
            label="نقش"
            value={tier.label}
          />
        </div>

        {!isSuper && (
          <div className="mt-4 flex items-start gap-2 rounded-lg border border-kntu-gray-200 bg-kntu-gray-50 px-3 py-2 text-xs leading-relaxed text-kntu-gray-700 dark:border-night-border dark:bg-night-800 dark:text-night-muted">
            <InformationCircleIcon className="mt-0.5 h-4 w-4 flex-shrink-0" aria-hidden="true" />
            <p>
              حساب شما سطح «مسئول آموزش دانشکده» دارد؛ فقط نام نمایشی در اختیار شماست و تغییر
              سایر فیلدها نیازمند مدیر کل سامانه است.
            </p>
          </div>
        )}
      </Card>
    </div>
  )
}

function SecuritySection({ user }) {
  return (
    <div data-testid="profile-section-security" className="space-y-5">
      <Card className="p-4 sm:p-5">
        <SectionHeading
          icon={LockClosedIcon}
          title="امنیت حساب"
          description="آخرین ورود و تغییر گذرواژهٔ حساب مدیر."
        />

        <div className="mb-5 grid gap-3 sm:grid-cols-2">
          <InfoField
            icon={ClockIcon}
            label="آخرین ورود موفق"
            value={formatFaDateTime(user?.last_login_at) || 'ثبت نشده'}
          />
          <InfoField
            icon={LockClosedIcon}
            label="نشست‌های فعال"
            value="فهرست نشست‌های فعال در این نسخه در دسترس نیست."
          />
        </div>

        <PasswordForm testIdPrefix="admin-password" />
      </Card>
    </div>
  )
}

export default function AdminProfilePage() {
  const { currentUser } = useAuth()
  const [params, setParams] = useSearchParams()

  const rawSection = params.get('section')
  const section = SECTION_IDS.includes(rawSection) ? rawSection : 'identity'

  useEffect(() => {
    // Keep the default section on a clean URL. Only replace an explicitly
    // invalid section so the rendered section and the URL never disagree.
    const raw = params.get('section')
    if (!raw || SECTION_IDS.includes(raw)) return
    const next = new URLSearchParams(params)
    next.set('section', 'identity')
    setParams(next, { replace: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const setSection = (id) => {
    const next = new URLSearchParams(params)
    next.set('section', id)
    setParams(next)
  }

  const identity = useResource(() => authService.getMe())
  const [override, setOverride] = useState(null)
  const user = override || identity.data || currentUser
  const isSuper = user?.role === 'admin' && user?.admin_level === 'super'

  return (
    <ContentContainer size="wide" className="space-y-6">
      <PageHeader
        title="پروفایل مدیر"
        breadcrumb={[{ label: 'داشبورد', to: '/admin' }, { label: 'پروفایل مدیر' }]}
        description="هویت، نقش و دسترسی، فعالیت اخیر و امنیت حساب مدیریتی."
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[240px_minmax(0,1fr)]">
        <SectionNav
          sections={SECTIONS}
          active={section}
          onSelect={setSection}
          ariaLabel="بخش‌های پروفایل مدیر"
          testIdPrefix="profile-nav"
        />

        <div className="min-w-0 space-y-5">
          {section === 'identity' && (
            <AdminIdentitySection
              identity={identity}
              user={user}
              isSuper={isSuper}
              onSaved={(updated) =>
                setOverride((previous) => ({ ...(previous || user || {}), ...updated }))
              }
            />
          )}
          {section === 'access' && <AdminAccessMatrix isSuper={isSuper} />}
          {section === 'activity' && <AdminActivitySection username={user?.username} />}
          {section === 'security' && <SecuritySection user={user} />}
        </div>
      </div>
    </ContentContainer>
  )
}
