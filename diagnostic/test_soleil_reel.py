"""Test réel du site en service, depuis GitHub : chaque page s'ouvre sans erreur JavaScript, l'image du Soleil
s'affiche, les quatre parties répondent. Sortie : journal du workflow."""
import asyncio
from playwright.async_api import async_playwright

BASE = "https://rom1cmoi.github.io/veille-cig-france/"


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for page in ("index.html", "soleil.html", "telecom.html", "cig.html", "comprendre.html", "apercu/"):
            pg = await (await b.new_context(viewport={"width": 1280, "height": 900})).new_page()
            err = []
            pg.on("pageerror", lambda e: err.append(str(e)[:160]))
            await pg.goto(BASE + page + ("?v=mes" if not page.endswith("/") else ""), wait_until="load")
            await pg.wait_for_timeout(6000)
            info = {"adresse_finale": pg.url[-40:], "titre": await pg.title()}
            if page != "index.html" and not page.endswith("/") and page != "comprendre.html":
                info["menu"] = await pg.evaluate("[...document.querySelectorAll('.parties [data-p], .parties [data-tab]')].map(b=>b.textContent.trim())")
            if page == "soleil.html":
                info["image"] = await pg.evaluate("(()=>{const i=document.getElementById('sun');return i.complete&&i.naturalWidth>0})()")
                info["legende"] = (await pg.text_content("#stamp"))[:120]
                await pg.click('.parties [data-p="previsions"]'); await pg.wait_for_timeout(1500)
                info["risque_eruption"] = await pg.evaluate("(()=>{const t=document.querySelector('.prob');return t?t.innerText.replace(/\\s+/g,' ').slice(0,200):null})()")
            print("PAGE", page, info, "| erreurs :", err)
        await b.close()

asyncio.run(main())
