"""Test réel de la page Satellites intégrée au site, depuis GitHub :
chargement, erreurs, requêtes en échec, recherche d'un satellite LEO (ISS) et d'un GEO. Captures dans le journal
et dans diagnostic/sat_*.png."""
import asyncio, time
from playwright.async_api import async_playwright

URL = "https://rom1cmoi.github.io/veille-cig-france/satellites.html?v=3"


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await (await b.new_context(viewport={"width": 1366, "height": 900})).new_page()
        err, rep = [], []
        pg.on("pageerror", lambda e: err.append(str(e)[:200]))
        pg.on("console", lambda m: err.append("console: " + m.text[:200]) if m.type == "error" else None)
        t0 = time.time()
        pg.on("requestfailed", lambda r: rep.append(f"ÉCHEC {r.url[:110]} {r.failure}"))
        pg.on("response", lambda r: rep.append(f"{r.status} {time.time()-t0:5.1f}s {r.url[:110]}") if "github.io" not in r.url and "jsdelivr" not in r.url else None)
        for _ in range(30):                     # attendre la mise en ligne par GitHub Pages
            r = await pg.goto(URL, wait_until="load")
            if r and r.ok: break
            await pg.wait_for_timeout(10000)
        t0 = time.time()
        await pg.wait_for_timeout(20000)
        await pg.screenshot(path="diagnostic/sat_accueil.png", full_page=True)
        for nom in ("ISS (ZARYA)", "ASTRA 1KR"):
            await pg.fill("#recherche", nom)
            for _ in range(12):
                await pg.wait_for_timeout(3000)
                if "Recherche" not in (await pg.inner_text("#resultats")): break
            items = await pg.eval_on_selector_all("#resultats li", "l=>l.slice(0,5).map(x=>x.innerText.replace(/\\s+/g,' '))")
            print("RECHERCHE", nom, "->", items)
            if items:
                await pg.click("#resultats li >> nth=0")
                await pg.wait_for_timeout(15000)
        await pg.screenshot(path="diagnostic/sat_choix.png", full_page=True)
        await pg.wait_for_timeout(10000)
        print("CARTES", (await pg.inner_text("#grille-satellites")).replace("\n", " | "))
        for partie in ("previsions", "historique"):
            await pg.click(f'.parties [data-p="{partie}"]'); await pg.wait_for_timeout(3000)
            await pg.screenshot(path=f"diagnostic/sat_{partie}.png", full_page=True)
            print("PARTIE", partie, (await pg.inner_text(f'[data-partie="{partie}"]'))[:700].replace("\n", " | "))
        cadre = await (await b.new_context(viewport={"width": 1366, "height": 900})).new_page()
        await cadre.goto("https://rom1cmoi.github.io/veille-cig-france/?v=2#sat", wait_until="load"); await cadre.wait_for_timeout(8000)
        print("CADRE", (await cadre.inner_text(".etat")).replace("\n", " | "))
        print("REQUETES", rep[:40])
        print("ERREURS", err[:15])
        await b.close()

asyncio.run(main())
