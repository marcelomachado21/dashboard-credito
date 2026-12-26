from playwright.sync_api import sync_playwright
U = "https://marcelomachado21.github.io/dashboard-credito/"
with sync_playwright() as p:
    br = p.chromium.launch()
    for w, h, tag in ((1280, 900, "pc"), (390, 844, "cel")):
        pg = br.new_page(viewport={"width": w, "height": h}); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(U + "?v=" + tag + "#taxas", wait_until="networkidle"); pg.evaluate("localStorage.setItem('menu-fechado','1')"); pg.reload(wait_until="networkidle"); pg.wait_for_timeout(6000)
        print(tag, "erros:", errs[:3], "| stamp:", pg.evaluate("document.getElementById('stamp').textContent"), "|", pg.evaluate("document.getElementById('view').innerText.slice(0,200)").replace("\n", " "))
        pg.screenshot(path=f"out/shots/ao_vivo_{tag}.png", full_page=False); pg.close()
    br.close()
