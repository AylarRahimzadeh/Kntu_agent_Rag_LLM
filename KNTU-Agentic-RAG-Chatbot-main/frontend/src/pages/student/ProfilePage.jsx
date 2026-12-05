import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  ArrowPathIcon,
  BookmarkIcon,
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
  SparklesIcon,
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
import Avatar from '../../components/profile/Avatar'
import PasswordForm from '../../components/profile/PasswordForm'
import SavedAnswersSection from '../../components/profile/SavedAnswersSection'
import SectionHeading from '../../components/profile/SectionHeading'
import SectionNav from '../../components/profile/SectionNav'
import StudentMemorySection from '../../components/profile/StudentMemorySection'
import useResource from '../../hooks/useResource'
import * as authService from '../../services/authService'
import { formatFaDateTime } from '../../utils/profile'

const SECTIONS = [
  { id: 'identity', label: 'هویت', icon: UserCircleIcon },
  { id: 'memory', label: 'حافظهٔ دانشجو', icon: SparklesIcon },
  { id: 'saved', label: 'پاسخ‌های ذخیره‌شده', icon: BookmarkIcon },
  { id: 'security', label: 'امنیت', icon: ShieldCheckIcon },
]

const SECTION_IDS = SECTIONS.map((item) => item.id)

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
          title="این اطلاعات توسط اداره آموزش مدیریت می‌شود"
        >
          <LockClosedIcon className="h-4 w-4" aria-hidden="true" />
        </span>
      )}
    </div>
  )
}

function IdentitySection({ identity, user, onSavedName }) {
  const { refreshUser } = useAuth()
  const toast = useToast()
  const [editing, setEditing] = useState(false)
  const [nameDraft, setNameDraft] = useState(user?.name || '')
  const [nameError, setNameError] = useState('')
  const [saving, setSaving] = useState(false)

  const startEdit = () => {
    setNameDraft(user?.name || '')
    setNameError('')
    setEditing(true)
  }

  const cancelEdit = () => {
    setNameDraft(user?.name || '')
    setNameError('')
    setEditing(false)
  }

  const saveName = async (event) => {
    event.preventDefault()
    const trimmed = nameDraft.trim()
    if (!trimmed) {
      setNameError('نام نمی‌تواند خالی باشد.')
      return
    }
    setNameError('')
    setSaving(true)
    try {
      const updated = await authService.updateMe({ name: trimmed })
      refreshUser(updated)
      onSavedName(updated)
      toast.success('نام نمایشی به‌روزرسانی شد')
      setEditing(false)
    } catch (err) {
      const detail = err?.response?.data?.detail || 'به‌روزرسانی نام ناموفق بود'
      setNameError(detail)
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
          description="نام نمایشی را می‌توانید ویرایش کنید؛ اطلاعات دانشگاهی فقط توسط اداره آموزش قابل تغییر است."
        />

        <div className="flex flex-wrap items-start gap-4">
          <Avatar name={user?.name} username={user?.username} testId="profile-avatar" />
          <div className="min-w-0 flex-1">
            {editing ? (
              <form onSubmit={saveName} className="space-y-2" data-testid="identity-name-form">
                <Field label="نام نمایشی" error={nameError} errorTestId="identity-name-error">
                  <Input
                    value={nameDraft}
                    onChange={(event) => {
                      setNameDraft(event.target.value)
                      setNameError('')
                    }}
                    autoFocus
                    data-testid="identity-name-input"
                  />
                </Field>
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="submit"
                    size="md"
                    icon={CheckIcon}
                    loading={saving}
                    data-testid="identity-name-save"
                  >
                    ذخیرهٔ نام
                  </Button>
                  <Button
                    variant="ghost"
                    size="md"
                    icon={XMarkIcon}
                    onClick={cancelEdit}
                    disabled={saving}
                    data-testid="identity-name-cancel"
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
                  <Button
                    variant="ghost"
                    size="md"
                    icon={PencilSquareIcon}
                    onClick={startEdit}
                    aria-label="ویرایش نام نمایشی"
                    data-testid="identity-edit-name"
                  >
                    ویرایش نام
                  </Button>
                </div>
                <p className="mt-0.5 break-all text-xs text-kntu-gray-600 dark:text-night-muted" dir="ltr">
                  {user?.username ? `@${user.username}` : ''}
                </p>
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <Badge value={user?.role} />
                </div>
              </>
            )}
          </div>
        </div>

        <div className="mt-5 grid gap-3 sm:grid-cols-2">
          <InfoField icon={UserCircleIcon} label="نام کاربری" value={user?.username} locked />
          <InfoField
            icon={IdentificationIcon}
            label="شماره دانشجویی"
            value={user?.id_code}
            locked
          />
          <InfoField icon={BuildingLibraryIcon} label="دانشکده" value={user?.faculty} locked />
          <InfoField icon={EnvelopeIcon} label="پست الکترونیک دانشگاهی" value={user?.email} locked />
          <InfoField
            icon={ClockIcon}
            label="آخرین ورود"
            value={formatFaDateTime(user?.last_login_at) || 'ثبت نشده'}
          />
          <InfoField
            icon={ShieldCheckIcon}
            label="پذیرش آخرین آیین‌نامه"
            value={formatFaDateTime(user?.terms_accepted_at) || 'ثبت نشده'}
          />
        </div>

        <div className="mt-4 flex items-start gap-2 rounded-lg border border-kntu-gray-200 bg-kntu-gray-50 px-3 py-2 text-xs leading-relaxed text-kntu-gray-700 dark:border-night-border dark:bg-night-800 dark:text-night-muted">
          <InformationCircleIcon className="mt-0.5 h-4 w-4 flex-shrink-0" aria-hidden="true" />
          <p>
            شماره دانشجویی، دانشکده و ایمیل دانشگاهی مالکیت اداره آموزش را دارند و در این صفحه
            فقط خواندنی‌اند. برای اصلاح، با مسئول آموزش دانشکده تماس بگیرید.
          </p>
        </div>
      </Card>
    </div>
  )
}

function SecuritySection({ user }) {
  return (
    <div data-testid="profile-section-security" className="space-y-5">
      <Card className="p-4 sm:p-5">
        <SectionHeading
          icon={ShieldCheckIcon}
          title="امنیت حساب"
          description="آخرین ورود و تغییر گذرواژهٔ حساب دانشجویی."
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

        <PasswordForm testIdPrefix="student-password" />
      </Card>
    </div>
  )
}

export default function ProfilePage() {
  const { currentUser } = useAuth()
  const [params, setParams] = useSearchParams()

  const rawSection = params.get('section')
  const section = SECTION_IDS.includes(rawSection) ? rawSection : 'identity'

  useEffect(() => {
    if (!params.get('section')) {
      const next = new URLSearchParams(params)
      next.set('section', 'identity')
      setParams(next, { replace: true })
    }
    // Only ensure the parameter exists once; navigation pushes its own state.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const setSection = (id) => {
    const next = new URLSearchParams(params)
    next.set('section', id)
    // Push so Back/Forward move between sections.
    setParams(next)
  }

  const identity = useResource(() => authService.getMe())
  const [override, setOverride] = useState(null)
  const user = override || identity.data || currentUser

  return (
    <ContentContainer size="wide" className="space-y-6">
      <PageHeader
        title="پروفایل من"
        breadcrumb={[{ label: 'خانه', to: '/dashboard' }, { label: 'پروفایل من' }]}
        description="هویت، حافظهٔ آموزشی، پاسخ‌های ذخیره‌شده و امنیت حساب در یک نگاه."
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[240px_minmax(0,1fr)]">
        <SectionNav
          sections={SECTIONS}
          active={section}
          onSelect={setSection}
          ariaLabel="بخش‌های پروفایل دانشجو"
          testIdPrefix="profile-nav"
        />

        <div className="min-w-0 space-y-5">
          {section === 'identity' && (
            <IdentitySection
              identity={identity}
              user={user}
              onSavedName={(updated) =>
                setOverride((previous) => ({ ...(previous || user || {}), ...updated }))
              }
            />
          )}
          {section === 'memory' && <StudentMemorySection />}
          {section === 'saved' && <SavedAnswersSection />}
          {section === 'security' && <SecuritySection user={user} />}
        </div>
      </div>
    </ContentContainer>
  )
}
