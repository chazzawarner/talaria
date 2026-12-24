# Talaria UI

A desktop window onto recorded runs. It lists `runs/`, opens any `run.json`, and starts new runs
through the library, with any setting changed. It simulates nothing.

    npm install
    npm run app          # the app
    npm run dev          # then http://localhost:5199/design.html for the design system

## Checks

None of these opens a window.

| Level | What it checks | Command | When |
|---|---|---|---|
| Rules | types, interface rules (below) | `npm run typecheck && npm run lint` | every change |
| Logic | reading records, building signals, settings | `npm test` | every change |
| Ordering | answers that arrive late, or in any order | `npm test` (`store.test.ts`, fast-check) | every change |
| Rust side | files, menus; also regenerates `src/bindings/` | `(cd src-tauri && cargo test)` | every change |
| Screens | the main tasks, and one test for each bug found | `npm run test:ui` (Playwright) | every change |
| Exploration | what must hold whatever anyone does | `npm run fuzz` (Bombadil, one minute) | before a commit |
| | the same for ten minutes | `npm run fuzz 600` | before a release |
| Real app | hidden: runs and opens every scenario | `scripts/smoke.sh` | before a commit |

- `npm run test:ui` runs in WebKit, which the Mac app uses, and in Chromium. Both need
  `npx playwright install webkit chromium-headless-shell` once.
- A bug found by `npm run fuzz` becomes a small test in `store.test.ts` or `app.spec.ts`. Random runs do not
  repeat reliably. Its traces are in `fuzz-results/`, until the next run.
- `npm run fuzz:self` plants a bug for each exploration rule and expects it to be caught. Run it after
  changing `tests/fuzz/`.
- The page's tests use a stand-in for the Rust side (`tests/backend.ts`). Only `scripts/smoke.sh` tests the two together.
- None of this is evidence about physics or guidance. That is `docs/verification.md`.

## Rules

- **One clock.** `store.k`, a recorded row number, is the only "now". Nothing between rows is shown.
- **One command, one place.** The menu bar (`src-tauri/src/menu.rs`) sends an event; the page does the
  work. Buttons call the same functions.
- **Events come from the record.** `events.ts` marks only what the record holds or what follows exactly
  from it. The record has no event list yet, so engine switches and contact are not marked.
- **One verdict.** `judge()` in `record.ts` decides pass or fail, and `<Verdict>` is the only way to show
  it. A run passes only if the record says so, at least one check ran, and none failed.
- **Recorded or labelled.** `signals.ts` may calculate simple display values from recorded ones; they are
  marked "Calculated". If the library starts recording one, use that instead.
- **The library decides what a scenario is.** The new-run window builds its fields from the library's
  own schema (`settings.ts`, `src-tauri/src/library.py`), and the library checks every value again.
  Scenario files are never written. An edited run gets its own name and a description of each change.
- **Say a failure twice at most.** Beside the title, and once where it says what failed. Everything else
  stays neutral, and red is used for nothing else.
- **The arrangement is the person's.** `dock.tsx`: panels can be dragged, tabbed, split, repeated or
  closed, and are saved as they go. There is one Checks panel, since a second could only repeat it. Playback sits outside the panels because it drives all of them.
- **The lander is a stand-in.** `Lander.tsx` draws it to scale from the vehicle's recorded size. Runs are point
  masses with no attitude, so it points along the recorded force and the legend says so. From far off a
  dot marks it instead. When a run records attitude, draw that instead.
- **No landing in the layout.** `signals.ts` is the only place that knows telemetry names. A signal it
  has never seen is still offered under its recorded name.

## Design system

`src/design/`: `tokens.css` holds every colour, size and type choice for both themes, `components.tsx`
the parts, and `design.html` shows them. Components use token roles, never raw values. Red means
failure and nothing else, and always comes with a mark and a word. The first three parts of any
vector keep the same colours in the plots and in 3D.

Icons and the logo follow `ICONS.md`; `node scripts/icon.mjs` remakes the app icon from the logo.

Labels, headings, buttons and statuses are in Title Case; sentences are not. Headings have no subtitles:
a run's description and solver facts open from the Passed or Failed label beside its name.

`lint/` holds ESLint rules for common faults in AI-written interfaces, copied from the machine-wide
`~/.agents/skills/deslop-ui/lint`. One of that skill's ideas gives way to this project's own rules:
calculated values are labelled in place instead of in a tooltip.
