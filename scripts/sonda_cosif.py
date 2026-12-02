"""Sonda: quais meses de balancete Cosif (cooperativas 4010 e conglomerados 4060) e de IF.data estão publicados em 2026."""
import urllib.request, json
C = "https://www.bcb.gov.br/content/estabilidadefinanceira/cosif"
def existe(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, method="HEAD", headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r: return r.status
    except Exception as e: return str(e)[:60]
for m in range(1, 13):
    am = f"2026{m:02d}"
    print(am, "coop:", existe(f"{C}/Cooperativas-de-credito/{am}COOPERATIVAS.CSV.ZIP"), "| conglomerados:", existe(f"{C}/Conglomerados-prudenciais/{am}BLOPRUDENCIAL.CSV.ZIP"), "| bancos:", existe(f"{C}/Bancos/{am}BANCOS.CSV.ZIP"))
for am in ("202609", "202612"):
    u = f"https://olinda.bcb.gov.br/olinda/servico/IFDATA/versao/v1/odata/IfDataValores(AnoMes=@AnoMes,TipoInstituicao=@TipoInstituicao,Relatorio=@Relatorio)?@AnoMes={am}&@TipoInstituicao=1&@Relatorio='1'&$top=3&$format=json"
    try:
        with urllib.request.urlopen(u, timeout=120) as r: print("IF.data", am, len(json.loads(r.read())["value"]), "linhas")
    except Exception as e: print("IF.data", am, e)
