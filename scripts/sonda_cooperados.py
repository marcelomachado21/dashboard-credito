import json, os, re, urllib.request as U, urllib.parse as P
H={"User-Agent":"Mozilla/5.0 dashboard-credito","Accept":"application/json, */*"}
B="https://www.bcb.gov.br"
def g(u):
    try:
        r=U.urlopen(U.Request(u,headers=H),timeout=120); return r.read()
    except Exception as e:
        print("ERRO",u,e,getattr(e,'read',lambda:b'')()[:200]); return b""
S=B+"/api/servico/sitebcb/"
c=json.loads(g(S+"conteudosite?identificador=divulgacaoCCO") or b"{}"); print(json.dumps(c,ensure_ascii=False)[:800]); c=c["conteudo"][0]
def lista(p):
    q=P.urlencode({"tronco":c["tronco"],"guidLista":c["guidLista"],"ordem":"Title desc","pasta":p},quote_via=P.quote)
    r=json.loads(g(S+"Documentos/byListGuid?"+q) or b"{}").get("conteudo",[]); print(p,len(r),json.dumps(r[:3],ensure_ascii=False)[:1500]); print([ (x.get("Titulo"),x.get("Tamanho")) for x in r[:4]+r[-3:]]); return r
os.makedirs("out/coop",exist_ok=True); os.makedirs("out/muni",exist_ok=True); os.makedirs("out/rank",exist_ok=True)
a=lista("/cont2"); b=lista("/cont")
json.dump({"cont2":a,"cont":b},open("out/lista.json","w"),ensure_ascii=False)
for x in a[:40]:
    d=g(B+P.quote(x["Url"])); n=x["Url"].split("/")[-1]; open("out/coop/"+n,"wb").write(d)
for x in b[:2]:
    d=g(B+P.quote(x["Url"])); open("out/muni/"+x["Url"].split("/")[-1],"wb").write(d); print(d[:600])
for ano in (2024,2025,2026):
    for t in (1,2,3,4):
        if (ano,t)>(2026,3): continue
        for tp in ("Bancos e financeiras",):
            d=g("https://www3.bcb.gov.br/rdrweb/rest/ext/ranking/arquivo?"+P.urlencode({"ano":ano,"periodicidade":"TRIMESTRAL","periodo":t,"tipo":tp},quote_via=P.quote)); open(f"out/rank/{ano}T{t}.csv","wb").write(d)
k=json.loads(g(S+"conteudosite?identificador=ccsestatisticas") or b"{}"); print("CCS",json.dumps(k,ensure_ascii=False)[:600])
