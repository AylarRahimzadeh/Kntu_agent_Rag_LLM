import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  CalendarDaysIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  PlusIcon,
  PrinterIcon,
} from '@heroicons/react/24/outline'
import PageHeader from '../../components/layout/PageHeader'
import ContentContainer from '../../components/layout/ContentContainer'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import ConfirmDialog from '../../components/ui/ConfirmDialog'
import EmptyState from '../../components/ui/EmptyState'
import Skeleton from '../../components/ui/Skeleton'
import { SegmentedControl } from '../../components/ui/Tabs'
import { Field, Select } from '../../components/ui/Field'
import useMediaQuery from '../../hooks/useMediaQuery'
import * as calendarService from '../../services/calendarService'
import {
  JALALI_MONTHS,
  WEEKDAYS,
  WEEKDAYS_SHORT,
  addJalaliMonths,
  buildMonthGrid,
  buildWeekGrid,
  formatJalali,
  isoAddDays,
  isoFromJalali,
  isIsoDate,
  jalaliFromIso,
  jalaaliMonthLength,
  todayIso,
  toPersianDigits,
} from '../../utils/jalali'
import {
  AUDIENCES,
  EVENT_TYPES,
  audienceLabel,
  eachDayIso,
  eventsOnDay,
  formatWeekHeading,
  rangeCovers,
  typeLabel,
} from '../../components/admin/calendar/calendarUtils'
import { CalendarLegend, DayBoard, MonthGrid, WeekBoard } from '../../components/admin/calendar/CalendarGrid'
import DayPanel from '../../components/admin/calendar/DayPanel'
import EventDetailsDrawer from '../../components/admin/calendar/EventDetailsDrawer'
import EventFormModal from '../../components/admin/calendar/EventFormModal'

const VIEWS = ['month', 'week', 'day']
const VIEW_OPTIONS = [
  { value: 'month', label: 'ماه' },
  { value: 'week', label: 'هفته' },
  { value: 'day', label: 'روز' },
]
const AUDIENCE_FILTERS = ['all', 'bachelor', 'master', 'phd']
const TYPE_FILTERS = ['all', ...EVENT_TYPES.map((type) => type.key)]

function readView(value) {
  return VIEWS.includes(value) ? value : 'month'
}

function readIso(value, fallback) {
  return isIsoDate(value) ? value : fallback
}

function CalendarSkeleton() {
  return (
    <div aria-hidden="true" className="space-y-1">
      <div className="grid grid-cols-7 gap-1">
        {Array.from({ length: 7 }).map((_, index) => (
          <Skeleton key={index} className="h-4" />
        ))}
      </div>
      {Array.from({ length: 5 }).map((_, week) => (
        <div key={week} className="grid grid-cols-7 gap-1">
          {Array.from({ length: 7 }).map((__, day) => (
            <Skeleton key={day} className="h-[104px] rounded-lg" />
          ))}
        </div>
      ))}
    </div>
  )
}

export default function CalendarPage() {
  const today = todayIso()
  const [searchParams, setSearchParams] = useSearchParams()
  const narrow = useMediaQuery('(max-width: 639px)')

  const view = readView(searchParams.get('view'))
  const date = readIso(searchParams.get('date'), today)
  const audience = AUDIENCE_FILTERS.includes(searchParams.get('audience'))
    ? searchParams.get('audience')
    : 'all'
  const typeFilter = TYPE_FILTERS.includes(searchParams.get('type'))
    ? searchParams.get('type')
    : 'all'

  const updateParams = useCallback(
    (patch, { replace = false } = {}) => {
      setSearchParams((prev) => {
        const next = new URLSearchParams(prev)
        Object.entries(patch).forEach(([key, value]) => {
          if (value == null || value === '') next.delete(key)
          else next.set(key, value)
        })
        return next
      }, { replace })
    },
    [setSearchParams]
  )

  // On phones a seven-column month grid is unusable; the first visit opens the
  // day view, but an explicit `?view=` from the URL always wins.
  useEffect(() => {
    if (narrow && !searchParams.has('view') && view === 'month') {
      updateParams({ view: 'day' }, { replace: true })
    }
  }, [narrow, searchParams, view, updateParams])

  const anchorJalali = useMemo(() => jalaliFromIso(date), [date])
  const monthWeeks = useMemo(
    () => buildMonthGrid(anchorJalali.jy, anchorJalali.jm, today),
    [anchorJalali.jy, anchorJalali.jm, today]
  )
  const weekDays = useMemo(() => buildWeekGrid(date, today), [date, today])
  const dayCell = useMemo(() => {
    const jalali = jalaliFromIso(date)
    return { ...jalali, iso: date, inMonth: true, isToday: date === today }
  }, [date, today])
  const visibleDays = useMemo(
    () => (view === 'month' ? monthWeeks.flat() : view === 'week' ? weekDays : [dayCell]),
    [view, monthWeeks, weekDays, dayCell]
  )
  const rangeStart = visibleDays[0].iso
  const rangeEnd = visibleDays[visibleDays.length - 1].iso

  const [events, setEvents] = useState([])
  const [notes, setNotes] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const requestRef = useRef(0)

  const loadData = useCallback(async () => {
    const request = requestRef.current + 1
    requestRef.current = request
    setLoading(true)
    setError('')
    try {
      const payload = await calendarService.getCalendarRange(rangeStart, rangeEnd)
      if (requestRef.current !== request) return
      setEvents(payload.events || [])
      setNotes(payload.notes || [])
    } catch (err) {
      if (requestRef.current !== request) return
      setError(err?.response?.data?.detail || 'بارگذاری تقویم ناموفق بود. اتصال را بررسی کنید.')
    } finally {
      if (requestRef.current === request) setLoading(false)
    }
  }, [rangeStart, rangeEnd])

  useEffect(() => {
    loadData()
  }, [loadData])

  const filteredEvents = useMemo(
    () =>
      events.filter(
        (event) =>
          (audience === 'all' || event.audience === 'all' || event.audience === audience) &&
          (typeFilter === 'all' || event.event_type === typeFilter)
      ),
    [events, audience, typeFilter]
  )

  const notesByDate = useMemo(() => {
    const map = {}
    for (const note of notes) map[note.note_date] = note
    return map
  }, [notes])

  const selectedEvents = useMemo(
    () => filteredEvents.filter((event) => rangeCovers(event, date)),
    [filteredEvents, date]
  )

  const holidays = useMemo(() => {
    const dates = new Set()
    for (const event of filteredEvents) {
      if (event.event_type !== 'holiday') continue
      for (const iso of eachDayIso(event.start_date, event.end_date || event.start_date)) {
        dates.add(iso)
      }
    }
    return dates
  }, [filteredEvents])

  const selectedNote = notesByDate[date]?.content || ''
  const [note, setNote] = useState('')
  const [noteDate, setNoteDate] = useState(date)
  const [noteState, setNoteState] = useState('idle')
  const [noteSavedAt, setNoteSavedAt] = useState(null)
  const [noteError, setNoteError] = useState('')
  const previousSavedNote = useRef('')

  useEffect(() => {
    const existing = notesByDate[date]?.content || ''
    const savedAt = notesByDate[date]?.updated_at || null
    // Adopt the server value on a day change, or when the editor still holds
    // the previous saved value. Never overwrite text the user typed while an
    // autosave request was in flight.
    if (noteDate !== date) {
      setNote(existing)
      setNoteDate(date)
      setNoteState(existing ? 'saved' : 'idle')
      setNoteSavedAt(savedAt)
      setNoteError('')
    } else if (note === previousSavedNote.current) {
      setNote(existing)
      setNoteState(existing ? 'saved' : 'idle')
      setNoteSavedAt(savedAt)
    }
    previousSavedNote.current = existing
  }, [date, notesByDate, note, noteDate])

  useEffect(() => {
    if (loading || noteDate !== date) return undefined
    if (note === selectedNote) {
      setNoteState((prev) => (prev === 'pending' ? 'saved' : prev))
      return undefined
    }
    setNoteState('pending')
    setNoteError('')
    const timer = setTimeout(async () => {
      setNoteState('saving')
      try {
        const saved = await calendarService.saveDailyNote(date, note)
        setNotes((prev) => [...prev.filter((item) => item.note_date !== date), saved])
        setNoteSavedAt(saved.updated_at || new Date().toISOString())
        setNoteState('saved')
      } catch (err) {
        setNoteState('error')
        setNoteError(err?.response?.data?.detail || 'ذخیره یادداشت ناموفق بود.')
      }
    }, 800)
    return () => clearTimeout(timer)
  }, [note, noteDate, date, selectedNote, loading])

  const [formOpen, setFormOpen] = useState(false)
  const [editingEvent, setEditingEvent] = useState(null)
  const [detailsEvent, setDetailsEvent] = useState(null)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [actionError, setActionError] = useState('')

  const years = useMemo(
    () => Array.from({ length: 7 }, (_, index) => anchorJalali.jy - 2 + index),
    [anchorJalali.jy]
  )

  const goToday = () => updateParams({ date: today })

  const moveRange = (delta) => {
    if (view === 'month') {
      const next = addJalaliMonths(anchorJalali.jy, anchorJalali.jm, delta)
      const day = Math.min(anchorJalali.jd, jalaaliMonthLength(next.jy, next.jm))
      updateParams({ date: isoFromJalali(next.jy, next.jm, day) })
      return
    }
    updateParams({ date: isoAddDays(date, delta * (view === 'week' ? 7 : 1)) })
  }

  const heading =
    view === 'month'
      ? `${JALALI_MONTHS[anchorJalali.jm - 1]} ${toPersianDigits(anchorJalali.jy)}`
      : view === 'week'
        ? formatWeekHeading(weekDays)
        : formatJalali(date, { withWeekday: true })

  const filterSummary = [
    audience === 'all' ? 'همه مقاطع' : audienceLabel(audience),
    typeFilter === 'all' ? 'همهٔ رویدادها' : typeLabel(typeFilter),
  ].join(' · ')

  const openCreate = () => {
    setEditingEvent(null)
    setFormOpen(true)
  }

  const openEdit = (event) => {
    setDetailsEvent(null)
    setEditingEvent(event)
    setFormOpen(true)
  }

  const submitEvent = async (payload) => {
    setActionError('')
    if (editingEvent) {
      const updated = await calendarService.updateCalendarEvent(editingEvent.id, payload)
      setEvents((prev) => prev.map((event) => (event.id === updated.id ? updated : event)))
      setEditingEvent(null)
      return
    }
    const created = await calendarService.createCalendarEvent(payload)
    setEvents((prev) => [...prev, created])
    if (created.start_date && created.start_date !== date) {
      updateParams({ date: created.start_date })
    }
  }

  const confirmDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    setActionError('')
    try {
      await calendarService.deleteCalendarEvent(deleteTarget.id)
      setEvents((prev) => prev.filter((event) => event.id !== deleteTarget.id))
      setDeleteTarget(null)
      setDetailsEvent(null)
      setEditingEvent(null)
    } catch (err) {
      setActionError(err?.response?.data?.detail || 'حذف رویداد ناموفق بود.')
    } finally {
      setDeleting(false)
    }
  }

  const resetFilters = () => updateParams({ audience: 'all', type: 'all' })

  const dayEmpty = (
    <EmptyState
      compact
      icon={CalendarDaysIcon}
      title="رویدادی در این روز نیست"
      description="با دکمهٔ «رویداد جدید» می‌توانید برای این روز رویداد ثبت کنید."
      action={<Button size="sm" icon={PlusIcon} onClick={openCreate}>رویداد جدید</Button>}
    />
  )

  return (
    <ContentContainer size="wide" className="space-y-5">
      <PageHeader
        className="no-print"
        title="تقویم آموزشی"
        breadcrumb="مدیریت آموزشی"
        description="رویدادهای آموزشی، تعطیلات و یادداشت‌های خصوصی هر روز؛ نما و فیلترها در آدرس صفحه حفظ می‌شوند."
        actions={[
          { label: 'چاپ تقویم', icon: PrinterIcon, onClick: () => window.print() },
          { label: 'رویداد جدید', icon: PlusIcon, variant: 'primary', onClick: openCreate },
        ]}
      />

      {actionError && (
        <div role="alert" className="no-print rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700 dark:border-red-800/40 dark:bg-red-950/20 dark:text-red-200">
          {actionError}
        </div>
      )}

      <Card className="no-print p-3 sm:p-4">
        <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => moveRange(-1)}
                aria-label={view === 'month' ? 'ماه قبل' : view === 'week' ? 'هفتهٔ قبل' : 'روز قبل'}
                className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-subtle ui-hover-icon ui-press"
              >
                <ChevronRightIcon className="h-5 w-5" aria-hidden="true" />
              </button>
              <button
                type="button"
                onClick={() => moveRange(1)}
                aria-label={view === 'month' ? 'ماه بعد' : view === 'week' ? 'هفتهٔ بعد' : 'روز بعد'}
                className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-subtle ui-hover-icon ui-press"
              >
                <ChevronLeftIcon className="h-5 w-5" aria-hidden="true" />
              </button>
              <Button variant="secondary" size="sm" onClick={goToday} className="min-h-11">امروز</Button>
            </div>
            <h2 data-testid="calendar-heading" className="text-section text-ink">{heading}</h2>
            {loading && <span className="text-meta text-muted" role="status">در حال بارگذاری…</span>}
          </div>

          <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-end">
            <div data-testid="calendar-view-switch">
              <span className="mb-1 block text-xs font-medium text-subtle dark:text-night-muted">نما</span>
              <SegmentedControl
                options={VIEW_OPTIONS}
                value={view}
                onChange={(next) => updateParams({ view: next })}
                ariaLabel="نمای تقویم"
              />
            </div>
            <Field label="مقطع" className="w-full sm:w-40">
              <Select
                data-testid="calendar-audience-filter"
                value={audience}
                onChange={(event) => updateParams({ audience: event.target.value })}
              >
                <option value="all">همه مقاطع</option>
                {AUDIENCES.filter((item) => item.key !== 'all').map((item) => (
                  <option key={item.key} value={item.key}>{item.label}</option>
                ))}
              </Select>
            </Field>
            <Field label="نوع رویداد" className="w-full sm:w-44">
              <Select
                data-testid="calendar-type-filter"
                value={typeFilter}
                onChange={(event) => updateParams({ type: event.target.value })}
              >
                <option value="all">همهٔ رویدادها</option>
                {EVENT_TYPES.map((type) => (
                  <option key={type.key} value={type.key}>{type.label}</option>
                ))}
              </Select>
            </Field>
          </div>
        </div>
      </Card>

      <div className="calendar-print-layout grid min-w-0 grid-cols-1 gap-5 lg:grid-cols-12">
        <Card className="calendar-print-area min-w-0 p-3 sm:p-4 lg:col-span-8 xl:col-span-9">
          <div className="mb-3 hidden border-b border-borderSubtle pb-2 text-center print:block">
            <h2 className="text-section text-ink">تقویم آموزشی</h2>
            <p className="mt-1 text-meta text-muted">{heading} · {filterSummary}</p>
            <p className="text-meta text-muted">
              {toPersianDigits(filteredEvents.length)} رویداد · تاریخ چاپ: {formatJalali(today)}
            </p>
          </div>

          {view !== 'day' && (
            <div className="mb-1 grid min-w-0 grid-cols-7 gap-1">
              {WEEKDAYS.map((weekday, index) => (
                <div
                  key={weekday}
                  title={weekday}
                  className="truncate py-1 text-center text-xs font-bold text-muted"
                >
                  <span className="sm:hidden">{WEEKDAYS_SHORT[index]}</span>
                  <span className="hidden sm:inline">{weekday}</span>
                </div>
              ))}
            </div>
          )}

          {loading ? (
            <CalendarSkeleton />
          ) : error ? (
            <div
              data-testid="calendar-error"
              className="flex flex-col items-center justify-center gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-12 text-center dark:border-red-800/40 dark:bg-red-950/20"
            >
              <CalendarDaysIcon className="h-8 w-8 text-red-600 dark:text-red-300" aria-hidden="true" />
              <p className="text-sm font-semibold text-red-800 dark:text-red-200">تقویم بارگذاری نشد</p>
              <p className="max-w-md text-sm text-red-700 dark:text-red-300">{error}</p>
              <Button variant="secondary" onClick={loadData}>تلاش دوباره</Button>
            </div>
          ) : (
            <>
              {filteredEvents.length === 0 && (
                <div
                  data-testid="calendar-empty"
                  className="mb-3 flex flex-col items-center justify-between gap-2 rounded-lg border border-borderSubtle bg-surfaceSubtle p-3 text-center sm:flex-row sm:text-start"
                >
                  <p className="text-sm text-muted">
                    رویدادی با این فیلترها در این بازه نیست.
                  </p>
                  {(audience !== 'all' || typeFilter !== 'all') && (
                    <Button size="sm" variant="secondary" onClick={resetFilters}>پاک کردن فیلترها</Button>
                  )}
                </div>
              )}

              {view === 'month' && (
                <MonthGrid
                  weeks={monthWeeks}
                  events={filteredEvents}
                  notesByDate={notesByDate}
                  holidays={holidays}
                  selectedIso={date}
                  onSelectDay={(iso) => updateParams({ date: iso })}
                  onOpenEvent={setDetailsEvent}
                />
              )}
              {view === 'week' && (
                <WeekBoard
                  days={weekDays}
                  events={filteredEvents}
                  notesByDate={notesByDate}
                  holidays={holidays}
                  selectedIso={date}
                  onSelectDay={(iso) => updateParams({ date: iso })}
                  onOpenEvent={setDetailsEvent}
                />
              )}
              {view === 'day' && (
                <DayBoard
                  days={[dayCell]}
                  events={filteredEvents}
                  notesByDate={notesByDate}
                  selectedIso={date}
                  onSelectDay={(iso) => updateParams({ date: iso })}
                  onOpenEvent={setDetailsEvent}
                  emptyState={dayEmpty}
                />
              )}
            </>
          )}

          <div className="mt-3">
            <CalendarLegend events={filteredEvents} />
          </div>
        </Card>

        <div className="min-w-0 lg:col-span-4 xl:col-span-3">
          <DayPanel
            selectedIso={date}
            events={selectedEvents}
            holiday={holidays.has(date)}
            note={note}
            noteState={noteState}
            noteSavedAt={noteSavedAt}
            noteError={noteError}
            onNoteChange={setNote}
            loading={loading}
            error={error}
            onRetry={loadData}
            onAdd={openCreate}
            onOpenEvent={setDetailsEvent}
          />
        </div>
      </div>

      <EventDetailsDrawer
        open={Boolean(detailsEvent)}
        event={detailsEvent}
        onClose={() => setDetailsEvent(null)}
        onEdit={() => openEdit(detailsEvent)}
        onDelete={() => {
          setDeleteTarget(detailsEvent)
          setDetailsEvent(null)
        }}
      />

      <EventFormModal
        open={formOpen}
        initialDateIso={date}
        editing={editingEvent}
        years={years}
        onClose={() => {
          setFormOpen(false)
          setEditingEvent(null)
        }}
        onSubmit={submitEvent}
        onDelete={() => {
          setDeleteTarget(editingEvent)
          setFormOpen(false)
        }}
      />

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        onConfirm={confirmDelete}
        title="حذف رویداد تقویم"
        message={deleteTarget ? `رویداد «${deleteTarget.title}» برای همهٔ مسئولان آموزش حذف می‌شود. این کار قابل بازگشت نیست.` : ''}
        confirmLabel="حذف"
        danger
        loading={deleting}
      />

      <p className="no-print rounded-lg border border-borderSubtle bg-surfaceSubtle px-3 py-2 text-meta text-muted">
        یادداشت‌ها خصوصی‌اند؛ رویدادها برای همهٔ مسئولان آموزش مشترک است.
      </p>
    </ContentContainer>
  )
}
