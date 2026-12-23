"""Docling (layout + TableFormer accurate, no OCR). argv: corpus out part parts"""
import sys,json,time,glob,os,resource
corpus,out,k,n=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4])
from docling.document_converter import DocumentConverter,PdfFormatOption
from docling.datamodel.pipeline_options import PdfPipelineOptions,TableFormerMode,AcceleratorOptions
from docling.datamodel.base_models import InputFormat
o=PdfPipelineOptions(); o.do_ocr=False; o.do_table_structure=True; o.table_structure_options.mode=TableFormerMode.ACCURATE; o.accelerator_options=AcceleratorOptions(num_threads=2,device="cpu")
c=DocumentConverter(format_options={InputFormat.PDF:PdfFormatOption(pipeline_options=o)}); c.initialize_pipeline(InputFormat.PDF); R={}
for f in sorted(glob.glob(corpus+"/*.pdf"))[k::n]:
    i=os.path.basename(f)[:-4]; t=time.time()
    try:
        d=c.convert(f).document; R[i]=dict(sec=time.time()-t,tables=[[[x.text for x in r] for r in t.data.grid] for t in d.tables],text=d.export_to_text(),pages=len(d.pages),bbox=all(t.prov and t.prov[0].bbox for t in d.tables))
    except Exception as e: R[i]=dict(sec=time.time()-t,tables=[],text="",error=str(e)[:200])
    json.dump(R,open(out,"w")); print(i,round(R[i]["sec"],1),R[i].get("error",""),flush=True)
print("peak MB",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024)
