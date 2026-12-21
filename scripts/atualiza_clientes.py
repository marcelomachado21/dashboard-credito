"""Cooperados por cooperativa e clientes por banco (aba Cooperados e clientes, Ficha e Visão geral).

Uso: python3 atualiza_clientes.py <pasta_raw> <pasta_saida> [--se-mudou]

Fontes (Banco Central):
  - Cooperados por Cooperativa (Documento 5300), mensal desde jan/2016: total, PF, PJ e sexo, por CNPJ.
    Lista de arquivos pelo serviço da própria página: conteudosite?identificador=divulgacaoCCO -> Documentos/byListGuid (pasta /cont2).
  - Ranking de reclamações, trimestral: clientes por conglomerado (CCS + SCR, CCS e SCR), posição do fim do 2º mês do trimestre.
    A ordem das colunas muda entre os trimestres: a leitura é pelo título da coluna.
Gera clientes.json:
  tot    soma do SNCC por mês (todas as cooperativas do arquivo), com documentos esperados e processados
  datas  fim de cada trimestre desde 2016 e o último mês; inst: valores por cooperativa nessas datas (null = não enviou)
  inst.a valores do mesmo mês do ano anterior ao último mês; inst.f cooperadas mulheres no último mês
  bancos clientes por trimestre [total, CCS, SCR]
Regras: nada é estimado. Cooperativa que não enviou fica null. Trimestre de banco sem o SCR (zero, com SCR nos demais) ou com total
menor que uma das partes fica null no total e no SCR. Incorporada soma na incorporadora em todo o histórico (incorporacoes.csv).
Percentual com crédito e somas por grupo são calculados na tela, com os clientes do IF.data (posicao.json).
"""
import csv, datetime, hashlib, io, json, os, re, sys, time, urllib.parse, urllib.request, zipfile

RAW, OUT = sys.argv[1], sys.argv[2]
SE_MUDOU = "--se-mudou" in sys.argv
AQUI = os.path.dirname(os.path.abspath(__file__))
ARQ = os.path.join(OUT, "clientes.json")
ANT = json.load(open(ARQ, encoding="utf-8")) if os.path.exists(ARQ) else None
HOJE = datetime.date.today().isoformat()
UA = {"User-Agent": "Mozilla/5.0 dashboard-credito", "Accept": "application/json, */*"}
BC = "https://www.bcb.gov.br"
SITE = BC + "/api/servico/sitebcb/"
RANK = "https://www3.bcb.gov.br/rdrweb/rest/ext/ranking"
MIN_BANCO = 100_000            # conglomerados com menos clientes que isso ficam fora da lista

# nome no ranking (muda com o tempo) -> chave, nome curto, código do conglomerado prudencial no IF.data, recortes
BANCOS = [(r"^CAIXA ECON", "caixa", "Caixa", "C0080738", ["caixa", "top5"]), (r"^BRADESCO", "bradesco", "Bradesco", "C0080075", ["bradesco", "top5"]),
          (r"^ITA[UÚ]", "itau", "Itaú", "C0080099", ["itau", "top5"]), (r"^(BB \(|BANCO DO BRASIL)", "bb", "Banco do Brasil", "C0080329", ["bb", "top5"]),
          (r"^SANTANDER", "santander", "Santander", "C0080185", ["santander", "top5"]), (r"^(NU PAGAMENTOS|NUBANK)", "nubank", "Nubank", "C0084693", ["digitais"]),
          (r"^INTER \(", "inter", "Inter", "C0080996", ["digitais"]), (r"^(BANCO C6|C6 BANK)", "c6", "C6", "C0084844", ["digitais"]),
          (r"^(PAGSEGURO|PAGBANK)", "pagbank", "PagBank", "C0084813", ["digitais"]), (r"^MERCADO ?PAGO", "mercadopago", "Mercado Pago", "C0084820", ["digitais"]),
          (r"^BTG PACTUAL", "btg", "BTG Pactual", "C0080336", ["digitais"]), (r"^(BANCO SICOOB|BANCOOB)", "bancosicoob", "Banco Sicoob", "C0080879", []),
          (r"^(BCO COOPERATIVO SICREDI|SICREDI \(|BANSICREDI)", "bancosicredi", "Banco Sicredi", "C0080745", [])]


def baixa(url, tries=5):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r: return r.read()
        except Exception as e:
            err = e; time.sleep(8 * (i + 1))
    raise RuntimeError(f"{url}: {err}")


def texto(b):
    for e in ("utf-8-sig", "cp1252", "latin1"):
        try: return b.decode(e)
        except UnicodeDecodeError: pass


num = lambda s: int(re.sub(r"\D", "", s or "") or 0)
INC = {r["cnpj_incorporada"]: r["cnpj_incorporadora"] for r in csv.DictReader(open(os.path.join(AQUI, "incorporacoes.csv"), encoding="utf-8"), delimiter=";")}
def suc(c, n=0): return suc(INC[c], n + 1) if c in INC and n < 10 else c


# ---------- listas de arquivos ----------
c = json.loads(baixa(SITE + "conteudosite?identificador=divulgacaoCCO"))["conteudo"][0]
q = urllib.parse.urlencode({"tronco": c["tronco"], "guidLista": c["guidLista"], "ordem": "Title desc", "pasta": "/cont2"}, quote_via=urllib.parse.quote)
arqs = {}
for x in json.loads(baixa(SITE + "Documentos/byListGuid?" + q))["conteudo"]:
    m = re.match(r"(\d{6})CCOCOOPERATIVA", (x.get("Nome") or "").upper())
    if m and x.get("Url"): arqs[m.group(1)] = x
if len(arqs) < 100: raise SystemExit(f"lista do Documento 5300 com só {len(arqs)} meses")
ref = max(arqs)
tris = sorted(f"{a['ano']}T{p['periodo']}" for a in json.loads(baixa(RANK))["anos"] for k in a["periodicidades"] if k["periodicidade"] == "TRIMESTRAL"
              for p in k["periodos"] if a["ano"] >= "2024" and any(t["tipo"] == "Bancos e financeiras" for t in p["tipos"]))
if not tris: raise SystemExit("ranking de reclamações sem trimestre publicado")
POS = json.load(open(os.path.join(OUT, "posicao.json"), encoding="utf-8"))
UNI = {i["id"] for i in POS["inst"] if i["tipo"] == "coop"}
assin = hashlib.md5(json.dumps([3, [(m, arqs[m].get("DataPublicacao"), arqs[m].get("Tamanho")) for m in sorted(arqs)], tris, sorted(UNI), sorted(INC.items())]).encode()).hexdigest()
iso = lambda m: m[:4] + "-" + m[4:]
if SE_MUDOU and ANT and ANT["meta"].get("assinatura") == assin:
    print(json.dumps({"clientes": "sem mudança", "ref": iso(ref)}, ensure_ascii=False)); sys.exit(0)

# ---------- cooperados ----------
ant12 = f"{int(ref[:4]) - 1}{ref[4:]}"
datas = [m for m in sorted(arqs) if m[4:] in ("03", "06", "09", "12") and m != ref] + [ref]
def novo(): return {"t": [None] * len(datas), "pf": [None] * len(datas), "a": [None, None], "f": None}
inst, tot = {}, {k: [] for k in ("d", "t", "pf", "n", "esp", "proc")}
for m in sorted(arqs):
    z = zipfile.ZipFile(io.BytesIO(baixa(BC + urllib.parse.quote(arqs[m]["Url"])))); L = texto(z.read(z.namelist()[0])).splitlines()
    i0 = next(k for k, l in enumerate(L) if l.upper().startswith("CNPJ"))
    cab = " ".join(L[:i0]); doc = lambda t: next((num(l.split(":", 1)[1]) for l in L[:i0] if t in l), None)
    if m not in cab.replace("/", ""): raise SystemExit(f"arquivo {m} com outra data-base: {cab[:120]}")
    R = list(csv.DictReader(L[i0:], delimiter=";"))
    K = {k: next((h for h in (R[0] or {}) if h and h.strip().lower().startswith(p)), None) for k, p in
         (("id", "cnpj"), ("t", "total de cooperados"), ("pf", "cooperados pf"), ("pj", "cooperados pj"), ("f", "sexo feminino"))}
    if None in K.values(): raise SystemExit(f"{m}: coluna não encontrada em {list(R[0])}")
    s = dict(t=0, pf=0, n=0)
    for r in R:
        cn = re.sub(r"\D", "", r[K["id"]] or "")
        if not cn: continue
        cn = cn.zfill(8)[:8]; t, pf, pj, f = (num(r[K[k]]) for k in ("t", "pf", "pj", "f"))
        if t != pf + pj: raise SystemExit(f"{m} {cn}: total {t} diferente de PF {pf} + PJ {pj}")
        if not t: continue
        s["t"] += t; s["pf"] += pf; s["n"] += 1
        cn = suc(cn)
        if cn not in UNI: continue
        if m in datas:
            j = datas.index(m); o = inst.setdefault(cn, novo()); o["t"][j] = (o["t"][j] or 0) + t; o["pf"][j] = (o["pf"][j] or 0) + pf
            if m == ref: o["f"] = (o["f"] or 0) + f
        if m == ant12:
            o = inst.setdefault(cn, novo()); o["a"] = [(o["a"][0] or 0) + t, (o["a"][1] or 0) + pf]
    for k, v in (("d", iso(m)), ("t", s["t"]), ("pf", s["pf"]), ("n", s["n"]), ("esp", doc("Esperados")), ("proc", doc("Processados"))): tot[k].append(v)
    time.sleep(0.15)

# ---------- clientes por conglomerado ----------
def coluna(h):
    h = h.lower()
    if "clientes" not in h: return None
    a, b = "ccs" in h, "scr" in h
    return 0 if a and b else 1 if a else 2 if b else None

B, avisos = {}, []
for tq in tris:
    u = RANK + "/arquivo?" + urllib.parse.urlencode({"ano": tq[:4], "periodicidade": "TRIMESTRAL", "periodo": tq[5], "tipo": "Bancos e financeiras"}, quote_via=urllib.parse.quote)
    L = [l.split(";") for l in texto(baixa(u)).splitlines() if l.strip()]
    ix = {coluna(h): k for k, h in enumerate(L[0]) if coluna(h) is not None}; nm = next(k for k, h in enumerate(L[0]) if h.lower().startswith("institui"))
    if set(ix) != {0, 1, 2}: raise SystemExit(f"ranking {tq}: colunas de clientes não encontradas em {L[0]}")
    for r in L[1:]:
        if len(r) <= max(ix.values()): continue
        n = r[nm].strip(); k = next((x for x in BANCOS if re.match(x[0], n.upper())), None)
        limpo = re.sub(r"\s*-?\s*\(conglomerado\)\s*$", "", n)
        ch = k[1] if k else limpo.upper()
        o = B.setdefault(ch, {"k": ch, "curto": k[2] if k else limpo, "id": k[3] if k else None, "esc": ["bancos"] + (k[4] if k else []), "s": {}})
        if not k: o["curto"] = limpo
        if tq in o["s"]: raise SystemExit(f"ranking {tq}: {ch} aparece duas vezes")
        o["s"][tq] = [num(r[ix[j]]) for j in (0, 1, 2)]
for o in B.values():
    tem = sum(1 for v in o["s"].values() if v[2] > 0) >= max(2, len(o["s"]) / 2)
    for tq, v in o["s"].items():
        if v[2] == 0 and tem or v[0] < max(v[1], v[2]):
            o["s"][tq] = [None, v[1] or None, None if v[2] == 0 else v[2]]
            if o["id"]: avisos.append(f"{o['curto']} {tq}")
ult = tris[-1]
bancos = sorted((o for o in B.values() if o["id"] or (o["s"].get(ult) or [0])[0] and o["s"][ult][0] >= MIN_BANCO), key=lambda o: -((o["s"].get(ult) or [0])[0] or 0))

novo_desde = ANT["meta"]["novo_desde"] if ANT and ANT["meta"]["ref"] == iso(ref) and ANT["meta"]["tri"] == ult else HOJE
out = {"meta": {"ref": iso(ref), "ref_ant": iso(ant12), "tri": ult, "ref_tri": f"{ult[:4]}-{int(ult[5]) * 3 - 1:02d}", "tris": tris, "atualizado": HOJE, "novo_desde": novo_desde, "assinatura": assin,
                "url_coop": BC + "/estabilidadefinanceira/cooperados_cooperativa", "url_rank": BC + "/meubc/rankingreclamacoes", "sem_scr": avisos},
       "tot": tot, "datas": [iso(m) for m in datas], "inst": inst, "bancos": bancos}
with open(ARQ + ".tmp", "w", encoding="utf-8") as f: json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
os.replace(ARQ + ".tmp", ARQ)
print(json.dumps({"clientes": iso(ref), "tri": ult, "cooperativas": len(inst), "bancos": len(bancos), "kb": os.path.getsize(ARQ) // 1024}, ensure_ascii=False))
