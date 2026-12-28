"""Paired bootstrap over papers: Docling minus DALIL, numeric cells correct. Reads the per-paper lines of score.py from stdin"""
import sys,re,random,json
P=[]
for l in sys.stdin:
    if m:=re.match(r"PMC\d+ (\{.*\})",l):
        d=eval(m[1],{"__builtins__":{}}); P.append([tuple(map(int,d[k].split("/"))) for k in("dalil","docling")])
f=lambda S,k:100*sum(p[k][0] for p in S)/sum(p[k][1] for p in S)
r=random.Random(3); z=sorted(f(S,1)-f(S,0) for S in ([r.choice(P) for _ in P] for _ in range(4000)))
print(json.dumps(dict(papers=len(P),diff=round(f(P,1)-f(P,0),1),ci95=[round(z[100],1),round(z[3899],1)],docling_better=sum(p[1][0]>p[0][0] for p in P),dalil_better=sum(p[1][0]<p[0][0] for p in P),tie=sum(p[1][0]==p[0][0] for p in P))))
