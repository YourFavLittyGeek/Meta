# Stats Galaxy: plan for Phases B, C and D

Date: 2026-12-31. This is a proposal. **Nothing here is built yet.** Written by an AI assistant (Claude), not reviewed by an expert.

## Order

| Step | What | Why first | Needs |
|---|---|---|---|
| **1** | **Laboratory for heterogeneity and prediction (labs 8 and 9 in one), with B4 to B6 behind a click** | The centre of meta-analysis. Q, I², tau² and the prediction interval become one picture. It reuses functions that are already checked in R | one new board, 3 layers |
| 2 | Sampling, interval and p-value laboratories (labs 1 to 3) with B1 and B2 | The most misread ideas in the whole course | one simulator for all three |
| 3 | Expert review: one statistician for meta-analysis, one doctor | Needed before anyone calls the course validated | people, not code |
| 4 | Diagnostic laboratory with B7 and Bayes with B8 | Same calculation, two planets | small changes on two boards |
| 5 | Survival, publication bias, GRADE, calibration (labs 7, 10, 12, 13) | New calculations | more work |
| 6 | Pathways of Phase D | Only when 1 to 5 are stable | new content and experts |

Step 3 can start today, next to step 1.

## Phase B: depth behind a click

All worked numbers come from `lessons/check/decisions.R`.

**B1. Standard error (Saturn 2).** *Missing:* where √n comes from. *Why:* it’s the base of every interval and weight. *Maths:* the variance of a sum of n independent values is n × SD². The mean divides the sum by n, so its variance is SD²/n and its SE is SD/√n. Example: SD 12, 36 people: 12/6 = 2. *Clinical example:* blood pressure in 36 patients. *Demo:* draw 36 people again and again and watch the means. *Before:* Mars 5.

**B2. Interval and p from the same numbers (Saturn 3 and 4).** *Missing:* both come from estimate and SE. *Why:* learners see them as two tests. *Maths:* estimate ± 1.96 × SE for big samples (t for small ones). 1.2 ± 1.96 × 0.4 = 0.42 to 1.98; z = 1.2/0.4 = 3; p = 0.0027. *Clinical example:* 1.2 points less pain. *Demo:* one slider moves both. *Before:* B1.

**B3. Interval for RR and OR (Venus 2 and 3).** *Missing:* why we use the log, and how unsure the heart drug example is. *Maths:* SE of log RR = √(1/a − 1/n₁ + 1/c − 1/n₂); SE of log OR = √(1/a + 1/b + 1/c + 1/d). For 10 of 200 v 20 of 200: RR 0.50 (0.24 to 1.04), OR 0.47 (0.22 to 1.04). *Clinical example:* the heart drug: half the risk, and still not clear. *Demo:* same shares, more people: the line gets shorter. *Before:* Venus 13, B2.

**B4. Weights (Jupiter 1).** *Missing:* why 1/SE². *Maths:* among all weighted averages of independent estimates of the same effect, 1/SE² gives the smallest variance. SEs of 0.15, 0.10, 0.20 and 0.12 give weights of 44, 100, 25 and 69, so 19%, 42%, 10% and 29%. *Clinical example:* four trials of different size. *Demo:* change one SE and see all weights move. *Before:* B1.

**B5. Q and I² (Neptune 2 and 3).** *Maths:* Q = Σ wᵢ(yᵢ − average)². If all studies share one effect, Q is about k − 1 on average. I² = (Q − (k − 1))/Q, and 0 if negative. With effects −0.4, −0.1, −0.6 and 0 and the SEs of B4: average −0.18, Q 9.45, I² 68%. *Careful:* I² is a share of the visible variation. It isn’t the share of studies that differ. *Clinical example:* log risk ratios of four trials. *Demo:* make all studies 4 times bigger: I² goes up, the real differences don’t change. *Before:* B4.

**B6. tau² and the prediction interval (Neptune 4 and 5, Jupiter 3).** *Maths:* a simple estimate (DerSimonian-Laird) is tau² = (Q − (k − 1))/C with C = Σw − Σw²/Σw. Here (9.45 − 3)/166 = 0.039. REML, which our boards use, finds the value step by step and gives 0.046. The interval for the next place is average ± t × √(tau² + SE²): −1.04 to 0.55 here. *Why:* the interval of the average shrinks with more studies, this one doesn’t shrink below the real differences. *Clinical example:* “helps on average, but maybe not in my hospital”. *Demo:* laboratory 8 and 9. *Before:* B5. *Say clearly:* DerSimonian-Laird is the teaching formula, REML the real one.

**B7. Likelihood ratios (Callisto 2).** *Maths:* LR+ = sensitivity/(1 − specificity), LR− = (1 − sensitivity)/specificity. Odds after = odds before × LR. For the flu test (60%, 98%): LR+ 30, LR− 0.41. Before 30%: after a positive test 92.8%, after a negative one 14.9%. *Clinical example:* the flu test in winter and summer. *Demo:* one bar before, one after. *Before:* Venus 3, Callisto 1.

**B8. Bayes with numbers (Io 1 and 4).** *Maths:* posterior ∝ likelihood × prior. For two bells: precision = 1/SD², and precisions add up. Prior 0 (SD 2), data 3 (SE 1): average 2.4, SD 0.89. *Clinical example:* a small trial with a surprising result. *Demo:* the board exists; add the steps. *Before:* B4, because it’s the same weighting.

**Smaller additions:** quartile methods and n − 1 (Mars), Holm and false discovery rate (Saturn 7), interval for the NNT (Venus 5), indirect comparison and its variance (Ganymede 1), optimal information size (Ceres 3), domains of QUADAS-3 (Pluto 8).

## Phase C: laboratories

The rule for all: guess first, then change something, then see what changed and why, then one question. Every calculation gets an R check before it goes in. Simulations use a fixed start number, so tests can repeat them.

| Lab | Goal: afterwards you can … | You change | Calculation | You see | Wrong idea it corrects | Question at the end | Today |
|---|---|---|---|---|---|---|---|
| 1 Sampling | say why averages of big groups jump less | n, shape of the data | repeated samples, SE = SD/√n | averages pile up as a bell | “More people make the SD smaller” | n × 4: what happens to the SE? | only a slider |
| 2 Coverage | say what the 95% belongs to | n, level | 100 intervals, count the hits | misses light up | “The truth is in here with 95%” | Which of these 100 is right? | nothing |
| 3 p-value | say what p depends on | real effect (also 0), n | repeated trials, share below 0.05 | histogram of p, flat without an effect | “p is the chance that it’s luck” | No effect: how many of 100 are below 0.05? | one board |
| 4 Power | plan a size | effect, SD, n, level | power with t | two bells and two areas | “No significance = no effect” | Halve the effect: how many people? | slider |
| 5 Many tests | explain why you fix one main outcome | number of tests, correction | 1 − 0.95ⁿ; Bonferroni, Holm | false alarms among 20 tests | “One of 20 is a discovery” | What does Holm change? | slider |
| 6 Diagnosis | turn a test result into a chance | sensitivity, specificity, share of ill people | PPV, NPV, LR | 1,000 people in four colours | “95% sensitive = 95% ill” | Same test in summer? | PPV only |
| 7 Survival | read a curve with people who leave | events, times, who leaves | Kaplan-Meier, log-rank | stairs drop, people at risk shrink | “Those who leave are healthy” | When is the end of the curve unsure? | drawing |
| 8 Random effects | explain what the diamond estimates | average, tau, k, sizes | REML, Hartung-Knapp | true and seen effects, one below the other | “Random effects repair bad studies” | Which line shrinks with more studies? | fixed boards |
| 9 Heterogeneity | tell I² and tau² apart | tau, study size, k | Q, I², tau², prediction interval | tau stays, I² moves | “I² = 80% means very different effects” | Which one says how big? | labels |
| 10 Publication bias | see how a filter makes a wrong effect | true effect, strength of the filter, real differences | simulated trials, Egger, trim and fill | hidden trials turn grey | “Lopsided = publication bias” | Lopsided without a filter: why? | fixed funnels |
| 11 Bayes | update a belief | prior, data | precision weighting | three hills | “The prior decides everything” | When does the prior not matter? | **exists**, needs steps |
| 12 GRADE | give reasons for a level | five reasons, for one case | no score; compares your reasons with a model answer | a written profile | “GRADE is adding points” | Two people disagree: who’s right? | tables |
| 13 Calibration | judge a risk score | slope, start, share of ill people | calibration line, AUC, Brier | order stays, line moves | “High AUC = right risks” | AUC 0.85, all risks doubled: use it? | drawing |

Interpretation and explanation stand next to each board, as in the lessons. Lab 12 needs experts for the model answer.

## Phase D: pathways for advanced learners

They get their own area, apart from the 138 lessons, so lesson numbers and progress don’t change. Each one starts with a short test of what you need.

| Pathway | Content | You need before | Who must check it |
|---|---|---|---|
| **1 Advanced synthesis** | network meta-analysis with a calculated loop; patient data in one and two stages; dose-response with splines; multilevel and multivariate models; living reviews | Jupiter, Neptune, Rimal, Ganymede, B4 to B6 | statistician for meta-analysis |
| **2 Prediction models** | diagnostic, prognostic, predictive; building a model; overfitting and shrinkage; missing data; internal, external and temporal validation; discrimination, calibration, Brier score; decision curves; PROBAST+AI | Saturn 9 and 10, Callisto, lab 13 | expert for prediction models, doctor |
| **3 Cause and effect** | confounding; DAGs; mediation; colliders; selection bias; target trial; instrumental variables; difference-in-differences | Earth 2, Saturn 9, Pluto 7 | epidemiologist |
| **4 AI in research** | screening with AI and how to measure it (recall, workload); checking extracted data; support for risk of bias; data leakage; validation on new data; repeatability; people decide | Europa 9, Callisto 1 to 3, pathway 2 | information specialist, expert for machine learning |

Start with pathway 2. The course has only one lesson on it, and the methods have changed most.

## Rules for everything new

- The easy story stays the first layer. Depth is behind a click.
- No new number without a line in the R check.
- No tool is “taught” because its name appears.
- No clinical example goes live as “realistic” without a doctor.
- Lesson numbers and planet names never change.
