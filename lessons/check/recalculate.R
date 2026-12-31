# Works out every number on the calculating boards a second time, without the app's code,
# and compares. Needs R with metafor and jsonlite. From the main folder:
#   node --experimental-strip-types lessons/check/dump.ts > boards.json
#   Rscript lessons/check/recalculate.R boards.json docs/STATSGALAXY_CALCULATION_AUDIT.csv
suppressMessages({library(metafor); library(jsonlite)})
args <- commandArgs(TRUE); D <- fromJSON(args[1], simplifyVector = FALSE)
v <- function(l, i) sapply(l, function(q) q[[i]]); rows <- list()
fmt <- function(p) if (p < .001) "p < 0.001" else sprintf(if (p < .1) "p = %.3f" else "p = %.2f", p)
r0 <- function(x, d = 0) sub("-", "−", formatC(floor(x * 10^d + .5 + 1e-9) / 10^d, digits = d, format = "f"))
expected <- function(k, b) {
  if (k == "forest") {
    f <- if (isTRUE(b$log)) log else identity; g <- if (isTRUE(b$log)) exp else identity
    y <- f(v(b$rows, 2)); se <- (f(v(b$rows, 4)) - f(v(b$rows, 3))) / 3.92; n <- length(y); out <- list()
    for (m in if (isTRUE(b$models)) c("fixed", "random") else if (is.null(b$model)) "random" else b$model) {
      q <- rma(y, sei = se, method = if (m == "fixed") "EE" else "REML", control = list(maxiter = 10000, threshold = 1e-10))
      out[[paste(m, "estimate")]] <- g(q$b[1]); out[[paste(m, "low")]] <- g(q$ci.lb); out[[paste(m, "high")]] <- g(q$ci.ub)
      out$Q <- q$QE; out[["p for Q"]] <- q$QEp; out[["I2 %"]] <- max(0, (q$QE - n + 1) / q$QE) * 100
      if (m == "random") { out$tau2 <- q$tau2
        if (n > 2) { w <- qt(.975, n - 1) * sqrt(q$tau2 + q$se^2); out[["prediction low"]] <- g(q$b[1] - w); out[["prediction high"]] <- g(q$b[1] + w) } }
    }
    if (isTRUE(b$tap) && n > 2) for (i in 1:n) {
      q <- rma(y[-i], sei = se[-i], method = if (identical(b$model, "fixed")) "EE" else "REML", control = list(maxiter = 10000, threshold = 1e-10)); h <- paste("without", i)
      out[[paste(h, "estimate")]] <- g(q$b[1]); out[[paste(h, "low")]] <- g(q$ci.lb); out[[paste(h, "high")]] <- g(q$ci.ub); out[[paste(h, "I2 %")]] <- max(0, (q$QE - n + 2) / q$QE) * 100 }
    return(out)
  }
  if (k == "bayes") { # by brute force on a fine grid, not with the formula
    p <- unlist(b$prior); d <- unlist(b$data); x <- seq(min(p[1], d[1]) - 60, max(p[1], d[1]) + 60, length.out = 600001); h <- dnorm(x, p[1], p[2]) * dnorm(x, d[1], d[2]); h <- h / sum(h); m <- sum(x * h)
    return(c(list("now mean" = m, "now SD" = sqrt(sum((x - m)^2 * h))), if (!is.null(b$null)) list("chance above" = sum(h[x > b$null]))))
  }
  if (k == "cutoff") { w <- unlist(b$well); s <- unlist(b$sick)
    return(list(sens = pnorm(b$cut, s[1], s[2], lower.tail = FALSE), spec = pnorm(b$cut, w[1], w[2]), auc = integrate(function(x) dnorm(x, s[1], s[2]) * pnorm(x, w[1], w[2]), -Inf, Inf)$value)) }
  if (k == "plot" && !is.null(b$at)) { out <- list()
    for (l in Filter(function(l) !isTRUE(l$dash), b$lines)) { x <- v(l$pts, 1); y <- v(l$pts, 2); at <- c(start = b$at, middle = (b$x[[1]] + b$x[[2]]) / 2, end = b$x[[2]])
      for (n in names(at)) out[[paste(l$name, "at", n)]] <- approx(x, y, at[[n]], method = if (isTRUE(l$step)) "constant" else "linear", rule = 2)$y }
    return(out) }
  if (k == "funnel") {
    y <- v(b$pts, 1); s <- v(b$pts, 2); m <- rma(y, sei = s); t <- trimfill(m)
    return(list("plain average" = mean(y), "weighted average" = m$b[1], "Egger p" = regtest(m, model = "lm")$pval, "filled in" = t$k0, "average with twins" = t$b[1]))
  }
  if (k == "people") {
    A <- b$groups[[1]]; B <- b$groups[[2]]; a <- A$on; n <- A$n; c <- B$on; m <- B$n; d <- a / n - c / m
    return(list(rr = r0(a / n / (c / m), 2), or = r0(a * (m - c) / ((n - a) * c), 2), rd = paste(r0(d * 100), "in 100"), nnt = as.character(ceiling(round(1 / abs(d), 6))),
      p = fmt(suppressWarnings(chisq.test(matrix(c(a, n - a, c, m - c), 2), correct = FALSE)$p.value)), fisher = fmt(fisher.test(matrix(c(a, n - a, c, m - c), 2))$p.value)))
  }
  if (k == "calc") {
    s <- v(b$slides, 5)
    return(switch(b$sum,
      se = list(se = r0(s[1] / sqrt(s[2]), 1), ci = paste("±", r0(qnorm(.975) * s[1] / sqrt(s[2]), 1))),
      nnt = list(rd = paste(r0(abs(s[1] - s[2])), "in 100"), nnt = as.character(ceiling(round(100 / abs(s[1] - s[2]), 6)))),
      ppv = list(tp = r0(1000 * s[1] / 100 * s[2] / 100), fp = r0(1000 * (1 - s[1] / 100) * (1 - s[3] / 100)), ppv = paste0(r0(100 * s[1] * s[2] / (s[1] * s[2] + (100 - s[1]) * (100 - s[3]))), "%")),
      many = list(any = paste0(r0(100 * (1 - pbinom(0, s[1], .05))), "%")),
      power = list(power = paste0(r0(100 * (pnorm(s[2] * sqrt(s[1] / 2) - qnorm(.975)) + pnorm(-s[2] * sqrt(s[1] / 2) - qnorm(.975)))), "%")),
      thousand = list(with = paste(r0(s[1] * s[2]), "in 1,000"), diff = paste(r0(abs(s[1] * s[2] - s[1])), if (s[2] < 1) "fewer per 1,000" else "more per 1,000")),
      deff = list(deff = r0(1 + (s[1] - 1) * s[2], 1), n = paste(r0(s[3] / (1 + (s[1] - 1) * s[2])), "of", s[3])),
      rate = list(rate = paste(r0(s[1] / s[2], 2), "for each person-year"), per100 = r0(100 * s[1] / s[2])),
      kappa = list(kappa = r0((s[1] - s[2]) / (100 - s[2]), 2))))
  }
  if (k == "dots") {
    G <- if (is.null(b$rows)) list(list(name = "values", v = b$v)) else b$rows; out <- list()
    for (q in G) { x <- unlist(q$v); z <- quantile(x, names = FALSE); for (h in list(c("mean", mean(x)), c("median", median(x)), c("SD", sd(x)), c("Q1", z[2]), c("Q3", z[4]))) out[[paste(q$name, h[1])]] <- as.numeric(h[2]) }
    return(out)
  }
  if (k == "bell") {
    c <- b$curves[[1]]; z <- (b$line - c$m) / c$sd
    if (b$read == "z") return(list(z = z, "share below" = pnorm(b$line, c$m, c$sd)))
    p <- if (!is.null(b$count)) binom.test(b$line, b$count[[1]], b$count[[2]], alternative = c(two = "two.sided", right = "greater", left = "less")[[b$tail]])$p.value else c(two = 2 * pnorm(-abs(z)), right = pnorm(-z), left = pnorm(z))[[b$tail]]
    return(list(p = p, chance = p))
  }
  x <- v(b$pts, 1); y <- v(b$pts, 2); w <- if (isTRUE(b$weighted)) v(b$pts, 3)^2 else rep(1, length(x)); f <- coef(lm(y ~ x, weights = w))
  list(intercept = f[[1]], slope = f[[2]])
}
say <- function(x) if (is.numeric(x)) formatC(x, digits = 4, format = "g", flag = "#") else x
given <- function(d) { b <- d$board; as.character(toJSON(b[intersect(names(b), c("rows", "pts", "v", "groups", "slides", "curves", "line", "tail", "count", "model", "log", "prior", "data", "null", "cut", "well", "sick", "lines", "at"))], auto_unbox = TRUE, digits = 6)) }
for (d in D) { e <- expected(d$kind, d$board)
  for (n in names(d$got)) { a <- d$got[[n]]; x <- e[[n]]
    same <- if (is.numeric(a)) abs(a - x) <= 0.002 * max(1, abs(x)) else identical(a, x)
    rows[[length(rows) + 1]] <- data.frame(lesson = sub(", .*", "", d$id), example = paste0(sub(".*?, ", "", d$id), ", ", d$kind, " board"), original_values = given(d), quantity = n, claimed_result = say(a),
      recalculated_result = say(x), discrepancy = if (same) "none" else "DIFFERENT", correction = "", test_status = if (same) "pass" else "FAIL") } }
O <- do.call(rbind, rows)
boards <- function(lesson, kind, nth) { b <- Filter(function(d) d$kind == kind && startsWith(d$id, paste0(lesson, ",")), D)[[nth]]$board
  if (kind == "forest") list(y = v(b$rows, 2), se = (v(b$rows, 4) - v(b$rows, 3)) / 3.92) else list(y = v(b$pts, 1), se = v(b$pts, 2)) }
P <- read.csv("lessons/check/prose.csv", check.names = FALSE, colClasses = "character")
P$recalculated_result <- sapply(P$formula, function(f) as.character(eval(parse(text = f))))
ok <- P$recalculated_result == P$now
P <- data.frame(lesson = P$lesson, example = P$example, original_values = P$original_values, quantity = P$quantity, claimed_result = P$claimed, recalculated_result = P$recalculated_result,
  discrepancy = ifelse(P$claimed == P$now, "none", "corrected"), correction = ifelse(P$claimed == P$now, "", paste(P$now)), test_status = ifelse(ok, "pass", "FAIL"))
O <- rbind(O, P); write.csv(O, args[2], row.names = FALSE, fileEncoding = "UTF-8")
cat(nrow(O), "numbers,", sum(O$test_status == "FAIL"), "different\n"); print(O[O$test_status == "FAIL", c(1, 2, 4, 5, 6)])
