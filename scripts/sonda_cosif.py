"""Sonda: data de publicação (Last-Modified) dos balancetes Cosif de 2026."""
import urllib.request
C = "https://www.bcb.gov.br/content/estabilidadefinanceira/cosif"
def lm(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, method="HEAD", headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r: return r.headers.get("Last-Modified")
    except Exception as e: return str(e)[:40]
for m in range(4, 10):
    am = f"2026{m:02d}"
    print(am, "coop:", lm(f"{C}/Cooperativas-de-credito/{am}COOPERATIVAS.CSV.ZIP"), "| conglomerados:", lm(f"{C}/Conglomerados-prudenciais/{am}BLOPRUDENCIAL.CSV.ZIP"))
