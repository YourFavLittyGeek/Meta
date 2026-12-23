"""Encode documents and queries, one shard per process. argv: outdir dataset model shard shards"""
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

M,k,n=sys.argv[3],int(sys.argv[4]),int(sys.argv[5]); X=C[k::n]
def med(name,X,ml):
    t=AutoTokenizer.from_pretrained(name); m=AutoModel.from_pretrained(name).eval(); O=np.zeros((len(X),m.config.hidden_size),"float32"); order=sorted(range(len(X)),key=lambda i:len(str(X[i])))
    with torch.inference_mode():
        for a in range(0,len(X),16):
            b=order[a:a+16]; O[b]=m(**t([X[i] for i in b],truncation=True,padding=True,max_length=ml,return_tensors="pt")).last_hidden_state[:,0].numpy()
    return O
t=time.time()
if M=="medcpt": D=med("ncbi/MedCPT-Article-Encoder",[[c["title"],c["text"]] for c in X],ML)
else: D=med("BAAI/bge-small-en-v1.5",[c["title"]+". "+c["text"] for c in X],ML)
el=time.time()-t; np.save(f"{out}/{ds}_{M}_{k}.npy",D); print(M,k,"docs/s",round(len(X)/el,1),flush=True)
if k==0: np.save(f"{out}/{ds}_{M}_q.npy",med("ncbi/MedCPT-Query-Encoder",[Q[q] for q in qs],64) if M=="medcpt" else med("BAAI/bge-small-en-v1.5",["Represent this sentence for searching relevant passages: "+Q[q] for q in qs],64))
