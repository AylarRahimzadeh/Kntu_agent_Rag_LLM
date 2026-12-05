import {
  ArrowPathIcon,
  DocumentIcon,
  DocumentTextIcon,
  EyeIcon,
  PencilSquareIcon,
  TrashIcon,
} from '@heroicons/react/24/outline'
import Badge from '../ui/Badge'
import DropdownMenu from '../ui/DropdownMenu'
import Table, { TBody, TD, TH, THead, TR, TableEmpty } from '../ui/Table'
import Spinner from '../ui/Spinner'

function formatDate(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleDateString('fa-IR', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

function faNumber(value) {
  return String(value ?? '').replace(/\d/g, (digit) => '۰۱۲۳۴۵۶۷۸۹'[Number(digit)])
}

function typeLabel(type) {
  if (type === 'pdf') return 'PDF'
  if (type === 'markdown' || type === 'md') return 'Markdown'
  return type || '—'
}

function metadataComplete(doc) {
  if (typeof doc.metadata_complete === 'boolean') return doc.metadata_complete
  return Boolean(
    doc.metadata_confirmed &&
      doc.regulation_title &&
      doc.regulation_year &&
      doc.approval_date &&
      doc.issued_by
  )
}

export default function DocumentTable({
  documents,
  onDetails,
  onDeleteRequest,
  onReprocess,
  onEditMetadata,
  processingId,
  selectedIds = [],
  onToggleSelect,
  onToggleSelectAll,
  allVisibleSelected = false,
}) {
  return (
    <Table mobileCards ariaLabel="فهرست اسناد پایگاه دانش" className="border-0 md:border">
      <THead>
        <TR className="h-11">
          <TH className="w-10 pe-0">
            <input
              type="checkbox"
              checked={allVisibleSelected}
              onChange={onToggleSelectAll}
              className="h-4 w-4 rounded border-border text-primary focus:ring-kntu-navy"
              aria-label="انتخاب همهٔ اسناد این صفحه"
            />
          </TH>
          <TH>نام سند</TH>
          <TH>وضعیت</TH>
          <TH>سال</TH>
          <TH>نوع</TH>
          <TH>تاریخ بارگذاری</TH>
          <TH>شناسنامه</TH>
          <TH className="text-end">عملیات</TH>
        </TR>
      </THead>
      <TBody>
        {documents.length === 0 ? (
          <TableEmpty
            colSpan={8}
            title="سندی مطابق این فیلتر پیدا نشد"
            description="فیلترها را تغییر دهید یا یک سند تازه بارگذاری کنید."
          />
        ) : (
          documents.map((doc) => {
            const isPdf = doc.file_type === 'pdf'
            const busy = processingId === doc.id
            const selected = selectedIds.includes(doc.id)
            const complete = metadataComplete(doc)
            const FileIcon = isPdf ? DocumentIcon : DocumentTextIcon

            return (
              <TR
                key={doc.id}
                selected={selected}
                onClick={() => onDetails?.(doc)}
                data-testid={`document-row-${doc.id}`}
              >
                <TD label="" className="w-10 pe-0">
                  <input
                    type="checkbox"
                    checked={selected}
                    onClick={(event) => event.stopPropagation()}
                    onChange={() => onToggleSelect?.(doc.id)}
                    className="h-4 w-4 rounded border-border text-primary focus:ring-kntu-navy"
                    aria-label={`انتخاب ${doc.original_name}`}
                  />
                </TD>

                <TD label="" className="min-w-0">
                  <div className="flex min-w-0 items-start gap-2.5 text-start">
                    <span className="mt-0.5 grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-surfaceMuted text-muted">
                      <FileIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                    </span>
                    <div className="min-w-0">
                      <p className="max-w-[22rem] truncate font-medium text-ink">
                        {doc.original_name}
                      </p>
                      {doc.regulation_title ? (
                        <p className="mt-0.5 max-w-[22rem] truncate text-meta text-primary">
                          {doc.regulation_title}
                        </p>
                      ) : (
                        <p className="mt-0.5 text-meta text-muted">عنوان آیین‌نامه ثبت نشده</p>
                      )}
                    </div>
                  </div>
                </TD>

                <TD label="وضعیت">
                  <Badge value={doc.status} dot />
                </TD>

                <TD label="سال" numeric>
                  {doc.regulation_year ? (
                    <span className="whitespace-nowrap text-sm text-subtle">
                      {faNumber(doc.regulation_year)}
                    </span>
                  ) : (
                    <span className="text-meta text-warning">نامشخص</span>
                  )}
                </TD>

                <TD label="نوع">
                  <span className="whitespace-nowrap text-sm text-subtle">{typeLabel(doc.file_type)}</span>
                </TD>

                <TD label="تاریخ">
                  <span className="whitespace-nowrap text-sm text-subtle">{formatDate(doc.uploaded_at)}</span>
                </TD>

                <TD label="شناسنامه">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge
                      variant={complete ? 'success' : 'warning'}
                      label={complete ? 'کامل' : 'ناقص'}
                      dot
                      title={
                        complete
                          ? 'عنوان، سال، تاریخ، مرجع و تأیید شناسنامه ثبت شده است'
                          : 'یک یا چند فیلد شناسنامه ثبت/تأیید نشده است'
                      }
                    />
                    <Badge
                      variant={doc.is_current === false ? 'neutral' : 'info'}
                      label={doc.is_current === false ? 'نسخهٔ قدیمی' : 'نسخهٔ جاری'}
                    />
                  </div>
                </TD>

                <TD label="" className="justify-end">
                  <div onClick={(event) => event.stopPropagation()} className="flex justify-end">
                    <DropdownMenu
                      label={`گزینه‌های ${doc.original_name}`}
                      items={[
                        {
                          key: 'details',
                          label: 'مشاهدهٔ جزئیات',
                          icon: EyeIcon,
                          onClick: () => onDetails?.(doc),
                        },
                        {
                          key: 'metadata',
                          label: 'ویرایش شناسنامه',
                          icon: PencilSquareIcon,
                          onClick: () => onEditMetadata?.(doc),
                        },
                        {
                          key: 'reprocess',
                          label: busy ? 'در حال بازایندکس…' : 'بازایندکس سند',
                          icon: ArrowPathIcon,
                          disabled: busy,
                          onClick: () => onReprocess?.(doc),
                        },
                        { separator: true },
                        {
                          key: 'delete',
                          label: 'حذف سند',
                          icon: TrashIcon,
                          danger: true,
                          onClick: () => onDeleteRequest?.(doc),
                        },
                      ]}
                    />
                    {busy && <Spinner size="sm" className="ms-1 self-center" />}
                  </div>
                </TD>
              </TR>
            )
          })
        )}
      </TBody>
    </Table>
  )
}
