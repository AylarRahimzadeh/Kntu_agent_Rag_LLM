/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      fontFamily: {
        sans: ['Vazirmatn', 'Tahoma', 'Segoe UI', 'Arial', 'sans-serif'],
      },
      // Typography scale for Persian/RTL. Use these instead of arbitrary
      // text-[Npx] values: body/chat for reading, page-title/section for
      // hierarchy, meta for timestamps, labels and table headers.
      fontSize: {
        body: ['15px', { lineHeight: '1.85' }],
        chat: ['15px', { lineHeight: '1.95' }],
        'page-title': ['26px', { lineHeight: '1.4', fontWeight: '700' }],
        section: ['18px', { lineHeight: '1.6', fontWeight: '600' }],
        meta: ['12px', { lineHeight: '1.6' }],
      },
      colors: {
        // Semantic tokens mapped to CSS vars (Phase 12.2, Option A navy/teal).
        // Use these in new code: bg-surface, text-primary, border-border, etc.
        surface: 'var(--color-surface)',
        surfaceSubtle: 'var(--color-surface-subtle)',
        surfaceMuted: 'var(--color-surface-muted)',
        page: 'var(--color-page)',
        primary: 'var(--color-primary)',
        primaryStrong: 'var(--color-primary-strong)',
        primarySolid: 'var(--color-primary-solid)',
        accent: 'var(--color-accent)',
        border: 'var(--color-border)',
        borderSubtle: 'var(--color-border-subtle)',
        ink: 'var(--color-text)',
        subtle: 'var(--color-text-subtle)',
        muted: 'var(--color-text-muted)',
        success: 'var(--color-success)',
        warning: 'var(--color-warning)',
        danger: 'var(--color-danger)',
        dangerSolid: 'var(--color-danger-solid)',
        info: 'var(--color-info)',
        kntu: {
          navy:      '#1B3A6B',
          navyDark:  '#122850',
          navyLight: '#5B8AC9',   // accent that stays legible on dark surfaces
          green:     '#5A9A2E',
          greenLight:'#7FBF4D',
          orange:    '#E07820',
          orangeLight:'#F0974D',
          gray: {
            50:  '#F4F6F9',
            100: '#EEF0F5',
            200: '#DEE2E6',
            300: '#CBD2DB',
            400: '#98A2B0',
            500: '#667085',
            600: '#5B6B7C', // Phase 5.3: ≥4.5:1 on page and surface-muted
            700: '#4A5568',
            800: '#3B4754',
            900: '#2C3E50',
          },
        },
        // Dark-mode surface scale (navy-tinted, keeps the KNTU identity)
        night: {
          950: '#0A1120',
          900: '#0F1A2E',
          850: '#13213A',
          800: '#182742',
          700: '#22324F',
          600: '#2E4061',
          border: '#293B5C',
          text:   '#E2E8F0',
          muted:  '#94A3B8',
        },
        // Landing-preview palette. Channels live in design/landing-preview.css
        // (scoped to .lp-root) so the preview owns its palette without leaking
        // into the application, while Tailwind still generates alpha variants.
        lp: {
          accent: 'rgb(var(--lp-c-accent) / <alpha-value>)',
          'teal-soft': 'rgb(var(--lp-c-teal-soft) / <alpha-value>)',
          'teal-ink': 'rgb(var(--lp-c-teal-ink) / <alpha-value>)',
          mint: 'rgb(var(--lp-c-mint) / <alpha-value>)',
          warm: 'rgb(var(--lp-c-warm) / <alpha-value>)',
          'warm-soft': 'rgb(var(--lp-c-warm-soft) / <alpha-value>)',
          'warm-ink': 'rgb(var(--lp-c-warm-ink) / <alpha-value>)',
          'warm-ink2': 'rgb(var(--lp-c-warm-ink2) / <alpha-value>)',
          navy: 'rgb(var(--lp-c-navy) / <alpha-value>)',
          navy2: 'rgb(var(--lp-c-navy2) / <alpha-value>)',
          blue2: 'rgb(var(--lp-c-blue2) / <alpha-value>)',
          'blue-soft': 'rgb(var(--lp-c-blue-soft) / <alpha-value>)',
          'blue-50': 'rgb(var(--lp-c-blue-50) / <alpha-value>)',
          'blue-100': 'rgb(var(--lp-c-blue-100) / <alpha-value>)',
          'blue-200': 'rgb(var(--lp-c-blue-200) / <alpha-value>)',
          green: 'rgb(var(--lp-c-green) / <alpha-value>)',
          'green-soft': 'rgb(var(--lp-c-green-soft) / <alpha-value>)',
          'green-ink': 'rgb(var(--lp-c-green-ink) / <alpha-value>)',
          ink: 'rgb(var(--lp-c-ink) / <alpha-value>)',
          'ink-deep': 'rgb(var(--lp-c-ink-deep) / <alpha-value>)',
          dark: 'rgb(var(--lp-c-dark) / <alpha-value>)',
          'dark-text': 'rgb(var(--lp-c-dark-text) / <alpha-value>)',
          'nav-muted': 'rgb(var(--lp-c-nav-muted) / <alpha-value>)',
          'dark-muted': 'rgb(var(--lp-c-dark-muted) / <alpha-value>)',
          surface: 'rgb(var(--lp-c-surface) / <alpha-value>)',
          gray: 'rgb(var(--lp-c-gray) / <alpha-value>)',
          gray2: 'rgb(var(--lp-c-gray2) / <alpha-value>)',
          'panel-a': 'rgb(var(--lp-c-panel-a) / <alpha-value>)',
          'panel-b': 'rgb(var(--lp-c-panel-b) / <alpha-value>)',
          'panel-c': 'rgb(var(--lp-c-panel-c) / <alpha-value>)',
          'panel-d': 'rgb(var(--lp-c-panel-d) / <alpha-value>)',
          'panel-e': 'rgb(var(--lp-c-panel-e) / <alpha-value>)',
          'panel-f': 'rgb(var(--lp-c-panel-f) / <alpha-value>)',
          'panel-g': 'rgb(var(--lp-c-panel-g) / <alpha-value>)',
          hero: 'rgb(var(--lp-c-hero) / <alpha-value>)',
        },
      },
      boxShadow: {
        card: '0 1px 3px 0 rgba(16, 40, 80, 0.08), 0 1px 2px -1px rgba(16, 40, 80, 0.08)',
        cardHover: '0 8px 24px -6px rgba(16, 40, 80, 0.18)',
        float: '0 8px 24px -6px rgba(16, 40, 80, 0.18)',
        glow: '0 0 0 4px rgba(91, 138, 201, 0.15)',
      },
      transitionDuration: {
        hover: '180ms',
        250: '250ms',
      },
      transitionTimingFunction: {
        standard: 'cubic-bezier(0.22, 1, 0.36, 1)',
      },
      keyframes: {
        fadeIn:     { '0%': { opacity: '0' }, '100%': { opacity: '1' } },
        fadeInUp:   { '0%': { opacity: '0', transform: 'translateY(8px)' }, '100%': { opacity: '1', transform: 'translateY(0)' } },
        scaleIn:    { '0%': { opacity: '0', transform: 'scale(0.96)' }, '100%': { opacity: '1', transform: 'scale(1)' } },
        slideInRight: { '0%': { opacity: '0', transform: 'translateX(24px)' }, '100%': { opacity: '1', transform: 'translateX(0)' } },
        slideInLeft: { '0%': { opacity: '0', transform: 'translateX(-24px)' }, '100%': { opacity: '1', transform: 'translateX(0)' } },
        slideUp:    { '0%': { opacity: '0', transform: 'translateY(24px)' }, '100%': { opacity: '1', transform: 'translateY(0)' } },
        slideDown:  { '0%': { opacity: '0', transform: 'translateY(-8px)' }, '100%': { opacity: '1', transform: 'translateY(0)' } },
        shimmer:    { '100%': { transform: 'translateX(100%)' } },
        dot:        { '0%, 80%, 100%': { opacity: '0.2', transform: 'translateY(0)' }, '40%': { opacity: '1', transform: 'translateY(-3px)' } },
        growBar:    { '0%': { transform: 'scaleY(0)' }, '100%': { transform: 'scaleY(1)' } },
      },
      animation: {
        // `backwards` (not `both`) lets hover transforms work after the
        // entrance animation finishes, while still hiding the element during
        // its stagger delay. Do not switch back to `both`.
        fadeIn:     'fadeIn 0.3s ease-out backwards',
        fadeInUp:   'fadeInUp 0.35s ease-out backwards',
        scaleIn:    'scaleIn 0.2s ease-out both',
        slideInRight:'slideInRight 0.3s ease-out both',
        slideInLeft: 'slideInLeft 0.3s ease-out both',
        slideUp:    'slideUp 0.3s ease-out both',
        slideDown:  'slideDown 0.2s ease-out both',
        shimmer:    'shimmer 1.6s infinite',
        growBar:    'growBar 0.6s cubic-bezier(0.22, 1, 0.36, 1) both',
      },
    },
  },
  plugins: [],
}
