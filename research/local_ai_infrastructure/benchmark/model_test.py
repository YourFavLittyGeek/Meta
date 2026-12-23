"""Compare local models on DALIL's own extraction. Truth: number cells of the publisher's XML tables. Nothing is downloaded except the papers.

Run from the DALIL folder:  python research/local_ai_infrastructure/benchmark/model_test.py MODEL [MODEL ...]
Each paper gets up to 10 numbers to find and 1 question about something from another paper, where the right answer is "not reported".
"""
import argparse,hashlib,json,pathlib,random,re,sys,time,unicodedata,urllib.request as u,xml.etree.ElementTree as E
HERE=pathlib.Path(__file__).resolve().parent; sys.path.insert(0,str(HERE.parents[2]))
from concurrent.futures import ThreadPoolExecutor
import httpx
from meta_engine.core.config import Settings
from meta_engine.core.models import ExtractionField,FieldDataType,Project
from meta_engine.pipeline.extractor import ValueState,_locate_quote,ask_for_fields,classify_value_state,validate_extracted_cell
from meta_engine.pipeline.pdf_parser import PyPDFParser
from meta_engine.pipeline.screener import OllamaBackend
a=argparse.ArgumentParser(); a.add_argument("models",nargs="+"); a.add_argument("--papers",type=int,default=20); a.add_argument("--folder",default=str(pathlib.Path.home()/"dalil-model-test")); a.add_argument("--url",default="http://127.0.0.1:11434"); a=a.parse_args()
out=pathlib.Path(a.folder); (out/"papers").mkdir(parents=True,exist_ok=True)
clean=lambda s:re.sub(r"\s+"," ",unicodedata.normalize("NFKC",s or "")).strip()
def paper(i,m):
    x,p=out/"papers"/f"{i}.xml",out/"papers"/f"{i}.pdf"; web=lambda l:u.urlopen(u.Request(l,headers={"User-Agent":"Mozilla/5.0"}),timeout=60).read()
    if not x.exists(): x.write_bytes(web(f"https://www.ebi.ac.uk/europepmc/webservices/rest/{i}/fullTextXML"))
    if not p.exists():
        for v in (1,2,3):
            try: b=web(f"https://pmc-oa-opendata.s3.amazonaws.com/{i}.{v}/{i}.{v}.pdf")
            except Exception: continue
            if hashlib.sha256(b).hexdigest()==m["pdf_sha256"]: p.write_bytes(b); break
    if not p.exists(): raise RuntimeError("the PDF is not the one from the list")
    return x,p
def cells(x):
    """Numbers whose row and column have a name that is used once in the table."""
    found=[]
    for w in E.parse(x).getroot().iter("table-wrap"):
        label=clean("".join(w.findtext("label") or "")); t=next(w.iter("table"),None)
        if t is None or not label or any(int(c.get("rowspan",1))>1 or int(c.get("colspan",1))>1 for c in t.iter() if c.tag in("td","th")): continue
        rows=[[clean("".join(c.itertext())) for c in r if c.tag in("td","th")] for r in t.iter("tr")]
        if len(rows)<3 or len({len(r) for r in rows})>1: continue
        head,names=rows[0],[r[0] for r in rows[1:]]
        for r in rows[1:]:
            for h,v in list(zip(head,r))[1:]:
                if re.fullmatch(r"\d+(\.\d+)?",v) and head.count(h)==1 and names.count(r[0])==1 and re.search("[A-Za-z]{3}",r[0]) and re.search("[A-Za-z]",h) and not TEST.search(h): found.append((label,r[0],h,v))
    return found
def number(s):
    try: return float((s or "").strip().replace(",","").replace("\u00b7","."))
    except ValueError: return None
TEST=re.compile(r"\bp\b|p[- ]?val|^[tzfχx]\b|/z\b|statistic|t-value|χ",re.I)  # P values and test statistics are rarely extracted
def field(q): return ExtractionField(project_id="p",name=f"{q[1]}, {q[2]}",data_type=FieldDataType.FLOAT,description=f"The number in {q[0]}, row '{q[1]}', column '{q[2]}'.")
def load(im):
    try: x,p=paper(*im); return im[0],p,cells(x)
    except Exception as e: print("skipped",im[0],str(e)[:90],flush=True); return im[0],None,[]
rnd=random.Random(11); print("Getting the papers ...",flush=True); listed={}
for name in ("manifest_new_papers.json","manifest.json"): listed|=json.loads((HERE.parent/"results"/name).read_text())
with ThreadPoolExecutor(6) as ex: todo=[(i,p,rnd.sample(c,min(10,len(c)))) for i,p,c in ex.map(load,sorted(listed.items())) if len(c)>=3][:a.papers]
if len(todo)<2: sys.exit("Not enough papers could be read.")
print(len(todo),"papers,",sum(len(t[2]) for t in todo),"numbers and",len(todo),"questions without an answer",flush=True)
docs={i:PyPDFParser(tables=True).parse(p) for i,p,_ in todo}; report={}; http=httpx.Client(timeout=900,trust_env=False)
for model in a.models:
    if model not in [m["name"] for m in http.get(f"{a.url}/api/tags").raise_for_status().json()["models"]]: print(f"{model}: not installed. First run: ollama pull {model}"); continue
    for other in http.get(f"{a.url}/api/ps").json().get("models",[]): http.post(f"{a.url}/api/generate",json={"model":other["name"],"keep_alive":0})
    llm=OllamaBackend(Settings(_env_file=None,llm_provider="ollama",ollama_base_url=a.url),model=model); got=[]; times=[]; top=0; bad=0
    speed=http.post(f"{a.url}/api/generate",json={"model":model,"prompt":"Describe a randomized trial in 200 words.","stream":False,"think":False,"options":{"num_predict":200,"temperature":0}}).raise_for_status().json()
    for k,(i,p,qs) in enumerate(todo):
        away=next(q for q in todo[(k+1)%len(todo)][2]); fields=[field(q) for q in [*qs,away]]; t=time.time()
        try: answers=ask_for_fields(llm,Project(title="Model test"),docs[i],fields)
        except Exception as e: print("  no usable answer",i,type(e).__name__,str(e)[:90]); answers={}; bad+=1
        times.append(time.time()-t); top=max([top]+[m.get("size",0) for m in http.get(f"{a.url}/api/ps").json().get("models",[])])
        for q,f in zip([*qs,None],fields):
            g=answers.get(f.field_id); g=_locate_quote(g,docs[i]) if g else None; there=g is not None and classify_value_state(g.raw_value)==ValueState.PRESENT
            c=validate_extracted_cell(f,raw_value=g.raw_value,source_quote=g.source_quote,page_number=g.page_number,parsed_doc=docs[i]) if there else None
            right=bool(there and q and number(g.raw_value)==float(q[3]))  # the value alone; the quote is judged apart
            got.append(dict(paper=i,field=f.name,truth=q and q[3],answer=g.raw_value if g else None,quote=g.source_quote if g else None,answered=there,right=right,checks_passed=bool(c and c.validation_status.value=="valid" and c.quote_verified and c.page_verified)))
        print(f"  {model} {k+1}/{len(todo)} {times[-1]:.0f} s",flush=True)
    real=[g for g in got if g["truth"]]; none=[g for g in got if not g["truth"]]; n=len(real)
    report[model]=dict(digest=llm.model_version(),numbers=n,right=sum(g["right"] for g in real),right_and_checks_passed=sum(g["right"] and g["checks_passed"] for g in real),missed=sum(not g["answered"] for g in real),wrong=sum(g["answered"] and not g["right"] for g in real),wrong_but_checks_passed=sum(g["answered"] and not g["right"] and g["checks_passed"] for g in real),invented=sum(g["answered"] for g in none),questions_without_answer=len(none),unusable=bad,seconds_per_paper=round(sum(times)/len(times),1),tokens_per_s=round(speed["eval_count"]/speed["eval_duration"]*1e9,1),memory_gb=round(top/1e9,1),answers=got)
    (out/"result.json").write_text(json.dumps(report,indent=1)); llm.close()
    http.post(f"{a.url}/api/generate",json={"model":model,"keep_alive":0})
print(f"\n{'model':30} right  +checks ok  missed wrong  wrong+checks ok  invented  s/paper  tokens/s  GB")
for m,r in report.items(): print(f"{m:30} {r['right']}/{r['numbers']} {r['right_and_checks_passed']:10} {r['missed']:7} {r['wrong']:5} {r['wrong_but_checks_passed']:12} {r['invented']:8}/{r['questions_without_answer']} {r['seconds_per_paper']:8} {r['tokens_per_s']:8} {r['memory_gb']:6}")
names=list(report); base=names[0] if names else None
for m in names[1:]:
    by={}
    for x,y in zip(report[base]["answers"],report[m]["answers"]):
        if x["truth"]: s=by.setdefault(x["paper"],[0,0]); s[0]+=y["right"]-x["right"]; s[1]+=1
    v=list(by.values()); z=sorted(100*sum(p[0] for p in s)/sum(p[1] for p in s) for s in ([rnd.choice(v) for _ in v] for _ in range(4000)))
    print(f"{m} minus {base}: {100*sum(p[0] for p in v)/sum(p[1] for p in v):+.0f} points (95% interval {z[100]:+.0f} to {z[3899]:+.0f})")
if report: print("Saved:",out/"result.json")
