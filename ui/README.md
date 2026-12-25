# Talaria UI

A desktop window onto recorded runs. It lists `runs/`, opens any `run.json`, and starts new runs
through the library, with any setting changed. It simulates nothing.

| View | Shows |
|---|---|
| Trajectory, Signals, Checks | The flight, its numbers over time, and what was checked |
| Problem | What is being solved: its equations, with this run's numbers, and what answers are compared with |
| Craft | The craft up close, and where each of its numbers came from |
| Campaign | Many flights of one scenario: landing zone, pass rate with its interval, failures, spread over time |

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
- `tests/fixtures/` holds real records. For the problems after landing, `tests/thin.py` left out most rows and
  changed none. `tests/describe.py` remakes `tests/descriptions/`, what the library says of each problem.
  `tests/campaigns/` holds a real campaign. `tests/scenarios/` is what `src-tauri/src/library.py show` prints.
- `node scripts/screenshots.mjs RUNS_DIR ../docs/images` remakes the pictures in the main README from real runs.
- None of this is evidence about physics or guidance. That is `docs/verification.md`.

## Rules

- **One clock.** `store.k`, a recorded row number, is the only "now". Nothing between rows is shown.
- **One command, one place.** The menu bar (`src-tauri/src/menu.rs`) sends an event; the page does the
  work. Buttons call the same functions.
- **Events come from the record.** `events.ts` marks only what the record holds or what follows exactly
  from it: contact, a latch, burns, the start of each phase. The record has no event list yet, so engine switches are not marked.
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
  closed, and are saved as they go. There is one Checks panel and one Problem panel, since a second could only repeat it. Playback sits outside the panels because it drives all of them.
- **What is not recorded is labelled.** Craft are drawn at their recorded size and attitude. A landing run
  records no attitude, so its lander points along the recorded force, and the legend says so. A size is
  never guessed: a craft without one is a dot marked "Size Not Recorded". From far off a dot marks any craft.
- **No landing in the layout.** `scene.ts` says what each problem puts in 3D, and `signals.ts` is the only
  place that knows telemetry names. The panels know neither. A signal or a problem they have never seen
  still opens, with its signals under their recorded names, its checks and its result.
- **Statistics are the library's.** `campaign.ts` reads them and draws them. It counts nothing itself but the bars
  of a histogram. A campaign takes the place of a run's panels; one of its runs is flown again to be opened.
- **The library explains a problem.** The Problem and Craft views show what `talaria describe` says, so a new
  problem needs nothing here. A number whose source the file does not state says "Not Stated". Equations are
  drawn as MathML by KaTeX, with no fonts of its own.
- **A real place is drawn from its images.** `Moon.tsx` has Blue Ghost's landing site and `BlueGhost.tsx` its
  lander. Every moving part follows the record. Exhaust, dust, stones and fine ground are invented, and the
  legend says so. Another site gets no ground.
- **Over the Earth,** `Earth.tsx` draws a craft in orbit with NASA's image below, and `Dragon.tsx` has Crew Dragon and
  the station. The ring, its struts and each thruster follow the record. `StarshipInOrbit.tsx` has two Starships, one filling the
  other, with the liquid in each tank drawn over the hull. `Orion.tsx` has Orion, with Dragon's ring, and
  Starship with a port on its nose. `Plume.tsx` and `Sky.tsx` serve both places.
- **Auto speed shows rows at a steady rate,** so a run slows down where it was recorded more finely. It is the
  default only for a long run with such parts.
- **Axes keep their frame's names.** East, North and Up only in `mars_local_enu` and `moon_site_enu`, and never for a turn or
  a force about a body's own axes. In `LVLH_ROTATING` the third axis points at the planet, so it is drawn
  downwards. `target_start_inertial` has no ground.
- **A plan is drawn where it was recorded.** One with its own times is dots, with nothing between them.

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
