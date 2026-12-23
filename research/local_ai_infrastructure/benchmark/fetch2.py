"""Open-licence trials for which PMC has both a PDF and JATS XML with tables. Deterministic: sorted by PMCID, one or two per journal."""
import json,re,sys,hashlib,urllib.request as u,urllib.parse as p,xml.etree.ElementTree as E
from concurrent.futures import ThreadPoolExecutor
out=sys.argv[1]
get=lambda x:u.urlopen(u.Request(x,headers={"User-Agent":"Mozilla/5.0 (research benchmark)"}),timeout=50).read()
hits=[]
for y in (2017,2018,2020,2021,2023,2024):
    q=f'PUB_TYPE:"Randomized Controlled Trial" AND OPEN_ACCESS:y AND LICENSE:"CC BY" AND HAS_PDF:y AND PUB_YEAR:{y}'
    r=json.loads(get("https://www.ebi.ac.uk/europepmc/webservices/rest/search?"+p.urlencode(dict(query=q,format="json",pageSize=120,resultType="lite"))))
    hits+=[(y,h["pmcid"],h.get("journalTitle",""),h["title"]) for h in r["resultList"]["result"] if h.get("pmcid")]
pick,per={}, {}
for y,i,j,t in sorted(hits,key=lambda h:h[1]):
    if per.get(j,0)<1 and sum(v[0]==y for v in pick.values())<6: pick[i]=(y,j,t); per[j]=1
def one(i):
    y,j,t=pick[i]
    try:
        x=get(f"https://www.ebi.ac.uk/europepmc/webservices/rest/{i}/fullTextXML"); r=E.fromstring(x)
        lic=" ".join(filter(None,[*(a for l in r.iter("license") for a in l.attrib.values()),*("".join(l.itertext()) for l in r.iter("license"))]))
        n=sum(1 for _ in r.iter("table"))
        if n<2 or re.search(r"by-n[cd]|noncommercial|non-commercial",lic,re.I): return i,"skip tables=%d or licence"%n
        for v in (1,2,3):
            try: pdf=get(f"https://pmc-oa-opendata.s3.amazonaws.com/{i}.{v}/{i}.{v}.pdf"); break
            except Exception: pdf=b""
        if pdf[:5]!=b"%PDF-": return i,"no pdf"
        open(f"{out}/{i}.xml","wb").write(x); open(f"{out}/{i}.pdf","wb").write(pdf)
        return i,dict(year=y,journal=j,title=t,tables=n,pdf_sha256=hashlib.sha256(pdf).hexdigest(),xml_sha256=hashlib.sha256(x).hexdigest())
    except Exception as e: return i,"error "+str(e)[:80]
with ThreadPoolExecutor(6) as ex: res=dict(ex.map(one,pick))
ok={k:v for k,v in res.items() if isinstance(v,dict)}
json.dump(ok,open(f"{out}/manifest.json","w"),indent=1)
print(len(ok),"papers",sum(v["tables"] for v in ok.values()),"tables"); [print(k,v["year"],v["journal"][:45],v["tables"]) for k,v in ok.items()]; print([ (k,v) for k,v in res.items() if isinstance(v,str)])
