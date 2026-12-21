import json,urllib.request as U,urllib.parse as P,collections
def g(u):
    try: return json.loads(U.urlopen(U.Request(u,headers={"User-Agent":"dashboard-credito"}),timeout=180).read())
    except Exception as e: print("ERRO",u[:200],e,getattr(e,'read',lambda:b'')()[:300]); return {}
B="https://olinda.bcb.gov.br/olinda/servico/taxaJuros/versao/v2/odata/"
print(json.dumps(g(B))[:800])
d=g(B+"ParametrosConsulta?$format=json&$top=100").get("value",[]); print(len(d)); [print(x) for x in d]
d=g(B+"ConsultaDatas?$format=json&$top=20").get("value",[]); print(d[:12])
for r in ("TaxasJurosMensalPorMes","TaxasJurosDiariaPorInicioPeriodo"):
    x=g(B+r+"?$format=json&$top=3"); print(r,json.dumps(x.get("value"),ensure_ascii=False))
v=g(B+"TaxasJurosMensalPorMes?$format=json&$filter="+P.quote("anoMes eq '2026-10'")+"&$top=10000").get("value",[]); print("2026-10",len(v)); 
print(collections.Counter(x.get("Modalidade") for x in v)); json.dump(v,open("out/juros_202610.json","w"),ensure_ascii=False)
