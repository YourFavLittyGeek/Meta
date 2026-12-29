# Made-up trials whose hazard ratio is known, with the curves and numbers at risk as a figure would show them, and Cox models with ties.
# Rscript figures_survival.R figures_survival.json
library(survival); library(jsonlite)
set.seed(11); out <- list()
for (i in 1:12) {
  n <- c(60, 120, 250, 500)[i %% 4 + 1]; hr <- runif(1, .45, 1.4); h <- runif(1, .02, .08)
  mk <- function(rate) { t <- rexp(n, rate); c <- runif(n, 10, 60); data.frame(t = pmin(t, c, 36), e = t <= c & t <= 36) }
  a <- mk(h * hr); b <- mk(h); s <- summary(coxph(Surv(t, e) ~ g, rbind(cbind(a, g = 1), cbind(b, g = 0))))$coef
  arm <- function(x) {
    g <- seq(0, 36, by = .75); r <- c(0, 6, 12, 18, 24, 30)
    list(t = g, s = round(summary(survfit(Surv(t, e) ~ 1, x), times = g, extend = TRUE)$surv + rnorm(length(g), 0, .002), 4), rt = r, rn = sapply(r, function(q) sum(x$t >= q)), ev = sum(x$e))
  }
  out[[i]] <- list(n = n, b = unname(s[1]), se = unname(s[3]), a = arm(a), c = arm(b))
}
x <- data.frame(t = round(rexp(80, .1)) + 1, e = rbinom(80, 1, .7), g = rep(0:1, 40)); m <- coxph(Surv(t, e) ~ g, x)
write_json(list(sim = out, tie = list(t = x$t, e = x$e, g = x$g, b = unname(coef(m)), se = sqrt(vcov(m)[1, 1]))), commandArgs(TRUE)[1], auto_unbox = TRUE, digits = 10)
