# Regenerates two_arm_metafor.json (needs metafor, metadat, jsonlite):
#   Rscript tests/reference/two_arm_metafor.R > tests/reference/two_arm_metafor.json
suppressMessages({library(metafor); library(jsonlite)})
# The prediction interval with k - 1 degrees of freedom, as in the Cochrane Handbook. metafor has it only for test = "knha"
pi_of <- function(r, show = function(x) x) {
  half <- qt(.975, r$k - 1) * sqrt(r$tau2 + r$se^2)
  list(pi.lb = show(c(r$b) - half), pi.ub = show(c(r$b) + half))
}
fit <- function(res) {
  p <- if (res$method == "FE" || res$method == "EE") list(pi.lb = NULL, pi.ub = NULL) else pi_of(res)
  list(est = c(res$b), se = res$se, ci = c(res$ci.lb, res$ci.ub), p = res$pval, tau2 = res$tau2, q = res$QE, q_p = res$QEp, pi = c(p$pi.lb, p$pi.ub))
}
bias <- function(res) {
  t <- trimfill(res, estimator = "L0")
  # trimfill() drops test = "knha", so refit the filled data to get that interval
  if (res$test == "knha") t[c("ci.lb", "ci.ub")] <- rma(c(t$yi), t$vi, method = res$method, test = "knha")[c("ci.lb", "ci.ub")]
  e <- regtest(res, model = "lm")
  list(k0 = t$k0, side = t$side, est = c(t$b), ci = c(t$ci.lb, t$ci.ub), egger_p = e$pval)
}
all_fits <- function(d) {
  r <- function(method, test = "z") rma(yi, vi, data = d, method = method, test = test, control = list(threshold = 1e-10, maxiter = 1000))
  out <- list(FE = fit(r("FE")), DL = fit(r("DL")), REML = fit(r("REML")), REML_HK = fit(r("REML", "knha")), DL_HK = fit(r("DL", "knha")))
  if (nrow(d) >= 10) out$bias <- list(REML = bias(r("REML")), DL = bias(r("DL")), REML_HK = bias(r("REML", "knha")))
  out
}
bcg <- dat.bcg
two <- with(bcg, list(ai = tpos, n1i = tpos + tneg, ci = cpos, n2i = cpos + cneg))
zero <- list(ai = c(0, 4, 2, 7, 0), n1i = c(30, 52, 41, 90, 25), ci = c(3, 9, 0, 12, 0), n2i = c(31, 50, 40, 88, 24))
bin <- function(m, d, ...) all_fits(escalc(measure = m, ai = d$ai, n1i = d$n1i, ci = d$ci, n2i = d$n2i, ...))
con <- with(dat.normand1999, list(m1i = m1i, sd1i = sd1i, n1i = n1i, m2i = m2i, sd2i = sd2i, n2i = n2i))
cont <- function(m, ...) with(con, all_fits(escalc(measure = m, m1i = m1i, sd1i = sd1i, n1i = n1i, m2i = m2i, sd2i = sd2i, n2i = n2i, ...)))
hack <- dat.hackshaw1998
# A lopsided funnel, and its mirror image, so both sides are covered
skew <- data.frame(yi = c(.05, .1, .02, .12, .08, .3, .45, .6, .75, .9, 1.1, .25), vi = c(.01, .012, .015, .02, .03, .05, .08, .1, .14, .18, .25, .06))
mirror <- transform(skew, yi = -yi)
sub <- escalc(measure = "RR", ai = tpos, bi = tneg, ci = cpos, di = cneg, data = bcg)
parts <- lapply(split(sub, sub$alloc), function(d) rma(yi, vi, data = d, method = "REML", control = list(threshold = 1e-10, maxiter = 1000)))
between <- rma(sapply(parts, function(r) c(r$b)), sei = sapply(parts, function(r) r$se), method = "FE")
cat(toJSON(list(
  binary = c(two, list(alloc = bcg$alloc, OR = bin("OR", two), RR = bin("RR", two), RD = bin("RD", two), RR_between = list(q = between$QE, p = between$QEp))),
  zero_cells = c(zero, list(OR = bin("OR", zero, drop00 = TRUE))),
  continuous = c(con, list(MD = cont("MD"), HEDGES_G = cont("SMD"), SMD = cont("SMD", correct = FALSE))),
  hazard = list(hackshaw = c(list(yi = hack$yi, vi = hack$vi), all_fits(hack)), skew = c(as.list(skew), all_fits(skew)), mirror = c(as.list(mirror), all_fits(mirror)))
), digits = 12, auto_unbox = TRUE, pretty = TRUE), "\n")
