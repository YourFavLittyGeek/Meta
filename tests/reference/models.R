# Regenerates models_net.json, models_several.json and models_dose.json (needs netmeta, metafor, dosresmeta, jsonlite):
#   for p in net several dose; do Rscript tests/reference/models.R $p > tests/reference/models_$p.json; done
.libPaths(c(path.expand("~/Rlib3"), .libPaths(), path.expand("~/Rlib"))); suppressMessages({library(netmeta); library(metafor); library(dosresmeta); library(jsonlite)}); set.seed(5)
tight <- list(rel.tol = 1e-12); part <- commandArgs(TRUE)[1]; net <- list(); more <- list(); dose <- list(); out <- NULL; nn <- function(x) unname(as.numeric(x))
net_row <- function(p, sm) {
  m <- netmeta(p, common = FALSE, method.tau = "REML", tol.multiarm = 1e-3, tol.multiarm.se = 1e-2); d <- decomp.design(m); s <- netsplit(m)
  list(sm = sm, trts = m$trts, te = unname(m$TE.random), se = unname(m$seTE.random), tau = m$tau, q = m$Q, df = m$df.Q, i2 = m$I2, qh = m$Q.heterogeneity, dfh = m$df.Q.heterogeneity,
    qi = m$Q.inconsistency, dfi = m$df.Q.inconsistency, score = nn(netrank(m, small.values = "undesirable")$ranking.random[m$trts]),
    split = list(cmp = s$comparison, k = nn(s$k), direct = nn(s$direct.random$TE), sed = nn(s$direct.random$seTE), ind = nn(s$indirect.random$TE), sei = nn(s$indirect.random$seTE), p = nn(s$compare.random$p)))
}
if (part == "net") {
for (i in 1:20) {
  nt <- sample(3:6, 1); tr <- LETTERS[1:nt]; k <- sample(6:16, 1); multi <- i %% 2 == 0; eff <- c(0, rnorm(nt - 1, 0, .5)); tau <- sample(c(0, .15, .4), 1); d <- NULL
  repeat { arms <- lapply(1:k, function(j) sort(sample(nt, if (multi && runif(1) < .3) 3 else 2)))
    con <- diag(nt); for (a in arms) con[a, a] <- 1; for (z in 1:5) con <- (con %*% con > 0) * 1; if (all(con > 0)) break }
  for (j in 1:k) { a <- arms[[j]]; n <- sample(40:300, length(a), TRUE); u <- rnorm(length(a), 0, tau / sqrt(2))
    if (i %% 3 == 0) d <- rbind(d, data.frame(study = paste0("S", j), t = tr[a], mean = round(rnorm(length(a), 10 + 3 * (eff[a] + u), 5 / sqrt(n)), 2), sd = round(runif(length(a), 4, 6), 2), n = n))
    else d <- rbind(d, data.frame(study = paste0("S", j), t = tr[a], e = rbinom(length(a), n, plogis(-1 + eff[a] + u)), n = n)) }
  sm <- if (i %% 3 == 0) "MD" else c("OR", "RR")[i %% 3]
  p <- suppressWarnings(if (sm == "MD") pairwise(t, mean = mean, sd = sd, n = n, studlab = study, data = d, sm = sm) else pairwise(t, event = e, n = n, studlab = study, data = d, sm = sm))
  net[[i]] <- c(list(arms = d), suppressWarnings(net_row(p, sm)))
}
data(smokingcessation); data(Senn2013)
p <- pairwise(list(treat1, treat2, treat3), event = list(event1, event2, event3), n = list(n1, n2, n3), data = smokingcessation, sm = "OR")
smoke <- c(list(raw = smokingcessation), net_row(p, "OR"))
senn <- Senn2013; m <- netmeta(TE, seTE, treat1, treat2, studlab, data = senn, sm = "MD", common = FALSE, method.tau = "REML")
senn <- list(raw = senn[, c("studlab", "treat1", "treat2", "TE", "seTE")], trts = m$trts, te = unname(m$TE.random), se = unname(m$seTE.random), tau = m$tau, q = m$Q, df = m$df.Q)
# netmeta takes a shortcut for tau when a study with three arms gives only comparisons, so tau comes from rma.mv() with the exact covariance
w <- Senn2013$studlab == "Willms1999"; d <- Senn2013[!(w & !(Senn2013$treat2 == "plac")), c("studlab", "treat1", "treat2", "TE", "seTE")]; v <- Senn2013$seTE[w]^2
V <- diag(d$seTE^2); j <- which(d$studlab == "Willms1999"); V[j[1], j[2]] <- V[j[2], j[1]] <- (v[2] + v[3] - v[1]) / 2
tr <- setdiff(sort(unique(c(d$treat1, d$treat2))), "plac"); X <- sapply(tr, function(t) (d$treat1 == t) - (d$treat2 == t)); d$id <- seq_len(nrow(d))
e <- rma.mv(TE, V, mods = X, intercept = FALSE, random = ~ factor(id) | studlab, rho = 0.5, data = d, control = list(rel.tol = 1e-10)); senn$exact <- list(tau = sqrt(e$tau2), trts = tr, b = nn(e$beta), se = nn(e$se))
out <- list(sets = net, smoke = smoke, senn = senn)
}
if (part == "several") {
for (i in 1:40) {
  m <- sample(4:20, 1); s <- rep(1:m, sample(1:5, m, TRUE)); if (length(s) == m) s <- c(s, 1); s <- sort(s); k <- length(s); rho <- c(0, .5, .8)[i %% 3 + 1]
  v <- runif(k, .01, .1); y <- .3 + rnorm(m, 0, c(0, .3)[i %% 2 + 1])[s] + rnorm(k, 0, sample(c(0, .15), 1)) + rnorm(k, 0, sqrt(v)); d <- data.frame(s = s, id = 1:k, y = y, v = v)
  V <- vcalc(v, cluster = s, obs = id, data = d, rho = rho); r <- rma.mv(y, V, random = ~ 1 | s / id, data = d, test = "t", dfs = "contain", control = list(rel.tol = 1e-10, iter.max = 1000, eval.max = 1000)); b <- robust(r, cluster = d$s)
  W <- solve(V); X <- model.matrix(r); P <- W - W %*% X %*% solve(t(X) %*% W %*% X) %*% t(X) %*% W; i2 <- 100 * r$sigma2 / (sum(r$sigma2) + (r$k - r$p) / sum(diag(P)))
  more[[i]] <- list(s = s, y = y, v = v, rho = rho, est = c(r$beta, r$se, r$ci.lb, r$ci.ub, r$pval), rob = c(b$se, b$ci.lb, b$ci.ub, b$pval), sigma2 = r$sigma2, i2 = i2, q = r$QE, qp = r$QEp, w = nn(weights(r, type = "rowsum")), ll = nn(logLik(r)))
}
out <- more
}
if (part == "dose") {
for (i in 1:24) {
  k <- sample(4:12, 1); type <- c("cc", "ci", "ir")[i %% 3 + 1]; d <- NULL; tau <- c(0, .03)[i %% 2 + 1]
  for (j in 1:k) { g <- sample(3:5, 1); ds <- round(sort(c(runif(1, 0, 2), cumsum(runif(g - 1, 1.5, 5)) + 2)), 1); n <- sample(300:2000, g, TRUE); if (type == "ir") n <- n * 5
    b <- rnorm(1, .08, tau); pr <- .05 * exp(b * ds); a <- if (type == "cc") rbinom(g, n, .3 * exp(b * ds) / (.7 + .3 * exp(b * ds))) else rpois(g, n * pmin(.8, pr)) + 1; a <- pmin(a, n - 1)
    lr <- if (type == "cc") log(a / (n - a)) - log(a[1] / (n[1] - a[1])) else log(a / n) - log(a[1] / n[1]); vv <- if (type == "cc") 1 / a + 1 / (n - a) else if (type == "ci") 1 / a - 1 / n else 1 / a
    lr <- lr + c(0, rnorm(g - 1, 0, .03)); d <- rbind(d, data.frame(id = j, type = type, dose = ds, cases = a, n = n, logrr = lr, se = c(NA, sqrt(vv[-1] + vv[1]) * 1.05))) }
  row <- function(f, name) tryCatch(suppressWarnings({ r <- dosresmeta(f, id = id, type = type, se = se, cases = cases, n = n, data = d, proc = "1stage", control = list(reltol = 1e-12, maxit = 500))
    list(b = nn(coef(r)), cov = unname(as.matrix(vcov(r))), psi = unname(as.matrix(r$Psi)), ll = nn(logLik(r))) }), error = function(e) NULL)
  kn <- quantile(d$dose, c(.1, .5, .9)); rc <- function(x) { a <- kn[1]; b <- kn[2]; c <- kn[3]; q <- function(v) pmax(v, 0)^3; (q(x - a) - q(x - b) * (c - a) / (c - b) + q(x - c) * (b - a) / (c - b)) / (c - a)^2 }
  d$d2 <- rc(d$dose); cv <- with(d[d$id == 1, ], covar.logrr(cases = cases, n = n, y = logrr, v = se^2, type = type[1]))
  dose[[i]] <- list(type = type, rows = d[, c("id", "dose", "cases", "n", "logrr", "se")], cov1 = unname(cv), knots = nn(kn), linear = row(logrr ~ dose), spline = row(logrr ~ dose + d2))
}
out <- dose
}
cat(toJSON(out, digits = 10, auto_unbox = TRUE, na = "null", null = "null"))
