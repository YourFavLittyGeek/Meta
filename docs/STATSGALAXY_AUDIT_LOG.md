# Stats Galaxy: audit log

Review date: 2026-12-31. All 16 files and 138 lessons were read in full. 199 changes: 1 ADD, 63 CLARIFY, 128 CORRECT, 7 REPLACE. They touch 86 lessons. Planet names, lesson numbers, links and saved progress are unchanged.

**What this is, and what it isn’t.** This is Phase A of the revision: wrong or misleading statements and wrong numbers. The mathematical layer, the laboratories, adaptive questions and the new pathways (Phases B to D) are **not** done. So **no lesson is marked complete** under the acceptance criteria. A human expert must still review it.

## Where the specification did not fit

- Titan 5: the specification says that `child*` does not find `children`. That is wrong: `children` begins with `child`, so the star finds it. The example was kept. What a star really misses are words that change inside, like `woman` and `women`.
- Mars 5 and 7: the specification says that an SD bigger than the mean is no test for skewness. In general, that is right. But the lessons only say it for values that **can’t be below 0**, and there a symmetric distribution can’t have an SD above its mean. So it was kept with its condition, and we added that a smaller SD says nothing.
- Neptune 2: “Q has low power with few studies” was already there.
- Neptune 6: the test between the subgroups was already taught. Only its p-value was missing.
- Io 5 and Callisto 5: coverage, and prognostic against predictive, were already explained correctly.
- Ceres 8: the rule for “low” and “critically low” in AMSTAR 2 was already correct.

## Board and code problems found and fixed

- Three tables showed another “?” when you tapped the hidden answer (Europa 5 and 6, Pluto 6).
- The coin and rain boards used a bell without correction: 12 heads of 20 gave p = 0.37. Counting exactly gives 0.50.
- The waiter board on Venus 6 mixed months and years.
- The meta-regression line ignored the size of the bubbles, although the text says big ones pull more. Now it is weighted. It’s still simpler than a full mixed-effects model.
- “Trim and fill” was a drawing rule. Now it is the real method (L0), checked against metafor.
- The prediction interval used k − 2 degrees of freedom. The current Cochrane Handbook uses k − 1. Both are found in papers.
- The forest board now also shows the p-value for Q.
- The NNT board now says “needed to harm” when the treatment is worse.
- The “per 1,000” board could show more than 1,000 people. Now it says that this isn’t possible.
- The funnel board now says “plain average”, because it isn’t weighted.
- The board on Io 7 wrote a Bayesian chance as “p = …”. Now it says “chance”.

## Open scientific questions for an expert

1. Prediction interval: k − 1 (Cochrane Handbook) or k − 2 (many papers and programs)? And should it use Hartung-Knapp?
2. Trials with zero events in both groups: the lesson says they add nothing to the ratio. That is true for the common methods. Some experts disagree and use GLMMs or Bayesian models.
3. Trial sequential analysis: is the present warning strong enough? Experts disagree about its use in meta-analysis.
4. Rimal 6: should the board use Fisher’s exact test, the usual choice for the fragility index?
5. Pluto 7 and 8: should the main text switch to ROBINS-I V2 and QUADAS-3? The new tools are named, but their questions aren’t taught yet.
6. Mercury 5: PROSPERO’s rules on when you may register change. Please check them before publishing.
7. I² labels: the Cochrane bands overlap and are only a guide. Should the slider on Neptune 3 show labels at all?
8. Do the made-up medical examples look plausible to a clinician? They were checked for arithmetic, not by a doctor.

## All 138 lessons: status

“Numbers” counts the values that were worked out a second time in R (see the CSV). “KEEP” means: read, and no wrong statement found in Phase A. It does not mean complete.

| Lesson | Phase A | Numbers | Still open (Phases B to D) |
|---|---|---|---|
| Earth 1. From one study to many | CLARIFY (1) | 11 | Different precision worked through |
| Earth 2. Types of study | CORRECT (2) | – | Case-control, cross-sectional, ecological designs in depth |
| Earth 3. Narrative, systematic, meta-analysis | KEEP | – | Synthesis without meta-analysis (SWiM) |
| Earth 4. Other kinds of review | CLARIFY (1) | – | Rapid, living and realist reviews |
| Earth 5. Levels of evidence | CLARIFY (1) | – | Exercise: which design for which question |
| Earth 6. The whole journey, and when not to pool | KEEP | – | Estimands, compatibility of time points, SWiM |
| Mercury 1. PICO | KEEP | – | PICO builder |
| Mercury 2. Other frameworks | KEEP | – | SPICE and FINER |
| Mercury 3. Outcomes and time points | CORRECT (1) | – | Estimands, competing events, surrogates |
| Mercury 4. Who gets in | KEEP | – | Too broad and too narrow criteria |
| Mercury 5. Protocol and PROSPERO | CLARIFY (1) | – | Changes and deviations from the plan |
| Mercury 6. What Cochrane is | CLARIFY (1) | – | Role of the Handbook |
| Titan 1. PubMed and MEDLINE | CLARIFY, CORRECT (5) | – | PubMed Central |
| Titan 2. Embase, Scopus, Web of Science | KEEP | – | Coverage compared |
| Titan 3. Cochrane Library and CENTRAL | KEEP | – | Limits of a single source |
| Titan 4. Registries and grey literature | KEEP | – | Current registry names and regional registries |
| Titan 5. Keywords and synonyms | CLARIFY (1) | – | Wildcards per database |
| Titan 6. MeSH terms | CORRECT, REPLACE (7) | – | Subheadings, major topics, Emtree |
| Titan 7. AND, OR, NOT | CLARIFY, CORRECT (2) | – | Order of operators per database |
| Titan 8. Test and record your search | KEEP | – | PRESS, database against platform |
| Titan 9. Following citations | KEEP | – | Documentation of citation searching |
| Titan 10. Getting the full texts | KEEP | – | Interlibrary loan, status of each text |
| Europa 1. Duplicates | KEEP | – | Fuzzy matching and false merges |
| Europa 2. Titles and abstracts | KEEP | – | Calibration exercise |
| Europa 3. Full text and reasons | KEEP | – | Records, reports, studies exercise |
| Europa 4. Two reviewers and kappa | CLARIFY, CORRECT (3) | 3 | Alternatives to kappa |
| Europa 5. Reading a PRISMA diagram | CLARIFY, CORRECT (2) | 2 | Real PRISMA diagram |
| Europa 6. The extraction table | CORRECT (1) | – | Data dictionary and provenance |
| Europa 7. Same people in two papers | KEEP | – | Overlapping cohorts |
| Europa 8. Missing numbers | CLARIFY (1) | – | Kinds of missing in a table exercise |
| Europa 9. Using AI safely | KEEP | – | Logging of prompts and versions |
| Mars 1. Types of data | CORRECT (1) | – | Count, bounded and repeated data |
| Mars 2. Mean | KEEP | 20 | Weighted mean |
| Mars 3. Median | CORRECT (1) | 10 | Difference in medians |
| Mars 4. Range and IQR | CORRECT (1) | 15 | Quartile conventions |
| Mars 5. Standard deviation | CLARIFY, CORRECT (4) | 20 | Variance, n − 1, formulas |
| Mars 6. Bell curve and z-score | CLARIFY, CORRECT (3) | – | Tail areas, limits of the bell |
| Mars 7. Skewed data | CLARIFY, CORRECT (3) | 5 | Transformations |
| Mars 8. Histogram and box plot | CLARIFY, CORRECT (3) | 21 | Outlier rules, two hills on a board |
| Saturn 1. Probability | KEEP | – | Conditional probability, independence |
| Saturn 2. Sample, population, standard error | CLARIFY (1) | 12 | Sampling laboratory, central limit theorem |
| Saturn 3. Confidence interval | CORRECT (3) | – | Coverage laboratory |
| Saturn 4. p-value | CORRECT (10) | 6 | Null laboratory, one- and two-sided |
| Saturn 5. Statistical or clinical importance | CLARIFY, CORRECT (3) | – | Minimal important difference |
| Saturn 6. False alarms and power | CLARIFY (2) | 1 | Type II error, why not observed power |
| Saturn 7. Testing too many things | CLARIFY, CORRECT (3) | 3 | Holm, false discovery rate |
| Saturn 8. z, t and chi² tests | CLARIFY, CORRECT (2) | 1 | Fisher, ANOVA, paired and rank tests |
| Saturn 9. Correlation, cause, confounding | KEEP | 2 | DAGs, colliders, ecological fallacy |
| Saturn 10. The regression line | KEEP | 2 | Residuals and assumptions |
| Venus 1. The 2×2 table | KEEP | – | Orientation of the table |
| Venus 2. Risk ratio | CLARIFY (1) | 3 | Confidence interval by hand |
| Venus 3. Odds ratio | CLARIFY (1) | 2 | Non-collapsibility, logistic regression |
| Venus 4. Odds ratio or risk ratio? | CLARIFY (1) | 2 | Several baseline risks |
| Venus 5. Risk difference and NNT | CLARIFY (1) | 7 | Uncertainty of the NNT |
| Venus 6. Incidence rate ratio | CLARIFY, CORRECT (3) | 3 | Poisson assumptions |
| Venus 7. Hazard ratio, Kaplan-Meier | CORRECT (6) | – | Survival laboratory with censoring |
| Venus 8. Mean difference | KEEP | 19 | End value, change, adjusted difference |
| Venus 9. SMD: Cohen and Hedges | CORRECT (4) | – | Hedges’ correction in numbers |
| Venus 10. Ratio of means, change | CORRECT (1) | – | Log transformation |
| Venus 11. One group only | CORRECT (1) | 1 | Transformations for proportions |
| Venus 12. Adjusted or unadjusted | CLARIFY, CORRECT (2) | – | DAG exercise |
| Venus 13. Why we use the log scale | KEEP | – | Back-transformation exercise |
| Pluto 1. What bias is | KEEP | – | Selection, measurement and reporting bias compared |
| Pluto 2. Randomisation | CLARIFY, CORRECT (3) | – | Concealment exercise |
| Pluto 3. Blinding | KEEP | – | Objective and subjective outcomes |
| Pluto 4. People who left | CLARIFY, CORRECT (2) | – | Modified ITT, estimands, imputation |
| Pluto 5. Selective reporting | KEEP | – | Registry comparison exercise |
| Pluto 6. RoB 2 | CLARIFY, CORRECT (4) | – | Signalling questions |
| Pluto 7. ROBINS-I and Newcastle-Ottawa | CLARIFY, CORRECT (4) | – | Target trial, ROBINS-I domains |
| Pluto 8. The other tools | CLARIFY, CORRECT (2) | – | ROBINS-E, PROBAST+AI |
| Pluto 9. Reading traffic light plots | KEEP | – | Written reasons next to colours |
| Pluto 10. Can you trust this study? | CLARIFY (2) | 9 | Integrated case |
| Jupiter 1. The weighted average | KEEP | 18 | Weights derived |
| Jupiter 2. Inverse variance | KEEP | 6 | Scale of the effect |
| Jupiter 3. Fixed or random effects | CLARIFY, CORRECT (3) | 24 | Random-effects laboratory |
| Jupiter 4. Forest plot: one row | KEEP | – | Interval of a study against prediction interval |
| Jupiter 5. Forest plot: the diamond | KEEP | 27 | Prediction interval on the diamond |
| Jupiter 6. Mantel-Haenszel and Peto | KEEP | – | Limits of Peto in numbers |
| Jupiter 7. REML and DerSimonian-Laird | CLARIFY (1) | 10 | Uncertainty of tau² |
| Jupiter 8. Hartung-Knapp | CORRECT (2) | 10 | Modified Hartung-Knapp |
| Jupiter 9. Rare events and zeros | CLARIFY, CORRECT (2) | 4 | GLMM and double-zero studies |
| Jupiter 10. When you cannot pool | KEEP | – | SWiM exercise |
| Neptune 1. What heterogeneity is | CLARIFY, CORRECT (2) | 27 | Clinical and methodological kinds |
| Neptune 2. Cochran’s Q | CORRECT (1) | 18 | Power of Q |
| Neptune 3. I² | CLARIFY, CORRECT (6) | 18 | Heterogeneity laboratory, interval for I² |
| Neptune 4. Tau² | KEEP | 10 | Uncertainty of tau² |
| Neptune 5. Prediction interval | CLARIFY, CORRECT (2) | 28 | Uncertainty of the prediction interval |
| Neptune 6. Subgroups | CORRECT (1) | 10 | Credibility criteria (ICEMAN) |
| Neptune 7. Meta-regression, bubble plot | CLARIFY, CORRECT (4) | 6 | Ecological bias exercise |
| Neptune 8. Leave-one-out and influence | KEEP | 27 | More influence measures |
| Neptune 9. Baujat, L’Abbé, radial, GOSH | KEEP | – | Limits of each plot |
| Neptune 10. Sensitivity analysis | CLARIFY (1) | – | Planning exercise |
| Uranus 1. Publication bias | KEEP | – | Other ways evidence goes missing |
| Uranus 2. Funnel plot | CLARIFY, CORRECT (4) | 20 | Small-study laboratory |
| Uranus 3. Contour funnel plot | CLARIFY, CORRECT, REPLACE (8) | 10 | Real contour example |
| Uranus 4. Egger, Begg, Peters, Harbord | CORRECT (5) | 20 | When which test, in numbers |
| Uranus 5. Trim and fill | ADD, CORRECT (5) | 16 | Different estimators |
| Uranus 6. p-curve | CLARIFY, CORRECT (3) | – | Assumptions in depth |
| Uranus 7. Selection models | CORRECT (3) | 1 | Kinds of selection models |
| Uranus 8. Other lopsided funnels | KEEP | 5 | Effect size and its standard error |
| Uranus 9. ROB-ME | KEEP | – | ROB-ME questions |
| Rimal 1. Crossover and cluster trials | KEEP | 3 | Carryover, period effects |
| Rimal 2. Three or more groups | CORRECT (3) | – | Correlated comparisons |
| Rimal 3. Several results, one study | KEEP | 9 | Robust variance, multilevel models |
| Rimal 4. Cumulative meta-analysis | CLARIFY (2) | 6 | Repeated looks |
| Rimal 5. Trial sequential analysis | CLARIFY, CORRECT (2) | – | Alpha spending, controversy |
| Rimal 6. Fragility index | CLARIFY, CORRECT (2) | 5 | Fisher’s test on the board |
| Rimal 7. Dose-response | CORRECT (2) | – | Restricted cubic splines |
| Rimal 8. Individual patient data | CLARIFY (1) | – | One-stage and two-stage, governance |
| Callisto 1. Sensitivity and specificity | CORRECT (3) | 2 | Likelihood ratios |
| Callisto 2. What a positive test means | KEEP | 6 | Laboratory with prevalence, NPV |
| Callisto 3. Moving the cut-off | CLARIFY (1) | – | Youden index, consequences |
| Callisto 4. Paired forest and ROC plot | CORRECT (3) | – | Bivariate and HSROC in depth |
| Callisto 5. Prognostic factors | CORRECT (1) | – | Prognostic against predictive, competing risks |
| Callisto 6. Prediction models | KEEP | – | Needs its own pathway: validation, shrinkage, Brier, net benefit |
| Ganymede 1. Direct and indirect | CORRECT (1) | – | Variance of an indirect comparison |
| Ganymede 2. Reading a network plot | KEEP | – | Contribution of studies |
| Ganymede 3. Transitivity | KEEP | – | Violation worked through |
| Ganymede 4. Inconsistency | CORRECT (1) | 1 | Design-by-treatment interaction |
| Ganymede 5. League table | KEEP | – | Direction exercise |
| Ganymede 6. Ranking treatments | CORRECT (1) | – | Rank probabilities |
| Ganymede 7. CINeMA | CORRECT (1) | – | Contribution matrix |
| Io 1. Learning from new data | CORRECT (1) | – | Bayes’ theorem in numbers |
| Io 2. Prior | KEEP | – | Prior predictive checks, robust priors |
| Io 3. Likelihood | KEEP | – | Likelihood function without a bell |
| Io 4. Posterior | CLARIFY, CORRECT (2) | – | Separate laboratory for each part |
| Io 5. Credible or confidence interval | CORRECT (1) | – | Equal-tailed and highest-density |
| Io 6. Bayesian meta-analysis | CORRECT (1) | 10 | Prior for tau |
| Io 7. Reading Bayesian plots | CORRECT (2) | 1 | Clinically important benefit |
| Io 8. How the computer finds it | CLARIFY (1) | – | Trace plots, posterior predictive checks |
| Ceres 1. GRADE: going down | CLARIFY (1) | – | GRADE laboratory |
| Ceres 2. GRADE: going up | KEEP | – | Exceptions, ROBINS-I start |
| Ceres 3. Do we have enough people? | CLARIFY, CORRECT (2) | 1 | Thresholds, OIS calculation |
| Ceres 4. Effects per 1,000 people | CLARIFY (2) | 4 | Uncertainty of absolute effects |
| Ceres 5. Summary of findings | CLARIFY (1) | – | Footnotes |
| Ceres 6. PRISMA 2020 | KEEP | – | Abstract checklist |
| Ceres 7. An honest conclusion | KEEP | – | Case with harms |
| Ceres 8. Judging a meta-analysis | KEEP | – | AMSTAR 2 and ROBIS domains |

## Every change

### Earth 1. From one study to many

- **CLARIFY**
  - Before: If you had believed only the first study, thousands of people would take a drug that hardly helps.
  - After: If you had believed only the first study, you’d have promised far too much. (The trials here are made up.)
  - Why: The pooled interval (0.80 to 1.04) does not show that the drug hardly helps. It shows uncertainty.
  - Source: [Douglas G. Altman 1995](https://doi.org/10.1136/bmj.311.7003.485)

### Earth 2. Types of study

- **CORRECT**
  - Before: A coin makes the two groups similar.
  - After: A coin makes the two groups similar on average, also in things you never thought of. In a small test they can still differ by luck.
  - Why: Randomisation balances groups in expectation, not in each trial.
  - Source: [Jonathan A C Sterne 2019](https://doi.org/10.1136/bmj.l4898)
- **CORRECT**
  - Before: / Chance decides who gets what (randomised trial) / The groups are similar at the start / Can say more about cause /
  - After: / Chance decides who gets what (randomised trial) / The groups are similar at the start, apart from luck / Can say more about cause /
  - Why: As above.
  - Source: [Jonathan A C Sterne 2019](https://doi.org/10.1136/bmj.l4898)

### Earth 4. Other kinds of review

- **CLARIFY**
  - Before: And **the second** sits above other reviews, like an umbrella over them. That’s where the name comes from.
  - After: And **the second** sits above other reviews, like an umbrella over them. That’s where the name comes from.   **The last one** is a bit different: it isn’t a kind of review, but a kind of calculation. You use it inside a systematic review.
  - Why: A network meta-analysis is a statistical method, not a review type.

### Earth 5. Levels of evidence

- **CLARIFY**
  - Before: In science, this ladder is called the levels of evidence. It’s often drawn as a pyramid.
  - After: In science, this ladder is called the levels of evidence. It’s often drawn as a pyramid. But this ladder is for one question: “does it work?” For “how common is it?” or “how good is this test?”, other kinds of studies stand at the top.
  - Why: No universal hierarchy: the best design depends on the question.
  - Source: [Gordon Henry Guyatt 2008](https://doi.org/10.1136/bmj.39489.470347.AD)

### Mercury 3. Outcomes and time points

- **CORRECT**
  - Before: If you look at 20 things, something always looks good by luck.
  - After: If you look at 20 things and nothing really works, the chance is about 64% that at least one looks good by luck.
  - Why: “Always” is wrong: 1 − 0.95^20 = 0.64 for independent tests at 5%.

### Mercury 5. Protocol and PROSPERO

- **CLARIFY**
  - Before: For health reviews, the fridge is called PROSPERO. It’s a free website where you register the plan of your systematic review.
  - After: For health reviews, the fridge is called PROSPERO. It’s a free website where you register the plan of your systematic review. It doesn’t take every kind of review. For the others, there’s OSF (Open Science Framework).
  - Why: PROSPERO has eligibility rules; OSF is a common alternative.

### Mercury 6. What Cochrane is

- **CLARIFY**
  - Before: - **The name:** it’s named after a doctor.
  - After: - **Good, but not magic:** a Cochrane review can be old, or its studies can be weak. You still read how sure they are. - **The name:** it’s named after a doctor.
  - Why: A strict method doesn’t make every review correct.
  - Source: [Beverley Shea 2017](https://doi.org/10.1136/bmj.j4008)

### Titan 1. PubMed and MEDLINE

- **CORRECT**
  - Before: But a hotel that opened last week has no label yet.
  - After: But some hotels have no label. A few are brand new, and some never get one.
  - Why: MEDLINE indexing is now automated and usually done about a day after receipt. The lasting reason is that some PubMed records never get MeSH.
  - Source: [National Library of Medicine 2024](https://www.nlm.nih.gov/bsd/indexfaq.html)
- **CORRECT**
  - Before: That’s why you search with labels **and** with your own words. New things have no labels yet.
  - After: That’s why you search with labels **and** with your own words. Papers that aren’t in MEDLINE have no labels at all.
  - Why: As above.
  - Source: [National Library of Medicine 2024](https://www.nlm.nih.gov/bsd/indexfaq.html)
- **CORRECT**
  - Before: / You search only with labels / You miss the newest papers / Add your own words /
  - After: / You search only with labels / You miss papers without labels / Add your own words /
  - Why: As above.
  - Source: [National Library of Medicine 2024](https://www.nlm.nih.gov/bsd/indexfaq.html)
- **CORRECT**
  - Before: - [x] New papers don’t have labels yet — Right.
  - After: - [x] Some papers in PubMed have no labels — Right. Some are very new, and some never get any.
  - Why: As above.
  - Source: [National Library of Medicine 2024](https://www.nlm.nih.gov/bsd/indexfaq.html)
- **CLARIFY**
  - Before: but also new books that nobody has labelled yet.
  - After: but also books without labels: very new ones, and some that never get a label.
  - Why: As above.
  - Source: [National Library of Medicine 2024](https://www.nlm.nih.gov/bsd/indexfaq.html)

### Titan 5. Keywords and synonyms

- **CLARIFY**
  - Before: The star is called truncation (you cut the word, and every ending is fine). And **quotation marks** keep words together.
  - After: The star is called truncation (you cut the word, and every ending is fine). And **quotation marks** keep words together.   Careful: every database has its own rules. In PubMed, you need at least four letters before the star, and the star switches off PubMed’s own help with synonyms.
  - Why: `child*` DOES find children, so the example is right and was kept (see the note on the specification). Added the database rules that really matter.
  - Source: [National Library of Medicine](https://pubmed.ncbi.nlm.nih.gov/help/)

### Titan 6. MeSH terms

- **CORRECT**
  - Before: / The paper is brand new / It has no label yet / Add your own words with OR /
  - After: / The paper isn’t in MEDLINE / It may never get a label / Add your own words with OR /
  - Why: Indexing is automated since 2022; the lasting gap is non-MEDLINE records.
  - Source: [National Library of Medicine 2024](https://www.nlm.nih.gov/bsd/indexfaq.html)
- **CORRECT**
  - Before: The label alone misses the new ones.
  - After: The label alone misses papers without labels.
  - Why: As above.
  - Source: [National Library of Medicine 2024](https://www.nlm.nih.gov/bsd/indexfaq.html)
- **CORRECT**
  - Before: Real people and software put the labels on.
  - After: Today a computer program puts on most of the labels, and people check some of them.
  - Why: Current NLM practice.
  - Source: [National Library of Medicine 2024](https://www.nlm.nih.gov/bsd/indexfaq.html)
- **REPLACE**
  - Before: **A paper came out yesterday. Can a MeSH search find it?**
  - After: **A paper is in PubMed, but not in MEDLINE. Can a MeSH search find it?**
  - Why: The old question taught a delay that has mostly gone.
  - Source: [National Library of Medicine 2024](https://www.nlm.nih.gov/bsd/indexfaq.html)
- **REPLACE**
  - Before: - [x] Probably not yet, it has no label — Right.
  - After: - [x] No, it has no label — Right. Only your own words can find it.
  - Why: As above.
  - Source: [National Library of Medicine 2024](https://www.nlm.nih.gov/bsd/indexfaq.html)
- **REPLACE**
  - Before: - [ ] Yes, always — The label comes later.
  - After: - [ ] Yes, always — Only papers in MEDLINE get MeSH labels.
  - Why: As above.
  - Source: [National Library of Medicine 2024](https://www.nlm.nih.gov/bsd/indexfaq.html)
- **REPLACE**
  - Before: - [ ] Only MeSH — You’d miss new papers.
  - After: - [ ] Only MeSH — You’d miss papers without labels.
  - Why: As above.
  - Source: [National Library of Medicine 2024](https://www.nlm.nih.gov/bsd/indexfaq.html)

### Titan 7. AND, OR, NOT

- **CORRECT**
  - Before: One nice hotel wrote: “Not only for families!” The word family is in the text, so it’s **gone**.
  - After: One nice hotel wrote: “Not only for family holidays!” The word family is in the text, so it’s **gone**.
  - Why: The old text said “families”, which NOT family would not remove.
- **CLARIFY**
  - Before: First what’s in the brackets, then the rest.
  - After: First what’s in the brackets, then the rest. Without brackets, PubMed simply reads from left to right.
  - Why: Operator order matters and differs between databases.
  - Source: [National Library of Medicine](https://pubmed.ncbi.nlm.nih.gov/help/)

### Europa 4. Two reviewers and kappa

- **CORRECT**
  - Before: So a high percentage can fool you. Kappa takes the luck out.
  - After: So a high percentage can fool you. But a low kappa can fool you, too! When nearly everything gets the same answer, kappa is low even if you both work well. So look at both numbers.
  - Why: Prevalence paradox: low kappa with high agreement does not by itself mean unclear rules.
  - Source: [Alvan R. Feinstein 1990](https://doi.org/10.1016/0895-4356(90)90158-L)
- **CORRECT**
  - Before: / About 0 / No better than luck / Your rules are unclear, talk and rewrite them /
  - After: / About 0 / No better than luck / Rules may be unclear, or nearly everything got the same answer: look which /
  - Why: As above.
  - Source: [Alvan R. Feinstein 1990](https://doi.org/10.1016/0895-4356(90)90158-L)
- **CLARIFY**
  - Before: - **What you give it:** the yes and no answers of both people for the same papers.
  - After: - **These limits** are a habit, not a law. Other books use other ones. - **What you give it:** the yes and no answers of both people for the same papers.
  - Why: Landis and Koch called their limits arbitrary.
  - Source: [John Richard Landis 1977](https://doi.org/10.2307/2529310)

### Europa 5. Reading a PRISMA diagram

- **CORRECT**
  - Before: ["Read in detail","?"]]
  - After: ["Read in detail","50"]]
  - Why: Board bug: tapping the ? showed another ? instead of the answer.
- **CLARIFY**
  - Before: It all adds up. Try this with the next paper you read.
  - After: It all adds up. (Here every study has just one paper. In real life, one study can have several, so PRISMA counts studies and reports separately.) Try this with the next paper you read.
  - Why: PRISMA 2020 separates records, reports and studies.
  - Source: [Matthew James Page 2021](https://doi.org/10.1136/bmj.n71)

### Europa 6. The extraction table

- **CORRECT**
  - Before: ["Luigi’s","8 €","?","3.9"]]
  - After: ["Luigi’s","8 €","not reported","3.9"]]
  - Why: Board bug: tapping the ? showed another ?.

### Europa 8. Missing numbers

- **CLARIFY**
  - Before: - **Careful:** an estimate isn’t a reported number.
  - After: - **Not the same thing:** “not measured”, “measured but not reported” and “we couldn’t get it” are three different gaps. Write down which one it is. - **Careful:** an estimate isn’t a reported number.
  - Why: These gaps have different consequences for bias.
  - Source: [Matthew James Page 2023](https://doi.org/10.1136/bmj-2023-076754)

### Mars 1. Types of data

- **CORRECT**
  - Before: **Blood group (A, B, AB, 0) is what?**
  - After: **Blood group (A, B, AB, O) is what?**
  - Why: Typo: the group is O, not zero, in English.

### Mars 3. Median

- **CORRECT**
  - Before: If they had written the mean, maybe 9 days, you’d plan too many beds for a normal patient.
  - After: The mean is maybe 9 days, and one normal patient doesn’t stay that long.  But the mean isn’t useless here! If you plan the beds for the whole ward, you need it: all days together are the mean times the number of patients.
  - Why: The old text said the median is right for planning beds. For totals, the mean is the right number.

### Mars 4. Range and IQR

- **CORRECT**
  - Before: So your patient of 35 isn’t really in this study.
  - After: So people as young as your patient of 35 are probably rare in this study. Look at the range to be sure.
  - Why: An IQR says nothing about whether a 35-year-old was included.

### Mars 5. Standard deviation

- **CORRECT**
  - Before: So most patients on the drug had pain **between about 1.5 and 4.5**.
  - After: If the values look like a bell (next lesson), about two of three patients on the drug had pain **between 1.5 and 4.5**. If they don’t, that can be quite wrong.
  - Why: Mean ± 1 SD holds about 68% only for a normal distribution.
  - Source: [Douglas G. Altman 2005](https://doi.org/10.1136/bmj.331.7521.903)
- **CLARIFY**
  - Before: / SD bigger than the mean, and values can’t be below 0 / The data are lopsided / Look at the median /
  - After: / SD bigger than the mean, and values can’t be below 0 / The data are lopsided. (A smaller SD doesn’t prove the opposite) / Look at the median and a picture /
  - Why: Kept: for values that can’t be negative this is mathematically true (see the note on the specification). Added that the reverse isn’t.
- **CLARIFY**
  - Before: So: the usual distance.
  - After: So: the usual distance. - **Not exactly the average distance:** far away people count extra, because the distances are squared first.
  - Why: SD is the root of the mean squared deviation, not the mean absolute deviation.
  - Source: [Douglas G. Altman 2005](https://doi.org/10.1136/bmj.331.7521.903)
- **CORRECT**
  - Before: - **The formula:** you never need it. The program does it.
  - After: - **The formula:** the program does it for you.
  - Why: “You never need it” discourages learners who want the depth.

### Mars 6. Bell curve and z-score

- **CORRECT**
  - Before: Below −2.5 is called osteoporosis (weak bones).
  - After: −2.5 or lower is called osteoporosis (weak bones).
  - Why: The WHO definition includes −2.5 itself.
- **CLARIFY**
  - Before: / z beyond 2 or −2 / Unusual, about 5 in 100 people / Look closer /
  - After: / z beyond 2 or −2 / Unusual: about 5 in 100 people, if it’s a bell / Look closer /
  - Why: The percentage needs a normal distribution.
- **CLARIFY**
  - Before: **About how many people are within 2 SDs of the mean?**
  - After: **The data look like a bell. About how many people are within 2 SDs of the mean?**
  - Why: As above.

### Mars 7. Skewed data

- **CORRECT**
  - Before: When they meet, the data are balanced. When they’re far apart, the data are skewed. That’s an easy test you can do in your head.
  - After: When they’re far apart, the data are probably skewed. When they meet, that’s a good sign, but no proof. So always look at the picture, too.
  - Why: Mean = median does not prove symmetry.
- **CORRECT**
  - Before: / Mean and median are close / Balanced / Use mean and SD /
  - After: / Mean and median are close / Often balanced / Look at the picture, then use mean and SD /
  - Why: As above.
- **CLARIFY**
  - Before: / SD bigger than the mean, and no value can be below 0 / Almost surely skewed / Don’t trust mean and SD alone /
  - After: / SD bigger than the mean, and no value can be below 0 / Skewed / Don’t trust mean and SD alone / / SD smaller than the mean / This tells you nothing about the shape / Look at a picture /
  - Why: One-way rule made explicit.

### Mars 8. Histogram and box plot

- **CORRECT**
  - Before: **The boxes** overlap a bit, so not everybody gained.
  - After: **The boxes** don’t overlap, but the whiskers do. So the groups differ, but some people on the drug still had more pain than some on placebo.
  - Why: Wrong: the boxes are 3 to 5 and 6 to 8, so they do not overlap.
- **CORRECT**
  - Before: / Two boxes hardly overlap / The groups are really different / Expect a clear result /
  - After: / Two boxes hardly overlap / The people in the two groups look different / Check how many people there are before you believe it /
  - Why: Box overlap ignores sample size, so it is no test.
- **CLARIFY**
  - Before: - **When to use it:** histogram for one group, box plots to compare groups.
  - After: - **What a box plot hides:** two hills. If half of the guests pay 10 and half pay 50, the box looks normal. Only the histogram shows it. - **When to use it:** histogram for one group, box plots to compare groups.
  - Why: Box plots hide bimodal data.

### Saturn 2. Sample, population, standard error

- **CLARIFY**
  - Before: / Small standard error / Your average is close to the truth / Can trust it more /
  - After: / Small standard error / Luck alone won’t move your average much / Can trust it more, if you asked the right people /
  - Why: SE measures sampling error, not bias.
  - Source: [Douglas G. Altman 2005](https://doi.org/10.1136/bmj.331.7521.903)

### Saturn 3. Confidence interval

- **CORRECT**
  - Before: - **What it tells you:** the confidence interval shows the values that fit your data. The true one is probably in there.
  - After: - **What it tells you:** the confidence interval shows the values that fit well with your data.
  - Why: “The true one is probably in there” is the classic misreading of one computed interval.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)
- **CORRECT**
  - Before: It’s a habit, not a law.
  - After: It’s a habit, not a law. - **Careful:** the 95% belongs to the method, not to this one interval. So don’t say “the truth is in here with 95%”. And no interval knows about bias.
  - Why: Coverage is a property of the procedure.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)
- **CORRECT**
  - Before: **Drug C** surely helps, but so little that nobody would feel it.
  - After: **Drug C** very probably helps, but so little that nobody would feel it.
  - Why: An interval without 0 is not certainty.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)

### Saturn 4. p-value

- **CORRECT**
  - Before: "m":10,"sd":2.236}],"min":0,"max":20,"unit":"heads","line":12,"d":0,"step":1,"tail":"two","read":"p"
  - After: "m":10,"sd":2.236}],"min":0,"max":20,"unit":"heads","line":12,"d":0,"step":1,"tail":"two","read":"p","count":[20,0.5]
  - Why: Board showed p = 0.37 for 12 of 20 heads (a rough bell without correction). Counting exactly gives 0.50.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)
- **CORRECT**
  - Before: "m":3,"sd":1.4}],"min":-1,"max":12,"unit":"rainy days","line":4,"d":0,"step":1,"tail":"right","read":"p"
  - After: "m":3,"sd":1.54}],"min":-1,"max":12,"unit":"rainy days","line":4,"d":0,"step":1,"tail":"right","read":"p","count":[14,0.2142857]
  - Why: 3 of 14 days gives an SD of 1.54, and exact counting gives p = 0.35 for 4 days (board showed 0.24).
- **CORRECT**
  - Before: **This number** is the p-value. p stands for probability: how often would luck alone do this, if nothing special was going on?
  - After: **This number** is the p-value. p stands for probability. It answers: **if** the coin is fair, how often would you get a result at least as strange as this one?   So it starts with “if the coin is fair”. That’s why it can never tell you how likely it is that the coin is fair.
  - Why: Formal conditional definition (null and model assumed true, at least as extreme).
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)
- **CORRECT**
  - Before: - **What it tells you:** the p-value says how surprising your result is, if there’s really no difference.
  - After: - **What it tells you:** if there’s really no difference, and the study was done as planned, how often would you get a result at least this extreme?
  - Why: As above.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)
- **CORRECT**
  - Before: / Small, below 0.05 / Luck alone would rarely do this / Say there’s probably a difference /
  - After: / Small, below 0.05 / The data don’t fit well with “no difference” / Look how big the difference is /
  - Why: p < 0.05 is not the probability of a difference.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)
- **CORRECT**
  - Before: / Large, above 0.05 / Luck could easily do this / Say: we can’t show a difference /
  - After: / Large, above 0.05 / The data fit with “no difference”, but maybe with others, too / Say: we can’t show a difference /
  - Why: As above.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)
- **CORRECT**
  - Before: - **What it does NOT tell you:** how big the effect is, or how likely you are to be right.
  - After: - **What it does NOT tell you:** how big the effect is, how likely it is that it was “just luck”, how likely you are to be right, or if a new study would find it again.
  - Why: Standard list of misreadings.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)
- **CORRECT**
  - Before: ["A, 5,000 people","0.1 points less","0.001"],["B, 30 people","2.5 points less","0.09"]
  - After: ["A, 20,000 people","0.1 points less","<0.001"],["B, 30 people","1.6 points less","0.09"]
  - Why: Old numbers needed implausible SDs (1.1 and 3.9 on a 0 to 10 scale). The new ones fit an SD of 2 and 2.5.
- **CORRECT**
  - Before: - [x] Luck alone would give a result like this in about 3 of 100 studies — Right.
  - After: - [x] If there was no difference, about 3 of 100 such studies would give a result at least this extreme — Right.
  - Why: Condition and “at least as extreme” were missing.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)
- **CORRECT**
  - Before: Look at **the orange part**: that’s how often luck gives you something this strange, or stranger.
  - After: Look at **the orange part**: that’s how often a fair coin gives you something this strange, or stranger.
  - Why: Condition named.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)

### Saturn 5. Statistical or clinical importance

- **CORRECT**
  - Before: ### Example 1: Two minutes faster
  - After: ### Example 1: One minute faster
  - Why: The title said two minutes, the example says one.
- **CORRECT**
  - Before: “significant” only means that luck is a bad explanation. It doesn’t mean important.
  - After: “significant” only means that the data don’t fit well with “no difference”. It doesn’t mean important.
  - Why: p is not the probability of chance.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)
- **CLARIFY**
  - Before: For many kinds of pain, people feel a change from about 1 point.
  - After: Say that people in this study feel a change from about 1 point. (In real life it depends on the illness and on how you ask, so look it up.)
  - Why: A single universal pain threshold does not exist.

### Saturn 6. False alarms and power

- **CLARIFY**
  - Before: / Power 80% or more / The study could see it, if it was there / Take a “no” seriously /
  - After: / Power 80% or more / It would probably see an effect of the planned size / Take a “no” more seriously, and look at the interval /
  - Why: Power refers to one assumed effect size.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)
- **CLARIFY**
  - Before: / Low power, but a big effect found / Could be luck / Wait for a bigger study /
  - After: / Low power, but a big effect found / Often too big to be true / Wait for a bigger study /
  - Why: Significant effects from low-power studies are exaggerated on average.

### Saturn 7. Testing too many things

- **CLARIFY**
  - Before: But every test has a chance of 5 in 100 to be a false alarm.
  - After: But if nothing is going on, every test still has a chance of 5 in 100 to be a false alarm.
  - Why: Alpha is conditional on the null.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)
- **CLARIFY**
  - Before: About 64%! So the tuna is probably just luck.
  - After: About 64%! So don’t believe the tuna yet. (The board assumes that the tests have nothing to do with each other.)
  - Why: 64% is not the probability that this finding is chance; independence stated.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)
- **CORRECT**
  - Before: They looked at 30 small groups. One had to look good.
  - After: They looked at 30 small groups. Even if nothing works anywhere, the chance that one looks good is about 79%.
  - Why: “Had to” is wrong: 1 − 0.95^30 = 0.79.

### Saturn 8. z, t and chi² tests

- **CORRECT**
  - Before: - **What they tell you:** every test asks the same thing. Could luck alone make this difference?
  - After: - **What they tell you:** every test asks the same thing. If there was no difference, how strange would this result be?
  - Why: Same correction as in the p-value lesson.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)
- **CLARIFY**
  - Before: - **The names:** z and t are only letters.
  - After: - **They all expect something:** mostly that people don’t influence each other, and for the t-test that the averages behave like a bell. With few people and very skewed data, that can fail. - **The names:** z and t are only letters.
  - Why: Assumptions were missing.

### Venus 2. Risk ratio

- **CLARIFY**
  - Before: - **What you give it:** events and total for both groups. - **When to use it:** for yes or no outcomes in trials and cohorts.
  - After: - **What you give it:** events and total for both groups. - **Always with a time:** “half the risk within one year”. Without the time, a risk means little. - **When to use it:** for yes or no outcomes in trials and cohorts.
  - Why: A cumulative risk needs a time horizon.

### Venus 3. Odds ratio

- **CLARIFY**
  - Before: / The event is rare, under about 10% / OR and RR are nearly the same / Can read it like a RR /
  - After: / The event is rare in both groups, under about 10% / OR and RR are nearly the same, if the effect isn’t huge / Can read it like a RR /
  - Why: Conditions of the approximation.

### Venus 4. Odds ratio or risk ratio?

- **CLARIFY**
  - Before: - **Never mix** ORs and RRs in one forest plot, unless you’ve converted them.
  - After: - **Never mix** ORs and RRs in one forest plot, unless you’ve converted them. For that, you need the risk in the comparison group.
  - Why: The conversion depends on baseline risk.

### Venus 5. Risk difference and NNT

- **CLARIFY**
  - Before: Our heart drug: 5% instead of 10%. The difference is 5 in 100, so the NNT is 20. Twenty people take it, one heart attack is prevented.
  - After: Our heart drug: 5% instead of 10% within 5 years. The difference is 5 in 100, so the NNT is 20. Twenty people take it for 5 years, and on average one heart attack is prevented.
  - Why: NNT without a time horizon is not interpretable.

### Venus 6. Incidence rate ratio

- **CORRECT**
  - Before: [["Plates broken",0,40,1,10],["Months worked, all waiters together",10,400,10,100]]
  - After: [["Plates broken",0,40,1,10],["Years worked",1,40,1,10]]
  - Why: Unit error: the slider was in months, the answer in person-years.
- **CORRECT**
  - Before: (For the board, read “person-years” as time that all people spent together.)
  - After: A person-year is one person for one year. Tom: 10 plates in 10 years, so 1 each year. Lea: 5 plates in 1 year, so 5 each year. Tom is the careful one!
  - Why: The sentence excused the unit error. The example is now worked to the end.
- **CLARIFY**
  - Before: - **What you give it:** the number of events and the person-time, for both groups.
  - After: - **What you give it:** the number of events and the person-time, for both groups. - **Careful:** if a few people have most of the events (one person falls 20 times), simple methods look too sure. The program can correct for that.
  - Why: Overdispersion with recurrent events.

### Venus 7. Hazard ratio, Kaplan-Meier

- **CORRECT**
  - Before: It says: at any moment, how much more likely is it to happen in one group?
  - After: It says: among those who are still free of it, how fast does it happen in one group compared with the other? This speed is called the hazard.
  - Why: HR compares hazards in the risk set, not probabilities.
  - Source: [Miguel Ángel Hernán 2009](https://doi.org/10.1097/EDE.0b013e3181c1ea43)
- **CORRECT**
  - Before: / HR = 0.7 / At any time, 30% less likely / Good, if the event is bad /
  - After: / HR = 0.7 / The hazard is 30% lower / Good, if the event is bad /
  - Why: 30% lower hazard is not 30% lower risk.
  - Source: [Miguel Ángel Hernán 2009](https://doi.org/10.1097/EDE.0b013e3181c1ea43)
- **CORRECT**
  - Before: / HR = 1.5 / At any time, 50% more likely / Bad, if the event is bad /
  - After: / HR = 1.5 / The hazard is 50% higher / Bad, if the event is bad /
  - Why: As above.
  - Source: [Miguel Ángel Hernán 2009](https://doi.org/10.1097/EDE.0b013e3181c1ea43)
- **CORRECT**
  - Before: - **Careful:** HR 0.5 doesn’t mean living twice as long.
  - After: - **Careful:** HR 0.5 doesn’t mean living twice as long, and it doesn’t mean half as many deaths in the end. Read the curves for that. - **What it expects:** that the ratio stays about the same all the time (proportional hazards), and that people don’t leave because they’re about to have the event.
  - Why: Risk versus hazard, proportional hazards and non-informative censoring were missing.
  - Source: [Miguel Ángel Hernán 2009](https://doi.org/10.1097/EDE.0b013e3181c1ea43)
- **CORRECT**
  - Before: - [x] At any time, the risk of dying is 40% lower — Right.
  - After: - [x] The hazard of dying is 40% lower: among those still alive, deaths come more slowly — Right.
  - Why: Hazard, not risk.
  - Source: [Miguel Ángel Hernán 2009](https://doi.org/10.1097/EDE.0b013e3181c1ea43)
- **CORRECT**
  - Before: - [ ] 60% of the patients die — It compares, it doesn’t count.
  - After: - [ ] 40% fewer patients die in the end — Not the same. For that, compare the curves at one point in time. - [ ] 60% of the patients die — It compares, it doesn’t count.
  - Why: New distractor for the most common misreading.
  - Source: [Miguel Ángel Hernán 2009](https://doi.org/10.1097/EDE.0b013e3181c1ea43)

### Venus 9. SMD: Cohen and Hedges

- **CORRECT**
  - Before: / About 0.5 / Medium / You can see it /
  - After: / About 0.5 / Medium / Check with a real scale if patients feel it /
  - Why: Cohen’s labels are not clinical thresholds.
- **CORRECT**
  - Before: / About 0.2 / Small / Most people won’t notice /
  - After: / About 0.2 / Small / Can still matter, for example for deaths or cheap treatments /
  - Why: As above.
- **CORRECT**
  - Before: / 0.8 or more / Large / Hard to miss /
  - After: / 0.8 or more / Large / Check if it’s too good to be true /
  - Why: As above.
- **CORRECT**
  - Before: [[0.35,"small","Real perhaps, but patients may not feel it."],[0.65,"medium","Many patients would notice."],[1.4,"large","Hard to miss. Check if it’s too good to be true."]]
  - After: [[0.35,"small","The two hills overlap a lot. Can still matter."],[0.65,"medium","The hills overlap less. Do patients feel it? The SMD can’t tell."],[1.4,"large","The hills are far apart. Check if it’s too good to be true."]]
  - Why: The board claimed what patients notice; an SMD cannot say that.

### Venus 10. Ratio of means, change

- **CORRECT**
  - Before: It works for any scale, as long as nothing is below zero.
  - After: It works for things with a real zero, like grams, minutes or euros. Not for degrees Celsius: 20 °C isn’t twice as warm as 10 °C.
  - Why: Ratios need a true zero, not only positive numbers.
  - Source: [Jan O. Friedrich 2008](https://doi.org/10.1186/1471-2288-8-32)

### Venus 11. One group only

- **CORRECT**
  - Before: Why not just add them up? A program does it better, because it knows that **100 guests** tell you more than 20.
  - After: Why not just add them up, 146 of 170? Then you act as if all guests came on one single day. A program also asks if **the days** are really different, and gives an honest range.
  - Why: Wrong reason: adding up already gives 100 guests more weight than 20. The real issue is between-study variation.
  - Source: [Guido Schwarzer 2019](https://doi.org/10.1002/jrsm.1348)

### Venus 12. Adjusted or unadjusted

- **CORRECT**
  - Before: / An observational study / The groups differ / Take the adjusted result /
  - After: / An observational study / The groups differ / Usually take the adjusted result, if they adjusted for the right things /
  - Why: Adjusting for mediators or colliders adds bias.
- **CLARIFY**
  - Before: - **Which one to take:** decide it in the plan.
  - After: - **Not more is better:** never adjust for something that the treatment itself changed. If a drug works by lowering blood pressure, and you adjust for blood pressure, you hide the effect. - **Which one to take:** decide it in the plan.
  - Why: Overadjustment was missing.

### Pluto 2. Randomisation

- **CORRECT**
  - Before: - **What it tells you:** good randomisation makes both groups similar at the start, also in things nobody thought of.
  - After: - **What it tells you:** good randomisation gives both groups a fair start, also in things nobody thought of. Only luck can make them different.
  - Why: Balance in expectation, not guaranteed.
  - Source: [Jonathan A C Sterne 2019](https://doi.org/10.1136/bmj.l4898)
- **CORRECT**
  - Before: / The groups differ a lot at the start / Something may have gone wrong / Look closer /
  - After: / The groups differ at the start / Can be pure luck, above all in small trials / Look how it was done, and how big and how many the differences are /
  - Why: Chance imbalance is not failed randomisation.
  - Source: [Jonathan A C Sterne 2019](https://doi.org/10.1136/bmj.l4898)
- **CLARIFY**
  - Before: With a fair coin and many patients, that hardly ever happens.
  - After: With a fair coin and hundreds of patients, that hardly ever happens. With 20 patients, it can. So it’s a reason to look, not proof that somebody cheated.
  - Why: As above.
  - Source: [Jonathan A C Sterne 2019](https://doi.org/10.1136/bmj.l4898)

### Pluto 4. People who left

- **CORRECT**
  - Before: Counting everybody in the group where they started has a name: intention to treat. You count what you intended, not what people did.
  - After: Counting everybody in the group where they started has a name: intention to treat. You count what you intended, not what people did.  But it doesn’t bring back lost numbers! If nobody knows how the nine did, you must guess, and you should try more than one guess.
  - Why: ITT does not solve missing outcome data.
  - Source: [Jonathan A C Sterne 2019](https://doi.org/10.1136/bmj.l4898)
- **CLARIFY**
  - Before: / Few left, same in both groups / Probably fine / Low risk /
  - After: / Few left, same in both groups, for similar reasons / Probably fine / Low risk /
  - Why: Equal numbers can hide different reasons.
  - Source: [Jonathan A C Sterne 2019](https://doi.org/10.1136/bmj.l4898)

### Pluto 6. RoB 2

- **CORRECT**
  - Before: So the whole contest isn’t reliable.
  - After: So this result isn’t reliable.   But it’s not only a colour game. Several yellow lights together can also make it red, if they really shake your trust. And behind every colour there must be a reason in words.
  - Why: RoB 2: some concerns in multiple domains can lead to high risk; judgements need rationale.
  - Source: [Jonathan A C Sterne 2019](https://doi.org/10.1136/bmj.l4898)
- **CORRECT**
  - Before: / At least one high / High risk / Test your result without this trial /
  - After: / At least one high, or several with concerns that add up / High risk / Test your result without this trial /
  - Why: The second route to high risk was missing.
  - Source: [Jonathan A C Sterne 2019](https://doi.org/10.1136/bmj.l4898)
- **CORRECT**
  - Before: ["A","g:","g:","g:","g:","g:","?"],["B","y:","g:","g:","g:","y:","?"],["C","g:","g:","r:","g:","g:","?"]]
  - After: ["A","g:","g:","g:","g:","g:","g:"],["B","y:","g:","g:","g:","y:","y:"],["C","g:","g:","r:","g:","g:","r:"]]
  - Why: Board bug: tapping the last column showed ? instead of the judgement.
  - Source: [Jonathan A C Sterne 2019](https://doi.org/10.1136/bmj.l4898)
- **CLARIFY**
  - Before: Think first, then tap.
  - After: Think first, then tap. For trial B, yellow is the usual answer. If its two problems together really shake your trust, you may say red, and write why.
  - Why: As above.
  - Source: [Jonathan A C Sterne 2019](https://doi.org/10.1136/bmj.l4898)

### Pluto 7. ROBINS-I and Newcastle-Ottawa

- **CORRECT**
  - Before: / ROBINS-I: low or moderate / Close to a good trial / Can use it /
  - After: / ROBINS-I: low / Like a good trial. That’s rare / Can use it / / ROBINS-I: moderate / Good for a study without a coin, but not like a trial / Can use it, with care /
  - Why: Moderate is not comparable to a good randomised trial.
  - Source: [Jonathan A C Sterne 2016](https://doi.org/10.1136/bmj.i4919)
- **CORRECT**
  - Before: / Newcastle-Ottawa: 7 to 9 stars / Often called good / Still look which star is missing /
  - After: / Newcastle-Ottawa: 7 to 9 stars / Often called good, but nobody has shown that this limit works / Look which star is missing /
  - Why: No validated threshold.
  - Source: [Andreas Stang 2010](https://doi.org/10.1007/s10654-010-9491-z)
- **CORRECT**
  - Before: / Newcastle-Ottawa: few stars / Weak / Test your result without it /
  - After: / Newcastle-Ottawa: few stars / Several things are missing / Say which ones, and test your result without it /
  - Why: Domain reasons, not a total.
  - Source: [Andreas Stang 2010](https://doi.org/10.1007/s10654-010-9491-z)
- **CLARIFY**
  - Before: Say in your plan which one you use.
  - After: Say in your plan which one you use. ROBINS-I has a newer version (V2), so write down the version, too.
  - Why: ROBINS-I V2 was released in November 2024.
  - Source: [ROBINS-I development group 2024](https://sites.google.com/site/riskofbiastool/welcome/robins-i-v2)

### Pluto 8. The other tools

- **CORRECT**
  - Before: / A diagnostic test / Compared with the best test / QUADAS-2 /
  - After: / A diagnostic test / Compared with the best test / QUADAS-2, or the new QUADAS-3 /
  - Why: QUADAS-3 was published in February 2026.
  - Source: [Penny F. Whiting 2011](https://doi.org/10.7326/0003-4819-155-8-201110180-00009), [University of Bristol 2026](https://www.bristol.ac.uk/population-health-sciences/projects/quadas/quadas-3/)
- **CLARIFY**
  - Before: Tool? QUADAS-2. It asks
  - After: Tool? QUADAS-2 (or its new version from 2026, QUADAS-3). It asks
  - Why: As above.
  - Source: [University of Bristol 2026](https://www.bristol.ac.uk/population-health-sciences/projects/quadas/quadas-3/)

### Pluto 10. Can you trust this study?

- **CLARIFY**
  - Before: The good trials say: hardly any effect.
  - After: The good trials say: probably a small effect or none.
  - Why: Pooled without A and D is 0.93 (0.80 to 1.09): small effects are still possible.
- **CLARIFY**
  - Before: - [x] That the effect came from the weak trials — Right.
  - After: - [x] That the result depends on the weak trials — Right.
  - Why: Dependence, not proven cause.

### Jupiter 3. Fixed or random effects

- **CORRECT**
  - Before: **The diamond** gets wider, so it’s more honest.
  - After: **The diamond** gets wider, because now it also counts that cities really differ.
  - Why: Random effects are not “more honest”; they answer another question.
  - Source: [Julian P. T. Higgins 2008](https://doi.org/10.1111/j.1467-985X.2008.00552.x)
- **CLARIFY**
  - Before: Studies are usually like the second story. Other hospitals, other people, other doses.
  - After: Studies are usually like the second story. Other hospitals, other people, other doses. The model imagines all these true values as one big hill, and looks for its middle.
  - Why: The assumed distribution and the estimand were missing.
  - Source: [Julian P. T. Higgins 2008](https://doi.org/10.1111/j.1467-985X.2008.00552.x)
- **CLARIFY**
  - Before: - **Other names:** fixed effect is also called common effect.
  - After: - **What it can’t do:** random effects don’t repair apples and fish. If studies don’t belong together, no model helps. - **Other names:** fixed effect is also called common effect.
  - Why: Random effects don’t solve incompatibility.
  - Source: [Julian P. T. Higgins 2008](https://doi.org/10.1111/j.1467-985X.2008.00552.x)

### Jupiter 7. REML and DerSimonian-Laird

- **CLARIFY**
  - Before: / You can choose / REML is a good normal choice / Use it, and say so /
  - After: / You can choose / REML is a good normal choice, but no method is always the best / Use it, and say so /
  - Why: No estimator is universally best.
  - Source: [Dean Langan 2018](https://doi.org/10.1002/jrsm.1316), [Deeks JJ](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-10)

### Jupiter 8. Hartung-Knapp

- **CORRECT**
  - Before: / Few studies, random effects / The normal interval is often too narrow / Use Hartung-Knapp /
  - After: / Few studies that differ, random effects / The normal interval is often too narrow / Use Hartung-Knapp /
  - Why: Recommended when tau² > 0 and there are more than 2 studies.
  - Source: [Joanna IntHout 2014](https://doi.org/10.1186/1471-2288-14-25), [Deeks JJ](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-10)
- **CORRECT**
  - Before: / It gives a narrower interval than the normal way / This can happen when studies agree by luck / Report both /
  - After: / It gives a narrower interval than the normal way / This can happen when the studies agree very well / Don’t trust the narrow one. Report both, or use the modified version /
  - Why: Handbook and Röver warn about too narrow HKSJ intervals when tau² is 0.
  - Source: [Christian Röver 2015](https://doi.org/10.1186/s12874-015-0091-1), [Deeks JJ](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-10)

### Jupiter 9. Rare events and zeros

- **CORRECT**
  - Before: - [ ] Yes — With 30 people, you’d often miss something that happens to 1 in 20.
  - After: - [ ] Yes — If it happens to 1 in 20, about 1 in 5 such groups of 30 would still see nothing.
  - Why: 0.95^30 = 0.21: “often” was not quantified.
- **CLARIFY**
  - Before: / Zero in one group / Many programs add 0.5 to each box / Know it, and check another method /
  - After: / Zero in one group / Many programs add 0.5 to each box. It’s a trick, and it can pull the result / Know it, and check another method /
  - Why: The 0.5 correction is not neutral, above all with unequal groups.

### Neptune 1. What heterogeneity is

- **CORRECT**
  - Before: **With the low dose** it does nothing. That’s what your patient needs to know.
  - After: **With the low dose** you see no clear effect. That’s what your patient needs to know.
  - Why: Absence of evidence is not evidence of no effect.
  - Source: [Douglas G. Altman 1995](https://doi.org/10.1136/bmj.311.7003.485)
- **CLARIFY**
  - Before: - [x] No, that’s just luck — Right.
  - After: - [x] Not really, such a small difference fits with luck — Right.
  - Why: Chance is compatible, not shown.

### Neptune 2. Cochran’s Q

- **CORRECT**
  - Before: So p is tiny: luck alone doesn’t do this. They really disagree.
  - After: So p is tiny: if they all agreed, luck would hardly ever do this. So they very probably disagree.
  - Why: Conditional reading of p.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)

### Neptune 3. I²

- **CORRECT**
  - Before: **I²** tells you how big the real part is. Here, most of the jumping isn’t luck.
  - After: **I²** estimates how big the part is that luck doesn’t explain. Here, most of the jumping isn’t luck.
  - Why: I² is an estimate.
  - Source: [Julian P. T. Higgins 2003](https://doi.org/10.1136/bmj.327.7414.557)
- **CORRECT**
  - Before: - **What it tells you:** how much of the difference between the studies is real, and not just luck.
  - After: - **What it tells you:** of all the differences you see between the studies, about which part is more than luck. It’s an estimate.
  - Why: Definition as share of observed variability.
  - Source: [Julian P. T. Higgins 2003](https://doi.org/10.1136/bmj.327.7414.557)
- **CORRECT**
  - Before: / 0% to 40% / Mostly luck / May not be important / / 30% to 60% / Some real difference / Look for a reason / / 50% to 90% / A lot of it is real / Don’t lean on the average alone / / 75% to 100% / Nearly all of it is real / First ask if you should pool at all
  - After: / 0% to 40% / Mostly luck / May not be important, but look at the plot / / 30% to 60% / Some of it is more than luck / Look for a reason / / 50% to 90% / Much of it is more than luck / Don’t lean on the average alone / / 75% to 100% / Most of it is more than luck / Ask how big the differences are (tau²), and if the studies belong together
  - Why: High I² alone doesn’t forbid pooling.
  - Source: [Julian P. T. Higgins 2003](https://doi.org/10.1136/bmj.327.7414.557), [Deeks JJ](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-10)
- **CORRECT**
  - Before: - [x] Most of the difference between the studies is real — Right.
  - After: - [x] About 85% of the differences you see are more than luck — Right. But it doesn’t say how big they are.
  - Why: As above.
  - Source: [Julian P. T. Higgins 2003](https://doi.org/10.1136/bmj.327.7414.557)
- **CLARIFY**
  - Before: - **Use it with care:** it goes up when studies are big, and with few studies it’s only a rough guess.
  - After: - **Where it comes from:** Q, from the last lesson. Q minus what you’d expect, divided by Q. If Q is 12 and you expect 3, that’s 9 of 12, so 75%. - **Use it with care:** it goes up when studies are big, and with few studies it’s only a rough guess.
  - Why: Formula I² = (Q − df)/Q in words with a worked number.
  - Source: [Julian P. T. Higgins 2003](https://doi.org/10.1136/bmj.327.7414.557)
- **CORRECT**
  - Before: [[30,"mostly luck","The studies tell about the same story."],[60,"some real difference","Look for a reason: people, dose, time?"],[80,"a lot is real","The average alone isn’t enough. Show the prediction interval."],[100,"nearly all is real","Ask first: do these studies belong together?
  - After: [[30,"mostly luck","But look at the plot, too. With few studies, this is a rough guess."],[60,"some of it is more than luck","Look for a reason: people, dose, time?"],[80,"much of it is more than luck","The average alone isn’t enough. Show the prediction interval."],[100,"most of it is more than luck","Ask how big the differences are, and if the studies belong together.
  - Why: Rigid labels softened to match the corrected lesson.
  - Source: [Julian P. T. Higgins 2003](https://doi.org/10.1136/bmj.327.7414.557), [Deeks JJ](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-10)

### Neptune 5. Prediction interval

- **CORRECT**
  - Before: No! Towns are very different. It could be 4 or 10.
  - After: No! Towns are very different. It could be anything from about 4 to 11.
  - Why: Recalculated with the current Handbook formula (k − 1): 3.6 to 10.5.
  - Source: [Deeks JJ](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-10)
- **CLARIFY**
  - Before: - **What you give it:** nothing new.
  - After: - **What it expects:** that the true effects form a bell, and that the next place is similar to these. - **What you give it:** nothing new.
  - Why: Assumptions were missing.
  - Source: [Joanna IntHout 2016](https://doi.org/10.1136/bmjopen-2015-010247)

### Neptune 6. Subgroups

- **CORRECT**
  - Before: But look: 0.78 and 0.80! That’s **the same effect**. There were just fewer men. So no, there’s no difference at all between them.
  - After: But look: 0.78 and 0.80! That’s **nearly the same effect**. There’s just less information about the men. The test between the two groups gives p = 0.89. So there’s no sign that men and women differ.
  - Why: “No difference at all” is not shown. The interaction test is now given (p = 0.89).
  - Source: [Stefan Schandelmaier 2020](https://doi.org/10.1503/cmaj.200077)

### Neptune 7. Meta-regression, bubble plot

- **CORRECT**
  - Before: "fit":true,"r":"slope","drag":true
  - After: "fit":true,"weighted":true,"r":"slope","drag":true
  - Why: Board bug: the line ignored bubble size although the text says big bubbles pull more.
  - Source: [Simon G. Thompson 2002](https://doi.org/10.1002/sim.1187)
- **CORRECT**
  - Before: [55,4.4,8]],"fit":true,"r":"slope","d":1}
  - After: [55,4.4,8]],"fit":true,"weighted":true,"r":"slope","d":1}
  - Why: As above.
  - Source: [Simon G. Thompson 2002](https://doi.org/10.1002/sim.1187)
- **CORRECT**
  - Before: [100,-10.8,8]],"fit":true,"r":"slope"
  - After: [100,-10.8,8]],"fit":true,"weighted":true,"r":"slope"
  - Why: As above.
  - Source: [Simon G. Thompson 2002](https://doi.org/10.1002/sim.1187)
- **CLARIFY**
  - Before: / Fewer than about 10 studies / Too few / Better don’t do it /
  - After: / Fewer than about 10 studies / Usually too few (a rough rule) / Better don’t do it /
  - Why: Rule of thumb, not a law.
  - Source: [Simon G. Thompson 2002](https://doi.org/10.1002/sim.1187), [Deeks JJ](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-10)

### Neptune 10. Sensitivity analysis

- **CLARIFY**
  - Before: You can write: “The result did not change in any sensitivity analysis.”
  - After: You can write: “The conclusion stayed the same in all sensitivity analyses.” The numbers did move a bit, so show them.
  - Why: The estimates do change (0.77 to 0.83).

### Uranus 2. Funnel plot

- **CLARIFY**
  - Before: Fewer than 10 dots / You can’t see any shape / Don’t judge it /
  - After: Fewer than about 10 dots / Hard to see any shape / Be very careful with it /
  - Why: Ten is a rule of thumb for the tests.
  - Source: [Jonathan A C Sterne 2011](https://doi.org/10.1136/bmj.d4002), [Page MJ](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-13)
- **CORRECT**
  - Before: / Dots on both sides, like an upside-down funnel / No sign of missing studies / Fine, go on /
  - After: / Dots on both sides, like an upside-down funnel / No sign of a problem. That’s no proof / Go on, and still compare with the registries /
  - Why: Symmetry does not prove that nothing is missing.
  - Source: [Jonathan A C Sterne 2011](https://doi.org/10.1136/bmj.d4002)
- **CORRECT**
  - Before: On average, it takes away 0.7 points more pain than placebo.
  - After: The plain average (every trial counts the same) says: 0.7 points less pain than with placebo.
  - Why: The 0.7 was an unweighted mean; the pooled effect is 0.25.
- **CORRECT**
  - Before: **Small trials where the drug didn’t help** are missing. So the real effect is maybe smaller than 0.7 points.
  - After: **Small trials where the drug didn’t help** may be missing. So the real effect is maybe much smaller.   A real meta-analysis gives the big trials more weight. Then the answer is only about 0.25 points. See how much the small trials pushed the plain average?
  - Why: Weighted result added (0.25, 95% CI 0.07 to 0.43).

### Uranus 3. Contour funnel plot

- **REPLACE**
  - Before: "pts": [[1.2, 0.12], [1.15, 0.18], [1.3, 0.2], [1.05, 0.25], [1.35, 0.33], [1.0, 0.45], [0.95, 0.52], [1.1, 0.6], [1.5, 0.58], [1.2, 0.68], [1.65, 0.72], [1.0, 0.75]], "min": -1.6, "max": 3, "mid": 1.2, "top": 0.85, "ticks": [-1, 0, 1, 2, 3]
  - After: "pts": [[2.45, 0.1], [2.36, 0.14], [2.52, 0.18], [2.3, 0.22], [2.6, 0.27], [2.2, 0.31], [2.75, 0.36], [2.95, 0.42], [2.7, 0.46], [3.1, 0.5], [2.9, 0.55], [3.25, 0.58]], "min": -1.6, "max": 4, "mid": 2.4, "top": 0.65, "ticks": [-1, 0, 1, 2, 3, 4], "gap": true
  - Why: The old example contradicted its message: the empty area was the non-significant zone, and only 1 of 12 dots lay there.
  - Source: [Jaime Peters 2008](https://doi.org/10.1016/j.jclinepi.2007.11.010)
- **REPLACE**
  - Before: Now hotels that tried music at breakfast. There’s a gap on the left, too. But look: **the boring zone** is full of dots.
  - After: Now hotels that tried music at breakfast. There’s **a gap** at the bottom left, too. But look where it is: outside the middle zone, where results are clear.
  - Why: As above.
  - Source: [Jaime Peters 2008](https://doi.org/10.1016/j.jclinepi.2007.11.010)
- **REPLACE**
  - Before: So boring results **were** published. Why would only the others be missing? Then there’s probably another reason, for example that small hotels are just different.
  - After: Clear results usually do get published. So why would they be missing? Then think of another reason first, for example that small hotels are just different.
  - Why: As above.
  - Source: [Jaime Peters 2008](https://doi.org/10.1016/j.jclinepi.2007.11.010)
- **CORRECT**
  - Before: / The gap is where results aren’t significant / Boring studies are missing / Publication bias is likely /
  - After: / The gap is where results aren’t significant / It fits with boring studies that stay in the drawer / Publication bias is possible: search again /
  - Why: A contour plot can suggest, not show.
  - Source: [Jaime Peters 2008](https://doi.org/10.1016/j.jclinepi.2007.11.010), [Jonathan A C Sterne 2011](https://doi.org/10.1136/bmj.d4002)
- **CORRECT**
  - Before: - **When to use it:** always, instead of the plain funnel plot. It costs nothing extra.
  - After: - **When to use it:** when your funnel looks lopsided and you want a hint why. It’s only a hint.
  - Why: It doesn’t always replace the plain plot.
  - Source: [Jaime Peters 2008](https://doi.org/10.1016/j.jclinepi.2007.11.010)
- **CORRECT**
  - Before: results aren’t significant: luck could explain them.
  - After: results aren’t significant: they still fit with “no difference”.
  - Why: Consistent with the corrected p-value lesson.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3), [Jaime Peters 2008](https://doi.org/10.1016/j.jclinepi.2007.11.010)
- **CLARIFY**
  - Before: **The gap is in the zone of p above 0.10. What’s likely?**
  - After: **The gap is in the zone of p above 0.10. What does that fit with?**
  - Why: The plot suggests, it doesn’t prove.
  - Source: [Jaime Peters 2008](https://doi.org/10.1016/j.jclinepi.2007.11.010)
- **CLARIFY**
  - Before: - [x] Boring results weren’t published — Right.
  - After: - [x] Boring results that weren’t published — Right. It’s a hint, not proof.
  - Why: As above.
  - Source: [Jaime Peters 2008](https://doi.org/10.1016/j.jclinepi.2007.11.010)

### Uranus 4. Egger, Begg, Peters, Harbord

- **CORRECT**
  - Before: average 3.6 stars, and **a gap**
  - After: plain average 3.6 stars, and **a gap**
  - Why: Unweighted mean named as such.
- **CORRECT**
  - Before: 14 trials of a painkiller, and on average it takes away 0.7 points more pain than placebo.
  - After: 14 trials of a painkiller. The plain average is 0.7 points less pain than with placebo, but with weights it’s only 0.25.
  - Why: As above.
- **CORRECT**
  - Before: Now it takes away only 0.2 points. Almost nothing! Without the check, your patients would take a drug that hardly helps.
  - After: Now even the plain average is only 0.2 points, close to the 0.25 with weights. The weights had already helped a lot, but you only knew that something was wrong because you checked.
  - Why: Recalculated: plain 0.24, weighted 0.18 (before: 0.72 and 0.25).
- **CORRECT**
  - Before: are scientists, too, and their tests ask the same question. Begg’s is weaker, so it’s used less. If your results are odds ratios, use Peters’ or Harbord’s.
  - After: are scientists, too. Their tests look for the same thing in other ways. Begg’s is weaker, so it’s used less. For odds ratios, Egger’s test can give false alarms, so people use Harbord’s or Peters’. - **Don’t use it** if all studies are about the same size, and be careful if they differ a lot.
  - Why: The tests have different assumptions and uses.
  - Source: [Matthias Egger 1997](https://doi.org/10.1136/bmj.315.7109.629), [Jonathan A C Sterne 2011](https://doi.org/10.1136/bmj.d4002), [Page MJ](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-13)
- **CORRECT**
  - Before: And **the p-value** (how often luck alone would make a funnel this crooked) is below 0.001. That’s very rare! So it’s probably not luck, and Tony’s average looks too good.
  - After: And **the p-value** is below 0.001. If big and small tables really gave the same scores, you’d hardly ever see a funnel this crooked. So Tony’s average may look too good.
  - Why: Conditional reading of p, and asymmetry is not proof of inflation.
  - Source: [Matthias Egger 1997](https://doi.org/10.1136/bmj.315.7109.629), [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)

### Uranus 5. Trim and fill

- **CORRECT**
  - Before: You do the same with the island. The average falls from 6.4 hours of sun to about 5. Good to know!
  - After: You do the same with the island. With weights, the average was 5.6 hours of sun. With five made-up twins, it’s 5.4. Not a big change!
  - Why: Recalculated: trim and fill gives 5.57 to 5.38, not “6.4 to about 5”.
  - Source: [Sue Duval 2000](https://doi.org/10.1111/j.0006-341X.2000.00455.x)
- **CORRECT**
  - Before: So don’t say “the island has 5 hours of sun”. Say “if rainy trips are missing, it could be more like 5”.
  - After: So don’t say “the island has 5.4 hours of sun”. Say “if rainy trips are missing in just this way, it could be more like 5.4”.
  - Why: As above.
  - Source: [Sue Duval 2000](https://doi.org/10.1111/j.0006-341X.2000.00455.x)
- **CORRECT**
  - Before: - **What it tells you:** how the result could look if the missing studies were there.
  - After: - **What it tells you:** how the result could look, **if** the funnel is lopsided only because studies are missing. Often that isn’t true.
  - Why: Strong assumption stated.
  - Source: [Sue Duval 2000](https://doi.org/10.1111/j.0006-341X.2000.00455.x), [Jaime Peters 2007](https://doi.org/10.1002/sim.2889)
- **CORRECT**
  - Before: / The new result is nearly the same / Missing studies wouldn’t change much / Good sign, say it /
  - After: / The new result is nearly the same / This way of guessing changes little / Good sign, no proof /
  - Why: As above.
  - Source: [Jaime Peters 2007](https://doi.org/10.1002/sim.2889)
- **ADD**
  - Before: (no board for the island; Tony’s board stayed on the screen)
  - After: Board with the 12 island trips and their made-up twins: 5.57 before, 5.38 after
  - Why: The text and the board must show the same numbers.
  - Source: [Sue Duval 2000](https://doi.org/10.1111/j.0006-341X.2000.00455.x)

### Uranus 6. p-curve

- **CORRECT**
  - Before: Flat means: probably nothing there.
  - After: Flat means: these results give no evidence of a real effect.
  - Why: Flat = no evidential value, not proof of no effect.
  - Source: [Uri Simonsohn 2014](https://doi.org/10.1037/a0033242)
- **CORRECT**
  - Before: / Flat / Probably no effect at all / Don’t trust the results /
  - After: / Flat / No evidence of a real effect in these results / Don’t build on them /
  - Why: As above.
  - Source: [Uri Simonsohn 2014](https://doi.org/10.1037/a0033242)
- **CLARIFY**
  - Before: - **What you give it:** the exact p-value of the main result of each study.
  - After: - **What it isn’t:** a test for missing studies. It only asks if there’s something real behind the significant ones. - **What you give it:** the exact p-value of the main result of each study.
  - Why: p-curve is not a publication-bias detector.
  - Source: [Uri Simonsohn 2014](https://doi.org/10.1037/a0033242)

### Uranus 7. Selection models

- **CORRECT**
  - Before: ["You see 60 pizzas","and you think Tony is a genius"]
  - After: ["You see 55 pizzas","40 pretty ones and 15 ugly ones"]
  - Why: With “one in four ugly ones gets out”, 60 is not possible in whole pizzas. 40 + 60/4 = 55.
- **CORRECT**
  - Before: "so you can work out how many ugly ones stayed inside"]
  - After: "15 ugly ones got out, one in four. So 60 were baked, and 45 stayed inside"]
  - Why: Worked to the end.
- **CORRECT**
  - Before: - **What it tells you:** the result you’d probably get if boring studies were published as often as exciting ones.
  - After: - **What it tells you:** the result you’d get if boring studies were published as often as exciting ones, **if** the model’s idea of the door is right. Try more than one.
  - Why: Model dependence.

### Rimal 2. Three or more groups

- **CORRECT**
  - Before: ["Old pizza","30","15"]]
  - After: ["Old pizza","30","16"]]
  - Why: 15 happy guests cannot be shared equally between two rows.
- **CORRECT**
  - Before: 45 of 60 happy. Then compare with 15 of 30."]
  - After: 45 of 60 happy. Then compare with 16 of 30."]
  - Why: As above.
- **CORRECT**
  - Before: 15 people for A, 15 people for B. Two rows, nobody counted twice."]
  - After: 8 of 15 for A, 8 of 15 for B. Two rows, nobody counted twice. But the two rows are still a bit alike."]
  - Why: Splitting the control doesn’t remove all correlation.

### Rimal 4. Cumulative meta-analysis

- **CLARIFY**
  - Before: When did you know enough? Probably on **Friday**. The last friend changed nothing.
  - After: When did it get calm? From about **Thursday**, it hardly moves. That’s a good sign, but no proof: if all friends have the same blind spot, the answer is calm and wrong.
  - Why: Apparent stability does not prove conclusive evidence.
  - Source: [Joseph Lau 1992](https://doi.org/10.1056/NEJM199207233270406)
- **CLARIFY**
  - Before: - [x] More of the same trials won’t tell us much — Yes.
  - After: - [x] More of the same trials will probably not change much — Yes. Other kinds of trials still could.
  - Why: As above.

### Rimal 5. Trial sequential analysis

- **CORRECT**
  - Before: / It reaches the needed number of people without crossing / Probably no important effect / More trials may not help /
  - After: / It reaches the needed number of people without crossing / An effect as big as you hoped for is unlikely / More of the same trials may not help /
  - Why: Only the assumed effect can be ruled out.
- **CLARIFY**
  - Before: - **When to use it:** as an extra. Not everybody agrees that it’s needed,
  - After: - **When to use it:** as an extra, never as the main result. Experts disagree if it’s needed at all,
  - Why: Contested method flagged.

### Rimal 6. Fragility index

- **CORRECT**
  - Before: Just **one or two**! That’s the fragility index:
  - After: Just **two**! (With Fisher’s test, which most papers use, even one is enough.) That’s the fragility index:
  - Why: Recalculated: chi² needs 2, Fisher’s exact needs 1. The index depends on the test.
  - Source: [Michael W. Walsh 2014](https://doi.org/10.1016/j.jclinepi.2013.10.019)
- **CLARIFY**
  - Before: And small trials are always fragile.
  - After: And small trials are nearly always fragile. It’s mostly another way to say “p is close to 0.05”, so never judge a trial by it alone.
  - Why: Dependence on p and n.
  - Source: [Michael W. Walsh 2014](https://doi.org/10.1016/j.jclinepi.2013.10.019)

### Rimal 7. Dose-response

- **CORRECT**
  - Before: "pts":[[0,0],[1,2],[2,6],[3,12],[4,20],[5,30],[6,40],[7,49],[8,56]]
  - After: "pts":[[0,0],[1,1],[2,3],[3,7],[4,13],[5,21],[6,31],[7,43],[8,57]]
  - Why: Text says faster and faster, but the old curve slowed down after 6 hours.
- **CORRECT**
  - Before: One hour at the beach is harmless.
  - After: One hour at the beach hardly matters.
  - Why: The curve shows a small risk, not none.

### Rimal 8. Individual patient data

- **CLARIFY**
  - Before: - **Good and bad:** it’s the best kind, but it takes years.
  - After: - **Good and bad:** done well, it can answer the most. But bad trials stay bad, and it takes years.
  - Why: IPD does not repair biased trials.

### Callisto 1. Sensitivity and specificity

- **CORRECT**
  - Before: A quick flu test: sensitivity 60%, specificity 98%. Your test is positive? Then it’s nearly surely the flu. Your test is negative? That doesn’t mean much, because it misses 4 of 10 people with the flu
  - After: A quick flu test: sensitivity 60%, specificity 98%. In the flu season, 30 of 100 coughing patients may have it. Then a positive test is right in about 93 of 100. In summer, only 1 of 100 has it. Then the same positive test is right in only about 23 of 100!  And a negative test? It misses 4 of 10 people with the flu. So in the flu season, it doesn’t calm you much
  - Why: “Nearly surely the flu” ignored prevalence. PPV is 93% at 30% and 23% at 1%.
- **CORRECT**
  - Before: / High specificity / Hardly any false alarms / A **positive** test makes the illness likely /
  - After: / High specificity / Few false alarms among the healthy / A **positive** test makes the illness more likely. How likely? Next lesson /
  - Why: Specificity alone does not give the chance of illness.
- **CORRECT**
  - Before: / High sensitivity / It misses hardly anybody / A **negative** test makes the illness unlikely /
  - After: / High sensitivity / It misses hardly anybody / A **negative** test makes the illness less likely /
  - Why: As above.

### Callisto 3. Moving the cut-off

- **CLARIFY**
  - Before: From **126 mg/dl** on, doctors call it diabetes.
  - After: From **126 mg/dl** on, doctors think of diabetes, and usually test a second time. (The two hills here are made up.)
  - Why: Diagnosis normally needs confirmation; simulated data labelled.

### Callisto 4. Paired forest and ROC plot

- **CORRECT**
  - Before: So the test is good. And the dots differ mostly because the labs used other cut-offs, not because the test behaves strangely.
  - After: So the test looks good. The dots may differ because the labs used other cut-offs. But other patients or weaker studies can do that, too, so look it up in the papers.
  - Why: A curve pattern does not prove a threshold effect.
  - Source: [Johannes B. Reitsma 2005](https://doi.org/10.1016/j.jclinepi.2005.02.022)
- **CORRECT**
  - Before: / The dots lie along a curve / The studies used different cut-offs /
  - After: / The dots lie along a curve / The studies may have used different cut-offs /
  - Why: As above.
  - Source: [Johannes B. Reitsma 2005](https://doi.org/10.1016/j.jclinepi.2005.02.022)
- **CORRECT**
  - Before: because when one goes up, the other goes down.
  - After: because they belong together: with another cut-off, one goes up and the other goes down.
  - Why: Reason for joint modelling.
  - Source: [Johannes B. Reitsma 2005](https://doi.org/10.1016/j.jclinepi.2005.02.022)

### Callisto 5. Prognostic factors

- **CORRECT**
  - Before: / HR 2 for smokers / Things go wrong twice as fast for them / Watch them more closely /
  - After: / HR 2 for smokers / Their hazard is twice as high / Watch them more closely, and ask how big the risk really is /
  - Why: Hazard, plus absolute risk.
  - Source: [Miguel Ángel Hernán 2009](https://doi.org/10.1097/EDE.0b013e3181c1ea43)

### Ganymede 1. Direct and indirect

- **CORRECT**
  - Before: / No common third one / No way to compare / You can’t /
  - After: / No path from one to the other / No way to compare / You can’t /
  - Why: A chain of several treatments also connects.

### Ganymede 4. Inconsistency

- **CORRECT**
  - Before: / They’re far apart, small p-value / Something isn’t the same / Look for the reason, trust the direct one more /
  - After: / They’re far apart, small p-value / Something isn’t the same / Look for the reason. Neither way is right just because of its name /
  - Why: Direct evidence is not automatically more trustworthy.
  - Source: [Adriani Nikolakopoulou 2020](https://doi.org/10.1371/journal.pmed.1003082)

### Ganymede 6. Ranking treatments

- **CORRECT**
  - Before: 100% means: surely the best. 0% means: surely the worst.
  - After: 100% means: the model puts it first every time. 0% means: last every time.
  - Why: SUCRA depends on the model and is not certainty about superiority.
  - Source: [Georgia Salanti 2010](https://doi.org/10.1016/j.jclinepi.2010.03.016)

### Ganymede 7. CINeMA

- **CORRECT**
  - Before: / High / More studies would hardly change it / Can build on it /
  - After: / High / The truth is very probably close to this / Can build on it /
  - Why: Aligned with the current GRADE wording used on Ceres.
  - Source: [Adriani Nikolakopoulou 2020](https://doi.org/10.1371/journal.pmed.1003082), [Gordon Henry Guyatt 2008](https://doi.org/10.1136/bmj.39489.470347.AD)

### Io 1. Learning from new data

- **CORRECT**
  - Before: / Old belief and data disagree / The answer is in between, and less comfortable / Ask why they disagree /
  - After: / Old belief and data disagree / With these simple hills, the answer is in between. With other shapes, it can be different / Ask why they disagree /
  - Why: The posterior is not always between prior and likelihood.

### Io 4. Posterior

- **CORRECT**
  - Before: **The posterior** always moves to the one who’s surer. And it’s thinner than both, because two voices know more than one.
  - After: **The posterior** moves to the one who’s surer. And here it’s thinner than both, because two voices know more than one.   This is so with hills like these (bells). With other shapes, the answer isn’t always in between. The rule behind it is always the same: before times data, and then make the hill add up to 100%.
  - Why: Posterior ∝ likelihood × prior; “between” holds for normal–normal, not in general.
- **CLARIFY**
  - Before: - **The best thing about it:** you can ask your own question.
  - After: - **Always remember:** the chance is only as good as the prior and the model. Bias in the studies is still in there. - **The best thing about it:** you can ask your own question.
  - Why: Conditional on model and prior.

### Io 5. Credible or confidence interval

- **CORRECT**
  - Before: About this one throw, you can’t say anything. It’s in there, or it isn’t.
  - After: About this one throw, you can’t give a chance. The fish is in there, or it isn’t. But the net is still useful: it shows you which places fit with what you saw.
  - Why: The interval is not uninformative.
  - Source: [Sander Greenland 2016](https://doi.org/10.1007/s10654-016-0149-3)

### Io 6. Bayesian meta-analysis

- **CORRECT**
  - Before: and a 96% chance that it helps.
  - After: and a 97% chance that it helps.
  - Why: Recalculated from the interval: 96.6%.

### Io 7. Reading Bayesian plots

- **CORRECT**
  - Before: "m":1.3,"sd":0.7}],"min":-2,"max":5,"unit":"points","line":0,"tail":"right","read":"p"
  - After: "m":1.3,"sd":0.7}],"min":-2,"max":5,"unit":"points","line":0,"tail":"right","read":"chance"
  - Why: The board wrote “p = 0.67” for a posterior chance, which looks like a p-value.
- **CORRECT**
  - Before: The orange part is your answer (p stands for this chance here).
  - After: The orange part is your answer. This is a real chance, not a p-value.
  - Why: As above.

### Io 8. How the computer finds it

- **CLARIFY**
  - Before: / ESS (effective sample size) under a few hundred / Too few useful steps / Run it longer /
  - After: / ESS (effective sample size) under about 400 / Too few useful steps / Run it longer / / “Divergent transitions” in the output / The walkers fell off a cliff / Change the model or its settings. Longer isn’t enough /
  - Why: Published guidance (ESS above 400 with 4 chains) and divergences added.
  - Source: [Aki Vehtari 2020](https://doi.org/10.1214/20-BA1221)

### Ceres 1. GRADE: going down

- **CLARIFY**
  - Before: - **One step or two:** a serious problem costs one step, a very serious one costs two.
  - After: - **One step or two:** a serious problem costs one step, a very serious one costs two. - **It’s not a calculator:** you decide with your head, and you write down why. Two small worries can be one step together.
  - Why: GRADE is judgement, not a point system.
  - Source: [Gordon Henry Guyatt 2008](https://doi.org/10.1136/bmj.39489.470347.AD)

### Ceres 3. Do we have enough people?

- **CORRECT**
  - Before: “Deaths: RR 0.80 (0.45 to 1.42), 38 deaths in all.”
  - After: “Deaths: RR 0.80 (0.45 to 1.42), 48 deaths in all.”
  - Why: An interval this narrow needs about 47 events, not 38.
  - Source: [Gordon Henry Guyatt 2011](https://doi.org/10.1016/j.jclinepi.2011.01.012)
- **CLARIFY**
  - Before: / Fewer people than one good trial would need / Too few (optimal information size) / One step down, even if it’s significant /
  - After: / Fewer people (and events!) than one good trial would need / Too few (optimal information size) / Usually one step down, even if it’s significant /
  - Why: Events drive information for yes/no outcomes.
  - Source: [Gordon Henry Guyatt 2011](https://doi.org/10.1016/j.jclinepi.2011.01.012)

### Ceres 4. Effects per 1,000 people

- **CLARIFY**
  - Before: the risk is maybe 40 in 1,000. So 10 fewer.
  - After: the risk is maybe 40 in 1,000 within 10 years. So 10 fewer.
  - Why: Time horizon.
- **CLARIFY**
  - Before: it’s maybe 200 in 1,000. **Set it** and compare.
  - After: it’s maybe 200 in 1,000 in the same time. **Set it** and compare.
  - Why: Time horizon.

### Ceres 5. Summary of findings

- **CLARIFY**
  - Before: **20 fewer deaths** in 1,000, sure.
  - After: **20 fewer deaths** in 1,000, with high certainty.
  - Why: High certainty is not sure.
  - Source: [Gordon Henry Guyatt 2008](https://doi.org/10.1136/bmj.39489.470347.AD)

## Addendum: second check, 2026-12-31

Everything above is the original log and was not changed. The second check is in [STATSGALAXY_PHASE_A_VERIFICATION.md](STATSGALAXY_PHASE_A_VERIFICATION.md), row by row in [the register](STATSGALAXY_PHASE_A_REGISTER.csv).

- Of the 199 changes: 159 verified, 32 verified with limitation, 5 partially verified, 3 incorrect.
- 37 more edits in 21 lessons. They correct the 8 changes that did not pass, and problems that Phase A missed.
- **Corrections to this log:** the entries for Saturn 3 (drug C), Neptune 2 (“very probably disagree”) and Pluto 10 (“probably a small effect or none”) were themselves wrong. ROBINS-I V2 was not simply “released”: it is still a draft. For Rimal 6, the answer is one person, not two.
- Values checked in R: 828 (before: 543).
- The 8 open questions now have a written decision in [STATSGALAXY_SCIENTIFIC_DECISIONS.md](STATSGALAXY_SCIENTIFIC_DECISIONS.md). They are teaching decisions by an AI, not by an expert.
