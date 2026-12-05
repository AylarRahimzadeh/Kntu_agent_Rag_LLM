// Contrast check (Phase 12.2). Pure node, no deps: node scripts/check-contrast.mjs
// Exits non-zero if body text < 4.5:1 or large text < 3:1 in either mode.
function lum(hex) {
  const c = hex.replace('#', '')
  const v = [0, 2, 4].map((i) => parseInt(c.slice(i, i + 2), 16) / 255)
    .map((x) => (x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4)))
  return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
}
function ratio(a, b) {
  const x = lum(a), y = lum(b)
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)
}
const checks = [
  ['body light', '#2C3E50', '#FFFFFF', 4.5],
  ['muted light', '#5B6B7C', '#FFFFFF', 4.5],
  ['muted on page light', '#5B6B7C', '#F6F8FB', 4.5],
  ['muted on surface-muted light', '#5B6B7C', '#EEF0F5', 4.5],
  ['button light', '#FFFFFF', '#1B3A6B', 4.5],
  ['accent large light', '#0E7C86', '#FFFFFF', 3.0],
  ['body dark', '#E2E8F0', '#13213A', 4.5],
  ['muted dark', '#94A3B8', '#13213A', 4.5],
  ['muted on page dark', '#94A3B8', '#0A1120', 4.5],
  ['muted on surface-muted dark', '#94A3B8', '#182742', 4.5],
  ['accent dark', '#5EEAD4', '#13213A', 3.0],
  ['primary dark', '#7FB3E8', '#13213A', 4.5],
  ['primary-strong dark', '#A8CDF0', '#182742', 4.5],
]
let fail = 0
for (const [name, fg, bg, min] of checks) {
  const r = ratio(fg, bg)
  const ok = r >= min
  if (!ok) fail++
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}: ${r.toFixed(2)}:1 (needs ${min})`)
}
process.exit(fail ? 1 : 0)
