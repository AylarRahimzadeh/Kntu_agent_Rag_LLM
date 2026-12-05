# Motion performance note (Phase 12.4)

The motion system is CSS-only (no JS animation library): `.motion-card`
entrance (`fadeInUp` 350 ms, staggered ≤ 360 ms), hover lift (transform +
shadow 200 ms), press scale, `.motion-expand` grid-rows collapse, `.ham-bar`
morph. Only `transform` and `opacity` animate; `prefers-reduced-motion`
collapses all movement to ~0 ms (fades kept).

Instrumented Lighthouse/DevTools profiling was not runnable in this sandbox
(Vite cannot start: `node_modules` was installed on Windows so the Linux
rollup/esbuild native binaries are empty stubs, and the npm registry is
blocked from the sandbox). By construction the cost is one short compositor-
only keyframe per card, capped stagger, entrance-once (`both` fill, no
re-trigger), no animation on streaming tokens or lists beyond the first
screenful, skeleton→content fade only.

To reproduce on your machine: `npm run dev`, open dashboard + chat, record a
DevTools Performance trace, confirm no layout shifts after entrance and
60 fps hover. Re-run `node scripts/check-contrast.mjs` after any palette edit.
