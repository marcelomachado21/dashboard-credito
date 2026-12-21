import json,urllib.request as U,urllib.parse as P,collections,time
def g(u):
    t=time.time()
    for k in range(3):
        try:
            d=json.loads(U.urlopen(U.Request(u,headers={"User-Agent":"dashboard-credito"}),timeout=240).read()); return d,round(time.time()-t,1)
        except Exception as e: err=(str(e),getattr(e,'read',lambda:b'')()[:300]); time.sleep(5)
    print("ERRO",u[:250],err); return {},0
B="https://olinda.bcb.gov.br/olinda/servico/taxaJuros/versao/v2/odata/"
d,_=g(B+"ConsultaDatas?$format=json&$top=20000"); D=[x for x in d.get("value",[]) if x["tipoModalidade"]=="D"]; M=[x for x in d.get("value",[]) if x["tipoModalidade"]=="M"]
print("datas D",len(D),D[-3:],"M",len(M),M[-2:])
def per(ini):
    v,t=g(B+"TaxasJurosDiariaPorInicioPeriodo?$format=json&$top=20000&$filter="+P.quote(f"InicioPeriodo eq '{ini}'")); return v.get("value",[]),t
ult=D[-1]["inicioPeriodo"]
for ini in (ult,"2025-12-01","2021-12-01","2012-01-02"):
    v,t=per(ini); I={x["cnpj8"]:x["InstituicaoFinanceira"] for x in v}
    print("\n##",ini,"linhas",len(v),"inst",len(I),t,"s"); 
    print(collections.Counter((x["Segmento"],x["Modalidade"]) for x in v).most_common(40))
    print("coop:",[(c,n) for c,n in I.items() if any(k in n.upper() for k in ("COOP","CRED ","CREDI","SICOOB","SICREDI","CRESOL","UNICRED","CCLA","CC "))])
    if ini==ult:
        print("todas:",sorted(I.items(),key=lambda x:x[1])); json.dump(v,open("out/juros_ult.json","w"),ensure_ascii=False)
v,t=g(B+"ConsultaUnificada?$format=json&$top=3"); print("\nunificada",t,json.dumps(v.get("value"),ensure_ascii=False)[:1500])
