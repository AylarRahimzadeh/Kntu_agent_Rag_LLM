import { useEffect, useMemo, useState } from 'react'
import '../design/landing-preview.css'
import SkipLink from '../components/layout/SkipLink'
import { useAuth } from '../context/AuthContext'
import PreviewHeader from '../components/landing-preview/PreviewHeader'
import PreviewHero from '../components/landing-preview/PreviewHero'
import PreviewAnnouncements from '../components/landing-preview/PreviewAnnouncements'
import HowItWorksSection from '../components/landing-preview/HowItWorksSection'
import ChatShowcase from '../components/landing-preview/ChatShowcase'
import EvidenceSection from '../components/landing-preview/EvidenceSection'
import PreviewStats from '../components/landing-preview/PreviewStats'
import FeaturesSection from '../components/landing-preview/FeaturesSection'
import ProductShot from '../components/landing-preview/ProductShot'
import AboutSection from '../components/landing-preview/AboutSection'
import OrbitMotto from '../components/landing-preview/OrbitMotto'
import PrivacySection from '../components/landing-preview/PrivacySection'
import FaqSection from '../components/landing-preview/FaqSection'
import AssuranceBand from '../components/landing-preview/AssuranceBand'
import FinalCta from '../components/landing-preview/FinalCta'
import PreviewFooter from '../components/landing-preview/PreviewFooter'

function ScrollProgress() {
  const [progress, setProgress] = useState(0)

  useEffect(() => {
    const onScroll = () => {
      const max = document.documentElement.scrollHeight - window.innerHeight
      setProgress(max > 0 ? Math.min(1, Math.max(0, window.scrollY / max)) : 0)
    }
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll)
    return () => {
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('resize', onScroll)
    }
  }, [])

  return (
    <div
      aria-hidden="true"
      className="lp-progress"
      style={{ transform: `scaleX(${progress})` }}
    />
  )
}

/**
 * /landing-preview — a full redesign candidate for the public landing page.
 *
 * It is intentionally isolated: its own CSS layer, its own components and its
 * own copy of the season's visual language. The live landing at `/` is untouched
 * until this route is approved, at which point the page can be swapped in.
 */
export default function LandingPreviewPage() {
  const { currentUser } = useAuth()

  const authedTarget = useMemo(() => {
    if (!currentUser) return '/login'
    return currentUser.role === 'admin' ? '/admin' : '/chat'
  }, [currentUser])

  return (
    <div className="lp-root min-h-screen">
      <SkipLink />
      <ScrollProgress />
      <PreviewHeader />

      <main id="main" tabIndex={-1} className="focus:outline-none">
        <PreviewHero authedTarget={authedTarget} currentUser={currentUser} />
        <PreviewAnnouncements />
        <HowItWorksSection />
        <OrbitMotto />
        <ChatShowcase />
        <EvidenceSection />
        <PreviewStats />
        <FeaturesSection />
        <ProductShot />
        <AboutSection />
        <PrivacySection />
        <FaqSection />
        <FinalCta authedTarget={authedTarget} currentUser={currentUser} />
        <AssuranceBand />
      </main>

      <PreviewFooter />
    </div>
  )
}
