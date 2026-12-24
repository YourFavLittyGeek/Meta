# Regenerates accuracy_lme4.json (needs lme4, mada for its data, jsonlite): Rscript tests/reference/accuracy_lme4.R > tests/reference/accuracy_lme4.json
.libPaths(c(path.expand("~/Rlib3"), .libPaths(), path.expand("~/Rlib"))); suppressMessages({library(lme4); library(mada); library(jsonlite)}); set.seed(63)
one <- function(tp, fp, fn, tn) {
  k <- length(tp); d <- data.frame(study=factor(rep(1:k, 2)), g=factor(rep(c("se", "sp"), each=k), levels=c("se","sp")), y=c(tp, tn), n=c(fn, fp))
  f <- suppressMessages(suppressWarnings(glmer(cbind(y, n) ~ 0 + g + (0 + g | study), data=d, family=binomial, nAGQ=1,
    control=glmerControl(optimizer="bobyqa", optCtrl=list(maxfun=1e5, rhoend=1e-8), tolPwrss=1e-10))))
  # lme4's numerical Hessian is wrong by a large factor in a few sets, other ones at each precision. So the standard errors of two fits are kept
  se <- function(f) sqrt(diag(as.matrix(vcov(f))))
  rough <- suppressMessages(suppressWarnings(glmer(cbind(y, n) ~ 0 + g + (0 + g | study), data=d, family=binomial)))
  s <- VarCorr(f)$study
  list(tp=tp, fp=fp, fn=fn, tn=tn, mean=as.numeric(fixef(f)), se=as.numeric(se(f)), se_rough=as.numeric(se(rough)), sd=as.numeric(attr(s, "stddev")), rho=attr(s, "correlation")[1, 2], ll=as.numeric(logLik(f)),
       singular=isSingular(f, 1e-3), trouble=length(f@optinfo$conv$lme4$messages))
}
sets <- lapply(1:200, function(i) {
  k <- sample(6:30, 1); s1 <- runif(1, .3, 1.2); s2 <- runif(1, .3, 1.2); r <- runif(1, -.8, .3); z <- rnorm(k)
  a <- rnorm(1, 1.6, .5) + s1 * z; b <- rnorm(1, 1.8, .5) + s2 * (r * z + sqrt(1 - r^2) * rnorm(k))
  ill <- sample(15:200, k, TRUE); well <- sample(20:500, k, TRUE); tp <- rbinom(k, ill, plogis(a)); tn <- rbinom(k, well, plogis(b))
  one(tp, well - tn, ill - tp, tn)
})
data("AuditC", "Dementia", "SAQ", package="mada")
pub <- lapply(list(AuditC=AuditC, Dementia=Dementia, SAQ=SAQ), function(d) one(as.integer(d$TP), as.integer(d$FP), as.integer(d$FN), as.integer(d$TN)))
cat(toJSON(list(sets=sets, published=pub), digits=12, auto_unbox=TRUE, na="null"))
