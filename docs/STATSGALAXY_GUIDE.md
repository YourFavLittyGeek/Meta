# Stats Galaxy: guide for people who work on it

Stats Galaxy has 16 planets with 138 lessons, 11 labs with 50 experiments, and 5 pathways with 31 steps.

## Run it

```bash
cd frontend && npm ci && npm run build && cd ..   # builds the pages into meta_engine/web/static
.venv/bin/meta-engine app                         # opens the app (setup: see README). Then choose Stats Galaxy
```

While you change the pages: start the app on port 8600, run `npm run dev` in `frontend`, and open `http://localhost:5173/#/galaxy`.

## Check it

```bash
cd frontend && npm run check                       # draws every experiment, checks links, questions, texts, progress
pytest tests/test_phase72_stats_galaxy.py          # lessons, boards and labs against the numbers from R, saved progress
node tests/browser/learners.cjs http://127.0.0.1:8600   # does learners' tasks in a real browser (see STATSGALAXY_USABILITY.md)
```

## Where things are (`frontend/src/galaxy`)

| Place | What it holds |
|---|---|
| `engine/*.ts` | All calculations of the labs. Plain functions without pages. Chance comes from a seed, so the same input gives the same output. |
| `sums.ts` | Calculations of the boards in the lessons. The meta-analysis itself is shared with the labs (`engine/meta.ts`). |
| `labs/index.ts` | The list of labs: name, planet, experiments, lessons, search words. |
| `labs/kit.tsx`, `labs/forest.tsx` | Sliders, choices, charts, questions, forest plot. Every lab uses these. |
| `labs/<name>.tsx` | One lab: what you see, tasks, questions, formulas, limits. |
| `planets.ts` | The 16 planets and the five parts, named after the five books of Moses. |
| `sky.tsx` | What moves: turning planets (`art/spin` holds their maps), shooting stars, the flight between pages. All of it stops when the computer asks for less motion. |
| `paths.ts` | The pathways, as plain data. |
| `progress.ts` | What the learner has seen, tried, finished and got wrong. |
| `lessons/*.md` (top folder) | The lessons. After a change: `python3 lessons/build.py`. |

## Add a lab

1. Put the calculation in `engine/`, without any page code. Import with `.ts` at the end, so that Node can run it alone.
2. Write `labs/<planet>-<name>.tsx`. It exports `lab: Lab` with `Body`, `experiments`, `formulas` and `limits`. TypeScript tells you what is missing.
3. Add one entry in `labs/index.ts`. Search, progress, the planet page and the list of labs find it there.
4. Add cases to `lessons/check/labs.ts` and work them out a second way in `lessons/check/labs.R`. Then run:
   `node --experimental-strip-types lessons/check/labs.ts > labs.json && Rscript lessons/check/labs.R labs.json docs/STATSGALAXY_LAB_CHECK.csv`
5. If a text claims a number, add a line to `frontend/check.mjs`.

Rules: easy words, all data made up and labelled, no number typed in that the app can calculate, never colour alone.

## Calculations

`docs/STATSGALAXY_LAB_CHECK.csv` compares 531 numbers with R (metafor, survival, pROC, rms, netmeta, ldbounds, bayesmeta, or our own formula or simulation; the file says which). Each lab shows its formulas under "How is it calculated?" and its limits under "What this lab can't show". The main choices:

- Meta-analysis: inverse variance; τ² by REML; Wald interval; prediction interval with t and k − 1, as in the Cochrane Handbook. The Neptune lab lets you change the last two. 0.5 is added only to trials with a zero cell; a trial with no events, or only events, in both groups is left out.
- Fewer than 3 studies, or a common-effect model: no prediction interval.
- Limits for repeated looks: O'Brien-Fleming type spending (Lan-DeMets), two-sided 5%.
- Network: common effect, trials with two groups. Ranking by P-score.
- Bayes: normal priors and data; the few-studies model works on a grid of τ.
- Prediction model: logistic regression, optional ridge.

The engine keeps full precision. Rounding happens only when a number is shown.

## Progress

Kept in the browser (`localStorage`: `galaxy-done`, `galaxy-last`, `galaxy-notes`) and in `galaxy.json` beside the Murph library, so that several windows agree. Nothing is sent anywhere. The newer answer wins. Progress from older versions stays valid. Levels: opened, practised (tried something), completed (went through all of it), understood (every question right at the first try, the last time it was asked). A wrong answer comes back at once, then after 1, 3, 7, 21 and 60 days.

## Known limits

- No statistician and no teacher has reviewed the labs or pathways. The numbers were checked with R, the wording was not.
- No person has been watched using them (see `STATSGALAXY_USABILITY.md`).
- Each lab lists its own simplifications.
- Everything is in English.

## Release

1. All checks above are fine, and `meta_engine/web/static` comes from the newest `npm run build`. CI compares it.
2. Merge to `main`, and wait until CI is green.
3. Raise the version, then make a GitHub release with a tag. The desktop workflow (`.github/workflows/desktop.yml`) builds the apps.
4. Open the built app once, finish a lesson and a lab, close it, open it again: the progress must still be there.
