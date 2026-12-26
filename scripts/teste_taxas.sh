set -x
mkdir -p raw out/data
python3 -I scripts/atualiza_taxas.py raw out/data
python3 -I - <<'PY'
import json
d=json.load(open("out/data/taxas.json")); I=d["inst"]; M=d["mods"]
print(d["meta"]["ult"], d["meta"]["imob"], len(d["meta"]["meses"]), d["meta"]["meses"][:2], d["meta"]["meses"][-2:])
for j,m in enumerate(M):
    u=d["ult"].get(str(j),[]); v=sorted(x[1] for x in u); med=v[len(v)//2] if v else None
    sc=[(x[1],x[2],k+1) for k,x in enumerate(u) if I[x[0]]["k"]=="bancosicoob"]
    print(j,m["seg"],m["fonte"],m["nome"],"|",m["idx"],"| n",len(u),"med",med,"sicoob",sc, "series",len(d["s"].get(str(j),[])))
PY
