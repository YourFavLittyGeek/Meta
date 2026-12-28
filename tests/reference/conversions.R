# Regenerates conversions.csv (needs metafor): Rscript tests/reference/conversions.R > tests/reference/conversions.csv
# Each line: what is given; people; the numbers; mean and SD of conv.fivenum; 1 when its test finds the data skewed
.libPaths(c(path.expand("~/Rlib"),.libPaths())); suppressMessages(library(metafor)); set.seed(20); o<-c()
f<-function(v)paste(sprintf("%.12g",v),collapse=",")
for(i in 1:240){n<-sample(c(5:30,40,75,120,400,2000),1); x<-signif(sort(if(i%%2)rnorm(max(n,5),50,9) else rlnorm(max(n,5),3,.7)),4); q<-signif(quantile(x,c(0,.25,.5,.75,1),names=F),4)
 k<-c("iqr","range","five")[i%%3+1]; a<-list(min=if(k!="iqr")q[1] else NA,q1=if(k!="range")q[2] else NA,median=q[3],q3=if(k!="range")q[4] else NA,max=if(k!="iqr")q[5] else NA,n=n)
 if(k!="range" && q[2]==q[4]) next
 r<-do.call(conv.fivenum,c(a,test=FALSE)); s<-do.call(conv.fivenum,c(a,test=TRUE)); u<-unlist(a[c("min","q1","median","q3","max")]); o<-c(o,paste(k,n,f(u[!is.na(u)]),f(c(r$mean,r$sd)),as.integer(is.na(s$mean)),sep=";"))}
writeLines(o)
