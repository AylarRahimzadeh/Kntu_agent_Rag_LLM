# Landing preview — NOTUS

A full redesign candidate for the public landing page, mounted at
**`/landing-preview`**. The live landing at `/` is untouched until this route is
approved.

## Why it lives here

The preview uses the same real content as the live landing (sample answer,
FAQ, navigation, live stats) and the same application shell, so it can be
reviewed against the actual product. Its styles are scoped under `.lp-root`, so
nothing leaks into the rest of the app.

## Files

| File | Purpose |
|---|---|
| `src/pages/LandingPreviewPage.jsx` | Route composition, scroll progress |
| `src/components/landing-preview/PreviewHeader.jsx` | Sticky/fixed header, keeps `data-testid="landing-login-btn"` and the top-right CTA |
| `PreviewHero.jsx` + `HeroBackdrop.jsx` + `MeshTexture.jsx` + `HeroRibbons.jsx` + `ChatMock.jsx` | Hero, light/dark atmosphere, silk mesh, travelling threads, live chat window |
| `PreviewHero.jsx` (opening act) | Package B: mesh bloom, headline focus-pull, question typing, four-stage pipeline, answer arrival, citation comet, and the 3D product window with pointer tilt/glare |
| `MovingGrid.jsx` | Animated graph-paper runs used inside the capability cards |
| `StatsFan.jsx` + `PreviewStats.jsx` | Full-bleed stats band with the radial signal fan and five selectable palettes |
| `AssuranceBand.jsx` + `HorizonArcs.jsx` | Closing guarantee band, directly above the footer |
| `PreviewAnnouncements.jsx` | Active announcements (same API, pauses on hover/focus, respects reduced motion) |
| `EvidenceSection.jsx` | Real answer + verifiable source cards + citation jump |
| `PreviewStats.jsx` | `/api/public/landing-stats`; shows `—` instead of inventing numbers |
| `FeaturesSection.jsx` | Four capabilities with small, content-specific visuals |
| `HowItWorksSection.jsx` | Four-stage retrieval rail |
| `ProductShot.jsx` | Real product screenshots (student chat / admin documents) |
| `AboutSection.jsx` | Thesis and university attribution |
| `PrivacySection.jsx`, `FaqSection.jsx`, `FinalCta.jsx` | Scope, limits, research disclaimer, closing CTA |
| `PreviewFooter.jsx` | Links + the oversized `NOTUS` watermark |
| `src/design/landing-preview.css` | Scoped tokens, atmosphere, glass, motion, RTL-safe details |

## Data & assets

- Copy, sample answer and sources come from
  `src/data/landingSample.js`, `src/data/faqData.js` and
  `src/data/landingNav.js` — no marketing copy was invented.
- Stats and announcements are fetched from the existing endpoints. With the
  backend offline the stats read `—` and the announcement strip hides.
- The stats band's radial fan is a canvas (`StatsFan.jsx`) with five
  selectable climates (navy, teal, spring, sunset, night). The choice is saved
  in `localStorage` under `notus-stat-preset`.
- The closing guarantee band's warm arcs are CSS rings with a small pointer
  parallax (`HorizonArcs.jsx`). Its background is a radial wash centred on the
  arcs, and it sits directly above the footer. Both respect reduced motion.
- Both the stats band and the closing band put their colour on a masked
  background layer, so the gradient dissolves into the page at both edges
  instead of ending on a border.
- The evidence source cards drift on a slow float, with a moving gradient
  wash, an animated border, a graph-paper run and a pointer spotlight.
- Screenshots live in `public/landing/` (`chat-sources.png`,
  `admin-documents.png`) and were cropped to remove browser chrome. Replace them
  with fresh captures when the UI changes.
- Vazirmatn is the existing self-hosted font; no CDN or new font was added.

## Promoting it to `/`

1. Point the `/` route at `LandingPreviewPage` (or move the page into
   `pages/LandingPage.jsx`).
2. Keep the `data-testid="landing-login-btn"` contract and the physical
   top-right CTA; `e2e/landing_flow.spec.js` asserts both.
3. Keep the research-prototype disclaimer and the privacy/limits section.
4. Delete `src/components/home/*` only after the new sections replace every one
   of their anchors (`#sample-answer`, `#features`, `#how-it-works`, `#about`,
   `#privacy`, `#faq`).
5. The `/landing-preview` route can then be removed.

## Palette & motion

KNTU identity only: navy `#1B3A6B`, teal `#0E7C86`, green `#5A9A2E`, warm
`#E07820`. The hero has two complete skins: the light one is a paper-blue sky
with a navy headline and silk texture; the dark one is the navy room. The chat
window itself stays dark in both so it reads as the product. Card borders carry
a slow travelling highlight, and the footer wordmark fades into the page.

The preview follows the app's existing theme toggle (`light` / `dark`), and
reduced-motion users get the same layout with the movement switched off.

The hero opens with package B (~2.4s), on top of A's visual layer: the silk mesh
blooms from the top-right, the grid reveals from the centre, the headline words
focus-pull in (word-level, so Persian joins stay intact), the gradient line
wipes in from the right, and the product window rises with a gentle 3D tilt.
Inside it, the question types in, the four retrieval stages tick, the answer
lines arrive one by one, the citation chips pop, and a citation comet lands on
the floating source card while the atmosphere pulses. After the entrance the
window leans toward the pointer and shows a moving glare.

The evidence section keeps two animated citation threads between the answer and
its source cards; clicking a citation chip lights the matching thread and card.
No fixed decorative line is left behind anywhere.
