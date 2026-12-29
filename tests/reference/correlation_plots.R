# Regenerates correlation_plots.json (needs metafor, jsonlite):
#   Rscript tests/reference/correlation_plots.R > tests/reference/correlation_plots.json
.libPaths(c(path.expand("~/Rlib3"), .libPaths(), path.expand("~/Rlib"))); suppressMessages({library(metafor); library(jsonlite)}); set.seed(77)
pdf(NULL); sets <- list(); tight <- list(threshold = 1e-10, maxiter = 5000)
for (i in 1:90) {
  k <- sample(4:25, 1); method <- c("REML", "DL", "FE")[i %% 3 + 1]; test <- if (method == "FE" || i %% 2) "z" else "knha"
  n <- sample(8:400, k, TRUE); r <- round(pmin(.97, pmax(-.97, tanh(rnorm(k, .35, .2) + rnorm(k, 0, 1 / sqrt(n - 3))))), 3)
  d <- escalc(measure = "ZCOR", ri = r, ni = n); m <- rma(yi, vi, data = d, method = method, test = test, control = tight)
  p <- predict(m, transf = transf.ztor); b <- baujat(m); g <- radial(m); f <- if (k >= 10 && method != "FE") trimfill(m, estimator = "L0") else NULL
  n1 <- sample(30:300, k, TRUE); n2 <- sample(30:300, k, TRUE); e1 <- pmin(n1 - 1, pmax(1, rbinom(k, n1, .2))); e2 <- pmin(n2 - 1, pmax(1, rbinom(k, n2, .3)))
  o <- rma(measure = c("OR", "RR", "RD")[i %% 2 + 1], ai = e1, n1i = n1, ci = e2, n2i = n2, method = method, test = test, control = tight, add = 0, to = "none")
  bo <- baujat(o); go <- radial(o)
  sets[[i]] <- list(method = method, test = test, r = r, n = n, est = c(p$pred, p$ci.lb, p$ci.ub), tau2 = m$tau2, p = m$pval, bx = b$x, by = b$y, gx = g$x, gy = g$y,
    fill = if (is.null(f)) NULL else list(k0 = f$k0, side = f$side, est = tanh(c(f$beta)), y = sort(as.numeric(f$yi))),
    n1 = n1, n2 = n2, e1 = e1, e2 = e2, measure = o$measure, obx = bo$x, oby = bo$y, ogx = go$x, ogy = go$y)
}
cat(toJSON(sets, digits = 12, auto_unbox = TRUE, null = "null"))
