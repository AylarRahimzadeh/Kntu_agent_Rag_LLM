import { useEffect, useMemo, useRef } from 'react'
import { Link } from 'react-router-dom'
import gsap from 'gsap'
import {
  ArrowDownIcon,
  ArrowLeftIcon,
  ArrowUpTrayIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  DocumentCheckIcon,
  FolderIcon,
  SparklesIcon,
} from '@heroicons/react/24/outline'
import { useAuth } from '../context/AuthContext'
import { useInView } from '../hooks/useInView'
import { usePrefersReducedMotion } from '../hooks/usePrefersReducedMotion'
import MotionCard from '../components/ui/MotionCard'
import SkipLink from '../components/layout/SkipLink'
import AnnouncementsBanner from '../components/home/AnnouncementsBanner'
import FaqSection from '../components/home/FaqSection'
import HowItWorks from '../components/home/HowItWorks'
import LandingAbout from '../components/home/LandingAbout'
import LandingFooter from '../components/home/LandingFooter'
import LandingHeader from '../components/home/LandingHeader'
import LandingPrivacy from '../components/home/LandingPrivacy'
import LandingStats from '../components/home/LandingStats'
import SampleAnswerSection from '../components/home/SampleAnswerSection'
import { landingPrimaryButton } from '../data/landingNav'

const FEATURES = [
  {
    title: 'پاسخ مستند با استناد',
    body:
      'شمارهٔ ماده، بند و تبصره همراه پاسخ می‌آید تا دانشجو بتواند متن اصلی مصوبه را بررسی کند.',
    tag: 'قابل راستی‌آزمایی',
    icon: DocumentCheckIcon,
  },
  {
    title: 'ساختار سلسله‌مراتبی اسناد',
    body:
      'قطعه‌بندی بر اساس فصل، ماده و تبصره انجام می‌شود تا بافت قانونی از دست نرود و پاسخ ناقص نماند.',
    tag: 'حفظ بافت قانونی',
    icon: FolderIcon,
  },
  {
    title: 'گفتگوی چندمرحله‌ای',
    body:
      'پرسش‌های وابسته به ادامهٔ گفتگو فهمیده می‌شود؛ لازم نیست هر بار تمام جزئیات را تکرار کنید.',
    tag: 'حافظهٔ زمینه',
    icon: ChatBubbleLeftRightIcon,
  },
  {
    title: 'ورود آیین‌نامه با بازبینی',
    body:
      'کارشناس آموزش ساختار سند را پیش از انتشار بررسی می‌کند؛ ایندکس بدون نظارت انسانی انجام نمی‌شود.',
    tag: 'نظارت انسانی',
    icon: ArrowUpTrayIcon,
  },
]

const TRUST_POINTS = [
  'استناد به ماده و تبصره',
  'اعلام صریح نبودِ شاهد',
  'بازبینی انسانی پیش از انتشار',
]

export default function LandingPage() {
  const { currentUser } = useAuth()
  const [featuresRef, featuresInView] = useInView({ threshold: 0.1 })
  const heroRef = useRef(null)
  const reduceMotion = usePrefersReducedMotion()

  useEffect(() => {
    // Roadmap 0.5/1.4: keep the entrance, but only when motion is allowed.
    // Without the timeline the hero is fully visible from the first paint.
    if (reduceMotion) return undefined
    const ctx = gsap.context(() => {
      gsap.from('.gsap-hero-item', {
        y: 16,
        opacity: 0,
        duration: 0.5,
        stagger: 0.08,
        ease: 'power2.out',
      })
    }, heroRef)

    return () => ctx.revert()
  }, [reduceMotion])

  const authedTarget = useMemo(() => {
    if (!currentUser) return '/login'
    return currentUser.role === 'admin' ? '/admin' : '/chat'
  }, [currentUser])

  return (
    <div className="flex min-h-screen flex-col bg-page text-kntu-gray-900 transition-colors duration-200 dark:text-night-text">
      <SkipLink />
      <LandingHeader currentUser={currentUser} authedTarget={authedTarget} />

      <main id="main" tabIndex={-1} className="flex-1 focus:outline-none">
        {/* Hero */}
        <section
          ref={heroRef}
          className="relative overflow-hidden border-b border-borderSubtle"
        >
          <div aria-hidden="true" className="landing-grid pointer-events-none absolute inset-0" />

          <div className="relative mx-auto w-full max-w-7xl px-4 pb-14 pt-14 sm:px-6 sm:pb-20 sm:pt-20 lg:px-8">
            <div className="mx-auto max-w-4xl text-center">
              <p className="gsap-hero-item tone-primary inline-flex items-center gap-2 rounded-full border px-3.5 py-1.5 text-meta font-medium text-primary dark:text-kntu-navyLight">
                <SparklesIcon className="h-4 w-4" aria-hidden="true" />
                پژوهش کارشناسی • سامانهٔ استنادی RAG سلسله‌مراتبی
              </p>

              <h1 className="gsap-hero-item mt-6 text-[28px] font-extrabold leading-[1.35] tracking-tight text-ink sm:text-4xl sm:leading-[1.3] lg:text-[42px]">
                پاسخ مستند به پرسش‌های آموزشی،
                <span className="mt-1 block text-primary dark:text-kntu-navyLight">
                  از متن مصوبات دانشگاه
                </span>
              </h1>

              <p className="gsap-hero-item mx-auto mt-5 max-w-2xl text-body text-muted sm:text-lg sm:leading-[1.8]">
                برای دانشجویان دانشگاه صنعتی خواجه نصیرالدین طوسی؛ پرسش را به زبان طبیعی
                بپرسید و پاسخ را همراه با شمارهٔ ماده، تبصره و متن منبع دریافت کنید.
              </p>

              <div className="gsap-hero-item mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
                <Link
                  to={authedTarget}
                  className={`h-12 w-full px-6 text-body sm:w-auto ${landingPrimaryButton}`}
                >
                  <ChatBubbleLeftRightIcon className="h-5 w-5" aria-hidden="true" />
                  {currentUser ? 'ادامه در پنل کاربری' : 'شروع گفتگو'}
                  <ArrowLeftIcon className="h-[18px] w-[18px]" aria-hidden="true" />
                </Link>

                <a
                  href="#sample-answer"
                  className="inline-flex h-12 w-full items-center justify-center gap-2 rounded-lg border border-border bg-surface px-6 text-body font-medium text-ink ui-hover-surface ui-press sm:w-auto"
                >
                  <ArrowDownIcon className="h-[18px] w-[18px] text-primary" aria-hidden="true" />
                  مشاهدهٔ نمونه پاسخ
                </a>
              </div>

              <ul className="gsap-hero-item mt-7 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-sm text-subtle">
                {TRUST_POINTS.map((point) => (
                  <li key={point} className="inline-flex items-center gap-1.5">
                    <CheckCircleIcon
                      className="h-[18px] w-[18px] shrink-0 text-success"
                      aria-hidden="true"
                    />
                    {point}
                  </li>
                ))}
              </ul>
            </div>

            <div className="mx-auto mt-10 max-w-5xl sm:mt-12">
              <LandingStats />
            </div>
          </div>
        </section>

        <AnnouncementsBanner />

        <SampleAnswerSection />

        {/* Feature cards */}
        <section
          id="features"
          ref={featuresRef}
          aria-labelledby="features-title"
          className="scroll-mt-24 py-16 sm:py-24"
        >
          <div className="mx-auto w-full max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="mx-auto max-w-2xl text-center">
              <h2 id="features-title" className="text-xl font-bold text-ink sm:text-2xl">
                قابلیت‌هایی که به اعتماد پاسخ کمک می‌کنند
              </h2>
              <p className="mt-3 text-body text-muted">
                طراحی سامانه بر پایهٔ ساختار حقوقی و سلسله‌مراتبی مقررات آموزشی دانشگاه
                انجام شده است.
              </p>
            </div>

            <div className="mt-10 grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {FEATURES.map((feature, index) => {
                const Icon = feature.icon
                return (
                  <MotionCard
                    key={feature.title}
                    index={index}
                    stagger={featuresInView}
                    className="flex h-full flex-col p-6"
                  >
                    <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-surfaceMuted text-primary dark:text-kntu-navyLight">
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </div>
                    <h3 className="text-base font-bold text-ink">{feature.title}</h3>
                    <p className="mt-2 text-body text-muted">{feature.body}</p>
                    <p className="mt-auto border-t border-borderSubtle pt-3 text-meta font-medium text-primary">
                      {feature.tag}
                    </p>
                  </MotionCard>
                )
              })}
            </div>
          </div>
        </section>

        <HowItWorks />
        <LandingAbout />
        <LandingPrivacy />
        <FaqSection />
      </main>

      <LandingFooter currentUser={currentUser} authedTarget={authedTarget} />
    </div>
  )
}
