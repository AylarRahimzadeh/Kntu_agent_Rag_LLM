// CI grep check (Phase 12.2): no hard-coded hex in components.
// Allowlist: SVG/canvas internals (charts) + Slider gradient, which reuse the
// palette and are not text colors. Run: node scripts/check-no-hardcoded-colors.mjs
import { readFileSync, readdirSync, statSync } from 'fs'
import { join } from 'path'
import { fileURLToPath } from 'url'

const SRC = fileURLToPath(new URL('../src', import.meta.url))
const ALLOW = new Set([
  'components/ui/LineChart.jsx',
  'components/ui/DonutChart.jsx',
  'components/ui/BarChart.jsx',
  'components/ui/Slider.jsx',
  'pages/admin/AdminDashboardPage.jsx', // donut data colors (chart internals)
  'pages/dev/StyleguidePage.jsx', // displays literal token values as documentation
])
const HEX = /#[0-9A-Fa-f]{3,8}\b/g

function walk(dir, out = []) {
  for (const e of readdirSync(dir)) {
    const p = join(dir, e)
    if (statSync(p).isDirectory()) walk(p, out)
    else if (/\.(jsx|js)$/.test(e)) out.push(p)
  }
  return out
}

let bad = 0
for (const f of walk(SRC)) {
  const rel = f.slice(SRC.length + 1).replace(/\\/g, '/')
  if (ALLOW.has(rel)) continue
  const hits = readFileSync(f, 'utf8').match(HEX)
  if (hits) {
    bad++
    console.log(`FAIL ${rel}: ${[...new Set(hits)].join(', ')}`)
  }
}
console.log(bad ? `${bad} file(s) with hard-coded colors` : 'PASS: no hard-coded colors outside allowlist')
process.exit(bad ? 1 : 0)
