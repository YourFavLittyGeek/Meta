"""Tables by DALIL 1.8.0 (imported read-only) and PyMuPDF, plus page text. argv: repo corpus out"""
import sys,json,time,glob,os
repo,corpus,out=sys.argv[1:4]; sys.path.insert(0,repo); sys.dont_write_bytecode=True
from meta_engine.pipeline.pdf_parser import PyPDFParser
import pymupdf,resource
R={}
for f in sorted(glob.glob(corpus+"/*.pdf")):
    i=os.path.basename(f)[:-4]; R[i]={}
    t=time.time(); d=PyPDFParser(tables=True).parse(f); dt=time.time()-t
    R[i]["dalil"]=dict(sec=dt,pages=d.total_pages,kind=d.document_kind.value,tables=[[[c.strip() for c in r.split("|")] for r in x.split("\n")] for p in d.pages for x in p.tables],text="\n".join(p.markdown for p in d.pages))
    for name,kw in (("pymupdf_lines",{}),("pymupdf_text",dict(strategy="text"))):
        t=time.time(); D=pymupdf.open(f); T=[]
        for p in D:
            try: T+=[[[c or "" for c in r] for r in x.extract()] for x in p.find_tables(**kw).tables]
            except Exception as e: pass
        R[i][name]=dict(sec=time.time()-t,tables=T,text="\n".join(p.get_text() for p in D) if not kw else "")
json.dump(R,open(out,"w")); print("light done",len(R),"peak MB",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024)
