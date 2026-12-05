import HeroRibbons from './HeroRibbons'
import MeshTexture from './MeshTexture'

const CURVES = [
  'M -60 300 C 120 210 260 340 430 280 S 720 150 980 230 S 1240 320 1460 250',
  'M -60 360 C 130 270 270 400 440 340 S 730 210 990 290 S 1250 380 1460 310',
  'M -60 420 C 140 330 280 460 450 400 S 740 270 1000 350 S 1260 440 1460 370',
  'M -60 480 C 150 390 290 520 460 460 S 750 330 1010 410 S 1270 500 1460 430',
  'M -60 540 C 160 450 300 580 470 520 S 760 390 1020 470 S 1280 560 1460 490',
  'M -60 600 C 170 510 310 640 480 580 S 770 450 1030 530 S 1290 620 1460 550',
]

function Contours({ className = '' }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 1400 640"
      preserveAspectRatio="none"
      className={className}
      fill="none"
    >
      {CURVES.map((d, index) => (
        <path
          key={d}
          d={d}
          stroke="currentColor"
          strokeWidth="1"
          strokeOpacity={0.5 - index * 0.06}
        />
      ))}
    </svg>
  )
}

/**
 * The hero's atmosphere: sky wash, slow auroras, a silk mesh anchored to the
 * top-right, travelling threads, contours, grid and grain.
 *
 * The orbit rings were removed on purpose: their intersections with the grid
 * read as noise, while the mesh + threads carry the same depth organically.
 */
export default function HeroBackdrop() {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10 overflow-hidden">
      <div className="lp-hero-wash absolute inset-0" />
      <div className="lp-hero-toplight absolute inset-x-0 top-0 h-[520px]" />

      {/* Auroras */}
      <div
        className="lp-aurora start-[-14%] top-[-18%] h-[620px] w-[620px]"
        style={{
          background:
            'radial-gradient(closest-side, rgb(var(--lp-c-blue2) / 0.72), rgb(var(--lp-c-blue2) / 0.18) 55%, transparent 76%)',
        }}
      />
      <div
        className="lp-aurora lp-aurora-slow end-[-10%] top-[6%] h-[540px] w-[540px]"
        style={{
          background:
            'radial-gradient(closest-side, rgb(var(--lp-c-accent) / 0.55), rgb(var(--lp-c-accent) / 0.12) 58%, transparent 78%)',
        }}
      />
      <div
        className="lp-aurora start-[18%] top-[56%] h-[360px] w-[520px]"
        style={{
          background:
            'radial-gradient(closest-side, rgb(var(--lp-c-warm) / 0.16), transparent 72%)',
          animationDelay: '-9s',
        }}
      />
      <div
        className="lp-aurora end-[16%] top-[48%] h-[420px] w-[420px]"
        style={{
          background:
            'radial-gradient(closest-side, rgb(var(--lp-c-green) / 0.16), transparent 74%)',
          animationDelay: '-15s',
        }}
      />

      <Contours className="absolute -start-24 bottom-[-40px] h-[520px] w-[64%] text-current opacity-[0.05] dark:opacity-[0.09]" />

      {/* Grid + silk texture + travelling threads */}
      <div className="lp-grid lp-grid-fade lp-grid-bloom absolute inset-0 opacity-70" />
      <MeshTexture className="start-[-8%] top-[-16%] hidden h-[560px] w-[74%] sm:block sm:h-[640px] md:h-[760px]" />
      <HeroRibbons />
      <div className="lp-hero-beam-pass" />
      <div className="lp-answer-pulse" />

      <div className="lp-noise" />
      <div className="lp-hero-fade absolute inset-x-0 bottom-0 h-56" />
      <div className="lp-hero-topline absolute inset-x-0 top-0 h-px" />
    </div>
  )
}
