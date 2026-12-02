"""Sonda: todos os campos do IF.data de jun/26 para a Credicom (42898825), para achar o conceito de carteira de R$ 4,69 bi."""
import json, sys, time, urllib.request, os
OL = "https://olinda.bcb.gov.br/olinda/servico/IFDATA/versao/v1/odata"
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
ALVO = {"42898825": "Credicom", "38588174": "Credicope"}
R = {}
def get(u):
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=300) as r: return json.loads(r.read())["value"]
        except Exception as e: err = e; time.sleep(10 * (i + 1))
    return f"ERRO {err}"
for tipo in (1, 3):
    for rel in [str(n) for n in range(1, 21)]:
        v = get(f"{OL}/IfDataValores(AnoMes=@AnoMes,TipoInstituicao=@TipoInstituicao,Relatorio=@Relatorio)?@AnoMes=202606&@TipoInstituicao={tipo}&@Relatorio='{rel}'&$filter=CodInst%20eq%20'42898825'%20or%20CodInst%20eq%20'38588174'&$format=json")
        if isinstance(v, str) or not v: print(tipo, rel, v if isinstance(v, str) else "vazio"); continue
        for x in v:
            k = f"t{tipo} r{rel} {ALVO[x['CodInst']]} | {x.get('Grupo') or ''} | {(x.get('NomeColuna') or '').strip()}"
            R[k] = x.get("Saldo")
        print(tipo, rel, len(v), "linhas")
json.dump(R, open(f"{OUT}/sonda_carteira.json", "w"), ensure_ascii=False, indent=1)
for k, s in R.items():
    if "Credicom" in k and isinstance(s, (int, float)) and 4.3e9 <= s <= 5.1e9: print("PERTO DE 4,69 bi:", k, s)
