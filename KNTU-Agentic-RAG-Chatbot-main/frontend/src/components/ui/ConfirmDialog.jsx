import { useEffect, useState } from 'react'
import Modal from './Modal'
import Button from './Button'
import { Field, Input } from './Field'

/**
 * Confirmation dialog on top of the shared Modal.
 *
 * For destructive or irreversible actions pass `confirmPhrase` — the confirm
 * button stays disabled until the user types that exact text.
 */
export default function ConfirmDialog({
  open,
  onClose,
  onConfirm,
  title = 'تأیید عملیات',
  message,
  confirmLabel = 'تأیید',
  cancelLabel = 'انصراف',
  danger = false,
  loading = false,
  confirmPhrase,
  children,
}) {
  const [typed, setTyped] = useState('')

  useEffect(() => {
    if (open) setTyped('')
  }, [open])

  const phraseOk = !confirmPhrase || typed.trim() === confirmPhrase

  return (
    <Modal
      open={open}
      onClose={() => {
        if (!loading) onClose?.()
      }}
      title={title}
      size="sm"
      closeOnBackdrop={!loading}
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={loading}>
            {cancelLabel}
          </Button>
          <Button
            variant={danger ? 'danger' : 'primary'}
            onClick={onConfirm}
            loading={loading}
            disabled={!phraseOk}
          >
            {confirmLabel}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {message && (
          <p className="text-sm leading-relaxed text-subtle dark:text-night-muted">{message}</p>
        )}
        {children}
        {confirmPhrase && (
          <Field
            label={`برای تأیید، عبارت «${confirmPhrase}» را تایپ کنید`}
            hint="این عملیات قابل بازگشت نیست."
          >
            <Input
              value={typed}
              onChange={(event) => setTyped(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' && phraseOk && !loading) {
                  event.preventDefault()
                  onConfirm?.()
                }
              }}
              placeholder={confirmPhrase}
              autoComplete="off"
              data-autofocus
            />
          </Field>
        )}
      </div>
    </Modal>
  )
}
