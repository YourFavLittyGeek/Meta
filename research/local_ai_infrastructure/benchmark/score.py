"""Score extracted tables against the publisher's JATS tables. argv: corpus out.json light.json docling.json...
cell  = numeric cells of the XML found as an exact, separate cell in a row that carries the same row label
row   = XML rows whose non-empty cells all come out as separate cells, in the same order
text  = XML rows whose text appears unbroken in the plain page text (what an AI sees without tables)
silent= rows found by label where at least one number is missing or different (looks fine, is not)
"""
import sys,json,re,unicodedata,glob,os,random,xml.etree.ElementTree as E
corpus,out,*fs=sys.argv[1:]; R={}
for f in fs:
    for i,v in json.load(open(f)).items(): R.setdefault(i,{}).update({"docling":v} if "tables" in v else v)
def n(s):
    s=unicodedata.normalize("NFKC",s or ""); s=re.sub(r"[\u2010-\u2015\u2212]","-",s).replace("·",".").replace("\u00ad","")
    return re.sub(r"[\s\u200b|*†‡§¶]","",s).lower()
def gt(x):
    T=[]
    for t in E.parse(x).getroot().iter("table"):
        rows=[]
        for r in t.iter("tr"):
            c=[n("".join(e.itertext())) for e in r if e.tag in("td","th")]
            head=all(e.tag=="th" for e in r)
            c2=[a for a in c if a]
            if not head and len(c2)>=2 and c2[0]==c[0] and any(ch.isalpha() for ch in c2[0]) and any(re.search(r"\d",a) for a in c2[1:]): rows.append(c2)
        T.append(rows)
    return T
def score(rows,P):
    pr=[[a for a in map(n,r) if a] for t in P["tables"] for r in t]; txt=n(P["text"]); o=dict(cells=0,cell=0,rows=0,row=0,text=0,silent=0,missing=0)
    for g in rows:
        lab,vals=g[0],[v for v in g[1:] if re.search(r"\d",v)]; o["rows"]+=1; o["cells"]+=len(vals)
        cand=[r for r in pr if r and (r[0]==lab or lab in "".join(r[:2]))]
        best=0
        for r in cand:
            left=list(r[1:]) if r[0]==lab else list(r); k=0
            for v in vals:
                if v in left: left.remove(v); k+=1
            best=max(best,k)
        o["cell"]+=best; ok=any(r==g for r in cand); o["row"]+=ok; o["text"]+="".join(g) in txt
        o["missing"]+=not cand; o["silent"]+=bool(cand) and best<len(vals)
    return o
A={}; per={}
for x in sorted(glob.glob(corpus+"/*.xml")):
    i=os.path.basename(x)[:-4]; g=[r for t in gt(x) for r in t]
    for p,P in R.get(i,{}).items(): per.setdefault(p,{})[i]=dict(score(g,P),sec=P["sec"])
def agg(d,ids): return {k:sum(d[i][k] for i in ids) for k in next(iter(d.values()))}
ids=sorted(set.intersection(*(set(d) for d in per.values()))); rnd=random.Random(3); bs=[[rnd.choice(ids) for _ in ids] for _ in range(2000)]
for p,d in per.items():
    s=agg(d,ids); f=lambda k,m:[round(100*s[k]/s[m],1)]+[round(sorted(100*(a:=agg(d,b))[k]/a[m] for b in bs)[q],1) for q in (50,1949)]
    A[p]=dict(papers=len(ids),rows=s["rows"],cells=s["cells"],cell_pct=f("cell","cells"),row_pct=f("row","rows"),row_in_text_pct=f("text","rows"),silent_pct=f("silent","rows"),missing_pct=f("missing","rows"),sec_per_paper=round(s["sec"]/len(ids),1))
json.dump(dict(summary=A,per_paper=per),open(out,"w"),indent=1)
for p,a in A.items(): print(p,a)
print("cell% per paper:"); [print(i,{p:f"{per[p][i]['cell']}/{per[p][i]['cells']}" for p in per}) for i in ids]
