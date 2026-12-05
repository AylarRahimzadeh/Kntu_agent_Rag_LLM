import { useEffect, useMemo, useState } from 'react'
import {
  ExclamationTriangleIcon,
  IdentificationIcon,
  KeyIcon,
  ShieldCheckIcon,
  UserCircleIcon,
} from '@heroicons/react/24/outline'
import Modal from '../ui/Modal'
import Button from '../ui/Button'
import Toggle from '../ui/Toggle'
import { Field, Input, Select } from '../ui/Field'
import { withFacultyOptions } from '../../data/faculties'
import { useToast } from '../../context/ToastContext'
import * as adminService from '../../services/adminService'

function emptyForm() {
  return {
    username: '',
    password: '',
    name: '',
    email: '',
    id_code: '',
    faculty: '',
    role: 'student',
    admin_level: 'faculty',
    active: true,
  }
}

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

function SectionTitle({ icon: Icon, title, description }) {
  return (
    <div className="mb-3 flex items-start gap-2.5 border-b border-borderSubtle pb-2">
      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-kntu-navy/10 text-primary dark:bg-kntu-navyLight/15">
        <Icon className="h-[18px] w-[18px]" aria-hidden="true" />
      </span>
      <div className="min-w-0">
        <h3 className="text-sm font-semibold text-ink">{title}</h3>
        {description && <p className="mt-0.5 text-meta text-muted">{description}</p>}
      </div>
    </div>
  )
}

/**
 * Create/edit form in an end drawer (roadmap 2.3).
 * Immutable fields stay disabled while editing: username and role.
 */
export default function UserFormModal({
  open,
  onClose,
  mode,
  user,
  onSaved,
  actorIsSuper,
  facultyOptions = [],
}) {
  const toast = useToast()
  const [form, setForm] = useState(emptyForm())
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!open) return
    setErrors({})
    setFormError('')
    if (mode === 'edit' && user) {
      setForm({
        username: user.username,
        password: '',
        name: user.name || '',
        email: user.email || '',
        id_code: user.id_code || '',
        faculty: user.faculty || '',
        role: user.role,
        admin_level: user.admin_level || 'faculty',
        active: Boolean(user.active),
      })
    } else {
      setForm(emptyForm())
    }
  }, [open, mode, user])

  const options = useMemo(
    () => withFacultyOptions([...facultyOptions, form.faculty]),
    [facultyOptions, form.faculty]
  )

  const set = (patch) => {
    setForm((current) => ({ ...current, ...patch }))
    setErrors((current) => {
      const next = { ...current }
      Object.keys(patch).forEach((key) => delete next[key])
      return next
    })
    setFormError('')
  }

  const validate = () => {
    const next = {}
    if (!form.username.trim()) next.username = 'نام کاربری الزامی است.'
    if (!form.name.trim()) next.name = 'نام و نام خانوادگی الزامی است.'
    if (mode === 'create' && form.password.length < 4) {
      next.password = 'گذرواژه باید حداقل ۴ کاراکتر باشد.'
    }
    if (form.email.trim() && !EMAIL_PATTERN.test(form.email.trim())) {
      next.email = 'قالب پست الکترونیک معتبر نیست.'
    }
    setErrors(next)
    return Object.keys(next).length === 0
  }

  const submit = async (event) => {
    event.preventDefault()
    if (!validate()) return

    setSaving(true)
    setFormError('')
    try {
      let saved
      if (mode === 'create') {
        const payload = {
          username: form.username.trim(),
          password: form.password,
          name: form.name.trim(),
          email: form.email.trim() || null,
          id_code: form.id_code.trim() || null,
          faculty: form.faculty || null,
          role: form.role,
          active: form.active,
          admin_level: form.role === 'admin' ? form.admin_level : null,
        }
        saved = await adminService.createUser(payload)
        toast.success('کاربر جدید با موفقیت ایجاد شد')
      } else {
        const patch = {
          name: form.name.trim(),
          email: form.email.trim() || null,
          id_code: form.id_code.trim() || null,
          faculty: form.faculty || null,
          active: form.active,
        }
        if (form.role === 'admin' && actorIsSuper) {
          patch.admin_level = form.admin_level
        }
        saved = await adminService.updateUser(user.username, patch)
        toast.success('اطلاعات کاربر به‌روزرسانی شد')
      }
      onSaved?.(saved)
      onClose?.()
    } catch (err) {
      setFormError(err?.response?.data?.detail || 'ذخیره ناموفق بود. دوباره تلاش کنید.')
    } finally {
      setSaving(false)
    }
  }

  const isCreate = mode === 'create'
  const title = isCreate ? 'افزودن کاربر جدید' : `ویرایش حساب «${user?.name || ''}»`
  const accessHint = form.role === 'admin'
    ? form.admin_level === 'super'
      ? 'مدیر کل سامانه: همهٔ کاربران، تنظیمات موتور و حساب سایر مسئولان را مدیریت می‌کند.'
      : 'مسئول دانشکده: فقط دانشجویان همان دانشکده را می‌بیند و می‌تواند بسازد، ویرایش کند یا غیرفعال کند.'
    : 'دانشجو: به چت، منابع و پاسخ‌های ذخیره‌شدهٔ خودش دسترسی دارد و اجازهٔ مدیریت کاربران را ندارد.'

  return (
    <Modal
      open={open}
      onClose={() => {
        if (!saving) onClose?.()
      }}
      placement="end"
      size="lg"
      maxWidth="max-w-xl"
      title={title}
      description={isCreate ? 'حساب تازه با نقش و دسترسی مشخص' : 'ویرایش اطلاعات حساب و وضعیت دسترسی'}
      bodyClassName="space-y-6"
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={saving}>
            انصراف
          </Button>
          <Button type="submit" form="user-form" loading={saving} data-testid="user-form-submit">
            {isCreate ? 'ایجاد کاربر' : 'ذخیره تغییرات'}
          </Button>
        </>
      }
    >
      <form id="user-form" onSubmit={submit} className="space-y-6" data-testid="user-form" noValidate>
        {formError && (
          <div className="flex items-start gap-2 rounded-lg border border-danger/30 bg-danger/5 px-3 py-2.5">
            <ExclamationTriangleIcon className="mt-0.5 h-[18px] w-[18px] shrink-0 text-danger" aria-hidden="true" />
            <p className="text-sm leading-relaxed text-ink" role="alert">
              {formError}
            </p>
          </div>
        )}

        <section aria-labelledby="user-form-identity">
          <SectionTitle
            icon={IdentificationIcon}
            title="هویت"
            description="شناسهٔ ورود بعد از ایجاد قابل تغییر نیست."
          />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Field label="نام کاربری" required={isCreate} error={errors.username}>
              <Input
                value={form.username}
                onChange={(event) => set({ username: event.target.value })}
                disabled={!isCreate}
                required={isCreate}
                dir="ltr"
                autoComplete="username"
                data-autofocus
              />
            </Field>

            <Field label="نام و نام خانوادگی" required error={errors.name}>
              <Input
                value={form.name}
                onChange={(event) => set({ name: event.target.value })}
                required
                autoComplete="name"
              />
            </Field>

            <Field label="پست الکترونیک" error={errors.email}>
              <Input
                type="email"
                value={form.email}
                onChange={(event) => set({ email: event.target.value })}
                dir="ltr"
                autoComplete="email"
              />
            </Field>

            <Field label="شماره دانشجویی / شناسه پرسنلی">
              <Input
                value={form.id_code}
                onChange={(event) => set({ id_code: event.target.value })}
                dir="ltr"
                inputMode="numeric"
              />
            </Field>

            {isCreate && (
              <Field
                label="گذرواژه اولیه"
                required
                error={errors.password}
                hint="حداقل ۴ کاراکتر؛ کاربر می‌تواند بعد از ورود تغییر دهد."
                className="sm:col-span-2"
              >
                <Input
                  type="text"
                  value={form.password}
                  onChange={(event) => set({ password: event.target.value })}
                  required
                  minLength={4}
                  dir="ltr"
                  autoComplete="new-password"
                />
              </Field>
            )}
          </div>
        </section>

        <section aria-labelledby="user-form-access">
          <SectionTitle
            icon={ShieldCheckIcon}
            title="نقش و دسترسی"
            description="سطح دسترسی تعیین می‌کند چه کسانی را می‌توانید مدیریت کنید."
          />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Field label="نقش کاربر" hint={isCreate ? undefined : 'نقش بعد از ایجاد قابل تغییر نیست.'}>
              <Select
                value={form.role}
                onChange={(event) => set({ role: event.target.value })}
                disabled={!isCreate}
                data-testid="user-form-role"
              >
                <option value="student">دانشجو</option>
                {actorIsSuper && <option value="admin">مسئول آموزش</option>}
              </Select>
            </Field>

            {form.role === 'admin' && (
              <Field label="سطح دسترسی">
                <Select
                  value={form.admin_level}
                  onChange={(event) => set({ admin_level: event.target.value })}
                  disabled={!actorIsSuper}
                  data-testid="user-form-admin-level"
                >
                  <option value="faculty">مسئول آموزش دانشکده</option>
                  <option value="super">مدیر کل سامانه</option>
                </Select>
              </Field>
            )}
          </div>
          <div className="mt-3 flex items-start gap-2 rounded-lg border border-borderSubtle bg-surfaceSubtle px-3 py-2.5">
            <UserCircleIcon className="mt-0.5 h-[18px] w-[18px] shrink-0 text-primary" aria-hidden="true" />
            <p className="text-meta leading-relaxed text-subtle">{accessHint}</p>
          </div>
        </section>

        <section aria-labelledby="user-form-faculty">
          <SectionTitle
            icon={IdentificationIcon}
            title="دانشکده"
            description="برای فیلتر کاربران و دامنهٔ دسترسی مسئول دانشکده استفاده می‌شود."
          />
          <Field label="دانشکده" hint="در صورت نامشخص بودن، خالی بگذارید.">
            <Select
              value={form.faculty}
              onChange={(event) => set({ faculty: event.target.value })}
              data-testid="user-form-faculty"
            >
              <option value="">بدون دانشکده</option>
              {options.map((faculty) => (
                <option key={faculty} value={faculty}>
                  {faculty}
                </option>
              ))}
            </Select>
          </Field>
        </section>

        <section aria-labelledby="user-form-status">
          <SectionTitle
            icon={KeyIcon}
            title="وضعیت حساب"
            description="حساب غیرفعال اجازهٔ ورود ندارد، اما سابقه و پرسش‌هایش حفظ می‌شود."
          />
          <Toggle
            checked={form.active}
            onChange={(value) => set({ active: value })}
            label="حساب فعال"
            description={form.active ? 'کاربر می‌تواند وارد سامانه شود.' : 'ورود این کاربر مسدود است.'}
          />
        </section>
      </form>
    </Modal>
  )
}
