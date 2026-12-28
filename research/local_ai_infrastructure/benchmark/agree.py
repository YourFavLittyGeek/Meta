"""Precision of table rows, alone and where two independent parsers give the same row. argv: corpus out light docling"""
import sys,json,re,glob,os,random; from importlib.util import spec_from_file_location as sp
src=open(os.path.join(os.path.dirname(__file__),"score.py")).read().split("def score")[0]; corpus,out,L,D=sys.argv[1:5]; sys.argv=[sys.argv[0],corpus,out,L,D]; exec(src)
num=lambda r:len(r)>=2 and any(c.isalpha() for c in r[0]) and any(re.search(r"\d",a) for a in r[1:])
def rows(P): return [tuple(x) for t in P["tables"] for r in t if num(x:=[a for a in map(n,r) if a])]
T={}; pm={}
for x in sorted(glob.glob(corpus+"/*.xml")):
    i=os.path.basename(x)[:-4]
    if len(R.get(i,{}))<4: continue
    g=[tuple(r) for t in gt(x) for r in t]; G=set(g); a,b=rows(R[i]["dalil"]),rows(R[i]["docling"]); A,B=set(a),set(b)
    pm[i]={}
    for k,v in dict(dalil=a,docling=b,agree=[r for r in a if r in B],only_dalil=[r for r in a if r not in B],only_docling=[r for r in b if r not in A]).items():
        t=T.setdefault(k,[0,0]); ok=sum(r in G for r in v); t[0]+=ok; t[1]+=len(v); pm[i][k]=[ok,len(v)]
    t=T.setdefault("recall_agree",[0,0]); t[0]+=sum(r in A&B for r in g); t[1]+=len(g); t=T.setdefault("recall_either",[0,0]); t[0]+=sum(r in A|B for r in g); t[1]+=len(g)
pmrows={i:sum(1 for t in R[i]["dalil"]["tables"] for r in t if {c for c in map(n,r) if c} and {c for c in map(n,r) if c}<=set("±=<>+-")) for i in R}
bs=random.Random(5); ids=list(pm); z=[]
for _ in range(2000):
    s=[pm[bs.choice(ids)]["agree"] for _ in ids]; z.append(100*sum(a for a,_ in s)/max(1,sum(b for _,b in s)))
z.sort(); res=dict(papers=len(pm),result={k:dict(ok=a,n=b,pct=round(100*a/max(b,1),1)) for k,(a,b) in T.items()},agree_ci=[round(z[50],1),round(z[1949],1)],papers_with_symbol_rows=[i for i,c in pmrows.items() if c],symbol_rows=sum(pmrows.values()))
json.dump(res,open(out,"w"),indent=1); print(json.dumps(res))
