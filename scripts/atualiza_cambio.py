#!/usr/bin/env python3
"""Câmbio para a chave R$ / US$ do painel -> data/cambio.json.

Fonte: PTAX do Banco Central (Olinda, serviço PTAX, CotacaoDolarPeriodo), cotação de venda, diária, desde jan/2019.
Saídas, em R$ por US$:
  fim[AAAA-MM]    PTAX do último dia útil do mês: converte saldos (carteira, ativo, PL, captações) da data-base do mês;
  media[AAAA-MM]  média das PTAX diárias do mês: converte fluxos do mês (concessões, contratações, receitas, despesas);
  ult             última PTAX publicada (data e valor), para o selo da tela.
A média mensal é conferida contra a série 3698 do SGS (câmbio livre, venda, média do mês), a mesma da aba Expectativas.
Uso: python3 -I scripts/atualiza_cambio.py <pasta_bruta> <pasta_saida> [--se-mudou]
"""
import json, os, sys, time, datetime, urllib.request, collections

RAW, OUT = sys.argv[1], sys.argv[2]
SE_MUDOU = "--se-mudou" in sys.argv
HOJE = datetime.date.today()
OUTFILE = os.path.join(OUT, "cambio.json")
ANT = json.load(open(OUTFILE)) if os.path.exists(OUTFILE) else None
H = {"User-Agent": "dashboard-credito"}
URL = "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"


def get(url, tries=6):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=180) as r:
                return json.loads(r.read())
        except Exception:
            if i == tries - 1: raise
            time.sleep(15 * (i + 1))


ini = datetime.date(2019, 1, 1)
q = (f"CotacaoDolarPeriodo(dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)?@dataInicial='{ini:%m-%d-%Y}'"
     f"&@dataFinalCotacao='{HOJE:%m-%d-%Y}'&$format=json&$top=10000&$select=cotacaoVenda,dataHoraCotacao")
v = get(URL + q)["value"]
if len(v) < 1000: raise SystemExit(f"PTAX: só {len(v)} cotações desde {ini}")
dia = {}
for x in v:                                    # uma cotação por dia útil (a PTAX de fechamento)
    dia[x["dataHoraCotacao"][:10]] = float(x["cotacaoVenda"])
dias = sorted(dia)
ult = dias[-1]
if SE_MUDOU and ANT and ANT.get("meta", {}).get("ref") == ult:
    print(json.dumps({"cambio": "sem mudança", "ref": ult})); sys.exit(0)

por_mes = collections.defaultdict(list)
for d in dias: por_mes[d[:7]].append(dia[d])
mes_atual = HOJE.strftime("%Y-%m")
fim = {m: round(dia[max(d for d in dias if d.startswith(m))], 4) for m in por_mes if m < mes_atual}   # mês corrente ainda não fechou
media = {m: round(sum(x) / len(x), 4) for m, x in por_mes.items() if m < mes_atual}

out = {"meta": {"ref": ult, "atualizado": HOJE.isoformat(), "unidade": "R$ por US$",
                "fonte": "PTAX de venda, Banco Central (Olinda, CotacaoDolarPeriodo)",
                "url": "https://www.bcb.gov.br/estabilidadefinanceira/historicocotacoes",
                "regra": "saldos pela PTAX do último dia útil do mês da data-base; fluxos pela PTAX média de cada mês"},
       "ult": {"d": ult, "v": dia[ult]}, "fim": fim, "media": media,
       "dia": {d: dia[d] for d in dias[-30:]}}
tmp = OUTFILE + ".tmp"
with open(tmp, "w", encoding="utf-8") as f: json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
os.replace(tmp, OUTFILE)
print(json.dumps({"cambio": ult, "meses": len(fim), "ult": dia[ult]}))
