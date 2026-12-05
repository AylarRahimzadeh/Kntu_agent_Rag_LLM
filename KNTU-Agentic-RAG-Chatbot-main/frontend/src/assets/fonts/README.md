# Self-hosted Persian font

`Vazirmatn-Variable.woff2` is bundled here (weights 100–900, ~111KB) so the app
renders Persian correctly **offline** with the real brand font instead of the
system fallback stack.

- Source: Vazirmatn v33.0.3 — https://github.com/rastikerdar/vazirmatn
- Licence: SIL Open Font License 1.1 — see `OFL.txt` in this folder.
- Loaded from `src/design/tokens.css` via `@font-face` (`font-weight: 100 900`).

Do **not** re-add the Google Fonts `<link>` in `index.html`: the demo must not
depend on external networks (roadmap 12.2).
