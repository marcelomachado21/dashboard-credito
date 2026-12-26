"""Taxas de juros por modalidade e instituição financeira (aba Taxas de juros).

Uso: python3 atualiza_taxas.py <pasta_raw> <pasta_saida> [--se-mudou]

Fonte: Banco Central, "Taxas de juros de operações de crédito" (serviço Olinda taxaJuros v2).
  - Modalidades de pessoa física e jurídica (cheque especial, crédito pessoal, consignado, veículos, cartão, capital de giro,
    desconto de duplicatas, conta garantida, ACC etc.): taxa média de cada instituição em janelas de 5 dias úteis
    (TaxasJurosDiariaPorInicioPeriodo). Uma janela nova começa a cada dia útil.
  - Financiamento imobiliário: taxa média mensal (TaxasJurosMensalPorMes).
  Não há crédito rural, nem cooperativas singulares: do cooperativismo, só o Banco Sicoob e o Banco Cooperativo Sicredi.
  A fonte não traz volume. Por isso o painel usa mediana e posição, nunca média ponderada.
Gera taxas.json:
  meta   janela mais recente (ult), mês mais recente do imobiliário, meses da série e a janela usada em cada mês
  mods   modalidades: segmento (PF/PJ), nome, indexador e fonte (D = janelas de 5 dias, M = mensal)
  inst   instituições: CNPJ (8 dígitos), nome da fonte, nome curto, grupo do painel (top5, digitais, sicoob, sicredi) e
         código do conglomerado na Ficha (quando há)
  ult    por modalidade, a lista do período mais recente: [instituição, taxa ao mês, taxa ao ano], na ordem da posição do BC
  s      por modalidade, a série mensal de cada instituição: [instituição, índice do primeiro mês, taxas ao mês (null = sem taxa)]
Série mensal das modalidades D: a primeira janela de 5 dias úteis que começa em cada mês (ex.: 01 a 07/12/2026).
Regras: nada é estimado. Instituição sem taxa num período fica null. Taxas como publicadas (% ao mês e % ao ano, 2 casas).
"""
import datetime, hashlib, json, os, re, sys, time, urllib.parse, urllib.request

RAW, OUT = sys.argv[1], sys.argv[2]
SE_MUDOU = "--se-mudou" in sys.argv
ARQ = os.path.join(OUT, "taxas.json")
ANT = json.load(open(ARQ, encoding="utf-8")) if os.path.exists(ARQ) else None
HOJE = datetime.date.today().isoformat()
BASE = "https://olinda.bcb.gov.br/olinda/servico/taxaJuros/versao/v2/odata/"
URL = "https://www.bcb.gov.br/estatisticas/reporttxjuros"
DESDE = "2012-01"

# CNPJ (8 dígitos) -> (grupo do painel, chave, nome curto, conglomerado prudencial na Ficha)
FIXO = {
    "00000000": ("top5", "bb", "Banco do Brasil", "C0080329"), "00360305": ("top5", "caixa", "Caixa", "C0080738"),
    "60746948": ("top5", "bradesco", "Bradesco", "C0080075"), "07207996": ("top5", "bradesco", "Bradesco Financiamentos", "C0080075"),
    "04184779": ("top5", "bradesco", "Bradescard", "C0080075"), "60701190": ("top5", "itau", "Itaú Unibanco", "C0080099"),
    "60872504": ("top5", "itau", "Itaú Unibanco Holding", "C0080099"), "06881898": ("top5", "itau", "Financeira Itaú CBD", "C0080099"),
    "61182408": ("top5", "itau", "Investcred Unibanco", "C0080099"), "90400888": ("top5", "santander", "Santander", "C0080185"),
    "07707650": ("top5", "santander", "Santander Financiamentos", "C0080185"),
    "30680829": ("digitais", "nubank", "Nubank", "C0084693"), "00416968": ("digitais", "inter", "Inter", "C0080996"),
    "31872495": ("digitais", "c6", "C6", "C0084844"), "61348538": ("digitais", "c6", "C6 Consignado", "C0084844"),
    "37679449": ("digitais", "mercadopago", "Mercado Pago (Mercado Crédito)", "C0084820"), "30306294": ("digitais", "btg", "BTG Pactual", "C0080336"),
    "17298092": ("top5", "itau", "Itaú BBA", "C0080099"), "59461152": ("top5", "itau", "Itaucred", "C0080099"), "61190658": ("top5", "itau", "Itaú Veículos", "C0080099"),
    "17192451": ("top5", "itau", "Itaucard", "C0080099"), "49925225": ("top5", "itau", "Itauleasing", "C0080099"), "33885724": ("top5", "itau", "Itaú Consignado", "C0080099"),
    "34098442": ("top5", "itau", "Credicard", "C0080099"), "03012230": ("top5", "itau", "Hipercard", "C0080099"), "59438325": ("top5", "bradesco", "Bradesco Cartões", "C0080075"),
    "47509120": ("top5", "bradesco", "Bradesco Leasing", "C0080075"), "47193149": ("top5", "santander", "Santander Leasing", "C0080185"), "71371686": ("top5", "santander", "Olé Consignado", "C0080185"),
    "40429946": ("digitais", "nubank", "Nubank (banco)", "C0084693"),
    "02038232": ("sicoob", "bancosicoob", "Banco Sicoob", "C0080879"), "01181521": ("sicredi", "bancosicredi", "Banco Sicredi", "C0080745"),
}
SIGLAS = {"S.A.", "SA", "S/A", "SCFI", "CFI", "BM", "BRB", "BMG", "XP", "CSF", "DM", "HS", "BS2", "BV", "ABC", "BNP", "RCI", "GM", "MUFG", "HSBC", "BBVA", "J.P.", "BTG",
          "APE", "CPCI", "RNX", "RP", "RPW", "AL5", "ASA", "EFÍ", "IP", "CC", "S.A", "LTDA", "LTDA.", "BI", "C.F.I.", "SCFI.", "C6", "BRDE", "BDMG", "BCE", "PA", "RS", "SE", "MG", "ES", "ACC"}
MINUS = {"DO", "DA", "DE", "DOS", "DAS", "E"}


def curto(n):
    n = re.sub(r"\bBCO\.? ", "BANCO ", n.strip()).replace("FINANC.", "FINANCEIRA").replace("INVESTIM.", "INVESTIMENTO").replace("DES. DE", "DE DESENVOLVIMENTO DE").replace("EST.", "ESTADO")
    out = []
    for k, w in enumerate(n.split()):
        u = w.upper()
        out.append(u if u in SIGLAS or (len(u) <= 3 and not u.isalpha()) else u.lower() if k and u in MINUS else w[:1].upper() + w[1:].lower())
    return " ".join(out).replace(" - ", " ").replace("  ", " ")


def get(rel, tries=6):
    url = BASE + rel
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "dashboard-credito", "Accept": "application/json"}), timeout=240) as r:
                return json.load(r)["value"]
        except Exception as e:
            err = e; time.sleep(6 * (i + 1))
    raise RuntimeError(f"{url[:200]}: {err}")


q = lambda f: urllib.parse.quote(f, safe="")
datas = get("ConsultaDatas?$format=json&$top=100000")
D = sorted({(x["inicioPeriodo"], x["fimPeriodo"]) for x in datas if x["tipoModalidade"] == "D"})
M = sorted({x["inicioPeriodo"][:7] for x in datas if x["tipoModalidade"] == "M"})
if len(D) < 3000 or len(M) < 150: raise SystemExit(f"lista de datas curta: {len(D)} janelas de 5 dias e {len(M)} meses")
ult = D[-1]
jan = {}                                                    # mês -> primeira janela que começa nele
for ini, fim in D:
    m = ini[:7]
    if m >= DESDE and m not in jan: jan[m] = (ini, fim)
meses = sorted(set(jan) | {m for m in M if m >= DESDE})
assin = hashlib.md5(json.dumps([2, ult, M[-1], sorted(jan.items()), sorted(FIXO)]).encode()).hexdigest()
if SE_MUDOU and ANT and ANT["meta"].get("assinatura") == assin:
    print(json.dumps({"taxas": "sem mudança", "ult": ult[1], "imob": M[-1]}, ensure_ascii=False)); sys.exit(0)

mods, mix, inst, iix = [], {}, [], {}
def mod(nome, seg, fonte):
    k = (seg, nome)
    if k not in mix:
        base, _, idx = nome.rpartition(" - ") if " - " in nome else (nome, "", "")
        mix[k] = len(mods); mods.append({"seg": seg, "nome": base.strip(), "idx": idx.strip() or "—", "fonte": fonte, "orig": nome})
    return mix[k]
def ins(c, n):
    if c not in iix:
        f = FIXO.get(c)
        iix[c] = len(inst); inst.append({"c": c, "n": n, "curto": f[2] if f else curto(n), "g": f[0] if f else None, "k": f[1] if f else None, "id": f[3] if f else None})
    else:
        inst[iix[c]]["n"] = n                               # nome mais recente da fonte
    return iix[c]
segm = lambda s: "PF" if "FÍSICA" in (s or "").upper() or "FISICA" in (s or "").upper() else "PJ"

S = {}                                                      # (mod, inst) -> {mês: taxa ao mês}
def guarda(L, m, fonte, seg=None):
    for x in L:
        j = mod(x["Modalidade"], seg or segm(x.get("Segmento")), fonte); i = ins(x["cnpj8"], x["InstituicaoFinanceira"])
        if x.get("TaxaJurosAoMes") is not None: S.setdefault((j, i), {})[m] = float(x["TaxaJurosAoMes"])

t0 = time.time(); n = 0
for m in meses:
    if m not in jan: continue
    L = get(f"TaxasJurosDiariaPorInicioPeriodo?$format=json&$top=20000&$filter={q(chr(39).join(['InicioPeriodo eq ', jan[m][0], '']))}")
    if not L: raise SystemExit(f"janela de {jan[m][0]} sem linhas")
    guarda(L, m, "D"); n += len(L)
LU = get(f"TaxasJurosDiariaPorInicioPeriodo?$format=json&$top=20000&$filter={q(chr(39).join(['InicioPeriodo eq ', ult[0], '']))}")
IM = get("TaxasJurosMensalPorMes?$format=json&$top=200000")
for m in sorted({x["anoMes"] for x in IM}):
    if m >= DESDE: guarda([x for x in IM if x["anoMes"] == m], m, "M", "PF")
um = max(x["anoMes"] for x in IM)

U = {}
for x in LU:
    j = mod(x["Modalidade"], segm(x.get("Segmento")), "D"); i = ins(x["cnpj8"], x["InstituicaoFinanceira"])
    U.setdefault(j, []).append((x["Posicao"], i, x["TaxaJurosAoMes"], x["TaxaJurosAoAno"]))
for x in IM:
    if x["anoMes"] == um:
        j = mod(x["Modalidade"], "PF", "M"); i = ins(x["cnpj8"], x["InstituicaoFinanceira"])
        U.setdefault(j, []).append((x["Posicao"], i, x["TaxaJurosAoMes"], x["TaxaJurosAoAno"]))
ultj = {str(j): [[i, am, aa] for _, i, am, aa in sorted(v)] for j, v in sorted(U.items())}
for j, v in U.items():                                     # posição do BC: ordem crescente da taxa, sem repetir posição
    ps = [p for p, *_ in sorted(v)]
    if ps != list(range(1, len(ps) + 1)): raise SystemExit(f"posições fora de ordem em {mods[j]['orig']}: {ps[:10]}")

ser = {}
for (j, i), d in S.items():
    ks = sorted(d); a, b = meses.index(ks[0]), meses.index(ks[-1])
    ser.setdefault(str(j), []).append([i, a, [d.get(meses[k]) for k in range(a, b + 1)]])
for v in ser.values(): v.sort()
for j, x in enumerate(mods): x.pop("orig"); x["ativa"] = str(j) in ultj          # sem taxa no período mais recente: modalidade encerrada (ex.: arrendamento de veículos)
novo_desde = ANT["meta"]["novo_desde"] if ANT and ANT["meta"].get("ult") == list(ult) and ANT["meta"].get("imob") == um else HOJE
out = {"meta": {"ult": list(ult), "ref": ult[1], "imob": um, "meses": meses, "jan": {m: list(jan[m]) for m in meses if m in jan}, "desde": meses[0],
                "atualizado": HOJE, "novo_desde": novo_desde, "assinatura": assin, "url": URL,
                "url_api": "https://dadosabertos.bcb.gov.br/dataset/taxas-de-juros-de-operacoes-de-credito"},
       "mods": mods, "inst": inst, "ult": ultj, "s": ser}
with open(ARQ + ".tmp", "w", encoding="utf-8") as f: json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
os.replace(ARQ + ".tmp", ARQ)
print(json.dumps({"taxas": ult[1], "imob": um, "modalidades": len(mods), "instituicoes": len(inst), "no_ultimo_periodo": len({i for v in U.values() for _, i, *_ in v}),
                  "linhas": n, "segundos": round(time.time() - t0), "kb": os.path.getsize(ARQ) // 1024}, ensure_ascii=False))
