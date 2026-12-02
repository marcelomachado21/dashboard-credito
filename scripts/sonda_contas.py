"""Sonda: contas do balancete Cosif de jun/26 (doc 4010 e 4060) para achar bruto, perda esperada e outras operações de crédito."""
import io, zipfile, urllib.request, sys, os
import pandas as pd
C = "https://www.bcb.gov.br/content/estabilidadefinanceira/cosif"
ALVO = {"42898825": "Credicom", "38588174": "Credicope"}
for pasta, arq, doc, key, filtro in (("Cooperativas-de-credito", "202606COOPERATIVAS.CSV.ZIP", "4010", "CNPJ", ALVO),
                                     ("Conglomerados-prudenciais", "202606BLOPRUDENCIAL.CSV.ZIP", "4060", "COD_CONGL", {"C0080329": "BB"})):
    b = urllib.request.urlopen(urllib.request.Request(f"{C}/{pasta}/{arq}", headers={"User-Agent": "Mozilla/5.0"}), timeout=600).read()
    with zipfile.ZipFile(io.BytesIO(b)) as z, z.open(z.namelist()[0]) as f:
        txt = io.TextIOWrapper(f, encoding="latin1")
        for _ in range(3): next(txt)
        df = pd.read_csv(txt, sep=";", dtype=str)
    df.columns = [c.lstrip("#") for c in df.columns]
    print(arq, list(df.columns))
    df = df[(df.DOCUMENTO == doc) & df[key].isin(filtro)]
    df["v"] = pd.to_numeric(df.SALDO.str.replace(",", ".", regex=False), errors="coerce").fillna(0) / 1e6
    for (k, conta, nome), v in df.groupby([key, "CONTA", "NOME_CONTA"]).v.sum().items():
        if conta[:2] in ("16", "17", "18", "19", "14", "13", "11", "12", "10") and conta[:1] == "1" and (conta[2:4] == "00" or conta[:2] in ("16", "18", "19") or conta[:2] == "14"):
            print(filtro[k], conta, nome[:80], round(v, 1))
