import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { ArrowPathIcon, ExclamationTriangleIcon, XMarkIcon } from '@heroicons/react/24/outline'
import PageHeader from '../../components/layout/PageHeader'
import ContentContainer from '../../components/layout/ContentContainer'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import ConfirmDialog from '../../components/ui/ConfirmDialog'
import EmptyState from '../../components/ui/EmptyState'
import Stepper from '../../components/ui/Stepper'
import ConverterStep from './ConverterStep'
import StructureReviewStep from './StructureReviewStep'
import PublishStep from './PublishStep'
import {
  approveJob,
  cancelJob,
  getJob,
} from '../../services/ingestionService'
import { useToast } from '../../context/ToastContext'

const WIZARD_STEPS = [
  { key: 'upload', label: 'بارگذاری و تبدیل PDF' },
  { key: 'review', label: 'بازبینی ساختار درختی' },
  { key: 'publish', label: 'تأیید و انتشار' },
]

function stepForStatus(status) {
  if (status === 'INDEXED' || status === 'APPROVED' || status === 'INDEXING') return 2
  if (status === 'CONVERTED' || status === 'REVIEWING') return 1
  return 0
}

export default function IngestionWizardPage() {
  const navigate = useNavigate()
  const { jobId: routeJobId } = useParams()
  const [searchParams] = useSearchParams()
  const queryJobId = searchParams.get('job_id')
  const initialJobId = routeJobId || queryJobId
  const toast = useToast()

  const [currentStepIndex, setCurrentStepIndex] = useState(0)
  const [activeJob, setActiveJob] = useState(null)
  const [initialLoading, setInitialLoading] = useState(Boolean(initialJobId))
  const [initialError, setInitialError] = useState('')
  const [reloadKey, setReloadKey] = useState(0)
  const [approving, setApproving] = useState(false)
  const [publishError, setPublishError] = useState('')
  const [reviewDirty, setReviewDirty] = useState(false)
  const [uploadDirty, setUploadDirty] = useState(false)
  const [exitOpen, setExitOpen] = useState(false)
  const [cancelOpen, setCancelOpen] = useState(false)
  const [cancelling, setCancelling] = useState(false)

  const activeJobRef = useRef(null)
  const flushRef = useRef(null)

  useEffect(() => {
    activeJobRef.current = activeJob
  }, [activeJob])

  // Resume a job from either /wizard/:jobId or /wizard?job_id=…
  useEffect(() => {
    if (!initialJobId) {
      setInitialLoading(false)
      setInitialError('')
      setActiveJob(null)
      activeJobRef.current = null
      setCurrentStepIndex(0)
      return undefined
    }
    if (
      activeJobRef.current &&
      String(activeJobRef.current.id) === String(initialJobId)
    ) {
      setInitialLoading(false)
      return undefined
    }
    let cancelled = false
    setInitialLoading(true)
    setInitialError('')
    getJob(initialJobId)
      .then((job) => {
        if (cancelled) return
        setActiveJob(job)
        activeJobRef.current = job
        setCurrentStepIndex(stepForStatus(job.status))
      })
      .catch((err) => {
        if (cancelled) return
        const msg =
          err.response?.data?.detail ||
          'عملیات بارگذاری موردنظر یافت نشد یا منقضی شده است.'
        setInitialError(msg)
        toast.error(msg)
      })
      .finally(() => {
        if (!cancelled) setInitialLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [initialJobId, reloadKey]) // eslint-disable-line react-hooks/exhaustive-deps

  const handleJobCreated = (job) => {
    setActiveJob(job)
    activeJobRef.current = job
    setReviewDirty(false)
    setUploadDirty(false)
    setPublishError('')
    setCurrentStepIndex(1)
    if (job?.id != null) {
      navigate(`/officer/ingest/wizard/${job.id}`, { replace: true })
    }
  }

  const handleApprove = async () => {
    if (!activeJob) return false
    setApproving(true)
    setPublishError('')
    try {
      if (flushRef.current) {
        const flushed = await flushRef.current()
        if (flushed === false) return false
      }
      const updated = await approveJob(activeJob.id)
      setActiveJob(updated)
      activeJobRef.current = updated
      setReviewDirty(false)
      setCurrentStepIndex(2)
      toast.success('آیین‌نامه با موفقیت در پایگاه دانش ایندکس شد.')
      return true
    } catch (err) {
      const msg =
        err.response?.data?.detail || 'خطا در نمایه‌سازی سند در پایگاه دانش'
      setPublishError(msg)
      toast.error(msg)
      return false
    } finally {
      setApproving(false)
    }
  }

  const handleStepClick = async (index) => {
    if (index >= currentStepIndex) return
    if (activeJob?.status === 'INDEXED') return
    if (flushRef.current) {
      const flushed = await flushRef.current()
      if (flushed === false) return
    }
    setPublishError('')
    setCurrentStepIndex(index)
  }

  const handleContinueToPublish = () => {
    setPublishError('')
    setCurrentStepIndex(2)
  }

  const handleBackToReview = () => {
    setPublishError('')
    setCurrentStepIndex(1)
  }

  const handleReset = () => {
    setActiveJob(null)
    activeJobRef.current = null
    setReviewDirty(false)
    setUploadDirty(false)
    setPublishError('')
    setCurrentStepIndex(0)
    navigate('/officer/ingest/wizard', { replace: true })
  }

  const handleExitRequest = () => {
    const hasWorkInProgress =
      reviewDirty ||
      uploadDirty ||
      Boolean(activeJob && activeJob.status !== 'INDEXED' && activeJob.status !== 'CANCELLED')
    if (hasWorkInProgress) {
      setExitOpen(true)
      return
    }
    navigate('/officer/ingest')
  }

  const handleCancelRequest = () => {
    if (!activeJob || activeJob.status === 'INDEXED') {
      navigate('/officer/ingest')
      return
    }
    setCancelOpen(true)
  }

  const handleConfirmCancel = async () => {
    if (!activeJob) {
      setCancelOpen(false)
      navigate('/officer/ingest')
      return
    }
    setCancelling(true)
    try {
      await cancelJob(activeJob.id)
      toast.success('عملیات بارگذاری لغو شد.')
      setCancelOpen(false)
      navigate('/officer/ingest')
    } catch (err) {
      toast.error(err.response?.data?.detail || 'خطا در لغو عملیات بارگذاری')
    } finally {
      setCancelling(false)
    }
  }

  return (
    <ContentContainer size="wide" className="space-y-5">
      <PageHeader
        title="بارگذاری آیین‌نامه"
        breadcrumb="پنل مسئول آموزش / بارگذاری اسناد / ویزارد"
        description="بارگذاری PDF، بازبینی ساختار و انتشار در پایگاه دانش — همه در یک میزکار."
        actions={[
          {
            label: 'خروج از ویزارد',
            icon: XMarkIcon,
            onClick: handleExitRequest,
          },
        ]}
      />

      <div className="lg:sticky lg:top-20 z-20">
        <Card className="p-3 sm:p-4 shadow-sm bg-white/95 dark:bg-night-850/95 backdrop-blur">
          <Stepper
            steps={WIZARD_STEPS}
            currentIndex={currentStepIndex}
            onStepClick={handleStepClick}
          />
        </Card>
      </div>

      <Card className="p-3 sm:p-5 lg:p-6 shadow-card">
        {initialLoading && (
          <div className="space-y-3" data-testid="wizard-loading" aria-busy="true">
            <div className="skeleton h-24 w-full rounded-xl" />
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
              <div className="skeleton lg:col-span-5 h-[420px] rounded-xl" />
              <div className="skeleton lg:col-span-7 h-[420px] rounded-xl" />
            </div>
          </div>
        )}

        {!initialLoading && initialError && (
          <div data-testid="wizard-error">
            <EmptyState
              icon={ExclamationTriangleIcon}
              title="بارگذاری موردنظر باز نشد"
              description={initialError}
              action={
                <>
                  <Button
                    variant="primary"
                    size="md"
                    icon={ArrowPathIcon}
                    onClick={() => setReloadKey((value) => value + 1)}
                  >
                    تلاش دوباره
                  </Button>
                  <Button
                    variant="secondary"
                    size="md"
                    onClick={() => navigate('/officer/ingest')}
                  >
                    بازگشت به فهرست
                  </Button>
                </>
              }
            />
          </div>
        )}

        {!initialLoading && !initialError && currentStepIndex === 0 && (
          <ConverterStep
            onJobCreated={handleJobCreated}
            onCancel={handleCancelRequest}
            onDirtyChange={setUploadDirty}
          />
        )}

        {!initialLoading && !initialError && currentStepIndex === 1 && activeJob && (
          <StructureReviewStep
            key={activeJob.id}
            jobId={activeJob.id}
            onCancel={handleCancelRequest}
            onContinue={handleContinueToPublish}
            onDirtyChange={setReviewDirty}
            registerFlush={(flush) => {
              flushRef.current = flush
            }}
          />
        )}

        {!initialLoading && !initialError && currentStepIndex === 2 && activeJob && (
          <PublishStep
            job={activeJob}
            onReset={handleReset}
            onApprove={handleApprove}
            onBackToReview={handleBackToReview}
            onCancel={handleCancelRequest}
            approving={approving}
            error={publishError}
          />
        )}
      </Card>

      <ConfirmDialog
        open={exitOpen}
        title="خروج از ویزارد"
        message={
          reviewDirty
            ? 'تغییرات ذخیره‌نشده دارید. با خروج، این تغییرات از بین می‌روند؛ اما عملیات بارگذاری در فهرست باقی می‌ماند و می‌توانید بعداً ادامه دهید.'
            : 'از ویزارد خارج می‌شوید؟ عملیات بارگذاری در فهرست باقی می‌ماند و می‌توانید بعداً ادامه دهید.'
        }
        confirmLabel="بله، خارج شو"
        cancelLabel="ادامهٔ کار"
        onConfirm={() => {
          setExitOpen(false)
          navigate('/officer/ingest')
        }}
        onClose={() => setExitOpen(false)}
      />

      <ConfirmDialog
        open={cancelOpen}
        title="لغو عملیات بارگذاری"
        message={
          activeJob
            ? `عملیات «${activeJob.original_filename || `#${activeJob.id}`}» لغو می‌شود و از فهرست خارج خواهد شد. این کار قابل بازگشت نیست.`
            : 'این عملیات لغو می‌شود.'
        }
        confirmLabel="بله، لغو کن"
        cancelLabel="انصراف"
        danger
        loading={cancelling}
        onConfirm={handleConfirmCancel}
        onClose={() => !cancelling && setCancelOpen(false)}
      />
    </ContentContainer>
  )
}
