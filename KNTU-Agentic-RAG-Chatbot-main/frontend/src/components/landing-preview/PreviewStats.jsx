import { useEffect, useRef, useState } from 'react'
import { ChevronDownIcon } from '@heroicons/react/24/outline'
import useResource from '../../hooks/useResource'
import { getLandingStats } from '../../services/landingService'
import Num from '../ui/Num'
import { Reveal } from './primitives'
import StatsFan from './StatsFan'

const STORAGE_KEY = 'notus-stat-preset'

const PRESETS = [
  {
    id: 'navy',
    label: 'آبی دانشگاه',
    emoji: '🌊',
    paletteLight: [
      [27, 58, 107],
      [17, 79, 150],
      [14, 124, 134],
      [43, 90, 156],
    ],
    paletteDark: [
      [94, 234, 212],
      [127, 179, 232],
      [155, 224, 122],
      [255, 178, 122],
    ],
  },
  {
    id: 'teal',
    label: 'فیروزه‌ای',
    emoji: '💧',
    paletteLight: [
      [14, 124, 134],
      [20, 150, 150],
      [43, 90, 156],
      [90, 154, 46],
    ],
    paletteDark: [
      [94, 234, 212],
      [127, 232, 216],
      [127, 179, 232],
      [155, 224, 122],
    ],
  },
  {
    id: 'spring',
    label: 'بهار',
    emoji: '🌿',
    paletteLight: [
      [90, 154, 46],
      [74, 128, 37],
      [14, 124, 134],
      [43, 90, 156],
    ],
    paletteDark: [
      [155, 224, 122],
      [94, 234, 212],
      [127, 179, 232],
      [90, 154, 46],
    ],
  },
  {
    id: 'sunset',
    label: 'غروب',
    emoji: '🌇',
    paletteLight: [
      [224, 120, 32],
      [201, 106, 22],
      [180, 95, 20],
      [224, 120, 32],
    ],
    paletteDark: [
      [255, 178, 122],
      [240, 151, 77],
      [224, 120, 32],
      [255, 217, 168],
    ],
  },
  {
    id: 'night',
    label: 'شب',
    emoji: '🌙',
    paletteLight: [
      [94, 234, 212],
      [127, 179, 232],
      [155, 224, 122],
      [255, 178, 122],
    ],
    paletteDark: [
      [94, 234, 212],
      [127, 179, 232],
      [155, 224, 122],
      [255, 178, 122],
    ],
  },
]

const DEFAULT_PRESET = 'navy'

const ITEMS = [
  {
    key: 'regulations',
    label: 'مجموعهٔ مصوب',
    detail: 'آیین‌نامه و شیوه‌نامهٔ جاری دانشگاه',
  },
  {
    key: 'documents',
    label: 'سند جاری',
    detail: 'سند ثبت‌شده و ایندکس‌شده در سامانه',
  },
  {
    key: 'faqs',
    label: 'پرسش متداول',
    detail: 'پاسخ‌های آماده برای پرسش‌های پرتکرار',
  },
  {
    key: 'steps',
    label: 'مرحله تا پاسخ',
    detail: 'بازیابی، اعتبارسنجی، استناد، پاسخ',
    fixedValue: 4,
  },
]

export default function PreviewStats() {
  const stats = useResource(() => getLandingStats(), [])
  const data = stats.data
  const unavailable = stats.error
  const loading = stats.loading && !data

  const [presetId, setPresetId] = useState(DEFAULT_PRESET)
  const [open, setOpen] = useState(false)
  const pickerRef = useRef(null)

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY)
      if (saved && PRESETS.some((preset) => preset.id === saved)) setPresetId(saved)
    } catch {
      /* storage can be blocked; the default preset is fine */
    }
  }, [])

  useEffect(() => {
    if (!open) return undefined

    const onPointerDown = (event) => {
      if (pickerRef.current?.contains(event.target)) return
      setOpen(false)
    }
    const onKeyDown = (event) => {
      if (event.key === 'Escape') setOpen(false)
    }

    document.addEventListener('pointerdown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('pointerdown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [open])

  const preset = PRESETS.find((item) => item.id === presetId) || PRESETS[0]

  const choose = (id) => {
    setPresetId(id)
    setOpen(false)
    try {
      window.localStorage.setItem(STORAGE_KEY, id)
    } catch {
      /* ignore */
    }
  }

  return (
    <section
      id="stats"
      data-preset={preset.id}
      aria-label="آمار سامانه"
      className="lp-stats-band relative overflow-hidden"
    >
      <div
        aria-hidden="true"
        className="lp-stats-bg absolute inset-0 [mask-image:linear-gradient(to_bottom,transparent_0%,black_12%,black_88%,transparent_100%)]"
      />
      <div
        aria-hidden="true"
        className="lp-grid absolute inset-0 opacity-40 [mask-image:linear-gradient(to_bottom,transparent,black_30%,black,transparent)]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 bottom-0 h-48 bg-[radial-gradient(65%_100%_at_50%_100%,rgba(255,255,255,0.20),transparent_74%)] dark:bg-[radial-gradient(65%_100%_at_50%_100%,rgba(94,234,212,0.06),transparent_74%)]"
      />
      <div
        aria-hidden="true"
        className="absolute inset-0 opacity-80 [mask-image:linear-gradient(to_bottom,transparent_4%,black_34%,black_94%,transparent)] dark:opacity-95"
      >
        <StatsFan
          key={preset.id}
          paletteLight={preset.paletteLight}
          paletteDark={preset.paletteDark}
        />
      </div>

      <div className="relative mx-auto w-full max-w-[1320px] px-4 py-14 sm:px-6 sm:py-20 lg:px-8">
        <Reveal className="relative z-40">
          <div className="relative z-40 flex flex-wrap items-center justify-between gap-3">
            <span className="flex items-center gap-2 text-[9.5px] font-semibold tracking-[0.04em] text-[color:var(--lp-muted)]">
              <span className="relative flex h-1.5 w-1.5">
                {!unavailable && (
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-lp-green/60" />
                )}
                <span
                  className={`relative inline-flex h-1.5 w-1.5 rounded-full ${
                    unavailable ? 'bg-lp-warm' : 'bg-lp-green'
                  }`}
                />
              </span>
              {unavailable ? 'پایگاه دانش · در دسترس نیست' : 'پایگاه دانش، همین حالا'}
            </span>

            <div ref={pickerRef} className="relative">
              <button
                type="button"
                onClick={() => setOpen((value) => !value)}
                aria-expanded={open}
                aria-haspopup="true"
                aria-controls="lp-stat-preset-menu"
                aria-label={`رنگ زمینهٔ آمار: ${preset.label}`}
                className="inline-flex h-8 items-center gap-1.5 rounded-full border border-[color:var(--lp-line)] bg-[color:var(--lp-surface)] px-2.5 text-[9px] font-medium text-[color:var(--lp-ink)] shadow-[0_10px_24px_-18px_rgba(10,28,58,0.4)] transition-colors hover:border-[color:var(--lp-line-2)]"
              >
                <span aria-hidden="true" className="text-[12px] leading-none">
                  {preset.emoji}
                </span>
                <span className="hidden sm:inline">{preset.label}</span>
                <ChevronDownIcon className="h-3 w-3 opacity-50" aria-hidden="true" />
              </button>

              {open && (
                <div
                  id="lp-stat-preset-menu"
                  role="group"
                  aria-label="رنگ زمینهٔ آمار"
                  className="absolute end-0 top-full z-40 mt-2 flex w-[178px] flex-col gap-0.5 rounded-2xl border border-[color:var(--lp-line)] bg-[color:var(--lp-surface)] p-1.5 shadow-[0_18px_44px_-26px_rgba(10,28,58,0.45)]"
                >
                  {PRESETS.map((item) => {
                    const active = item.id === preset.id
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => choose(item.id)}
                        aria-pressed={active}
                        className={`flex items-center gap-2 rounded-xl px-2.5 py-1.5 text-[10px] transition-colors ${
                          active
                            ? 'bg-[color:var(--lp-surface-soft)] font-semibold text-[color:var(--lp-ink)]'
                            : 'text-[color:var(--lp-muted)] hover:bg-[color:var(--lp-surface-soft)] hover:text-[color:var(--lp-ink)]'
                        }`}
                      >
                        <span aria-hidden="true" className="text-[13px] leading-none">
                          {item.emoji}
                        </span>
                        <span className="flex-1 text-start">{item.label}</span>
                        {active && (
                          <span className="h-1.5 w-1.5 rounded-full bg-lp-accent" aria-hidden="true" />
                        )}
                      </button>
                    )
                  })}
                </div>
              )}
            </div>
          </div>
        </Reveal>

        <div className="mt-10 grid grid-cols-2 gap-y-10 sm:mt-12 lg:grid-cols-4 lg:gap-y-0">
          {ITEMS.map((item, index) => {
            const value = item.fixedValue ?? data?.[item.key]
            const showValue = item.fixedValue != null || (!unavailable && value != null)

            return (
              <Reveal
                key={item.key}
                delay={index * 70}
                className={`min-w-0 ${
                  index !== 0 ? 'lg:border-s lg:border-[color:var(--lp-line-2)] lg:ps-7' : ''
                } ${index !== ITEMS.length - 1 ? 'lg:pe-7' : ''}`}
              >
                <div className="flex h-full flex-col">
                  <div className="m-0">
                    {loading ? (
                      <span className="inline-block h-12 w-24 animate-pulse rounded-lg bg-[color:var(--lp-surface-soft)]" />
                    ) : showValue ? (
                      <span className="lp-num lp-stat-value block text-[clamp(2.4rem,4.6vw,3.6rem)] font-extrabold leading-none tracking-tight">
                        <Num value={value} />
                      </span>
                    ) : (
                      <span
                        className="block text-[clamp(2.4rem,4.6vw,3.6rem)] font-extrabold leading-none text-[color:var(--lp-dim)]"
                        aria-label="در دسترس نیست"
                      >
                        —
                      </span>
                    )}
                  </div>

                  <p className="mt-4 text-[9.5px] font-semibold tracking-[0.06em] text-[color:var(--lp-muted)]">
                    {item.label}
                  </p>
                  <p className="mt-2 max-w-[15rem] text-[10.5px] leading-[1.9] text-[color:var(--lp-dim)]">
                    {item.detail}
                  </p>
                </div>
              </Reveal>
            )
          })}
        </div>

        <p className="mt-10 text-center text-[9px] leading-relaxed text-[color:var(--lp-dim)]">
          {unavailable
            ? 'آمار زندهٔ پایگاه دانش در دسترس نیست؛ در این صفحه عدد نمایشی نشان داده نمی‌شود.'
            : 'این اعداد بخشی از همان پایگاه دانشی هستند که پاسخ‌ها از آن ساخته می‌شوند.'}
        </p>
      </div>
    </section>
  )
}
