import json,urllib.request as U,urllib.parse as P,time,re
def g(u,raw=False):
    t=time.time()
    for k in range(3):
        try:
            b=U.urlopen(U.Request(u,headers={"User-Agent":"dashboard-credito"}),timeout=240).read()
            return (b.decode() if raw else json.loads(b)),round(time.time()-t,1)
        except Exception as e: err=str(e); time.sleep(5)
    print("ERRO",u[:250],err); return ({} if not raw else ""),0
B="https://olinda.bcb.gov.br/olinda/servico/taxaJuros/versao/v2/odata/"
m,_=g(B+"$metadata",raw=True); print("METADATA\n",m[:6000])
d,_=g(B+"ConsultaDatas?$format=json&$top=20000"); M=[x for x in d.get("value",[]) if x["tipoModalidade"]=="M"]; print("M",len(M),M[:2],M[-2:])
v,t=g(B+"TaxasJurosMensalPorMes?$format=json&$top=5&$orderby="+P.quote("anoMes desc")); print("mensal top",t,json.dumps(v,ensure_ascii=False)[:2500])
for f in ("anoMes eq '2026-11'","Mes eq 'Nov-2026'","anoMes eq '2012-01'"):
    v,t=g(B+"TaxasJurosMensalPorMes?$format=json&$top=20000&$filter="+P.quote(f)); L=v.get("value",[]); print("\n##",f,len(L),t,"s", json.dumps(L[:2],ensure_ascii=False))
    if L: print(sorted({x.get("Modalidade") for x in L})); print("sicoob", [x for x in L if x.get("cnpj8")=="02038232"])
