import { useEffect, useState } from 'react'
import { KeyIcon } from '@heroicons/react/24/outline'
import Modal from '../ui/Modal'
import Button from '../ui/Button'
import { Field, Input } from '../ui/Field'
import { useToast } from '../../context/ToastContext'
import * as adminService from '../../services/adminService'

export default function PasswordResetDialog({ open, onClose, user }) {
  const toast = useToast()
  const [pw, setPw] = useState('')
  const [confirm, setConfirm] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (open) {
      setPw('')
      setConfirm('')
    }
  }, [open])

  const submit = async () => {
    if (pw.length < 4) {
      toast.error('گذرواژه باید حداقل ۴ کاراکتر باشد')
      return
    }
    if (pw !== confirm) {
      toast.error('تکرار گذرواژه مطابقت ندارد')
      return
    }
    setSaving(true)
    try {
      await adminService.resetUserPassword(user.username, pw)
      toast.success(`گذرواژه «${user.name}» بازنشانی شد`)
      onClose?.()
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'بازنشانی ناموفق بود')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={() => {
        if (!saving) onClose?.()
      }}
      title="بازنشانی گذرواژه"
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={saving}>
            انصراف
          </Button>
          <Button onClick={submit} loading={saving} disabled={!pw || !confirm}>
            تأیید و بازنشانی
          </Button>
        </>
      }
    >
      <div className="mb-4 flex items-start gap-3 rounded-lg border border-warning bg-orange-50 p-3 dark:bg-orange-950/30">
        <KeyIcon className="mt-0.5 h-5 w-5 shrink-0 text-warning" aria-hidden="true" />
        <p className="text-xs leading-relaxed text-ink">
          گذرواژهٔ جدید برای «{user?.name}» تعیین می‌شود. گذرواژهٔ فعلی قابل بازیابی نیست.
        </p>
      </div>

      <div className="space-y-3">
        <Field label="گذرواژه جدید" hint="حداقل ۴ کاراکتر. برای ورود کاراکترهای لاتین، فیلد از چپ به راست است.">
          <Input
            type="text"
            value={pw}
            onChange={(e) => setPw(e.target.value)}
            dir="ltr"
            autoComplete="new-password"
            data-autofocus
          />
        </Field>
        <Field label="تکرار گذرواژه">
          <Input
            type="text"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            dir="ltr"
            autoComplete="new-password"
          />
        </Field>
      </div>
    </Modal>
  )
}
