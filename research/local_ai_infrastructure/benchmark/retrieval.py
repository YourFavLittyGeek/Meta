"""SQLite FTS5 BM25 vs small dense encoders vs RRF hybrid vs cross-encoder. argv: out dataset. Vectors come from encode.py"""
import sys,json,re,sqlite3,time,math,io,zipfile,urllib.request as u,os,random,resource
import numpy as np,torch
from sentence_transformers import SentenceTransformer,CrossEncoder
from transformers import AutoModel,AutoTokenizer
torch.set_num_threads(2); out,ds=sys.argv[1:3]; ML=256
z=zipfile.ZipFile(io.BytesIO(u.urlopen(f"https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/{ds}.zip",timeout=120).read()))
J=lambda n:[json.loads(l) for l in z.read(f"{ds}/{n}").decode().splitlines()]
C=J("corpus.jsonl"); Q={q["_id"]:q["text"] for q in J("queries.jsonl")}; rel={}
for l in z.read(f"{ds}/qrels/test.tsv").decode().splitlines()[1:]:
    q,d,s=l.split("\t"); 
    if int(s)>0: rel.setdefault(q,{})[d]=int(s)
qs=sorted(rel); ids=[c["_id"] for c in C]; print(ds,len(C),"docs",len(qs),"queries",flush=True)
db=sqlite3.connect(":memory:"); db.execute("create virtual table t using fts5(title,body,tokenize='porter unicode61')"); T0=time.time()
db.executemany("insert into t(rowid,title,body) values(?,?,?)",[(n,c["title"],c["text"]) for n,c in enumerate(C)]); tidx=time.time()-T0
STOP=set("a an and are as at be by for from in is it of on or that the to was were with do does what how can not".split())
def bm(q):
    w=[x for x in dict.fromkeys(re.findall(r"\w+",q.lower())) if x not in STOP]
    return [r[0] for r in db.execute("select rowid from t where t match ? order by bm25(t,2.0,1.0) limit 100",(" OR ".join(f'"{x}"' for x in w),))] if w else []
t=time.time(); runs={"bm25_fts5":{q:bm(Q[q]) for q in qs}}; info={"bm25_fts5":dict(index_s=tidx,query_ms=1000*(time.time()-t)/len(qs))}
def dense(name,D,E,ti,tq):
    t=time.time(); S=E@D.T; runs[name]={q:list(map(int,np.argsort(-S[n])[:100])) for n,q in enumerate(qs)}; info[name]=dict(docs_per_s=len(C)/ti,query_encode_ms=1000*tq/len(qs),scan_ms=1000*(time.time()-t)/len(qs),dim=D.shape[1])
norm=lambda X:X/np.linalg.norm(X,axis=1,keepdims=True)
for M,nm in (("bge","bge_small"),("medcpt","medcpt")):
    D=np.zeros((len(C),np.load(f"{out[:-5]}_{M}_0.npy").shape[1]),"float32"); E=np.load(f"{out[:-5]}_{M}_q.npy")
    for k in (0,1): D[k::2]=np.load(f"{out[:-5]}_{M}_{k}.npy")
    if M=="bge": D,E=norm(D),norm(E)
    dense(nm,D,E,1,0); info[nm].pop("docs_per_s"); info[nm].pop("query_encode_ms")
def rrf(*n):
    r={}
    for q in qs:
        s={}
        for x in n:
            for k,d in enumerate(runs[x][q]): s[d]=s.get(d,0)+1/(60+k+1)
        r[q]=sorted(s,key=lambda d:-s[d])[:100]
    return r
runs["hybrid_bm25_bge"]=rrf("bm25_fts5","bge_small"); runs["hybrid_bm25_medcpt"]=rrf("bm25_fts5","medcpt"); runs["hybrid_all3"]=rrf("bm25_fts5","bge_small","medcpt")
def ndcg(q,r,k=10): 
    g=rel[q]; i=sorted(g.values(),reverse=True)[:k]; return sum((2**g.get(ids[d],0)-1)/math.log2(n+2) for n,d in enumerate(r[:k]))/sum((2**x-1)/math.log2(n+2) for n,x in enumerate(i))
rc=lambda q,r,k:len({ids[d] for d in r[:k]}&set(rel[q]))/len(rel[q])
def score(sub): return {n:dict(ndcg10=np.mean([ndcg(q,r[q]) for q in sub]),recall10=np.mean([rc(q,r[q],10) for q in sub]),recall100=np.mean([rc(q,r[q],100) for q in sub])) for n,r in runs.items() if all(q in r for q in sub)}
res=dict(dataset=ds,docs=len(C),queries=len(qs),info=info,full=score(qs)); json.dump(res,open(out,"w"),indent=1,default=float)
print({k:round(v["ndcg10"],3) for k,v in res["full"].items()},flush=True)
sub=sorted(random.Random(7).sample(qs,60)); ce=CrossEncoder("ncbi/MedCPT-Cross-Encoder",device="cpu",max_length=256); r={}; t=time.time()
for q in sub:
    c=runs["hybrid_all3"][q][:20]; s=ce.predict([(Q[q],C[d]["title"]+". "+C[d]["text"]) for d in c],batch_size=20,show_progress_bar=False); r[q]=[c[i] for i in np.argsort(-s)]+runs["hybrid_all3"][q][20:]
info["rerank20"]=dict(sec_per_query=(time.time()-t)/60); runs["hybrid_all3+medcpt_ce"]=r
d=np.array([ndcg(q,r[q])-ndcg(q,runs["hybrid_all3"][q]) for q in sub]); b=np.random.default_rng(1).choice(d,(5000,60)).mean(1)
res["rerank_subset"]=score(sub); res["rerank_delta"]=dict(mean=d.mean(),lo=np.percentile(b,2.5),hi=np.percentile(b,97.5))
def delta(a,c):
    d=np.array([ndcg(q,runs[a][q])-ndcg(q,runs[c][q]) for q in qs]); b=np.random.default_rng(1).choice(d,(5000,len(d))).mean(1); return dict(mean=d.mean(),lo=np.percentile(b,2.5),hi=np.percentile(b,97.5))
res["hybrid_vs_bm25"]=delta("hybrid_all3","bm25_fts5"); res["hybrid_vs_medcpt"]=delta("hybrid_all3","medcpt"); res["hybrid_vs_bge"]=delta("hybrid_all3","bge_small"); res["peak_mb"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024
json.dump(res,open(out,"w"),indent=1,default=float); print("DONE",res["rerank_delta"],info["rerank20"],flush=True)
