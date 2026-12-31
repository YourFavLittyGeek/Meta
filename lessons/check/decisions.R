# The numbers in docs/STATSGALAXY_SCIENTIFIC_DECISIONS.md and docs/STATSGALAXY_PHASE_ROADMAP.md
# Rscript lessons/check/decisions.R boards.json   (boards.json is written by dump.ts)
suppressMessages({ library(metafor); library(jsonlite) })
boards <- fromJSON(commandArgs(TRUE)[1], simplifyVector = FALSE)
say <- function(...) cat(sprintf(...), "\n", sep = "")

say("## 1 Prediction interval, same studies, four ways (Neptune 5)")
for (b in Filter(function(b) startsWith(b$id, "neptune/5") && b$kind == "forest", boards)) {
  d <- if (is.null(b$board)) b else b$board; r <- d$rows; lg <- isTRUE(d$log); f <- if (lg) log else identity; g <- if (lg) exp else identity
  y <- f(sapply(r, `[[`, 2)); se <- (f(sapply(r, `[[`, 4)) - f(sapply(r, `[[`, 3))) / 3.92; k <- length(y)
  m <- rma(y, sei = se, method = "REML"); h <- rma(y, sei = se, method = "REML", test = "knha")
  pi <- function(q, s) sprintf("%.2f to %.2f", g(m$b[1] - q * sqrt(m$tau2 + s^2)), g(m$b[1] + q * sqrt(m$tau2 + s^2)))
  say("%s: k %d, mean %.2f, tau2 %.4f | t k-1: %s | t k-2: %s | normal: %s | t k-1 with Hartung-Knapp SE: %s", b$id, k, g(m$b[1]), m$tau2, pi(qt(.975, k - 1), m$se), pi(qt(.975, k - 2), m$se), pi(qnorm(.975), m$se), pi(qt(.975, k - 1), h$se)) }

say("## 2 Studies with zero events in both groups")
ev <- data.frame(a = c(3, 5, 2, 0, 0), n1 = c(120, 200, 90, 100, 300), c = c(8, 11, 6, 0, 0), n2 = c(118, 200, 92, 100, 300)); two <- 1:3
mh <- function(d, ...) rma.mh(ai = a, n1i = n1, ci = c, n2i = n2, data = d, ...)
p <- function(n, m, t = exp) say("%s: %.3f (%.3f to %.3f)", n, t(m$b[1]), t(m$ci.lb), t(m$ci.ub))
p("RR, Mantel-Haenszel, without them", mh(ev[two, ], measure = "RR")); p("RR, Mantel-Haenszel, all five given (left out by the method)", mh(ev, measure = "RR"))
p("RR, 0.5 added to every table", rma(measure = "RR", ai = a, n1i = n1, ci = c, n2i = n2, data = ev, method = "EE", to = "all", drop00 = FALSE))
p("Risk difference, without them", mh(ev[two, ], measure = "RD"), identity); p("Risk difference, with them", mh(ev, measure = "RD"), identity)
say("Upper 95%% limit for 0 of 100: %.3f; 0 of 300: %.4f", binom.test(0, 100)$conf.int[2], binom.test(0, 300)$conf.int[2])

say("## 4 Fragility index, four tests")
tests <- list(Fisher = function(m) fisher.test(m)$p.value, "chi2" = function(m) suppressWarnings(chisq.test(m, correct = FALSE)$p.value), "chi2 with correction" = function(m) suppressWarnings(chisq.test(m)$p.value))
for (e in list(c(3, 30, 11, 30), c(8, 100, 45, 100))) for (n in names(tests)) { t <- function(a) tests[[n]](matrix(c(a, e[2] - a, e[3], e[4] - e[3]), 2)); ps <- sapply(e[1]:e[3], t); say("%d/%d v %d/%d, %s: p = %.4f, index %s", e[1], e[2], e[3], e[4], n, ps[1], if (ps[1] >= .05) "0, not significant at the start" else which(ps >= .05)[1] - 1) }
for (n in c(100, 1000, 10000)) { a <- round(.10 * n); c <- a; while (fisher.test(matrix(c(a, n - a, c, n - c), 2))$p.value >= .04) c <- c + 1; i <- a; while (fisher.test(matrix(c(i, n - i, c, n - c), 2))$p.value < .05) i <- i + 1; say("p just below 0.04, %d per group, %d v %d events: index %d", n, a, c, i - a) }

say("## Worked numbers for Phase B")
say("SE: 12/sqrt(36) = %.0f. CI: 1.2 +- 1.96 x 0.4 = %.2f to %.2f. z = 3, p = %.4f", 12 / 6, 1.2 - 1.96 * .4, 1.2 + 1.96 * .4, 2 * pnorm(-3))
for (m in c("RR", "OR")) { e <- escalc(m, ai = 10, n1i = 200, ci = 20, n2i = 200); say("%s 10/200 v 20/200: %.3f, SE of log %.4f, %.2f to %.2f", m, exp(e$yi), sqrt(e$vi), exp(e$yi - 1.96 * sqrt(e$vi)), exp(e$yi + 1.96 * sqrt(e$vi))) }
y <- c(-.4, -.1, -.6, 0); s <- c(.15, .10, .20, .12); fe <- rma(y, sei = s, method = "EE"); dl <- rma(y, sei = s, method = "DL"); re <- rma(y, sei = s, method = "REML")
say("weights 1/SE2: %s -> %s %%", paste(round(1 / s^2, 1), collapse = ", "), paste(round(weights(fe), 1), collapse = ", "))
say("fixed %.3f, Q %.2f, df 3, I2 %.1f %%, C %.1f, tau2 DL %.4f, REML %.4f, random %.3f (SE %.3f), PI k-1 %.2f to %.2f", fe$b, fe$QE, 100 * (fe$QE - 3) / fe$QE, sum(1 / s^2) - sum(1 / s^4) / sum(1 / s^2), dl$tau2, re$tau2, re$b, re$se, re$b - qt(.975, 3) * sqrt(re$tau2 + re$se^2), re$b + qt(.975, 3) * sqrt(re$tau2 + re$se^2))
o <- .3 / .7 * c(.6 / .02, .4 / .98); say("LR+ %.0f, LR- %.3f; before 30 %%: after a positive test %.1f %%, after a negative one %.1f %%", .6 / .02, .4 / .98, 100 * o[1] / (1 + o[1]), 100 * o[2] / (1 + o[2]))
say("Bayes: prior 0 (SD 2), data 3 (SE 1): mean %.2f, SD %.3f", (3 / 1) / (1 / 4 + 1), sqrt(1 / (1 / 4 + 1)))
say("R %s, metafor %s", getRversion(), packageVersion("metafor"))
