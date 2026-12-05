import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  ChevronRightIcon,
  ChevronLeftIcon,
  PlusIcon,
  PencilSquareIcon,
  TrashIcon,
} from '@heroicons/react/24/outline'
import PageHeader from '../../components/layout/PageHeader'
import ContentContainer from '../../components/layout/ContentContainer'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Modal from '../../components/ui/Modal'
import { Field, Input, Select, Textarea } from '../../components/ui/Field'
import * as calendarService from '../../services/calendarService'
import {
  JALALI_MONTHS,
  WEEKDAYS,
  WEEKDAYS_SHORT,
  addJalaliMonths,
  buildMonthGrid,
  formatJalali,
  isoFromJalali,
  jalaliFromIso,
  jalaaliMonthLength,
  toPersianDigits,
  todayIso,
} from '../../utils/jalali'

const AUDIENCES = [
  { key: 'bachelor', label: 'کارشناسی' },
  { key: 'master', label: 'ارشد' },
  { key: 'phd', label: 'دکترا' },
  { key: 'all', label: 'همه مقاطع' },
]

const EVENT_TYPES = [
  { key: 'add_drop', label: 'حذف و اضافه' },
  { key: 'exam', label: 'امتحان' },
  { key: 'other', label: 'سایر' },
]

const AUDIENCE_STYLES = {
  bachelor: {
    chip: 'bg-blue-100 text-blue-800 border-blue-300 dark:bg-blue-950/40 dark:text-blue-200 dark:border-blue-800',
    dot: 'bg-blue-500',
  },
  master: {
    chip: 'bg-violet-100 text-violet-800 border-violet-300 dark:bg-violet-950/40 dark:text-violet-200 dark:border-violet-800',
    dot: 'bg-violet-500',
  },
  phd: {
    chip: 'bg-emerald-100 text-emerald-800 border-emerald-300 dark:bg-emerald-950/40 dark:text-emerald-200 dark:border-emerald-800',
    dot: 'bg-emerald-500',
  },
  all: {
    chip: 'bg-kntu-gray-200 text-kntu-gray-800 border-kntu-gray-300 dark:bg-night-700 dark:text-night-text dark:border-night-border',
    dot: 'bg-kntu-gray-500',
  },
}

const audienceLabel = (key) => AUDIENCES.find((a) => a.key === key)?.label || key
const typeLabel = (key) => EVENT_TYPES.find((t) => t.key === key)?.label || key

const pad2 = (n) => String(n).padStart(2, '0')
const rangeCovers = (event, iso) =>
  event.start_date <= iso && (event.end_date || event.start_date) >= iso

function DateSelects({ value, onChange, years, label }) {
  const days = jalaaliMonthLength(value.jy, value.jm)
  const set = (patch) => onChange({ ...value, ...patch })
  const inputClass =
    'h-11 rounded-lg border border-border bg-surface text-sm px-2 text-ink focus:outline-none focus-visible:outline-none focus:border-primary focus:ring-2 focus:ring-primary'

  return (
    <fieldset>
      <legend className="mb-1 block text-xs font-medium text-subtle dark:text-night-muted">{label}</legend>
      <div className="flex items-center gap-1.5">
        <select
          className={inputClass}
          value={value.jd}
          onChange={(e) => set({ jd: Number(e.target.value) })}
          aria-label={`${label} — روز`}
        >
          {Array.from({ length: days }, (_, i) => i + 1).map((d) => (
            <option key={d} value={d}>{toPersianDigits(d)}</option>
          ))}
        </select>
        <select
          className={inputClass}
          value={value.jm}
          onChange={(e) => set({ jm: Number(e.target.value), jd: 1 })}
          aria-label={`${label} — ماه`}
        >
          {JALALI_MONTHS.map((m, i) => (
            <option key={m} value={i + 1}>{m}</option>
          ))}
        </select>
        <select
          className={inputClass}
          value={value.jy}
          onChange={(e) => set({ jy: Number(e.target.value), jd: 1 })}
          aria-label={`${label} — سال`}
        >
          {years.map((y) => (
            <option key={y} value={y}>{toPersianDigits(y)}</option>
          ))}
        </select>
      </div>
    </fieldset>
  )
}

function EventModal({ open, initialDateIso, editing, years, onClose, onSubmit, onDelete }) {
  const initial = useMemo(() => {
    const base = editing?.start_date || initialDateIso
    const start = jalaliFromIso(base)
    const end = jalaliFromIso(editing?.end_date || base)
    return {
      title: editing?.title || '',
      description: editing?.description || '',
      event_type: editing?.event_type || 'add_drop',
      audience: editing?.audience || 'all',
      startJy: start.jy,
      startJm: start.jm,
      startJd: start.jd,
      multiDay: Boolean(editing?.end_date),
      endJy: end.jy,
      endJm: end.jm,
      endJd: end.jd,
    }
  }, [editing, initialDateIso])

  const [form, setForm] = useState(initial)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (open) {
      setForm(initial)
      setError('')
    }
  }, [open, initial])

  if (!open) return null

  const submit = async () => {
    const startIso = isoFromJalali(form.startJy, form.startJm, form.startJd)
    const endIso = form.multiDay
      ? isoFromJalali(form.endJy, form.endJm, form.endJd)
      : null
    if (!form.title.trim()) {
      setError('عنوان رویداد الزامی است.')
      return
    }
    if (endIso && endIso < startIso) {
      setError('تاریخ پایان نمی‌تواند قبل از شروع باشد.')
      return
    }
    setSaving(true)
    setError('')
    try {
      await onSubmit({
        title: form.title.trim(),
        description: form.description.trim() || null,
        event_type: form.event_type,
        audience: form.audience,
        start_date: startIso,
        end_date: endIso,
      })
      onClose()
    } catch (err) {
      setError(err?.response?.data?.detail || 'ذخیره رویداد ناموفق بود.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={editing ? 'ویرایش رویداد تقویم' : 'افزودن رویداد تقویم'}
      size="md"
      footer={
        <div className="flex w-full flex-wrap items-center justify-between gap-2">
          {editing ? (
            <Button variant="ghost" icon={TrashIcon} onClick={onDelete} className="!text-danger">
              حذف
            </Button>
          ) : (
            <span />
          )}
          <div className="flex items-center gap-2">
            <Button variant="secondary" onClick={onClose}>انصراف</Button>
            <Button onClick={submit} loading={saving}>ذخیره</Button>
          </div>
        </div>
      }
    >
      <div className="space-y-4">
        <Field label="عنوان" required>
          <Input
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            placeholder="مثلاً حذف و اضافه کارشناسی"
            required
            data-autofocus
          />
        </Field>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field label="نوع">
            <Select
              value={form.event_type}
              onChange={(e) => setForm({ ...form, event_type: e.target.value })}
            >
              {EVENT_TYPES.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
            </Select>
          </Field>
          <Field label="مقطع">
            <Select
              value={form.audience}
              onChange={(e) => setForm({ ...form, audience: e.target.value })}
            >
              {AUDIENCES.map((a) => <option key={a.key} value={a.key}>{a.label}</option>)}
            </Select>
          </Field>
        </div>

        <DateSelects
          label="تاریخ شروع"
          years={years}
          value={{ jy: form.startJy, jm: form.startJm, jd: form.startJd }}
          onChange={(v) => setForm({ ...form, startJy: v.jy, startJm: v.jm, startJd: v.jd })}
        />

        <label className="flex items-center gap-2 text-sm text-ink">
          <input
            type="checkbox"
            checked={form.multiDay}
            onChange={(e) => setForm({ ...form, multiDay: e.target.checked })}
            className="h-4 w-4 rounded border-kntu-gray-300 text-kntu-navy focus:ring-kntu-navy dark:border-night-border dark:bg-night-900"
          />
          چندروزه است (تاریخ پایان دارد)
        </label>

        {form.multiDay && (
          <DateSelects
            label="تاریخ پایان"
            years={years}
            value={{ jy: form.endJy, jm: form.endJm, jd: form.endJd }}
            onChange={(v) => setForm({ ...form, endJy: v.jy, endJm: v.jm, endJd: v.jd })}
          />
        )}

        <Field label="توضیح (اختیاری)">
          <Textarea
            rows={2}
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            placeholder="جزئیات، لینک یا نکته‌ای برای همکاران"
          />
        </Field>

        {error && (
          <p role="alert" className="text-xs text-danger">
            {error}
          </p>
        )}
      </div>
    </Modal>
  )
}

export default function ManagementPage() {
  const today = todayIso()
  const todayJalali = jalaliFromIso(today)

  const [cursor, setCursor] = useState({ jy: todayJalali.jy, jm: todayJalali.jm })
  const [selectedIso, setSelectedIso] = useState(today)
  const [data, setData] = useState({ events: [], notes: [] })
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')

  const [note, setNote] = useState('')
  const [noteSaving, setNoteSaving] = useState(false)
  const [noteSavedAt, setNoteSavedAt] = useState(null)

  const [modalOpen, setModalOpen] = useState(false)
  const [editingEvent, setEditingEvent] = useState(null)

  const weeks = useMemo(() => buildMonthGrid(cursor.jy, cursor.jm, today), [cursor, today])
  const monthStart = useMemo(() => isoFromJalali(cursor.jy, cursor.jm, 1), [cursor])
  const monthEnd = useMemo(
    () => isoFromJalali(cursor.jy, cursor.jm, jalaaliMonthLength(cursor.jy, cursor.jm)),
    [cursor]
  )
  const years = useMemo(
    () => Array.from({ length: 5 }, (_, i) => todayJalali.jy - 1 + i),
    [todayJalali.jy]
  )

  const loadMonth = useCallback(async () => {
    setLoading(true)
    setLoadError('')
    try {
      const payload = await calendarService.getCalendarRange(monthStart, monthEnd)
      setData({ events: payload.events || [], notes: payload.notes || [] })
    } catch (err) {
      setLoadError(err?.response?.data?.detail || 'بارگذاری تقویم ناموفق بود.')
    } finally {
      setLoading(false)
    }
  }, [monthStart, monthEnd])

  useEffect(() => { loadMonth() }, [loadMonth])

  const notesByDate = useMemo(() => {
    const map = {}
    for (const n of data.notes) map[n.note_date] = n
    return map
  }, [data.notes])

  const dayEvents = useMemo(
    () => data.events.filter((e) => rangeCovers(e, selectedIso)),
    [data.events, selectedIso]
  )

  useEffect(() => {
    if (notesByDate[selectedIso]) setNote(notesByDate[selectedIso].content || '')
    else setNote('')
    setNoteSavedAt(notesByDate[selectedIso]?.updated_at || null)
  }, [selectedIso, notesByDate])

  const saveNote = async () => {
    setNoteSaving(true)
    try {
      const saved = await calendarService.saveDailyNote(selectedIso, note)
      setData((prev) => {
        const others = prev.notes.filter((n) => n.note_date !== selectedIso)
        return { ...prev, notes: [...others, saved] }
      })
      setNoteSavedAt(saved.updated_at || new Date().toISOString())
    } catch {
      setLoadError('ذخیره یادداشت ناموفق بود.')
    } finally {
      setNoteSaving(false)
    }
  }

  const submitEvent = async (payload) => {
    if (editingEvent) {
      const updated = await calendarService.updateCalendarEvent(editingEvent.id, payload)
      setData((prev) => ({
        ...prev,
        events: prev.events.map((e) => (e.id === updated.id ? updated : e)),
      }))
    } else {
      const created = await calendarService.createCalendarEvent(payload)
      setData((prev) => ({ ...prev, events: [...prev.events, created] }))
    }
  }

  const removeEvent = async () => {
    if (!editingEvent) return
    await calendarService.deleteCalendarEvent(editingEvent.id)
    setData((prev) => ({
      ...prev,
      events: prev.events.filter((e) => e.id !== editingEvent.id),
    }))
    setModalOpen(false)
    setEditingEvent(null)
  }

  const moveMonth = (delta) => {
    setCursor((prev) => addJalaliMonths(prev.jy, prev.jm, delta))
  }

  const goToday = () => {
    setCursor({ jy: todayJalali.jy, jm: todayJalali.jm })
    setSelectedIso(today)
  }

  return (
    <ContentContainer size="wide" className="space-y-5">
      <PageHeader
        title="تقویم آموزشی"
        breadcrumb="مدیریت آموزشی"
        description="رویدادهای آموزشی، تعطیلات و یادداشت‌های روز."
      />

        {loadError && (
          <div className="p-3 rounded-xl bg-red-50 dark:bg-red-950/20 border border-red-200 dark:border-red-800/40 text-xs text-red-700 dark:text-red-300">
            {loadError}
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            {/* Calendar */}
            <Card className="lg:col-span-8 p-4">
              <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-1">
                  <button type="button" onClick={() => moveMonth(-1)} className="p-1.5 rounded-lg ui-hover-icon ui-press" aria-label="ماه قبل">
                    <ChevronRightIcon className="h-4 w-4" />
                  </button>
                  <button type="button" onClick={() => moveMonth(1)} className="p-1.5 rounded-lg ui-hover-icon ui-press" aria-label="ماه بعد">
                    <ChevronLeftIcon className="h-4 w-4" />
                  </button>
                  <Button variant="secondary" onClick={goToday}>امروز</Button>
                </div>
                <h3 className="font-bold text-sm text-kntu-navy dark:text-kntu-navyLight">
                  {JALALI_MONTHS[cursor.jm - 1]} {toPersianDigits(cursor.jy)}
                  {loading && <span className="mr-2 text-xs text-kntu-gray-500">…</span>}
                </h3>
              </div>

              <div className="grid grid-cols-7 gap-1 mb-1">
                {WEEKDAYS.map((d, i) => (
                  <div key={d} className="text-center text-xs font-bold text-kntu-gray-500 dark:text-night-muted py-1" title={d}>
                    {WEEKDAYS_SHORT[i]}
                  </div>
                ))}
              </div>

              <div className="grid grid-cols-7 gap-1">
                {weeks.flat().map((cell) => {
                  const cellEvents = data.events.filter((e) => rangeCovers(e, cell.iso))
                  const hasNote = Boolean(notesByDate[cell.iso]?.content)
                  const isSelected = cell.iso === selectedIso
                  return (
                    <button
                      key={cell.iso}
                      type="button"
                      onClick={() => setSelectedIso(cell.iso)}
                      className={`text-right min-h-[84px] rounded-lg border p-1.5 transition-colors ${
                        isSelected
                          ? 'border-kntu-navy dark:border-kntu-navyLight bg-kntu-navy/5 dark:bg-kntu-navyLight/10'
                          : 'border-kntu-gray-200 dark:border-night-border ui-hover-surface'
                      } ${cell.inMonth ? '' : 'opacity-40'}`}
                    >
                      <div className="flex items-center justify-between">
                        <span className={`text-xs font-bold ${cell.isToday ? 'text-white bg-kntu-navy dark:bg-kntu-navyLight rounded-full px-1.5' : 'text-kntu-gray-700 dark:text-night-text'}`}>
                          {toPersianDigits(cell.jd)}
                        </span>
                        {hasNote && <span className="h-1.5 w-1.5 rounded-full bg-amber-500" title="یادداشت دارد" />}
                      </div>
                      <div className="mt-1 space-y-0.5">
                        {cellEvents.slice(0, 2).map((e) => (
                          <span
                            key={e.id}
                            className={`block truncate rounded px-1 py-0.5 text-xs border ${AUDIENCE_STYLES[e.audience]?.chip || AUDIENCE_STYLES.all.chip}`}
                            title={e.title}
                          >
                            {e.title}
                          </span>
                        ))}
                        {cellEvents.length > 2 && (
                          <span className="block text-xs text-kntu-gray-500">+{toPersianDigits(cellEvents.length - 2)}</span>
                        )}
                      </div>
                    </button>
                  )
                })}
              </div>

              <div className="flex flex-wrap items-center gap-3 mt-3 pt-3 border-t border-kntu-gray-100 dark:border-night-border">
                {AUDIENCES.map((a) => (
                  <span key={a.key} className="flex items-center gap-1 text-xs text-kntu-gray-600 dark:text-night-muted">
                    <span className={`h-2 w-2 rounded-full ${AUDIENCE_STYLES[a.key].dot}`} />
                    {a.label}
                  </span>
                ))}
                <span className="flex items-center gap-1 text-xs text-kntu-gray-600 dark:text-night-muted">
                  <span className="h-1.5 w-1.5 rounded-full bg-amber-500" /> یادداشت شخصی
                </span>
              </div>
            </Card>

            {/* Day panel */}
            <Card className="lg:col-span-4 p-4 space-y-4">
              <div>
                <h4 className="font-bold text-sm text-kntu-navy dark:text-kntu-navyLight">
                  {formatJalali(selectedIso, { withWeekday: true })}
                </h4>
                <p className="text-xs text-kntu-gray-500 dark:text-night-muted mt-0.5" dir="ltr">{selectedIso}</p>
              </div>

              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <h5 className="text-xs font-bold text-kntu-gray-700 dark:text-night-text">یادداشت روزانه (خصوصی)</h5>
                  {noteSavedAt && <span className="text-xs text-kntu-gray-500">ذخیره‌شده</span>}
                </div>
                <textarea
                  className="w-full min-h-[110px] rounded-lg border border-kntu-gray-300 dark:border-night-border bg-white dark:bg-night-900 text-xs px-3 py-2"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="یادداشت شخصی خودتان برای این روز…"
                />
                <div className="flex justify-end">
                  <Button
                    onClick={saveNote}
                    disabled={noteSaving || note === (notesByDate[selectedIso]?.content || '')}
                  >
                    {noteSaving ? 'در حال ذخیره…' : 'ذخیره یادداشت'}
                  </Button>
                </div>
              </div>

              <div className="pt-3 border-t border-kntu-gray-100 dark:border-night-border space-y-2">
                <div className="flex items-center justify-between">
                  <h5 className="text-xs font-bold text-kntu-gray-700 dark:text-night-text">رویدادهای این روز</h5>
                  <button
                    type="button"
                    onClick={() => { setEditingEvent(null); setModalOpen(true) }}
                    className="flex items-center gap-1 text-xs text-kntu-navy dark:text-kntu-navyLight font-bold hover:underline"
                  >
                    <PlusIcon className="h-3.5 w-3.5" /> افزودن
                  </button>
                </div>

                {dayEvents.length === 0 ? (
                  <p className="text-xs text-kntu-gray-500 dark:text-night-muted">رویدادی ثبت نشده است.</p>
                ) : (
                  <ul className="space-y-2">
                    {dayEvents.map((e) => (
                      <li key={e.id} className={`rounded-lg border p-2 ${AUDIENCE_STYLES[e.audience]?.chip || AUDIENCE_STYLES.all.chip}`}>
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <p className="text-xs font-bold truncate">{e.title}</p>
                            <p className="text-xs opacity-80">
                              {typeLabel(e.event_type)} · {audienceLabel(e.audience)}
                              {e.end_date && e.end_date !== e.start_date && (
                                <> · تا {formatJalali(e.end_date)}</>
                              )}
                            </p>
                            {e.description && <p className="text-xs opacity-80 mt-0.5">{e.description}</p>}
                          </div>
                          <button
                            type="button"
                            onClick={() => { setEditingEvent(e); setModalOpen(true) }}
                            className="p-1 rounded hover:bg-black/5 dark:hover:bg-white/10"
                            aria-label="ویرایش رویداد"
                          >
                            <PencilSquareIcon className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </Card>
        </div>

      <EventModal
        open={modalOpen}
        initialDateIso={selectedIso}
        editing={editingEvent}
        years={years}
        onClose={() => { setModalOpen(false); setEditingEvent(null) }}
        onSubmit={submitEvent}
        onDelete={removeEvent}
      />
    </ContentContainer>
  )
}
