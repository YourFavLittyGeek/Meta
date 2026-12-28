# Regenerates rates_metafor.json (needs metafor, jsonlite): Rscript tests/reference/rates_metafor.R > tests/reference/rates_metafor.json
.libPaths(c(.libPaths(), path.expand("~/Rlib"))); suppressMessages({library(metafor); library(jsonlite)}); set.seed(62)
one <- function(a, t1, c, t2, i) {
  method <- c("REML", "DL", "FE")[i %% 3 + 1]; test <- if (method == "FE" || i %% 2) "z" else "knha"; ctl <- list(threshold = 1e-10, maxiter = 5000, stepadj = .5)
  d <- escalc("IRR", x1i=a, t1i=t1, x2i=c, t2i=t2, add=.5, to="only0"); r <- rma(yi, vi, data=d, method=method, test=test, control=ctl)
  e <- escalc("IRLN", xi=a, ti=t1/1000, add=.5, to="only0"); s <- rma(yi, vi, data=e, method=method, test=test, control=ctl)
  get <- function(x) c(x$beta, x$ci.lb, x$ci.ub, x$tau2, x$QE)
  list(a=a, t1=t1, c=c, t2=t2, method=method, test=test, ratio=get(r), p=r$pval, rate=get(s))
}
sets <- lapply(1:200, function(i) {
  k <- sample(3:20, 1); t1 <- round(runif(k, 20, 4000), 1); t2 <- round(t1 * runif(k, .6, 1.5), 1); m <- exp(rnorm(k, log(sample(c(.002, .02, .2), 1)), .5))
  a <- rpois(k, t1 * m * exp(rnorm(k, -.3, sample(c(0, .4), 1)))); c <- rpois(k, t2 * m); keep <- a + c > 0
  if (sum(keep) < 3) { a <- a + 1; keep <- rep(TRUE, k) }
  one(a[keep], t1[keep], c[keep], t2[keep], i)
})
h <- dat.hart1999; n <- dat.nielweise2008
published <- list(hart1999=one(h$x1i, h$t1i, h$x2i, h$t2i, 3), nielweise2008=one(n$x1i, n$t1i, n$x2i, n$t2i, 3))
cat(toJSON(list(sets=sets, published=published), digits=12, auto_unbox=TRUE))
