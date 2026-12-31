# Stats Galaxy: numbers checked a second time

Date: 2026-12-31.

**Who checked this.** An AI assistant (Claude). The same assistant also made the 199 changes, so this is a second, critical look, but **not a truly independent one**. No statistician, no doctor and no teacher has reviewed it.

**Result:** 828 values, 0 differences. Before this audit it was 543 values. New: Bayes, cut-off, curves, bell shares, Fisher’s test and every “leave one study out”.

Each value is calculated by the app’s own code (TypeScript) and again in R, with different code. Input, result and formula of every value stand in [STATSGALAXY_CALCULATION_AUDIT.csv](STATSGALAXY_CALCULATION_AUDIT.csv).

## Do it yourself

```bash
node --experimental-strip-types lessons/check/dump.ts > boards.json
LC_ALL=C.UTF-8 Rscript lessons/check/recalculate.R boards.json docs/STATSGALAXY_CALCULATION_AUDIT.csv
node --experimental-strip-types lessons/check/edges.ts
Rscript lessons/check/decisions.R boards.json
```

Software: R 4.3.3, metafor 4.4.0, Node 22.24.0. Tolerance: 0.002, or 0.2% for values above 1. Printed p-values must be the same text.

## Formulas

| What | Formula or method in the app | Checked in R with |
|---|---|---|
| Mean, SD, quartiles | sum/n; n − 1; quartiles as in R type 7 and Excel | R `mean`, `sd`, `quantile(type = 7)` |
| Bell: z and share | z = (x − mean)/SD; area under the normal curve | `pnorm` |
| p-values for counts | exact binomial, one or two sides | `binom.test` |
| RR, OR, RD, NNT | from the 2×2 table; NNT = 1/difference, rounded up | own R code |
| Chi² test | no continuity correction | `chisq.test(correct = FALSE)` |
| Fisher’s test (new) | two sides, all tables that are as unlikely or less likely | `fisher.test` |
| Pooled effect | weights 1/SE² or 1/(SE² + tau²); REML; interval ± 1.96 SE | `metafor::rma` |
| Q, I² | I² = (Q − df)/Q, never below 0 | `rma`, own formula |
| Prediction interval | mean ± t(k − 1) × √(tau² + SE²) | own R code |
| Leave one out (new) | each study taken out, everything calculated again | `rma` on the rest |
| Funnel | Egger’s regression; trim and fill (L0) | `regtest`, `trimfill` |
| Weighted line | weighted least squares | `lm(weights)` |
| Bayes (new) | precision-weighted average of two bells | numerical, on a grid of 600,001 points |
| Cut-off, AUC (new) | two normal curves | `pnorm`, `integrate` |
| Curves (new) | value read from the line or the stairs | `approx` |
| PPV, power, design effect, rate, per 1,000, kappa | see `sums.ts` | own R code |

## Boards

| Board | How many | Values from R |
|---|---|---|
| bars | 10 | – |
| bayes | 7 | 7 |
| bell | 7 | 5 |
| calc | 13 | 13 |
| cards | 48 | – |
| cutoff | 4 | 4 |
| dots | 17 | 17 |
| faces | 5 | – |
| flow | 20 | – |
| forest | 47 | 30 |
| funnel | 14 | 14 |
| histogram | 2 | – |
| net | 7 | – |
| people | 16 | 10 |
| plot | 24 | 15 |
| scale | 8 | – |
| sort | 35 | – |
| table | 49 | – |
| venn | 5 | – |

Boards without R values (bars, cards, faces, flow, histogram, net, scale, sort, table, venn) show words, pictures or given numbers and don’t calculate statistics. They were checked by reading and by playing. “Faces” shows a mean, with the same function that is checked on the dots boards. “Histogram” counts how many values fall into each bar.

## Extreme and impossible inputs

`edges.ts` tries 21 places on every slider in all combinations, all 130 tables of a 12 against 9 trial, and special cases. Results now: no NaN, no infinity, no percentage outside 0 to 100.

| Case | Expected | Result |
|---|---|---|
| No events in both groups | no ratio, “nothing to test” | as expected |
| No difference | NNT: “no difference” | as expected |
| More than 1,000 in 1,000 | “not possible” | as expected |
| Kappa: agreement 0, luck 90 | can’t happen | **was −9.00**, fixed |
| Bus of 50, 40 people in all | can’t be set | **was possible**, fixed |
| z of 3 or more | never “100 of 100” | **was shown**, fixed |
| Two studies | no prediction interval | as expected |
| Studies that agree completely | tau² = 0, I² = 0 | as expected |
| Very strong data or a very strong prior | the stronger one wins | as expected |
| Cut-off very low or very high | sensitivity or specificity 100% | as expected |

**Limit for kappa.** With two people, yes or no, and an agreement of P, luck can only lie between (1 − (1 − P)²)/2 and (1 + P²)/2. This was confirmed with a search over all 2×2 tables.

## Would the tests notice a mistake?

Seven mistakes were put into a copy of the code, one at a time. The tests failed each time: 1.645 instead of 1.96; k − 2 instead of k − 1; Fisher’s test with one table only; SD instead of variance in Bayes; sensitivity and specificity swapped; stairs read as a slope; kappa without its limit.

## Single claims in the text

| Change | Lesson | Calculation |
|---|---|---|
| A006 | Mercury 3 | 1-0.95^20 = 0.642 |
| A034 | Mars 5 | normal: within 1 SD = 0.683 |
| A035 | Mars 5 | largest SD/mean of a symmetric distribution on 0..2m: two points 0 and 2m, SD/mean = 1.00 |
| A039 | Mars 6 | normal: outside 2 SD = 0.0455 |
| A040 | Mars 6 | normal: within 2 SD = 0.9545 |
| A050 | Saturn 4 | exact binomial, 12 of 20, p=.5, two-sided = 0.503 |
| A051 | Saturn 4 | exact binomial, 4 or more of 14, p=3/14 = 0.352; SD = 1.54 |
| A057 | Saturn 4 | SD 2, 0.1 points, 20,000 people: p = 0.0004; SD 2.5, 1.6 points, 30 people: p = 0.09 |
| A065 | Saturn 7 | 1-0.95^20 = 0.642 |
| A066 | Saturn 7 | 1-0.95^30 = 0.785 |
| A072 | Venus 5 | 1/(0.10-0.05) = 20 |
| A074 | Venus 6 | 10/10 = 1 per year; 5/1 = 5 per year |
| A105 | Pluto 10 | B and C pooled: 0.93 (0.80 to 1.09) |
| A113 | Jupiter 9 | 0.95^30 = 0.215 |
| A120 | Neptune 3 | (Q-df)/Q with Q=12, df=3: 0.75 |
| A149 | Uranus 7 | 40 + 60/4 = 55 |
| A150 | Uranus 7 | 15 x 4 = 60 baked, 45 inside |
| A153 | Rimal 2 | 45/60 = 0.75, 16/30 = 0.53 |
| A159 | Rimal 6 | Fisher p: 3/30 v 11/30 = 0.0303, 4/30 = 0.0716; chi2: 4/30 = 0.0369, 5/30 = 0.0798 |
| A164 | Callisto 1 | PPV at 30%: 0.928; at 1%: 0.233; NPV at 30%: 0.851 |
| A179 | Io 6 | P(RR<1) from 0.75 (0.55 to 1.02), normal on the log scale: 0.966 |
| A184 | Ceres 3 | 4/SE^2 for 0.80 (0.45 to 1.42) = 47 events |
| A186 | Ceres 4 | 40/1000 x (1-0.75) = 10 fewer |
| A187 | Ceres 4 | 200/1000 x (1-0.75) = 50 fewer |

## Simplifications that stay

- Pooled intervals on the forest boards use ± 1.96 SE, not Hartung-Knapp. Jupiter 8 explains the difference.
- The study’s SE is calculated back from its printed interval. Rounding can move the last digit.
- The power board uses the bell, not the t distribution. With very few people, it shows a little too much power.
- Meta-regression is a weighted line without the remaining differences between studies. The board says so.
- Egger’s test can’t be calculated if all studies have exactly the same SE. No lesson has such data.
