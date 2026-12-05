import { CheckIcon, MinusIcon, ShieldCheckIcon } from '@heroicons/react/24/outline'
import Badge from '../ui/Badge'
import Card from '../ui/Card'
import Table, { TBody, TD, TH, THead, TR } from '../ui/Table'
import SectionHeading from './SectionHeading'
import { ADMIN_NAV } from '../../config/nav'

// Human descriptions for the nav entries. The allowed/denied columns are
// derived from the same nav config the sidebar uses (`requiresSuper`), so the
// matrix cannot drift from the real menu without a visible diff.
const ROADMAP_NOTES = {
  '/admin': 'آمار، سلامت سامانه و کارهای امروز',
  '/admin/calendar': 'رویدادها و تقویم آموزشی',
  '/admin/documents': 'فهرست، فراداده و بازسازی ایندکس اسناد',
  '/admin/prompts': 'پرسش‌های پیشنهادی و پرتکرار',
  '/admin/announcements': 'اطلاعیه‌های بنر لندینگ',
  '/officer/ingest': 'بارگذاری و ساختاردهی آیین‌نامه',
  '/admin/users': 'کاربران، نقش‌ها و بازنشانی گذرواژه',
  '/admin/settings': 'مدل‌ها، تکه‌بندی و پارامترهای موتور',
  '/admin/profile': 'همین صفحه؛ حساب و امنیت',
}

function AccessMark({ allowed, label }) {
  return (
    <span
      className="inline-flex items-center gap-1.5 text-xs font-medium"
      aria-label={label}
    >
      {allowed ? (
        <>
          <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">
            <CheckIcon className="h-3.5 w-3.5" aria-hidden="true" />
          </span>
          <span className="text-emerald-700 dark:text-emerald-300">مجاز</span>
        </>
      ) : (
        <>
          <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-kntu-gray-100 text-kntu-gray-600 dark:bg-night-700 dark:text-night-muted">
            <MinusIcon className="h-3.5 w-3.5" aria-hidden="true" />
          </span>
          <span className="text-kntu-gray-600 dark:text-night-muted">غیرمجاز</span>
        </>
      )}
    </span>
  )
}

export default function AdminAccessMatrix({ isSuper }) {
  return (
    <Card className="p-4 sm:p-5" data-testid="access-matrix">
      <SectionHeading
        icon={ShieldCheckIcon}
        title="نقش و دسترسی‌ها"
        description="این ماتریس از همان منوی سراسری ساخته می‌شود؛ بخش‌های ویژهٔ مدیر کل با ستاره مشخص‌اند."
        action={
          <Badge
            variant={isSuper ? 'warning' : 'info'}
            label={isSuper ? 'شما: مدیر کل سامانه' : 'شما: مسئول آموزش دانشکده'}
          />
        }
      />

      <Table mobileCards ariaLabel="ماتریس نقش و دسترسی مدیران">
        <THead>
          <TR>
            <TH>بخش</TH>
            <TH>مدیر کل سامانه</TH>
            <TH>مسئول آموزش دانشکده</TH>
          </TR>
        </THead>
        <TBody>
          {ADMIN_NAV.map((item) => {
            const superAllowed = true
            const facultyAllowed = !item.requiresSuper
            return (
              <TR key={item.to}>
                <TD label="بخش">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-kntu-gray-900 dark:text-night-text">
                      {item.label}
                      {item.requiresSuper && (
                        <span className="ms-1 text-meta font-normal text-kntu-orange">
                          (ویژهٔ مدیر کل)
                        </span>
                      )}
                    </p>
                    <p className="mt-0.5 text-meta text-kntu-gray-600 dark:text-night-muted">
                      {ROADMAP_NOTES[item.to] || '—'}
                    </p>
                  </div>
                </TD>
                <TD label="مدیر کل سامانه">
                  <AccessMark allowed={superAllowed} label={`مدیر کل: ${item.label} مجاز`} />
                </TD>
                <TD label="مسئول آموزش دانشکده">
                  <AccessMark
                    allowed={facultyAllowed}
                    label={`مسئول دانشکده: ${item.label} ${
                      facultyAllowed ? 'مجاز' : 'غیرمجاز'
                    }`}
                  />
                </TD>
              </TR>
            )
          })}
        </TBody>
      </Table>

      <p className="mt-3 text-xs leading-relaxed text-kntu-gray-600 dark:text-night-muted">
        «تنظیمات سامانه» فقط برای مدیر کل باز است؛ مسئول دانشکده به‌جای آن از داشبورد و ابزارهای
        دانشکدهٔ خود استفاده می‌کند.
      </p>
    </Card>
  )
}
