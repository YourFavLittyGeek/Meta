# Regenerates further_metafor.json (needs metafor, meta, jsonlite):
#   Rscript tests/reference/further_metafor.R > tests/reference/further_metafor.json
.libPaths(c(path.expand("~/Rlib3"), .libPaths(), path.expand("~/Rlib"))); suppressMessages({library(metafor); library(meta); library(jsonlite)}); set.seed(61)
sets <- list()
for (i in 1:200) {
  k <- sample(10:30, 1); n1 <- sample(20:400, k, TRUE); n2 <- pmax(10, round(n1 * runif(k, .7, 1.4)))
  p <- plogis(rnorm(k, -1.2, .7)); th <- rnorm(k, -.3, sample(c(0, .2, .5), 1))
  a <- rbinom(k, n1, plogis(qlogis(p) + th)); c <- rbinom(k, n2, p)
  keep <- a + c > 0 & a + c < n1 + n2; a <- a[keep]; c <- c[keep]; n1 <- n1[keep]; n2 <- n2[keep]; k <- length(a)
  z <- a == 0 | c == 0 | a == n1 | c == n2; f <- ifelse(z, .5, 0)
  yi <- log((a+f)*(n2-c+f)/((n1-a+f)*(c+f))); vi <- 1/(a+f)+1/(n1-a+f)+1/(c+f)+1/(n2-c+f)
  year <- sample(1995:2024, k, TRUE); age <- round(rnorm(k, 60, 8), 1); g <- sample(c("Asia","Europe","USA"), k, TRUE); g[1:3] <- c("Asia","Europe","USA")
  method <- c("REML","DL","FE")[i %% 3 + 1]; test <- if (method == "FE" || i %% 2) "z" else "knha"
  m <- metabin(a, n1, c, n2, sm = "OR", method = "Inverse", method.incr = "only0")
  h <- metabias(m, method.bias = "Harbord", k.min = 3); q <- metabias(m, method.bias = "Peters", k.min = 3)
  r <- rma(yi, vi, method = method, test = test, control = list(threshold = 1e-10, maxiter = 5000)); inf <- influence(r)
  o <- order(year, seq_len(k)); cu <- cumul(rma(yi[o], vi[o], method = method, test = test, control = list(threshold = 1e-10, maxiter = 5000)))
  rm <- if (method == "FE") "REML" else method
  mods <- list(~ year, ~ age + g, ~ g)[[i %% 3 + 1]]
  x <- rma(yi, vi, mods = mods, method = rm, test = "knha", control = list(threshold = 1e-10, maxiter = 5000))
  sets[[i]] <- list(a=a, n1=n1, c=c, n2=n2, year=year, age=age, g=g, method=method, test=test,
    harbord=c(h$statistic, h$p.value), peters=c(q$statistic, q$p.value),
    influence=sapply(c("rstudent","dffits","cook.d","cov.r","tau2.del","QE.del","weight"), function(n) as.numeric(unclass(inf$inf)[[n]]), simplify=FALSE), marked=as.logical(inf$is.infl), tau2=r$tau2,
    cumul=list(b=cu$estimate, lo=cu$ci.lb, hi=cu$ci.ub),
    reg=list(which=i %% 3 + 1, b=as.numeric(x$beta), se=x$se, p=x$pval, f=x$QM, fp=x$QMp, tau2=x$tau2, r2=if (is.null(x$R2)) NA else x$R2, q=x$QE, qp=x$QEp))
}
cat(toJSON(sets, digits = 12, auto_unbox = TRUE, na = "null"))
