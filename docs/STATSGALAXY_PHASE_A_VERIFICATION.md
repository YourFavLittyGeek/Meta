# Stats Galaxy: check of the 199 Phase A changes

Date: 2026-12-31. Branch: `claude/modest-rubin-44o7mj`. Checked commit: `47a6efb1982286c1561091f3152e566a4364cd52`. Its parent: `3dce03fc58fde2f1e09837c77e6c5053127eb61e`.

**Who checked this.** An AI assistant (Claude). The same assistant also made the 199 changes, so this is a second, critical look, but **not a truly independent one**. No statistician, no doctor and no teacher has reviewed it.

## Result

| Status in the checked commit | Number |
|---|---|
| VERIFIED | 159 |
| VERIFIED WITH LIMITATION | 32 |
| PARTIALLY VERIFIED | 5 |
| INCORRECT | 3 |
| REGRESSION | 0 |
| NOT IMPLEMENTED | 0 |
| UNVERIFIABLE | 0 |
| **All** | 199 |

“Verified” means: the change is in the source, the arithmetic is right, and the statement agrees with the source given or with standard statistics. It does **not** mean that an expert agreed. “Regression: 0” means that no change made a right statement wrong. The three incorrect ones replaced a wrong sentence with a softer one that was still wrong.

The 8 partly right or incorrect changes are corrected now. In all, this audit made 37 small edits in 21 lessons. Every change has its own row in [STATSGALAXY_PHASE_A_REGISTER.csv](STATSGALAXY_PHASE_A_REGISTER.csv).

## Changes that did not pass

| ID | Lesson | Status | Why | What was done |
|---|---|---|---|---|
| A025 | Europa 4 | PARTIALLY VERIFIED | The statement is right. But the table had no row between 0 and 0.40, and the quiz asks about 0.35. | Row “Up to 0.40” added. |
| A102 | Pluto 7 | PARTIALLY VERIFIED | V2 exists, but its developers still call the version of November 2025 a draft. The lesson presented it as simply newer. | Corrected: V2 named as a draft. |
| A103 | Pluto 8 | PARTIALLY VERIFIED | QUADAS-3 is no longer only an option. Its developers call it the current version and recommend it. | Corrected: QUADAS-3 first. |
| A104 | Pluto 8 | PARTIALLY VERIFIED | QUADAS-3 is no longer only an option. Its developers call it the current version and recommend it. | Corrected: QUADAS-3 first. |
| A105 | Pluto 10 | INCORRECT | The pooled result of the two good trials is 0.93 (0.80 to 1.09). “Probably a small effect or none” reads this as evidence of no effect. The interval also fits 20% less risk. | Corrected in this audit. |
| A159 | Rimal 6 | PARTIALLY VERIFIED | With Fisher’s test, which the index is usually calculated with, the answer is 1, not 2. The board used chi² and mentioned Fisher only in brackets. | Corrected: board and text use Fisher’s test. |
| A192 | Saturn 3 | INCORRECT | “Very probably helps” turns an interval into a probability. That is the mistake this lesson and Saturn 4 warn about. | Corrected in this audit. |
| A195 | Neptune 2 | INCORRECT | “So they very probably disagree” turns a p-value into a probability. | Corrected in this audit. |

## Important findings

| Where | Problem | Now |
|---|---|---|
| Chance and p-values (Saturn 3 and 5, Jupiter 4, Neptune 2 and 6) | Five lessons still said that a result is “probably real” or “very probably” different because of an interval or a p-value. Saturn 4 teaches that this is wrong. Two of these sentences came from Phase A, the others were older and Phase A missed them. | Corrected. A test now looks for such sentences. |
| Pluto 10 | “Probably a small effect or none” for 0.93 (0.80 to 1.09). The interval also fits 20% less risk. | Corrected. |
| Rimal 6 | The fragility index is usually defined with Fisher’s test. The board used chi² and gave 2. With Fisher’s test it is 1. | Board, text and checks changed. |
| Kappa board (Europa 4) | Some slider positions can’t exist, and the board still showed a kappa, down to −9. | The board now says that the two numbers can’t happen together. |
| Bus board (Rimal 1) | 40 people in all, but 50 in one bus. | The slider starts at 100 people. |
| Bell board (Mars 6) | “100 of 100 people are below this”, and “people” for trains. | Now “more than 99 of 100” and “trains”. |
| Survival board (Venus 7) | The lesson says the curve is a staircase, the board draws smooth lines. | Note on the board. |
| Jupiter 1 and Neptune 7 | An interval up to 6.4 stars on a scale of 5. A simple weighted line called meta-regression. | Notes on the boards. |
| Jupiter 9 | Trials with zero events in both groups “can’t say anything about the ratio”. That is true for the usual methods only. | Corrected, with a warning about pooling differences. |
| Tools (Pluto 7 and 8) | ROBINS-I V2 is still a draft. QUADAS-3 is already the recommended version. PROBAST has a new version, too. | Corrected. |
| Saturn 4 | One board counts two sides, the other one side. Nobody explained it. | Explanation added. |

## Baseline (Phase 0)

- The commit changed 51 files: 2,735 lines added, 451 removed.
- 138 lessons on 16 planets. 86 lessons were changed, the same number as in the log.
- 198 entries were found word for word: the old text in the parent commit, the new text in the checked commit. The other one (A199, a new board) is described in words in the log. The board is there and gives the numbers named.
- Titles, order and numbers of all 138 lessons are the same in all three versions. So links and saved progress (`planet/number`) stay valid.
- One title of a part was changed in Phase A (Saturn 5, “Two minutes faster” to “One minute faster”). Links use numbers, so nothing breaks.

## Scientific review and software tests are two things

**Scientific review:** all 138 lessons were read again, 199 changes were judged one by one. **Software tests:** they show that the app calculates what R calculates and that nothing crashes. They can’t show that a sentence is true or that a learner understands it.

## Edits made in this audit

| Lesson | Before | After | Why |
|---|---|---|---|
| Europa 4 | / About 0 / No better than luck / Rules may be unclear, or nearly everything got the same answer: look which / | / About 0 / No better than luck / Rules may be unclear, or nearly everything got the same answer: look which / / Up to 0.40 / A bit better than luck / Talk about the rules, and look at the percentage, too / | The table jumped from 0 to 0.41, but the quiz asks about 0.35. |
| Mars 6 | "line":183,"d":0,"step":1,"read":"z" | "line":183,"d":0,"step":1,"read":"z","who":"men" | The board said “100 of 100 people are below this” for very high values (rounding), and “people” for trains. |
| Mars 6 | "read":"z","name":"your train" | "read":"z","who":"trains","name":"your train" | Same board fault. |
| Saturn 3 | / The whole interval is on one side / Probably a real difference / Ask if it’s big enough to matter / | / The whole interval is on one side / “No difference” doesn’t fit well with the data / Ask if the difference is big enough to matter / | Contradicted Saturn 4: an interval or a p-value doesn’t give the probability that an effect is real. |
| Saturn 3 | **Drug A** helps, and we’re quite sure. | **Drug A**: less pain, and its line is short and far from 0. | Same contradiction. |
| Saturn 3 | **Drug C** very probably helps, but so little that nobody would feel it. | **Drug C** is on the good side, too, but the effect is so small that nobody would feel it. | Same contradiction. |
| Saturn 4 | … - **Very common mistake:** a large p-value | … - **One side or both sides?** With the coin, very few heads would be strange, too. So the board counts both sides. With the rain, you’d only complain about too much | The two boards use a two-sided and a one-sided p-value, and nothing explained it. |
| Saturn 5 | The p-value says: it’s probably real. Only you can say if it’s big enough to matter. | The p-value says: this doesn’t fit well with “no difference”. Only you can say if one minute is big enough to matter. | Contradicted Saturn 4 and the In short line of this same lesson. |
| Saturn 5 | It’s real, but who cares? | Clear, but who cares? | Same. |
| Saturn 5 | "bins":["Real, but too small","Real and important","We don’t know"] | "bins":["Clear, but too small","Clear and important","We don’t know"] | Same. |
| Saturn 5 | You need both: it should be real, and it should be worth it. | You need both: it should be hard to explain by luck, and it should be worth it. | Same. |
| Saturn 5 | / Significant and big / Real, and people feel it / | / Significant and big / Hard to explain by luck, and people feel it / | Same. |
| Saturn 5 | / Significant and tiny / Real, but nobody feels it / | / Significant and tiny / Hard to explain by luck, but nobody feels it / | Same. |
| Saturn 5 | - [x] Real, but too small to matter — Right. | - [x] Clear, but too small to matter — Right. | Same. |
| Venus 7 | "xn":"months","yn":"alive, %","at":24 | "note":"Drawn as smooth lines to make reading easier. Real Kaplan-Meier curves go down in steps.","xn":"months","yn":"alive, %","at":24 | The lesson says the curve is a staircase, but this board draws smooth lines. |
| Pluto 7 | ROBINS-I has a newer version (V2), so write down the version, too. | ROBINS-I has a second version (V2). In December 2026 it was still a draft, so write down which version you used. | The developers’ page calls the version of 20 November 2025 a draft that can still change. |
| Pluto 8 | / Compared with the best test / QUADAS-2, or the new QUADAS-3 / | / Compared with the best test / QUADAS-3 (new in 2026). Older reviews used QUADAS-2 / | The developers now call QUADAS-3 the current version and recommend it. |
| Pluto 8 | "Right: QUADAS-2." | "Right: QUADAS." | Same. |
| Pluto 8 | Tool? QUADAS-2 (or its new version from 2026, QUADAS-3). It asks, for example: did | Tool? QUADAS-3, or QUADAS-2 if your plan was written before 2026. A typical question is: did | Same. |
| Pluto 8 | / A prediction model / A score or an app / PROBAST / | / A prediction model / A score or an app / PROBAST (the 2025 version is called PROBAST+AI) / | An updated tool was published in 2025. |
| Pluto 10 | The good trials say: probably a small effect or none. That’s the most important sentence of your whole review. | The two good trials alone don’t show a clear effect: about 20% less risk fits, and a bit more risk fits, too. That’s the most important sentence of your whole review. | “Probably none” read a wide interval, 0.93 (0.80 to 1.09), as evidence of no effect. |
| Jupiter 1 | "min":3,"max":6.5,"ticks":[3,4,5,6] | "note":"The line for website A goes past 5 stars. Nobody can give that. Simple maths does this when there are very few votes.","min":3,"max":6.5,"ticks":[3,4,5,6] | The board shows an interval up to 6.4 on a scale that ends at 5. |
| Jupiter 4 | So the new oven is probably better. | So the data speak for the new oven. | An interval doesn’t give the probability of being better. |
| Jupiter 9 | … So a study with zero on both sides can’t say anything about the ratio. But it can say something about the difference: 0 of  | … So in the usual methods, a study with zero on both sides says nothing about the ratio, and the program leaves it out. It still tells you that the event is rare.  C | The Handbook warns against risk-difference methods for rare events; “can’t say anything” was too absolute. |
| Jupiter 9 | / Zero in both groups / It says nothing about the ratio / Report it anyway / | / Zero in both groups / In the usual methods, it says nothing about the ratio / Report it anyway / | As above. |
| Neptune 2 | So p is tiny: if they all agreed, luck would hardly ever do this. So they very probably disagree. | So p is tiny: if they all agreed, luck would hardly ever do this. That speaks strongly against “they all agree”. | A small p-value isn’t the probability of disagreement. |
| Neptune 3 | "name":"I²","unit":"%" | "note":"The limits are rough, and other books use other ones. The same I² can be harmless or serious: it depends on how big the differences are.","name":"I²","unit":"%" | The slider gave a verdict from I² alone. The warning was only in the text above. |
| Neptune 5 | - **What you give it:** nothing new. | - **Careful:** programs work out this line in slightly different ways. With few studies, two programs can give you different lines. So write down which program and method you used. - **What you give it:** nothing new. | k − 1, k − 2 and the normal distribution are all in use; RevMan changes the multiplier with the chosen interval method. |
| Neptune 6 | / The test between the groups has p below 0.05 / The groups probably differ / Ask if it makes sense / | / The test between the groups has p below 0.05 / “The groups are the same” doesn’t fit well with the data / Ask if it makes sense / | A p-value isn’t the probability of a difference. |
| Neptune 7 | "xn":"grams of cheese","yn":"stars" | "note":"A simple line: big bubbles count more. A real meta-regression also counts the differences that are left between studies.","xn":"grams of cheese","yn":"stars" | The board is a weighted line, not a mixed-effects model, and the learner wasn’t told. |
| Rimal 1 | ["All people",40,1000,10,400] | ["All people",100,1000,10,400] | The sliders allowed 50 people in a bus and 40 people in all. |
| Rimal 6 | "on":"stomach ache","off":"fine","show":["p"] | "on":"stomach ache","off":"fine","show":["fisher"] | The index is defined with Fisher’s test (Walsh 2014); the board used chi². |
| Rimal 6 | "on":"mosquito bites","off":"fine","show":["p"] | "on":"mosquito bites","off":"fine","show":["fisher"] | Same. |
| Rimal 6 | So Tony’s is safer? | So Tony’s is safer? | Same. |
| Rimal 6 | … Just **two**! (With Fisher’s test, which most papers use, even one is enough.) That’s the fragility index: how many people woul | … Just **one**! That’s the fragility index: how many people would have to change until the result is no longer significant. <!--g0 fisher-->  The rule is: you change peo | With Fisher’s test the answer is 1. The rule was missing. |
| Callisto 2 | Above 10, a positive test tells you a lot. Close to 1, it tells you nothing. | Above 10, a positive test tells you a lot. Below 0.1, a negative test tells you a lot. Close to 1, the test tells you nothing. | The ratio for a negative test was missing. |
| Io 7 | "xn":"at least this much better, points × 10" | "xn":"at least this much better, in tenths of a point" | “points × 10” was hard to read: 20 means 2 points, not 200. |

Two more places, outside the lessons: each planet page and the README now say that most trials and numbers are made up and aren’t medical advice.

## Map of all 138 lessons

“Boards” are the kinds of boards. “R” is the number of values recalculated in R. All lessons are also covered by the tests for structure, index and board data, and each one was played through in a browser.

| Planet | Lesson | Source | Boards | R | Phase A changes | Edits now |
|---|---|---|---|---|---|---|
| Earth | 1. From one study to many | `lessons/01-earth.md` | faces, dots, forest | 11 | 1 | – |
| Earth | 2. Types of study | `lessons/01-earth.md` | cards, sort, table | – | 2 | – |
| Earth | 3. Narrative, systematic, meta-analysis | `lessons/01-earth.md` | cards, sort, flow | – | – | – |
| Earth | 4. Other kinds of review | `lessons/01-earth.md` | cards, sort | – | 1 | – |
| Earth | 5. Levels of evidence | `lessons/01-earth.md` | flow, cards | – | 1 | – |
| Earth | 6. The whole journey, and when not to pool | `lessons/01-earth.md` | flow, sort, table | – | – | – |
| Mercury | 1. PICO | `lessons/02-mercury.md` | table, sort | – | – | – |
| Mercury | 2. Other frameworks | `lessons/02-mercury.md` | cards, sort | – | – | – |
| Mercury | 3. Outcomes and time points | `lessons/02-mercury.md` | plot, sort, table | 6 | 1 | – |
| Mercury | 4. Who gets in | `lessons/02-mercury.md` | sort, cards | – | – | – |
| Mercury | 5. Protocol and PROSPERO | `lessons/02-mercury.md` | cards, flow, table | – | 1 | – |
| Mercury | 6. What Cochrane is | `lessons/02-mercury.md` | cards | – | 1 | – |
| Titan | 1. PubMed and MEDLINE | `lessons/03-titan.md` | cards, bars | – | 5 | – |
| Titan | 2. Embase, Scopus, Web of Science | `lessons/03-titan.md` | venn, cards | – | – | – |
| Titan | 3. Cochrane Library and CENTRAL | `lessons/03-titan.md` | cards, sort | – | – | – |
| Titan | 4. Registries and grey literature | `lessons/03-titan.md` | faces, sort | – | – | – |
| Titan | 5. Keywords and synonyms | `lessons/03-titan.md` | cards, table, sort | – | 1 | – |
| Titan | 6. MeSH terms | `lessons/03-titan.md` | cards, flow, venn | – | 7 | – |
| Titan | 7. AND, OR, NOT | `lessons/03-titan.md` | venn, table | – | 2 | – |
| Titan | 8. Test and record your search | `lessons/03-titan.md` | cards, table | – | – | – |
| Titan | 9. Following citations | `lessons/03-titan.md` | net | – | – | – |
| Titan | 10. Getting the full texts | `lessons/03-titan.md` | cards, flow | – | – | – |
| Europa | 1. Duplicates | `lessons/04-europa.md` | cards, venn | – | – | – |
| Europa | 2. Titles and abstracts | `lessons/04-europa.md` | sort, cards | – | – | – |
| Europa | 3. Full text and reasons | `lessons/04-europa.md` | table, flow, bars | – | – | – |
| Europa | 4. Two reviewers and kappa | `lessons/04-europa.md` | table, calc, scale | 3 | 3 | 1 |
| Europa | 5. Reading a PRISMA diagram | `lessons/04-europa.md` | flow, table | 2 | 2 | – |
| Europa | 6. The extraction table | `lessons/04-europa.md` | table, cards | – | 1 | – |
| Europa | 7. Same people in two papers | `lessons/04-europa.md` | cards, table | – | – | – |
| Europa | 8. Missing numbers | `lessons/04-europa.md` | cards, plot | 3 | 1 | – |
| Europa | 9. Using AI safely | `lessons/04-europa.md` | cards, sort | – | – | – |
| Mars | 1. Types of data | `lessons/05-mars.md` | sort, cards | – | 1 | – |
| Mars | 2. Mean | `lessons/05-mars.md` | dots | 20 | – | – |
| Mars | 3. Median | `lessons/05-mars.md` | dots | 10 | 1 | – |
| Mars | 4. Range and IQR | `lessons/05-mars.md` | dots | 15 | 1 | – |
| Mars | 5. Standard deviation | `lessons/05-mars.md` | dots, bell, table | 20 | 4 | – |
| Mars | 6. Bell curve and z-score | `lessons/05-mars.md` | bell | 4 | 3 | 2 |
| Mars | 7. Skewed data | `lessons/05-mars.md` | histogram, dots | 5 | 3 | – |
| Mars | 8. Histogram and box plot | `lessons/05-mars.md` | histogram, dots | 21 | 3 | – |
| Saturn | 1. Probability | `lessons/06-saturn.md` | people | – | – | – |
| Saturn | 2. Sample, population, standard error | `lessons/06-saturn.md` | calc, dots, table | 12 | 1 | – |
| Saturn | 3. Confidence interval | `lessons/06-saturn.md` | scale, forest | – | 3 | 3 |
| Saturn | 4. p-value | `lessons/06-saturn.md` | bell, table | 6 | 10 | 1 |
| Saturn | 5. Statistical or clinical importance | `lessons/06-saturn.md` | scale, sort, forest | – | 3 | 7 |
| Saturn | 6. False alarms and power | `lessons/06-saturn.md` | cards, calc | 1 | 2 | – |
| Saturn | 7. Testing too many things | `lessons/06-saturn.md` | calc, cards | 3 | 3 | – |
| Saturn | 8. z, t and chi² tests | `lessons/06-saturn.md` | cards, people, sort | 1 | 2 | – |
| Saturn | 9. Correlation, cause, confounding | `lessons/06-saturn.md` | plot, cards | 2 | – | – |
| Saturn | 10. The regression line | `lessons/06-saturn.md` | plot, cards | 2 | – | – |
| Venus | 1. The 2×2 table | `lessons/07-venus.md` | table | – | – | – |
| Venus | 2. Risk ratio | `lessons/07-venus.md` | people | 3 | 1 | – |
| Venus | 3. Odds ratio | `lessons/07-venus.md` | people | 2 | 1 | – |
| Venus | 4. Odds ratio or risk ratio? | `lessons/07-venus.md` | people, cards | 2 | 1 | – |
| Venus | 5. Risk difference and NNT | `lessons/07-venus.md` | people, calc | 7 | 1 | – |
| Venus | 6. Incidence rate ratio | `lessons/07-venus.md` | calc | 3 | 3 | – |
| Venus | 7. Hazard ratio, Kaplan-Meier | `lessons/07-venus.md` | plot | 18 | 6 | 1 |
| Venus | 8. Mean difference | `lessons/07-venus.md` | dots, forest | 19 | – | – |
| Venus | 9. SMD: Cohen and Hedges | `lessons/07-venus.md` | table, bell, scale | – | 4 | – |
| Venus | 10. Ratio of means, change | `lessons/07-venus.md` | cards, table | – | 1 | – |
| Venus | 11. One group only | `lessons/07-venus.md` | bars | 1 | 1 | – |
| Venus | 12. Adjusted or unadjusted | `lessons/07-venus.md` | table, sort | – | 2 | – |
| Venus | 13. Why we use the log scale | `lessons/07-venus.md` | plot, forest | – | – | – |
| Pluto | 1. What bias is | `lessons/08-pluto.md` | plot, sort | – | – | – |
| Pluto | 2. Randomisation | `lessons/08-pluto.md` | cards, flow, table | – | 3 | – |
| Pluto | 3. Blinding | `lessons/08-pluto.md` | bars, cards | – | – | – |
| Pluto | 4. People who left | `lessons/08-pluto.md` | faces, people, table | – | 2 | – |
| Pluto | 5. Selective reporting | `lessons/08-pluto.md` | cards, flow, table | – | – | – |
| Pluto | 6. RoB 2 | `lessons/08-pluto.md` | flow, table | – | 4 | – |
| Pluto | 7. ROBINS-I and Newcastle-Ottawa | `lessons/08-pluto.md` | sort, cards | – | 4 | 1 |
| Pluto | 8. The other tools | `lessons/08-pluto.md` | sort | – | 2 | 4 |
| Pluto | 9. Reading traffic light plots | `lessons/08-pluto.md` | table, bars | – | – | – |
| Pluto | 10. Can you trust this study? | `lessons/08-pluto.md` | sort, forest | 26 | 2 | 1 |
| Jupiter | 1. The weighted average | `lessons/09-jupiter.md` | forest | 30 | – | 1 |
| Jupiter | 2. Inverse variance | `lessons/09-jupiter.md` | forest, sort, table | 6 | – | – |
| Jupiter | 3. Fixed or random effects | `lessons/09-jupiter.md` | cards, forest | 24 | 3 | – |
| Jupiter | 4. Forest plot: one row | `lessons/09-jupiter.md` | forest | – | – | 1 |
| Jupiter | 5. Forest plot: the diamond | `lessons/09-jupiter.md` | forest | 63 | – | – |
| Jupiter | 6. Mantel-Haenszel and Peto | `lessons/09-jupiter.md` | cards | – | – | – |
| Jupiter | 7. REML and DerSimonian-Laird | `lessons/09-jupiter.md` | dots, cards | 10 | 1 | – |
| Jupiter | 8. Hartung-Knapp | `lessons/09-jupiter.md` | forest | 10 | 2 | – |
| Jupiter | 9. Rare events and zeros | `lessons/09-jupiter.md` | people | 4 | 2 | 2 |
| Jupiter | 10. When you cannot pool | `lessons/09-jupiter.md` | sort, table | – | – | – |
| Neptune | 1. What heterogeneity is | `lessons/10-neptune.md` | forest, sort | 27 | 2 | – |
| Neptune | 2. Cochran’s Q | `lessons/10-neptune.md` | forest | 54 | 1 | 1 |
| Neptune | 3. I² | `lessons/10-neptune.md` | forest, scale | 34 | 6 | 1 |
| Neptune | 4. Tau² | `lessons/10-neptune.md` | dots | 10 | – | – |
| Neptune | 5. Prediction interval | `lessons/10-neptune.md` | forest | 28 | 2 | 1 |
| Neptune | 6. Subgroups | `lessons/10-neptune.md` | forest, cards | 26 | 1 | 1 |
| Neptune | 7. Meta-regression, bubble plot | `lessons/10-neptune.md` | plot | 6 | 4 | 1 |
| Neptune | 8. Leave-one-out and influence | `lessons/10-neptune.md` | forest | 83 | – | – |
| Neptune | 9. Baujat, L’Abbé, radial, GOSH | `lessons/10-neptune.md` | plot | – | – | – |
| Neptune | 10. Sensitivity analysis | `lessons/10-neptune.md` | cards, forest | – | 1 | – |
| Uranus | 1. Publication bias | `lessons/11-uranus.md` | faces, cards, people | – | – | – |
| Uranus | 2. Funnel plot | `lessons/11-uranus.md` | faces, funnel | 20 | 4 | – |
| Uranus | 3. Contour funnel plot | `lessons/11-uranus.md` | funnel | 10 | 8 | – |
| Uranus | 4. Egger, Begg, Peters, Harbord | `lessons/11-uranus.md` | funnel, table | 20 | 5 | – |
| Uranus | 5. Trim and fill | `lessons/11-uranus.md` | funnel | 16 | 5 | – |
| Uranus | 6. p-curve | `lessons/11-uranus.md` | bars | – | 3 | – |
| Uranus | 7. Selection models | `lessons/11-uranus.md` | flow, scale | 1 | 3 | – |
| Uranus | 8. Other lopsided funnels | `lessons/11-uranus.md` | funnel, sort | 5 | – | – |
| Uranus | 9. ROB-ME | `lessons/11-uranus.md` | table, flow | – | – | – |
| Rimal | 1. Crossover and cluster trials | `lessons/12-rimal.md` | flow, calc | 3 | – | 1 |
| Rimal | 2. Three or more groups | `lessons/12-rimal.md` | table, cards | – | 3 | – |
| Rimal | 3. Several results, one study | `lessons/12-rimal.md` | forest | 29 | – | – |
| Rimal | 4. Cumulative meta-analysis | `lessons/12-rimal.md` | forest | 6 | 2 | – |
| Rimal | 5. Trial sequential analysis | `lessons/12-rimal.md` | plot | 3 | 2 | – |
| Rimal | 6. Fragility index | `lessons/12-rimal.md` | people | 6 | 2 | 4 |
| Rimal | 7. Dose-response | `lessons/12-rimal.md` | plot | 9 | 2 | – |
| Rimal | 8. Individual patient data | `lessons/12-rimal.md` | table, sort | – | 1 | – |
| Callisto | 1. Sensitivity and specificity | `lessons/13-callisto.md` | cutoff, table | 5 | 3 | – |
| Callisto | 2. What a positive test means | `lessons/13-callisto.md` | calc | 6 | – | 1 |
| Callisto | 3. Moving the cut-off | `lessons/13-callisto.md` | cutoff, sort | 6 | 1 | – |
| Callisto | 4. Paired forest and ROC plot | `lessons/13-callisto.md` | cutoff, scale, plot | 3 | 3 | – |
| Callisto | 5. Prognostic factors | `lessons/13-callisto.md` | bars, sort | – | 1 | – |
| Callisto | 6. Prediction models | `lessons/13-callisto.md` | flow, plot | – | – | – |
| Ganymede | 1. Direct and indirect | `lessons/14-ganymede.md` | net | – | 1 | – |
| Ganymede | 2. Reading a network plot | `lessons/14-ganymede.md` | net | – | – | – |
| Ganymede | 3. Transitivity | `lessons/14-ganymede.md` | cards, table | – | – | – |
| Ganymede | 4. Inconsistency | `lessons/14-ganymede.md` | net, forest | 1 | 1 | – |
| Ganymede | 5. League table | `lessons/14-ganymede.md` | table | – | – | – |
| Ganymede | 6. Ranking treatments | `lessons/14-ganymede.md` | bars, forest | – | 1 | – |
| Ganymede | 7. CINeMA | `lessons/14-ganymede.md` | flow, table | – | 1 | – |
| Io | 1. Learning from new data | `lessons/15-io.md` | bayes, flow | 4 | 1 | – |
| Io | 2. Prior | `lessons/15-io.md` | bayes, cards | 2 | – | – |
| Io | 3. Likelihood | `lessons/15-io.md` | bayes, bars | 2 | – | – |
| Io | 4. Posterior | `lessons/15-io.md` | bayes | 9 | 2 | – |
| Io | 5. Credible or confidence interval | `lessons/15-io.md` | cards | – | 1 | – |
| Io | 6. Bayesian meta-analysis | `lessons/15-io.md` | forest | 10 | 1 | – |
| Io | 7. Reading Bayesian plots | `lessons/15-io.md` | bell, plot | 4 | 2 | 1 |
| Io | 8. How the computer finds it | `lessons/15-io.md` | plot | – | 1 | – |
| Ceres | 1. GRADE: going down | `lessons/16-ceres.md` | flow, sort, table | – | 1 | – |
| Ceres | 2. GRADE: going up | `lessons/16-ceres.md` | cards, sort | – | – | – |
| Ceres | 3. Do we have enough people? | `lessons/16-ceres.md` | forest, scale | 1 | 2 | – |
| Ceres | 4. Effects per 1,000 people | `lessons/16-ceres.md` | calc, table | 4 | 2 | – |
| Ceres | 5. Summary of findings | `lessons/16-ceres.md` | table | – | 1 | – |
| Ceres | 6. PRISMA 2020 | `lessons/16-ceres.md` | sort, cards | – | – | – |
| Ceres | 7. An honest conclusion | `lessons/16-ceres.md` | cards | – | – | – |
| Ceres | 8. Judging a meta-analysis | `lessons/16-ceres.md` | flow, sort | – | – | – |
