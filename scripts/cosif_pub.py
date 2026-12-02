"""Data de publicação dos balancetes Cosif no site do BC (cabeçalho Last-Modified).

O BC às vezes republica meses já publicados (em 30/11/2026, abr a set/26 saíram juntos). Guardar a data mais recente
de publicação dos arquivos usados deixa a rotina reprocessar quando um mês antigo é republicado, mesmo sem mês novo.
"""
import urllib.request, email.utils

COSIF = "https://www.bcb.gov.br/content/estabilidadefinanceira/cosif"
UA = {"User-Agent": "Mozilla/5.0 dashboard-credito"}


def _lm(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA, method="HEAD"), timeout=60) as r:
            h = r.headers.get("Last-Modified")
            return email.utils.parsedate_to_datetime(h).strftime("%Y-%m-%dT%H:%M:%SZ") if h else None
    except Exception:
        return None


def publicacao(meses):
    """Data de publicação mais recente entre os arquivos de cooperativas (4010) e conglomerados (4060) dos meses dados."""
    datas = [d for am in meses for d in (_lm(f"{COSIF}/Cooperativas-de-credito/{am}COOPERATIVAS.CSV.ZIP"),
                                         _lm(f"{COSIF}/Conglomerados-prudenciais/{am}BLOPRUDENCIAL.CSV.ZIP")) if d]
    return max(datas) if datas else None
