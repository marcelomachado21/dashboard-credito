import re, json, urllib.request as U
H={"User-Agent":"Mozilla/5.0 dashboard-credito"}
B="https://www.bcb.gov.br"
def g(u):
    try:
        r=U.urlopen(U.Request(u,headers=H),timeout=90); d=r.read(); print("OK",r.status,len(d),r.headers.get("content-type"),r.headers.get("content-disposition"),u); return d
    except Exception as e:
        print("ERRO",u,e, getattr(e,'read',lambda:b'')()[:200]); return b""
h=g(B+"/estabilidadefinanceira/cooperados_cooperativa").decode("utf8","replace")
js=re.findall(r'(?:src|href)="([^"]+\.js[^"]*)"',h); print(js)
achou=[]
for j in js:
    if j.startswith("http") and "bcb.gov.br" not in j: continue
    t=g(j if j.startswith("http") else B+"/"+j.lstrip("/")).decode("utf8","replace")
    for k in ["download-filter","api/servico/sitebcb","downloadfilter","DownloadFilter"]:
        for m in list(re.finditer(k,t))[:12]: print("##",k,t[max(0,m.start()-250):m.end()+500].replace("\n"," "))
p=json.loads(g(B+"/api/paginasite/sitebcb/estabilidadefinanceira/cooperados_cooperativa") or b"{}"); print(json.dumps(p,ensure_ascii=False)[:200]); s=json.dumps(p,ensure_ascii=False); i=s.find("download-filter"); print(s[max(0,i-300):i+1200])
s2=g(B+"/api/paginasite/sitebcb/acessoinformacao/ccsestatisticas").decode("utf8","replace"); i=s2.find("download"); print(s2[max(0,i-600):i+900])
for u in ["https://www3.bcb.gov.br/rdrweb/rest/ext/ranking","https://www3.bcb.gov.br/rdrweb/rest/ext/ranking/arquivo?ano=2026&periodicidade=TRIMESTRAL&periodo=3&tipo=Bancos%20e%20financeiras"]:
    d=g(u); print(d[:1500].decode("latin1"))
