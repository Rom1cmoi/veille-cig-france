"""Test réel de la page Soleil de l'aperçu, depuis GitHub : premier affichage du direct, sans aucun clic,
dans Chromium et Firefox, page seule et page dans le cadre du site. Sortie : journal du workflow."""
import asyncio
from playwright.async_api import async_playwright

PAGE = "https://rom1cmoi.github.io/veille-cig-france/apercu/soleil.html?v=diag2"
CADRE = "https://rom1cmoi.github.io/veille-cig-france/apercu/?v=diag2#soleil"
ETAT = """(()=>{const i=document.getElementById('sun');return {src:(i.currentSrc||i.src||'').slice(0,100),
  charge:i.complete&&i.naturalWidth>0, cachee:i.hidden, legende:document.getElementById('stamp').textContent}})()"""


async def essai(p, nav, adresse, nom):
    b = await getattr(p, nav).launch()
    pg = await (await b.new_context(viewport={"width": 1280, "height": 900})).new_page()
    ev = []
    pg.on("requestfailed", lambda r: ev.append(f"ÉCHEC {r.url[:100]} {r.failure}") if "sdo" in r.url or "lasco" in r.url else None)
    pg.on("response", lambda r: ev.append(f"{r.status} {r.url[:100]}") if ("sdo.gsfc" in r.url or "/images/animations/" in r.url) else None)
    pg.on("pageerror", lambda e: ev.append("ERREUR " + str(e)[:200]))
    await pg.goto(adresse, wait_until="load")
    for t in (2, 6, 12):
        await pg.wait_for_timeout(2000 if t == 2 else 4000 if t == 6 else 6000)
        cadre = next((f for f in pg.frames if "soleil.html" in f.url), pg.main_frame)
        try:
            print(f"{nav:8s} {nom:6s} t={t:2d}s :", await cadre.evaluate(ETAT))
        except Exception as e:
            print(f"{nav:8s} {nom:6s} t={t:2d}s : lecture impossible {e}")
    print(f"{nav:8s} {nom:6s} requêtes :", ev[:8])
    await b.close()


async def main():
    async with async_playwright() as p:
        for nav in ("chromium", "firefox"):
            for adresse, nom in ((PAGE, "page"), (CADRE, "cadre")):
                await essai(p, nav, adresse, nom)

asyncio.run(main())
