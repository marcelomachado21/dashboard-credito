import json
from playwright.sync_api import sync_playwright
B = "http://localhost:8765/"
CASOS = [("pf", "", {}), ("pj_cg_dez", "", {"taxas-filtros": json.dumps({"seg": "PJ", "mod": "PJ|Conta garantida|Prefixado", "per": "2026-12", "jan": "2a"})}),
         ("itau", "", {"inst-comum": "C0080099", "inst-comum-nome": "Itaú"}), ("en", "?lang=en", {}), ("imob", "", {"taxas-filtros": json.dumps({"seg": "PF", "mod": "PF|Financiamento imobiliário com taxas de mercado|Pós-fixado referenciado em TR"})})]
with sync_playwright() as p:
    br = p.chromium.launch()
    for nome, q, ls in CASOS:
        for w, h, tag in ((1280, 900, "pc"), (390, 844, "cel")):
            if tag == "cel" and nome not in ("pf", "pj_cg_dez"): continue
            if tag == "pc" and nome != "pf": continue
            pg = br.new_page(viewport={"width": w, "height": h}); errs = []
            pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
            pg.goto(B + "index.html" + q); pg.evaluate("(ls) => { localStorage.clear(); for (const k in ls) localStorage.setItem(k, ls[k]); localStorage.setItem('menu-fechado','1'); }", ls)
            pg.goto(B + "index.html" + q + "#taxas"); pg.reload(); pg.wait_for_timeout(5500)
            pg.screenshot(path=f"out/shots/{nome}_{tag}.png", full_page=True)
            print(nome, tag, "erros:", errs[:5], "altura:", pg.evaluate("document.body.scrollHeight"))
            pg.close()
    pg = br.new_page(viewport={"width": 1280, "height": 900}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    for aba in ["visao", "ruralsfn", "safra", "carteira", "risco", "resultados", "rural", "quadro", "rankings", "posicao", "ficha", "fontes", "consignado", "expectativas", "territorio", "reneg", "concentracao", "recuperacao", "clientes", "taxas"]:
        pg.goto(B + "index.html#" + aba); pg.wait_for_timeout(3500)
        t = pg.evaluate("document.getElementById('view').innerText.slice(0,120)")
        print("aba", aba, "| erros:", errs[-3:], "|", t.replace("\n", " ")[:110]); errs.clear()
    pg.screenshot(path="out/shots/menu_taxas.png")
    for aba in ["clientes", "taxas"]:
        pm = br.new_page(viewport={"width": 390, "height": 844}); pm.goto(B + "index.html#" + aba); pm.wait_for_timeout(5000)
        print("largura celular", aba, pm.evaluate("document.documentElement.scrollWidth"), pm.evaluate("[...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > 392).slice(0,4).map(e => e.tagName + '.' + e.className + '#' + e.id).join(' | ')")); pm.close()
    for rep, arq in ((0, "index.html"), (1, "index_main.html")):
        pc = br.new_page(viewport={"width": 1280, "height": 900}); e2 = []; pc.on("pageerror", lambda e: e2.append(str(e)))
        pc.goto(B + arq + "#reneg"); pc.wait_for_timeout(3500); pc.goto(B + arq + "#concentracao"); pc.wait_for_timeout(6000)
        print("concentracao depois de reneg", arq, e2[:3], pc.evaluate("document.getElementById('view').innerText.slice(0,80)").replace("\n", " ")); pc.close()
    pg.goto(B + "index.html#fontes"); pg.wait_for_timeout(4000); pg.screenshot(path="out/shots/fontes.png", full_page=True)
    br.close()
