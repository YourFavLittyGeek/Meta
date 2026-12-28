"""Run inside `unshare -rn` (no network interface). DALIL's own reading, quote check, OCR and a FTS5 index."""
import sys,socket,time,sqlite3,shutil,tempfile,pathlib; sys.path.insert(0,sys.argv[1]); sys.dont_write_bytecode=True
try: socket.create_connection(("1.1.1.1",443),3); print("NETWORK IS UP - test invalid"); sys.exit(1)
except OSError as e: print("network blocked:",e)
from meta_engine.pipeline.pdf_parser import parse_pdf
from meta_engine.pipeline import ocr,extractor
from meta_engine.core.models import ExtractionField,FieldDataType
d=pathlib.Path(tempfile.mkdtemp()); p=d/"a.pdf"; shutil.copy("corpus/PMC4964271.pdf",p)
doc=parse_pdf(p); print("parsed pages",doc.total_pages,"tables",sum(len(x.tables) for x in doc.pages))
import inspect; print(inspect.signature(ExtractionField))
try:
    t=time.time(); ocr.read_scans(p,[1]); s=ocr.saved_pages(p); print("OCR page 1 chars",len(s[1]),round(time.time()-t,1),"s"); 
except Exception as e: print("OCR FAILED OFFLINE:",type(e).__name__,str(e)[:300])
db=sqlite3.connect(":memory:"); db.execute("create virtual table t using fts5(b,page unindexed)"); db.executemany("insert into t values(?,?)",[(x.markdown,x.page_number) for x in doc.pages]); print("fts5 hit page",db.execute("select page from t where t match 'baseline'").fetchone())
