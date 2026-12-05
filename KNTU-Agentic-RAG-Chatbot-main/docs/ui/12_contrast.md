# Contrast check (Phase 12.2, Option A navy/teal)

Computed with the WCAG relative-luminance formula (`frontend/scripts/check-contrast.mjs`, pure node, no deps).

| Pair | Ratio | Verdict |
|---|---|---|
| Body text light `#2C3E50` on `#FFFFFF` | 10.98:1 | PASS (≥ 4.5) |
| Muted text light `#6C757D` on `#FFFFFF` | 4.69:1 | PASS (≥ 4.5) |
| White on primary button `#1B3A6B` | 11.27:1 | PASS |
| Teal accent `#0E7C86` on white (large text / icons / graphics) | 4.95:1 | PASS for large (≥ 3); not used for body text |
| Body text dark `#E2E8F0` on `#13213A` | 13.04:1 | PASS |
| Muted text dark `#94A3B8` on `#13213A` | 6.27:1 | PASS |
| Teal accent dark `#5EEAD4` on `#13213A` | 10.87:1 | PASS |
| Primary light `#7FB3E8` on `#13213A` | 7.28:1 | PASS |

Rules: `--color-accent` (light `#0E7C86`) is for large text, icons, and focus rings only — never body copy. Hard-coded hex remaining in `LineChart`/`Slider`/dashboard donut data colors are SVG/canvas internals, not text, and reuse the same palette.
