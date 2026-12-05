# Screenshot checklist (Phase 12.1, manual — Playwright blocked in sandbox)

On your machine: `npm run dev`, then capture each page at 360 / 768 / 1280 px,
light + dark, RTL Persian:

- `/login` (existing form; Phase 13 replaces with landing+login flow)
- `/dashboard` (MotionCard stat stagger, hero CTA)
- `/chat` (drawer closed + drawer open)
- `/admin` (4 KPI MotionCards)
- `/admin/documents`, `/admin/settings`, `/admin/users`
- `/dev/styleguide` (palette + components in both modes)

Acceptance visuals: hamburger morphs bars↔close; drawer slides from the right
(RTL start) with overlay; active route highlighted; user + role top, logout
bottom; keyboard focus ring visible; reduced-motion (OS setting) disables
movement, keeps fades.
