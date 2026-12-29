# Regenerates single_arm_metafor.json (needs metafor, lme4, jsonlite):
#   Rscript tests/reference/single_arm_metafor.R > tests/reference/single_arm_metafor.json
suppressMessages({library(metafor); library(jsonlite)})
# The prediction interval with k - 1 degrees of freedom, as in the Cochrane Handbook. metafor has it only for test = "knha"
pi_of <- function(r, show = function(x) x) {
  half <- qt(.975, r$k - 1) * sqrt(r$tau2 + r$se^2)
  list(pi.lb = show(c(r$b) - half), pi.ub = show(c(r$b) + half))
}
with_pi <- function(p, more) { list(pred = p$pred, ci.lb = p$ci.lb, ci.ub = p$ci.ub, pi.lb = more$pi.lb, pi.ub = more$pi.ub) }
sets <- list(
  heterogeneous = list(xi = c(0, 3, 12, 45, 7, 20, 1, 88), ni = c(25, 40, 60, 150, 90, 55, 30, 400)),
  homogeneous   = list(xi = c(10, 21, 29, 41, 52), ni = c(100, 200, 300, 400, 500))
)
row <- function(est, se, tau2, p) list(est = est, se = se, tau2 = tau2, ci = c(p$ci.lb, p$ci.ub), pi = c(p$pi.lb, p$pi.ub), pred = p$pred)
prop <- lapply(sets, function(d) {
  g <- rma.glmm(measure = "PLO", xi = d$xi, ni = d$ni, nAGQ = 15)
  tq <- qt(.975, length(d$xi) - 1) * sqrt(g$se^2 + g$tau2)
  gl <- row(c(g$b), g$se, g$tau2, list(pred = plogis(c(g$b)), ci.lb = plogis(g$ci.lb), ci.ub = plogis(g$ci.ub),
                                       pi.lb = plogis(c(g$b) - tq), pi.ub = plogis(c(g$b) + tq)))
  r <- rma(measure = "PLO", xi = d$xi, ni = d$ni, method = "REML")
  f <- rma(measure = "PFT", xi = d$xi, ni = d$ni, method = "REML")
  pf <- with_pi(predict(f, transf = transf.ipft.hm, targs = list(ni = d$ni)), pi_of(f, function(x) transf.ipft.hm(x, targs = list(ni = d$ni))))
  list(xi = d$xi, ni = d$ni, glmm = gl,
       logit = row(c(r$b), r$se, r$tau2, with_pi(predict(r, transf = transf.ilogit), pi_of(r, plogis))),
       ft = row(c(f$b), f$se, f$tau2, pf))
})
m <- list(mi = c(12.1, 14.3, 9.8, 13.0), sdi = c(3, 4, 2.5, 3.6), ni = c(40, 25, 60, 33))
r <- rma(measure = "MN", mi = m$mi, sdi = m$sdi, ni = m$ni, method = "REML")
cat(toJSON(list(proportions = prop, mean = c(m, list(reml = row(c(r$b), r$se, r$tau2, with_pi(predict(r), pi_of(r)))))),
           digits = 10, auto_unbox = TRUE, pretty = TRUE), "\n")
