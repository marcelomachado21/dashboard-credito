#!/usr/bin/env python3
"""Orquestrador da atualização do Dashboard de Crédito.

Roda os scripts numa cópia temporária de site/data, valida cada arquivo que mudou
e só então substitui o arquivo publicado. Arquivo reprovado fica como estava (último dado válido).
Grava site/data/status.json com o resultado de cada base, lido pela aba Fontes e metodologia.

Uso: python3 -I scripts/atualiza_tudo.py [--forcar]
  --forcar  roda os scripts sem --se-mudou (reprocessa tudo; usado no teste de paridade).
Variáveis: RAW_DIR (padrão: raw) para os arquivos brutos baixados do Banco Central.
"""
import json, os, sys, shutil, subprocess, time, datetime, urllib.request, tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
DATA = os.path.join(RAIZ, "site", "data")
RAW = os.path.abspath(os.environ.get("RAW_DIR", os.path.join(RAIZ, "raw")))
FORCAR = "--forcar" in sys.argv
_arg = lambda k: next((a.split("=", 1)[1].split(",") for a in sys.argv if a.startswith(k + "=")), None)
SO, EXCETO = _arg("--so"), _arg("--exceto") or []      # ex.: --so=territorio (terça) ou --exceto=territorio (segunda)
TEMPO = {"territorio": 3 * 3600, "concentracao": 4 * 3600}   # limite por script, em segundos (padrão 60 min); a concentração para sozinha (CONC_MINUTOS)
HOJE = datetime.date.today().isoformat()

BASES = [  # (arquivo, script, pasta de brutos)
    ("safra", "atualiza_sicor.py", os.path.join(RAW, "sicor")),
    ("safra_c", "atualiza_sicor.py --taxa=c", os.path.join(RAW, "sicor")),    # só taxa controlada (filtro Taxa da aba Safra)
    ("safra_l", "atualiza_sicor.py --taxa=l", os.path.join(RAW, "sicor")),    # só taxa livre
    ("reneg", "atualiza_reneg.py", os.path.join(RAW, "sicor")),      # depois da safra: usa os recortes dela
    ("reneg_c", "atualiza_reneg.py --taxa=c", os.path.join(RAW, "sicor")),    # só taxa controlada (filtro Taxa da aba Renegociação)
    ("reneg_l", "atualiza_reneg.py --taxa=l", os.path.join(RAW, "sicor")),    # só taxa livre
    ("risco", "atualiza_risco.py", os.path.join(RAW, "bcb")),
    ("posicao", "atualiza_posicao.py", os.path.join(RAW, "bcb")),
    ("historico", "atualiza_historico.py", os.path.join(RAW, "bcb")),   # depois da posição: usa a lista de instituições, os recortes e a carteira dela
    ("clientes", "atualiza_clientes.py", os.path.join(RAW, "bcb")),     # cooperados (Documento 5300) e clientes por banco; usa a lista de instituições da posição
    ("resultados", "atualiza_resultados.py", os.path.join(RAW, "bcb")),
    ("carteira", "atualiza_carteira.py", os.path.join(RAW, "bcb")),
    ("focus", "atualiza_focus.py", os.path.join(RAW, "bcb")),
    ("cambio", "atualiza_cambio.py", os.path.join(RAW, "bcb")),     # PTAX para a chave R$ / US$
    ("taxas", "atualiza_taxas.py", os.path.join(RAW, "bcb")),       # taxas de juros por modalidade e instituição (janelas de 5 dias úteis e imobiliário mensal)
    ("territorio", "atualiza_territorio.py", os.path.join(RAW, "sicor")),
    ("concentracao", "atualiza_concentracao.py", os.path.join(RAW, "cdsfn")),   # 1ª segunda do mês; usa a posição (universo)
]
EXTRA = {}     # arquivos gerados pelo mesmo script, validados e trocados à parte
SUBDIR = {"safra": ["safra_uf", "safra_inst"], "safra_c": ["safra_c_uf", "safra_c_inst"], "safra_l": ["safra_l_uf", "safra_l_inst"], "reneg": ["reneg_inst"], "reneg_c": ["reneg_c_inst"], "reneg_l": ["reneg_l_inst"], "carteira": ["carteira_inst"], "territorio": ["territorio_uf"]}   # arquivos por UF e por instituição, trocados junto com o arquivo principal
SEMPRE = {"concentracao": ["concentracao_controle.json", "baixas.json"]}   # controle da carga e baixas para prejuízo (conferidas no script): gravados sempre que o script roda até o fim


def ler(p):
    try:
        with open(p, encoding="utf-8") as f: return json.load(f)
    except Exception: return None


def getjson(url, tries=5):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "dashboard-credito"}), timeout=120) as r:
                return json.load(r)
        except Exception:
            if i == tries - 1: raise
            time.sleep(10 * (i + 1))


def sgs_ultimos(cod, n=3):
    d = getjson(f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{cod}/dados/ultimos/{n}?formato=json")
    return {f"{x['data'][6:10]}-{x['data'][3:5]}": float(x["valor"]) for x in d}


# ---------------- checagens (as mesmas que a rotina do Claude fazia) ----------------
def faixa(v, lo, hi, nome):
    if v is None or not (lo <= v <= hi): raise AssertionError(f"{nome} = {v}, fora da faixa {lo} a {hi}")


def nao_recua(novo, velho, nome):
    if velho and novo and str(novo) < str(velho): raise AssertionError(f"{nome} recuou: {velho} → {novo}")


def chk_safra(n, a):
    m = n["meta"]; nao_recua(m["ref"], (a or {}).get("meta", {}).get("ref"), "referência do SICOR")
    S = m["safra_atual"]; tot = sum(sum(r[:4]) for r in n["serie"]["sfn"]["BR"][str(S - 1)])
    faixa(tot, 300_000, 450_000, f"safra {S - 1} do SFN (R$ mi)")
    if len(n["inst"]) <= 350: raise AssertionError(f"só {len(n['inst'])} instituições no SICOR")
    for g in ("coop_mg", "top5", "crediminas", "cong_sicoob"):
        if g not in n["comp"][str(S)]: raise AssertionError(f"recorte {g} ausente na safra")


def chk_safra_tx(n, a, tx):
    """Arquivos só de taxa controlada ou livre: mesma referência do arquivo de todas as taxas e soma coerente com ele."""
    m = n["meta"]; nao_recua(m["ref"], (a or {}).get("meta", {}).get("ref"), "referência do SICOR")
    if m.get("taxa") != tx: raise AssertionError(f"arquivo de taxa {m.get('taxa')} no lugar de {tx}")
    tot = ler(os.path.join(DATA, "safra.json")) or {}
    if tot and tot["meta"]["ref"] != m["ref"]: raise AssertionError(f"referência {m['ref']} diferente da safra de todas as taxas ({tot['meta']['ref']})")
    S = m["safra_atual"]; v = sum(sum(r[:4]) for r in n["serie"]["sfn"]["BR"][str(S - 1)])
    if tot:
        t = sum(sum(r[:4]) for r in tot["serie"]["sfn"]["BR"][str(S - 1)])
        faixa(v / t * 100 if t else None, 45 if tx == "c" else 10, 90 if tx == "c" else 55, f"peso da taxa {tx} na safra {S - 1} do SFN (%)")


def chk_reneg_tx(n, a, tx):
    """Renegociações só de taxa controlada ou livre: mesma referência do arquivo de todas as taxas e total menor que ele."""
    m = n["meta"]; nao_recua(m["ref"], (a or {}).get("meta", {}).get("ref"), "referência das renegociações")
    if m.get("taxa") != tx: raise AssertionError(f"arquivo de taxa {m.get('taxa')} no lugar de {tx}")
    tot = ler(os.path.join(DATA, "reneg.json")) or {}
    if tot and tot["meta"]["ref"] != m["ref"]: raise AssertionError(f"referência {m['ref']} diferente das renegociações de todas as taxas ({tot['meta']['ref']})")
    sv = lambda d: sum(x[1] for x in d["serie"]["sfn"]["todas"]["mes"])
    if tot and sv(n) > sv(tot) * 1.001: raise AssertionError("total da taxa maior que o de todas as taxas")


def chk_risco(n, a):
    refs, ar = n["meta"]["refs"], (a or {}).get("meta", {}).get("refs", {})
    for k in refs: nao_recua(refs[k], ar.get(k), f"referência {k}")
    u = n["scr"]["serie"]["BR"]["sfn"]["total"][-1]
    s = sgs_ultimos(21082, 6)
    if u["d"] in s and abs(u["inad"] - s[u["d"]]) > 0.3:
        raise AssertionError(f"inadimplência SCR.data {u['inad']} contra SGS 21082 {s[u['d']]} em {u['d']}")
    faixa(n["ifd"]["serie"]["sfn"][-1]["basil"], 12, 25, "Basileia do SFN (IF.data)")
    if not n["scr"].get("rural_fin"): raise AssertionError("scr.rural_fin ausente")
    for g in ("coop_mg", "top5"):
        if g not in n["cosif"]["serie"]: raise AssertionError(f"recorte {g} ausente nos estágios")


def chk_posicao(n, a):
    t = n["meta"]["ref"]; nao_recua(t, (a or {}).get("meta", {}).get("ref"), "referência do IF.data")
    tri, ant = n["meta"]["trimestres"], (a or {}).get("meta", {}).get("trimestres", [])
    falta = [q for q in ant if q >= tri[0] and q not in tri] if tri else ant
    if len(tri) < len(ant) or falta: raise AssertionError(f"trimestres incompletos: {tri} (antes {ant})")
    ano = f"{int(t[:4]) - 1}{t[4:]}"
    if ano not in tri: raise AssertionError(f"falta o trimestre {ano}, base da variação em 12 meses")
    faixa(n["agg"]["sfn"][t]["basil"], 12, 25, "Basileia do SFN")
    c = n["agg"]["coop"][t].get("cli"); faixa(c / 1e6 if c else None, 3, 40, "clientes com crédito ativo nas cooperativas (milhões, IF.data rel. 10)")
    for g, lo, hi in (("crediminas", 55, 80), ("cecremge", 40, 65)):
        k = sum(1 for i in n["inst"] if g in i["escopos"])
        if not lo <= k <= hi: raise AssertionError(f"{k} filiadas na {g}, esperado entre {lo} e {hi}")


def chk_historico(n, a):
    m = n["meta"]; nao_recua(m["ref"], (a or {}).get("meta", {}).get("ref"), "referência do histórico (IF.data)")
    d = m["datas"]
    if d[0] != "2020-12": raise AssertionError(f"histórico começa em {d[0]}, esperado dez/20")
    for x, y in zip(d, d[1:]):
        if (int(y[:4]) * 12 + int(y[5:])) - (int(x[:4]) * 12 + int(x[5:])) != 6: raise AssertionError(f"semestre faltando entre {x} e {y}")
    if len(n["inst"]) < 800: raise AssertionError(f"só {len(n['inst'])} instituições no histórico")
    at = n["agg"]["coop"]["at"][-1]; faixa(at / 1e6 if at else None, 0.4, 4.0, "ativo das cooperativas (R$ tri)")
    b = n["agg"]["sfn"]; faixa(b["pr"][-1] / b["rwa"][-1] * 100 if b["pr"][-1] and b["rwa"][-1] else None, 12, 25, "Basileia do SFN no histórico")
    cl = n["agg"]["coop"].get("cli") or []
    if sum(1 for x in cl if x) < len(d) - 1: raise AssertionError(f"clientes das cooperativas em {sum(1 for x in cl if x)} de {len(d)} semestres")
    faixa(cl[-1] / 1e6 if cl and cl[-1] else None, 3, 40, "clientes com crédito ativo nas cooperativas (milhões) no histórico")
    for g, lo, hi in (("crediminas", 55, 80), ("cecremge", 40, 65)):
        k = sum(1 for x in n["agg"][g]["at"] if x is not None)
        if k < len(d) - 1: raise AssertionError(f"{g}: ativo em {k} de {len(d)} semestres")


def chk_clientes(n, a):
    """Cooperados e clientes: datas não recuam, envio quase completo, soma coerente com o Panorama e grandes bancos presentes."""
    m, am = n["meta"], (a or {}).get("meta", {}); nao_recua(m["ref"], am.get("ref"), "mês do Documento 5300"); nao_recua(m["tri"], am.get("tri"), "trimestre do ranking")
    T = n["tot"]; faixa(T["t"][-1] / 1e6, 18, 45, "cooperados do SNCC (milhões, soma)")
    faixa(T["proc"][-1] / T["esp"][-1] * 100 if T["proc"][-1] and T["esp"][-1] else None, 90, 100.5, "documentos 5300 processados (%)")
    for x, y, d in zip(T["t"][-24:], T["t"][-23:], T["d"][-23:]): faixa((y / x - 1) * 100, -3, 5, f"variação mensal dos cooperados em {d} (%)")
    if "2025-12" in T["d"]: faixa(T["t"][T["d"].index("2025-12")] / 21.2e6, 1.0, 1.3, "soma de dez/25 sobre os CPF/CNPJ distintos do Panorama (21,2 mi)")
    if sum(1 for x in n["inst"].values() if x["t"][-1]) < 600: raise AssertionError("menos de 600 cooperativas com cooperados no último mês")
    B = {b["k"]: b for b in n["bancos"]}
    for k, lo, hi in (("caixa", 120, 220), ("bradesco", 80, 160), ("itau", 70, 150), ("bb", 60, 130), ("santander", 50, 120), ("nubank", 90, 200), ("inter", 30, 100)):
        v = (B.get(k, {}).get("s", {}).get(m["tri"]) or [None])[0]; faixa(v / 1e6 if v else None, lo, hi, f"clientes de {k} (milhões)")


def chk_taxas(n, a):
    """Taxas de juros: períodos não recuam, histórico desde 2012 sem mês faltando, cobertura e faixas plausíveis, Banco Sicoob e Banco Sicredi presentes."""
    m, am = n["meta"], (a or {}).get("meta", {}); nao_recua(m["ult"][1], (am.get("ult") or [None, None])[1], "janela mais recente das taxas"); nao_recua(m["imob"], am.get("imob"), "mês do imobiliário")
    if m["meses"][0] != "2012-01": raise AssertionError(f"série começa em {m['meses'][0]}, esperado jan/12")
    for x, y in zip(m["meses"], m["meses"][1:]):
        if (int(y[:4]) * 12 + int(y[5:])) - (int(x[:4]) * 12 + int(x[5:])) != 1: raise AssertionError(f"mês faltando entre {x} e {y}")
    ativas = [j for j, x in enumerate(n["mods"]) if x.get("ativa")]
    if sum(1 for j in ativas if n["mods"][j]["fonte"] == "D") < 18: raise AssertionError(f"só {sum(1 for j in ativas if n['mods'][j]['fonte'] == 'D')} modalidades PF e PJ no período mais recente")
    ii = {i for v in n["ult"].values() for i, *_ in v}
    if len(ii) < 120: raise AssertionError(f"só {len(ii)} instituições no período mais recente")
    ks = {n["inst"][i]["k"] for i in ii}
    for k in ("bancosicoob", "bancosicredi", "bb", "caixa", "itau", "bradesco", "santander"):
        if k not in ks: raise AssertionError(f"{k} sem taxa no período mais recente")
    med = lambda v: sorted(v)[len(v) // 2]
    for nome, lo, hi in (("Cheque especial", 3, 20), ("Crédito pessoal consignado INSS", 0.8, 3.5), ("Capital de giro com prazo superior a 365 dias", 0.8, 6)):
        j = next((j for j in ativas if n["mods"][j]["nome"] == nome and n["mods"][j]["seg"] in ("PF", "PJ") and n["mods"][j]["idx"] == "Prefixado"), None)
        if j is None: raise AssertionError(f"modalidade {nome} ausente")
        faixa(med([x[1] for x in n["ult"][str(j)]]), lo, hi, f"mediana de {nome} (% a.m.)")
    for v in n["ult"].values():
        if any(not 0 <= x[1] <= 40 for x in v): raise AssertionError("taxa ao mês fora de 0 a 40%")


def chk_resultados(n, a):
    nao_recua(n["meta"]["ref"], (a or {}).get("meta", {}).get("ref"), "referência dos balancetes")
    for g in ("sfn", "coop"): faixa(n["agg"][g]["r12"][-1]["roe"], 5, 30, f"ROE 12 meses ({g})")
    if "top5" not in n["agg"]: raise AssertionError("agregado top5 ausente")
    bb = next((x for x in n["inst"] if x["id"] == "C0080329"), None)
    if not bb or not bb.get("sem") or not bb["sem"][-1]["lucro"] > 0: raise AssertionError("lucro do BB ausente ou não positivo")


def chk_carteira(n, a):
    refs, ar = n["meta"]["refs"], (a or {}).get("meta", {}).get("refs", {})
    for k in refs: nao_recua(refs[k], ar.get(k), f"referência {k}")
    u = n["sgs"]["20539"]["p"][-1]; s = sgs_ultimos(20539, 3)
    if u["d"] in s and abs(u["v"] - s[u["d"]]) > 1: raise AssertionError(f"saldo SFN {u['v']} difere do SGS 20539 ({s[u['d']]})")
    if "top5" not in n["cosif"]: raise AssertionError("recorte top5 ausente na carteira")


def chk_focus(n, a):
    nao_recua(n["meta"]["ref"], (a or {}).get("meta", {}).get("ref"), "data do Focus")
    for k in ("ipca", "pib", "cambio", "selic"):
        if not n["atual"].get(k): raise AssertionError(f"Focus sem {k}")
    faixa(n["atual"]["selic"][n["meta"]["anos"][0]]["v"], 2, 30, "Selic esperada")


def chk_cambio(n, a):
    """PTAX: data não recua, cotação plausível e média mensal igual à série 3698 do SGS (câmbio, venda, média do mês)."""
    nao_recua(n["meta"]["ref"], (a or {}).get("meta", {}).get("ref"), "data da PTAX")
    faixa(n["ult"]["v"], 3, 10, "PTAX de venda (R$/US$)")
    if len(n["fim"]) < 70: raise AssertionError(f"só {len(n['fim'])} meses de PTAX")
    s = sgs_ultimos(3698, 3)
    for m, x in s.items():
        if m in n["media"] and abs(n["media"][m] - x) > 0.01: raise AssertionError(f"PTAX média de {m} ({n['media'][m]}) difere do SGS 3698 ({x})")


def chk_territorio(n, a):
    """Brasil por UF (cada UF tem seu arquivo em territorio_uf/; UF que falha fica com o anterior e aparece em meta.ufs)."""
    nao_recua(n["meta"]["ref"], (a or {}).get("meta", {}).get("ref"), "referência do território")
    ok = [u for u, x in n["meta"]["ufs"].items() if x.get("situacao") == "ok"]
    if len(ok) < 14: raise AssertionError(f"só {len(ok)} UFs com dado novo do SICOR por município")
    if n["meta"]["ufs"].get("MG", {}).get("situacao") != "ok": raise AssertionError("MG sem dado novo")
    if n["meta"]["ufs"]["MG"].get("municipios", 0) < 700: raise AssertionError(f"só {n['meta']['ufs']['MG'].get('municipios')} municípios de MG com operação")
    if len(n["mun"]) < 25: raise AssertionError(f"só {len(n['mun'])} UFs no total do Brasil")
    tot = sum(v[4] + v[5] for v in n["mun"].values()) / 1000
    faixa(tot, 150, 900, "custeio + investimento no Brasil na safra anterior inteira (R$ bi)")


def chk_reneg(n, a):
    """Renegociações (microdados do SICOR): referência não recua, SFN com volume e instituições identificadas."""
    nao_recua(n["meta"]["ref"], (a or {}).get("meta", {}).get("ref"), "referência das renegociações")
    totv = lambda d: sum(x[1] for x in d["serie"]["sfn"]["todas"]["mes"]) / 1000 if "mes" in d["serie"]["sfn"]["todas"] and len(d["serie"]["sfn"]["todas"]["mes"][0]) > 3 else None
    tot = totv(n)
    faixa(tot, 5, 1000, f"renegociações no SFN desde {n['meta']['desde'][:7]} (R$ bi)")
    if len(n["inst"]) < 50: raise AssertionError(f"só {len(n['inst'])} instituições com renegociação")
    if (n["meta"].get("sem_instituicao_pct") or 0) > 10: raise AssertionError(f"{n['meta']['sem_instituicao_pct']}% do valor sem instituição identificada")
    if a and a.get("serie", {}).get("sfn", {}).get("todas") and a["meta"].get("desde") == n["meta"]["desde"] and totv(a):
        if tot < 0.9 * totv(a): raise AssertionError("total renegociado caiu mais de 10% em relação à versão publicada")


def chk_concentracao(n, a):
    """Maiores devedores: referência não recua; ponto já publicado não muda nem some (salvo o que veio de comparativo);
    faixas dentro de 0 a 100 e crescentes."""
    nao_recua(n["meta"].get("ref"), (a or {}).get("meta", {}).get("ref"), "semestre de referência da concentração")
    novo = {(i["id"], s, k): f[1] for i in n["inst"] for s, p in i["s"].items() for k, f in p["f"].items()}
    for i in n["inst"]:
        for s, p in i["s"].items():
            ps = [p["f"][k][1] for k in sorted(p["f"], key=int)]
            if any(not 0 < x <= 100 for x in ps) or any(ps[j] > ps[j + 1] + 0.051 for j in range(len(ps) - 1)):
                raise AssertionError(f"faixas inválidas em {i['id']} {s}: {ps}")
    if a and os.environ.get("ACEITAR_MUDANCA") != "1":
        # ponto que veio da coluna comparativa de um documento posterior ("de") pode ser trocado pelo do próprio semestre
        mud = [(k, v, novo.get(k)) for i in a.get("inst", []) for s, p in i["s"].items() if not p.get("de") for k2, f in p["f"].items()
               for k, v in [((i["id"], s, k2), f[1])] if novo.get(k) is None or abs(novo[k] - v) > 0.011]
        if mud: raise AssertionError(f"{len(mud)} pontos já publicados mudariam ou sumiriam, ex.: {mud[:3]}")
    if sum(len(i["s"]) for i in n["inst"]) < sum(len(i["s"]) for i in (a or {}).get("inst", [])):
        raise AssertionError("menos pontos publicados que na versão anterior")


CHK = {"taxas": chk_taxas, "clientes": chk_clientes, "reneg_c": lambda n, a: chk_reneg_tx(n, a, "c"), "reneg_l": lambda n, a: chk_reneg_tx(n, a, "l"), "safra_c": lambda n, a: chk_safra_tx(n, a, "c"), "safra_l": lambda n, a: chk_safra_tx(n, a, "l"), "cambio": chk_cambio, "historico": chk_historico, "concentracao": chk_concentracao, "reneg": chk_reneg, "focus": chk_focus, "territorio": chk_territorio, "safra": chk_safra, "risco": chk_risco, "posicao": chk_posicao, "resultados": chk_resultados, "carteira": chk_carteira}

# ---------------- estabilidade: um dado já publicado não pode mudar muito de uma rodada para outra ----------------
# Pega pontos que já existiam na versão publicada (meses passados, contagem de filiadas por grupo) e compara com a
# versão nova. Se um grupo some, troca de tamanho ou o histórico muda além do limite, a base nova é recusada e o
# painel continua com a anterior. Mudança intencional (nova regra de cálculo): rodar com ACEITAR_MUDANCA=1.
GRUPOS = ("sfn", "coop", "bancos", "top5", "sicoob", "sicredi", "cresol", "unicred", "sicoob_mg", "coop_mg",
          "crediminas", "cecremge", "solteiras", "solteiras_mg")
LIM_HIST, LIM_N = 0.10, 0.15          # histórico: até 10% de revisão; contagem de instituições por grupo: até 15%


def pontos(nome, d):
    P = {}
    if not d: return P
    # renegociação: a lista é de quem renegociou no período (fluxo), e os recortes vêm da safra, já checada; contagem não se aplica
    if nome not in ("reneg", "reneg_c", "reneg_l", "concentracao") and isinstance(d.get("inst"), list) and d["inst"] and "escopos" in d["inst"][0]:
        for g in GRUPOS:
            P[("filiadas", g)] = sum(1 for i in d["inst"] if g in i.get("escopos", []))
    if nome == "carteira":
        for g in GRUPOS:
            for x in d.get("cosif", {}).get(g, [])[:-1]: P[("carteira Cosif", g, x["d"])] = x["tot"]
        for k, v in d.get("sgs", {}).items():
            for x in v.get("p", [])[:-2]: P[("SGS", k, x["d"])] = x["v"]
    elif nome == "risco":
        for fonte in ("cosif", "ifd"):
            for g in GRUPOS:
                for x in d.get(fonte, {}).get("serie", {}).get(g, [])[:-1]: P[(f"carteira {fonte}", g, x["d"])] = x.get("cart")
    elif nome == "posicao":
        for g in GRUPOS:
            for t, v in sorted(d.get("agg", {}).get(g, {}).items())[:-1]: P[("carteira IF.data", g, t)] = v.get("cart_ifd", v.get("cart"))   # antes de dez/26 a "cart" era a do IF.data
    elif nome == "clientes":
        for t, v in list(zip(d.get("tot", {}).get("d", []), d.get("tot", {}).get("t", [])))[:-1]: P[("cooperados", "SNCC", t)] = v
        for b in d.get("bancos", []):
            if b.get("id"):
                for t, v in b["s"].items(): P[("clientes", b["k"], t)] = v[0]
    elif nome == "taxas":           # mediana de cada modalidade em cada mês já fechado (o mês corrente ainda pode ganhar a janela inicial)
        ms = d.get("meta", {}).get("meses", [])
        for j, L in d.get("s", {}).items():
            for k, mm in enumerate(ms[:-1]):
                v = sorted(r[2][k - r[1]] for r in L if r[1] <= k < r[1] + len(r[2]) and r[2][k - r[1]] is not None)
                if len(v) >= 5: P[("mediana das taxas", d["mods"][int(j)]["seg"] + " " + d["mods"][int(j)]["nome"] + " " + d["mods"][int(j)]["idx"], mm)] = v[len(v) // 2]
    elif nome == "historico":
        dts = d.get("meta", {}).get("datas", [])
        for g in GRUPOS:
            at = d.get("agg", {}).get(g, {}).get("at") or []
            for j, t in enumerate(dts[:-1]):
                if j < len(at): P[("ativo IF.data", g, t)] = at[j]
    elif nome == "resultados":
        for g in GRUPOS:
            a = d.get("agg", {}).get(g)
            if a:
                P[("instituições no agregado", g)] = a.get("n")
                for x in a.get("r12", [])[:-1]: P[("receita 12m", g, x["d"])] = x.get("rec")
    elif nome == "safra":
        ref = d["meta"]["ref"][:7]; y, m = int(ref[:4]), int(ref[5:])
        lim = f"{y - (m <= 3)}-{(m - 4) % 12 + 1:02d}"        # só meses fechados há mais de 3 meses (o SICOR ainda recebe registros)
        for g in GRUPOS:
            for sf, rows in d.get("serie", {}).get(g, {}).get("BR", {}).items():
                for i, r in enumerate(rows):
                    mm = (i + 6) % 12 + 1; yy = int(sf) - 1 + (mm <= 6)
                    if f"{yy}-{mm:02d}" < lim: P[("contratação SICOR", g, f"{yy}-{mm:02d}")] = sum(r[:4])
    return P


def chk_estavel(nome, n, a):
    if os.environ.get("ACEITAR_MUDANCA") == "1": return
    pv, pn = pontos(nome, a), pontos(nome, n)
    erros = []
    for k, v in pv.items():
        if not v: continue
        w = pn.get(k)
        if k[0] in ("filiadas", "instituições no agregado"):
            if w is None or abs(w - v) > max(3, LIM_N * v): erros.append(f"{k[0]} em {k[1]}: {v} → {w}")
        elif k in pn and (w is None or abs(w / v - 1) > LIM_HIST) and abs(v) > 1e-6:
            erros.append(f"{k[0]} de {k[1]} em {k[2]}: {v} → {w}")
    if erros:
        raise AssertionError(f"dado já publicado mudaria ({len(erros)} pontos), ex.: " + "; ".join(erros[:4]))


def ref_de(nome, d):
    m = (d or {}).get("meta", {})
    return m.get("refs") or m.get("ref")


def main():
    t0 = time.time()
    status_ant = ler(os.path.join(DATA, "status.json")) or {}
    tmp = tempfile.mkdtemp(prefix="dash_")
    for f in os.listdir(DATA):
        if f.endswith(".json") and f != "status.json": shutil.copy2(os.path.join(DATA, f), tmp)
    for sd in (x for v in SUBDIR.values() for x in v):
        if os.path.isdir(os.path.join(DATA, sd)): shutil.copytree(os.path.join(DATA, sd), os.path.join(tmp, sd))
    bases = {}
    for nome, script, raw in BASES:
        if (SO and nome not in SO) or nome in EXCETO:          # base de outro dia: mantém a situação anterior
            if nome in status_ant.get("bases", {}): bases[nome] = status_ant["bases"][nome]
            continue
        os.makedirs(raw, exist_ok=True)
        p_pub, p_tmp = os.path.join(DATA, nome + ".json"), os.path.join(tmp, nome + ".json")
        antes = open(p_tmp, "rb").read() if os.path.exists(p_tmp) else b""
        sc, *xarg = script.split()
        cmd = [sys.executable, "-I", os.path.join(AQUI, sc), raw, tmp] + xarg + ([] if FORCAR else ["--se-mudou"])
        ti = time.time(); r = None
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=TEMPO.get(nome, 3600))
        except subprocess.TimeoutExpired:
            pass
        ok_run = r is not None and r.returncode == 0
        if ok_run:                                                 # controle de carga: vale mesmo se o arquivo publicado for recusado
            for ex in SEMPRE.get(nome, []):
                if os.path.exists(os.path.join(tmp, ex)): shutil.copy2(os.path.join(tmp, ex), os.path.join(DATA, ex))
        saida = (r.stdout.strip().splitlines() or [""])[-1][:300] if r else f"tempo esgotado ({TEMPO.get(nome, 3600) // 60} min)"
        b = {"segundos": round(time.time() - ti), "saida": saida, "verificado": HOJE}
        if not ok_run:
            b.update(situacao="falhou", motivo=((r.stderr.strip().splitlines() or ["sem mensagem"])[-1][:300] if r else saida))
            if os.path.exists(p_pub): shutil.copy2(p_pub, p_tmp)
        else:
            depois = open(p_tmp, "rb").read()
            if depois == antes:
                b["situacao"] = "sem mudança"
            else:
                novo, velho = ler(p_tmp), ler(p_pub)
                try:
                    CHK[nome](novo, velho); chk_estavel(nome, novo, velho); shutil.copy2(p_tmp, p_pub); b["situacao"] = "atualizado"
                    for sd in SUBDIR.get(nome, []):
                        if os.path.isdir(os.path.join(tmp, sd)):
                            shutil.rmtree(os.path.join(DATA, sd), ignore_errors=True); shutil.copytree(os.path.join(tmp, sd), os.path.join(DATA, sd))
                except Exception as e:
                    b.update(situacao="reprovado", motivo=f"{type(e).__name__}: {e}"[:300])
        b["ref"] = ref_de(nome, ler(p_pub))
        if (ler(p_pub) or {}).get("meta", {}).get("alerta"): b["alerta"] = ler(p_pub)["meta"]["alerta"]     # aviso do próprio script (ex.: base legal nova)
        if nome == "territorio":                                  # UFs que ficaram com o dado anterior
            mt = [f"{u} ({x.get('motivo', '')[:60]})" for u, x in ((ler(p_pub) or {}).get("meta", {}).get("ufs") or {}).items() if x.get("situacao") != "ok"]
            if mt: b["alerta"] = "UFs com o dado anterior: " + "; ".join(mt)
        bases[nome] = b
        for ex in EXTRA.get(nome, []):       # saídas extras do mesmo script
            pe_pub, pe_tmp = os.path.join(DATA, ex + ".json"), os.path.join(tmp, ex + ".json")
            be = {"segundos": 0, "saida": f"gerado por {script}"}
            nv, vl = ler(pe_tmp), ler(pe_pub)
            if not ok_run or nv is None:
                be.update(situacao="falhou" if not ok_run else "sem mudança", motivo=b.get("motivo") if not ok_run else None)
                if nv is None and ok_run: be["situacao"] = "falhou"; be["motivo"] = "arquivo não gerado (ver aviso no log)"
            elif vl is not None and nv == vl:
                be["situacao"] = "sem mudança"
            else:
                try:
                    CHK[ex](nv, vl); shutil.copy2(pe_tmp, pe_pub); be["situacao"] = "atualizado"
                except Exception as e:
                    be.update(situacao="reprovado", motivo=f"{type(e).__name__}: {e}"[:300])
            be["ref"] = ref_de(ex, ler(pe_pub)); bases[ex] = {k: v for k, v in be.items() if v is not None}
            print(f"{ex}: {be['situacao']} · {be['ref']}" + (f" · {be.get('motivo')}" if be.get("motivo") else ""), flush=True)
        print(f"{nome}: {b['situacao']} · {b['ref']} · {b['segundos']} s" + (f" · {b.get('motivo')}" if b.get("motivo") else ""), flush=True)
    shutil.rmtree(tmp, ignore_errors=True)
    cad = ler(os.path.join(DATA, "cadastro_coop.json")) or {}
    if cad: bases["cadastro"] = {"situacao": "alerta" if cad.get("alerta") else "ok", "ref": cad.get("data"), **({"motivo": cad["alerta"]} if cad.get("alerta") else {})}
    st = {"verificado_em": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
          "forcado": FORCAR, "segundos": round(time.time() - t0), "bases": bases,
          "ultima_atualizacao": HOJE if any(b["situacao"] == "atualizado" for b in bases.values()) else status_ant.get("ultima_atualizacao")}
    with open(os.path.join(DATA, "status.json"), "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    # código de saída 0 mesmo com falha parcial: o painel mantém o último dado válido e mostra o status
    return 0


if __name__ == "__main__":
    sys.exit(main())
