import re, json, urllib.request as U
H={"User-Agent":"Mozilla/5.0 dashboard-credito"}
B="https://www.bcb.gov.br"
def g(u):
    try:
        r=U.urlopen(U.Request(u,headers=H),timeout=90); d=r.read(); print("OK",r.status,len(d),r.headers.get("content-type"),r.headers.get("content-disposition"),u); return d
    except Exception as e:
        print("ERRO",u,e, getattr(e,'read',lambda:b'')()[:200]); return b""
h=g(B+"/estabilidadefinanceira/cooperados_cooperativa").decode("utf8","replace")

from concurrent.futures import ThreadPoolExecutor as T
def q(u):
    try: return U.urlopen(U.Request(u,headers=H),timeout=60).read().decode("utf8","replace")
    except Exception as e: return ""
fila=set(re.findall(r'((?:chunk|main)-[A-Z0-9]+\.js)',h)); vis={}
while fila-set(vis) and len(vis)<900:
    l=list(fila-set(vis))
    with T(8) as e:
        for n,t in zip(l,e.map(lambda n:q(B+"/"+n),l)):
            vis[n]=t; fila|=set(re.findall(r'(chunk-[A-Z0-9]+\.js)',t))
print("chunks",len(vis))
for n,t in vis.items():
    for m in list(re.finditer(r'bcb-download-filter"',t))[:2]: print("##",n,t[max(0,m.start()-300):m.end()+5500],"\n")
    for m in re.finditer(r'[`"\'][^`"\']{0,80}(?:api/servico|/servico/sitebcb|sitebcb/)[^`"\']{0,120}[`"\']',t): print("url",n,m.group(0))
