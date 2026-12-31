# Stats Galaxy: decisions on open scientific questions

Date: 2026-12-31. Written by an AI assistant (Claude). These are **teaching decisions**, made so that the lessons are consistent. They aren’t expert approval. Every point names what an expert should still decide.

The labels: **[established]** agreed in standard texts, **[recommended]** advice from a guideline, **[disputed]** experts disagree, **[simplified]** we leave something out for teaching, **[open]** we could not check it.

All numbers come from `lessons/check/decisions.R`.

## 1. Prediction interval: which distribution?

**The question.** The interval is: average ± multiplier × √(tau² + SE²). The multiplier can be t with k − 1, t with k − 2, or 1.96.

**What sources say**

- [recommended] [Cochrane Handbook, 10.10.4.3](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-10): the simple formula uses t with k − 1. It works reasonably from about 5 studies on, if the funnel isn’t clearly lopsided. With few studies, it can be much too wide or too narrow.
- [disputed] The first widely used proposal ([Higgins 2009](https://doi.org/10.1111/j.1467-985X.2008.00552.x)) and many programs use k − 2.
- RevMan follows the interval method: with Hartung-Knapp it uses t with k − 1, with the normal interval it uses 1.96.
- With Hartung-Knapp, the SE changes, too. So the method of the average and the multiplier belong together.

**Same studies, different answers (Neptune 5)**

| Board | k | t, k − 1 (ours) | t, k − 2 | 1.96 | k − 1 with Hartung-Knapp SE |
|---|---|---|---|---|---|
| Example 1, hours of sun | 6 | 3.58 to 10.58 | 3.30 to 10.86 | 4.41 to 9.75 | 3.58 to 10.58 |
| Example 2 | 5 | 7.78 to 8.42 | 7.74 to 8.46 | 7.88 to 8.32 | 7.90 to 8.30 |
| Medicine, risk ratio | 6 | 0.37 to 1.41 | 0.35 to 1.49 | 0.43 to 1.20 | 0.37 to 1.41 |

The message of the lesson (the average helps, the next place may not) is the same with all four.

**Decision.** Keep k − 1. New in the lesson: programs differ, so write down program and method. **Our board doesn’t match RevMan with normal intervals**, and that is stated here.

**For an expert:** should the boards switch to Hartung-Knapp everywhere?

## 2. Trials with zero events in both groups

**What sources say**

- [established] For the risk ratio and the odds ratio, the usual methods leave such trials out. The Handbook (10.4.4.2) says that they don’t show the direction or size of the relative effect.
- [established] They do carry information about the **absolute** risk. 0 of 100 fits with a true risk up to 3.6%, 0 of 300 up to 1.2%.
- [recommended] Risk differences can include them, but the Handbook warns: with rare events, these intervals are too wide and the power is low.
- [disputed] Some models (GLMM, beta-binomial, Bayesian) can use them, with more assumptions.

**Example:** three trials with events and two with none (3/120 v 8/118, 5/200 v 11/200, 2/90 v 6/92, 0/100 v 0/100, 0/300 v 0/300)

| Method | Without the two | With the two |
|---|---|---|
| RR, Mantel-Haenszel | 0.40 (0.20 to 0.82) | the same: they drop out |
| RR, 0.5 added everywhere | – | 0.46 (0.24 to 0.88) |
| Risk difference, Mantel-Haenszel | −3.7 in 100 | −1.9 in 100 |

So the trick with 0.5 moves the ratio, and the difference is halved.

**Decision.** The lesson now says “in the usual methods”, warns about pooling differences for rare events, and names special models. The study is always reported.

**For an expert:** should Jupiter 9 name one model as the preferred one?

## 3. Trial sequential analysis

**What the words mean**

- **Information size:** how many people or events you would need, like the sample size of one big trial.
- **Alpha spending:** the 5% for a false alarm is shared out over all looks. **Beta spending** does the same for missing a real effect. That gives the futility zone.
- **Boundaries:** early on they are strict, at the full size nearly the normal limit.
- **Diversity:** differences between studies make the needed size bigger. It must be guessed, and with few studies the guess is poor.

**What sources say**

- [recommended] The [Handbook, 10.15](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-10) discourages formal sequential methods for most updated reviews. They should not be used for the main analysis or the main conclusions. They may be reasonable when a series of trials was planned together from the start.
- [disputed] Those who developed and use the method say that repeated updates cause false alarms and need a correction.

**Decision.** Keep the lesson short, with its warning that experts disagree and that it’s an extra, not the main result. The board is a drawing, not a calculation [simplified].

**For an expert:** is the warning strong enough?

## 4. Fragility index

**What sources say.** [Walsh 2014](https://doi.org/10.1016/j.jclinepi.2013.10.019): in the group with fewer events, patients without an event are changed to patients with an event, one by one, until p is no longer below 0.05. The abstract doesn’t name the test. Fisher’s test is the usual choice [open: check in the full paper].

**It depends on the test**

| Table | Fisher | Chi² | Chi² with correction |
|---|---|---|---|
| 3 of 30 v 11 of 30 | **1** | 2 | 1 |
| 8 of 100 v 45 of 100 | **23** | 24 | 23 |

**It depends on size and p.** With p just below 0.04 each time, the index is 1 with 100 per group, 2 with 1,000 and 5 with 10,000. So a low index often only says “p is close to 0.05”.

**Decision.** The board now uses Fisher’s test. The lesson gives the rule and says that another test can give another number. It stays: never judge a trial by it alone.

## 5. ROBINS-I V2 and QUADAS-3

| Tool | State on 31 December 2026 | In the lesson |
|---|---|---|
| ROBINS-I (2016) | finished version | taught as the main tool |
| [ROBINS-I V2](https://sites.google.com/site/riskofbiastool/welcome/robins-i-v2) | version of 20 November 2025, “still a draft” | named as a draft |
| QUADAS-2 (2011) | older version | named for older reviews |
| [QUADAS-3](https://www.bristol.ac.uk/population-health-sciences/projects/quadas/quadas-3/) (2026) | “current version”, recommended by its developers | named first |
| PROBAST (2019) | followed by [PROBAST+AI](https://doi.org/10.1136/bmj-2024-082505) (2025) | both named |

What’s new: V2 is for follow-up studies and gives algorithms. The domain about deviations from the intended treatment is gone. QUADAS-3 judges each estimate, not the whole study, and has a new domain “analysis” instead of “flow and timing”.

**Decision.** Naming a tool is not teaching it. The domains of V2 and QUADAS-3 are **not taught yet** and stand in the roadmap (Phase B).

**For an expert:** when should V2 become the main tool?

## 6. PROSPERO

**What the [official guidance](https://www.crd.york.ac.uk/prospero/documents/Guidance%20for%20registering%20human%20studies.pdf) says** (file from 2023, read in December 2026)

- Free. Health-related outcomes for humans; animal studies have their own section.
- Register **before data extraction starts**, with a complete protocol.
- Not taken: scoping reviews, literature reviews that only use a systematic search, reviews of sports performance, reviews that judge only the quality of reporting, reviews of in-vitro studies only.
- Cochrane protocols are added automatically.
- Later changes are allowed. They are dated and public. You explain them in the review, too.

**Limits.** One older sentence in the same file still says “beyond the point of completing data extraction”. The live [page “How to register”](https://www.crd.york.ac.uk/prospero/HowToRegister) showed no text without signing in, so the newest rules are not confirmed [open].

**Other places:** OSF Registries, protocols.io, or a journal that publishes protocols. OSF ended new *projects* on 16 November 2026, but [registrations go on](https://library.duke.edu/data/data-management/workflow-design/osf-changes).

**Decision.** The lesson says only “it doesn’t take every kind of review” and names OSF. It gives no fixed list, because rules change.

## 7. Labels for I²

- [recommended] The Handbook gives overlapping bands and says that thresholds can mislead. What counts is also the size and direction of the effects, and how strong the evidence for differences is.
- [established] I² grows with the size of the studies, even when the real differences stay the same. With few studies it’s very unsure.

**Can labels do harm?** Yes, if learners pool or don’t pool because of a colour. On our board, the words are not “good” and “bad”, but say what to ask next.

**Decision.** Keep the slider. A note under it now says that the limits are rough, that other books use others, and that the same I² can be harmless or serious.

**For an expert:** remove the bands completely? Then the better replacement is the heterogeneity laboratory (roadmap, lab 9).

## 8. Are the made-up medical examples plausible?

**[open] No doctor has checked them.** What was checked: arithmetic, units, time, and that no sentence recommends a real treatment. Every planet page now says that the trials are made up and aren’t medical advice.

| Lesson | Numbers | Question for a doctor |
|---|---|---|
| Mars 3, 7 | stay: median 4, mean 9 days; mean 6, SD 9 | Realistic for a mixed ward? |
| Mars 5, 8 | pain 3.0 (SD 1.5) on 0 to 10 | SD perhaps small? |
| Saturn 5, Io 4 | patients feel about 1 point of pain | Fair as an example? Real values depend on the illness |
| Saturn 10 | pressure +0.6 mmHg for each year of age | Fair? |
| Venus 2, 5 | heart attack 10% in 5 years, 5% with the drug | Halving the risk is a very large effect. **Also: 10 of 200 v 20 of 200 gives RR 0.50 (0.24 to 1.04). So this trial alone would not show it** |
| Venus 7 | median survival 48 v 31 months | Fair for a serious cancer? |
| Venus 8, Neptune 4 | −5 and −8 mmHg | Fair for blood pressure drugs? |
| Jupiter 8 | RR 0.75 from four small trials | Fair? |
| Rimal 1 | 4,000 children count like about 600 | Fits an ICC of about 0.06 in schools of 100. Fair for flu? |
| Rimal 5 | 900 of 4,000 patients needed in intensive care | Fair? |
| Rimal 7 | coffee: lowest risk near 3 cups | Clear enough that it’s made up? |
| Callisto 1 | quick flu test: 60% and 98%; 30% and 1% have flu | Fair for today’s tests? |
| Callisto 2 | screening, 1 in 100 has the cancer | Fair for a named cancer? |
| Callisto 3 | morning blood sugar 126 mg/dl | Is “usually a second test” right for all cases? |
| Callisto 6 | old risk score says 12%, true 7% | Fair? |
| Ceres 4 | heart risk 40 and 200 in 1,000 within 10 years | Fair for the two groups? |
| Ceres 5 | 20 fewer deaths, 8 more bleedings in 1,000 | “For most patients, that’s worth it” is a value judgement. Keep it? |
| Mars 6 | T-score −2.5 or lower | Is the short definition enough? |

**Decision.** Nothing changed here except the notice. Wrong plausibility can only be judged by a doctor.

## Other disagreements

| Topic | Our choice | Why |
|---|---|---|
| Quartiles | R type 7, as in Excel | Methods differ with few values. The lesson should say so (Phase B) |
| Two sides or one side | two, unless planned | Now explained in Saturn 4 |
| Pooled interval | ± 1.96 SE on the boards | Matches older papers; Hartung-Knapp is taught in Jupiter 8 |
| Outcome as a rule for including studies (Mercury 4, Europa 3) | kept as an example | Usually a study should not be left out only because the outcome isn’t reported. It may be missing for a reason. Say it in Phase B |
| Observational studies start low in GRADE (Ceres 2) | “usually” | With ROBINS-I, they start high and then go down for bias |
