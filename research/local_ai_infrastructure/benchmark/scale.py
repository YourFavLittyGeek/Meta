"""Search time for a big library: brute-force vectors in numpy and FTS5, single machine. Synthetic vectors; text = NFCorpus repeated"""
import numpy as np,time,sqlite3,json,io,zipfile,urllib.request as u,sys,resource
rng=np.random.default_rng(0); o={}
for N,d in ((100_000,768),(400_000,256),(400_000,768)):
    X=rng.standard_normal((N,d),dtype="float32"); q=rng.standard_normal(d,dtype="float32"); X@q; t=[]
    for _ in range(9): a=time.time(); s=X@q; np.argpartition(-s,100)[:100]; t.append(time.time()-a)
    o[f"numpy {N}x{d}"]=dict(ms=round(1000*sorted(t)[4],1),GB=round(X.nbytes/1e9,2)); del X
z=zipfile.ZipFile(io.BytesIO(u.urlopen("https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/nfcorpus.zip").read())); C=[json.loads(l)["text"] for l in z.read("nfcorpus/corpus.jsonl").decode().splitlines()]
db=sqlite3.connect(sys.argv[1]+"/fts.db"); db.execute("create virtual table t using fts5(b,tokenize='porter unicode61')"); P=[c[k:k+900] for c in C for k in range(0,len(c),900)]; K=400_000; a=time.time()
db.executemany("insert into t values(?)",((P[i%len(P)]+f" u{i}",) for i in range(K))); db.commit(); o["fts5 build 400k passages s"]=round(time.time()-a,1); t=[]
for q in ("statin OR breast OR cancer OR survival","vitamin OR deficiency OR fracture OR elderly","blood OR pressure OR salt OR intake","olive OR oil OR cardiovascular OR risk","meat OR colorectal OR cancer"):
    a=time.time(); db.execute("select rowid from t where t match ? order by bm25(t) limit 100",(q,)).fetchall(); t.append(time.time()-a)
import os; o["fts5 query ms median/max"]=[round(1000*sorted(t)[2]),round(1000*max(t))]; o["fts5 file GB"]=round(os.path.getsize(sys.argv[1]+"/fts.db")/1e9,2); json.dump(o,open(sys.argv[1]+"/scale.json","w"),indent=1); print(o)
