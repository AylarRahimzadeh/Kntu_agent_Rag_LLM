/**
 * The travelling threads from the reference hero, retuned to the KNTU palette.
 * Thin static lines plus a brighter dash that runs along each path; the whole
 * group also drifts a few pixels so the air never fully settles.
 */
export default function HeroRibbons() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 1440 1000"
      preserveAspectRatio="none"
      fill="none"
      className="lp-ribbon-svg"
    >
      <defs>
        <linearGradient id="lp-thread-main" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" style={{ stopColor: 'rgb(var(--lp-c-warm))' }} stopOpacity="0" />
          <stop offset="12%" style={{ stopColor: 'rgb(var(--lp-c-warm-soft))' }} stopOpacity="0.75" />
          <stop offset="36%" style={{ stopColor: 'rgb(var(--lp-c-blue-200))' }} stopOpacity="0.9" />
          <stop offset="62%" style={{ stopColor: 'rgb(var(--lp-c-teal-soft))' }} stopOpacity="0.9" />
          <stop offset="84%" style={{ stopColor: 'rgb(var(--lp-c-green-soft))' }} stopOpacity="0.7" />
          <stop offset="100%" style={{ stopColor: 'rgb(var(--lp-c-teal-soft))' }} stopOpacity="0" />
        </linearGradient>

        <linearGradient id="lp-thread-soft" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" style={{ stopColor: 'rgb(var(--lp-c-warm-soft))' }} stopOpacity="0" />
          <stop offset="22%" style={{ stopColor: 'rgb(var(--lp-c-warm-soft))' }} stopOpacity="0.35" />
          <stop offset="50%" style={{ stopColor: 'rgb(var(--lp-c-blue-200))' }} stopOpacity="0.45" />
          <stop offset="78%" style={{ stopColor: 'rgb(var(--lp-c-teal-soft))' }} stopOpacity="0.4" />
          <stop offset="100%" style={{ stopColor: 'rgb(var(--lp-c-teal-soft))' }} stopOpacity="0" />
        </linearGradient>

        <linearGradient id="lp-thread-aurora" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" style={{ stopColor: 'rgb(var(--lp-c-warm))' }} stopOpacity="0.35" />
          <stop offset="42%" style={{ stopColor: 'rgb(var(--lp-c-navy))' }} stopOpacity="0.55" />
          <stop offset="100%" style={{ stopColor: 'rgb(var(--lp-c-teal-soft))' }} stopOpacity="0.35" />
        </linearGradient>

        <filter id="lp-ribbon-blur" x="-20%" y="-50%" width="140%" height="200%">
          <feGaussianBlur stdDeviation="22" />
        </filter>

        <filter id="lp-thread-glow" x="-20%" y="-100%" width="140%" height="300%">
          <feGaussianBlur stdDeviation="4" result="blur" />
          <feMerge>
            <feMergeNode in="blur" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      <g className="lp-ribbon-group">
        {/* Broad chromatic wash */}
        <path
          d="M -120 690 C 180 610 320 470 560 492 C 820 516 946 322 1186 338 C 1332 348 1420 272 1540 238"
          stroke="url(#lp-thread-aurora)"
          strokeWidth="48"
          opacity="0.08"
          filter="url(#lp-ribbon-blur)"
        />

        {/* Primary thread */}
        <path
          d="M -120 690 C 180 610 320 470 560 492 C 820 516 946 322 1186 338 C 1332 348 1420 272 1540 238"
          stroke="url(#lp-thread-main)"
          strokeWidth="1.05"
          opacity="0.5"
          strokeLinecap="round"
        />
        <path
          d="M -120 690 C 180 610 320 470 560 492 C 820 516 946 322 1186 338 C 1332 348 1420 272 1540 238"
          stroke="url(#lp-thread-main)"
          strokeWidth="1.6"
          strokeLinecap="round"
          pathLength="1000"
          className="lp-ribbon-comet"
          filter="url(#lp-thread-glow)"
        />

        {/* Parallel echo */}
        <path
          d="M -120 736 C 190 656 330 508 568 532 C 824 556 952 360 1192 376 C 1338 386 1430 308 1548 276"
          stroke="url(#lp-thread-soft)"
          strokeWidth="0.85"
          opacity="0.35"
          strokeLinecap="round"
        />
        <path
          d="M -120 736 C 190 656 330 508 568 532 C 824 556 952 360 1192 376 C 1338 386 1430 308 1548 276"
          stroke="url(#lp-thread-soft)"
          strokeWidth="1.2"
          strokeLinecap="round"
          pathLength="1000"
          className="lp-ribbon-comet lp-ribbon-comet-slow"
          filter="url(#lp-thread-glow)"
        />

        {/* Upper arc */}
        <path
          d="M -100 168 C 210 44 420 206 690 148 C 930 96 1090 190 1540 76"
          stroke="url(#lp-thread-soft)"
          strokeWidth="0.85"
          opacity="0.32"
          strokeLinecap="round"
        />
        <path
          d="M -100 168 C 210 44 420 206 690 148 C 930 96 1090 190 1540 76"
          stroke="url(#lp-thread-main)"
          strokeWidth="1.25"
          strokeLinecap="round"
          pathLength="1000"
          className="lp-ribbon-comet lp-ribbon-comet-reverse"
          filter="url(#lp-thread-glow)"
        />

        {/* Fine dotted companion */}
        <path
          d="M -80 654 C 220 574 360 440 600 462 C 860 486 980 288 1220 306 C 1360 316 1450 240 1560 206"
          stroke="url(#lp-thread-main)"
          strokeWidth="1.4"
          strokeLinecap="round"
          strokeDasharray="0.5 18"
          opacity="0.5"
        />
      </g>
    </svg>
  )
}
