"""Only DALIL's table reader, to compare two versions. argv: repo corpus out"""
import sys,json,time,glob,os
repo,corpus,out=sys.argv[1:4]; sys.path.insert(0,repo); sys.dont_write_bytecode=True
from meta_engine.pipeline.pdf_parser import PyPDFParser
import meta_engine; assert meta_engine.__file__.startswith(repo),meta_engine.__file__
R={}
for f in sorted(glob.glob(corpus+"/*.pdf")):
    t=time.time(); d=PyPDFParser(tables=True).parse(f)
    R[os.path.basename(f)[:-4]]={"dalil":dict(sec=time.time()-t,pages=d.total_pages,kind=d.document_kind.value,tables=[[[c.strip() for c in r.split("|")] for r in x.split("\n")] for p in d.pages for x in p.tables],text="\n".join(p.markdown for p in d.pages))}
json.dump(R,open(out,"w"))
